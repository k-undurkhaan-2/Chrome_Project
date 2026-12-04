// Build the x64 CER V3 DLL with Build-CerPoolSnapshot.ps1; launch it with
// Invoke-CerPoolSnapshot.ps1. Direct `cer cpp` compilation is also supported.
// Foreground in-process execution owns stdin. No target writes are performed.
#include "cer.hpp"
#define NOMINMAX
#include <windows.h>
#include <shellapi.h>
#pragma comment(lib, "shell32.lib")
#include <algorithm>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <limits>
#include <sstream>

namespace pool_snapshot {
namespace fs = std::filesystem;
constexpr std::uint64_t max_address = (std::numeric_limits<std::uint64_t>::max)();
constexpr std::uint64_t page_size = 8192;

std::string utf8(const std::wstring& value) {
    if (value.empty()) return {};
    const auto size = WideCharToMultiByte(CP_UTF8, WC_ERR_INVALID_CHARS, value.data(),
        static_cast<int>(value.size()), nullptr, 0, nullptr, nullptr);
    if (!size) throw std::runtime_error("Invalid Unicode input");
    std::string result(size, '\0');
    WideCharToMultiByte(CP_UTF8, WC_ERR_INVALID_CHARS, value.data(),
        static_cast<int>(value.size()), result.data(), size, nullptr, nullptr);
    return result;
}

void print(const std::string& text) {
    const auto output = GetStdHandle(STD_OUTPUT_HANDLE);
    DWORD mode = 0;
    if (GetConsoleMode(output, &mode)) {
        const auto size = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS,
            text.data(), static_cast<int>(text.size()), nullptr, 0);
        if (!size) throw std::runtime_error("Invalid UTF-8 output");
        std::wstring wide(size, L'\0');
        MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, text.data(),
            static_cast<int>(text.size()), wide.data(), size);
        DWORD written = 0;
        if (!WriteConsoleW(output, wide.data(), static_cast<DWORD>(wide.size()), &written, nullptr))
            throw std::runtime_error("Cannot write console output");
    } else {
        std::cout << text << std::flush;
        if (!std::cout) throw std::runtime_error("Cannot write standard output");
    }
}

std::string trim(const std::string& text) {
    const auto first = text.find_first_not_of(" \t\r\n");
    return first == std::string::npos ? "" : text.substr(first, text.find_last_not_of(" \t\r\n") - first + 1);
}

void check_stop(const CeApiV1& api) {
    if (api.should_stop(api.context)) throw std::runtime_error("Capture cancelled or timed out");
}

// The REPL starts jobs in the background and also reads stdin. Only a top-level,
// synchronous in-process invocation can own the interactive input stream.
void check_invocation() {
    int count = 0;
    auto args = CommandLineToArgvW(GetCommandLineW(), &count);
    if (!args) throw std::runtime_error("Cannot inspect CER invocation");
    bool script = false, inproc = false, conflicting = false;
    for (int i = 1; i < count; ++i) {
        const std::wstring arg(args[i]);
        script |= arg == L"cpp" || (arg == L"dll" && i + 1 < count && std::wstring(args[i + 1]) == L"run");
        inproc |= arg == L"--mode=inproc" ||
            (arg == L"--mode" && i + 1 < count && std::wstring(args[i + 1]) == L"inproc");
        conflicting |= arg == L"--json" || arg == L"--background" || arg == L"--commands" ||
            arg.rfind(L"--commands=", 0) == 0;
    }
    LocalFree(args);
    if (!script || !inproc || conflicting)
        throw std::runtime_error("Use Invoke-CerPoolSnapshot.ps1 or a foreground cer.exe cpp/dll run command with --mode inproc; REPL, isolated, background and --json cannot be used for interactive capture");
}

