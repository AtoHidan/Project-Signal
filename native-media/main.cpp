#include <windows.h>
#include <obs.h>

#include <atomic>
#include <chrono>
#include <cstdarg>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <iterator>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <thread>

namespace fs = std::filesystem;
using namespace std::chrono_literals;

static void obs_log_sink(int level, const char *format, va_list args, void *) {
    char buf[2048];
    vsnprintf(buf, sizeof(buf), format, args);
    std::cerr << "OBSLOG\t" << level << "\t" << buf;
}

static bool dbg_on() {
    static const bool v = std::getenv("SIGNAL_DEBUG") != nullptr;
    return v;
}

#define OBS_API(X) \
    X(obs_get_version_string) X(obs_startup) X(obs_shutdown) X(obs_add_data_path) X(obs_wait_for_destroy_queue) \
    X(base_set_log_handler) \
    X(obs_reset_video) X(obs_reset_audio) X(obs_open_module) X(obs_init_module) \
    X(obs_data_create) X(obs_data_release) X(obs_data_set_string) X(obs_data_set_int) X(obs_data_set_bool) \
    X(obs_source_create) X(obs_source_release) X(obs_set_output_source) \
    X(obs_source_get_width) X(obs_source_get_height) X(obs_source_showing) X(obs_source_get_signal_handler) \
    X(obs_scene_create_private) X(obs_scene_release) X(obs_scene_add) X(obs_scene_get_source) X(obs_sceneitem_remove) \
    X(obs_sceneitem_set_bounds_type) X(obs_sceneitem_set_bounds_alignment) X(obs_sceneitem_set_bounds) \
    X(obs_video_encoder_create) X(obs_audio_encoder_create) X(obs_encoder_get_id) X(obs_encoder_release) X(obs_enum_encoder_types) \
    X(obs_encoder_set_video) X(obs_encoder_set_audio) X(obs_get_video) X(obs_get_audio) \
    X(obs_output_create) X(obs_output_release) X(obs_output_set_video_encoder) X(obs_output_set_audio_encoder) \
    X(obs_output_start) X(obs_output_stop) X(obs_output_force_stop) X(obs_output_active) \
    X(obs_output_can_pause) X(obs_output_pause) X(obs_output_paused) \
    X(obs_output_get_signal_handler) X(obs_output_get_proc_handler) X(obs_output_get_last_error) \
    X(obs_output_get_total_frames) X(obs_get_total_frames) X(obs_get_lagged_frames) \
    X(signal_handler_connect) X(proc_handler_call) X(calldata_get_data) X(calldata_get_string)

struct Api {
#define DECLARE(fn) decltype(&::fn) fn = nullptr;
    OBS_API(DECLARE)
#undef DECLARE
    explicit Api(HMODULE dll) {
#define LOAD(fn) fn = reinterpret_cast<decltype(fn)>(GetProcAddress(dll, #fn)); \
        if (!fn) throw std::runtime_error("Missing OBS API: " #fn);
        OBS_API(LOAD)
#undef LOAD
    }
};

static void require(bool ok, const char *message) {
    if (!ok) throw std::runtime_error(message);
}

struct Data {
    Api &api;
    obs_data_t *value = api.obs_data_create();
    ~Data() { api.obs_data_release(value); }
    void str(const char *key, const std::string &v) { api.obs_data_set_string(value, key, v.c_str()); }
    void integer(const char *key, int v) { api.obs_data_set_int(value, key, v); }
};

// OBS encodes the "window" selector as title:class:executable with ':' -> #3A and '#' -> #22
// (libobs/util/windows/window-helpers.c). game-capture splits on ':' and requires all three fields.
static std::string encode_window_field(const std::string &in) {
    std::string out;
    out.reserve(in.size());
    for (char c : in) {
        if (c == '#') out += "#22";
        else if (c == ':') out += "#3A";
        else out += c;
    }
    return out;
}

// Verifies the process OBS actually hooked is the intended target, so we never record a browser/desktop.
struct HookState {
    Api *api = nullptr;
    const std::string *target_exe = nullptr;
    std::atomic<bool> hooked{false};
    std::atomic<bool> mismatch{false};
    std::atomic<bool> lost{false};
};

struct Session {
    Api &api;
    obs_source_t *screen = nullptr, *audio = nullptr, *mic = nullptr;
    obs_scene_t *scene = nullptr;
    obs_sceneitem_t *item = nullptr;
    obs_encoder_t *video = nullptr, *aac = nullptr;
    obs_output_t *record = nullptr, *replay = nullptr;
    std::atomic<bool> saved{false};
    std::atomic<int> record_stop{999}, replay_stop{999};

