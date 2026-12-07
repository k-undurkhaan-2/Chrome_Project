// Fault injection for the pytest-owned disposable target only. This is never
// packaged into the production DLL. All mutations below are test data changes.
#define CER_MODULE2_POOL_NO_ENTRY
#include "../../src/cer_module2_pool_snapshot.cpp"
#include <cstdlib>

namespace {
const CeApiV3* host = nullptr;
std::string scenario;
std::uint64_t first_candidate = 0;

CeStatus scan_begin(void* context, const CeScanSpec* spec, std::uint64_t* handle) {
    if (scenario == "timeout") Sleep(80000);
    if (scenario == "host-exit") TerminateProcess(GetCurrentProcess(), 17);
    auto status = host->base.base.scan_begin(context, spec, handle);
    if (!status.code && scenario == "discovery-gap") status.code = 6;
    return status;
}

CeStatus scan_page(void* context, std::uint64_t handle, std::uint64_t offset,
    std::uint64_t* addresses, std::uint64_t capacity) {
    auto status = host->base.base.scan_page(context, handle, offset, addresses, capacity);
    if (!status.code && !offset && status.transferred) {
        first_candidate = addresses[0];
        if (scenario == "pool-mismatch") ++addresses[0];
    }
    return status;
}

void flip_first_byte(const std::filesystem::path& path) {
    std::fstream file(path, std::ios::binary | std::ios::in | std::ios::out);
    file.exceptions(std::ios::badbit | std::ios::failbit);
    char value = 0;
    file.read(&value, 1);
    value ^= 1;
    file.seekp(0);
    file.write(&value, 1);
}

CeStatus capture(void* context, const CeSnapshotSpec* spec, CeSnapshotResult* result) {
    using namespace pool_snapshot;
    try {
        const auto request = Json::parse(spec->request_json, spec->request_json + spec->request_length);
        const auto directory = fs::u8path(request.at("output").get<std::string>());
        const bool change = scenario == "value-change";
        const std::uint32_t original = 3, replacement = 4;
        if (change) cer::check(host->base.base.write(context, first_candidate,
            reinterpret_cast<const std::uint8_t*>(&replacement), sizeof(replacement)));
        auto status = host->base.snapshot_capture(context, spec, result);
        if (change) cer::check(host->base.base.write(context, first_candidate,
            reinterpret_cast<const std::uint8_t*>(&original), sizeof(original)));
        if (status.code) return status;
        auto manifest = read_json(directory / "manifest.json");
        const auto frame_directory = directory / manifest["frames"][0]["directory"].get<std::string>();
        auto frame = read_json(frame_directory / "frame.json");
        bool changed_frame = false;
        if (scenario == "checksum-failure") flip_first_byte(frame_directory / "data.bin");
        if (scenario == "identity-mismatch") {
            manifest["identity"]["creation_time"] = manifest["identity"]["creation_time"].get<std::uint64_t>() + 1;
            write_json(directory / "manifest.json", manifest.dump());
        }
        if (scenario == "save-failure") fs::create_directory(directory.parent_path() / "annotation.json.pending");
        if (scenario == "discovery-gap") {
            frame["stats"]["discovery_complete"] = false;
            result->complete = 0;
            changed_frame = true;
        }
        if (scenario == "metadata-gap") {
            std::ifstream selection(frame_directory / "selection.bin", std::ios::binary);
            std::array<std::uint64_t, 6> first{}, last{};
            read_exact(selection, first.data(), sizeof(first));
            selection.seekg(-static_cast<std::streamoff>(sizeof(last)), std::ios::end);
            read_exact(selection, last.data(), sizeof(last));
            frame["regions"] = Json::array();
            frame["region_query"]["errors"] = Json::array({{{"query_address", hex(first[4])},
                {"start", hex(first[4])}, {"end", hex(last[4] + last[5])},
                {"win32_code", 299}, {"reason", "Injected native query gap"}}});
            frame["stats"]["region_metadata_complete"] = false;
            result->complete = 0;
            changed_frame = true;
        }
        if (scenario == "known-free-region") {
            for (auto& region : frame["regions"]) {
                region["kind"] = "Unknown";
                region["readable"] = region["writable"] = region["executable"] = false;
                region["copy_on_write"] = nullptr;
                region["win32"] = {{"state", 0x10000}, {"protect", 0}, {"type", 0},
                    {"allocation_base", hex(0)}, {"allocation_protect", 0}, {"valid_fields", 1}};
            }
            changed_frame = true;
        }
        if (scenario == "value-unreadable") {
            // The first candidate starts at offset 'before' in the first block.
            const auto offset = request.at("before").get<std::uint64_t>() + 1;
            std::fstream valid(frame_directory / "valid.bin", std::ios::binary | std::ios::in | std::ios::out);
            valid.exceptions(std::ios::badbit | std::ios::failbit);
            valid.seekg(static_cast<std::streamoff>(offset / 8));
            char byte = 0;
            valid.read(&byte, 1);
            byte = static_cast<char>(static_cast<unsigned char>(byte) & ~(1u << (offset % 8)));
            valid.seekp(static_cast<std::streamoff>(offset / 8));
            valid.write(&byte, 1);
            valid.close(); // The corresponding second u32=3 payload byte is already zero.
            frame["stats"]["valid_records"] = frame["stats"]["valid_records"].get<std::uint64_t>() - 1;
            frame["stats"]["readable_bytes"] = frame["stats"]["readable_bytes"].get<std::uint64_t>() - 1;
            frame["stats"]["capture_complete"] = false;
            for (auto& file : frame["files"])
                if (file["name"] == "valid.bin") file["sha256"] = sha256(frame_directory / "valid.bin");
            --result->valid_records;
            result->complete = 0;
            changed_frame = true;
        }
        if (changed_frame) {
            write_json(frame_directory / "frame.json", frame.dump());
            manifest["frames"][0]["sha256"] = sha256(frame_directory / "frame.json");
            write_json(directory / "manifest.json", manifest.dump());
        }
        return status;
    } catch (const std::exception& error) {
        const auto message = std::string("Test driver failure: ") + error.what();
        host->base.base.log(context, reinterpret_cast<const std::uint8_t*>(message.data()), message.size());
        return {1, 0, 0};
    }
}

int run(const CeApiV3& api) {
    const auto setting = std::getenv("CER_MODULE2_TEST_SCENARIO");
    if (!setting) throw std::runtime_error("This driver is only for the owned pytest target");
    scenario = setting;
    host = &api;
    auto wrapped = api;
    wrapped.base.base.scan_begin = scan_begin;
    wrapped.base.base.scan_page = scan_page;
    wrapped.base.snapshot_capture = capture;
    // Pin the compiler-selected test DLL before calling production configuration.
    wchar_t request_buffer[32768];
    const auto size = GetEnvironmentVariableW(L"CER_MODULE2_POOL_REQUEST", request_buffer, 32768);
    if (!size || size >= 32768) throw std::runtime_error("Missing test request");
    const pool_snapshot::fs::path request_path(request_buffer);
    auto request = pool_snapshot::read_json(request_path);
    HMODULE module = nullptr;
    if (!GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS | GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT,
        reinterpret_cast<LPCWSTR>(&run), &module)) throw std::runtime_error("Cannot find test DLL");
    const auto path = module2_pool::module_path(module);
    request["dll_path"] = path.generic_u8string();
    request["dll_sha256"] = pool_snapshot::sha256(path);
    if (scenario == "request-identity") request["target_creation_time"] = "1";
    pool_snapshot::write_json(request_path, request.dump());
    const auto result = module2_pool::run(wrapped);
    if (scenario == "timeout-after-publication") Sleep(80000);
    return result;
}
}

CER_ENTRY_V3(run)
