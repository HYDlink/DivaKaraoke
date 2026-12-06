#define NOMINMAX
#include <globals.h>
#include <recording_bridge.h>
#include <managers/obs_manager.h>
#include <managers/non_vocal_manager.h>
#include <atomic>
#include <imgui/imgui_internal.h>

static DivaQueryRecordingV1 queryBridge = nullptr;
static DivaSetRecordingCaptureV1 setHostCapture = nullptr;
static DivaQueryRecordingToolBoundsV1 queryToolBounds = nullptr;
static std::atomic<bool> bridgeActive{false}, visible{true}, nonVocal{false};
static std::atomic<uint32_t> inputCapture{0};
static unsigned capturedButtons = 0;
static bool positioned = false;
static std::filesystem::path windowSettingsPath;
static bool initialized = false, previousHotkey = false;
static std::mutex* snapshotGuard = nullptr;
static DivaPlaybackStatus bridgeClock{};
static DivaPlaybackStatus2 bridgePlaying{};
static PvSelector bridgeSelector{};
static PVWaitScreenInfoStruct* bridgeTitle = nullptr;

// 输入可由宿主或独立窗口过程送入，保证同一消息只进入一次本模块ImGui。
static int __cdecl HandleRecorderMessage(uintptr_t hwndValue, uint32_t message, uintptr_t w, intptr_t l);

// 同时通知游戏轮询输入链，失焦或隐藏时立即释放归属。
static void PublishInputCapture(uint32_t flags) {
    inputCapture = flags;
    if (setHostCapture) setHostCapture(flags);
}

// 用宽字符路径读写独立布局文件，避免中文安装目录破坏ImGui默认fopen。
static void SaveWindowSettings() {
    if (!ImGui::GetCurrentContext() || windowSettingsPath.empty()) return;
    size_t length = 0;
    const char* bytes = ImGui::SaveIniSettingsToMemory(&length);
    auto temp = windowSettingsPath; temp += L".tmp";
    std::ofstream output(temp, std::ios::binary | std::ios::trunc);
    output.write(bytes, length); output.close();
    ImGui::GetIO().WantSaveIniSettings = !(output && MoveFileExW(temp.c_str(), windowSettingsPath.c_str(), MOVEFILE_REPLACE_EXISTING));
}

// 对本上下文所有可交互窗口命中检测，包含展开的下拉菜单和窗口标题栏。
static bool MouseOverRecorder(POINT point) {
    if (!visible || !ImGui::GetCurrentContext()) return false;
    for (const auto* panel : ImGui::GetCurrentContext()->Windows) {
        if ((!panel->Active && !panel->WasActive) || panel->Hidden || (panel->Flags & ImGuiWindowFlags_NoMouseInputs)) continue;
        if (point.x >= panel->Pos.x && point.x < panel->Pos.x + panel->Size.x &&
            point.y >= panel->Pos.y && point.y < panel->Pos.y + panel->Size.y) return true;
    }
    return false;
}

// 按用户要求首次从左上角打开；已有手动保存位置仅在超出视口时拉回可见区域。
static void PlaceRecorderWindow() {
    auto* viewport = ImGui::GetMainViewport();
    const ImVec2 origin = viewport->WorkPos, area = viewport->WorkSize;
    const float width = std::min(520.0f, std::max(240.0f, area.x - 24.0f));
    ImGui::SetNextWindowSize(ImVec2(width, 0), ImGuiCond_FirstUseEver);
    if (positioned) return;
    positioned = true;
    if (const auto* saved = ImGui::FindWindowSettings(ImHashStr("DIVA 自动录制 [Ctrl+G]"))) {
        const float x = std::clamp(static_cast<float>(saved->Pos.x), origin.x, std::max(origin.x, origin.x + area.x - width));
        const float y = std::clamp(static_cast<float>(saved->Pos.y), origin.y, std::max(origin.y, origin.y + area.y - 100.0f));
        ImGui::SetNextWindowPos(ImVec2(x, y), ImGuiCond_Always);
        return;
    }
    ImGui::SetNextWindowPos(ImVec2(origin.x + 12.0f, origin.y + 12.0f), ImGuiCond_FirstUseEver);
}