std::string input(const CeApiV1& api, const std::string& prompt) {
    check_stop(api);
    print(prompt);
    std::string line;
    DWORD mode = 0;
    const auto handle = GetStdHandle(STD_INPUT_HANDLE);
    if (GetConsoleMode(handle, &mode)) {
        // ReadConsoleW keeps Chinese paths independent of the console code page.
        std::wstring wide;
        wchar_t buffer[512];
        while (wide.empty() || wide.back() != L'\n') {
            DWORD read = 0;
            if (!ReadConsoleW(handle, buffer, 512, &read, nullptr) || !read)
                throw std::runtime_error("Input ended; no answer was inferred");
            wide.append(buffer, read);
        }
        line = utf8(wide);
    } else if (!std::getline(std::cin, line)) {
        throw std::runtime_error("Input ended; no answer was inferred");
    }
    check_stop(api);
    return trim(line);
}

std::string json(const std::string& value) {
    std::ostringstream out;
    out << '"';
    for (unsigned char c : value) {
        if (c == '"' || c == '\\') out << '\\' << c;
        else if (c < 32) out << "\\u" << std::hex << std::setw(4) << std::setfill('0') << static_cast<unsigned>(c);
        else out << c;
    }
    out << '"';
    return out.str();
}

std::string hex(std::uint64_t number) {
    std::ostringstream out;
    out << "0x" << std::uppercase << std::hex << std::setw(16) << std::setfill('0') << number;
    return out.str();
}

std::uint64_t number(const std::string& value, bool address = false) {
    auto digits = value;
    unsigned base = address ? 16 : 10;
    if (digits.rfind("0x", 0) == 0 || digits.rfind("0X", 0) == 0) {
        base = 16;
        digits.erase(0, 2);
    }
    if (digits.empty()) throw std::runtime_error("Enter an unsigned number");
    std::uint64_t result = 0;
    for (const char c : digits) {
        unsigned digit = 99;
        if (c >= '0' && c <= '9') digit = c - '0';
        if (c >= 'a' && c <= 'f') digit = c - 'a' + 10;
        if (c >= 'A' && c <= 'F') digit = c - 'A' + 10;
        if (digit >= base || result > (max_address - digit) / base)
            throw std::runtime_error("Invalid or overflowing unsigned number");
        result = result * base + digit;
    }
    return result;
}

std::uint64_t ask_number(const CeApiV1& api, const std::string& name,
    std::uint64_t fallback, bool address = false, std::uint64_t minimum = 0,
    std::uint64_t maximum = max_address) {
    for (;;) {
        const auto text = input(api, name + " [" + (address ? hex(fallback) : std::to_string(fallback)) + "]: ");
        try {
            const auto value = text.empty() ? fallback : number(text, address);
            if (value < minimum || value > maximum) throw std::runtime_error("Number is outside the allowed range");
            return value;
        } catch (const std::exception& error) { print(std::string(error.what()) + "\n"); }
    }
}