    struct StopContext { Api *api; std::atomic<int> *code; };
    StopContext record_context{&api, &record_stop}, replay_context{&api, &replay_stop};
    static void on_stop(void *data, calldata_t *event) {
        auto &context = *static_cast<StopContext *>(data);
        long long code = 999;
        context.api->calldata_get_data(event, "code", &code, sizeof(code));
        *context.code = static_cast<int>(code);
    }
    void stop(obs_output_t *out, std::atomic<int> &code) {
        if (!out || !api.obs_output_active(out)) return;
        api.obs_output_stop(out);
        for (int i = 0; i < 200 && (code == 999 || api.obs_output_active(out)); ++i)
            std::this_thread::sleep_for(50ms);
        if (api.obs_output_active(out)) api.obs_output_force_stop(out);
    }
    ~Session() {
        stop(record, record_stop);
        stop(replay, replay_stop);
        if (record) api.obs_output_release(record);
        if (replay) api.obs_output_release(replay);
        api.obs_set_output_source(0, nullptr);
        api.obs_set_output_source(1, nullptr);
        api.obs_set_output_source(2, nullptr);
        if (item) api.obs_sceneitem_remove(item);
        if (screen) api.obs_source_release(screen);
        if (audio) api.obs_source_release(audio);
        if (mic) api.obs_source_release(mic);
        if (scene) api.obs_scene_release(scene);
        if (video) api.obs_encoder_release(video);
        if (aac) api.obs_encoder_release(aac);
        api.obs_wait_for_destroy_queue();
        api.obs_shutdown();
    }

    obs_output_t *output(const char *id, Data &settings, std::atomic<int> &stop_code) {
        auto *out = api.obs_output_create(id, id, settings.value, nullptr);
        require(out, "OBS output unavailable");
        api.obs_output_set_video_encoder(out, video);
        api.obs_output_set_audio_encoder(out, aac, 0);
        api.signal_handler_connect(api.obs_output_get_signal_handler(out), "stop", on_stop,
                                   &stop_code == &record_stop ? &record_context : &replay_context);
        return out;
    }

