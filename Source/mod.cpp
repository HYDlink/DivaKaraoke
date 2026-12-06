#include <globals.h>
#include <managers/font_manager.h>
#include <managers/lyric_manager.h>
#include <managers/non_vocal_manager.h>
#include <recording_bridge.h>
#include <utils/performance_trace.h>
#include <imgui/imgui_internal.h>
#pragma warning( disable : 26495 26812 )
// Signatures
SIG_SCAN
(
	sigChangeGameState,
	0x1402C9660,
	"\x4C\x8B\xC2\x41\xB9\x00\x00\x00\x00\x48\x8B\x15\x00\x00\x00\x00\x48\x8B\x52\x10\xE9\x00\x00\x00\x00",
	"xxxxx????xxx????xxxxx????"
)
SIG_SCAN
(
	sigRenderLyricAndTitle,
	0x14027B150,
	"\x48\x8B\xC4\x48\x89\x58\x08\x48\x89\x70\x10\x48\x89\x78\x18\x55\x48\x8D\x68\xD8\x48\x81\xEC\x00\x00\x00\x00\x0F\x29\x70\xE8\x0F\x29\x78\xD8\x48\x8B\x05\x00\x00\x00\x00\x48\x33\xC4\x48\x89\x45\xF0\x48\x8B\x5D\x50\x41\x8B\xF9\x41\x8B\xF0\x0F\x28\xF1\x0F\x28\xF8",
	"xxxxxxxxxxxxxxxxxxxxxxx????xxxxxxxxxxx????xxxxxxxxxxxxxxxxxxxxxxx"
)
SIG_SCAN
(
	sigLoadSongAudio,
	0x14023E2B0,
	"\x48\x89\x5C\x24\x00\x55\x56\x57\x48\x81\xEC\x00\x00\x00\x00\x0F\x29\xB4\x24\x00\x00\x00\x00\x48\x8B\x05\x00\x00\x00\x00\x48\x33\xC4\x48\x89\x84\x24\x00\x00\x00\x00",
	"xxxx?xxxxxx????xxxx????xxx????xxxxxxx????"
)
SIG_SCAN
(
	sigUpdateLyrics,
	0x140244CD0,
	"\x48\x89\x5C\x24\x00\x57\x48\x83\xEC\x50\x48\x8B\x05\x00\x00\x00\x00\x48\x33\xC4\x48\x89\x44\x24\x00\x48\x8B\xF9\x48\x8D\x99\x00\x00\x00\x00",
	"xxxx?xxxxxxxx????xxxxxxx?xxxxxx????"
)
SIG_SCAN
(
	sigGetInputState,
	0x1402AC960,
	"\x4C\x8B\x05\x00\x00\x00\x00\x4D\x85\xC0\x74\x35\x4C\x63\xC9\x48\xB8\x00\x00\x00\x00\x00\x00\x00\x00\x49\x8B\x48\x08\x49\x2B\x08\x48\xF7\xE9",
	"xxx????xxxxxxxxxx????????xxxxxxxxxx"
)
SIG_SCAN(
	sigDivaPlayback,
	0x14024EB40,
	"\x40\x53\x55\x41\x54\x41\x57\x48\x81\xEC\x00\x00\x00\x00\x0F\x29\x74\x24\x00\x48\x8B\x05\x00\x00\x00\x00\x48\x33\xC4\x48\x89\x44\x24\x00\x80\x39\x00\x45\x0F\xB6\xF9",
	"xxxxxxxxxx????xxxx?xxx????xxxxxxx?xxxxxxx"
)
SIG_SCAN(
	sigDivaPlayback2,
	0x14CC60620,
	"\x40\x53\x48\x83\xEC\x20\x65\x48\x8B\x04\x25\x00\x00\x00\x00\xBA\x00\x00\x00\x00\x48\x8B\x08\x8B\x04\x0A\x39\x05\x00\x00\x00\x00\x7F\x0D",
	"xxxxxxxxxxx????x????xxxxxxxx????xx"
)
SIG_SCAN(
	sigpv_selector_switch__PvSelector__applySel,
	0x1406EFA30,
	"\x40\x57\x48\x81\xEC\x00\x00\x00\x00\x80\xB9\x00\x00\x00\x00\x00\x48\x8B\xF9\x74\x0B\x33\xC0\x48\x81\xC4\x00\x00\x00\x00\x5F\xC3",
	"xxxxx????xx?????xxxxxxxxxx????xx"
)
SIG_SCAN(
	sigMegaMix__CreateTaskWaitScreen,
	0x140653EF0,
	"\x48\x89\x5C\x24\x00\x48\x89\x4C\x24\x00\x57\x48\x83\xEC\x20\x48\x8D\x3D\x00\x00\x00\x00\x48\x89\x7C\x24\x00\x48\x8B\xCF\xE8\x00\x00\x00\x00\x90\x48\x8D\x05\x00\x00\x00\x00\x48\x89\x05\x00\x00\x00\x00\x33\xDB\x48\x89\x1D\x00\x00\x00\x00\x48\x89\x1D\x00\x00\x00\x00\x48\xC7\x05\x00\x00\x00\x00\x00\x00\x00\x00\x48\x8D\x0D\x00\x00\x00\x00\xE8\x00\x00\x00\x00\x90\x48\x8D\x0D\x00\x00\x00\x00\xE8\x00\x00\x00\x00\x48\x89\x1D\x00\x00\x00\x00",
	"xxxx?xxxx?xxxxxxxx????xxxx?xxxx????xxxx????xxx????xxxxx????xxx????xxx????????xxx????x????xxxx????x????xxx????"
)
FUNCTION_PTR(DivaPlaybackStatus2*, __fastcall, getPlaybackStatus2, sigDivaPlayback2Addr);
FUNCTION_PTR(PvSelector*, __fastcall, getPvSelAddr, readRelCall16Address((uint64_t)sigpv_selector_switch__PvSelector__applySelAddr + 0x1D0));
// 可选渲染管线签名：用于将 KTV 歌词插入 pass_sprite 之前（位于谱面 Note 与 2D UI 下方）。
// 签名不匹配时仅禁用底层渲染并自动回退到 OnFrame 顶层渲染，不阻塞 Mod 初始化。
SIG_SCAN(
	sigRenderPassSprite,
	0x1404DAA00,
	"\x48\x89\x5C\x24\x08\x57\x48\x83\xEC\x30\x48\x8B\xDA\x48\x8B\xF9\x48\x8D\x15\x00\x00\x00\x00\xE8\x00\x00\x00\x00\xE8\x00\x00\x00\x00\x33\xC9\xE8\x00\x00\x00\x00",
	"xxxxxxxxxxxxxxxxxxx????x????x????xxx????"
)
SIG_SCAN(
	sigCmdBeginEvent,
	0x1402B8BE0,
	"\x48\x89\x5C\x24\x08\x57\x48\x83\xEC\x20\x49\x8B\xD8\x4C\x8B\xC2\x48\x8B\x3B\x48\x8D\x4F\x04\x48\x89\x0B\x48\x85\xD2\x74\x0F\x48\x8B\x02\x48\x8B\xD1\x49\x8B\xC8\xFF\x50\x18\x48\x8B\x0B\x48\x63\x07\x48\x03\xC1\x48",
	"xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"
)
SIG_SCAN(
	sigFlushDirtyState,
	0x1402BF300,
	"\x4C\x8B\xDC\x53\x57\x48\x81\xEC\x08\x01\x00\x00\x48\x8B\x05\x00\x00\x00\x00\x48\x33\xC4\x48\x89\x84\x24\xF0\x00\x00\x00\x8B\x79\x24\x48\x8B\xD9\x85\xFF\x0F\x84\x2C\x07\x00\x00",
	"xxxxxxxxxxxxxxx????xxxxxxxxxxxxxxxxxxxxxxxxx"
)
FUNCTION_PTR(void, __fastcall, flushRenderDirtyState, sigFlushDirtyStateAddr, void* renderState);