// 仅提供现有录制模块所需的只读伴奏接口，独立DLL不安装音量Hook。
NonVocalManager& GetNonVocalManager() { static auto* value = new NonVocalManager; return *value; }
// 命名状态来自公开桥接；没有桥接时默认原声，不猜第三方音频修改。
bool NonVocalManager::IsNonVocalApplied() { return nonVocal.load(); }

// 将跨DLL的固定布局快照复制为录制模块自己的局部数据，避免共享STL对象。
static bool RefreshBridge() {
    DivaRecordingSnapshotV1 data;
    if (!queryBridge || !queryBridge(&data)) return false;
    bridgeSelector.PVID = data.pvid; bridgeSelector.diff = data.difficulty;
    bridgeSelector.diffEx = data.edition; bridgeSelector.gameModeIndex = data.mode;
    bridgeClock.currentPlaybackTime = data.time; bridgePlaying.isPlaying = data.playing;
    data.title[sizeof(data.title) - 1] = 0;
    bridgeTitle->Name = data.title;
    pvsel = &bridgeSelector; playbackStatus = &bridgeClock; playbackStatus2 = &bridgePlaying;
    PVWaitScreenInfo = bridgeTitle;
    nonVocal = data.nonVocal != 0;
    return true;
}

// 只接收既有状态/加载/热键事件，不发起游戏动作或等待OBS。
static void __cdecl BridgeEvent(void*, int32_t event, const char* text) {
    if (!snapshotGuard) return;
    std::lock_guard<std::mutex> snapshotLock(*snapshotGuard);
    if (!RefreshBridge()) return;
    if (event == 4) {
        DivaRecordingSnapshotV1 data;
        if (queryBridge(&data)) visible = data.visible != 0;
        if (initialized) ObsManager_Inst.SetShowGui(visible.load());
        if (!visible) { capturedButtons = 0; PublishInputCapture(0); SaveWindowSettings(); }
        return;
    }
    if (!initialized) return;
    if (event == 1 && ObsPvSession::IsEndState(text)) ObsManager_Inst.OnGameState(text);
    if (event == 2) {
        if (!ObsPvSession::IsEndState(text)) ObsManager_Inst.OnGameState(text);
        if (text && strcmp(text, "GameResultTask") == 0) ObsManager_Inst.OnResultReady();
    }
    if (event == 3 && text) ObsManager_Inst.OnSongAudio(text);
}

// 发现并验证公开接口；宿主已加载时不重复安装游戏Hook。
static bool ConnectBridge() {
    HMODULE host = GetModuleHandleW(L"DivaKaraoke.dll");
    // 兼容仍使用旧文件名的已有安装，新发行只部署规范名称。
    if (!host) host = GetModuleHandleW(L"MMFreeLyrics.dll");
    if (!host) return false;
    queryBridge = reinterpret_cast<DivaQueryRecordingV1>(GetProcAddress(host, "DivaKaraoke_QueryRecordingV1"));
    setHostCapture = reinterpret_cast<DivaSetRecordingCaptureV1>(GetProcAddress(host, "DivaKaraoke_SetRecordingCaptureV1"));
    queryToolBounds = reinterpret_cast<DivaQueryRecordingToolBoundsV1>(GetProcAddress(host, "DivaKaraoke_QueryRecordingToolBoundsV1"));
    auto subscribe = reinterpret_cast<DivaSubscribeRecordingV1>(GetProcAddress(host, "DivaKaraoke_SubscribeRecordingV1"));
    auto registerInput = reinterpret_cast<DivaRegisterRecordingInputV1>(GetProcAddress(host, "DivaKaraoke_RegisterRecordingInputV1"));
    if (!queryBridge || !setHostCapture || !subscribe || !registerInput ||
        !registerInput(1, HandleRecorderMessage) || !subscribe(1, BridgeEvent, nullptr)) { queryBridge = nullptr; return false; }
    bridgeActive = RefreshBridge();
    if (bridgeActive) { DivaRecordingSnapshotV1 data; if (queryBridge(&data)) visible = data.visible != 0; }
    return bridgeActive;
}

// 按既有签名定位独立运行所需入口；已被其它Mod改写时保持安全停用，不破坏Hook链。
static void* Resolve(const char* bytes, const char* mask) {
    return sigScan(bytes, mask, nullptr);
}

