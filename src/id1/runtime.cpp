// CER ABI V3 synchronous entry. DllMain has no work; every worker ends before return.
// SPDX-License-Identifier: GPL-3.0-only
#define NOMINMAX
#include <windows.h>
#include "cer.hpp"
#include "scoring.hpp"
#include "version.hpp"
#include "vendor/nlohmann/json.hpp"
#include <chrono>
#include <filesystem>
#include <fstream>
#include <cmath>
#include <limits>

namespace id1 {
namespace fs = std::filesystem;
using Json = nlohmann::json;
using Clock = std::chrono::steady_clock;
struct Stopped {};
struct Handle {
    HANDLE value = nullptr;
    ~Handle() { if (value && value != INVALID_HANDLE_VALUE) CloseHandle(value); }
    Handle() = default;
    Handle(const Handle&) = delete;
    Handle& operator=(const Handle&) = delete;
};
std::uint32_t bits(float f) { std::uint32_t v; std::memcpy(&v, &f, 4); return v; }
float floating(std::uint32_t v) { float f; std::memcpy(&f, &v, 4); return f; }
std::uint64_t unsigned_number(const Json& v) {
    if (v.is_number_unsigned()) return v.get<std::uint64_t>();
    if (v.is_number_integer() && v.get<std::int64_t>() >= 0) return static_cast<std::uint64_t>(v.get<std::int64_t>());
    if (!v.is_string()) throw std::runtime_error("INVALID_UNSIGNED_NUMBER");
    const auto s = v.get<std::string>(); std::size_t i = 0; unsigned base = 10;
    if (s.rfind("0x", 0) == 0 || s.rfind("0X", 0) == 0) { base = 16; i = 2; }
    if (i == s.size()) throw std::runtime_error("INVALID_UNSIGNED_NUMBER");
    std::uint64_t n = 0;
    for (; i < s.size(); ++i) {
        const char c = s[i]; unsigned d = c >= '0' && c <= '9' ? c - '0' : c >= 'a' && c <= 'f' ? c - 'a' + 10 : c >= 'A' && c <= 'F' ? c - 'A' + 10 : 99;
        if (d >= base || n > (UINT64_MAX - d) / base) throw std::runtime_error("INVALID_UNSIGNED_NUMBER");
        n = n * base + d;
    }
    return n;
}
std::uint32_t positive(const Json& v, std::uint32_t max = INT32_MAX) {
    const auto n = unsigned_number(v);
    if (!n || n > max) throw std::runtime_error("INVALID_POSITIVE_INTEGER");
    return static_cast<std::uint32_t>(n);
}
float finite_float(const Json& j) {
    if (!j.is_number()) throw std::runtime_error("INVALID_FLOAT32");
    const auto d = j.get<double>();
    if (!std::isfinite(d) || std::abs(d) > std::numeric_limits<float>::max()) throw std::runtime_error("INVALID_FLOAT32");
    return static_cast<float>(d);
}
fs::path directory() {
    HMODULE module = nullptr;
    if (!GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS | GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT,
        reinterpret_cast<LPCWSTR>(&directory), &module)) throw std::runtime_error("DLL_PATH_FAILED");
    std::wstring buffer(32768, L'\0');
    const auto n = GetModuleFileNameW(module, buffer.data(), static_cast<DWORD>(buffer.size()));
    if (!n || n >= buffer.size()) throw std::runtime_error("DLL_PATH_FAILED");
    buffer.resize(n); return fs::path(buffer).parent_path();
}
struct Config {
    std::uint32_t pid, interval, timeout;
    std::uint64_t lo, hi;
    float search, value;
};
Config configuration(const fs::path& path) {
    if (fs::file_size(path) > 65536) throw std::runtime_error("CONFIG_TOO_LARGE");
    std::ifstream input(path, std::ios::binary); const auto j = Json::parse(input);
    if (!j.is_object() || j.at("write_enabled") != true) throw std::runtime_error("WRITE_DISABLED");
    if (j.contains("value_type") && j.at("value_type") != "float32") throw std::runtime_error("INVALID_VALUE_TYPE");
    if (j.contains("screening_profile") && j.at("screening_profile") != "single") throw std::runtime_error("INVALID_PROFILE");
    const auto& scan = j.at("scan");
    Config c{positive(j.at("target_pid"), UINT32_MAX), positive(j.at("monitor_interval_ms")),
        positive(j.value("scan_timeout_ms", Json(120000))), 0x10000, 0x7FFFFFFFFFFF,
        finite_float(scan.at("target_value_float")), finite_float(j.at("write_value"))};
    if (scan.contains("target_value_pattern") && unsigned_number(scan.at("target_value_pattern")) != bits(c.search)) throw std::runtime_error("SEARCH_PATTERN_MISMATCH");
    if (scan.contains("start_address") != scan.contains("stop_address")) throw std::runtime_error("PAIRED_BOUNDS_REQUIRED");
    if (scan.contains("start_address")) { c.lo = unsigned_number(scan.at("start_address")); c.hi = unsigned_number(scan.at("stop_address")); }
    if (c.lo > c.hi || c.hi > 0x7FFFFFFFFFFF) throw std::runtime_error("INVALID_SCAN_BOUNDS");
    return c;
}
std::uint64_t creation_time(HANDLE process) {
    FILETIME created{}, exited{}, kernel{}, user{};
    if (!GetProcessTimes(process, &created, &exited, &kernel, &user)) throw std::runtime_error("PROCESS_IDENTITY_FAILED");
    return (static_cast<std::uint64_t>(created.dwHighDateTime) << 32) | created.dwLowDateTime;
}
void publish(const fs::path& path, const Json& state) {
    auto temporary = path; temporary += L".pending";
    std::ofstream out(temporary, std::ios::binary | std::ios::trunc); out.exceptions(std::ios::badbit | std::ios::failbit);
    out << state.dump(2) << '\n'; out.close();
    // Windows readers may omit FILE_SHARE_DELETE. Retry only the transient
    // sharing/access conflict; keep the old complete receipt until publication.
    DWORD error = 0;
    for (int attempt = 0; attempt < 50; ++attempt) {
        if (MoveFileExW(temporary.c_str(), path.c_str(), MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH)) return;
        error = GetLastError();
        if (error != ERROR_SHARING_VIOLATION && error != ERROR_ACCESS_DENIED) break;
        Sleep(10);
    }
    throw std::runtime_error("STATUS_SAVE_FAILED: Win32=" + std::to_string(error));
}
struct SessionLock {
    Handle mutex, stop;
    bool acquired = false;
    explicit SessionLock(std::uint32_t pid) {
        const auto suffix = std::to_wstring(pid);
        mutex.value = CreateMutexW(nullptr, FALSE, (L"Local\\CER_ID1_running_" + suffix).c_str());
        if (!mutex.value) throw std::runtime_error("SESSION_LOCK_FAILED");
        const auto wait = WaitForSingleObject(mutex.value, 0);
        if (wait != WAIT_OBJECT_0 && wait != WAIT_ABANDONED) throw std::runtime_error("ALREADY_RUNNING");
        acquired = true;
        stop.value = CreateEventW(nullptr, TRUE, FALSE, (L"Local\\CER_ID1_stop_" + suffix).c_str());
        if (!stop.value) { ReleaseMutex(mutex.value); acquired = false; throw std::runtime_error("STOP_EVENT_FAILED"); }
        ResetEvent(stop.value);
    }
    ~SessionLock() { if (acquired) ReleaseMutex(mutex.value); }
};
struct Scan {
    const CeApiV1& api; std::uint64_t handle = 0;
    ~Scan() { if (handle) api.scan_close(api.context, handle); }
    void close() { if (handle) { cer::check(api.scan_close(api.context, handle)); handle = 0; } }
};
class Runner {
    const CeApiV3& api;
    const CeApiV1& base;
    Config config;
    fs::path status_path;
    SessionLock& lock;
    Handle process;
    std::uint64_t identity = 0;
    Clock::time_point started = Clock::now();
    bool screening = true;
    Json state;
    void save() { state["elapsed_ms"] = elapsed(started); publish(status_path, state); }
    static std::int64_t elapsed(Clock::time_point t) { return std::chrono::duration_cast<std::chrono::milliseconds>(Clock::now() - t).count(); }
    void check() {
        if (base.should_stop(base.context) || WaitForSingleObject(lock.stop.value, 0) == WAIT_OBJECT_0) throw Stopped();
        if (WaitForSingleObject(process.value, 0) != WAIT_TIMEOUT || creation_time(process.value) != identity) throw std::runtime_error("TARGET_EXITED_OR_CHANGED");
        if (screening && elapsed(started) >= config.timeout) throw std::runtime_error("SCAN_TIMEOUT");
    }
    Word read(std::uint64_t address) {
        check(); std::uint32_t v = 0;
        const auto status = base.read(base.context, address, reinterpret_cast<std::uint8_t*>(&v), 4);
        check(); if (status.code || status.transferred != 4) return {};
        return v;
    }
    Context read_context(std::uint64_t address) {
        check();
        if (address < 128 || address > UINT64_MAX - 132) throw std::runtime_error("CONTEXT_RANGE");
        std::array<std::uint32_t, 65> words{};
        const auto status = base.read(base.context, address - 128,
            reinterpret_cast<std::uint8_t*>(words.data()), sizeof(words));
        check();
        if (status.code || status.transferred != sizeof(words)) throw std::runtime_error("CONTEXT_READ_FAILED");
        Context context;
        for (std::size_t i = 0; i < words.size(); ++i) context[i] = words[i];
        return context;
    }
    float current(std::uint64_t address) {
        const auto w = read(address);
        if (!w || !std::isfinite(floating(*w))) throw std::runtime_error("VALUE_UNREADABLE_OR_NONFINITE");
        const auto v = floating(*w); state["current_value"] = v; return v;
    }
    void write(std::uint64_t address, bool first) {
        const auto before = current(address);
        if (!first && before >= config.value) return;
        check(); state["write_attempts"] = state["write_attempts"].get<std::uint64_t>() + 1;
        const auto v = bits(config.value);
        const auto result = base.write(base.context, address, reinterpret_cast<const std::uint8_t*>(&v), 4);
        if (result.code || result.transferred != 4) throw std::runtime_error("WRITE_FAILED_OR_SHORT");
        if (bits(current(address)) != v) throw std::runtime_error("WRITE_READBACK_MISMATCH");
        state["write_count"] = state["write_count"].get<std::uint64_t>() + 1;
        if (!first) state["rewrite_count"] = state["rewrite_count"].get<std::uint64_t>() + 1;
        state["readback_verified"] = true; save();
    }
    void screen_and_maintain() {
        check(); Scan scan{base};
        const Json request = {{"operation", "scan-begin"}, {"value_type", "u32"},
            {"query", {{"mode", "exact"}, {"value", std::to_string(bits(config.search))}, {"epsilon", 0}}},
            {"options", {{"start", config.lo}, {"end", config.hi + 1}, {"alignment", 4}, {"writable", true}}}};
        const auto report = Json::parse(cer::control(api, request.dump()));
        scan.handle = unsigned_number(report.at("handle")); check();
        if (!scan.handle || !report.at("stats").at("complete").get<bool>()) throw std::runtime_error("INCOMPLETE_SCAN");
        const auto& metadata = report.at("metadata");
        if (unsigned_number(metadata.at("pid")) != config.pid || unsigned_number(metadata.at("creation_time")) != identity || metadata.at("width") != 4) throw std::runtime_error("SCAN_IDENTITY_MISMATCH");
        const auto count = unsigned_number(report.at("stats").at("matches"));
        state["raw_count"] = count; state["state"] = "FILTERING"; save();
        std::vector<std::uint64_t> addresses; std::uint64_t previous = 0; bool has_previous = false;
        for (std::uint64_t offset = 0; offset < count;) {
            check(); const auto wanted = std::min<std::uint64_t>(8192, count - offset);
            std::array<std::uint64_t, 8192> page{};
            const auto status = base.scan_page(base.context, scan.handle, offset, page.data(), wanted);
            cer::check(status); if (status.transferred != wanted) throw std::runtime_error("INCOMPLETE_ADDRESS_POOL");
            for (std::size_t i = 0; i < wanted; ++i) {
                check(); const auto address = page[i];
                if (address < config.lo || address > config.hi || address % 4 || (has_previous && address < previous)) throw std::runtime_error("INVALID_SCAN_ADDRESS");
                if (!has_previous || address != previous) addresses.push_back(address);
                previous = address; has_previous = true;
            }
            offset += wanted; state["inspected_count"] = offset;
        }
        std::vector<std::uint64_t> selected, delayed;
        for (auto address : addresses) {
            auto value = read(address);
            if (!value) { state["filter_read_failed_count"] = state["filter_read_failed_count"].get<std::uint64_t>() + 1; continue; }
            if (*value != bits(config.search)) value = read(address);
            if (value == Word(bits(config.search))) selected.push_back(address); else delayed.push_back(address);
        }
        // Preserve the original collector's immediate retry and delayed recheck.
        for (auto address : delayed) if (read(address) == Word(bits(config.search))) selected.push_back(address);
        std::sort(selected.begin(), selected.end());
        state["filtered_count"] = selected.size(); state["state"] = "RANKING"; save();
        std::vector<Candidate> candidates; candidates.reserve(selected.size());
        for (auto address : selected) {
            check(); Candidate c; c.address = address;
            // Match build_candidate's field read order, including f28 between f20 and f58.
            for (std::size_t i = 0; i < offsets.size(); ++i) {
                if (i == 3) c.value = read(address);
                const auto off = offsets[i];
                if (off >= 0 || address >= static_cast<std::uint64_t>(-off)) c.words[i] = read(off < 0 ? address - static_cast<std::uint64_t>(-off) : address + off);
            }
            candidates.push_back(c);
        }
        const auto ranking_started = Clock::now();
        auto ranked = rank(candidates, bits(config.search), [&] { check(); }); check();
        refine(ranked, [&](auto address) { return read_context(address); }, [&] { check(); }); check();
        state["algorithm_compute_ms"] = elapsed(ranking_started); state["scan_and_rank_ms"] = elapsed(started);
        state["scored_count"] = ranked.rows.size(); state["model_scored_count"] = ranked.rows.size();
        state["leader_count"] = ranked.leaders.size(); state["baseline_recommendation"] = ranked.baseline_recommendation;
        state["ranking_model"] = ID1_RANKING_MODEL;
        state["context_candidate_count"] = ranked.context_candidates;
        scan.close(); check();
        if (ranked.rows.empty()) throw std::runtime_error("NO_CANDIDATE");
        if (ranked.leaders.size() != 1) throw std::runtime_error("AMBIGUOUS_MODEL_RANKING");
        const auto& best = ranked.rows.front();
        if (!best.hard_pass) throw std::runtime_error("MODEL_LEADER_HARD_FILTER_FAILED");
        state["address"] = best.candidate.address; state["model_score"] = best.model_score;
        if (ranked.context_candidates) state["context_score"] = best.context_score;
        state["baseline_score"] = best.baseline_score; state["baseline_rank"] = best.baseline_rank;
        screening = false;
        write(best.candidate.address, true); state["state"] = "MONITORING"; save();
        auto last_status = Clock::now();
        for (;;) {
            // Check CER cancellation at least every 20 ms even for a long monitor interval.
            const auto due = Clock::now() + std::chrono::milliseconds(config.interval);
            while (Clock::now() < due) { check(); WaitForSingleObject(lock.stop.value, 10); }
            check(); if (current(best.candidate.address) < config.value) write(best.candidate.address, false);
            if (elapsed(last_status) >= 1000) { save(); last_status = Clock::now(); }
        }
    }
public:
    Runner(const CeApiV3& api_, Config c, const fs::path& folder, SessionLock& lock_) :
        api(api_), base(api_.base.base), config(c), status_path(folder / ("cer_id1." + std::to_string(c.pid) + ".status.json")), lock(lock_) {
        process.value = OpenProcess(SYNCHRONIZE | PROCESS_QUERY_LIMITED_INFORMATION, FALSE, c.pid);
        if (!process.value) throw std::runtime_error("ATTACHED_PROCESS_UNAVAILABLE");
        identity = creation_time(process.value);
        state = {{"schema", "cer-id1-status/v1"}, {"version", ID1_VERSION_STRING},
            {"ranking_model", ID1_RANKING_MODEL}, {"state", "SCANNING"}, {"running", true},
            {"target_pid", c.pid}, {"creation_time", identity}, {"host_pid", GetCurrentProcessId()},
            {"model", "conditional_choice_linear_ridge_0.1"}, {"search", c.search}, {"search_bits", bits(c.search)},
            {"write_value", c.value}, {"monitor_interval_ms", c.interval}, {"scan_timeout_ms", c.timeout},
            {"scan_start", c.lo}, {"scan_stop", c.hi}, {"write_attempts", 0}, {"write_count", 0},
            {"rewrite_count", 0}, {"inspected_count", 0}, {"filter_read_failed_count", 0}, {"readback_verified", false}};
    }
    int run() {
        int code = 0;
        try { save(); screen_and_maintain(); }
        catch (const Stopped&) { state["state"] = "STOPPED"; state["stop_reason"] = "STOP_REQUESTED"; }
        catch (const std::exception& e) { state["state"] = "ERROR"; state["stop_reason"] = e.what(); code = 1; }
        catch (...) { state["state"] = "ERROR"; state["stop_reason"] = "UNKNOWN_ERROR"; code = 1; }
        state["running"] = false; save(); cer::log(base, state.dump()); return code;
    }
};
int run(const CeApiV3& api) {
    const auto folder = directory(); const auto config = configuration(folder / "cer_id1.json");
    SessionLock lock(config.pid);
    Runner runner(api, config, folder, lock); return runner.run();
}
} // namespace id1
CER_ENTRY_V3(id1::run)
