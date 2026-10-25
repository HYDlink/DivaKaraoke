#include <globals.h>
#include <managers/font_manager.h>
#include <srtparser/srtparser.h>
// 仅在测试中检查时间线内容；实际加载与状态切换仍调用生产实现。
#define private public
#include <managers/lyric_manager.h>
#undef private

// 回归不创建图形设备，只替换字体管理器的字符集收集依赖。
FontManager& GetFontManager() {
    static FontManager manager{};
    return manager;
}

// 测试字体依赖记录真实歌词与 Ruby 字符，不加载字体文件。
int FontManager::UpdateCharset(std::wstring chars) {
    int added = 0;
    for (wchar_t ch : chars) added += charset.emplace(ch, 1).second ? 1 : 0;
    return added;
}

// 回归不操作配置文件；若误调用界面保存路径则立即报错。
void Config::SaveGlobalConfig() {
    throw std::runtime_error("回归不应保存用户配置");
}

// 回归不操作配置文件；若误调用界面加载路径则立即报错。
void Config::LoadGlobalConfig() {
    throw std::runtime_error("回归不应读取用户配置");
}

// 写入隔离目录中的 UTF-8 测试歌词，不触碰用户缓存。
void WriteFixture(const std::filesystem::path& file, const std::string& text) {
    std::ofstream output(file, std::ios::binary | std::ios::trunc);
    output << text;
    if (!output) throw std::runtime_error("测试歌词写入失败");
}

// 断言失败时输出可定位的中文说明。
void Require(bool condition, const char* description) {
    if (!condition) throw std::runtime_error(description);
}

// 检查缓存与共享算法一致，并覆盖调字号、切换轨道、重建字体及曲内预告变化。
void VerifyRenderCache(LyricManager& manager) {
    ImGui::CreateContext();
    auto& io = ImGui::GetIO();
    io.IniFilename = nullptr;
    io.DisplaySize = ImVec2(1920, 1080);
    FontManager_Inst.font = io.Fonts->AddFontDefault();
    io.Fonts->Build();
    io.DeltaTime = 1.0f / 60;
    ImGui::NewFrame();
    manager.ktvPreCueMs = 3000;
    manager.ktvCurrentColumnX = 0.04f; manager.ktvNextColumnX = 0.96f;
    manager.ktvCurrentRowY = 0.66f; manager.ktvNextRowY = 0.81f;
    FontManager_Inst.fontSize = 90;
    FontManager_Inst.strokeSize = 4;
    FontManager_Inst.shadowOffset = ImVec2(3, 3);
    const auto& layouts = manager.GetRenderLayouts();
    Require(layouts.size() == manager.lyricTimeline.size(), "缓存布局行数不正确");
    const auto* layoutData = layouts.data();
    Require(manager.GetRenderLayouts().data() == layoutData, "未修改设置时重建了布局");
    const LyricLine& line = manager.lyricTimeline.front();
    for (int step = 0; step < 6; ++step) {
        if (step == 1) FontManager_Inst.fontSize = 75;
        if (step == 2) { FontManager_Inst.lyricAtlasScale = 2; manager.ktvNextColumnX = 0.8f; }
        if (step == 3) { ++FontManager_Inst.atlasRevision; manager.lyricWindowOpacity = 0.5f; }
        if (step == 4) { manager.ktvCurrentRowY = 0.7f; manager.ktvPreCueMs = 6000; manager.GetRenderLayouts(); }
        for (int lane : { 0, 1, 0 }) {
            const KtvGeometryStyle style = { FontManager_Inst.fontSize, FontManager_Inst.strokeSize,
                FontManager_Inst.shadowOffset, manager.lyricWindowOpacity > 0 ? 18.0f : 0.0f, FontManager_Inst.lyricAtlasScale };
            const auto expected = GetKtvLineGeometry(FontManager_Inst.font, style.referenceFontSize * style.displayScale,
                line, style, lane, 1920 * manager.ktvCurrentColumnX, 1920 * manager.ktvNextColumnX,
                1080 * (lane == 0 ? manager.ktvCurrentRowY : manager.ktvNextRowY));
            const auto actual = manager.GetRenderGeometry(line, lane);
            Require(actual.fontSize == expected.fontSize && actual.position.x == expected.position.x &&
                actual.position.y == expected.position.y && actual.bounds.z == expected.bounds.z &&
                actual.textSize.x == expected.textSize.x, "几何缓存设置失效后与原算法不一致");
        }
    }
    manager.ClearRenderCache();
    Require(manager.renderLayouts.empty() && manager.renderGeometries.empty(), "清理后仍保留前一曲显示缓存");
    ImGui::EndFrame();
    ImGui::DestroyContext();
    FontManager_Inst.font = nullptr;
    std::cout << "通过：布局复用及字体版本、字号、倍率、安全区、轨道和背景的几何缓存失效。\n";
}

