#pragma once
// Shared four-byte pool capture; no interactive input or target-memory writes.
// SPDX-License-Identifier: GPL-3.0-only
#include "cer.hpp"
#define NOMINMAX
#include <windows.h>
#include <shellapi.h>
#include <bcrypt.h>
#pragma comment(lib, "shell32.lib")
#pragma comment(lib, "bcrypt.lib")
#include <algorithm>
#include <array>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <functional>
#include <limits>
#include <sstream>
#include "vendor/nlohmann/json.hpp"

namespace pool_snapshot {
namespace fs = std::filesystem;
constexpr std::uint64_t max_address = (std::numeric_limits<std::uint64_t>::max)();
constexpr std::uint64_t page_size = 8192;
using Json = nlohmann::json;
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

std::string trim(const std::string& text) {
    const auto first = text.find_first_not_of(" \t\r\n");
    return first == std::string::npos ? "" : text.substr(first, text.find_last_not_of(" \t\r\n") - first + 1);
}

void check_stop(const CeApiV1& api) {
    if (api.should_stop(api.context)) throw std::runtime_error("Capture cancelled or timed out");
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

// Publish sidecars only after a flushed, complete write. Existing snapshots are
// never overwritten: every run first claims a new output directory.
void publish_file(const fs::path& temporary, const fs::path& path) {
    const auto file = CreateFileW(temporary.c_str(), GENERIC_WRITE, FILE_SHARE_READ,
        nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (file == INVALID_HANDLE_VALUE) throw std::runtime_error("SAVE_FAILED: cannot open result for flushing");
    const auto flushed = FlushFileBuffers(file);
    CloseHandle(file);
    if (!flushed || !MoveFileExW(temporary.c_str(), path.c_str(), MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH))
        throw std::runtime_error("SAVE_FAILED: cannot durably publish result");
}

void write_json(const fs::path& path, const std::string& content) {
    const auto temporary = fs::path(path.wstring() + L".pending");
    std::ofstream stream(temporary, std::ios::binary | std::ios::trunc);
    stream.exceptions(std::ios::badbit | std::ios::failbit);
    stream << content << '\n';
    stream.close();
    publish_file(temporary, path);
}

struct Type { const char* name; std::uint32_t code, width; };
struct Config {
    Type type = {"f32", CE_F32, 4};
    std::string value = "100";
    std::uint64_t before = 256, after = 256, start = 0, end = max_address;
    std::uint32_t alignment = 1;
    fs::path output, cer_executable;
    std::uint32_t expected_pid = 0;
    std::uint64_t expected_creation_time = 0;
    std::array<std::uint8_t, 4> expected_value{0, 0, 0xc8, 0x42};
    Json provenance;
};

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
            const auto limit = api.pointer_width == 4 ? std::uint64_t{UINT32_MAX} : max_address;
            if (address < config.before || address > limit || config.type.width - 1 > limit - address ||
                config.type.width > max_address - address || config.after > limit - address - (config.type.width - 1) ||
                config.after > max_address - address - config.type.width)
                throw std::runtime_error("ADDRESS_OVERFLOW: candidate window exceeds the target address space");
            out.write(reinterpret_cast<const char*>(&address), sizeof(address));
            previous = address;
        }
        offset += capacity;
    }
    out.close();
    publish_file(pending, config.output / "initial-pool.bin");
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

std::string byte_hex(const std::uint8_t* data, std::size_t size) {
    constexpr char digits[] = "0123456789abcdef";
    std::string value(size * 2, '0');
    for (std::size_t i = 0; i < size; ++i) {
        value[i * 2] = digits[data[i] >> 4];
        value[i * 2 + 1] = digits[data[i] & 15];
    }
    return value;
}

std::string sha256(const fs::path& path, const CeApiV1* api = nullptr) {
    struct Hash {
        BCRYPT_ALG_HANDLE algorithm = nullptr;
        BCRYPT_HASH_HANDLE handle = nullptr;
        ~Hash() { if (handle) BCryptDestroyHash(handle); if (algorithm) BCryptCloseAlgorithmProvider(algorithm, 0); }
    } hash;
    if (BCryptOpenAlgorithmProvider(&hash.algorithm, BCRYPT_SHA256_ALGORITHM, nullptr, 0) < 0 ||
        BCryptCreateHash(hash.algorithm, &hash.handle, nullptr, 0, nullptr, 0, 0) < 0)
        throw std::runtime_error("FILE_VALIDATION_FAILED: cannot initialize SHA-256");
    std::ifstream file(path, std::ios::binary);
    if (!file) throw std::runtime_error("FILE_VALIDATION_FAILED: cannot open " + path.generic_u8string());
    std::array<std::uint8_t, 65536> buffer{};
    for (;;) {
        if (api) check_stop(*api);
        file.read(reinterpret_cast<char*>(buffer.data()), buffer.size());
        if (BCryptHashData(hash.handle, buffer.data(), static_cast<ULONG>(file.gcount()), 0) < 0)
            throw std::runtime_error("FILE_VALIDATION_FAILED: cannot hash result");
        if (file.eof()) break;
        if (!file) throw std::runtime_error("FILE_VALIDATION_FAILED: cannot read result");
    }
    std::array<std::uint8_t, 32> digest{};
    if (BCryptFinishHash(hash.handle, digest.data(), static_cast<ULONG>(digest.size()), 0) < 0)
        throw std::runtime_error("FILE_VALIDATION_FAILED: cannot finalize SHA-256");
    return byte_hex(digest.data(), digest.size());
}

Json read_json(const fs::path& path) {
    if (fs::file_size(path) > 16 * 1024 * 1024)
        throw std::runtime_error("FILE_VALIDATION_FAILED: oversized JSON metadata");
    std::ifstream file(path, std::ios::binary);
    if (!file) throw std::runtime_error("FILE_VALIDATION_FAILED: cannot open metadata");
    return Json::parse(file);
}

std::uint64_t unsigned_field(const Json& value, const char* key) {
    const auto& item = value.at(key);
    if (!item.is_number_unsigned()) throw std::runtime_error(std::string("Invalid unsigned field: ") + key);
    return item.get<std::uint64_t>();
}

fs::path member(const fs::path& directory, const std::string& name) {
    const auto leaf = fs::u8path(name);
    if (name.empty() || leaf.has_parent_path() || leaf.has_root_path() || name == "." || name == "..")
        throw std::runtime_error("FILE_VALIDATION_FAILED: invalid snapshot member");
    const auto result = directory / leaf;
    const auto attributes = GetFileAttributesW(result.c_str());
    if (attributes == INVALID_FILE_ATTRIBUTES || (attributes & FILE_ATTRIBUTE_REPARSE_POINT))
        throw std::runtime_error("FILE_VALIDATION_FAILED: missing or redirected snapshot member");
    return result;
}

std::wstring quote_argument(const std::wstring& value) {
    std::wstring result = L"\"";
    std::size_t slashes = 0;
    for (wchar_t c : value) {
        if (c == L'\\') { ++slashes; continue; }
        result.append(slashes * (c == L'\"' ? 2 : 1), L'\\');
        slashes = 0;
        if (c == L'\"') result += L'\\';
        result += c;
    }
    result.append(slashes * 2, L'\\');
    return result + L'\"';
}

// The public ABI has no offline verifier callback. Run the same CER executable's
// read-only verifier without attaching to a process or sharing interactive stdin.
void verify_snapshot(const CeApiV1& api, const fs::path& output, const fs::path& cer_executable) {
    struct Handle {
        HANDLE value = INVALID_HANDLE_VALUE;
        ~Handle() { if (value && value != INVALID_HANDLE_VALUE) CloseHandle(value); }
    } log, input_handle, process, thread, job;
    SECURITY_ATTRIBUTES security{sizeof(security), nullptr, TRUE};
    log.value = CreateFileW((output / "snapshot-verification.log").c_str(), GENERIC_WRITE,
        FILE_SHARE_READ, &security, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);
    input_handle.value = CreateFileW(L"NUL", GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE,
        &security, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (log.value == INVALID_HANDLE_VALUE || input_handle.value == INVALID_HANDLE_VALUE)
        throw std::runtime_error("SAVE_FAILED: cannot create snapshot verification receipt");
    SIZE_T bytes = 0;
    InitializeProcThreadAttributeList(nullptr, 1, 0, &bytes);
    struct Attributes {
        std::vector<std::uint8_t> bytes;
        LPPROC_THREAD_ATTRIBUTE_LIST list = nullptr;
        ~Attributes() { if (list) DeleteProcThreadAttributeList(list); }
    } attributes;
    attributes.bytes.resize(bytes);
    const auto list = reinterpret_cast<LPPROC_THREAD_ATTRIBUTE_LIST>(attributes.bytes.data());
    if (!InitializeProcThreadAttributeList(list, 1, 0, &bytes))
        throw std::runtime_error("Cannot initialize verifier handle list");
    attributes.list = list;
    HANDLE inherited[] = {log.value, input_handle.value};
    if (!UpdateProcThreadAttribute(list, 0, PROC_THREAD_ATTRIBUTE_HANDLE_LIST, inherited, sizeof(inherited), nullptr, nullptr))
        throw std::runtime_error("Cannot restrict verifier handle inheritance");
    STARTUPINFOEXW startup{};
    startup.StartupInfo.cb = sizeof(startup);
    startup.StartupInfo.dwFlags = STARTF_USESTDHANDLES;
    startup.StartupInfo.hStdOutput = startup.StartupInfo.hStdError = log.value;
    startup.StartupInfo.hStdInput = input_handle.value;
    startup.lpAttributeList = list;
    auto executable = cer_executable.wstring();
    if (executable.empty()) {
        executable.resize(32768, L'\0');
        const auto length = GetModuleFileNameW(nullptr, executable.data(), static_cast<DWORD>(executable.size()));
        if (!length || length >= executable.size()) throw std::runtime_error("Cannot locate the running CER executable");
        executable.resize(length);
    }
    auto command = quote_argument(executable) + L" --json snapshot verify " + quote_argument((output / "windows.cersnap").wstring());
    // The isolated host may be terminated by CER. Closing its job handle must
    // also reap this offline verifier instead of leaving an orphan child.
    job.value = CreateJobObjectW(nullptr, nullptr);
    JOBOBJECT_EXTENDED_LIMIT_INFORMATION limits{};
    limits.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
    if (!job.value || !SetInformationJobObject(job.value, JobObjectExtendedLimitInformation, &limits, sizeof(limits)))
        throw std::runtime_error("Cannot contain snapshot verifier lifetime");
    PROCESS_INFORMATION information{};
    if (!CreateProcessW(executable.c_str(), command.data(), nullptr, nullptr, TRUE,
        CREATE_NO_WINDOW | CREATE_SUSPENDED | EXTENDED_STARTUPINFO_PRESENT, nullptr, nullptr, &startup.StartupInfo, &information))
        throw std::runtime_error("Cannot start CER snapshot verifier; Win32=" + std::to_string(GetLastError()));
    process.value = information.hProcess;
    thread.value = information.hThread;
    if (!AssignProcessToJobObject(job.value, process.value) || ResumeThread(thread.value) == static_cast<DWORD>(-1)) {
        TerminateProcess(process.value, 1);
        WaitForSingleObject(process.value, 5000);
        throw std::runtime_error("Cannot start contained snapshot verifier");
    }
    for (;;) {
        const auto wait = WaitForSingleObject(process.value, 100);
        if (wait == WAIT_OBJECT_0) break;
        if (wait == WAIT_FAILED || api.should_stop(api.context)) {
            TerminateProcess(process.value, 1);
            WaitForSingleObject(process.value, 5000);
            throw std::runtime_error("Snapshot verification cancelled or wait failed");
        }
    }
    DWORD code = 0;
    if (!GetExitCodeProcess(process.value, &code) || !FlushFileBuffers(log.value))
        throw std::runtime_error("SAVE_FAILED: cannot retain verifier result");
    if (code != 0)
        throw std::runtime_error("FILE_VALIDATION_FAILED: CER snapshot integrity/structure check failed; see snapshot-verification.log");
}

void read_exact(std::ifstream& file, void* data, std::size_t size) {
    if (!file.read(static_cast<char*>(data), static_cast<std::streamsize>(size)))
        throw std::runtime_error("FILE_VALIDATION_FAILED: truncated or unreadable binary result");
}

// Candidate addresses are ordered. Keep just one payload block in memory while
// joining the two persisted observations, including values split across blocks.
struct WindowReader {
    std::ifstream blocks, data, valid;
    std::uint64_t start = 0, end = 0;
    Json interval;
    std::vector<std::uint8_t> payload, mask;
    explicit WindowReader(const fs::path& directory)
        : blocks(member(directory, "blocks.jsonl"), std::ios::binary),
          data(member(directory, "data.bin"), std::ios::binary),
          valid(member(directory, "valid.bin"), std::ios::binary) {}
    void next() {
        std::string line;
        if (!std::getline(blocks, line) || line.size() > 16 * 1024 * 1024)
            throw std::runtime_error("FILE_VALIDATION_FAILED: missing or oversized block description");
        const auto block = Json::parse(line);
        start = number(block.at("base").get<std::string>(), true);
        const auto length = unsigned_field(block, "length");
        if (!length || length > 64 * 1024 * 1024 || length > max_address - start)
            throw std::runtime_error("FILE_VALIDATION_FAILED: invalid payload block bounds");
        end = start + length;
        payload.resize(static_cast<std::size_t>(length));
        mask.resize(static_cast<std::size_t>((length + 7) / 8));
        const auto data_offset = unsigned_field(block, "data_offset");
        const auto valid_offset = unsigned_field(block, "valid_offset");
        const auto stream_limit = static_cast<std::uint64_t>((std::numeric_limits<std::streamoff>::max)());
        if (data_offset > stream_limit || valid_offset > stream_limit)
            throw std::runtime_error("FILE_VALIDATION_FAILED: block file offset overflow");
        data.seekg(static_cast<std::streamoff>(data_offset));
        valid.seekg(static_cast<std::streamoff>(valid_offset));
        read_exact(data, payload.data(), payload.size());
        read_exact(valid, mask.data(), mask.size());
        interval = {{"base", block.at("base")}, {"length", length},
            {"started_us", block.at("started_us")}, {"finished_us", block.at("finished_us")}};
    }
    Json scalar(std::uint64_t address, std::array<std::uint8_t, 4>& bytes, std::array<std::uint8_t, 4>& validity) {
        Json intervals = Json::array();
        for (std::size_t i = 0; i < bytes.size(); ++i) {
            const auto at = address + i;
            while (at >= end) next();
            if (at < start) throw std::runtime_error("POOL_SELECTION_MISMATCH: selected value has no payload coverage");
            const auto offset = static_cast<std::size_t>(at - start);
            bytes[i] = payload[offset];
            validity[i] = (mask[offset / 8] >> (offset % 8)) & 1;
            if (intervals.empty() || intervals.back() != interval) intervals.push_back(interval);
        }
        return intervals;
    }
};

Json inspect_dataset(const CeApiV1& api, const Config& config, std::uint64_t count,
    const Json& scan_metadata, const std::string& pool_hash) {
    verify_snapshot(api, config.output, config.cer_executable);
    if (sha256(config.output / "initial-pool.bin", &api) != pool_hash)
        throw std::runtime_error("FILE_VALIDATION_FAILED: initial pool checksum changed");
    const auto root = config.output / "windows.cersnap";
    const auto manifest = read_json(member(root, "manifest.json"));
    if (manifest.at("version") != 3 || manifest.at("frames").size() != 1 ||
        manifest.at("request").at("mode") != "candidate-windows" || manifest.at("request").at("sampling") != "fixed" ||
        manifest.at("request").at("source").at("kind") != "current-scan" ||
        manifest.at("request").at("before") != config.before || manifest.at("request").at("after") != config.after)
        throw std::runtime_error("SNAPSHOT_CONTRACT_MISMATCH: unexpected frame count/version/selection request");
    const auto directory = member(root, manifest.at("frames").at(0).at("directory").get<std::string>());
    const auto frame = read_json(member(directory, "frame.json"));
    for (const auto key : {"pid", "creation_time", "pointer_width"}) {
        if (manifest.at("identity").at(key) != scan_metadata.at(key) || frame.at("scan").at(key) != scan_metadata.at(key))
            throw std::runtime_error(std::string("PROCESS_IDENTITY_MISMATCH: ") + key);
    }
    if (scan_metadata.at("pointer_width") != api.pointer_width || frame.at("scan") != scan_metadata)
        throw std::runtime_error("SNAPSHOT_CONTRACT_MISMATCH: scan provenance changed");
    if (scan_metadata.at("value_type") != config.type.name || scan_metadata.at("width") != config.type.width)
        throw std::runtime_error("SCAN_CONTRACT_MISMATCH: scan value type differs");
    const auto& stats = frame.at("stats");
    const bool discovery_complete = stats.at("discovery_complete").get<bool>();
    const bool capture_complete = stats.at("capture_complete").get<bool>();
    const bool region_complete = stats.at("region_metadata_complete").get<bool>();
    const auto limit = static_cast<std::uint64_t>((std::numeric_limits<std::streamoff>::max)());
    if (unsigned_field(stats, "records") != count || count > limit / 48 ||
        fs::file_size(config.output / "initial-pool.bin") != count * 8 ||
        fs::file_size(member(directory, "selection.bin")) != count * 48 ||
        fs::file_size(member(directory, "discovery.bin")) != count * 12)
        throw std::runtime_error("POOL_SELECTION_MISMATCH: candidate count or file length differs");
    std::ifstream pool(config.output / "initial-pool.bin", std::ios::binary);
    std::ifstream selection(member(directory, "selection.bin"), std::ios::binary);
    std::ifstream discovery(member(directory, "discovery.bin"), std::ios::binary);
    WindowReader windows(directory);
    const auto temporary = config.output / "value-observations.jsonl.pending";
    std::ofstream observations(temporary, std::ios::binary | std::ios::trunc);
    observations.exceptions(std::ios::badbit | std::ios::failbit);
    std::uint64_t changed = 0, unchanged = 0, unknown = 0, previous = 0;
    for (std::uint64_t index = 0; index < count; ++index) {
        check_stop(api);
        std::uint64_t address = 0, original_address = 0;
        std::array<std::uint64_t, 6> selected{};
        std::array<std::uint8_t, 4> original{}, sampled{}, validity{};
        read_exact(pool, &address, sizeof(address));
        read_exact(selection, selected.data(), sizeof(selected));
        read_exact(discovery, &original_address, sizeof(original_address));
        read_exact(discovery, original.data(), original.size());
        if ((index && address <= previous) || selected[0] != address || original_address != address ||
            selected[1] != config.type.code || selected[2] != 4 || selected[3] != max_address ||
            address < config.before || selected[4] != address - config.before ||
            selected[5] != config.before + 4 + config.after)
            throw std::runtime_error("POOL_SELECTION_MISMATCH: candidate address/type/window differs");
        if (original != config.expected_value)
            throw std::runtime_error("SCAN_CONTRACT_MISMATCH: discovery bytes differ from the exact query");
        previous = address;
        const auto intervals = windows.scalar(address, sampled, validity);
        const bool readable = std::all_of(validity.begin(), validity.end(), [](auto value) { return value == 1; });
        const auto state = !readable ? "unknown" : original == sampled ? "unchanged" : "changed";
        if (!readable) ++unknown; else if (original == sampled) ++unchanged; else ++changed;
        const Json row = {{"address", hex(address)}, {"value_type", config.type.name},
            {"discovery", {{"bytes", byte_hex(original.data(), original.size())},
                {"started_us", scan_metadata.at("started_us")}, {"finished_us", scan_metadata.at("finished_us")}}},
            {"captured", {{"bytes", byte_hex(sampled.data(), sampled.size())},
                {"valid", byte_hex(validity.data(), validity.size())}, {"intervals", intervals}}}, {"change_status", state}};
        observations << row.dump() << '\n';
    }
    observations.close();
    publish_file(temporary, config.output / "value-observations.jsonl");
    return {{"discovery_complete", discovery_complete}, {"capture_complete", capture_complete},
        {"region_metadata_complete", region_complete}, {"initial_pool_sha256", pool_hash},
        {"validation", {{"snapshot_verified", true}, {"pool_selection_consistent", true}, {"process_identity_matched", true}}},
        {"value_observations", {{"file", "value-observations.jsonl"},
            {"sha256", sha256(config.output / "value-observations.jsonl", &api)}, {"changed", changed},
            {"unchanged", unchanged}, {"unknown", unknown}, {"affects_completeness", false}}}};
}

std::string probe_regions(const CeApiV3& api) {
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
    return capability;
}

using Logger = std::function<void(const std::string&)>;
using Annotator = std::function<void(Json&, const Json&, std::uint64_t, const std::string&)>;

int collect_configured(const CeApiV3& api, const Config& config, const std::string& capability,
    const Logger& log, const Annotator& annotate = {}) {
    const auto& base = api.base.base;
    const auto output = config.output.generic_u8string();
    log("Output: " + output + "\n");
    Json capture = {{"schema", "cer-initial-pool/v3"},
        {"scan_request", {{"value_type", config.type.name}, {"value", config.value}, {"mode", "exact"},
            {"epsilon", 0}, {"alignment", config.alignment}, {"start", hex(config.start)}, {"end", hex(config.end)},
            {"before", config.before}, {"after", config.after}}},
        {"pool_file", "initial-pool.bin"}, {"pool_encoding", "little-endian u64 addresses, no header"},
        {"value_width", config.type.width}, {"snapshot", "windows.cersnap"}, {"annotation", "annotation.json"},
        {"operation", "operation.json"}, {"required_snapshot_version", 3},
        {"region_metadata", {{"source", "snapshot-frame"}, {"frame", 0}, {"bounds", "[base,base+size)"},
            {"raw_fields", {"state", "protect", "type", "allocation_base", "allocation_protect"}},
            {"validity", "win32.valid_fields"}, {"completeness", "stats.region_metadata_complete"}, {"query", "region_query"}}}};
    if (!config.provenance.is_null()) {
        capture["module"] = "module2";
        capture["provenance"] = config.provenance;
    }
    bool captured = false;
    std::string phase = "scanning";
    const auto operation = [&](const char* status, const std::string& error = "") {
        Json record = {{"schema", "cer-pool-operation/v1"}, {"status", status}, {"phase", phase},
            {"capture_published", captured}, {"capture", "capture.json"}, {"annotation", "annotation.json"}};
        if (!error.empty()) record["error"] = error;
        write_json(config.output / "operation.json", record.dump());
    };
    try {
        operation("RUNNING");
        write_json(config.output / "region-capability.json", capability);
        capture["status"] = "SCANNING";
        write_json(config.output / "capture.json", capture.dump());
        Scan scan{base};
        CeScanSpec spec{};
        spec.value_type = config.type.code;
        spec.mode = CE_EXACT;
        spec.start = config.start;
        spec.end = config.end;
        spec.alignment = config.alignment;
        spec.value = reinterpret_cast<const std::uint8_t*>(config.value.data());
        spec.value_length = config.value.size();
        log("Scanning all eligible addresses...\n");
        const auto status = base.scan_begin(base.context, &spec, &scan.handle);
        // CER status 6 retains a usable but incomplete discovery generation.
        if (status.code != 6) cer::check(status);
        const auto count = status.transferred;
        if (!scan.handle) throw std::runtime_error("SCAN_CONTRACT_MISMATCH: no retained scan generation");
        const auto scan_report = Json::parse(cer::control(api,
            Json({{"operation", "scan-stats"}, {"handle", scan.handle}}).dump()));
        if (unsigned_field(scan_report.at("stats"), "matches") != count)
            throw std::runtime_error("SCAN_CONTRACT_MISMATCH: candidate count differs from scan statistics");
        const auto& identity = scan_report.at("metadata");
        if (config.expected_pid && (identity.at("pid") != config.expected_pid ||
            identity.at("creation_time") != config.expected_creation_time || identity.at("pointer_width") != base.pointer_width))
            throw std::runtime_error("PROCESS_IDENTITY_MISMATCH: configured target differs from scan target");
        const bool discovery_complete = status.code == 0 && scan_report.at("stats").at("complete").get<bool>();
        const Json scan_record = {{"status_code", status.code}, {"initial_candidates", count},
            {"discovery_complete", discovery_complete}, {"native", scan_report}};
        write_json(config.output / "scan.json", scan_record.dump());
        log("Initial candidates: " + std::to_string(count) + "; discovery complete: " + (discovery_complete ? "yes\n" : "NO\n"));
        save_pool(base, config, scan.handle, count);
        const auto pool_hash = sha256(config.output / "initial-pool.bin", &base);
        capture["status"] = "CAPTURING";
        capture["initial_candidates"] = count;
        capture["discovery_complete"] = discovery_complete;
        write_json(config.output / "capture.json", capture.dump());
        phase = "capturing";
        operation("RUNNING");
        const auto request = "{\"output\":" + json((config.output / "windows.cersnap").generic_u8string()) +
            ",\"mode\":\"candidate-windows\",\"sampling\":\"fixed\",\"source\":{\"kind\":\"current-scan\"},\"frames\":1,\"before\":" +
            std::to_string(config.before) + ",\"after\":" + std::to_string(config.after) + "}";
        write_json(config.output / "snapshot-request.json", request);
        log("Saving candidate-windows and intersecting native regions for every initial candidate...\n");
        const auto result = cer::capture_snapshot(api.base, request, scan.handle);
        if (result.frames_written != 1 || result.total_frames != 1 || result.records != count)
            throw std::runtime_error("POOL_SELECTION_MISMATCH: snapshot frame/count does not cover the initial pool");
        cer::check(base.scan_close(base.context, scan.handle));
        scan.handle = 0;
        phase = "validating";
        operation("RUNNING");
        log("Verifying saved files, process identity and every pool/selection address...\n");
        capture.update(inspect_dataset(base, config, count, scan_report.at("metadata"), pool_hash));
        const bool frame_complete = capture.at("discovery_complete").get<bool>() &&
            capture.at("capture_complete").get<bool>() && capture.at("region_metadata_complete").get<bool>();
        if ((result.complete != 0) != frame_complete)
            throw std::runtime_error("SNAPSHOT_CONTRACT_MISMATCH: native and persisted completeness disagree");
        capture["discovery_complete"] = discovery_complete && capture.at("discovery_complete").get<bool>();
        capture["complete"] = discovery_complete && frame_complete;
        capture["eligible_for_complete_pool_evaluation"] = capture.at("discovery_complete");
        capture["status"] = "CAPTURED";
        capture["captured_candidates"] = result.records;
        write_json(config.output / "capture.json", capture.dump());
        captured = true;
        phase = "annotation";
        Json annotation = {{"schema", "cer-ground-truth/v2"}, {"snapshot", "windows.cersnap"}, {"frame", 0},
            {"value_type", config.type.name}, {"source", "operator"}, {"other_candidates", "unlabeled"},
            {"status", "pending"}, {"ground_truth_address", nullptr}, {"recall_status", "unassessed"}};
        write_json(config.output / "annotation.json", annotation.dump());
        operation("AWAITING_ANNOTATION");
        log("Capture finished. " + std::to_string(count) + " candidate windows saved.\n");
        for (const auto field : {"discovery_complete", "capture_complete", "region_metadata_complete"})
            log(std::string(field) + "=" + capture.at(field).dump() + "\n");
        if (!capture.at("discovery_complete").get<bool>())
            log("Partial discovery: this dataset is not eligible for complete-pool evaluation.\n");
        if (!capture.at("capture_complete").get<bool>())
            log("Some requested window bytes are unreadable. Use byte validity and the fields required by your analysis.\n");
        if (!capture.at("region_metadata_complete").get<bool>())
            log("Some region intervals are unconfirmed. Retain query errors and do not infer missing attributes.\n");
        log("Value observations: " + capture.at("value_observations").dump() + "\n");
        if (!annotate) return 0; // The isolated launcher owns annotation after host exit.
        annotate(annotation, capture, count, pool_hash);
        write_json(config.output / "annotation.json", annotation.dump());
        operation("COMPLETED");
        log("Annotation status: " + annotation.at("status").get<std::string>() +
            "; recall: " + annotation.at("recall_status").get<std::string>() + "\nDataset: " + output + "\n");
        return 0; // Published partial data, missing labels and recall misses are not execution failures.
    } catch (const std::exception& error) {
        try { operation("FAILED", error.what()); }
        catch (const std::exception& saved) { log("Cannot save FAILED status: " + std::string(saved.what()) + "\n"); }
        if (!captured) {
            capture["status"] = "FAILED";
            capture["error"] = error.what();
            try { write_json(config.output / "capture.json", capture.dump()); }
            catch (...) { /* Keep the original failure and already-published CER files. */ }
        }
        log("Saved files retained: " + output + "\n");
        throw;
    }
}
} // namespace pool_snapshot