static constexpr wchar_t kUnderNotesMarker[] = L"DIVA_KTV_BG";
static constexpr int32_t kUnderNotesMarkerBytes = static_cast<int32_t>(sizeof(kUnderNotesMarker));
static constexpr int32_t kCmdOpcodeBeginEvent = 0x1C;
static bool g_underNotesHooksReady = false;
static bool g_imguiDx11Ready = false;
static bool g_drewLyricsInSpritePass = false;
static bool g_loggedUnderNotesRt = false;

static void EmitUnderNotesMarker(uint8_t* state) {
	if (!state)
		return;
	uint8_t* cmdbuf = *reinterpret_cast<uint8_t**>(state);
	if (!cmdbuf)
		return;
	uint8_t* capacityEnd = *reinterpret_cast<uint8_t**>(cmdbuf + 0x08);
	uint8_t* writePtr = *reinterpret_cast<uint8_t**>(cmdbuf + 0x10);
	const size_t packetBytes = 8u + static_cast<size_t>(kUnderNotesMarkerBytes);
	if (!writePtr || !capacityEnd || writePtr + packetBytes > capacityEnd)
		return;
	*reinterpret_cast<int32_t*>(writePtr) = kCmdOpcodeBeginEvent;
	*reinterpret_cast<int32_t*>(writePtr + 4) = kUnderNotesMarkerBytes;
	std::memcpy(writePtr + 8, kUnderNotesMarker, sizeof(kUnderNotesMarker));
	*reinterpret_cast<uint8_t**>(cmdbuf + 0x10) = writePtr + packetBytes;
	*reinterpret_cast<uint32_t*>(state + 0x20) |= 2u;
}

