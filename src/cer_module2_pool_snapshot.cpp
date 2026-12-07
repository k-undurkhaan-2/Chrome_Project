// Noninteractive u32=3 collector for CER's external isolated host.
// SPDX-License-Identifier: GPL-3.0-only
#include "cer_pool_snapshot_core.hpp"

namespace module2_pool {
using namespace pool_snapshot;

std::uint64_t integer(const Json& object, const char* field) {
    const auto& value = object.at(field);
    if (value.is_string()) return number(value.get<std::string>());
    return unsigned_field(object, field);
}

fs::path absolute_path(const Json& request, const char* field) {
    const auto path = fs::u8path(request.at(field).get<std::string>()).lexically_normal();
    if (!path.is_absolute()) throw std::runtime_error(std::string("INVALID_PARAMETER: absolute path required for ") + field);
    return path;
}

fs::path module_path(HMODULE module = nullptr) {
    std::wstring path(32768, L'\0');
    const auto length = GetModuleFileNameW(module, path.data(), static_cast<DWORD>(path.size()));
    if (!length || length >= path.size()) throw std::runtime_error("Cannot locate native module");
    path.resize(length);
    return fs::path(path);
}

Config configuration() {
    if (_wcsicmp(module_path().filename().c_str(), L"cer-script-host.exe") != 0)
        throw std::runtime_error("ISOLATED_HOST_REQUIRED: run through Invoke-CerModule2PoolSnapshot.ps1");
    const auto length = GetEnvironmentVariableW(L"CER_MODULE2_POOL_REQUEST", nullptr, 0);
    if (!length) throw std::runtime_error("MISSING_REQUEST: CER_MODULE2_POOL_REQUEST");
    std::wstring path(length, L'\0');
    const auto read = GetEnvironmentVariableW(L"CER_MODULE2_POOL_REQUEST", path.data(), length);
    if (!read || read >= length) throw std::runtime_error("Cannot read request path");
    path.resize(read);
    const fs::path request_path(path);
    if (!request_path.is_absolute() || request_path.filename() != L"request.json" || fs::file_size(request_path) > 65536)
        throw std::runtime_error("INVALID_REQUEST: expected an absolute per-run request.json");
    const auto request = read_json(request_path);
    if (request.at("schema") != "cer-module2-pool-request/v1" || request.at("module") != "module2" ||
        request.at("value_type") != "u32" || !request.at("value").is_number_unsigned() || request.at("value") != 3)
        throw std::runtime_error("INVALID_REQUEST: module2 requires exact u32=3");
    Config config;
    config.type = {"u32", CE_U32, 4};
    config.value = "3";
    config.expected_value = {3, 0, 0, 0};
    const auto pid = integer(request, "target_pid");
    if (!pid || pid > INT32_MAX || pid == GetCurrentProcessId()) throw std::runtime_error("INVALID_PARAMETER: target PID");
    config.expected_pid = static_cast<std::uint32_t>(pid);
    config.expected_creation_time = integer(request, "target_creation_time");
    if (!config.expected_creation_time) throw std::runtime_error("INVALID_PARAMETER: target creation time");
    config.before = integer(request, "before");
    config.after = integer(request, "after");
    if (config.before > max_address - 4 || config.after > max_address - 4 - config.before)
        throw std::runtime_error("ADDRESS_OVERFLOW: window size");
    const auto alignment = integer(request, "alignment");
    if (!alignment || alignment > UINT32_MAX) throw std::runtime_error("INVALID_PARAMETER: alignment");
    config.alignment = static_cast<std::uint32_t>(alignment);
    config.start = number(request.at("start").get<std::string>(), true);
    config.end = number(request.at("end").get<std::string>(), true);
    if (config.start >= config.end) throw std::runtime_error("INVALID_PARAMETER: scan bounds");
    config.output = absolute_path(request, "output_directory");
    if (!fs::equivalent(request_path.parent_path(), config.output)) throw std::runtime_error("INVALID_REQUEST: output directory differs");
    for (const auto* name : {"capture.json", "scan.json", "initial-pool.bin", "windows.cersnap", "annotation.json"})
        if (fs::exists(config.output / name)) throw std::runtime_error("OUTPUT_EXISTS: capture cannot overwrite a case");
    config.cer_executable = absolute_path(request, "cer_path");
    if (sha256(config.cer_executable) != request.at("cer_sha256")) throw std::runtime_error("EXECUTABLE_IDENTITY_MISMATCH: CER");
    HMODULE dll = nullptr;
    if (!GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS | GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT,
        reinterpret_cast<LPCWSTR>(&configuration), &dll)) throw std::runtime_error("Cannot locate collector DLL");
    const auto dll_path = module_path(dll);
    if (!fs::equivalent(dll_path, absolute_path(request, "dll_path")) || sha256(dll_path) != request.at("dll_sha256"))
        throw std::runtime_error("EXECUTABLE_IDENTITY_MISMATCH: collector DLL");
    config.provenance = {{"request", "request.json"}, {"request_sha256", sha256(request_path)},
        {"run_id", request.at("run_id")}, {"execution_mode", "isolated"}, {"host_pid", GetCurrentProcessId()},
        {"target_pid", config.expected_pid}, {"target_creation_time", config.expected_creation_time},
        {"cer_path", config.cer_executable.generic_u8string()}, {"cer_sha256", request.at("cer_sha256")},
        {"dll_path", dll_path.generic_u8string()}, {"dll_sha256", request.at("dll_sha256")}};
    return config;
}

int run(const CeApiV3& api) {
    const auto config = configuration();
    return collect_configured(api, config, probe_regions(api), [&](const std::string& text) {
        cer::log(api.base.base, text);
    });
}
} // namespace module2_pool

#ifndef CER_MODULE2_POOL_NO_ENTRY
CER_ENTRY_V3(module2_pool::run)
#endif
