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

// 验证弱界证据、局部预算、解析单调性、长音休止保护，以及开关和MiliKara独立。
void VerifyVisualWipePostprocess() {
    LyricLine line{0,2000,u8"おお"};
    line.characterTiming.timed=true;
    line.characterTiming.spans={{0,2,u8"おお","group",{{1000,1080,0,1,2},{1080,1480,1,2,2}}}};
    line.characterTiming.spans[0].width=180;
    PrepareVisualWipePostprocess(line,90);
    Require(line.visualWipe.patches.size()==1 && line.visualWipe.patches[0].stage==2,"重复元音弱界未生成局部过渡");
    const auto patch=line.visualWipe.patches[0];
    const double duration=patch.end-patch.begin;
    Require(std::abs(patch.c/duration-(patch.originalPositions[1]-patch.originalPositions[0])/(patch.originalTimes[1]-patch.originalTimes[0]))<1e-7
        && std::abs((3*patch.a+2*patch.b+patch.c)/duration-(patch.originalPositions.back()-patch.originalPositions[1])/(patch.originalTimes.back()-patch.originalTimes[1]))<1e-7,
        "局部曲线端点速度未衔接原运动");
    Require(patch.end-patch.begin==80 && patch.maximumExtraShiftMs<=40,"局部过渡扩大偏移预算");
    Require(VisualWipeTime(line.visualWipe,1080,0)==1080 && VisualWipeTime(line.visualWipe,900,2)==900
        && VisualWipeTime(line.visualWipe,1500,2)==1500,"开关或片段外不再保持原曲线");
    double before=-1;
    for(double time=patch.begin;time<=patch.end;time+=.1) {
        const double now=VisualWipeTime(line.visualWipe,time,2);
        Require(now>=before && std::abs(now-time)<=80.00001,"局部曲线倒退或越预算");before=now;
    }
    Require(line.characterTiming.spans[0].steps[0].endMs==1080,"后处理改写原时间");
    const double paused=VisualWipeTime(line.visualWipe,1080,2);
    (void)VisualWipeTime(line.visualWipe,1040,2);(void)VisualWipeTime(line.visualWipe,1400,2);
    Require(VisualWipeTime(line.visualWipe,1080,2)==paused,"暂停/倒放/跳转依赖上一帧");
    auto scaled=line;scaled.characterTiming.spans[0].width*=2;PrepareVisualWipePostprocess(scaled,180);
    Require(std::abs(VisualWipeTime(scaled.visualWipe,1080,2)-paused)<1e-7,"字号改变破坏归一化运动");
    auto normal=line;normal.characterTiming.spans[0].reading=u8"きみ";PrepareVisualWipePostprocess(normal,90);
    Require(normal.visualWipe.patches.empty(),"普通独立起音因速度比大被误改");
    auto rest=line;rest.characterTiming.spans[0].steps[1].startMs+=180;PrepareVisualWipePostprocess(rest,90);
    Require(rest.visualWipe.patches.empty(),"真实休止被连扫");
    auto held=line;held.characterTiming.spans[0].steps[1].evidence="milikara_held";PrepareVisualWipePostprocess(held,90);
    Require(held.visualWipe.patches.empty(),"推定长音被当成弱声学锚");
    auto manual=line;manual.characterTiming.spans[0].steps[0].evidence="milikara_manual";PrepareVisualWipePostprocess(manual,90);
    Require(manual.visualWipe.patches.empty(),"人工锚新增移动");
    auto mili=line;mili.characterTiming.miliKara=true;PrepareVisualWipePostprocess(mili,90);
    Require(mili.visualWipe.patches.empty(),"本轮依赖或改变MiliKara");
    auto merged=line;merged.characterTiming.spans[0].reading=u8"おおおお";
    merged.characterTiming.spans[0].steps={{1000,1080,0,1,4},{1080,1150,1,4,4}};PrepareVisualWipePostprocess(merged,90);
    Require(merged.visualWipe.patches.size()==1 && merged.visualWipe.patches[0].stage==1,"预算内的整体弱组未合并");
    auto over=patch;over.a=1000000;Require(!ValidateVisualWipePatch(over,10),"过冲曲线未拒绝");
    std::cout<<"通过：局部弱界、P1/P2、解析单调及偏移、长音休止/人工保护、开关回退、MiliKara独立。\n";
}