static bool RenderKtvLyricsInSpritePass(ID3D11DeviceContext* ctx) {
	if (!ctx || !g_imguiDx11Ready || !ImGui::GetCurrentContext())
		return false;
	if (!ImGui::GetIO().Fonts || !ImGui::GetIO().Fonts->TexID)
		return false;
	if (!LyricManager_Inst.renderLyricsUnderNotes || !LyricManager_Inst.ShouldRenderKtvOverlay())
		return false;

	ID3D11RenderTargetView* savedRtvs[D3D11_SIMULTANEOUS_RENDER_TARGET_COUNT] = {};
	ID3D11DepthStencilView* savedDsv = nullptr;
	ctx->OMGetRenderTargets(D3D11_SIMULTANEOUS_RENDER_TARGET_COUNT, savedRtvs, &savedDsv);

	bool validTarget = false;
	D3D11_TEXTURE2D_DESC texDesc = {};
	if (savedRtvs[0]) {
		ID3D11Resource* res = nullptr;
		savedRtvs[0]->GetResource(&res);
		if (res) {
			ID3D11Texture2D* tex2d = nullptr;
			if (SUCCEEDED(res->QueryInterface(__uuidof(ID3D11Texture2D), reinterpret_cast<void**>(&tex2d))) && tex2d) {
				tex2d->GetDesc(&texDesc);
				validTarget = (texDesc.Width > 0 && texDesc.Height > 0 && texDesc.SampleDesc.Count == 1);
				tex2d->Release();
			}
			res->Release();
		}
	}

	if (!g_loggedUnderNotesRt) {
		g_loggedUnderNotesRt = true;
		std::ofstream diag(to_utf8(FullPathInDllFolder(L"freelyrics-diagnostics.log")), std::ios::app);
		if (diag.is_open()) {
			diag << "under_notes_rt=" << std::dec << texDesc.Width << "x" << texDesc.Height
				<< " fmt=" << texDesc.Format
				<< " samples=" << texDesc.SampleDesc.Count
				<< " valid=" << (validTarget ? 1 : 0) << "\n";
		}
	}

	if (validTarget) {
		ID3D11Buffer* savedPsCb = nullptr;
		ctx->PSGetConstantBuffers(0, 1, &savedPsCb);

		static ImDrawList* underNotesDrawList = nullptr;
		if (!underNotesDrawList)
			underNotesDrawList = new ImDrawList(ImGui::GetDrawListSharedData());

		const ImVec2 rtSize(static_cast<float>(texDesc.Width), static_cast<float>(texDesc.Height));
		underNotesDrawList->_ResetForNewFrame();
		underNotesDrawList->PushTextureID(ImGui::GetIO().Fonts->TexID);
		underNotesDrawList->PushClipRect(ImVec2(0.0f, 0.0f), rtSize, false);
		LyricManager_Inst.DrawKtvOverlay(underNotesDrawList, rtSize);
		underNotesDrawList->PopClipRect();
		underNotesDrawList->PopTextureID();

		if (underNotesDrawList->VtxBuffer.Size > 0 && underNotesDrawList->IdxBuffer.Size > 0) {
			ImDrawList* cmdLists[1] = { underNotesDrawList };
			ImDrawData drawData;
			drawData.Valid = true;
			drawData.CmdLists = cmdLists;
			drawData.CmdListsCount = 1;
			drawData.TotalVtxCount = underNotesDrawList->VtxBuffer.Size;
			drawData.TotalIdxCount = underNotesDrawList->IdxBuffer.Size;
			drawData.DisplayPos = ImVec2(0.0f, 0.0f);
			drawData.DisplaySize = rtSize;
			drawData.FramebufferScale = ImVec2(1.0f, 1.0f);
			ImGui_ImplDX11_RenderDrawData(&drawData);
		}

		ctx->OMSetRenderTargets(D3D11_SIMULTANEOUS_RENDER_TARGET_COUNT, savedRtvs, savedDsv);
		ctx->PSSetConstantBuffers(0, 1, &savedPsCb);
		if (savedPsCb)
			savedPsCb->Release();
	}

	for (auto& rtv : savedRtvs) {
		if (rtv) rtv->Release();
	}
	if (savedDsv)
		savedDsv->Release();
	return validTarget;
}

