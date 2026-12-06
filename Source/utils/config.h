#pragma once
#include <globals.h>

#define ASSIGN_TO_TABLE(v) table[#v] = toml::value(v);
#define VEC4_TO_RGBA(name) float name ## R = name.x;float name ## G = name.y;float name ## B = name.z;float name ## A = name.w;
#define VEC2_TO_XY(name) float name ## X = name.x;float name ## Y = name.y;

class Config
{
public:
	// FontManager
	std::string fontnameDefault;
	std::string fontnameWithCharset;
	float fontSize;
	float fontSizeImGui;
	int strokeSize;
	bool isBold;
	bool isItalic;
	ImVec4 fillColor;
	ImVec4 strokeColor;
	ImVec4 shadowColor;
	ImVec2 shadowOffset;
	bool showFontManagerGUI;
	// LyricManager
	float lyricWindowOpacity;
	bool showLyricsManagerGUI;
	bool useExternalLyrics;
	bool showInternalLyrics;
	bool showLyrics;
	int lyricDockingStyle;
	int lyricPivotStyle;
	ImVec2 lyricPivotOffset;
	std::string lyricFormat;
	// KTV ワイプ渲染
	ImVec4 ktvBeforeFillColor;
	ImVec4 ktvBeforeStrokeColor;
	ImVec4 ktvBeforeShadowColor;
	ImVec4 ktvAfterFillColor;
	ImVec4 ktvAfterStrokeColor;
	ImVec4 ktvAfterShadowColor;
	float ktvCurrentColumnX;
	float ktvNextColumnX;
	float ktvCurrentRowY;
	float ktvNextRowY;
	int ktvPreCueMs;
	int ktvNativeWipeEstimateMs;
	bool ktvWipeEnabled;
    // 实验口型逐字填唱的独立开关，旧配置缺省关闭。
    bool characterTimingEnabled = false;
    // 方案B独立音频旁路，默认仍保留A口型。
    bool audioCharacterTimingEnabled = false;
    // 原版MiliKara候选独立开关，优先于A/B且缺失时整句回退。
    bool miliKaraCharacterTimingEnabled = false;
    // 可独立回退的局部视觉扫光平滑；缺字段时保持旧效果。
    bool visualWipePostprocessEnabled = false;
	bool renderLyricsUnderNotes = true;
	bool ktvPreviewEnabled;
	// ImGui Styles
	float WindowBorderSize;
	float WindowRounding;
	float FontGlobalScale;
	std::string ImGuiSettings;
	toml::value config;

	void LoadDefault();
	Config() = default;
	bool Save();
	bool Load();
	static void SaveGlobalConfig();
	static void LoadGlobalConfig();
	static bool SaveGuiVisibility(bool show);
};
// 首次使用时创建配置对象，避免 DLL 装载期构造含 STL/TOML 成员的全局对象。
Config& GetGlobalConfig();
#define GlobalConfig_Inst GetGlobalConfig()
