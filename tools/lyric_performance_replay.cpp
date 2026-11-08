#define IMGUI_DEFINE_MATH_OPERATORS
#include <globals.h>
#include <chrono>
#include <iomanip>
#include <stdexcept>
#include <sstream>
#include <wincodec.h>
#pragma comment(lib, "windowscodecs.lib")
#pragma comment(lib, "ole32.lib")
// 只读检查生产时间线，不将测试入口加入游戏 DLL。
#define private public
#include <managers/lyric_manager.h>
#undef private

// 连续动画记录生产裁剪边界，便于区分正常淡出和同一行的非自然倒退。
float GetCharacterTimingWipeProgress(const LyricLine& line, long time, float lineWidth);

// 回放期间禁止保存或重载真实配置。
void Config::SaveGlobalConfig() { throw std::runtime_error("性能回放不能保存用户配置"); }
// 回放期间禁止重载真实配置。
void Config::LoadGlobalConfig() { throw std::runtime_error("性能回放不能重载用户配置"); }

// 返回高精度单调时间，所有测量使用同一时钟。
double ReplayNowUs() {
    return std::chrono::duration<double, std::micro>(std::chrono::steady_clock::now().time_since_epoch()).count();
}

// 条件失败立即结束测试，避免把缺少字形或设备的结果当作有效性能数据。
void ReplayRequire(bool condition, const char* message) {
    if (!condition) throw std::runtime_error(message);
}

// 保存真实生产绘制的 RGBA 数据，用于逐像素对照两版正文、注音和淡出。
void SaveReplayPixels(ID3D11Texture2D* texture, const std::filesystem::path& path, UINT width, UINT height) {
    D3D11_TEXTURE2D_DESC description{};
    texture->GetDesc(&description);
    description.Usage = D3D11_USAGE_STAGING;
    description.BindFlags = 0;
    description.CPUAccessFlags = D3D11_CPU_ACCESS_READ;
    ID3D11Texture2D* staging = nullptr;
    ReplayRequire(SUCCEEDED(g_pd3dDevice->CreateTexture2D(&description, nullptr, &staging)), "读回纹理创建失败");
    g_pd3dDeviceContext->CopyResource(staging, texture);
    D3D11_MAPPED_SUBRESOURCE mapped{};
    ReplayRequire(SUCCEEDED(g_pd3dDeviceContext->Map(staging, 0, D3D11_MAP_READ, 0, &mapped)), "读回纹理失败");
    if (path.extension() == L".png") {
        // 连续动画用无损PNG压缩实际GPU帧，避免几十GB的临时RGBA文件。
        IWICImagingFactory* factory = nullptr; IWICStream* stream = nullptr;
        IWICBitmapEncoder* encoder = nullptr; IWICBitmapFrameEncode* frame = nullptr;
        ReplayRequire(SUCCEEDED(CoCreateInstance(CLSID_WICImagingFactory, nullptr, CLSCTX_INPROC_SERVER, IID_PPV_ARGS(&factory))), "PNG工厂创建失败");
        ReplayRequire(SUCCEEDED(factory->CreateStream(&stream)) && SUCCEEDED(stream->InitializeFromFilename(path.c_str(), GENERIC_WRITE)), "PNG输出打开失败");
        ReplayRequire(SUCCEEDED(factory->CreateEncoder(GUID_ContainerFormatPng, nullptr, &encoder)) && SUCCEEDED(encoder->Initialize(stream, WICBitmapEncoderNoCache)), "PNG编码器创建失败");
        ReplayRequire(SUCCEEDED(encoder->CreateNewFrame(&frame, nullptr)) && SUCCEEDED(frame->Initialize(nullptr)) && SUCCEEDED(frame->SetSize(width, height)), "PNG帧初始化失败");
        WICPixelFormatGUID format = GUID_WICPixelFormat24bppBGR;
        ReplayRequire(SUCCEEDED(frame->SetPixelFormat(&format)) && (IsEqualGUID(format, GUID_WICPixelFormat24bppBGR) || IsEqualGUID(format, GUID_WICPixelFormat24bppRGB)), "PNG像素格式不支持");
        const bool bgr = IsEqualGUID(format, GUID_WICPixelFormat24bppBGR);
        std::vector<BYTE> pixels(width * height * 3);
        for (UINT y = 0; y < height; ++y) for (UINT x = 0; x < width; ++x) {
            const auto* source = (BYTE*)mapped.pData + y * mapped.RowPitch + x * 4;
            auto* target = pixels.data() + (y * width + x) * 3;
            target[0] = source[bgr ? 2 : 0]; target[1] = source[1]; target[2] = source[bgr ? 0 : 2];
        }
        ReplayRequire(SUCCEEDED(frame->WritePixels(height, width * 3, (UINT)pixels.size(), pixels.data())) && SUCCEEDED(frame->Commit()) && SUCCEEDED(encoder->Commit()), "PNG帧写入失败");
        frame->Release(); encoder->Release(); stream->Release(); factory->Release();
    } else {
        std::ofstream output(path, std::ios::binary);
        for (UINT row = 0; row < height; ++row)
            output.write(reinterpret_cast<const char*>(mapped.pData) + row * mapped.RowPitch, width * 4);
    }
    g_pd3dDeviceContext->Unmap(staging, 0);
    staging->Release();
}

