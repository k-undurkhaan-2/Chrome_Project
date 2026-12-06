-- Native CE 7.6 / Lua 5.3: full baseline -> frozen choice -> context -> maintain value.
-- Loading is inert. There are no engineering modes, fixtures or approval gates.
local api = {}
local loaded_source=debug.getinfo(1,'S').source
local version, model_name = '2.1.0', 'frozen_choice_context_v1'
local state = {state='STOPPED', running=false, write_attempts=0, write_count=0, rewrite_count=0,
  version=version, model=model_name, ranking_model=model_name}
local config, modules, timer, scanner, found, worker, scan_done, next_check, started
local start_record, value_record, in_tick, pending_error, inspected, operations, slice_started
local fields={'f08','f18','f20','f58','f68','f70','f78'}
local components={
  'base_score','pointer_reward','strong_structure_bonus',
  'sparse_anchor_tail_penalty','anchored_fragmented_split_penalty',
  'one_sided_anchorless_split_penalty','anchorless_partial_split_penalty',
  'isolated_split_penalty','code_blob_penalty','scalar_block_penalty',
  'text_block_penalty','clone_penalty','mirrored_penalty',
}

local function finite(v)
  return type(v)=='number' and v==v and math.abs(v)~=math.huge
end
local function integer(v, low, high)
  return finite(v) and v%1==0 and v>=low and v<=high
end
local function float32(v)
  assert(finite(v), 'Expected a finite Float32 value')
  local packed=string.pack('<f',v)
  local value=string.unpack('<f',packed)
  assert(finite(value), 'Float32 value is out of range')
  return value,string.unpack('<I4',packed)
end
local function read_config(path)
  local c=assert(loadfile(path,'t',{}))()
  assert(type(c)=='table', 'Config must return a table')
  assert(integer(c.target_pid,1,0xFFFFFFFF), 'target_pid must be a positive PID')
  assert(c.write_enabled==true, 'write_enabled must be true')
  assert(c.value_type==nil or c.value_type=='float32', 'value_type must be float32')
  assert(c.screening_profile==nil or c.screening_profile=='single', 'screening_profile must be single')
  assert(integer(c.monitor_interval_ms,1,0x7FFFFFFF), 'monitor_interval_ms must be positive')
  assert(type(c.scan)=='table', 'scan settings are required')
  local search,bits=float32(c.scan.target_value_float)
  assert(c.scan.target_value_pattern==nil or c.scan.target_value_pattern==bits,
    'target_value_pattern does not match target_value_float')
  local value,write_bits=float32(c.write_value)
  local lo,hi=c.scan.start_address,c.scan.stop_address
  if type(lo)=='string' then lo=assert(tonumber(lo), 'Invalid start_address') end
  if type(hi)=='string' then hi=assert(tonumber(hi), 'Invalid stop_address') end
  assert((lo==nil)==(hi==nil), 'Both scan bounds are required together')
  if lo==nil then lo,hi=0x10000,0x7FFFFFFFFFFF end
  assert(integer(lo,0,0x7FFFFFFFFFFF) and integer(hi,lo,0x7FFFFFFFFFFF), 'Invalid scan bounds')
  local batch=c.scan.collection_batch_size
  local slice=c.scan.collection_slice_ms
  local timeout=c.scan_timeout_ms
  if batch==nil then batch=256 end
  if slice==nil then slice=10 end
  if timeout==nil then timeout=120000 end
  assert(integer(batch,1,0x7FFFFFFF) and integer(slice,1,1000), 'Invalid collection timing')
  assert(integer(timeout,1,0x7FFFFFFF), 'scan_timeout_ms must be positive')
  -- Other legacy keys in the existing config are deliberately not interpreted.
  -- Count budgets cannot truncate the requested full initial address pool.
  return {pid=math.tointeger(c.target_pid), search=search, search_bits=bits,
    value=value, write_bits=write_bits, interval=c.monitor_interval_ms,
    lo=lo,hi=hi,batch=batch,slice=slice,timeout=timeout}
end
local function message(text)
  pcall(print,'[CE MVP] '..text)