// 用真实歌词管理器及 SRT/Ruby parser 验证不经过选曲界面的连续切歌。
// 验证真实导出字级旁路、汉字多音节/空档和错误输入的原子回退。
void VerifyCharacterTiming(LyricManager& manager, PvSelector& selector, const std::filesystem::path& root) {
    const auto cache = std::filesystem::path("artifacts/singer-full-export/cache");
    const auto timingPath = root / "lyrics/PV045.timing.tsv";
    for (const auto* suffix : { ".srt", ".ruby.tsv" })
        std::filesystem::copy_file(cache / (std::string("PV045") + suffix), root / "lyrics" / (std::string("PV045") + suffix), std::filesystem::copy_options::overwrite_existing);
    std::filesystem::copy_file("artifacts/v3-character-timing/candidates/PV045.timing.tsv", timingPath, std::filesystem::copy_options::overwrite_existing);
    selector.PVID = 45; manager.OnLyricsBegin();
    size_t count = 0;
    for (const auto& line : manager.lyricTimeline) count += line.characterTiming.timed;
    Require(count == 12 && manager.lyricTimeline.size() == 24, "真实PV045字级文件未完整通过生产加载");
    const auto& span = manager.lyricTimeline.front().characterTiming.spans.front();
    Require(span.start == 0 && span.length == 1 && span.steps.size() == 3, "頭未保持一个汉字三个读音段");
    Require(EvaluateCharacterTimingSpan(span, 16000) == 0 && EvaluateCharacterTimingSpan(span, 18000) == 1, "字级首尾钳制错误");
    const auto& first = span.steps.front();
    Require(fabs(EvaluateCharacterTimingSpan(span, first.endMs) - 1.0f/3) < 0.0001f, "首个读音结束没有到达字内三分之一");
    Require(fabs(EvaluateCharacterTimingSpan(span, (first.endMs + span.steps[1].startMs) / 2) - 1.0f/3) < 0.0001f, "字内停顿时进度继续移动");
    const auto wide = CharacterTimingWide(u8"𠮷あ");
    Require(wide.size() == 3 && !IsCharacterTimingBoundary(wide, 1) && IsCharacterTimingBoundary(wide, 2), "UTF-16代理项边界校验错误");
    Require(UnescapeCharacterTimingText("a\\tb\\n\\\\") == "a\tb\n\\", "TSV转义回读错误");
    std::ifstream file(timingPath, std::ios::binary);
    const std::string original((std::istreambuf_iterator<char>(file)), {});
    const auto srt = root / "lyrics/PV045.srt", ruby = root / "lyrics/PV045.ruby.tsv";
    // 用同一生产加载器验证取整修复的13行候选，随后恢复已部署12行夹具继续错误回归。
    const auto corrected = std::filesystem::path("artifacts/v3-character-timing/rounding-fix/PV045.timing.tsv");
    if (std::filesystem::exists(corrected)) {
        Require(manager.LoadCharacterTimingSidecar(corrected.wstring(), srt.wstring(), ruby.wstring()), "取整修复候选未通过生产加载");
        size_t correctedCount = 0;
        for (const auto& line : manager.lyricTimeline) correctedCount += line.characterTiming.timed;
        Require(correctedCount == 13 && manager.lyricTimeline[11].characterTiming.timed
            && !manager.lyricTimeline[9].characterTiming.timed, "取整修复没有只恢复第12行");
        Require(manager.lyricTimeline[11].characterTiming.spans.back().steps.back().endMs == 80466,
            "修复候选仍越过SRT行尾");
        Require(manager.LoadCharacterTimingSidecar(timingPath.wstring(), srt.wstring(), ruby.wstring()), "取整候选测试后未能恢复基线");
        std::cout << "通过：取整修复13行候选被生产加载器接受，真实跨行第10句仍回退。\n";
    }
    // 使用多种独立破坏方式，覆盖指纹、版本、重复行、整数、基准单位与时间分数。
    std::vector<std::string> invalid;
    // 显式v3才允许持续到显示窗内的提前首音；启动时直接恢复实际进度，不从零重新渐变。
    auto lead = original;
    // 精确改写夹具的一处字段，确保测试命中真实生产格式。
    const auto replaceOnce = [](std::string& value, const std::string& before, const std::string& after) {
        const auto position = value.find(before);
        Require(position != std::string::npos, "提前首音夹具未命中字段");
        value.replace(position, before.size(), after);
    };
    replaceOnce(lead, "META\t1\t45", "META\t3\t45");
    replaceOnce(lead, "STEP\t1\t1\t1\t16344\t16729\t0\t1\t3\tmouth_proxy",
        "STEP\t1\t1\t1\t16144\t16729\t0\t1\t3\tmouth_lead_proxy");
    replaceOnce(lead, "RUBY\t1\t1\t0\t1\t16344\t16729\tmouth_proxy",
        "RUBY\t1\t1\t0\t1\t16144\t16729\tmouth_lead_proxy");
    WriteFixture(timingPath, lead);
    Require(manager.LoadCharacterTimingSidecar(timingPath.wstring(), srt.wstring(), ruby.wstring()), "v3合法提前首音被拒绝");
    const auto& leadLine = manager.lyricTimeline.front();
    const float leadProgress = EvaluateCharacterTimingSpan(leadLine.characterTiming.spans.front(), leadLine.startMs);
    Require(leadLine.startMs == 16244 && leadLine.characterTiming.mouthLead && leadProgress > 0 && leadProgress < 1.0f/3,
        "提前首音改变了SRT或在显示窗开始时错误归零");
    auto legacyLead = lead;
    replaceOnce(legacyLead, "META\t3\t45", "META\t2\t45"); invalid.push_back(legacyLead);
    auto tooEarly = lead;
    replaceOnce(tooEarly, "\t16144\t", "\t15000\t"); invalid.push_back(tooEarly);
    auto unmarked = lead;
    replaceOnce(unmarked, "mouth_lead_proxy", "mouth_proxy"); invalid.push_back(unmarked);
    auto ended = lead;
    replaceOnce(ended, "STEP\t1\t1\t1\t16144\t16729", "STEP\t1\t1\t1\t16144\t16200"); invalid.push_back(ended);
    std::cout << "通过：v3正文/Ruby提前首音、SRT显示窗保持、绝对进度，以及旧协议/超界/未标记/已结束拒绝。\n";
    invalid.push_back(original.substr(0, original.find('\n') + 1));
    invalid.push_back(original + "LINE\t1\t16244\t23355\tfallback\t错误\n");
    for (const auto& change : std::vector<std::pair<std::string,std::string>>{
        {"META\t1\t45", "META\t99\t45"}, {"\tms\tutf16\t", "\tcs\tutf16\t"},
        {"STEP\t1\t1\t1\t16344", "STEP\t1\t1\t1\t999999999999"},
        {"\t0\t1\t3\tmouth_proxy", "\t2\t1\t3\tmouth_proxy"},
        {"\ttimed\t", "\tfallback\t"}, {"mouth_proxy", "unknown_basis"}}) {
        auto copy = original; const auto where = copy.find(change.first);
        Require(where != std::string::npos, "损坏夹具没有命中实际导出字段");
        copy.replace(where, change.first.size(), change.second); invalid.push_back(copy);
    }
    for (const auto& content : invalid) {
        WriteFixture(timingPath, content);
        Require(!manager.LoadCharacterTimingSidecar(timingPath.wstring(), srt.wstring(), ruby.wstring()), "损坏字级旁路未被拒绝");
        for (const auto& line : manager.lyricTimeline) Require(!line.characterTiming.timed, "损坏后残留部分字级数据");
        Require(manager.lyricTimeline.front().text == u8"頭の中で聞こえる君の声が", "字级错误破坏了SRT正文");
    }
    WriteFixture(timingPath, original);
    WriteFixture(ruby, "# 字形相同也不能绕过文件指纹\n");
    Require(!manager.LoadCharacterTimingSidecar(timingPath.wstring(), srt.wstring(), ruby.wstring()), "Ruby变更后仍接受旧字级时间");
    std::filesystem::copy_file(cache / "PV045.ruby.tsv", ruby, std::filesystem::copy_options::overwrite_existing);
    manager.OnLyricsBegin(); Require(manager.lyricTimeline.front().characterTiming.timed, "重播没有重新绑定字级时间");
    selector.PVID = 900002; manager.OnLyricsBegin();
    Require(!manager.lyricTimeline.front().characterTiming.timed, "连播没有清除上一曲字级时间");
    std::cout << "通过：PV045真实生产加载12行、汉字三音节、停顿/跳转、代理对、转义及损坏回退。\n";
}