// 用真实安装字体及指定PV时间线离屏回放；不启动游戏、不修改游戏文件。
// 用真实字体批量准备全库几何，输出局部选择/拒绝与解析预算，不做模型推理。
void AuditVisualWipeLibrary(const std::filesystem::path& cacheRoot, const std::filesystem::path& outputRoot) {
    auto& lyrics=LyricManager_Inst;auto& fonts=FontManager_Inst;
    std::vector<std::filesystem::path> files;
    for (const auto& file:std::filesystem::directory_iterator(cacheRoot)) if(file.is_regular_file()) {
        const auto name=file.path().filename().string();
        if (name.size()>11 && name.substr(name.size()-11)==".timing.tsv") files.push_back(file.path());
    }
    std::sort(files.begin(),files.end());
    std::ofstream decisions(outputRoot/"visual-candidates.tsv"),rows(outputRoot/"visual-rows.tsv"),cost(outputRoot/"visual-cost.tsv"),anchors(outputRoot/"visual-anchors.tsv");
    decisions<<"曲号\t行号\t高度\t跨度\t边界\t开始\t结束\t速度比\t采用阶段\t新增偏移毫秒\t实际宽度\t字号\t原因\n"<<std::setprecision(12);
    rows<<"曲号\t行号\t高度\t候选数\t采用数\t原逐字\t显示逐字\n";
    cost<<"曲号\t行号\t高度\t四次求值P99微秒\n";
    anchors<<"曲号\t行号\t高度\t类型\t跨度\t段号\t端点\t原候选时刻\t既有显示时刻\t新显示经过时刻\t新增偏移毫秒\t相对候选总偏移毫秒\n"<<std::setprecision(12);
    for(UINT height:{1080U,2160U}) {
        ImGui::GetIO().DisplaySize=ImVec2((float)height*16/9,(float)height);ImGui::GetIO().DeltaTime=1.0f/60;
        for(const auto& path:files) {
            const auto stem=path.filename().wstring().substr(0,path.filename().wstring().size()-11);
            const auto srt=cacheRoot/(stem+L".srt"),ruby=cacheRoot/(stem+L".ruby.tsv");
            lyrics.loadedPvid=std::stoi(stem.substr(2));
            ReplayRequire(lyrics.LoadExternalLyrics(srt.wstring()),"全库视觉审计字幕加载失败");lyrics.LoadRubySidecar(ruby.wstring());
            ReplayRequire(lyrics.LoadCharacterTimingSidecar(path.wstring(),srt.wstring(),ruby.wstring()),"全库视觉审计时间加载失败");
            // 与游戏一致逐曲构建实际字库；度量不上传纹理，实际动画再走DX11上传。
            fonts.OnFrame();
            ImGui::NewFrame();
            const auto& layouts=lyrics.GetRenderLayouts();
            for(size_t i=0;i<lyrics.lyricTimeline.size();++i) {
                const auto& line=lyrics.lyricTimeline[i];const auto geometry=lyrics.GetRenderGeometry(line,layouts[i].lane);
                const auto& timing=DisplayedCharacterTiming(line);
                rows<<lyrics.loadedPvid<<'\t'<<i+1<<'\t'<<height<<'\t'<<line.visualWipe.decisions.size()<<'\t'<<line.visualWipe.patches.size()<<'\t'<<line.characterTiming.timed<<'\t'<<timing.timed<<'\n';
                for(const auto& decision:line.visualWipe.decisions)
                    decisions<<lyrics.loadedPvid<<'\t'<<i+1<<'\t'<<height<<'\t'<<decision.span+1<<'\t'<<decision.boundary<<'\t'<<decision.begin<<'\t'<<decision.end<<'\t'<<decision.ratio<<'\t'<<decision.acceptedStage<<'\t'<<decision.extraShift<<'\t'<<timing.spans[decision.span].width<<'\t'<<geometry.fontSize<<'\t'<<decision.reason<<'\n';
                if(!line.visualWipe.patches.empty()) {
                    // 逐锚保留既有修整与本轮新增偏移，不能把原有大幅移动藏在新预算后面。
                    const auto writeAnchor=[&](const char* type,size_t span,size_t segment,const char* side,long raw,long current) {
                        double after=current;
                        for(const auto& patch:line.visualWipe.patches) if(current>patch.begin && current<patch.end) {after=VisualWipeCrossing(patch,current);break;}
                        anchors<<lyrics.loadedPvid<<'\t'<<i+1<<'\t'<<height<<'\t'<<type<<'\t'<<span+1<<'\t'<<segment+1<<'\t'<<side<<'\t'<<raw<<'\t'<<current<<'\t'<<after<<'\t'<<after-current<<'\t'<<after-raw<<'\n';
                    };
                    for(size_t a=0;a<timing.spans.size();++a) for(size_t b=0;b<timing.spans[a].steps.size();++b) {
                        const auto& raw=line.characterTiming.spans[a].steps[b];const auto& shown=timing.spans[a].steps[b];
                        writeAnchor(u8"正文",a,b,u8"始",raw.startMs,shown.startMs);writeAnchor(u8"正文",a,b,u8"末",raw.endMs,shown.endMs);
                    }
                    for(size_t a=0;a<timing.rubies.size();++a) {
                        const auto& raw=line.characterTiming.rubies[a];const auto& shown=timing.rubies[a];
                        writeAnchor(u8"注音",shown.span,a,u8"始",raw.startMs,shown.startMs);writeAnchor(u8"注音",shown.span,a,u8"末",raw.endMs,shown.endMs);
                    }
                    std::vector<double> samples;volatile double checksum=0;
                    for(const auto& patch:line.visualWipe.patches) {
                        const auto& span=timing.spans[patch.span];double maxVelocity=0;
                        for(size_t k=0;k+1<patch.originalTimes.size();++k)
                            maxVelocity=(std::max)(maxVelocity,(patch.originalPositions[k+1]-patch.originalPositions[k])/(patch.originalTimes[k+1]-patch.originalTimes[k]));
                        auto checked=patch;ReplayRequire(ValidateVisualWipePatch(checked,maxVelocity),"局部曲线解析验证失败");
                        double previousTime=patch.begin,previousPosition=VisualWipePosition(patch,patch.begin);
                        for(double time=patch.begin;time<=patch.end;time+=.25) {
                            const double mapped=VisualWipeTime(line.visualWipe,time,2),position=VisualWipePosition(patch,time);
                            ReplayRequire(mapped+1e-7>=previousTime && std::abs(mapped-time)<=80.00001 && position+1e-7>=previousPosition,"局部连续运动倒退或越预算");
                            previousTime=mapped;previousPosition=position;
                        }
                    }
                    for(int n=0;n<1000;++n) {
                        const auto& patch=line.visualWipe.patches[n%line.visualWipe.patches.size()];
                        const double time=patch.begin+(patch.end-patch.begin)*(n%101)/100.0;
                        const double start=ReplayNowUs();
                        for(int call=0;call<4;++call)checksum+=VisualWipeTime(line.visualWipe,time,2);
                        samples.push_back(ReplayNowUs()-start);
                    }
                    std::sort(samples.begin(),samples.end());ReplayRequire(samples[990]<=100,"局部求值P99超出0.1ms目标");
                    cost<<lyrics.loadedPvid<<'\t'<<i+1<<'\t'<<height<<'\t'<<samples[990]<<'\n';
                }
            }
            ImGui::EndFrame();
        }
    }
    std::cout<<"真实字体全库视觉审计完成："<<files.size()<<"首、1080p/4K两种几何。\n";
}

