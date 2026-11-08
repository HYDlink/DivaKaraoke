#include <Windows.h>
#include <d3d11.h>
#include <wincodec.h>
#include <wrl/client.h>
#include <filesystem>
#include <iostream>
#include <vector>
#include <fstream>
#include <string>
#include <recording_bridge.h>
using Microsoft::WRL::ComPtr;

static int leakedMouse = 0;
static DivaRouteRecordingInputV1 routeRecorder = nullptr;
static WNDPROC hostNext = nullptr;

// 复用生产宿主路由，模拟宿主位于窗口链外层或内层，不再只测录制模块单独处理。
LRESULT CALLBACK HostWindow(HWND hwnd, UINT message, WPARAM w, LPARAM l) {
    if (routeRecorder && routeRecorder(reinterpret_cast<uintptr_t>(hwnd), message, w, l)) return 1;
    return CallWindowProcW(hostNext, hwnd, message, w, l);
}

// 隔离窗口底层接收计数，检测真实WndProc是否把面板点击传给下层应用。
LRESULT CALLBACK ProbeWindow(HWND hwnd, UINT message, WPARAM w, LPARAM l) {
    if (message == WM_LBUTTONDOWN || message == WM_LBUTTONUP || message == WM_MOUSEWHEEL) ++leakedMouse;
    return DefWindowProcW(hwnd, message, w, l);
}

// 只读冒烟测试的备用订阅者，用于检查唯一控制者约束。
void __cdecl OtherListener(void*, int32_t, const char*) {}

// 把真实DX11目标编码为PNG；图片仅用于生产UI离屏验证。
bool SaveFrame(ID3D11Device* device, ID3D11DeviceContext* context, ID3D11Texture2D* texture, const wchar_t* path) {
    D3D11_TEXTURE2D_DESC desc{}; texture->GetDesc(&desc);
    desc.Usage = D3D11_USAGE_STAGING; desc.BindFlags = 0; desc.CPUAccessFlags = D3D11_CPU_ACCESS_READ; desc.MiscFlags = 0;
    ComPtr<ID3D11Texture2D> staging;
    if (FAILED(device->CreateTexture2D(&desc, nullptr, &staging))) return false;
    context->CopyResource(staging.Get(), texture);
    D3D11_MAPPED_SUBRESOURCE map{};
    if (FAILED(context->Map(staging.Get(), 0, D3D11_MAP_READ, 0, &map))) return false;
    // 转换RGBA为WIC的BGRA，不改变画面内容。
    std::vector<unsigned char> pixels(desc.Width * desc.Height * 4);
    size_t changed = 0;
    for (UINT y = 0; y < desc.Height; ++y) for (UINT x = 0; x < desc.Width; ++x) {
        const auto* source = static_cast<unsigned char*>(map.pData) + y * map.RowPitch + x * 4;
        auto* target = pixels.data() + (y * desc.Width + x) * 4;
        target[0] = source[2]; target[1] = source[1]; target[2] = source[0]; target[3] = 255;
        if (source[0] > 30 || source[1] > 30 || source[2] > 30) ++changed;
    }
    context->Unmap(staging.Get(), 0);
    if (changed < 1000) return false;
    ComPtr<IWICImagingFactory> factory;
    ComPtr<IWICStream> stream;
    ComPtr<IWICBitmapEncoder> encoder;
    ComPtr<IWICBitmapFrameEncode> frame;
    HRESULT hr = CoCreateInstance(CLSID_WICImagingFactory, nullptr, CLSCTX_INPROC_SERVER, IID_PPV_ARGS(&factory));
    if (SUCCEEDED(hr)) hr = factory->CreateStream(&stream);
    if (SUCCEEDED(hr)) hr = stream->InitializeFromFilename(path, GENERIC_WRITE);
    if (SUCCEEDED(hr)) hr = factory->CreateEncoder(GUID_ContainerFormatPng, nullptr, &encoder);
    if (SUCCEEDED(hr)) hr = encoder->Initialize(stream.Get(), WICBitmapEncoderNoCache);
    if (SUCCEEDED(hr)) hr = encoder->CreateNewFrame(&frame, nullptr);
    if (SUCCEEDED(hr)) hr = frame->Initialize(nullptr);
    if (SUCCEEDED(hr)) hr = frame->SetSize(desc.Width, desc.Height);
    WICPixelFormatGUID format = GUID_WICPixelFormat32bppBGRA;
    if (SUCCEEDED(hr)) hr = frame->SetPixelFormat(&format);
    if (SUCCEEDED(hr)) hr = frame->WritePixels(desc.Height, desc.Width * 4, static_cast<UINT>(pixels.size()), pixels.data());
    if (SUCCEEDED(hr)) hr = frame->Commit();
    if (SUCCEEDED(hr)) hr = encoder->Commit();
    return SUCCEEDED(hr);
}