// 离线逐段审计实际生产显示副本，检查顺序、可见速度及Dear已验收基线保持。
// 用等效正文宽度连续求值，模拟每帧裁剪边界而不依赖上一帧状态。
double CharacterDisplayAdvance(const CharacterLineTiming& timing, long time) {
    double advance = 0;
    for (const auto& span : timing.spans) {
        const double progress = EvaluateCharacterTimingSpan(span, time);
        advance += span.length * progress;
        if (progress < 1) break;
    }
    return advance;
}

// 全行60Hz及所有运动边界前后1ms扫描，检测倒退、瞬跳及超出显示速度。
void VerifyCharacterAnimation(const LyricLine& line) {
    const auto& d = line.displayTiming;
    if (!d.ready || !d.timing.timed) return;
    std::vector<long> samples{d.startMs, d.endMs};
    for (long frame = 0; ; ++frame) {
        const long time = d.startMs + (long)std::llround(frame * 1000.0 / 60);
        if (time > d.endMs) break;
        samples.push_back(time);
    }
    for (const auto& span : d.timing.spans) for (const auto& step : span.steps)
        for (long time : {step.startMs-1, step.startMs, step.startMs+1, step.endMs-1, step.endMs, step.endMs+1})
            if (time >= d.startMs && time <= d.endMs) samples.push_back(time);
    for (const auto& ruby : d.timing.rubies)
        for (long time : {ruby.startMs-1, ruby.startMs, ruby.startMs+1, ruby.endMs-1, ruby.endMs, ruby.endMs+1})
            if (time >= d.startMs && time <= d.endMs) samples.push_back(time);
    std::sort(samples.begin(), samples.end()); samples.erase(std::unique(samples.begin(), samples.end()), samples.end());
    double before = CharacterDisplayAdvance(d.timing, samples.front());
    for (size_t i = 1; i < samples.size(); ++i) {
        const double after = CharacterDisplayAdvance(d.timing, samples[i]);
        Require(after + .00002 >= before && after-before <= (samples[i]-samples[i-1])/80.0 + .0001, "连续逐帧正文曲线仍有倒退或瞬跳");
        before = after;
    }
    for (size_t group = 0; group < line.rubySpans.size(); ++group) {
        double beforeRuby = 0;
        for (size_t i = 0; i < samples.size(); ++i) {
            double afterRuby = 0;
            for (const auto& ruby : d.timing.rubies) if (ruby.span == group)
                afterRuby += ruby.length * CharacterTimingFraction(samples[i], ruby.startMs, ruby.endMs);
            if (i) Require(afterRuby + .00002 >= beforeRuby && afterRuby-beforeRuby <= (samples[i]-samples[i-1])/80.0 + .0001,
                "连续逐帧注音曲线仍有倒退或瞬跳");
            beforeRuby = afterRuby;
        }
    }
}