// Publish sidecars only after a flushed, complete write. Existing snapshots are
// never overwritten: every run first claims a new output directory.
void write_json(const fs::path& path, const std::string& content) {
    const auto temporary = fs::path(path.wstring() + L".pending");
    std::ofstream stream(temporary, std::ios::binary | std::ios::trunc);
    stream.exceptions(std::ios::badbit | std::ios::failbit);
    stream << content << '\n';
    stream.close();
    const auto file = CreateFileW(temporary.c_str(), GENERIC_WRITE, FILE_SHARE_READ,
        nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (file == INVALID_HANDLE_VALUE) throw std::runtime_error("Cannot flush sidecar");
    const auto flushed = FlushFileBuffers(file);
    CloseHandle(file);
    if (!flushed || !MoveFileExW(temporary.c_str(), path.c_str(), MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH))
        throw std::runtime_error("Cannot publish sidecar");
}

struct Type { const char* name; std::uint32_t code, width; };
struct Config {
    Type type = {"f32", CE_F32, 4};
    std::string value = "100";
    std::uint64_t before = 256, after = 256, start = 0, end = max_address;
    std::uint32_t alignment = 1;
    fs::path output;
};

Config configure(const CeApiV1& api) {
    Config config;
    print("Exact scan: f32 = 100 (epsilon = 0).\n");
    config.before = ask_number(api, "Window bytes before", 256, false, 0, max_address - config.type.width);
    config.after = ask_number(api, "Window bytes after", 256, false, 0, max_address - config.before - config.type.width);
    if (config.before > max_address - config.type.width || config.after > max_address - config.before - config.type.width)
        throw std::runtime_error("Window size overflows address space");
    config.alignment = static_cast<std::uint32_t>(ask_number(api, "Scan alignment (1 includes unaligned matches)", 1, false, 1, UINT32_MAX));
    config.start = ask_number(api, "Scan start, hexadecimal, inclusive", 0, true, 0, max_address - 1);
    config.end = ask_number(api, "Scan end, hexadecimal, exclusive", max_address, true, config.start + 1);
    SYSTEMTIME local{};
    GetLocalTime(&local);
    std::ostringstream date, name;
    date << std::setfill('0') << std::setw(4) << local.wYear << '-' << std::setw(2) << local.wMonth << '-' << std::setw(2) << local.wDay;
    name << "cer-pool-" << std::setfill('0') << std::setw(2) << local.wHour << std::setw(2) << local.wMinute
         << std::setw(2) << local.wSecond << '-' << GetCurrentProcessId() << '-' << GetTickCount64();
    const auto fallback = fs::path("reports") / date.str() / name.str();
    const auto path = input(api, "New output directory [" + fallback.generic_u8string() + "]: ");
    config.output = fs::absolute(path.empty() ? fallback : fs::u8path(path)).lexically_normal();
    fs::create_directories(config.output.parent_path());
    if (!fs::create_directory(config.output)) throw std::runtime_error("Output directory already exists; choose a new directory");
    return config;
}

struct Scan {
    const CeApiV1& api;
    std::uint64_t handle = 0;
    ~Scan() { if (handle) api.scan_close(api.context, handle); }
};

void save_pool(const CeApiV1& api, const Config& config, std::uint64_t handle, std::uint64_t count) {
    const auto pending = config.output / "initial-pool.bin.pending";
    std::ofstream out(pending, std::ios::binary | std::ios::trunc);
    out.exceptions(std::ios::badbit | std::ios::failbit);
    std::uint64_t previous = 0;
    std::vector<std::uint64_t> addresses(static_cast<std::size_t>(page_size));
    for (std::uint64_t offset = 0; offset < count;) {
        check_stop(api);
        const auto capacity = (std::min)(page_size, count - offset);
        const auto status = api.scan_page(api.context, handle, offset, addresses.data(), capacity);
        cer::check(status);
        if (status.transferred != capacity) throw std::runtime_error("Initial pool page is incomplete");
        for (std::size_t i = 0; i < capacity; ++i) {
            const auto address = addresses[i];
            if ((offset || i) && address <= previous) throw std::runtime_error("Initial pool is not strictly ordered");
            out.write(reinterpret_cast<const char*>(&address), sizeof(address));
            previous = address;
        }
        offset += capacity;
    }
    out.close();
    fs::rename(pending, config.output / "initial-pool.bin");
}

// Search persisted discovery data, so annotation never needs another target read.
bool contains(const Config& config, std::uint64_t count, std::uint64_t address) {
    const auto stride = 8ULL;
    const auto path = config.output / "initial-pool.bin";
    if (count > static_cast<std::uint64_t>((std::numeric_limits<std::streamoff>::max)()) / stride ||
        fs::file_size(path) != count * stride) throw std::runtime_error("Initial pool size mismatch");
    std::ifstream file(path, std::ios::binary);
    file.exceptions(std::ios::badbit | std::ios::failbit);
    std::uint64_t low = 0, high = count;
    while (low < high) {
        const auto middle = low + (high - low) / 2;
        file.seekg(static_cast<std::streamoff>(middle * stride));
        std::uint64_t found = 0;
        file.read(reinterpret_cast<char*>(&found), sizeof(found));
        if (found == address) return true;
        if (found < address) low = middle + 1; else high = middle;
    }
    return false;
}

int run(const CeApiV3& api) {
    check_invocation();
    const auto& base = api.base.base;
    // ABI V3 predates native region metadata. Probe the actual operation rather
    // than accepting an ABI/version number as proof of this newer capability.
    // An empty range list performs no target-memory query. The snapshot itself
    // owns the observations for all windows, including intersecting boundaries.
    std::string capability;
    try {
        capability = cer::query_regions(api, {});
    } catch (const std::exception& error) {
        throw std::runtime_error(std::string("BLOCKED_BY_CER_REGION_METADATA_CONTRACT: ") +
            "CER must support regions-query and V3 candidate-window region observations. " + error.what());
    }
    print("Full initial candidate pool + candidate-windows capture\n"
          "One exact scan; all matches; one fixed frame with native region metadata.\n"
          "Ground truth is requested AFTER capture.\n");
    const auto config = configure(base);
    const auto output = config.output.generic_u8string();
    print("Output: " + output + "\n");
    const std::string config_json = "{\"value_type\":" + json(config.type.name) + ",\"value\":" + json(config.value) +
        ",\"mode\":\"exact\",\"epsilon\":0,\"alignment\":" + std::to_string(config.alignment) +
        ",\"start\":" + json(hex(config.start)) + ",\"end\":" + json(hex(config.end)) +
        ",\"before\":" + std::to_string(config.before) + ",\"after\":" + std::to_string(config.after) + "}";
    const std::string prefix = "{\"schema\":\"cer-initial-pool/v2\",\"scan_request\":" + config_json +
        ",\"pool_file\":\"initial-pool.bin\",\"pool_encoding\":\"little-endian u64 addresses, no header\",\"value_width\":" +
        std::to_string(config.type.width) + ",\"snapshot\":\"windows.cersnap\",\"annotation\":\"annotation.json\","
        "\"required_snapshot_version\":3,\"region_metadata\":{\"source\":\"snapshot-frame\",\"frame\":0,"
        "\"bounds\":\"[base,base+size)\",\"raw_fields\":[\"state\",\"protect\",\"type\",\"allocation_base\",\"allocation_protect\"],"
        "\"validity\":\"win32.valid_fields\",\"completeness\":\"stats.region_metadata_complete\","
        "\"query\":\"region_query\"}";
    bool captured = false;
    try {
        write_json(config.output / "region-capability.json", capability);
        write_json(config.output / "capture.json", prefix + ",\"status\":\"scanning\"}");
        Scan scan{base};
        CeScanSpec spec{};
        spec.value_type = config.type.code;
        spec.mode = CE_EXACT;
        spec.start = config.start;
        spec.end = config.end;
        spec.alignment = config.alignment;
        spec.value = reinterpret_cast<const std::uint8_t*>(config.value.data());
        spec.value_length = config.value.size();
        print("Scanning all eligible addresses...\n");
        const auto status = base.scan_begin(base.context, &spec, &scan.handle);
        // CER status 6 retains a usable but incomplete discovery generation.
        if (status.code != 6) cer::check(status);
        const auto count = status.transferred;
        const bool discovery_complete = status.code == 0;
        write_json(config.output / "scan.json", "{\"status_code\":" + std::to_string(status.code) +
            ",\"initial_candidates\":" + std::to_string(count) +
            ",\"discovery_complete\":" + (discovery_complete ? "true" : "false") + "}");
        print("Initial candidates: " + std::to_string(count) + "; discovery complete: " + (discovery_complete ? "yes\n" : "NO\n"));
        save_pool(base, config, scan.handle, count);
        write_json(config.output / "capture.json", prefix + ",\"status\":\"capturing\",\"initial_candidates\":" + std::to_string(count) + "}");
        const auto request = "{\"output\":" + json((config.output / "windows.cersnap").generic_u8string()) +
            ",\"mode\":\"candidate-windows\",\"sampling\":\"fixed\",\"source\":{\"kind\":\"current-scan\"},\"frames\":1,\"before\":" +
            std::to_string(config.before) + ",\"after\":" + std::to_string(config.after) + "}";
        write_json(config.output / "snapshot-request.json", request);
        print("Saving candidate-windows and intersecting native regions for every initial candidate...\n");
        const auto result = cer::capture_snapshot(api.base, request, scan.handle);
        if (result.frames_written != 1 || result.total_frames != 1 || result.records != count)
            throw std::runtime_error("Snapshot frame/count does not cover the initial pool");
        const bool complete = discovery_complete && result.complete != 0;
        write_json(config.output / "capture.json", prefix + ",\"status\":\"captured\",\"initial_candidates\":" +
            std::to_string(count) + ",\"captured_candidates\":" + std::to_string(result.records) +
            ",\"discovery_complete\":" + (discovery_complete ? "true" : "false") +
            ",\"complete\":" + (complete ? "true" : "false") + "}");
        captured = true;
        cer::check(base.scan_close(base.context, scan.handle));
        scan.handle = 0;
        const auto annotation_prefix = "{\"schema\":\"cer-ground-truth/v1\",\"snapshot\":\"windows.cersnap\",\"frame\":0,\"value_type\":" +
            json(config.type.name) + ",\"source\":\"operator\",\"other_candidates\":\"unlabeled\"";
        write_json(config.output / "annotation.json", annotation_prefix + ",\"status\":\"pending\",\"ground_truth_address\":null}");
        print("Capture finished. " + std::to_string(count) + " candidate windows saved.\n");
        print("Region bounds, state/protect/type and allocation properties are stored in the snapshot frame.\n"
              "Use win32.valid_fields before consuming raw fields; inspect region_query for timing and gaps.\n");
        if (!complete) print("INCOMPLETE: discovery, window bytes or region metadata are incomplete. Inspect frame statistics, validity masks and region_query errors.\n");
        std::uint64_t truth = 0;
        for (;;) {
            const auto value = input(base, "Known ground-truth address (hexadecimal, with or without 0x): ");
            try {
                truth = number(value, true);
                if (truth == 0 || truth == max_address || (base.pointer_width == 4 && truth > UINT32_MAX))
                    throw std::runtime_error("Address is not valid for the target pointer width");
                break;
            } catch (const std::exception& error) { print(std::string(error.what()) + "\n"); }
        }
        const bool in_pool = contains(config, count, truth);
        const auto key = "address:" + hex(truth).substr(2) + ":" + (config.type.code < 10 ? "0" : "") + std::to_string(config.type.code);
        write_json(config.output / "annotation.json", annotation_prefix + ",\"status\":\"labeled\",\"label\":\"positive\",\"ground_truth_address\":" +
            json(hex(truth)) + ",\"in_initial_pool\":" + (in_pool ? "true" : "false") +
            ",\"candidate_key\":" + (in_pool ? json(key) : "null") + "}");
        print("Ground truth saved separately: " + hex(truth) + "; in initial pool: " + (in_pool ? "yes\n" : "NO (no candidate was inserted)\n") +
            "Dataset: " + output + "\n");
        return complete ? 0 : 1;
    } catch (const std::exception& error) {
        if (!captured) {
            try { write_json(config.output / "capture.json", prefix + ",\"status\":\"failed\",\"error\":" + json(error.what()) + "}"); }
            catch (...) { /* Preserve the original failure and any published CER frames. */ }
        }
        print("Stopped: " + std::string(error.what()) + "\nSaved files: " + output + "\n");
        throw;
    }
}
} // namespace pool_snapshot

CER_ENTRY_V3(pool_snapshot::run)