HOOK(void, __fastcall, _RenderPassSprite, sigRenderPassSprite(), void* renderCtx, void* renderManager) {
	if (g_underNotesHooksReady && g_imguiDx11Ready && renderCtx &&
		LyricManager_Inst.renderLyricsUnderNotes && LyricManager_Inst.ShouldRenderKtvOverlay()) {
		uint8_t* state = *reinterpret_cast<uint8_t**>(renderCtx);
		if (state) {
			if (flushRenderDirtyState)
				flushRenderDirtyState(state);
			EmitUnderNotesMarker(state);
		}
	}
	original_RenderPassSprite(renderCtx, renderManager);
}

HOOK(void, __fastcall, _CmdBeginEvent, sigCmdBeginEvent(),
	ID3D11DeviceContext* ctx, void* annot, uint8_t** cursorPtr)
{
	if (cursorPtr && *cursorPtr) {
		uint8_t* p = *cursorPtr;
		const int32_t byteLen = *reinterpret_cast<const int32_t*>(p);
		if (byteLen == kUnderNotesMarkerBytes &&
			std::memcmp(p + 4, kUnderNotesMarker, sizeof(kUnderNotesMarker)) == 0) {
			*cursorPtr = p + 4 + byteLen;
			if (RenderKtvLyricsInSpritePass(ctx))
				g_drewLyricsInSpritePass = true;
			return;
		}
	}
	original_CmdBeginEvent(ctx, annot, cursorPtr);
}

HOOK(int64_t, __fastcall, _DivaPlayback, sigDivaPlayback(),
	DivaPlaybackStatus* a1, __int64 a2, __int64 a3, char a4)
{
	playbackStatus = a1;
	return original_DivaPlayback(a1, a2, a3, a4);
}

HOOK(char*, __fastcall, _LoadSongAudio, sigLoadSongAudio(),
	__int64 a1,
	__int64 a2,
	std::string* a3,
	unsigned __int8 a4,
	int a5,
	float a6,
	float a7,
	int a8)
{
	// 游戏原函数会消费传入字符串，必须在调用前保存独立路径。
	const std::string audioPath = a3 ? *a3 : std::string();
	LyricManager_Inst.SetSongAudio(audioPath.c_str());
	char* result = original_LoadSongAudio(a1, a2, a3, a4, a5, a6, a7, a8);
	// 加载完成后使用独立副本绑定歌曲对象，禁止读取已消费的 a3。
	NonVocalManager_Inst.OnSongAudio(result == nullptr ? reinterpret_cast<void*>(a1) : nullptr,
		result == nullptr ? audioPath.c_str() : nullptr);
	// OBS 仅观察已有加载结果，不改变歌曲音频加载或增益。
	if (result == nullptr) NotifyDivaRecorder(3, audioPath.c_str());
	return result;
}

HOOK(INT64, __fastcall, _ChangeGameState, sigChangeGameState(), INT64* a, const char* state) {
	// 状态切换可能释放歌曲对象，音频恢复必须在原函数之前完成。
	NonVocalManager_Inst.OnGameState(state);
	// 结束信号须在原函数切出 PV 画面前发布，避免遗漏单曲结果画面及额外轮询延迟。
	NotifyDivaRecorder(1, state);
	INT64 result = original_ChangeGameState(a, state);
#ifdef _DEBUG
	LOG(L"Gamestate changed to : %S", state);
#endif // DEBUG
	LyricManager_Inst.UpdateGameState(state);
	NotifyDivaRecorder(2, state);
	return result;
}
HOOK(void**, __fastcall, _RenderLyricAndTitle, sigRenderLyricAndTitle(),
	float y,
	float x,
	unsigned int scale,
	int a4,
	const char* text,
	char a6,
	unsigned int a7,
	void** a8)
{
	bool isLyric = y == 172.0f;
	if (isLyric) {
		// 原版歌词开关仅控制游戏渲染文本，KTV 缓存层由独立开关控制。
		const char* displayedText = LyricManager_Inst.showInternalLyrics && text ? text : "";
		return original_RenderLyricAndTitle(y, x, scale, a4, displayedText, a6, a7, a8);
	}
	else {
		return original_RenderLyricAndTitle(y, x, scale, a4, text, a6, a7, a8);
	}
}

