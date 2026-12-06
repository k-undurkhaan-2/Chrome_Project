-- Frozen v2.1.0 typed-context refinement; no training, files or process APIs.
-- Port of id1/scoring.cpp and id1/context_model.hpp.
-- Source: b96abe351a44b908041d3baa777093684cf02fef
-- context-model.json SHA-256 (UTF-8/LF):
-- 53cfff0bc2d2be850555ae0812f304cc1d60df24d28949169ba1cdc713362844
-- SPDX-License-Identifier: GPL-3.0-only
local M = {version='2.1.0', model='frozen_choice_context_v1'}
local band, tolerance = 2.0, 1e-10
-- Sparse nonzero rows of the frozen 64-offset x 7-indicator ridge-1 model.
-- Indices are one-based in the 65-word window; index 33 (the value) is excluded.
local weights = {
  {1, 0.0, 0.06588188377887036, 0.0, 0.0, -0.02075906611665119, -0.005286266935157675, -0.060595616843712695}, -- -128
  {2, 0.0, 0.0380944853201626, -0.009014421757040153, -0.025300708235953897, -0.012793777084208707, -0.0380944853201626, 0.0}, -- -124
  {3, 0.0, 0.057916776948774645, 0.0, 0.0, -0.015357163791354244, -0.0008509156790019046, -0.05488554854874156}, -- -120
  {4, 0.0, -0.021548480479408653, 0.04224962027556877, 0.022399396158410557, -0.0008509156790019046, 0.021548480479408653, 0.0}, -- -116
  {5, 0.0, 0.0692591272862365, 0.0, 0.0, -0.02008353528379747, -0.03594855596104852, -0.030241359585321384}, -- -112
  {6, 0.0, 0.0692591272862365, 0.0, 0.0, -0.007900917448751621, -0.040387554066180775, -0.0050147523511415}, -- -108
  {7, 0.0, -0.006873506534906568, 0.0, 0.0, 0.006873506534906568, 0.006873506534906568, 0.0}, -- -104
  {8, 0.0, 0.041056161578117235, -0.028262384493908537, -0.028262384493908537, -0.012793777084208707, -0.041056161578117235, 0.0}, -- -100
  {9, 0.0, 0.07782474518407717, 0.0, 0.0, -0.043841384246935865, -0.015525889623503987, -0.06093288253756708}, -- -96
  {10, 0.0, 0.07509263264478189, 0.0, 0.0, -0.021523608378274852, -0.012793777084208707, -0.062298855560573185}, -- -92
  {11, 0.0, 0.07509263264478189, 0.0, 0.0, -0.026821452300314748, -0.012793777084208707, -0.062298855560573185}, -- -88
  {12, 0.0, -0.023170897092796263, 0.0016224166133876115, 0.0016224166133876115, 0.021548480479408653, 0.023170897092796263, 0.0}, -- -84
  {13, 0.0, 0.07509263264478189, 0.0, 0.0, -0.016125251631347506, -0.012793777084208707, -0.062298855560573185}, -- -80
  {14, 0.0, 0.07509263264478189, 0.0, 0.0, -0.025055606727894662, -0.012793777084208707, -0.062298855560573185}, -- -76
  {15, 0.0, -0.006873506534906568, 0.0, 0.0, 0.006873506534906568, -0.015525889623503987, 0.022399396158410557}, -- -72
  {16, 0.0, -0.00960561907420185, 0.0, 0.0, 0.00960561907420185, -0.012793777084208707, 0.022399396158410557}, -- -68
  {17, 0.0, -0.018816367940113373, 0.0, 0.0, -0.0035830282182971857, 0.018816367940113373, 0.0}, -- -64
  {18, 0.0, -0.021548480479408653, 0.0, 0.0, 0.021548480479408653, 0.021548480479408653, 0.0}, -- -60
  {19, 0.0, 0.018306345796033255, 0.0, 0.0, -0.018306345796033255, -0.018306345796033255, 0.0}, -- -56
  {20, 0.0, 0.018979589769183708, -0.018128674090181804, -0.018128674090181804, -0.0008509156790019046, -0.018979589769183708, 0.0}, -- -52
  {21, 0.0, 0.0008509156790019046, 0.0, 0.0, -0.0008509156790019046, -0.0008509156790019046, 0.0}, -- -48
  {25, 0.0, -0.030585882718278893, 0.0, 0.0, 0.030585882718278893, 0.030585882718278893, 0.0}, -- -32
  {26, 0.0, -0.0008509156790019046, 0.0, 0.0, 0.0008509156790019046, 0.0008509156790019046, 0.0}, -- -28
  {32, 0.0, 0.0, -0.039440894352940487, 0.0, 0.0, 0.0, 0.0}, -- -4
  {41, 0.0, -0.09164223275742468, 0.0, 0.0, 0.030442131679143176, 0.09164223275742468, 0.0}, -- 32
  {42, 0.0, -0.09164223275742468, 0.0, 0.0, 0.025291126785160864, 0.09164223275742468, 0.0}, -- 36
  {43, 0.0, -0.09164223275742468, 0.0, 0.0, 0.030442131679143176, 0.09164223275742468, 0.0}, -- 40
  {45, 0.0, 0.019922490334937013, 0.0, 0.0, -0.016512865308670653, -0.019922490334937013, 0.0}, -- 48
  {55, 0.0, -0.0008509156790019046, 0.0, 0.0, 0.0008509156790019046, 0.0008509156790019046, 0.0}, -- 88
  {59, 0.0, -0.09164223275742468, 0.0, 0.09164223275742468, 0.0, 0.09164223275742468, 0.0}, -- 104
  {61, 0.0, -0.0008509156790019046, 0.0, 0.0, 0.0008509156790019046, 0.0008509156790019046, 0.0}, -- 112
  {63, 0.0, -0.005512387489359567, 0.0, 0.0, 0.0, 0.0, 0.005512387489359567}, -- 120
  {65, 0.0, 0.005730086866995689, 0.0, 0.0, -0.005730086866995689, -0.005730086866995689, 0.0}, -- 128
}