using StateFn = INT64(__fastcall*)(INT64*, const char*);
using AudioFn = char*(__fastcall*)(INT64, INT64, std::string*, unsigned char, int, float, float, int);
using ClockFn = DivaPlaybackStatus*(__fastcall*)(DivaPlaybackStatus*);
using InputFn = void*(__fastcall*)(int);
static StateFn originalState = nullptr;
static AudioFn originalAudio = nullptr;
static ClockFn originalClock = nullptr;
static InputFn originalInput = nullptr;

// 独立模式沿用宿主已验证的空玩家输入后备，仅在录制面板持有输入时隔离游戏。
static void* __fastcall ObserveInput(int player) {
    void* result = originalInput(player);
    return result && inputCapture ? originalInput(1) : result;
}

// 独立运行时复用既有状态边界；原函数只调用一次。
static INT64 __fastcall ObserveState(INT64* task, const char* state) {
    const bool end = ObsPvSession::IsEndState(state);
    if (end) ObsManager_Inst.OnGameState(state);
    const auto result = originalState(task, state);
    if (!end) ObsManager_Inst.OnGameState(state);
    if (state && strcmp(state, "GameResultTask") == 0) ObsManager_Inst.OnResultReady();
    return result;
}

// 独立运行只观察音频加载完成，不访问已被游戏消费的字符串或改音量。
static char* __fastcall ObserveAudio(INT64 a, INT64 b, std::string* path, unsigned char flag, int c, float d, float e, int f) {
    const std::string copy = path ? *path : std::string();
    char* result = originalAudio(a, b, path, flag, c, d, e, f);
    if (!result) ObsManager_Inst.OnSongAudio(copy);
    return result;
}

// 独立运行从原有播放回调取得时钟，保留游戏原返回值。
static DivaPlaybackStatus* __fastcall ObserveClock(DivaPlaybackStatus* clock) {
    playbackStatus = clock;
    return originalClock(clock);
}