HOOK(INT64, __fastcall, _UpdateLyrics, sigUpdateLyrics(), void* this_, int index, void* a3) {
	INT64 result = original_UpdateLyrics(this_, index, a3);
	LyricManager_Inst.UpdateLyricIndex(index);
	return result;
}

HOOK(void*, __fastcall, _GetInputState, sigGetInputState(), int player) {
	// TODO: Use this for ImGui's input handler
	// MM+ uses DirectInput for its main game.
	// But since there's no way to capture all keystrokes with this hook, I'll leave this as is.
	// Turns out dw_gui uses Win32 WndProc to handle K&M input as well...
	void* result = original_GetInputState(player);
	if (result && (GetDivaRecorderCapture() || (ImGui::GetCurrentContext() &&
		(ImGui::GetIO().WantCaptureKeyboard || ImGui::GetIO().WantCaptureMouse))))
	{
		return original_GetInputState(1);
		// Since there's no player 2...
	}
	return result;
}

void CreateRenderTarget()
{
	ID3D11Texture2D* pBackBuffer;
	g_pSwapChain->GetBuffer(0, IID_PPV_ARGS(&pBackBuffer));
	if (pBackBuffer) {
		g_pd3dDevice->CreateRenderTargetView(pBackBuffer, NULL, &g_mainRenderTargetView);
		pBackBuffer->Release();
	}
}

void CleanupRenderTarget()
{
	if (g_mainRenderTargetView) { g_mainRenderTargetView->Release(); g_mainRenderTargetView = NULL; }
}

#define VK_G 0x47
#define VK_L 0x4C
#define VK_S 0x53
#define KEY_PRESSED(K) LOWORD(wParam) == K
#define KEY_PRESSED_WITH_CONTROL(K) KEY_PRESSED(K) && GetKeyState(VK_CONTROL)
extern IMGUI_IMPL_API LRESULT ImGui_ImplWin32_WndProcHandler(HWND hWnd, UINT msg, WPARAM wParam, LPARAM lParam);
LRESULT WINAPI WndProc(const HWND hWnd, UINT uMsg, WPARAM wParam, LPARAM lParam) {
	// 先投递给录制面板再消费，不能按旧捕获位提前返回，否则外层宿主会饿死录制UI。
	if (RouteDivaRecorderWindowMessage(reinterpret_cast<uintptr_t>(hWnd), uMsg, wParam, lParam)) {
		// 松键也通知宿主后端，避免在旧面板按下、移到录制区松开后旧上下文永远保持按下。
		const bool release = uMsg == WM_LBUTTONUP || uMsg == WM_RBUTTONUP || uMsg == WM_MBUTTONUP ||
			uMsg == WM_XBUTTONUP || uMsg == WM_KEYUP || uMsg == WM_SYSKEYUP;
		if (release && ImGui::GetCurrentContext()) ImGui_ImplWin32_WndProcHandler(hWnd, uMsg, wParam, lParam);
		return 1;
	}
	if (ImGui_ImplWin32_WndProcHandler(hWnd, uMsg, wParam, lParam))
		return true;
	switch (uMsg) {
	case WM_KEYDOWN:
		if (KEY_PRESSED_WITH_CONTROL(VK_G)) {
			// 以歌词及工具窗口为统一开关，避免字体初始状态不同导致交替显示。
			LyricManager_Inst.showGUI = !LyricManager_Inst.showGUI;
			FontManager_Inst.showGUI = LyricManager_Inst.showGUI;
			Config::SaveGuiVisibility(LyricManager_Inst.showGUI);
			NotifyDivaRecorder(4, nullptr);
		}
		if (KEY_PRESSED_WITH_CONTROL(VK_S)) {
			Config::SaveGlobalConfig();
			MessageBeep(MB_ICONINFORMATION);
		}
		if (KEY_PRESSED_WITH_CONTROL(VK_L)) {
			Config::LoadGlobalConfig();
			MessageBeep(MB_ICONINFORMATION);
		}
		break;
	case WM_SIZE:
		if (g_pd3dDevice != NULL && wParam != SIZE_MINIMIZED)
		{
			CleanupRenderTarget();
			g_pSwapChain->ResizeBuffers(0, (UINT)LOWORD(lParam), (UINT)HIWORD(lParam), DXGI_FORMAT_UNKNOWN, 0);
			CreateRenderTarget();
		}
		return 0;
	case WM_DESTROY:
		PostQuitMessage(0);
		return 0;
	}
	// 后端返回0只表示消息已入队，不能将它误解为允许游戏继续使用该输入。
	if (ImGui::GetCurrentContext() &&
		((uMsg >= WM_MOUSEFIRST && uMsg <= WM_MOUSELAST && ImGui::GetIO().WantCaptureMouse) ||
		(uMsg >= WM_KEYFIRST && uMsg <= WM_KEYLAST && ImGui::GetIO().WantCaptureKeyboard))) return 1;
	return CallWindowProc(originalWndProc, hWnd, uMsg, wParam, lParam);
}