// 用真实安装字体及指定PV时间线离屏回放；不启动游戏、不修改游戏文件。
int wmain(int argc, wchar_t** argv) {
    SetConsoleOutputCP(CP_UTF8);
    CoInitializeEx(nullptr, COINIT_MULTITHREADED);
    try {
        ReplayRequire(argc >= 2 && argc <= 6, "用法：lyric_performance_replay 结果目录 [字级缓存目录] [PVID] [截图毫秒列表或动画起止] [--animation]");
        const bool animation = argc == 6 && std::wstring(argv[5]) == L"--animation";
        const bool visualAudit = argc == 6 && std::wstring(argv[5]) == L"--visual-audit";
        const bool animation4k = argc == 6 && std::wstring(argv[5]) == L"--animation-4k";
        const bool continuous=animation || animation4k;
        ReplayRequire(argc != 6 || continuous || visualAudit, "第六参数应为动画或视觉审计模式");
        const bool characterMode = argc >= 3;
        const int requestedPv = argc >= 4 ? std::stoi(argv[3]) : (characterMode ? 45 : 261);
        ReplayRequire(requestedPv > 0, "回放PVID必须为正整数");
        wchar_t prefixBuffer[64]{};
        swprintf_s(prefixBuffer, L"PV%03d", requestedPv);
        const std::wstring prefix = prefixBuffer;
        const std::string displayName = "PV" + std::to_string(requestedPv);
        const auto outputRoot = std::filesystem::absolute(argv[1]);
        std::filesystem::create_directories(outputRoot);
        const std::filesystem::path modRoot = L"E:/SteamLibrary/steamapps/common/Hatsune Miku Project DIVA Mega Mix Plus/mods/MMFreeLyrics";
        wcscpy_s(DllFilePathBuffer, (modRoot / L"MMFreeLyrics.dll").c_str());
        ImGui::CreateContext();
        ImGui::GetIO().IniFilename = nullptr;
        auto& cfg = GlobalConfig_Inst;
        cfg.LoadDefault();
        ReplayRequire(cfg.Load(), "真实用户配置读取失败");
        auto& lyrics = LyricManager_Inst;
        auto& fonts = FontManager_Inst;
        lyrics.Init(cfg);
        fonts.Init(cfg);
        const wchar_t* stageText=_wgetenv(L"DIVA_VISUAL_STAGE");
        if(stageText) {lyrics.visualWipePreviewStage=std::stoi(stageText);lyrics.visualWipePostprocessEnabled=lyrics.visualWipePreviewStage>0;}
        const wchar_t* chorusLayout=_wgetenv(L"DIVA_CHORUS_LAYOUT");
        if(chorusLayout) lyrics.singerChorusVertical=std::wstring(chorusLayout)!=L"horizontal";
        lyrics.showGUI = false;
        fonts.showGUI = false;
        PvSelector selector{};
        // 设置面板与真实游戏一样需要准备画面资料；离屏宿主显式提供，避免读取空游戏指针。
        PVWaitScreenInfoStruct songInfo{};
        songInfo.Name = displayName.c_str();
        PVWaitScreenInfo = &songInfo;
        DivaPlaybackStatus clock{};
        DivaPlaybackStatus2 playing{};
        pvsel = &selector; playbackStatus = &clock; playbackStatus2 = &playing;
        selector.PVID = requestedPv; playing.isPlaying = 1;
        lyrics.loadedPvid = selector.PVID;
        // 显式置为正在播放；枚举本身保持生产类的原私有可见性。
        lyrics.lyricDisplayStatus = static_cast<decltype(lyrics.lyricDisplayStatus)>(1);
        const auto cacheRoot = characterMode ? std::filesystem::path(argv[2]) : modRoot / L"lyrics";
        const auto srtPath = cacheRoot / (std::wstring(prefix) + L".srt");
        const auto rubyPath = cacheRoot / (std::wstring(prefix) + L".ruby.tsv");
        ReplayRequire(lyrics.LoadExternalLyrics(srtPath.wstring()), "回放字幕加载失败");
        lyrics.LoadRubySidecar(rubyPath.wstring());
        const auto singerPath=cacheRoot/(prefix+L".singers.tsv");
        if(std::filesystem::exists(singerPath)) lyrics.LoadSingerSidecar(singerPath.wstring());
        if (characterMode) {
            ReplayRequire(lyrics.LoadCharacterTimingSidecar((cacheRoot / (prefix + L".timing.tsv")).wstring(), srtPath.wstring(), rubyPath.wstring()), "回放字级时间加载失败");
            lyrics.characterTimingEnabled = true;
            // 宿主直接读候选文件，按实际证据标识面板方案，避免B回放仍显示A标题。
            lyrics.audioCharacterTimingEnabled = false;
            lyrics.miliKaraCharacterTimingEnabled = false;
            for (const auto& line : lyrics.lyricTimeline) lyrics.audioCharacterTimingEnabled |= line.characterTiming.audioCtc;
            for (const auto& line : lyrics.lyricTimeline) lyrics.miliKaraCharacterTimingEnabled |= line.characterTiming.miliKara;
        }
        ReplayRequire(!lyrics.lyricTimeline.empty(), "回放时间线为空");
        ReplayRequire(SUCCEEDED(D3D11CreateDevice(nullptr, D3D_DRIVER_TYPE_HARDWARE, nullptr, 0, nullptr, 0,
            D3D11_SDK_VERSION, &g_pd3dDevice, nullptr, &g_pd3dDeviceContext)), "硬件 DX11 设备创建失败");
        ImGui_ImplDX11_Init(g_pd3dDevice, g_pd3dDeviceContext);
        if(visualAudit) {
            AuditVisualWipeLibrary(cacheRoot,outputRoot);ImGui_ImplDX11_Shutdown();ImGui::DestroyContext();
            g_pd3dDeviceContext->Release();g_pd3dDevice->Release();return 0;
        }
        D3D11_QUERY_DESC queryDescription = { D3D11_QUERY_EVENT, 0 };
        ID3D11Query* completed = nullptr;
        ReplayRequire(SUCCEEDED(g_pd3dDevice->CreateQuery(&queryDescription, &completed)), "图形同步查询创建失败");
        std::ofstream csv(outputRoot / "frames.csv");
        std::ofstream states;
        if (continuous) {
            states.open(outputRoot / "lyric-state.csv");
            states << "frame,time_ms,line,lane,opacity,progress,clip_x,left,top,width,height\n" << std::fixed << std::setprecision(6);
        }
        csv << "height,show_lyrics,time_ms,cpu_us,font_us,draw_us,submit_us,vertices,font_rebuilt\n" << std::fixed << std::setprecision(3);
        for (UINT height : { 1080U, 2160U }) {
            if (continuous && height != (animation4k?2160U:1080U)) continue;
            const UINT width = height * 16 / 9;
            ImGui::GetIO().DisplaySize = ImVec2((float)width, (float)height);
            ImGui::GetIO().DeltaTime = 1.0f / 60;
            fonts.OnFrame();
#ifndef PERFORMANCE_LEGACY_NATIVE
            PrepareKtvCompositeResources(ImGui::GetIO().DisplaySize);
#endif
            D3D11_TEXTURE2D_DESC description{};
            description.Width = width; description.Height = height;
            description.MipLevels = description.ArraySize = description.SampleDesc.Count = 1;
            description.Format = DXGI_FORMAT_R8G8B8A8_UNORM;
            description.BindFlags = D3D11_BIND_RENDER_TARGET;
            ID3D11Texture2D* texture = nullptr;
            ID3D11RenderTargetView* target = nullptr;
            ReplayRequire(SUCCEEDED(g_pd3dDevice->CreateTexture2D(&description, nullptr, &texture)) &&
                SUCCEEDED(g_pd3dDevice->CreateRenderTargetView(texture, nullptr, &target)), "离屏画布创建失败");
            for (bool show : { false, true }) {
                if (continuous && !show) continue;
                lyrics.showLyrics = show;
                double maximum = 0, sum = 0;
                int frames = 0, capturedLine = -1;
                std::vector<long> timestamps;
                // 单曲截图覆盖新恢复行、行尾代理、后半段合组，以及45.84秒的上下轨状态面板。
                std::vector<long> captures = {16600,17000,17500,18400,18850,19000,21000,23500,
                    37800,38600,40000,41000,44000,45840,53500,56700,60500,67300,73500,80400,158500,161500};
                if (argc >= 5) {
                    captures.clear();
                    std::wstringstream values(argv[4]);
                    std::wstring value;
                    while (std::getline(values, value, L',')) captures.push_back(std::stol(value));
                    ReplayRequire(!captures.empty(), "截图时刻列表为空");
                }
                if (continuous) {
                    ReplayRequire(captures.size() == 2 && captures[1] > captures[0], "动画需要递增的开始,结束毫秒");
                    for (long frame = 0; ; ++frame) {
                        const long time = captures[0] + (long)std::llround(frame * 1000.0 / 60);
                        if (time > captures[1]) break;
                        timestamps.push_back(time);
                    }
                } else {
                    for (long time = 0; time <= (characterMode ? 24000 : 245500); time += (characterMode ? 20 : 100)) timestamps.push_back(time);
                    if (characterMode) timestamps.insert(timestamps.end(), captures.begin(), captures.end());
                    for (const auto& line : lyrics.lyricTimeline)
                        for (long delta : { -16L, 0L, 16L, 250L, 500L }) timestamps.push_back((std::max)(0L, line.startMs + delta));
                }
                std::sort(timestamps.begin(), timestamps.end());
                timestamps.erase(std::unique(timestamps.begin(), timestamps.end()), timestamps.end());
                for (long time : timestamps) {
                    clock.currentPlaybackTime = time / 1000.0f;
                    const double start = ReplayNowUs();
#ifdef PERFORMANCE_LEGACY_NATIVE
                    const auto* native = lyrics.FindCurrentLyric(time);
                    if (native && capturedLine != (int)(native - lyrics.lyricTimeline.data())) {
                        capturedLine = (int)(native - lyrics.lyricTimeline.data());
                        lyrics.SetLyricLine(true, native->text.c_str());
                    }
#endif
                    lyrics.OnFrame();
                    const bool fontRebuilt = fonts.reloadFonts;
                    fonts.OnFrame();
                    const double fontEnd = ReplayNowUs();
                    ImGui_ImplDX11_NewFrame();
                    ImGui::NewFrame();
                    lyrics.showGUI = !continuous && characterMode && time == 45840;
                    lyrics.OnImGUI();
                    ImGui::Render();
                    const double drawEnd = ReplayNowUs();
                    const float clear[4] = { 0.12f, 0.24f, 0.36f, 1 };
                    g_pd3dDeviceContext->ClearRenderTargetView(target, clear);
                    g_pd3dDeviceContext->OMSetRenderTargets(1, &target, nullptr);
                    ImGui_ImplDX11_RenderDrawData(ImGui::GetDrawData());
                    const double submitEnd = ReplayNowUs();
                    const double elapsed = submitEnd - start;
                    maximum = (std::max)(maximum, elapsed); sum += elapsed; ++frames;
                    csv << height << ',' << show << ',' << time << ',' << elapsed << ',' << fontEnd - start << ','
                        << drawEnd - fontEnd << ',' << submitEnd - drawEnd << ',' << ImGui::GetDrawData()->TotalVtxCount << ',' << fontRebuilt << '\n';
                    // 每帧等 GPU 完成放在计时之外，避免无 Present 的回放积压几千帧。
                    g_pd3dDeviceContext->End(completed);
                    while (g_pd3dDeviceContext->GetData(completed, nullptr, 0, 0) == S_FALSE) SwitchToThread();
                    if (continuous) {
                        const auto& layouts = lyrics.GetRenderLayouts();
                        for (size_t i = 0; i < lyrics.lyricTimeline.size(); ++i) {
                            const auto& line = lyrics.lyricTimeline[i]; const auto& layout = layouts[i];
                            const float opacity = GetLyricFadeOpacity(time, layout.fadeInStartMs, line.endMs, layout.nextSameLaneStartMs);
                            if (opacity <= 0) continue;
                            const auto geometry = lyrics.GetRenderGeometry(line, layout.lane);
                            const auto& timing = DisplayedCharacterTiming(line);
                            const float progress = timing.timed ? GetCharacterTimingWipeProgress(line, time, geometry.textSize.x)
                                : GetKtvWipeProgress(time, line.displayTiming.ready ? line.displayTiming.startMs : line.startMs,
                                    line.displayTiming.ready ? line.displayTiming.endMs : line.endMs);
                            states << frames-1 << ',' << time << ',' << i+1 << ',' << layout.lane << ',' << opacity << ',' << progress << ','
                                << geometry.position.x + geometry.textSize.x * progress << ',' << geometry.position.x << ',' << geometry.position.y << ','
                                << geometry.textSize.x << ',' << geometry.textSize.y << '\n';
                        }
                        wchar_t imageName[64]{}; swprintf_s(imageName, L"frame-%06d.png", frames-1);
                        SaveReplayPixels(texture, outputRoot / imageName, width, height);
                    } else if (show && (characterMode ? (std::find(captures.begin(), captures.end(), time) != captures.end())
                        : (time == 12500 || time == 13300 || time == 20500 || time == 31700)))
                        SaveReplayPixels(texture, outputRoot / (std::to_string(height) + "-" + std::to_string(time) + ".rgba"), width, height);
                }
                std::cout << "回放完成：高度=" << height << "；显示歌词=" << show << "；帧数=" << frames
                    << "；平均 CPU 微秒=" << sum / frames << "；最大 CPU 微秒=" << maximum << '\n';
            }
            target->Release(); texture->Release();
        }
        completed->Release();
        ImGui_ImplDX11_Shutdown();
        ImGui::DestroyContext();
        g_pd3dDeviceContext->Release(); g_pd3dDevice->Release();
        return 0;
    } catch (const std::exception& error) {
        std::cerr << "性能回放失败：" << error.what() << '\n';
        return 1;
    }
}