// 精确构建身份和全部签名成功后一次性安装最小观察链，失败整批退出。
static bool InitStandalone() {
    ObsNativeScore profile;
    profile.Init();
    if (!profile.Supported()) return false;
    originalState = reinterpret_cast<StateFn>(Resolve("\x4C\x8B\xC2\x41\xB9\x00\x00\x00\x00\x48\x8B\x15\x00\x00\x00\x00\x48\x8B\x52\x10\xE9\x00\x00\x00\x00", "xxxxx????xxx????xxxxx????"));
    originalAudio = reinterpret_cast<AudioFn>(Resolve("\x48\x89\x5C\x24\x00\x55\x56\x57\x48\x81\xEC\x00\x00\x00\x00\x0F\x29\xB4\x24\x00\x00\x00\x00\x48\x8B\x05\x00\x00\x00\x00\x48\x33\xC4\x48\x89\x84\x24\x00\x00\x00\x00", "xxxx?xxxxxx????xxxx????xxx????xxxxxxx????"));
    originalClock = reinterpret_cast<ClockFn>(Resolve("\x40\x53\x55\x41\x54\x41\x57\x48\x81\xEC\x00\x00\x00\x00\x0F\x29\x74\x24\x00\x48\x8B\x05\x00\x00\x00\x00\x48\x33\xC4\x48\x89\x44\x24\x00\x80\x39\x00\x45\x0F\xB6\xF9", "xxxxxxxxxx????xxxx?xxx????xxxxxxx?xxxxxxx"));
    originalInput = reinterpret_cast<InputFn>(Resolve("\x4C\x8B\x05\x00\x00\x00\x00\x4D\x85\xC0\x74\x35\x4C\x63\xC9\x48\xB8\x00\x00\x00\x00\x00\x00\x00\x00\x49\x8B\x48\x08\x49\x2B\x08\x48\xF7\xE9", "xxx????xxxxxxxxxx????????xxxxxxxxxx"));
    void* playing = Resolve("\x40\x53\x48\x83\xEC\x20\x65\x48\x8B\x04\x25\x00\x00\x00\x00\xBA\x00\x00\x00\x00\x48\x8B\x08\x8B\x04\x0A\x39\x05\x00\x00\x00\x00\x7F\x0D", "xxxxxxxxxxx????x????xxxxxxxx????xx");
    void* selector = Resolve("\x40\x57\x48\x81\xEC\x00\x00\x00\x00\x80\xB9\x00\x00\x00\x00\x00\x48\x8B\xF9\x74\x0B\x33\xC0\x48\x81\xC4\x00\x00\x00\x00\x5F\xC3", "xxxxx????xx?????xxxxxxxxxx????xx");
    // 等待画面数据入口与卡拉OK主模块使用同一完整构造器签名；仅取前缀会先命中其它构造器，读到空曲名。
    void* wait = Resolve("\x48\x89\x5C\x24\x00\x48\x89\x4C\x24\x00\x57\x48\x83\xEC\x20\x48\x8D\x3D\x00\x00\x00\x00\x48\x89\x7C\x24\x00\x48\x8B\xCF\xE8\x00\x00\x00\x00\x90\x48\x8D\x05\x00\x00\x00\x00\x48\x89\x05\x00\x00\x00\x00\x33\xDB\x48\x89\x1D\x00\x00\x00\x00\x48\x89\x1D\x00\x00\x00\x00\x48\xC7\x05\x00\x00\x00\x00\x00\x00\x00\x00\x48\x8D\x0D\x00\x00\x00\x00\xE8\x00\x00\x00\x00\x90\x48\x8D\x0D\x00\x00\x00\x00\xE8\x00\x00\x00\x00\x48\x89\x1D\x00\x00\x00\x00",
        "xxxx?xxxx?xxxxxxxx????xxxx?xxxx????xxxx????xxx????xxxxx????xxx????xxx????????xxx????x????xxxx????x????xxx????");
    if (!originalState || !originalAudio || !originalClock || !originalInput || !playing || !selector || !wait) return false;
    auto getSelector = reinterpret_cast<PvSelector*(__fastcall*)()>(readRelCall16Address(reinterpret_cast<uint64_t>(selector) + 0x1D0));
    pvsel = getSelector();
    playbackStatus2 = reinterpret_cast<DivaPlaybackStatus2*(__fastcall*)()>(playing)();
    PVWaitScreenInfo = reinterpret_cast<PVWaitScreenInfoStruct*>(readLongMOVAddress(reinterpret_cast<uint64_t>(wait) + 0x34));
    if (!pvsel || !playbackStatus2 || !PVWaitScreenInfo) return false;
    DetourTransactionBegin(); DetourUpdateThread(GetCurrentThread());
    LONG error = DetourAttach(reinterpret_cast<void**>(&originalState), ObserveState);
    if (!error) error = DetourAttach(reinterpret_cast<void**>(&originalAudio), ObserveAudio);
    if (!error) error = DetourAttach(reinterpret_cast<void**>(&originalClock), ObserveClock);
    if (!error) error = DetourAttach(reinterpret_cast<void**>(&originalInput), ObserveInput);
    if (error) { DetourTransactionAbort(); return false; }
    return DetourTransactionCommit() == NO_ERROR;
}

extern IMGUI_IMPL_API LRESULT ImGui_ImplWin32_WndProcHandler(HWND, UINT, WPARAM, LPARAM);

// 消息先送入本上下文，再返回是否阻止下层使用；不在此调用窗口过程链。
static int __cdecl HandleRecorderMessage(uintptr_t hwndValue, uint32_t message, uintptr_t w, intptr_t l) {
    const HWND hwnd = reinterpret_cast<HWND>(hwndValue);
    if (!ImGui::GetCurrentContext() || !ImGui::GetIO().BackendPlatformUserData) return 0;
    if (message == WM_CLOSE) SaveWindowSettings();
    if (message == WM_KILLFOCUS || message == WM_CANCELMODE) { capturedButtons = 0; PublishInputCapture(0); }
    const bool commonHotkey = bridgeActive && message == WM_KEYDOWN && w == 'G' && GetKeyState(VK_CONTROL) < 0;
    const bool mouseMessage = message >= WM_MOUSEFIRST && message <= WM_MOUSELAST;
    const bool keyMessage = message >= WM_KEYFIRST && message <= WM_KEYLAST;
    POINT point{ static_cast<short>(LOWORD(l)), static_cast<short>(HIWORD(l)) };
    if (message == WM_MOUSEWHEEL || message == WM_MOUSEHWHEEL) ScreenToClient(hwnd, &point);
    const bool popupOpen = ImGui::GetCurrentContext()->OpenPopupStack.Size > 0;
    const bool ownsMouse = mouseMessage && visible && (capturedButtons || MouseOverRecorder(point) || popupOpen);
    unsigned button = 0;
    if (message == WM_LBUTTONDOWN || message == WM_LBUTTONDBLCLK || message == WM_LBUTTONUP) button = 1;
    if (message == WM_RBUTTONDOWN || message == WM_RBUTTONDBLCLK || message == WM_RBUTTONUP) button = 2;
    if (message == WM_MBUTTONDOWN || message == WM_MBUTTONDBLCLK || message == WM_MBUTTONUP) button = 4;
    if (message == WM_XBUTTONDOWN || message == WM_XBUTTONDBLCLK || message == WM_XBUTTONUP) button = 8;
    const bool release = message == WM_LBUTTONUP || message == WM_RBUTTONUP || message == WM_MBUTTONUP || message == WM_XBUTTONUP;
    if (ownsMouse && button && !release) capturedButtons |= button;
    if (ownsMouse) PublishInputCapture(inputCapture | 1);
    const bool ownsKey = keyMessage && visible && (inputCapture & 2);
    const bool handled = ImGui::GetCurrentContext() && ImGui_ImplWin32_WndProcHandler(hwnd, message, w, l);
    if (release) capturedButtons &= ~button;
    if (commonHotkey) return 0;
    if (ownsMouse || ownsKey || handled) return 1;
    return 0;
}