void Config::SaveGlobalConfig() {
	FontManager_Inst.ToConfig(GlobalConfig_Inst);
	LyricManager_Inst.ToConfig(GlobalConfig_Inst);
	GlobalConfig_Inst.ImGuiSettings = ImGui::SaveIniSettingsToMemory();
	GlobalConfig_Inst.Save();
}

void Config::LoadGlobalConfig() {
	GlobalConfig_Inst.Load();
	FontManager_Inst.FromConfig(GlobalConfig_Inst);
	LyricManager_Inst.FromConfig(GlobalConfig_Inst);
	if (GlobalConfig_Inst.ImGuiSettings.size() > 0)
		ImGui::LoadIniSettingsFromMemory(GlobalConfig_Inst.ImGuiSettings.c_str());
	NotifyDivaRecorder(4, nullptr);
}

// 将游戏内实际扫描到的关键地址以稳定的 ASCII 格式落盘，供短启动后直接定位版本或初始化问题。
void WriteSignatureDiagnostics() {
	std::ofstream diagnostics(to_utf8(FullPathInDllFolder(L"freelyrics-diagnostics.log")), std::ios::trunc);
	if (!diagnostics.is_open())
		return;

	diagnostics << "MMFreeLyrics signature diagnostics\n";
	diagnostics << "sigChangeGameState=0x" << std::hex << (uint64_t)sigChangeGameStateAddr << "\n";
	diagnostics << "sigRenderLyricAndTitle=0x" << std::hex << (uint64_t)sigRenderLyricAndTitleAddr << "\n";
	diagnostics << "sigLoadSongAudio=0x" << std::hex << (uint64_t)sigLoadSongAudioAddr << "\n";
	diagnostics << "sigUpdateLyrics=0x" << std::hex << (uint64_t)sigUpdateLyricsAddr << "\n";
	diagnostics << "sigGetInputState=0x" << std::hex << (uint64_t)sigGetInputStateAddr << "\n";
	diagnostics << "sigDivaPlayback=0x" << std::hex << (uint64_t)sigDivaPlaybackAddr << "\n";
	diagnostics << "sigDivaPlayback2=0x" << std::hex << (uint64_t)sigDivaPlayback2Addr << "\n";
	diagnostics << "sigPvSelectorApplySel=0x" << std::hex << (uint64_t)sigpv_selector_switch__PvSelector__applySelAddr << "\n";
	diagnostics << "sigCreateTaskWaitScreen=0x" << std::hex << (uint64_t)sigMegaMix__CreateTaskWaitScreenAddr << "\n";
	diagnostics << "sigRenderPassSprite=0x" << std::hex << (uint64_t)sigRenderPassSpriteAddr << "\n";
	diagnostics << "sigCmdBeginEvent=0x" << std::hex << (uint64_t)sigCmdBeginEventAddr << "\n";
	diagnostics << "sigFlushDirtyState=0x" << std::hex << (uint64_t)sigFlushDirtyStateAddr << "\n";
	diagnostics.flush();
}

// 追加 Init 的阶段标记，便于在游戏提前退出后确定最后成功执行的位置。
void WriteInitializationStage(const char* stage) {
	std::ofstream diagnostics(to_utf8(FullPathInDllFolder(L"freelyrics-diagnostics.log")), std::ios::app);
	if (diagnostics.is_open())
		diagnostics << "stage=" << stage << "\n";
}

