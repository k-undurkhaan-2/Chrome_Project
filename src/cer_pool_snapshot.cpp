// Interactive f32=100 entry; the module2 entry uses the same capture core.
#include "cer_pool_snapshot_core.hpp"

namespace pool_snapshot {
struct InputEnded : std::runtime_error { InputEnded() : std::runtime_error("Input ended") {} };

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
            if (!ReadConsoleW(handle, buffer, 512, &read, nullptr))
                throw std::runtime_error("Cannot read console input");
            if (!read) throw InputEnded();
            wide.append(buffer, read);
        }
        line = utf8(wide);
    } else if (!std::getline(std::cin, line)) {
        if (std::cin.eof()) throw InputEnded();
        throw std::runtime_error("Cannot read standard input");
    }
    check_stop(api);
    return trim(line);
}

std::uint64_t ask_number(const CeApiV1& api, const std::string& name,
    std::uint64_t fallback, bool address = false, std::uint64_t minimum = 0,
    std::uint64_t maximum = max_address) {
    const auto text = input(api, name + " [" + (address ? hex(fallback) : std::to_string(fallback)) + "]: ");
    const auto value = text.empty() ? fallback : number(text, address);
    if (value < minimum || value > maximum) throw std::runtime_error("INVALID_PARAMETER: " + name);
    return value;
}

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

int collect(const CeApiV3& api) {
    check_invocation();
    const auto& base = api.base.base;
    const auto capability = probe_regions(api);
    print("Full initial candidate pool + candidate-windows capture\n"
          "One exact scan; all matches; one fixed frame with native region metadata.\n"
          "Ground truth is requested AFTER capture.\n");
    const auto config = configure(base);
    return collect_configured(api, config, capability, print,
        [&](Json& annotation, const Json&, std::uint64_t count, const std::string& pool_hash) {
        std::string answer, reason = "operator_skipped";
        try {
            answer = input(base, "Known ground-truth address (hexadecimal; Enter or skip leaves unlabeled): ");
        } catch (const InputEnded&) {
            reason = "input_ended";
        }
        if (answer.empty() || answer == "skip" || answer == "SKIP") {
            annotation["status"] = "unlabeled";
            annotation["reason"] = reason;
        } else {
            const auto truth = number(answer, true);
            if (truth == 0 || truth == max_address || (base.pointer_width == 4 && truth > UINT32_MAX))
                throw std::runtime_error("INVALID_PARAMETER: truth address is outside the target address space");
            if (sha256(config.output / "initial-pool.bin", &base) != pool_hash)
                throw std::runtime_error("FILE_VALIDATION_FAILED: initial pool changed before annotation");
            const bool in_pool = contains(config, count, truth);
            annotation.update({{"status", "labeled"}, {"label", "positive"}, {"ground_truth_address", hex(truth)},
                {"in_initial_pool", in_pool}, {"recall_status", in_pool ? "in_pool" : "not_in_pool"},
                {"candidate_key", in_pool ? Json("address:" + hex(truth).substr(2) + ":08") : Json(nullptr)}});
        }
    });
}

int run(const CeApiV3& api) {
    try { return collect(api); }
    catch (const std::exception& error) {
        print("FAILED: " + std::string(error.what()) + "\n");
        throw;
    }
}
} // namespace pool_snapshot

#ifndef CER_POOL_SNAPSHOT_NO_ENTRY
CER_ENTRY_V3(pool_snapshot::run)
#endif