// 联装统一经宿主输入路由；独立模式才直接处理，消除安装顺序导致的重复或丢失。
static LRESULT CALLBACK RecorderWindow(HWND hwnd, UINT message, WPARAM w, LPARAM l) {
    if (!bridgeActive && HandleRecorderMessage(reinterpret_cast<uintptr_t>(hwnd), message, w, l)) return 1;
    return CallWindowProcW(originalWndProc, hwnd, message, w, l);
}

// DLL装载期只保存句柄，不构造业务或启动线程。
BOOL APIENTRY DllMain(HMODULE module, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) { DllModuleHandle = module; DisableThreadLibraryCalls(module); }
    return TRUE;
}

// 独立录制模块初始化，优先使用宿主桥接；任何观察层失败均不启用自动录制。
extern "C" __declspec(dllexport) void Init() {
    InitializeDllFilePath();
    snapshotGuard = new std::mutex;
    bridgeTitle = new PVWaitScreenInfoStruct;
    playbackStatus = &bridgeClock;
    const bool ready = ConnectBridge() || InitStandalone();
    ImGui::CreateContext();
    ImGui::GetIO().IniFilename = nullptr;
    ImGui::GetIO().IniSavingRate = 0.25f;
    windowSettingsPath = FullPathInDllFolder(L"obs-window.ini");
    std::ifstream savedLayout(windowSettingsPath, std::ios::binary);
    if (savedLayout) {
        const std::string bytes((std::istreambuf_iterator<char>(savedLayout)), std::istreambuf_iterator<char>());
        ImGui::LoadIniSettingsFromMemory(bytes.c_str(), bytes.size());
    }
    ImFontConfig config;
    config.SizePixels = 18;
    ImGui::GetIO().Fonts->AddFontDefault(&config);
    if (std::filesystem::exists(L"C:\\Windows\\Fonts\\msyh.ttc")) {
        config.MergeMode = true;
        ImFontGlyphRangesBuilder builder;
        builder.AddRanges(ImGui::GetIO().Fonts->GetGlyphRangesChineseSimplifiedCommon());
        builder.AddText(u8"弃片处理方式移入文件夹直接删除不可恢复始终确定合格停录设置从下一局生效");
        builder.AddText(u8"对产生的所有生效异常不会被仅手动退出视为切歌保留播完整首任何中断播放列表录制开始后的每一包括暂停等操作单曲及自然重播子目录永久");
        builder.AddText(u8"全部保留含失败退出重试打完整首未通关零丢弃其余所有包括每一局录像文件名标注实际结果成绩读不出等异常进入待检查且为达成率到通关线的及以上");
        builder.AddText(u8"重试切分快速新一局开头带约秒画面精确离开曲目后精修用显卡重新编码倍实时首开始时自动暂停录完继续需要无损几秒成没有停再少段不游戏内显示进度中剩余");
        builder.AddText(u8"设置已启用自动保存权限独立联动原声伴奏后缀实际结果正常结束窗口位置记忆");
        builder.AddText(u8"自动录制助手联动卡拉实际伴奏状态命名独立原声游戏观察初始化失败检查版本旧配套更新未启用播放列表持续待命打歌并筛选录像保留条件全部完成游玩通关全连零失败中途退出重试移入弃片目录未知成绩异常待检查上一局结果策略开始固定保存开测试连接每首曲名启文件正在积压过多暂停展示");
        static ImVector<ImWchar> ranges;
        builder.BuildRanges(&ranges);
        ImGui::GetIO().Fonts->AddFontFromFileTTF("C:\\Windows\\Fonts\\msyh.ttc", 18, &config,
            ranges.Data);
    }
    initialized = ready;
    if (ready) {
        ObsManager_Inst.SetKaraokeLinked(bridgeActive);
        ObsManager_Inst.Init();
        if (!bridgeActive) visible = ObsManager_Inst.ShowGui();
    }
}

