#include <globals.h>
#include <recording_bridge.h>
#include <managers/lyric_manager.h>
#include <managers/non_vocal_manager.h>
#include <mutex>
#include <atomic>
#include <imgui/imgui_internal.h>

static std::atomic<uint32_t> recorderCapture{0};
static std::atomic<DivaRecordingWin32ListenerV1> recorderInputListener{nullptr};

// 输入订阅者与录制模块一样保持进程生命周期；拒绝第二个不同的接收者。
extern "C" __declspec(dllexport) int __cdecl DivaKaraoke_RegisterRecordingInputV1(uint32_t version, DivaRecordingWin32ListenerV1 callback) {
    if (version != 1 || !callback) return 0;
    DivaRecordingWin32ListenerV1 expected = nullptr;
    return recorderInputListener.compare_exchange_strong(expected, callback) || expected == callback;
}

// 无论哪一个DLL在窗口过程链外层，所有录制UI消息都由宿主只投递一次。
int RouteDivaRecorderWindowMessage(uintptr_t hwnd, uint32_t message, uintptr_t w, intptr_t l) {
    const auto callback = recorderInputListener.load();
    return callback ? callback(hwnd, message, w, l) : 0;
}

// 提供版本化输入路由入口，供加载器顺序适配及隔离组合测试复用同一实现。
extern "C" __declspec(dllexport) int __cdecl DivaKaraoke_RouteRecordingInputV1(uintptr_t hwnd, uint32_t message, uintptr_t w, intptr_t l) {
    return RouteDivaRecorderWindowMessage(hwnd, message, w, l);
}

// 独立模块在消息处理前和每帧结束发布归属；隐藏/失焦必须清零。
extern "C" __declspec(dllexport) void __cdecl DivaKaraoke_SetRecordingCaptureV1(uint32_t flags) {
    recorderCapture = flags & 3;
}

// 同时供DirectInput观察链与Win32输入链使用，避免只拦一种输入造成穿透。
uint32_t GetDivaRecorderCapture() { return recorderCapture.load(); }

// 从宿主自己的ImGui上下文复制三个工具窗边界，绝不跨DLL传ImGui对象。
extern "C" __declspec(dllexport) int __cdecl DivaKaraoke_QueryRecordingToolBoundsV1(DivaRecordingToolBoundsV1* output) {
    if (!output || output->size != sizeof(*output) || output->version != 1) return 0;
    DivaRecordingToolBoundsV1 value;
    if (ImGui::GetCurrentContext()) {
        for (const char* name : { "Fonts [Ctrl+G]", "Lyric [Ctrl+G]", "PV 工具 [Ctrl+G]" }) {
            const auto* panel = ImGui::FindWindowByName(name);
            if (!panel || (!panel->Active && !panel->WasActive) || panel->Hidden) continue;
            auto* rect = value.rects[value.count++];
            rect[0] = panel->Pos.x; rect[1] = panel->Pos.y;
            rect[2] = panel->Pos.x + panel->Size.x; rect[3] = panel->Pos.y + panel->Size.y;
        }
    }
    *output = value;
    return 1;
}

// 回调注册延后创建，避免加载器锁内构造业务对象。
struct DivaRecordingRegistry {
    std::mutex guard;
    DivaRecordingListenerV1 listener = nullptr;
    void* context = nullptr;
};

// 返回进程级注册表，项目不支持DLL热卸载。
static DivaRecordingRegistry& RecordingRegistry() {
    static auto* registry = new DivaRecordingRegistry;
    return *registry;
}

// 同进程只允许一个录制订阅者；重复注册同一订阅者保持幂等。
extern "C" __declspec(dllexport) int __cdecl DivaKaraoke_SubscribeRecordingV1(
    uint32_t version, DivaRecordingListenerV1 listener, void* context) {
    if (version != 1 || !listener) return 0;
    auto& registry = RecordingRegistry();
    std::lock_guard<std::mutex> lock(registry.guard);
    if (registry.listener && (registry.listener != listener || registry.context != context)) return 0;
    registry.context = context;
    registry.listener = listener;
    return 1;
}

// 复制公开快照；独立模块校验版本和结构长度，不读取私有对象布局。
extern "C" __declspec(dllexport) int __cdecl DivaKaraoke_QueryRecordingV1(DivaRecordingSnapshotV1* target) {
    if (!target || target->size != sizeof(*target) || target->version != 1) return 0;
    DivaRecordingSnapshotV1 value;
    if (pvsel) { value.pvid = static_cast<int>(pvsel->PVID); value.mode = pvsel->gameModeIndex;
        value.difficulty = pvsel->diff; value.edition = pvsel->diffEx ? 1 : 0; }
    if (playbackStatus) value.time = playbackStatus->currentPlaybackTime;
    if (playbackStatus2) value.playing = playbackStatus2->isPlaying;
    value.nonVocal = NonVocalManager_Inst.IsNonVocalApplied() ? 1 : 0;
    value.visible = LyricManager_Inst.showGUI ? 1 : 0;
    if (PVWaitScreenInfo && PVWaitScreenInfo->Name.size() < sizeof(value.title))
        memcpy(value.title, PVWaitScreenInfo->Name.c_str(), PVWaitScreenInfo->Name.size() + 1);
    *target = value;
    return 1;
}

// 锁内只复制回调，锁外通知，避免与查询伴奏状态或录制生命周期锁形成反向依赖。
void NotifyDivaRecorder(int32_t event, const char* text) {
    auto& registry = RecordingRegistry();
    DivaRecordingListenerV1 listener;
    void* context;
    { std::lock_guard<std::mutex> lock(registry.guard); listener = registry.listener; context = registry.context; }
    if (listener) listener(context, event, text);
}