    void start(obs_output_t *out) {
        if (!api.obs_output_start(out)) {
            const char *error = api.obs_output_get_last_error(out);
            throw std::runtime_error(error ? error : "OBS output failed to start");
        }
    }
};

int wmain(int argc, wchar_t **argv) {
    const bool ipc = argc == 10 && std::wstring(argv[4]) == L"--ipc-v1";
    if (argc < 3 || (argc > 5 && !ipc)) {
        std::cerr << "Usage: signal-native-media.exe OBS_INSTALL NEW_OUTPUT_DIRECTORY [replay_seconds=15] [auto_save_at_seconds=0]\n"
                     "Captures the primary display and default desktop audio. Ctrl+Shift+F8 toggles recording,\n"
                     "F9 toggles replay, F10 saves replay, F11 exits (all with Ctrl+Shift).\n";
        return 2;
    }
    try {
        const fs::path obs = fs::canonical(argv[1]), out = fs::absolute(argv[2]);
        const int seconds = argc > 3 ? std::stoi(argv[3]) : 15;
        const int auto_save = argc > 4 && !ipc ? std::stoi(argv[4]) : 0;
        const int height = ipc ? std::stoi(argv[5]) : 1080;
        const int fps = ipc ? std::stoi(argv[6]) : 60;
        const int bitrate = ipc ? std::stoi(argv[7]) : 16000;
        const bool desktop_audio = !ipc || std::wstring(argv[8]) == L"1";
        const bool microphone = ipc && std::wstring(argv[9]) == L"1";
        require(seconds >= 5 && seconds <= 300 && auto_save >= 0 && auto_save <= 120 &&
                height >= 480 && height <= 2160 && fps >= 15 && fps <= 60 && bitrate >= 2000 && bitrate <= 80000,
                "Capture settings out of bounds");
        auto event = [&](const char *kind, const std::string &value = {}) {
            if (ipc) std::cout << "SIGNAL1\t" << kind << '\t' << value << std::endl;
        };
        require(fs::is_directory(obs / "obs-plugins/64bit") && fs::is_regular_file(obs / "bin/64bit/obs.dll"),
                "Expected a Windows OBS installation root");
        require(fs::create_directory(out), "Output directory must be new");
        fs::create_directory(out / "module-config");
        const auto bin = obs / "bin/64bit";
        wchar_t self[32768];
        const DWORD length = GetModuleFileNameW(nullptr, self, static_cast<DWORD>(std::size(self)));
        require(length && length < std::size(self), "Cannot locate prototype executable");
        const auto helpers = fs::path(self).parent_path();
        for (const char *name : {"obs-amf-test.exe", "obs-ffmpeg-mux.exe"})
            require(fs::is_regular_file(helpers / name), "Place the matching OBS helper executables beside the prototype");
        const wchar_t *old_path = _wgetenv(L"PATH");
        require(SetEnvironmentVariableW(L"PATH", (bin.wstring() + L";" + (old_path ? old_path : L"")).c_str()),
                "Cannot set helper process PATH");
        require(SetDefaultDllDirectories(LOAD_LIBRARY_SEARCH_DEFAULT_DIRS), "Cannot isolate DLL lookup");
        require(AddDllDirectory(bin.c_str()) && AddDllDirectory((obs / "obs-plugins/64bit").c_str()), "Cannot set OBS DLL lookup");
        fs::current_path(bin);  // libobs resources and mux helper resolve relative to the OBS binary directory.
        HMODULE dll = LoadLibraryExW((bin / "obs.dll").c_str(), nullptr, LOAD_LIBRARY_SEARCH_DEFAULT_DIRS);
        require(dll, "Cannot load installed obs.dll");
        Api api(dll);
        require(std::string(api.obs_get_version_string()).rfind("32.1.2", 0) == 0, "Only OBS 32.1.2 is validated by this prototype");
        require(api.obs_startup("en-US", (out / "module-config").u8string().c_str(), nullptr), "OBS startup failed");
        api.base_set_log_handler(&obs_log_sink, nullptr);
        Session session{api};
        api.obs_add_data_path((obs / "data/libobs").u8string().c_str());
        obs_video_info vi{};
        vi.graphics_module = "libobs-d3d11.dll";
        vi.fps_num = fps; vi.fps_den = 1;
        vi.base_height = vi.output_height = height / 2 * 2;
        vi.base_width = vi.output_width = vi.output_height * 8 / 9 * 2;
        vi.output_format = VIDEO_FORMAT_NV12; vi.colorspace = VIDEO_CS_709; vi.range = VIDEO_RANGE_PARTIAL;
        vi.gpu_conversion = true; vi.scale_type = OBS_SCALE_BICUBIC;
        require(api.obs_reset_video(&vi) == OBS_VIDEO_SUCCESS, "D3D11/NV12 initialization failed");
        obs_audio_info ai{48000, SPEAKERS_STEREO};
        require(api.obs_reset_audio(&ai), "Audio initialization failed");
        for (const char *name : {"win-capture", "win-wasapi", "obs-ffmpeg"}) {
            obs_module_t *module = nullptr;
            require(api.obs_open_module(&module, (obs / "obs-plugins/64bit" / (std::string(name) + ".dll")).u8string().c_str(),
                                        (obs / "data/obs-plugins" / name).u8string().c_str()) == MODULE_SUCCESS &&
                    api.obs_init_module(module), name);
        }
        {
            HMODULE winrt = LoadLibraryW(L"libobs-winrt.dll");
            if (dbg_on()) std::cout << "DBG winrt-load=" << (winrt ? "ok" : "FAIL") << " err=" << GetLastError() << std::endl;
            if (winrt) {
                auto fn = reinterpret_cast<BOOL (*)()>(GetProcAddress(winrt, "winrt_capture_supported"));
                if (dbg_on()) std::cout << "DBG winrt-supported=" << (fn ? (fn() ? "yes" : "no") : "no-proc") << std::endl;
            }
        }
        bool amf = false;
        const char *id = nullptr;
        for (size_t i = 0; api.obs_enum_encoder_types(i, &id); ++i)
            amf |= std::string(id) == "h264_texture_amf";
        const char *enc_env = std::getenv("SIGNAL_ENCODER");
        const std::string enc_id = enc_env ? enc_env : "h264_texture_amf";
        if (enc_id == "h264_texture_amf") require(amf, "AMD texture AMF was not registered; no silent fallback");
        Data display{api}, desktop{api}, video{api}, audio{api}, file{api}, buffer{api};
        int capture_mode = 0;
        int target_method = 1;
        unsigned long long target_hwnd = 0;
        std::string target_window;
        std::string target_class;
        std::string target_title;
        std::string target_exe;
        try {
            std::ifstream target_file(out.u8string() + ".json");
            if (target_file) {
                const std::string text((std::istreambuf_iterator<char>(target_file)), std::istreambuf_iterator<char>());
                auto number = [&](const std::string &key) -> unsigned long long {
                    const auto at = text.find("\"" + key + "\"");
                    if (at == std::string::npos) return 0;
                    const auto colon = text.find(':', at);
                    return colon == std::string::npos ? 0 : std::strtoull(text.c_str() + colon + 1, nullptr, 10);
                };
                auto string_value = [&](const std::string &key) -> std::string {
                    const auto at = text.find("\"" + key + "\"");
                    if (at == std::string::npos) return {};
                    const auto colon = text.find(':', at);
                    if (colon == std::string::npos) return {};
                    const auto first = text.find('"', colon);
                    if (first == std::string::npos) return {};
                    const auto second = text.find('"', first + 1);
                    return second == std::string::npos ? std::string() : text.substr(first + 1, second - first - 1);
                };
                capture_mode = static_cast<int>(number("mode"));
                target_hwnd = number("hwnd");
                target_window = string_value("window");
                target_class = string_value("class");
                target_title = string_value("title");
                target_exe = string_value("exe");
                if (target_exe.empty() && !target_window.empty()) {
                    const auto p1 = target_window.find(':');
                    const auto p2 = p1 == std::string::npos ? std::string::npos : target_window.find(':', p1 + 1);
                    if (p2 != std::string::npos) target_exe = target_window.substr(p2 + 1);
                }
                if (text.find("\"method\"") != std::string::npos) target_method = static_cast<int>(number("method"));
            }
        } catch (const std::exception &) { capture_mode = 0; }
        if (capture_mode == 2) {
            // Automatic gameplay via the OBS game hook. Capture ONLY the intended executable.
            // game-capture has no "exe" setting: the target is the encoded "window" string
            // (title:class:exe) plus capture_mode="window" and priority=EXE. Without these it
            // defaults to any-fullscreen and hooks the foreground window (e.g. a browser).
            require(!target_exe.empty(), "Automatic capture needs the target executable; refusing to guess (no desktop fallback)");
            Data gc{api};
            // OBS parses "window" with strlist_split(..., ignore_empty=true): empty title/class
            // fields collapse the string and the target is lost. Use non-empty placeholders so all
            // three fields survive; priority=EXE then matches by executable only.
            const std::string title_field = target_title.empty() ? std::string(" ") : target_title;
            const std::string class_field = target_class.empty() ? std::string(" ") : target_class;
            std::string window = encode_window_field(title_field) + ":" + encode_window_field(class_field) + ":" + encode_window_field(target_exe);
            gc.str("capture_mode", "window");
            gc.str("window", window);
            gc.integer("priority", 2); // WINDOW_PRIORITY_EXE: match by executable only
            gc.integer("capture_cursor", 0);
            // Use the reliable in-process direct hook, not the compatibility (anti-cheat) helper.
            api.obs_data_set_bool(gc.value, "anti_cheat_hook", false);
            api.obs_data_set_bool(gc.value, "sli_compatibility", false);
            session.screen = api.obs_source_create("game_capture", "Game", gc.value, nullptr);
            require(session.screen, "Game hook capture unavailable; automatic capture refused (no monitor fallback)");
            if (dbg_on()) std::cout << "DBG game exe='" << target_exe << "' window='" << window << "'" << std::endl;
        } else if (capture_mode == 1) {
            // Automatic gameplay: capture only the target window (WGC, BitBlt fallback).
            // Never fall back to monitor capture for automatic recording.
            Data window{api};
            window.str("window", target_window.empty() ? std::to_string(target_hwnd) : target_window);
            if (!target_class.empty()) window.str("window_class", target_class);
            if (!target_title.empty()) window.str("window_title", target_title);
            window.integer("method", target_method);
            session.screen = api.obs_source_create("window_capture", "Game", window.value, nullptr);
            if (!session.screen) {
                window.integer("method", 0);
                session.screen = api.obs_source_create("window_capture", "Game", window.value, nullptr);
            }
            require(session.screen, "Isolated game capture unavailable; automatic capture refused (no monitor fallback)");
            if (dbg_on()) std::cout << "DBG target mode=" << capture_mode << " window='" << target_window << "' class='" << target_class
                      << "' title='" << target_title << "' method=" << target_method << std::endl;
        } else {
            // Manual/desktop capture: pick the requested monitor (SIGNAL_CAPTURE_MONITOR,
            // 1-based; default 1 = primary). Falls back to primary if the index is invalid.
            int wanted = 1;
            if (const wchar_t *env = _wgetenv(L"SIGNAL_CAPTURE_MONITOR")) {
                int parsed = _wtoi(env);
                if (parsed >= 1) wanted = parsed;
            }
            DISPLAY_DEVICEA adapter{}, monitor{}, primary{};
            adapter.cb = sizeof(adapter); monitor.cb = sizeof(monitor); primary.cb = sizeof(primary);
            bool found = false; int active_index = 0;
            for (DWORD i = 0; EnumDisplayDevicesA(nullptr, i, &adapter, 0); ++i) {
                if (!(adapter.StateFlags & DISPLAY_DEVICE_ACTIVE)) continue;
                ++active_index;
                DISPLAY_DEVICEA info{}; info.cb = sizeof(info);
                if (!EnumDisplayDevicesA(adapter.DeviceName, 0, &info, EDD_GET_DEVICE_INTERFACE_NAME)) continue;
                if (adapter.StateFlags & DISPLAY_DEVICE_PRIMARY_DEVICE) primary = info;
                if (active_index == wanted) { monitor = info; found = true; }
            }
            if (!found) monitor = primary;
            require(monitor.DeviceID[0], "Cannot identify the requested display");
            if (dbg_on()) std::cout << "DBG monitor wanted=" << wanted << " id='" << monitor.DeviceID << "'" << std::endl;
            display.str("monitor_id", monitor.DeviceID);
            display.integer("method", 2); // OBS Windows Graphics Capture (explicit desktop/manual only).
            session.screen = api.obs_source_create("monitor_capture", "Display", display.value, nullptr);
        }
        if (desktop_audio) session.audio = api.obs_source_create("wasapi_output_capture", "Desktop audio", desktop.value, nullptr);
        if (microphone) session.mic = api.obs_source_create("wasapi_input_capture", "Microphone", desktop.value, nullptr);
        require(session.screen && (!desktop_audio || session.audio) && (!microphone || session.mic), "Display or WASAPI source creation failed");
        HookState hook;
        if (session.screen) {
            auto *sh = api.obs_source_get_signal_handler(session.screen);
            if (capture_mode == 1 || capture_mode == 2) {
                hook.api = &api;
                hook.target_exe = &target_exe;
                api.signal_handler_connect(sh, "hooked", [](void *data, calldata_t *cd) {
                    auto *h = static_cast<HookState *>(data);
                    const char *exe = nullptr;
                    h->api->calldata_get_string(cd, "executable", &exe);
                    h->hooked = true;
                    h->lost = false;
                    if (h->target_exe && !h->target_exe->empty() && exe && _stricmp(exe, h->target_exe->c_str()) != 0) {
                        h->mismatch = true;
                        if (dbg_on()) std::cout << "DBG hooked-mismatch got='" << exe << "' want='" << *h->target_exe << "'" << std::endl;
                    } else if (dbg_on()) {
                        std::cout << "DBG hooked exe='" << (exe ? exe : "") << "'" << std::endl;
                    }
                }, &hook);
                api.signal_handler_connect(sh, "unhooked", [](void *data, calldata_t *) {
                    auto *h = static_cast<HookState *>(data);
                    h->hooked = false;
                    h->lost = true;
                    if (dbg_on()) std::cout << "DBG unhooked" << std::endl;
                }, &hook);
            } else {
                api.signal_handler_connect(sh, "hooked", [](void *, calldata_t *) { if (dbg_on()) std::cout << "DBG hooked" << std::endl; }, nullptr);
                api.signal_handler_connect(sh, "unhooked", [](void *, calldata_t *) { if (dbg_on()) std::cout << "DBG unhooked" << std::endl; }, nullptr);
            }
        }
        session.scene = api.obs_scene_create_private("SIGNAL capture");
        require(session.scene, "Scene creation failed");
        auto *item = session.item = api.obs_scene_add(session.scene, session.screen);
        require(item, "Cannot add display to scene");
        vec2 dimensions{}; dimensions.x = static_cast<float>(vi.output_width); dimensions.y = static_cast<float>(vi.output_height);
        api.obs_sceneitem_set_bounds_type(item, OBS_BOUNDS_SCALE_INNER);
        api.obs_sceneitem_set_bounds_alignment(item, OBS_ALIGN_CENTER);
        api.obs_sceneitem_set_bounds(item, &dimensions);
        video.str("rate_control", "CBR"); video.str("preset", "quality");
        video.integer("bitrate", bitrate); video.integer("keyint_sec", 2);
        audio.integer("bitrate", 192);
        session.video = api.obs_video_encoder_create(enc_id.c_str(), "Shared", video.value, nullptr);
        session.aac = api.obs_audio_encoder_create("ffmpeg_aac", "Shared AAC", audio.value, 0, nullptr);
        require(session.video && session.aac, "AMD texture AMF or OBS AAC unavailable; no silent fallback");
        api.obs_encoder_set_video(session.video, api.obs_get_video());
        api.obs_encoder_set_audio(session.aac, api.obs_get_audio());
        buffer.str("directory", out.u8string()); buffer.str("format", "Replay-%CCYY-%MM-%DD-%hh-%mm-%ss");
        buffer.str("extension", "mkv"); buffer.integer("max_time_sec", seconds); buffer.integer("max_size_mb", 300);
        api.obs_data_set_bool(buffer.value, "allow_spaces", true);
        bool attached = false;
        auto attach = [&] {
            if (attached) return;
            api.obs_set_output_source(0, api.obs_scene_get_source(session.scene));
            api.obs_set_output_source(1, session.audio);
            api.obs_set_output_source(2, session.mic);
            attached = true;
        };
        unsigned recording_number = 0;
        fs::path recording_path;
        // Refuse to record anything other than the intended target (never a browser/desktop).
        auto require_target = [&] {
            if (!hook.mismatch) return;
            if (session.record) {
                session.stop(session.record, session.record_stop);
                api.obs_output_release(session.record);
                session.record = nullptr;
                std::error_code ec;
                fs::remove(recording_path, ec);
            }
            throw std::runtime_error("Hooked process is not the intended target; refusing to record (no browser/desktop capture)");
        };
        auto start_record = [&] {
            attach();
            const auto path = out / ("recording-" + std::to_string(++recording_number) + ".mkv");
            file.str("path", path.u8string());
            session.record_stop = 999;
            session.record = session.output("ffmpeg_muxer", file, session.record_stop);
            session.start(session.record);
            recording_path = path;
            event("recording", path.filename().u8string());
            std::cout << "Recording: " << path.u8string() << std::endl;
        };
        auto replay_started = std::chrono::steady_clock::now();
        auto start_replay = [&] {
            attach();
            session.replay_stop = 999;
            session.replay = session.output("replay_buffer", buffer, session.replay_stop);
            api.signal_handler_connect(api.obs_output_get_signal_handler(session.replay), "saved",
                [](void *state, calldata_t *) { *static_cast<std::atomic<bool> *>(state) = true; }, &session.saved);
            session.start(session.replay);
            replay_started = std::chrono::steady_clock::now();
            event("replay-on");
            std::cout << "Replay enabled (target " << seconds << " s; filling)" << std::endl;
        };
        auto stop_output = [&](obs_output_t *&output, std::atomic<int> &code, const char *label) {
            if (!output) return;
            const int frames = api.obs_output_get_total_frames(output);
            session.stop(output, code);
            require(code == OBS_OUTPUT_SUCCESS, "Output finalization failed");
            api.obs_output_release(output);
            output = nullptr;
            if (&code == &session.record_stop) {
                // Prevent empty recordings at the source: a capture with no frames is discarded,
                // never imported. Recoverable/short files with frames are preserved.
                if (frames <= 0) {
                    std::error_code ec;
                    fs::remove(recording_path, ec);
                    event("notice", "Discarded empty recording (no frames captured).");
                    std::cout << "Recording discarded (empty); frames=0" << std::endl;
                } else {
                    event("recording-saved", recording_path.filename().u8string());
                }
            } else event("replay-off");
            std::cout << label << "; frames=" << frames << std::endl;
            if (!session.record && !session.replay) {
                api.obs_set_output_source(0, nullptr);
                api.obs_set_output_source(1, nullptr);
                api.obs_set_output_source(2, nullptr);
                attached = false;
            }
        };
        if (!auto_save && !ipc) {
            for (int key = 0; key < 4; ++key)
                require(RegisterHotKey(nullptr, key + 1, MOD_CONTROL | MOD_SHIFT | MOD_NOREPEAT, VK_F8 + key),
                        "Could not register Ctrl+Shift+F8/F9/F10/F11; close other hotkey owners");
        } else if (auto_save) {
            start_replay();
            start_record();
        }
        std::cout << "Output: " << out.u8string() << "\nEncoder: " << api.obs_encoder_get_id(session.video)
                  << "\nCtrl+Shift+F8 Record | F9 Replay | F10 Save replay | F11 Exit" << std::endl;
        const auto started = std::chrono::steady_clock::now();
        auto requested = started;
        bool pending = false, sent = false, stopping = false, tested_toggles = false;
        bool replay_was_on = false;
        int requested_frames = 0;
        std::set<fs::path> previous_replays;
        std::string input;
        auto action = [&](unsigned command, bool &save) {
            if (command == 4) stopping = true;
            if (stopping) return;
            if (pending && (command == 1 || command == 2)) {
                event("notice", "Wait for the replay save before toggling outputs.");
                return;
            }
            if (command == 1) {
                if (session.record) stop_output(session.record, session.record_stop, "Recording saved");
                else start_record();
            }
            if (command == 2) {
                if (session.replay) stop_output(session.replay, session.replay_stop, "Replay disabled");
                else start_replay();
            }
            if (command == 5) {
                if (session.record && api.obs_output_active(session.record)) {
                    replay_was_on = session.replay != nullptr;
                    if (session.replay) stop_output(session.replay, session.replay_stop, "Replay disabled");
                    if (api.obs_output_can_pause(session.record)) {
                        api.obs_output_pause(session.record, true);
                        event("paused");
                        std::cout << "Recording paused (focus lost)" << std::endl;
                    } else {
                        // Output cannot pause: finalize safely; resume starts a new segment.
                        stop_output(session.record, session.record_stop, "Recording saved");
                        event("paused");
                        std::cout << "Recording segmented (focus lost; output lacks pause)" << std::endl;
                    }
                }
            }
            if (command == 6) {
                if (session.record && api.obs_output_paused(session.record)) {
                    api.obs_output_pause(session.record, false);
                    if (replay_was_on && !session.replay) start_replay();
                    replay_was_on = false;
                    event("resumed");
                    std::cout << "Recording resumed (focus returned)" << std::endl;
                } else if (!session.record) {
                    start_record();
                    if (replay_was_on && !session.replay) start_replay();
                    replay_was_on = false;
                    event("resumed");
                    std::cout << "Recording resumed as a new segment (focus returned)" << std::endl;
                }
            }
            save |= command == 3;
        };
        event("ready", (capture_mode == 1 || capture_mode == 2) ? "caps=game,pause" : "caps=monitor");
        int dbg = 0;
        while (!stopping || pending) {
            if (++dbg % 100 == 0 && session.screen && dbg_on())
                std::cout << "DBG src=" << api.obs_source_get_width(session.screen) << "x"
                          << api.obs_source_get_height(session.screen) << " showing="
                          << api.obs_source_showing(session.screen) << " hooked=" << hook.hooked << std::endl;
            const auto now = std::chrono::steady_clock::now();
            // Refuse to record anything other than the intended target (never a browser/desktop).
            require_target();
            // Prompt closure without frozen trailing footage: the game hook only unhooks when the
            // target window/process is gone (Alt+Tab keeps the hook), so finalize the recording now.
            if ((capture_mode == 1 || capture_mode == 2) && hook.lost && session.record && !stopping) {
                stop_output(session.record, session.record_stop, "Recording saved");
                hook.lost = false;
            }
            bool save = auto_save && !sent && now - started >= std::chrono::seconds(auto_save);
            MSG message{};
            while (PeekMessageW(&message, nullptr, WM_HOTKEY, WM_HOTKEY, PM_REMOVE)) {
                action(static_cast<unsigned>(message.wParam), save);
            }
            if (ipc && !stopping) {
                const HANDLE pipe = GetStdHandle(STD_INPUT_HANDLE);
                DWORD available = 0;
                if (!PeekNamedPipe(pipe, nullptr, 0, nullptr, &available, nullptr)) stopping = true;
                else if (available) {
                    char chunk[128]; DWORD count = 0;
                    if (!ReadFile(pipe, chunk, std::min<DWORD>(available, sizeof(chunk)), &count, nullptr)) stopping = true;
                    else input.append(chunk, count);
                    size_t newline;
                    while ((newline = input.find('\n')) != std::string::npos) {
                        const auto command = input.substr(0, newline);
                        input.erase(0, newline + 1);
                        if (command == "record") action(1, save);
                        else if (command == "buffer") action(2, save);
                        else if (command == "replay") action(3, save);
                        else if (command == "pause") action(5, save);
                        else if (command == "resume") action(6, save);
                        else if (command == "quit") action(4, save);
                        else event("notice", "Unsupported capture command.");
                    }
                    require(input.size() < 128, "Capture command too long");
                }
            }
            if (save && !pending && !stopping && (!session.replay || now - replay_started < 3s)) {
                std::cout << "Enable replay and let it fill for at least 3 seconds." << std::endl;
                event("notice", "Replay unavailable: enable it and wait at least 3 seconds.");
            } else if (save && !pending && !stopping) {
                session.saved = false;
                requested = now; requested_frames = session.record ? api.obs_output_get_total_frames(session.record) : 0;
                previous_replays.clear();
                if (ipc) for (const auto &entry : fs::directory_iterator(out)) previous_replays.insert(entry.path());
                calldata_t args{};
                require(api.proc_handler_call(api.obs_output_get_proc_handler(session.replay), "save", &args), "Replay save procedure unavailable");
                pending = sent = true;
            }
            if (pending && session.saved) {
                std::cout << "Replay saved; latency_ms=" << std::chrono::duration_cast<std::chrono::milliseconds>(now - requested).count()
                          << " recording_frames_during_save=" << (session.record ? api.obs_output_get_total_frames(session.record) - requested_frames : 0) << std::endl;
                pending = false;
                if (ipc) for (const auto &entry : fs::directory_iterator(out)) {
                    if (!previous_replays.count(entry.path()) && entry.path().extension() == ".mkv" &&
                        entry.path().filename().u8string().rfind("Replay-", 0) == 0)
                        event("replay-saved", entry.path().filename().u8string());
                }
            }
            require(!pending || now - requested < 15s, "Replay save event timed out");
            if (auto_save && sent && !pending && !tested_toggles && now - requested >= 2s) {
                stop_output(session.replay, session.replay_stop, "Replay disabled");
                require(api.obs_output_active(session.record), "Recording stopped with replay");
                start_replay();
            stop_output(session.record, session.record_stop, "Recording saved");
                require(api.obs_output_active(session.replay), "Replay stopped with recording");
                tested_toggles = true;
            }
            if (tested_toggles && now - requested >= 4s) stopping = true;
            require((!session.record || api.obs_output_active(session.record)) &&
                    (!session.replay || api.obs_output_active(session.replay)), "Capture output stopped unexpectedly");
            std::this_thread::sleep_for(10ms);
        }
        std::cout << "Frames rendered=" << api.obs_get_total_frames() << " render lag=" << api.obs_get_lagged_frames() << std::endl;
        stop_output(session.record, session.record_stop, "Recording saved");
        stop_output(session.replay, session.replay_stop, "Replay disabled");
        event("closed");
    } catch (const std::exception &error) {
        std::cerr << error.what() << '\n';
        if (ipc) std::cout << "SIGNAL1\terror\t" << error.what() << std::endl;
        return 1;
    }
}