// 验证A/B曲中即时切换、独立文件和v4非法证据拒绝，不经过游戏Hook。
void VerifyAudioSchemeSwitch(LyricManager& manager, PvSelector& selector, const std::filesystem::path& root,
    const std::filesystem::path& a, const std::filesystem::path& b) {
    for (const auto* suffix : { ".srt", ".ruby.tsv", ".timing.tsv" })
        std::filesystem::copy_file(a / (std::string("PV045") + suffix), root / "lyrics" / (std::string("PV045") + suffix), std::filesystem::copy_options::overwrite_existing);
    const auto audioPath = root / "lyrics/PV045.timing.audio.tsv";
    std::filesystem::copy_file(b / "PV045.timing.tsv", audioPath, std::filesystem::copy_options::overwrite_existing);
    selector.PVID = 45; manager.audioCharacterTimingEnabled = false; manager.OnLyricsBegin();
    size_t before = 0; for (const auto& line : manager.lyricTimeline) before += line.characterTiming.timed;
    Require(before == 22, "A/B测试的A基线不是22行");
    manager.audioCharacterTimingEnabled = true;
    Require(manager.ReloadSelectedCharacterTiming(), "即时切换B失败");
    size_t after = 0; for (const auto& line : manager.lyricTimeline) after += line.characterTiming.timed;
    Require(after == 24 && manager.lyricTimeline[0].characterTiming.audioCtc, "B没有加载24行独立音频候选");
    const auto first = manager.lyricTimeline[0].characterTiming.spans[0].steps[0];
    std::ifstream input(audioPath, std::ios::binary);
    const std::string original((std::istreambuf_iterator<char>(input)), {});
    // 每次只破坏一个独立字段，检查整份原子拒绝且不暗中混入A。
    for (const auto& change : std::vector<std::pair<std::string,std::string>>{
        {"META\t4\t45", "META\t3\t45"}, {"audio_ctc", "mouth_proxy"},
        {"STEP\t1\t1\t1\t" + std::to_string(first.startMs), "STEP\t1\t1\t1\t0"}}) {
        auto broken = original; const auto position = broken.find(change.first);
        Require(position != std::string::npos, "音频非法夹具没有命中");
        broken.replace(position, change.first.size(), change.second); WriteFixture(audioPath, broken);
        Require(!manager.ReloadSelectedCharacterTiming(), "非法音频标签、版本或缓冲越界被接受");
        for (const auto& line : manager.lyricTimeline) Require(!line.characterTiming.timed, "音频失败后混入旧A/B数据");
    }
    WriteFixture(audioPath, original);
    Require(manager.ReloadSelectedCharacterTiming(), "恢复B失败");
    manager.audioCharacterTimingEnabled = false;
    Require(manager.ReloadSelectedCharacterTiming(), "即时切回A失败");
    size_t restored = 0; for (const auto& line : manager.lyricTimeline) restored += line.characterTiming.timed;
    Require(restored == before && !manager.lyricTimeline[0].characterTiming.audioCtc, "切回A改变原计时或仍标为B");
    std::cout << "通过：A22/B24曲中即时切换、v4独立证据、非法版本/混合标签/越界原子拒绝。\n";
}