end
local function dispose_scan()
  local errors={}
  if found then
    local old=found; found=nil
    if not pcall(function() old.destroy() end) then errors[#errors+1]='FoundList' end
  end
  if scanner then
    local old=scanner; scanner=nil
    if not pcall(function() old.OnScanDone=nil; old.destroy() end) then errors[#errors+1]='MemScan' end
  end
  worker=nil
  if #errors>0 then state.cleanup_error=table.concat(errors,', ') end
  return #errors==0,table.concat(errors,', ')
end
local function finish(reason, failed)
  if not state.running then return end
  state.running=false; state.stop_reason=reason; state.state=failed and 'ERROR' or 'STOPPED'
  if timer then
    local old=timer; timer=nil
    local ok=pcall(function() old.Enabled=false; old.OnTimer=nil; old.destroy() end)
    if not ok then state.cleanup_error='Timer' end
  end
  local ok,err=dispose_scan()
  if not ok then state.cleanup_error=err end
  state.cleanup_ok=state.cleanup_error==nil
  message(state.state..': '..reason)
  if start_record then pcall(function() start_record.Active=false end) end
end
local function guard()
  assert(state.running, 'STOPPED')
  assert(getOpenedProcessID()==config.pid, 'CE_TARGET_CHANGED')
end
local function checkpoint()
  if pending_error then error(pending_error,0) end
  local ok,err=pcall(guard)
  if not ok then pending_error=tostring(err); error(pending_error,0) end
  local now=getTickCount()
  if now-started>=config.timeout then pending_error='SCAN_TIMEOUT'; error(pending_error,0) end
  operations=operations+1
  if operations>=config.batch or now-slice_started>=config.slice then
    coroutine.yield()
    if pending_error then error(pending_error,0) end
    guard(); operations=0; slice_started=getTickCount()
    if slice_started-started>=config.timeout then pending_error='SCAN_TIMEOUT'; error(pending_error,0) end
  end
end
local function rank_frozen(baseline, env)
  local model=assert(load(modules['mvp0_frozen_choice.lua'],'@mvp0_frozen_choice.lua','t',env))()
  local result={model=model_name,status='EMPTY',ranked={},leaders={}}
  if #baseline.ranked==0 then return result end
  local predicted={}
  for i,scored in ipairs(baseline.ranked) do
    checkpoint()
    local words,values={},{}
    for j,key in ipairs(fields) do
      local word=scored.candidate[key]
      if word~=nil then words[j]=assert(math.tointeger(word),'INVALID_BASELINE_WORD') end
    end
    for j,key in ipairs(components) do values[j]=scored[key] end
    -- The frozen polynomial is row-independent. Evaluate every baseline row,
    -- yielding between rows without retaining an additional N-by-86 matrix.
    -- Cohort-dependent baseline scores above already used the complete pool.
    local score=model.predict({scored.final_score},{model.features(words,values)})[1]
    predicted[i]=score
    result.ranked[i]={candidate=scored.candidate,hard_pass=scored.hard_pass,
      baseline_rank=i,baseline_final_score=scored.final_score,model_score=score,final_score=score}
  end
  checkpoint()
  for _,i in ipairs(model.leaders(predicted)) do
    result.leaders[#result.leaders+1]=result.ranked[i]
  end
  table.sort(result.ranked,function(a,b)
    if a.final_score~=b.final_score then return a.final_score>b.final_score end
    return a.baseline_rank<b.baseline_rank -- display order only, never uniqueness
  end)
  for i,row in ipairs(result.ranked) do
    checkpoint()
    row.rank_position=i
  end
  result.status=#result.leaders==1 and 'UNIQUE' or 'AMBIGUOUS'
  result.best=#result.leaders==1 and result.leaders[1] or nil
  checkpoint()
  return result
end
local function read_context(address)
  checkpoint()
  assert(integer(address,128,0x7FFFFFFFFFFF-131),'CONTEXT_RANGE')
  -- One complete CE read, matching the C++ 260-byte snapshot. Partial windows
  -- must never be filled with zeroes or assembled from separate word reads.
  local ok,bytes=pcall(readBytes,address-128,260,true)
  checkpoint()
  assert(ok and type(bytes)=='table' and #bytes==260,'CONTEXT_READ_FAILED')
  local words={}
  for i=1,260 do
    assert(integer(bytes[i],0,255),'CONTEXT_READ_FAILED')
  end
  for i=1,65 do
    local offset=(i-1)*4+1
    words[i]=math.tointeger(bytes[offset]+bytes[offset+1]*256
      +bytes[offset+2]*65536+bytes[offset+3]*16777216)
  end
  return words
end
local function evaluate_pool()
  local env={assert=assert,error=error,type=type,pcall=pcall,pairs=pairs,ipairs=ipairs,
    next=next,select=select,tonumber=tonumber,tostring=tostring,getmetatable=getmetatable,math=math,string=string,
    table=table,debug=debug,os={clock=os.clock},print=function() end}
  env._G=env
  env.readInteger=function(address) checkpoint(); return readInteger(address) end
  env.readFloat=function(address) checkpoint(); return readFloat(address) end
  env.getAddress=function(address)
    return type(address)=='number' and address or tonumber(address,16)
  end
  env.getCurrentMemscan=function() return scanner end
  env.createFoundList=function(scan)
    assert(scan==scanner, 'SCAN_CHANGED')
    return {Count=state.raw_count,initialize=function() end,destroy=function() end,
      Address=setmetatable({}, {__index=function(_,index)
        checkpoint()
        assert(found.Count==state.raw_count, 'SCAN_RESULTS_CHANGED')
        if not inspected[index] then inspected[index]=true; state.inspected_count=state.inspected_count+1 end
        return found.Address[index]
      end})}
  end
  -- Preserve original feature extraction and cohort scoring as model inputs.
  assert(load(modules['mvp0_candidate_report.lua'],'@mvp0_candidate_report.lua','t',env))()
  local collector=assert(load(modules['mvp0_foundlist_collector.lua'],'@mvp0_foundlist_collector.lua','t',env))()
  local count=math.max(1,state.raw_count)
  local result=collector.run({scan_budget=count,max_candidates=count,
    target_value_pattern=config.search_bits,target_value_float=config.search,
    filter_target_match=true,use_prescore_selection=true,probe_full_foundlist=false,
    stable_filter_intersection_enabled=false})
  if pending_error then error(pending_error,0) end
  guard()
  assert(getTickCount()-started<config.timeout, 'SCAN_TIMEOUT')
  assert(found.Count==state.raw_count and result.raw_count==state.raw_count
    and result.scanned_count==state.raw_count and state.inspected_count==state.raw_count,
    'INCOMPLETE_ADDRESS_POOL')
  assert(result.selected_count==result.filtered_count
    and #result.result.ranked==result.selected_count, 'INCOMPLETE_RANKING')
  result.baseline_result=result.result
  result.result=rank_frozen(result.baseline_result,env)
  assert(#result.result.ranked==result.selected_count,'INCOMPLETE_MODEL_RANKING')
  local context=assert(load(modules['mvp0_context_choice.lua'],'@mvp0_context_choice.lua','t',env))()
  result.result=context.refine(result.result,read_context,checkpoint)
  guard()
  assert(getTickCount()-started<config.timeout,'SCAN_TIMEOUT')
  return result
end
local function current_value()
  guard()
  local value=readFloat(state.address)
  guard()
  if not finite(value) then error('VALUE_UNREADABLE (???)',0) end
  state.current_value=value
  return value
end
local function write_value(first)
  local before=current_value()
  if not first and before>=config.value then return end
  guard()
  state.write_attempts=state.write_attempts+1
  state.readback_verified=false
  assert(writeFloat(state.address,config.value)==true, 'WRITE_FAILED')
  local after=current_value()
  local _,bits=float32(after)
  assert(bits==config.write_bits, 'WRITE_READBACK_MISMATCH')
  state.write_count=state.write_count+1
  if not first then state.rewrite_count=state.rewrite_count+1 end
  state.last_written=config.value; state.readback_verified=true
  message(string.format('%s 0x%X = %.9g',first and 'Wrote' or 'Restored',state.address,after))
end
local function step()
  guard()
  local now=getTickCount()
  if state.state=='SCANNING' or state.state=='RANKING' then
    assert(now-started<config.timeout, 'SCAN_TIMEOUT')
  end
  if state.state=='SCANNING' and scan_done then
    found=createFoundList(scanner); found.initialize()
    state.raw_count=found.Count
    assert(integer(state.raw_count,0,math.maxinteger), 'INVALID_SCAN_COUNT')
    state.inspected_count=0; inspected={}; operations=0; slice_started=now
    state.state='RANKING'; worker=coroutine.create(evaluate_pool)
    state.ranking_started_ms=now
    message('Found '..state.raw_count..' addresses; ranking the full pool')
  end
  if state.state=='RANKING' then
    local ok,result=coroutine.resume(worker)
    if not state.running then return end
    if pending_error then error(pending_error,0) end
    if not ok then error(result,0) end
    if coroutine.status(worker)~='dead' then return end
    local ranked=result.result
    state.filtered_count=result.filtered_count; state.scored_count=#ranked.ranked
    state.model_scored_count=#ranked.ranked
    state.prediction_status=ranked.status; state.leader_count=#ranked.leaders
    state.context_candidate_count=ranked.context_candidate_count
    state.algorithm_compute_ms=getTickCount()-state.ranking_started_ms
    state.scan_and_rank_ms=getTickCount()-started
    state.baseline_recommendation=result.baseline_result.recommendation.recommendation
    local best=ranked.best
    local released,err=dispose_scan()
    assert(released,'SCAN_CLEANUP_FAILED: '..err)
    guard(); assert(getTickCount()-started<config.timeout,'SCAN_TIMEOUT')
    assert(ranked.status~='AMBIGUOUS','AMBIGUOUS_MODEL_RANKING')
    assert(best and best.hard_pass==true,'NO_HARD_PASS_CANDIDATE')
    state.address=best.candidate.value_addr; state.score=best.final_score
    state.model_score=best.model_score; state.context_score=best.context_score
    state.baseline_score=best.baseline_final_score; state.baseline_rank=best.baseline_rank
    if value_record then
      value_record.Active=false
      value_record.Address=string.format('%X',state.address)
    end
    -- The frozen model's unique leader retains the original hard filter.
    -- Baseline recommendation thresholds do not apply to the model score scale.
    write_value(true)
    state.state='MONITORING'; next_check=getTickCount()+config.interval
    message('Monitoring every '..config.interval..' ms')
  elseif state.state=='MONITORING' and now>=next_check then
    state.monitor_checks=state.monitor_checks+1
    if current_value()<config.value then write_value(false) end
    next_check=getTickCount()+config.interval
  end
end
function api.start(config_path, embedded_modules, control_record, live_value_record)
  if state.running then return false,'ALREADY_RUNNING' end
  if state.cleanup_error then return false,'Close this CE session after cleanup failure' end
  state={state='STARTING',running=false,write_attempts=0,write_count=0,rewrite_count=0,monitor_checks=0,
    raw_count=0,inspected_count=0,filtered_count=0,scored_count=0,model_scored_count=0,
    version=version,model=model_name,ranking_model=model_name,context_candidate_count=0,
    config_path=config_path,cleanup_ok=true}
  config=nil; modules=embedded_modules; scan_done=false; pending_error=nil
  start_record=control_record; value_record=live_value_record
  local ok,err=pcall(function()
    config=read_config(config_path)
    assert(type(modules)=='table' and type(modules['mvp0_candidate_report.lua'])=='string'
      and type(modules['mvp0_foundlist_collector.lua'])=='string'
      and type(modules['mvp0_frozen_choice.lua'])=='string'
      and type(modules['mvp0_context_choice.lua'])=='string','Embedded algorithms are missing')
    if value_record then
      value_record.Active=false; value_record.Address='0'
      value_record.OnActivate=function(_,before) return not before end
    end
    state.pid=config.pid; state.target_value=config.value; state.interval_ms=config.interval
    state.search_value=config.search; state.search_bits=config.search_bits
    state.scan_start_address=config.lo; state.scan_stop_address=config.hi
    state.collection_batch_size=config.batch; state.collection_slice_ms=config.slice
    state.scan_timeout_ms=config.timeout
    openProcess(config.pid)
    assert(getOpenedProcessID()==config.pid,'ATTACH_FAILED')
    state.running=true; started=getTickCount()
    scanner=createMemScan()
    if type(scanner.setSpecialScanOptionsOverride)=='function' then
      scanner.setSpecialScanOptionsOverride({MEM_PRIVATE=true,MEM_IMAGE=true,MEM_MAPPED=true})
    end
    scanner.OnlyOneResult=false; scanner.IsUnique=false
    local owned=scanner
    scanner.OnScanDone=function(sender)
      if state.running and scanner==owned and sender==owned then scan_done=true end
    end
    state.state='SCANNING'
    scanner.firstScan(soExactValue,vtDword,rtRounded,string.format('%08X',config.search_bits),'',
      config.lo,config.hi,'+W',fsmAligned,'4',true,false,false,false)
    timer=createTimer(nil,false); timer.Interval=50
    timer.OnTimer=function()
      if not state.running then return end
      if in_tick then finish('REENTRANT_TIMER',true); return end
      in_tick=true
      local success,failure=pcall(step)
      in_tick=false
      if not success and state.running then finish(tostring(failure),true) end
    end
    timer.Enabled=true
    message('Attached PID '..config.pid..'; scanning '..string.format('%.9g',config.search))
  end)
  if not ok then
    if state.running then finish(tostring(err),true)
    else state.state='ERROR'; state.stop_reason=tostring(err); message(state.stop_reason) end
    return false,tostring(err)
  end
  return true
end
function api.stop()
  if state.running then finish('OPERATOR_STOP',false) end
  return true
end
function api.status()
  local copy={}; for key,value in pairs(state) do copy[key]=value end
  return copy
end
function api.print_status()
  for _,key in ipairs({'state','version','config_path','model','ranking_model','pid','search_value','search_bits',
      'scan_start_address','scan_stop_address','collection_batch_size','collection_slice_ms','scan_timeout_ms',
      'raw_count','inspected_count','filtered_count','scored_count','model_scored_count',
      'context_candidate_count','prediction_status','leader_count','address','score','model_score','context_score','baseline_score','baseline_rank',
      'baseline_recommendation','algorithm_compute_ms','scan_and_rank_ms','current_value','target_value','interval_ms',
      'write_attempts','write_count','rewrite_count','monitor_checks','readback_verified','stop_reason','cleanup_ok','cleanup_error'}) do
    local value=state[key]
    if key=='address' and value then value=string.format('0x%X',value) end
    message(key..'='..tostring(value))
  end
  return api.status()
end
-- Older H3-A7 tables call dofile(entrypoint).start() with no arguments and use
-- H3A7_CE_MVP for Stop/Status. A saved-file load keeps that call shape while
-- resolving this installation's native runner dependencies and config.
-- Embedded tables use @ce_mvp.lua (no directory) and retain the explicit API.
local source_dir=loaded_source:match('^@(.+[/\\])')
if source_dir then
  local legacy={stop=api.stop,status=api.print_status,print_status=api.print_status}
  function legacy.start(...)
    if select('#',...)>0 then return api.start(...) end
    local ok,result,detail=pcall(function()
      for _,previous in ipairs({rawget(_G,'CE_MVP_PRODUCT') or false,
          rawget(_G,'H3A7_CE_MVP') or false}) do
        if previous and previous~=api and previous~=legacy then
          local prior=previous.status()
          assert(not prior.running,'ALREADY_RUNNING: uncheck ID1 first')
          assert(prior.cleanup_ok~=false and not prior.cleanup_pending,
            'Restart CE after cleanup failure')
          assert(previous.stop()~=false,'PREVIOUS_ENTRY_CLEANUP_FAILED')
        end
      end
      local sources={}
      for _,name in ipairs({'mvp0_candidate_report.lua','mvp0_foundlist_collector.lua',
          'mvp0_frozen_choice.lua','mvp0_context_choice.lua'}) do
        local file=assert(io.open(source_dir..name,'rb'))
        local code,read_error=file:read('*a')
        file:close()
        sources[name]=assert(code,read_error)
      end
      local path=source_dir..'ce_mvp_config.local.lua'
      local has_name,filename=pcall(function() return getMainForm().SaveDialog1.FileName end)
      if has_name and type(filename)=='string'
          and (filename:match('^%a:[/\\]') or filename:match('^[/\\][/\\]')) then
        path=assert(filename:match('^(.*[/\\])'))..'ce_mvp_config.local.lua'
      end
      local list=getAddressList()
      _G.CE_MVP_PRODUCT=api
      _G.H3A7_CE_MVP=legacy
      return api.start(path,sources,list.getMemoryRecordByID(1),list.getMemoryRecordByID(3))
    end)
    if not ok then return false,tostring(result) end
    return result,detail
  end
  return legacy
end
return api