// 离线逐段审计实际生产显示副本，并同时检查整个运动过程而非少数截图。
void VerifyCharacterDisplay(const std::vector<LyricLine>& lines, int pv, std::ostream& output, std::ostream& motions) {
    long previousEnd = -1;
    for (size_t i = 0; i < lines.size(); ++i) {
        const auto& line = lines[i]; const auto& d = line.displayTiming;
        if (!d.ready) continue;
        VerifyCharacterAnimation(line);
        Require(d.startMs >= previousEnd && d.endMs > d.startMs, "显示行仍有交叠或空窗");
        previousEnd = d.endMs;
        long rawStart = line.startMs, rawEnd = line.endMs;
        if (line.characterTiming.timed) {
            rawStart = line.characterTiming.spans.front().steps.front().startMs;
            rawEnd = line.characterTiming.spans.back().steps.back().endMs;
        }
        if (d.timing.timed) {
            for (const auto& span : d.timing.spans) for (const auto& s : span.steps) {
                const long minimum = (long)std::ceil(80.0 * span.length * (s.to - s.from) / s.denominator);
                Require(s.startMs >= d.startMs && s.endMs <= d.endMs && s.endMs - s.startMs >= minimum, "正文仍有超窗或过快扫描");
            }
            for (const auto& r : d.timing.rubies)
                Require(r.startMs >= d.startMs && r.endMs <= d.endMs && r.endMs-r.startMs >= (long)(80*r.length), "注音仍有超窗或过快扫描");
        }
        if (pv == 45) Require(!d.adjusted && !d.capacityLimited && !d.maximumShiftMs, "Dear已验收的显示时间发生改变");
        output << pv << '\t' << i+1 << '\t' << rawStart << '\t' << rawEnd << '\t'
            << d.startMs << '\t' << d.endMs << '\t' << d.adjusted << '\t' << d.shortBody << '\t'
            << d.shortRuby << '\t' << d.capacityLimited << '\t' << d.maximumShiftMs << '\t'
            << line.characterTiming.timed << '\t' << d.timing.timed << '\n';
        if (d.timing.timed) {
            for (size_t a = 0; a < d.timing.spans.size(); ++a) for (size_t b = 0; b < d.timing.spans[a].steps.size(); ++b) {
                const auto& original = line.characterTiming.spans[a].steps[b]; const auto& shown = d.timing.spans[a].steps[b];
                motions << pv << '\t' << i+1 << "\t正文\t" << a+1 << '\t' << b+1 << '\t'
                    << original.startMs << '\t' << original.endMs << '\t' << shown.startMs << '\t' << shown.endMs << '\n';
            }
            for (size_t a = 0; a < d.timing.rubies.size(); ++a) {
                const auto& original = line.characterTiming.rubies[a]; const auto& shown = d.timing.rubies[a];
                motions << pv << '\t' << i+1 << "\t注音\t" << original.span+1 << '\t' << a+1 << '\t'
                    << original.startMs << '\t' << original.endMs << '\t' << shown.startMs << '\t' << shown.endMs << '\n';
            }
        }
    }
}