// 加载实际两个DLL，校验桥接ABI及真实独立录制UI；不调用宿主游戏Init或连接OBS。
int wmain(int argc, wchar_t** argv) {
    SetConsoleOutputCP(CP_UTF8);
    if (argc < 4 || argc > 6) { std::cout << "需要卡拉OK DLL、录制DLL和输出PNG；可追加输入布局回归及宿主外层标记。\n"; return 1; }
    const bool inputRegression = argc >= 5;
    const bool hostOuter = argc == 6;
    const auto settings = std::filesystem::path(argv[2]).parent_path() / L"obs-window.ini";
    if (inputRegression) {
        std::ofstream fixture(settings, std::ios::binary | std::ios::trunc);
        fixture << "[Window][DIVA 自动录制 [Ctrl+G]]\nPos=300,120\nSize=520,440\nCollapsed=0\n";
    }
    HMODULE host = LoadLibraryW(argv[1]);
    if (!host) { std::cout << "宿主DLL加载失败。\n"; return 2; }
    auto query = reinterpret_cast<DivaQueryRecordingV1>(GetProcAddress(host, "DivaKaraoke_QueryRecordingV1"));
    auto subscribe = reinterpret_cast<DivaSubscribeRecordingV1>(GetProcAddress(host, "DivaKaraoke_SubscribeRecordingV1"));
    routeRecorder = reinterpret_cast<DivaRouteRecordingInputV1>(GetProcAddress(host, "DivaKaraoke_RouteRecordingInputV1"));
    DivaRecordingSnapshotV1 snapshot;
    if (!query || !subscribe || !routeRecorder || !query(&snapshot)) return 3;
    snapshot.version = 2;
    if (query(&snapshot) || query(nullptr)) return 4;
    HMODULE recorder = LoadLibraryW(argv[2]);
    if (!recorder) { std::cout << "录制DLL加载失败。\n"; return 5; }
    auto init = reinterpret_cast<void(*)()>(GetProcAddress(recorder, "Init"));
    auto graphics = reinterpret_cast<void(*)(IDXGISwapChain*, ID3D11Device*, ID3D11DeviceContext*)>(GetProcAddress(recorder, "D3DInit"));
    auto draw = reinterpret_cast<void(*)(IDXGISwapChain*)>(GetProcAddress(recorder, "OnFrame"));
    if (!init || !graphics || !draw) return 6;
    init();
    if (subscribe(1, OtherListener, nullptr) || subscribe(2, OtherListener, nullptr)) return 7;
    HWND window = CreateWindowExW(0, L"STATIC", L"录制UI隔离检查", WS_OVERLAPPEDWINDOW, 0, 0, 1000, 640,
        nullptr, nullptr, GetModuleHandleW(nullptr), nullptr);
    SetWindowLongPtrW(window, GWLP_WNDPROC, reinterpret_cast<LONG_PTR>(ProbeWindow));
    if (!hostOuter) {
        hostNext = ProbeWindow;
        SetWindowLongPtrW(window, GWLP_WNDPROC, reinterpret_cast<LONG_PTR>(HostWindow));
    }
    DXGI_SWAP_CHAIN_DESC desc{};
    desc.BufferDesc.Width = 1000; desc.BufferDesc.Height = 640;
    desc.BufferDesc.Format = DXGI_FORMAT_R8G8B8A8_UNORM; desc.SampleDesc.Count = 1;
    desc.BufferUsage = DXGI_USAGE_RENDER_TARGET_OUTPUT; desc.BufferCount = 1; desc.OutputWindow = window;
    desc.Windowed = TRUE; desc.SwapEffect = DXGI_SWAP_EFFECT_DISCARD;
    ComPtr<ID3D11Device> device; ComPtr<ID3D11DeviceContext> context; ComPtr<IDXGISwapChain> chain;
    if (FAILED(D3D11CreateDeviceAndSwapChain(nullptr, D3D_DRIVER_TYPE_HARDWARE, nullptr, 0, nullptr, 0,
        D3D11_SDK_VERSION, &desc, &chain, &device, nullptr, &context))) return 8;
    graphics(chain.Get(), device.Get(), context.Get());
    if (hostOuter) {
        hostNext = reinterpret_cast<WNDPROC>(SetWindowLongPtrW(window, GWLP_WNDPROC, reinterpret_cast<LONG_PTR>(HostWindow)));
    }
    ComPtr<ID3D11Texture2D> back;
    ComPtr<ID3D11RenderTargetView> target;
    chain->GetBuffer(0, IID_PPV_ARGS(&back)); device->CreateRenderTargetView(back.Get(), nullptr, &target);
    // 每次测试帧都清屏，失败截图不混合先前布局，便于识别真实鼠标目标。
    const auto renderFrame = [&]() {
        const float clear[] = {0.02f, 0.02f, 0.02f, 1.0f};
        context->ClearRenderTargetView(target.Get(), clear);
        auto* raw = target.Get(); context->OMSetRenderTargets(1, &raw, nullptr);
        draw(chain.Get());
    };
    for (int i = 0; i < 3; ++i) renderFrame();
    CoInitializeEx(nullptr, COINIT_APARTMENTTHREADED);
    const bool saved = SaveFrame(device.Get(), context.Get(), back.Get(), argv[3]);
    if (inputRegression) {
        const int before = leakedMouse;
        SendMessageW(window, WM_LBUTTONDOWN, MK_LBUTTON, MAKELPARAM(320, 160));
        // 拖动越出面板后仍须吞掉配对松键，防止游戏收到孤立释放。
        SendMessageW(window, WM_LBUTTONUP, 0, MAKELPARAM(5, 5));
        POINT wheel{320, 160}; ClientToScreen(window, &wheel);
        SendMessageW(window, WM_MOUSEWHEEL, MAKEWPARAM(0, WHEEL_DELTA), MAKELPARAM(wheel.x, wheel.y));
        if (leakedMouse != before) { std::cout << "面板点击/越界松键/滚轮发生穿透。\n"; return 10; }
        // 失焦清除捕获后，窗口外点击必须正常转发，不能把整个游戏锁死。
        SendMessageW(window, WM_KILLFOCUS, 0, 0);
        SendMessageW(window, WM_LBUTTONDOWN, MK_LBUTTON, MAKELPARAM(5, 5));
        SendMessageW(window, WM_LBUTTONUP, 0, MAKELPARAM(5, 5));
        if (leakedMouse != before + 2) { std::cout << "面板外输入被错误吞掉。\n"; return 11; }
        // 用真实消息点击游戏录制勾选，验证未按保存按钮也会落盘；总开关始终关闭。
        for (int i = 0; i < 6; ++i) renderFrame();
        SendMessageW(window, WM_SETFOCUS, 0, 0);
        SendMessageW(window, WM_MOUSEMOVE, 0, MAKELPARAM(320, 296));
        for (int i = 0; i < 3; ++i) renderFrame();
        SendMessageW(window, WM_LBUTTONDOWN, MK_LBUTTON, MAKELPARAM(320, 296));
        for (int i = 0; i < 2; ++i) renderFrame();
        SendMessageW(window, WM_LBUTTONUP, 0, MAKELPARAM(320, 296));
        for (int i = 0; i < 2; ++i) renderFrame();
        std::ifstream config(std::filesystem::path(argv[2]).parent_path() / L"obs-tools.toml", std::ios::binary);
        const std::string configText((std::istreambuf_iterator<char>(config)), std::istreambuf_iterator<char>());
        config.close();
        if (configText.find("auto_record_game = false") == std::string::npos) {
            std::cout << "点击开关未自动保存设置。\n"; return 13;
        }
        // 连续第二次点击必须仍响应，覆盖先前“点一次后所有输入被截断”的漏测。
        SendMessageW(window, WM_MOUSEMOVE, 0, MAKELPARAM(320, 296));
        for (int i = 0; i < 2; ++i) renderFrame();
        SendMessageW(window, WM_LBUTTONDOWN, MK_LBUTTON, MAKELPARAM(320, 296));
        for (int i = 0; i < 2; ++i) renderFrame();
        SendMessageW(window, WM_LBUTTONUP, 0, MAKELPARAM(320, 296));
        for (int i = 0; i < 2; ++i) renderFrame();
        config.open(std::filesystem::path(argv[2]).parent_path() / L"obs-tools.toml", std::ios::binary);
        const std::string second((std::istreambuf_iterator<char>(config)), std::istreambuf_iterator<char>());
        config.close();
        if (second.find("auto_record_game = true") == std::string::npos) {
            const auto failure = std::filesystem::path(argv[3]).parent_path() / L"第二次点击失败.png";
            SaveFrame(device.Get(), context.Get(), back.Get(), failure.c_str());
            std::cout << "连续第二次点击失去响应。\n"; return 14;
        }
        // 共用加载画面选项也必须点后立即持久化，不能只测试旧游戏开关。
        SendMessageW(window, WM_MOUSEMOVE, 0, MAKELPARAM(320, 240));
        for (int i = 0; i < 2; ++i) renderFrame();
        SendMessageW(window, WM_LBUTTONDOWN, MK_LBUTTON, MAKELPARAM(320, 240));
        for (int i = 0; i < 2; ++i) renderFrame();
        SendMessageW(window, WM_LBUTTONUP, 0, MAKELPARAM(320, 240));
        for (int i = 0; i < 2; ++i) renderFrame();
        config.open(std::filesystem::path(argv[2]).parent_path() / L"obs-tools.toml", std::ios::binary);
        const std::string loading((std::istreambuf_iterator<char>(config)), std::istreambuf_iterator<char>());
        config.close();
        if (loading.find("include_loading = true") == std::string::npos) {
            std::cout << "共用加载画面选项未自动保存。\n"; return 15;
        }
        SendMessageW(window, WM_CLOSE, 0, 0);
        std::ifstream restored(settings, std::ios::binary);
        const std::string bytes((std::istreambuf_iterator<char>(restored)), std::istreambuf_iterator<char>());
        if (bytes.find("Pos=300,120") == std::string::npos) { std::cout << "独立布局未恢复或未保存。\n"; return 12; }
        std::cout << (hostOuter ? "宿主外层：" : "录制模块外层：")
            << "连续点击响应、点击/滚轮/越界松键无穿透、外部放行、自动保存与布局恢复通过。\n";
    }
    DestroyWindow(window);
    if (!saved) { std::cout << "生产录制UI未形成有效画面。\n"; return 9; }
    std::cout << "双DLL加载、桥接版本/唯一订阅者和真实DX11录制面板通过。\n";
    return 0;
}
