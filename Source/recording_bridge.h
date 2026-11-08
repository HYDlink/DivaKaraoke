#pragma once
#include <cstdint>

// 版本化只读POD快照；不跨DLL暴露STL、管理器或游戏对象指针。
struct DivaRecordingSnapshotV1 {
    uint32_t size = sizeof(DivaRecordingSnapshotV1), version = 1;
    int32_t pvid = -1, difficulty = 0, edition = 0;
    uint64_t mode = 0;
    float time = 0;
    int32_t playing = 0, nonVocal = 0, visible = 1;
    char title[1024]{};
};

// 事件1/2为状态函数前/后，3为歌曲加载成功，4为统一窗口显隐通知。
using DivaRecordingListenerV1 = void(__cdecl*)(void*, int32_t, const char*);
using DivaQueryRecordingV1 = int(__cdecl*)(DivaRecordingSnapshotV1*);
using DivaSubscribeRecordingV1 = int(__cdecl*)(uint32_t, DivaRecordingListenerV1, void*);

// 将既有通知同步传给唯一录制模块，回调不得阻塞或控制游戏。
void NotifyDivaRecorder(int32_t event, const char* text);

// 独立窗口输入归属：位0为鼠标，位1为键盘，不共享ImGui上下文。
using DivaSetRecordingCaptureV1 = void(__cdecl*)(uint32_t);

// 宿主工具面板边界，仅用于独立窗口首次避让，不改变旧快照ABI。
struct DivaRecordingToolBoundsV1 {
    uint32_t size = sizeof(DivaRecordingToolBoundsV1), version = 1;
    int32_t count = 0;
    float rects[3][4]{};
};
using DivaQueryRecordingToolBoundsV1 = int(__cdecl*)(DivaRecordingToolBoundsV1*);

// 游戏输入Hook与窗口过程读取独立录制面板的即时输入归属。
uint32_t GetDivaRecorderCapture();

// 宿主统一转发Win32消息，避免窗口过程安装顺序不同导致录制面板收不到点击。
using DivaRecordingWin32ListenerV1 = int(__cdecl*)(uintptr_t, uint32_t, uintptr_t, intptr_t);
using DivaRegisterRecordingInputV1 = int(__cdecl*)(uint32_t, DivaRecordingWin32ListenerV1);
using DivaRouteRecordingInputV1 = int(__cdecl*)(uintptr_t, uint32_t, uintptr_t, intptr_t);

// 先向录制面板投递，再判断是否交给宿主或游戏；不依赖旧帧捕获位决定投递。
int RouteDivaRecorderWindowMessage(uintptr_t hwnd, uint32_t message, uintptr_t w, intptr_t l);