// 合成反例验证共享节点、容量拒绝、A隔离、重建幂等，以及随绝对时钟暂停/倒放。
void VerifyCharacterDisplayRules() {
    LyricLine first{0, 1000, u8"あい"}, next{1000, 2000, u8"う"};
    first.characterTiming.timed = first.characterTiming.audioCtc = true;
    first.characterTiming.spans = {{0, 1, "a", "character", {{100, 120, 0, 1, 1}}}, {1, 1, "i", "character", {{900, 1100, 0, 1, 1}}}};
    first.characterTiming.rubies = {{0, 0, 1, 100, 120}};
    next.characterTiming.timed = next.characterTiming.audioCtc = true;
    next.characterTiming.spans = {{0, 1, "u", "character", {{950, 1500, 0, 1, 1}}}};
    std::vector<LyricLine> lines{first, next}; BuildCharacterDisplayTiming(lines);
    Require(lines[0].displayTiming.endMs == 1000 && lines[1].displayTiming.startMs == 1000, "相邻句未按换行点消除争抢");
    const auto& span = lines[0].displayTiming.timing.spans[0]; const auto& ruby = lines[0].displayTiming.timing.rubies[0];
    Require(span.steps[0].endMs-span.steps[0].startMs >= 80 && span.steps[0].startMs == ruby.startMs && span.steps[0].endMs == ruby.endMs, "正文注音共享节点不同步");
    Require(lines[0].characterTiming.spans[0].steps[0].endMs == 120, "显示规则污染原始声学证据");
    const float middle = EvaluateCharacterTimingSpan(span, (span.steps[0].startMs+span.steps[0].endMs)/2);
    Require(middle > 0 && middle < 1 && EvaluateCharacterTimingSpan(span, 0) == 0 && EvaluateCharacterTimingSpan(span, 2000) == 1, "绝对时间/倒放求值异常");
    const long shownEnd = span.steps[0].endMs; BuildCharacterDisplayTiming(lines);
    Require(lines[0].displayTiming.timing.spans[0].steps[0].endMs == shownEnd, "重复重建造成累积漂移");
    std::vector<LyricLine> noAudio{first}; noAudio[0].characterTiming.audioCtc = false; BuildCharacterDisplayTiming(noAudio);
    Require(!noAudio[0].displayTiming.ready, "显示规则修改A口型");
    std::vector<LyricLine> tooShort{first}; tooShort[0].startMs = 100; tooShort[0].endMs = 120;
    tooShort[0].characterTiming.spans.resize(1); tooShort[0].characterTiming.rubies.clear(); BuildCharacterDisplayTiming(tooShort);
    Require(tooShort[0].displayTiming.capacityLimited && !tooShort[0].displayTiming.timing.timed, "不足窗口伪称逐字速度通过");
    std::cout << "通过：显示副本、行间顺序、短字速度、注音同步、A隔离、绝对时间与容量降级。\n";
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

// 管理器、选曲器、隔离根目录和候选目录参数：验证MiliKara与A/B即时切换。
void VerifyMiliKaraSwitch(LyricManager& manager, PvSelector& selector, const std::filesystem::path& root,
    const std::filesystem::path& candidate) {
    const std::filesystem::path a = "artifacts/v3-iteration-3/export/cache";
    const std::filesystem::path b = "artifacts/audio-plan-b-display-20261026/game-preview/cache";
    for (const auto* suffix : {".srt", ".ruby.tsv", ".timing.tsv"})
        std::filesystem::copy_file(a/(std::string("PV045")+suffix), root/"lyrics"/(std::string("PV045")+suffix), std::filesystem::copy_options::overwrite_existing);
    std::filesystem::copy_file(b/"PV045.timing.tsv", root/"lyrics/PV045.timing.audio.tsv", std::filesystem::copy_options::overwrite_existing);
    const auto path = root/"lyrics/PV045.timing.milikara.tsv";
    std::filesystem::copy_file(candidate/"PV045.timing.tsv", path, std::filesystem::copy_options::overwrite_existing);
    manager.miliKaraCharacterTimingEnabled = false;
    manager.audioCharacterTimingEnabled = false;
    selector.PVID = 45; manager.OnLyricsBegin();
    manager.audioCharacterTimingEnabled = true;
    Require(manager.ReloadSelectedCharacterTiming(), "MiliKara切换测试无法加载原B");
    Require(manager.lyricTimeline[0].characterTiming.audioCtc, "原B标识丢失");
    manager.miliKaraCharacterTimingEnabled = true;
    Require(manager.ReloadSelectedCharacterTiming(), "MiliKara曲中切换失败");
    Require(manager.lyricTimeline[0].characterTiming.miliKara && !manager.lyricTimeline[0].characterTiming.audioCtc,
        "MiliKara来源被错误标为原B");
    size_t timed = 0; for (const auto& line : manager.lyricTimeline) timed += line.characterTiming.timed;
    Require(timed == 24 && manager.audioCharacterTimingEnabled, "MiliKara改变了Dear完整性或原B选择");
    const auto unavailable = root/"lyrics/PV045.timing.milikara.unavailable";
    std::filesystem::rename(path, unavailable);
    Require(!manager.ReloadSelectedCharacterTiming(), "缺MiliKara文件却暗中回到A/B");
    for (const auto& line : manager.lyricTimeline) Require(!line.characterTiming.timed, "缺文件留下旧时间");
    std::filesystem::rename(unavailable, path);
    manager.miliKaraCharacterTimingEnabled = false;
    Require(manager.ReloadSelectedCharacterTiming() && manager.lyricTimeline[0].characterTiming.audioCtc,
        "关闭MiliKara没有恢复原B选择");
    manager.audioCharacterTimingEnabled = false;
    Require(manager.ReloadSelectedCharacterTiming(), "恢复原A失败");
    timed = 0; for (const auto& line : manager.lyricTimeline) timed += line.characterTiming.timed;
    Require(timed == 22 && !manager.lyricTimeline[0].characterTiming.miliKara, "原A22行基线不保持");
    std::cout << "通过：原A22/原B24/MiliKara24即时切换、来源隔离、缺失回退和原选择恢复。\n";
}

// 文档、实际生产行和绑定哈希参数：验证v5来源隔离与非法标签拒绝。
void VerifyMiliKaraEvidence(const std::string& document, const std::vector<LyricLine>& original,
    int pvId, const std::string& srtHash, const std::string& rubyHash) {
    const auto position = document.find("milikara_ctc");
    Require(position != std::string::npos, "v5真实候选没有自动来源");
    for (const auto* evidence : {"milikara_manual", "milikara_held", "milikara_tail", "milikara_mixed"}) {
        auto content = document;
        content.replace(position, std::string("milikara_ctc").size(), evidence);
        std::istringstream input(content);
        auto lines = original;
        Require(ReadCharacterTiming(input, pvId, lines, srtHash, rubyHash), "v5合法来源被拒绝");
        bool preserved = false;
        for (const auto& line : lines) for (const auto& span : line.characterTiming.spans)
            for (const auto& step : span.steps) preserved |= step.evidence == evidence;
        Require(preserved, "v5来源未在生产内存保留");
    }
    for (const auto* evidence : {"audio_ctc", "mouth_proxy", "milikara_unknown"}) {
        auto content = document;
        content.replace(position, std::string("milikara_ctc").size(), evidence);
        std::istringstream input(content);
        auto lines = original;
        Require(!ReadCharacterTiming(input, pvId, lines, srtHash, rubyHash), "v5接受了错误或未知来源");
    }
    auto content = document;
    content.replace(5, 1, "4");
    std::istringstream input(content);
    auto lines = original;
    Require(!ReadCharacterTiming(input, pvId, lines, srtHash, rubyHash), "旧v4接纳了MiliKara标签");
}

int main(int argc, char** argv) {
    SetConsoleOutputCP(CP_UTF8);
    try {
        VerifyVisualWipePostprocess();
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
            std::ofstream displayAudit, motionAudit;
            if (argc > 3 && std::string(argv[2]) == "--display-audit") {
                displayAudit.open(argv[3], std::ios::binary | std::ios::trunc);
                Require((bool)displayAudit, "不能创建显示审计输出文件");
                motionAudit.open(std::string(argv[3])+".motions.tsv", std::ios::binary | std::ios::trunc);
                Require((bool)motionAudit, "不能创建逐段显示审计");
                displayAudit << "曲号\t行号\t原始开始\t原始结束\t显示开始\t显示结束\t调整\t正文短段\t注音短段\t容量降级\t最大移动毫秒\t原始逐字\t显示逐字\n";
                motionAudit << "曲号\t行号\t类型\t跨度\t段号\t原始开始\t原始结束\t显示开始\t显示结束\n";
                VerifyCharacterDisplayRules();
            }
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
                std::ifstream originalInput(file.path(), std::ios::binary);
                const std::string originalContent((std::istreambuf_iterator<char>(originalInput)), std::istreambuf_iterator<char>());
                if (originalContent.rfind("META\t5\t", 0) == 0)
                    VerifyMiliKaraEvidence(originalContent, manager.lyricTimeline, selector.PVID,
                        CharacterTimingFileHash(batch/(stem+".srt")), CharacterTimingFileHash(batch/(stem+".ruby.tsv")));
                if (displayAudit.is_open()) VerifyCharacterDisplay(manager.lyricTimeline, selector.PVID, displayAudit, motionAudit);
            }
            if (checked) std::cout << "通过：生产加载器核对" << checked << "首字级文件及" << totalTimed << "行可用状态。\n";
        }
        if (argc > 1 && std::filesystem::exists(std::filesystem::path(argv[1])/"PV045.milikara.audit.json"))
            VerifyMiliKaraSwitch(manager, selector, root, argv[1]);
        if (argc > 2 && std::string(argv[2]) != "--display-audit") VerifyAudioSchemeSwitch(manager, selector, root, argv[1], argv[2]);
        return 0;
    }
    catch (const std::exception& error) {
        std::cerr << "歌词播放列表回归失败：" << error.what() << '\n';
        return 1;
    }
}