// 在 DivaModLoader 调用 Init 后扫描游戏模块并绑定全部 Hook 目标；任一签名缺失时拒绝安装，避免解引用空地址。
bool InitializeGameAddresses() {
	sigChangeGameState();
	sigRenderLyricAndTitle();
	sigLoadSongAudio();
	sigUpdateLyrics();
	sigGetInputState();
	sigDivaPlayback();
	sigDivaPlayback2();
	sigpv_selector_switch__PvSelector__applySel();
	sigMegaMix__CreateTaskWaitScreen();
	sigRenderPassSprite();
	sigCmdBeginEvent();
	sigFlushDirtyState();
	WriteSignatureDiagnostics();
	if (!sigChangeGameStateAddr || !sigRenderLyricAndTitleAddr || !sigLoadSongAudioAddr ||
		!sigUpdateLyricsAddr || !sigGetInputStateAddr ||
		!sigDivaPlaybackAddr || !sigDivaPlayback2Addr ||
		!sigpv_selector_switch__PvSelector__applySelAddr || !sigMegaMix__CreateTaskWaitScreenAddr) {
		LOG(L"游戏版本签名不完整，已跳过歌词 Hook 以避免游戏崩溃。");
		return false;
	}

	original_ChangeGameState = (__ChangeGameState*)sigChangeGameStateAddr;
	original_RenderLyricAndTitle = (__RenderLyricAndTitle*)sigRenderLyricAndTitleAddr;
	original_LoadSongAudio = (__LoadSongAudio*)sigLoadSongAudioAddr;
	original_UpdateLyrics = (__UpdateLyrics*)sigUpdateLyricsAddr;
	original_GetInputState = (__GetInputState*)sigGetInputStateAddr;
	original_DivaPlayback = (__DivaPlayback*)sigDivaPlaybackAddr;
	getPlaybackStatus2 = (DivaPlaybackStatus2* (__fastcall*)())sigDivaPlayback2Addr;
	getPvSelAddr = (PvSelector* (__fastcall*)())readRelCall16Address((uint64_t)sigpv_selector_switch__PvSelector__applySelAddr + 0x1D0);
	if (sigRenderPassSpriteAddr && sigCmdBeginEventAddr && sigFlushDirtyStateAddr) {
		original_RenderPassSprite = (__RenderPassSprite*)sigRenderPassSpriteAddr;
		original_CmdBeginEvent = (__CmdBeginEvent*)sigCmdBeginEventAddr;
		flushRenderDirtyState = (void (__fastcall*)(void*))sigFlushDirtyStateAddr;
		g_underNotesHooksReady = true;
	}
	return getPvSelAddr != nullptr;
}

