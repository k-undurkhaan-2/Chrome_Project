// Compatibility entry for CER builds that support `cpp` but not `dll run`.
// Only this small adapter is compiled by CER. Collection runs in the built DLL.
#include "cer.hpp"
#define NOMINMAX
#include <windows.h>
#include <filesystem>

namespace {
struct Library {
    HMODULE handle;
    ~Library() { if (handle) FreeLibrary(handle); }
};

int run(const CeApiV3& api) {
    constexpr auto variable = L"CER_POOL_SNAPSHOT_DLL";
    const DWORD size = GetEnvironmentVariableW(variable, nullptr, 0);
    if (!size) throw std::runtime_error("CER_POOL_SNAPSHOT_DLL is missing; use Invoke-CerPoolSnapshot.ps1");
    std::wstring path(size, L'\0');
    const DWORD length = GetEnvironmentVariableW(variable, path.data(), size);
    if (!length || length >= size) throw std::runtime_error("Cannot read CER_POOL_SNAPSHOT_DLL");
    path.resize(length);
    if (!std::filesystem::path(path).is_absolute())
        throw std::runtime_error("CER_POOL_SNAPSHOT_DLL must be an absolute DLL path");
    Library library{LoadLibraryExW(path.c_str(), nullptr,
        LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR | LOAD_LIBRARY_SEARCH_DEFAULT_DIRS)};
    if (!library.handle)
        throw std::runtime_error("Cannot load capture DLL; Win32=" + std::to_string(GetLastError()));
    // FARPROC is an untyped Windows export. memcpy avoids incompatible-function-
    // cast warnings; these exact signatures are the public CER V3 ABI.
    using Version = std::uint32_t (*)();
    using Entry = int (*)(const CeApiV3*);
    Version version = nullptr;
    Entry entry = nullptr;
    auto version_address = GetProcAddress(library.handle, "ce_script_abi_version");
    auto entry_address = GetProcAddress(library.handle, "ce_script_main");
    static_assert(sizeof(version) == sizeof(version_address) && sizeof(entry) == sizeof(entry_address));
    std::memcpy(&version, &version_address, sizeof(version));
    std::memcpy(&entry, &entry_address, sizeof(entry));
    if (!version || !entry || version() != 3)
        throw std::runtime_error("Capture DLL must export ce_script_abi_version=3 and ce_script_main");
    return entry(&api);
}
}

CER_ENTRY_V3(run)