// 独立DML渲染入口；不共享卡拉OK的ImGui对象或字体图集。
extern "C" __declspec(dllexport) void D3DInit(IDXGISwapChain* chain, ID3D11Device* device, ID3D11DeviceContext* context) {
    g_pSwapChain = chain; g_pd3dDevice = device; g_pd3dDeviceContext = context;
    DXGI_SWAP_CHAIN_DESC desc{}; chain->GetDesc(&desc); window = desc.OutputWindow;
    originalWndProc = reinterpret_cast<WNDPROC>(SetWindowLongPtrW(window, GWLP_WNDPROC, reinterpret_cast<LONG_PTR>(RecorderWindow)));
    ImGui_ImplWin32_Init(window); ImGui_ImplDX11_Init(device, context);
}

// 每帧只读观察并绘制中文设置；独立模式快捷键以按下沿切换一次。
extern "C" __declspec(dllexport) void OnFrame(IDXGISwapChain*) {
    if (!g_pd3dDevice || !ImGui::GetCurrentContext()) return;
    {
        std::lock_guard<std::mutex> snapshotLock(*snapshotGuard);
        if (bridgeActive) RefreshBridge();
        if (initialized) ObsManager_Inst.OnFrame();
    }
    const bool hotkey = GetForegroundWindow() == window && GetAsyncKeyState(VK_CONTROL) < 0 && GetAsyncKeyState('G') < 0;
    if (!bridgeActive && hotkey && !previousHotkey) {
        visible = !visible.load();
        if (initialized) ObsManager_Inst.SetShowGui(visible.load());
        if (!visible) { capturedButtons = 0; PublishInputCapture(0); SaveWindowSettings(); }
    }
    previousHotkey = hotkey;
    ImGui_ImplDX11_NewFrame(); ImGui_ImplWin32_NewFrame(); ImGui::NewFrame();
    if (visible) {
        PlaceRecorderWindow();
        if (ImGui::Begin("DIVA 自动录制 [Ctrl+G]")) {
            ImGui::TextUnformatted(bridgeActive ? "已联动卡拉OK：使用实际伴奏状态命名" : "独立模式：原声命名");
            if (initialized) ObsManager_Inst.OnImGUI();
            else ImGui::TextWrapped("游戏观察初始化失败；检查版本或旧卡拉OK是否需要配套更新，未启用自动录制。");
            if (ImGui::Button("移到左上角")) {
                const auto origin = ImGui::GetMainViewport()->WorkPos;
                ImGui::SetWindowPos(ImVec2(origin.x + 12.0f, origin.y + 12.0f));
                SaveWindowSettings();
            }
        }
        ImGui::End();
    }
    if (initialized) ObsManager_Inst.OnOverlay();
    ImGui::Render();
    POINT cursor{}; GetCursorPos(&cursor); ScreenToClient(window, &cursor);
    const auto& io = ImGui::GetIO();
    PublishInputCapture(visible && GetForegroundWindow() == window ?
        ((capturedButtons || MouseOverRecorder(cursor) || io.WantCaptureMouse ? 1u : 0u) |
         (io.WantCaptureKeyboard || io.WantTextInput ? 2u : 0u)) : 0u);
    if (ImGui::GetIO().WantSaveIniSettings || ImGui::IsMouseReleased(0)) SaveWindowSettings();
    // 不直接切换渲染目标，沿用DML当前目标，后端自行恢复原图形状态。
    ImGui_ImplDX11_RenderDrawData(ImGui::GetDrawData());
}
