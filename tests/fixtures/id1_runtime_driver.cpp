// Test-only CER ABI host. All reads/writes address an in-memory map, never a target.
#define NOMINMAX
#include <windows.h>
#include "cer.hpp"
#include "id1/scoring.hpp"
#include "vendor/nlohmann/json.hpp"
#include <filesystem>
#include <fstream>
#include <iostream>
#include <map>
extern "C" int ce_script_main(const CeApiV3*) noexcept;
using Json = nlohmann::json;
namespace {
constexpr std::uint64_t address = 0x100028;
constexpr std::uint64_t context_address = 0x200028;
struct Host {
    std::string scenario, response;
    std::map<std::uint64_t, std::uint32_t> memory;
    unsigned value_reads = 0, writes = 0, closes = 0, context_reads = 0;
    std::uint64_t written_address = 0;
    bool stopped = false;
    std::uint64_t identity = 0;
};
CeStatus ok(std::uint64_t n = 0) { return {0, 0, n}; }
CeStatus read(void* ctx, std::uint64_t addr, std::uint8_t* out, std::uint64_t n) {
    auto& h = *static_cast<Host*>(ctx);
    if (n == 260 && h.scenario.rfind("context_", 0) == 0) {
        ++h.context_reads;
        if (h.scenario == "context_short") return ok(256);
        if (h.scenario == "context_stop") h.stopped = true;
        for (std::uint64_t i = 0; i < n; i += 4) {
            const auto it = h.memory.find(addr + i);
            if (it == h.memory.end()) return {1, 299, i};
            auto word = it->second;
            if (h.scenario == "context_changed" && i == 128) word = 0;
            std::memcpy(out + i, &word, 4);
        }
        return ok(n);
    }
    if (n != 4 || !h.memory.count(addr)) return {1, 299, 0};
    if (addr == address) {
        ++h.value_reads;
        if (h.scenario == "hard_filter" && h.value_reads == 2) h.memory[addr] = 0;
        if (h.scenario == "read_short") return ok(3);
        if (h.scenario == "recovered" && h.value_reads == 5) h.memory[addr] = 0x41200000; // 10
        if (h.scenario == "recovered" && h.value_reads == 6) h.memory[addr] = 0x44A28000; // 1300
        if (h.scenario == "recovered" && h.value_reads >= 7) h.stopped = true;
    }
    if (h.scenario == "context_success" && h.writes && addr == context_address) {
        if (++h.value_reads >= 4) h.stopped = true;
    }
    std::memcpy(out, &h.memory[addr], 4); return ok(4);
}
CeStatus write(void* ctx, std::uint64_t addr, const std::uint8_t* value, std::uint64_t n) {
    auto& h = *static_cast<Host*>(ctx); ++h.writes;
    if ((addr != address && addr != context_address) || n != 4) return {1, 87, 0};
    h.written_address = addr;
    if (h.scenario == "write_short") return ok(3);
    if (h.scenario != "readback") std::memcpy(&h.memory[addr], value, 4);
    return ok(4);
}
CeStatus control(void* ctx, const CeControlSpec* spec, CeControlResult* result) {
    auto& h = *static_cast<Host*>(ctx);
    const auto request = Json::parse(spec->request_json, spec->request_json + spec->request_length);
    if (request.at("operation") != "scan-begin" || request.at("options").at("writable") != true ||
        request.at("options").at("alignment") != 4 || request.at("value_type") != "u32") return {4, 87, 0};
    h.response = Json({{"handle", 1}, {"stats", {{"matches", h.scenario.rfind("context_", 0) == 0 ? 2 : 1}, {"complete", h.scenario != "incomplete"}}},
        {"metadata", {{"pid", GetCurrentProcessId()}, {"creation_time", h.identity}, {"width", 4}}}}).dump();
    result->handle = 2; result->length = h.response.size(); return ok();
}
CeStatus response_read(void* ctx, std::uint64_t, std::uint64_t, std::uint8_t* out, std::uint64_t n) {
    const auto& response = static_cast<Host*>(ctx)->response;
    if (n != response.size()) return {4, 87, 0}; std::memcpy(out, response.data(), response.size()); return ok(n);
}
CeStatus response_close(void*, std::uint64_t) { return ok(); }
CeStatus page(void* ctx, std::uint64_t, std::uint64_t, std::uint64_t* out, std::uint64_t) {
    auto& h = *static_cast<Host*>(ctx); *out = address;
    if (h.scenario.rfind("context_", 0) == 0) { out[1] = context_address; return ok(2); }
    if (h.scenario == "page_short") return ok(0);
    if (h.scenario == "stop_filter") h.stopped = true;
    return ok(1);
}
CeStatus close_scan(void* ctx, std::uint64_t) {
    auto& h = *static_cast<Host*>(ctx); ++h.closes;
    if (h.scenario == "stop_before_write") h.stopped = true;
    if (h.scenario == "close_failed") return {4, 6, 0};
    return ok();
}
std::uint32_t stop(void* ctx) { return static_cast<Host*>(ctx)->stopped ? 1 : 0; }
CeStatus log(void*, const std::uint8_t*, std::uint64_t n) { return ok(n); }
}
int main(int argc, char** argv) {
    if (argc != 2) return 2;
    Host h; h.scenario = argv[1];
    const std::array<std::uint32_t, 7> words{0x10011200, 0x10013800, 0x10042100, 0x10060000, 0x10025600, 0x10028400, 0x10086300};
    for (std::size_t i = 0; i < words.size(); ++i) h.memory[address + id1::offsets[i]] = words[i];
    h.memory[address] = 0x42C80000;
    if (h.scenario.rfind("context_", 0) == 0) {
        for (auto base_address : {address, context_address}) {
            for (int offset = -128; offset <= 128; offset += 4) h.memory[base_address + offset] = 0;
            for (std::size_t i = 0; i < words.size(); ++i) h.memory[base_address + id1::offsets[i]] = words[i];
            h.memory[base_address] = 0x42C80000;
        }
        if (h.scenario != "context_tie") h.memory[context_address + 32] = 0x3F800000;
    }
    FILETIME a{}, b{}, c{}, d{}; GetProcessTimes(GetCurrentProcess(), &a, &b, &c, &d);
    h.identity = (static_cast<std::uint64_t>(a.dwHighDateTime) << 32) | a.dwLowDateTime;
    std::wstring executable(32768, L'\0'); const auto size = GetModuleFileNameW(nullptr, executable.data(), static_cast<DWORD>(executable.size())); executable.resize(size);
    const auto folder = std::filesystem::path(executable).parent_path();
    const Json config{{"target_pid", GetCurrentProcessId()}, {"write_enabled", true}, {"write_value", 1250},
        {"monitor_interval_ms", 1}, {"scan_timeout_ms", 1000}, {"scan", {{"target_value_float", 100}}}};
    std::ofstream(folder / "cer_id1.json") << config.dump();
    CeApiV3 api{}; auto& base = api.base.base;
    base.abi_version = 3; base.struct_size = sizeof(api); base.context = &h; base.pointer_width = 8;
    base.read = read; base.write = write; base.scan_page = page; base.scan_close = close_scan;
    base.should_stop = stop; base.log = log;
    api.control = control; api.response_read = response_read; api.response_close = response_close;
    const int code = ce_script_main(&api);
    std::ifstream input(folder / ("cer_id1." + std::to_string(GetCurrentProcessId()) + ".status.json"));
    auto status = Json::parse(input);
    status["return_code"] = code; status["host_writes"] = h.writes; status["host_closes"] = h.closes;
    status["context_reads"] = h.context_reads; status["written_address"] = h.written_address;
    std::cout << status.dump() << '\n'; return 0;
}