// 工具窗口跟随歌词设置窗口右侧并顶部对齐，宽度适配内容，高度自动收紧。
void DrawPvToolsPanel() {
	if (!LyricManager_Inst.showGUI)
		return;
	const ImGuiViewport* viewport = ImGui::GetMainViewport();
	const float margin = ImGui::GetStyle().ItemSpacing.x;
	const float preferredWidth = ImGui::GetFontSize() * 34.0f;
	ImVec2 panelPos(viewport->WorkPos.x + margin, viewport->WorkPos.y + margin);
	float panelWidth = (std::min)(preferredWidth, viewport->WorkSize.x - margin * 2.0f);
	if (const ImGuiWindow* lyricWindow = ImGui::FindWindowByName("Lyric [Ctrl+G]")) {
		panelPos = ImVec2(lyricWindow->Pos.x + lyricWindow->Size.x + margin, lyricWindow->Pos.y);
		const float rightSpace = viewport->WorkPos.x + viewport->WorkSize.x - panelPos.x - margin;
		if (rightSpace >= ImGui::GetFontSize() * 22.0f)
			panelWidth = (std::min)(preferredWidth, rightSpace);
		else
			panelPos = ImVec2(lyricWindow->Pos.x, lyricWindow->Pos.y + lyricWindow->Size.y + margin);
	}
	ImGui::SetNextWindowPos(panelPos, ImGuiCond_Always);
	ImGui::SetNextWindowSize(ImVec2(panelWidth, 0.0f), ImGuiCond_Always);
	ImGui::SetNextWindowBgAlpha(0.9f);
	if (ImGui::Begin("PV 工具 [Ctrl+G]", nullptr, ImGuiWindowFlags_AlwaysAutoResize | ImGuiWindowFlags_NoMove)) {
		NonVocalManager_Inst.OnImGUI();
	}
	ImGui::End();
}
extern "C"
{
	void __declspec(dllexport) D3DInit(IDXGISwapChain* swapChain,
		ID3D11Device* device,
		ID3D11DeviceContext* deviceContext) {
		g_pSwapChain = swapChain;
		g_pd3dDevice = device;
		g_pd3dDeviceContext = deviceContext;

		DXGI_SWAP_CHAIN_DESC m_ChainDesc;
		swapChain->GetDesc(&m_ChainDesc);
		CreateRenderTarget();
		window = m_ChainDesc.OutputWindow;
		originalWndProc = (WNDPROC)SetWindowLongPtrA(window, GWLP_WNDPROC, (LONG_PTR)WndProc);

		ImGui_ImplWin32_Init(window);
		ImGui_ImplDX11_Init(g_pd3dDevice, g_pd3dDeviceContext);
		RECT clientRect{};
		if (GetClientRect(window, &clientRect))
			PrepareKtvCompositeResources(ImVec2((float)(clientRect.right - clientRect.left),
				(float)(clientRect.bottom - clientRect.top)));
	}
	void __declspec(dllexport) Init() {
		// 加载器已离开 loader lock 后才解析 DLL 路径，避免 DllMain 中分配字符串导致加载失败。
		InitializeDllFilePath();
		TraceLoggingRegister(g_divaPerformanceProvider);
		// 全局配置对象只在此处填充默认值，避免 DLL 装载期执行业务初始化。
		GlobalConfig_Inst.LoadDefault();
		if (!InitializeGameAddresses())
			return;
		INSTALL_HOOK(_ChangeGameState);
		WriteInitializationStage("hook-change-game-state");
		INSTALL_HOOK(_RenderLyricAndTitle);
		WriteInitializationStage("hook-render-lyric-and-title");
		INSTALL_HOOK(_LoadSongAudio);
		WriteInitializationStage("hook-load-song-audio");
		INSTALL_HOOK(_UpdateLyrics);
		WriteInitializationStage("hook-update-lyrics");
		INSTALL_HOOK(_GetInputState);
		WriteInitializationStage("hook-get-input-state");
		INSTALL_HOOK(_DivaPlayback);
		WriteInitializationStage("hook-diva-playback");
		if (g_underNotesHooksReady) {
			INSTALL_HOOK(_RenderPassSprite);
			INSTALL_HOOK(_CmdBeginEvent);
			WriteInitializationStage("hook-under-notes-render");
		}
		ImGui::CreateContext();
		WriteInitializationStage("imgui-context");
		SET_IMGUI_DEFAULT_FLAGS;
		WriteInitializationStage("imgui-default-flags");
		Config::LoadGlobalConfig();
		WriteInitializationStage("config-load");
		LyricManager_Inst.Init(GlobalConfig_Inst);
		WriteInitializationStage("lyric-manager-init");
		FontManager_Inst.Init(GlobalConfig_Inst);
		WriteInitializationStage("font-manager-init");
		// Prepare addresses from sigs
		playbackStatus = new DivaPlaybackStatus; // acquried by the hook
		WriteInitializationStage("playback-status-allocate");
		playbackStatus2 = getPlaybackStatus2();
		WriteInitializationStage("playback-status2-read");
		pvsel = getPvSelAddr();
		WriteInitializationStage("pv-selector-read");
		PVWaitScreenInfo = (PVWaitScreenInfoStruct*)readLongMOVAddress(
			(uint64_t)sigMegaMix__CreateTaskWaitScreenAddr + 0x34
		);
		WriteInitializationStage("wait-screen-read");
		// 工具管理器在地址与 ImGui 就绪后初始化，功能默认关闭。
		NonVocalManager_Inst.Init();
		WriteInitializationStage("pv-tools-init");
	}
	void __declspec(dllexport) OnFrame(IDXGISwapChain* m_pSwapChain) {
		DivaPerformanceScope frameScope("帧总耗时");
		{ DivaPerformanceScope scope("歌词状态"); LyricManager_Inst.OnFrame(); }
		{ DivaPerformanceScope scope("音频控制"); NonVocalManager_Inst.OnFrame(); }
		{ DivaPerformanceScope scope("字体更新"); FontManager_Inst.OnFrame(); }
		{ DivaPerformanceScope scope("透明合成资源预热"); PrepareKtvCompositeResources(ImGui::GetIO().DisplaySize); }

		{
			DivaPerformanceScope scope("图形帧准备及图集上传");
			ImGui_ImplDX11_NewFrame();
			g_imguiDx11Ready = true;
			ImGui_ImplWin32_NewFrame();
			ImGui::NewFrame();
		}

		const bool drawOverlayInOnFrame = !g_drewLyricsInSpritePass;
		g_drewLyricsInSpritePass = false;
		{ DivaPerformanceScope scope("歌词及注音绘制"); LyricManager_Inst.OnImGUI(drawOverlayInOnFrame); }
		{ DivaPerformanceScope scope("字体面板"); FontManager_Inst.OnImGUI(); }
		{ DivaPerformanceScope scope("音频及OBS面板"); DrawPvToolsPanel(); }

		{ DivaPerformanceScope scope("绘制数据生成"); ImGui::Render(); }
		{ DivaPerformanceScope scope("DX11提交及透明合成"); ImGui_ImplDX11_RenderDrawData(ImGui::GetDrawData()); }
	}
}