local function finite(v)
  return type(v)=='number' and v==v and math.abs(v)~=math.huge
end

function M.adjustment(context)
  local total, correction = 0.0, 0.0
  for _,term in ipairs(weights) do
    local word=context[term[1]]
    assert(word==nil or (math.type(word)=='integer' and word>=0 and word<=0xFFFFFFFF),
      'INVALID_CONTEXT_WORD')
    local value=word and string.unpack('<f',string.pack('<I4',word)) or 0
    local flags={word==nil, word==0, word==1,
      word~=nil and word>0 and word<=65535,
      word~=nil and word>65535 and word%4==0,
      word~=nil and finite(value) and value>0 and value<=1,
      word~=nil and finite(value) and math.abs(value)>1 and math.abs(value)<=10000}
    for j=1,7 do
      if flags[j] then
        local coefficient=term[j+1]
        local next_total=total+coefficient
        if math.abs(total)>=math.abs(coefficient) then
          correction=correction+((total-next_total)+coefficient)
        else
          correction=correction+((coefficient-next_total)+total)
        end
        total=next_total
      end
    end
  end
  local result=total+correction
  assert(finite(result),'NONFINITE_CONTEXT_SCORE')
  return result
end

function M.refine(result, read_context, checkpoint)
  checkpoint=checkpoint or function() end
  checkpoint()
  result.model=M.model
  result.context_candidate_count=0
  local ranked=result.ranked
  if #ranked==0 then return result end
  local maximum=ranked[1].model_score
  local count=0
  for _,row in ipairs(ranked) do
    checkpoint()
    if maximum-row.model_score>band+tolerance then break end
    count=count+1
  end
  if count<2 then return result end
  local refined={}
  for i=1,count do
    checkpoint()
    local row=ranked[i]
    local context=read_context(row.candidate.value_addr)
    checkpoint()
    assert(type(context)=='table','INCOMPLETE_CONTEXT')
    for j=1,65 do
      assert(context[j]~=nil,'INCOMPLETE_CONTEXT')
      assert(math.type(context[j])=='integer' and context[j]>=0 and context[j]<=0xFFFFFFFF,
        'INVALID_CONTEXT_WORD')
    end
    assert(context[33]==row.candidate.f28,'CONTEXT_VALUE_CHANGED')
    row.context_score=row.model_score+M.adjustment(context)
    assert(finite(row.context_score),'NONFINITE_CONTEXT_SCORE')
    row.final_score=row.context_score
    refined[i]=row
  end
  checkpoint()
  -- Lua cannot yield through table.sort's C comparator. Check on both sides;
  -- per-candidate reads and prediction above remain cooperatively cancellable.
  table.sort(refined,function(a,b)
    if a.context_score~=b.context_score then return a.context_score>b.context_score end
    return a.baseline_rank<b.baseline_rank -- display only; never resolves a tie
  end)
  checkpoint()
  result.leaders={}
  for i,row in ipairs(refined) do
    checkpoint()
    ranked[i]=row
    row.rank_position=i
    if refined[1].context_score-row.context_score<=tolerance then
      result.leaders[#result.leaders+1]=row
    end
  end
  result.context_candidate_count=count
  result.status=#result.leaders==1 and 'UNIQUE' or 'AMBIGUOUS'
  result.best=#result.leaders==1 and result.leaders[1] or nil
  return result
end

return M