// 用真实管理器执行行级与字级生命周期回归。
int main(int argc, char** argv) {
    SetConsoleOutputCP(CP_UTF8);
    try {
        const auto root = std::filesystem::absolute("artifacts/lyric-playlist-build/fixtures");
        std::filesystem::create_directories(root / "lyrics");
        wcscpy_s(DllFilePathBuffer, (root / "MMFreeLyrics.dll").c_str());
        WriteFixture(root / "lyrics/PV900001.srt", "1\n00:00:00,000 --> 00:00:02,000\n前曲\n\n");
        WriteFixture(root / "lyrics/PV900001.ruby.tsv", "1\t0:2:ぜんきょく\n");
        WriteFixture(root / "lyrics/PV900001.singers.tsv", "# singers-v1\t900001\t1\n# performer\t0\tMIK\n# performer\t1\tRIN\n1\t0\t2000\tMIK,RIN\t前曲\n");
        WriteFixture(root / "lyrics/PV900002.srt", "1\n00:00:00,000 --> 00:00:02,000\n次曲\n\n");
        WriteFixture(root / "lyrics/PV900002.ruby.tsv", "1\t0:2:じきょく\n");
        WriteFixture(root / "lyrics/PV900002.singers.tsv", "# singers-v1\t900002\t1\n# performer\t0\tLEN\n# performer\t1\tKAI\n1\t0\t2000\tLEN,KAI\t次曲\n");
        // 明确保持下一首无歌词，用于验证缺失文件不会留下旧时间线。
        std::filesystem::remove(root / "lyrics/PV900003.srt");
        WriteFixture(root / "lyrics/PV900004.srt", "这不是有效的 SRT\n");
        PvSelector selector{};
        DivaPlaybackStatus clock{};
        DivaPlaybackStatus2 playing{};
        pvsel = &selector;
        playbackStatus = &clock;
        playbackStatus2 = &playing;
        clock.currentPlaybackTime = 0.5f;
        playing.isPlaying = 1;
        LyricManager manager{};
        manager.useExternalLyrics = true;
        selector.PVID = 900001;
        manager.UpdateGameState("PV POST PROCESS TASK");
        manager.OnFrame();
        Require(manager.shouldShowLyrics() && manager.GetCurrentLyricLine() == "前曲", "第一首歌词未加载");
        Require(manager.lyricTimeline.at(0).rubySpans.at(0).ruby == "ぜんきょく", "第一首 Ruby 未加载");
        Require(manager.lyricTimeline.at(0).singers == std::vector<std::string>({ "MIK", "RIN" }), "第一首合唱身份未加载");

        selector.PVID = 900002;
        Require(!manager.shouldShowLyrics(), "PVID 已切换时仍允许渲染旧歌词");
        // 不经过 PVsel/PV_STAGE，直接准备下一首，覆盖原问题的触发路径。
        manager.UpdateGameState("PV POST PROCESS TASK");
        Require(manager.GetCurrentLyricLine() == "次曲", "直接切歌仍沿用上一首歌词");
        Require(manager.lyricTimeline.at(0).rubySpans.at(0).ruby == "じきょく", "下一首仍沿用旧 Ruby");
        Require(manager.currentSingerIds == std::vector<std::string>({ "LEN", "KAI" }), "下一首仍沿用旧歌手身份");
        std::cout << "通过：两首连续播放正确切换歌词与 Ruby。\n";

        selector.PVID = 900001;
        manager.OnFrame();
        Require(manager.lyricTimeline.empty() && manager.GetCurrentLyricLine().empty(), "切歌首帧未清空旧时间线");
        manager.UpdateGameState("PV_STAGE");
        manager.UpdateGameState("PV POST PROCESS TASK");
        Require(manager.GetCurrentLyricLine() == "前曲", "加载状态后未绑定新曲");
        manager.UpdateGameState("PV_STAGE");
        Require(!manager.shouldShowLyrics() && manager.lyricTimeline.empty(), "加载界面仍保留旧歌词");
        manager.UpdateGameState("PV POST PROCESS TASK");
        // 同曲循环时文件更新也必须重新读取，不能只比较 PVID。
        manager.UpdateLyricIndex(99);
        WriteFixture(root / "lyrics/PV900001.srt", "1\n00:00:00,000 --> 00:00:02,000\n循环新词\n\n");
        manager.UpdateGameState("PV POST PROCESS TASK");
        Require(manager.GetCurrentLyricLine() == "循环新词" && manager.lyricIndex == 0, "同曲循环未重建歌词状态");
        Require(manager.lyricTimeline.at(0).singers.empty() && manager.currentSingerIds.empty(), "全文已改变仍使用旧歌手文件");
        // 持久化使用隔离模组目录，验证四色及阴影、开关和自定义第三歌手。
        manager.LoadSingerSettings();
        manager.singerPalettes["CUSTOM_THIRD"] = DefaultSingerPalette("CUSTOM_THIRD");
        manager.singerPalettes["RIN"].beforeStroke = ImVec4(0.11f, 0.22f, 0.33f, 0.44f);
        manager.singerPalettes["RIN"].afterFill = ImVec4(0.45f, 0.56f, 0.67f, 0.78f);
        manager.singerColorsEnabled = false; manager.singerChorusGradient = false; manager.singerChorusVertical = false;
        Require(manager.SaveSingerSettings(), "独立歌手配置保存失败");
        manager.singerChorusVertical = true;
        manager.singerPalettes.clear(); manager.LoadSingerSettings();
        Require(!manager.singerChorusVertical,"横向模式没有独立持久化");
        Require(manager.singerPalettes.count("CUSTOM_THIRD") && !manager.singerColorsEnabled && !manager.singerChorusGradient, "配置未保存自定义身份与开关");
        Require(std::fabs(manager.singerPalettes.at("RIN").beforeStroke.w - 0.44f) < 0.001f && std::fabs(manager.singerPalettes.at("RIN").afterFill.y - 0.56f) < 0.001f, "未唱描边或已唱填充没有独立持久化");
        std::cout << "通过：歌手旁路切歌、全文强绑定、四种颜色及自定义第三歌手持久化。\n";
        VerifyRenderCache(manager);
        manager.OnFrame();
        playing.isPlaying = 0;
        manager.OnFrame();
        Require(manager.shouldShowLyrics() && manager.GetCurrentLyricLine() == "循环新词", "暂停错误清除了当前歌词");
        manager.UpdateGameState(nullptr);
        std::cout << "通过：提前切换 PVID、加载清理、同曲循环、暂停与空状态。\n";

        selector.PVID = 900003;
        manager.UpdateGameState("PV POST PROCESS TASK");
        Require(manager.lyricTimeline.empty() && manager.GetCurrentLyricLine().empty(), "缺少歌词文件时保留了上一首");
        selector.PVID = 900004;
        manager.UpdateGameState("PV POST PROCESS TASK");
        Require(manager.lyricTimeline.empty(), "无效 SRT 未清空时间线");
        manager.UpdateGameState("PVsel");
        Require(!manager.shouldShowLyrics() && manager.loadedPvid == -1, "退出选曲未释放曲目绑定");
        pvsel = nullptr;
        manager.UpdateGameState("PV POST PROCESS TASK");
        Require(!manager.shouldShowLyrics(), "无有效选曲时不应展示歌词");
        std::cout << "通过：缺失/无效 SRT、退出选曲与无选曲指针。\n";
        // 使用实际生产SRT及本轮生成旁路，验证六首完整行号与全文匹配。
        pvsel = &selector;
        for (int id : { 41, 62, 728, 802, 611, 268 }) {
            char stem[32]; sprintf_s(stem, "PV%03d", id);
            const auto filename = std::string(stem);
            std::filesystem::copy_file(std::filesystem::path("artifacts/furigana-official-alignment/cache") / (filename + ".srt"), root / "lyrics" / (filename + ".srt"), std::filesystem::copy_options::overwrite_existing);
            std::filesystem::copy_file(std::filesystem::path("artifacts/singer-mvp/cache") / (filename + ".singers.tsv"), root / "lyrics" / (filename + ".singers.tsv"), std::filesystem::copy_options::overwrite_existing);
            selector.PVID = id; manager.OnLyricsBegin();
            Require(!manager.currentSingerIds.empty(), "实际歌曲歌手旁路没有通过生产字幕全文绑定");
            if (id == 802) {
                Require(manager.lyricTimeline.at(38).singers == std::vector<std::string>({"MIK", "LUK"}), "用户已校对的愛Dee第39句身份不符");
                Require(manager.lyricTimeline.at(41).singers == std::vector<std::string>({"MIK", "LUK"}), "用户已校对的愛Dee第42句身份不符");
            }
            if (id == 268) for (const auto& line : manager.lyricTimeline)
                Require(line.singers == std::vector<std::string>({"MIK"}), "六个初音复制角色产生了假合唱");
        }
        std::cout << "通过：六首真实字幕歌手强绑定、愛Dee人工校对样本及六初音身份归并。\n";
        // 按真实批量目录动态加载全部歌手旁路，不用固定PV名单决定验收范围。
        if (argc > 1) {
            const std::filesystem::path batch(argv[1]);
            size_t checked = 0;
            for (const auto& file : std::filesystem::directory_iterator(batch)) {
                const std::string name = file.path().filename().string();
                const std::string suffix = ".singers.tsv";
                if (!file.is_regular_file() || name.size() <= suffix.size() || name.substr(name.size()-suffix.size()) != suffix) continue;
                const std::string stem = name.substr(0,name.size()-suffix.size());
                const int id = std::stoi(stem.substr(2));
                std::filesystem::copy_file(batch/(stem+".srt"),root/"lyrics"/(stem+".srt"),std::filesystem::copy_options::overwrite_existing);
                std::filesystem::copy_file(file.path(),root/"lyrics"/name,std::filesystem::copy_options::overwrite_existing);
                selector.PVID = id; manager.OnLyricsBegin();
                Require(!manager.currentSingerIds.empty(),(std::string("真实批量旁路未通过生产SRT绑定：")+stem).c_str());
                ++checked;
            }
            Require(checked > 0,"真实批量目录中没有歌手旁路");
            std::cout << "通过：生产C++加载器动态验证" << checked << "首批量歌手旁路与实际SRT。\n";
        }
        if (std::filesystem::exists("artifacts/v3-character-timing/candidates/PV045.timing.tsv"))
            VerifyCharacterTiming(manager, selector, root);
        // 逐份调用生产解析器并核对每行状态，全部回退的文件也必须是合法文件。
        if (argc > 1) {
            const std::filesystem::path batch(argv[1]);
            size_t checked = 0, totalTimed = 0;
            for (const auto& file : std::filesystem::directory_iterator(batch)) {
                const auto name = file.path().filename().string();
                const std::string suffix = ".timing.tsv";
                if (!file.is_regular_file() || name.size() <= suffix.size() || name.substr(name.size()-suffix.size()) != suffix) continue;
                const auto stem = name.substr(0, name.size()-suffix.size());
                for (const auto* extension : {".srt", ".ruby.tsv"})
                    std::filesystem::copy_file(batch/(stem+extension), root/"lyrics"/(stem+extension), std::filesystem::copy_options::overwrite_existing);
                selector.PVID = std::stoi(stem.substr(2)); manager.OnLyricsBegin();
                Require(manager.LoadCharacterTimingSidecar(file.path().wstring(), (root/"lyrics"/(stem+".srt")).wstring(),
                    (root/"lyrics"/(stem+".ruby.tsv")).wstring()), (std::string("曲库字级加载失败：")+stem).c_str());
                std::ifstream input(file.path()); std::string record; size_t line = 0;
                while (std::getline(input, record)) if (record.rfind("LINE\t", 0) == 0) {
                    const bool timed = record.find("\ttimed\t") != std::string::npos;
                    Require(line < manager.lyricTimeline.size() && manager.lyricTimeline[line].characterTiming.timed == timed,
                        (std::string("曲库逐行状态不符：")+stem).c_str());
                    totalTimed += timed; ++line;
                }
                Require(line == manager.lyricTimeline.size(), "曲库字级行数不符"); ++checked;
            }
            if (checked) std::cout << "通过：生产加载器核对" << checked << "首字级文件及" << totalTimed << "行可用状态。\n";
        }
        if (argc > 2) VerifyAudioSchemeSwitch(manager, selector, root, argv[1], argv[2]);
        return 0;
    }
    catch (const std::exception& error) {
        std::cerr << "歌词播放列表回归失败：" << error.what() << '\n';
        return 1;
    }
}
