#include <managers/obs_manager.h>
#include <managers/non_vocal_manager.h>
#include <chrono>
#include <cmath>

// 保持进程级生命周期；本项目不支持运行时热卸载 DLL。
ObsManager& GetObsManager() {
    static ObsManager* instance = new ObsManager();
    return *instance;
}

// 读取与旧配置隔离的开关，损坏配置保持默认关闭。
void ObsManager::Load() {
    enabled = false;
    showGui = true;
    autoRecord = false;
    autoRecordGame = includeLoading = false; pvRetentionPolicy = retentionPolicy = discardAction = 0;
    try {
        auto path = FullPathInDllFolder(L"obs-tools.toml");
        if (std::filesystem::exists(path)) {
            auto cfg = toml::parse(path);
            enabled = toml::find_or<bool>(cfg, "enabled", false);
            showGui = toml::find_or<bool>(cfg, "show_gui", true);
            autoRecord = toml::find_or<bool>(cfg, "auto_record_pv", false);
            autoRecordGame = toml::find_or<bool>(cfg, "auto_record_game", false);
            includeLoading = toml::find_or<bool>(cfg, "include_loading", false);
            pvRetentionPolicy = toml::find_or<int>(cfg, "pv_retention_policy", 0);
            if (pvRetentionPolicy < 0 || pvRetentionPolicy > 2) pvRetentionPolicy = 0;
            retentionPolicy = toml::find_or<int>(cfg, "retention_policy", 0);
            discardAction = toml::find_or<int>(cfg, "discard_action", 0) == 1 ? 1 : 0;
            retrySplit = toml::find_or<int>(cfg, "retry_split", 0);
            if (retrySplit < 0 || retrySplit > 2) retrySplit = 0;
            refineOverlay = toml::find_or<bool>(cfg, "refine_overlay", true);
            if (retentionPolicy < 0 || retentionPolicy > 4) retentionPolicy = 0;
        }
    } catch (...) {
        enabled = autoRecord = autoRecordGame = includeLoading = false;
        showGui = true;
        pvRetentionPolicy = retentionPolicy = discardAction = 0;
        status = "OBS 配置读取失败；联动保持关闭";
    }
}

// UTF-8 配置仅保存联动开关，密码保留在 Helper 专用配置中。
void ObsManager::Save() {
    const auto path = FullPathInDllFolder(L"obs-tools.toml");
    const auto temporary = path + L".tmp";
    std::ofstream out(std::filesystem::path(temporary), std::ios::binary | std::ios::trunc);
    if (out) {
        out << "# OBS 游戏内联动；认证密码由独立 Helper 管理\n"
            << "enabled = " << (enabled ? "true" : "false") << "\n"
            << "show_gui = " << (showGui ? "true" : "false") << "\n"
            << "auto_record_pv = " << (autoRecord ? "true" : "false") << "\n"
            << "auto_record_game = " << (autoRecordGame ? "true" : "false") << "\n"
            << "include_loading = " << (includeLoading ? "true" : "false") << "\n"
            << "# PV 保留策略：0=全部保留(含中途退出/切歌)，1=仅手动退出视为弃片(切歌保留)，2=仅播完整首保留(任何中断视为弃片)\n"
            << "pv_retention_policy = " << pvRetentionPolicy << "\n"
            << "# 保留策略：0=打完整首(含CHEAP)，1=CLEAR，2=FC(PERFECT)，3=F0，4=全部保留(含失败/退出/重试)\n"
            << "retention_policy = " << retentionPolicy << "\n"
            << "# 弃片处理：0=移入子文件夹，1=直接删除\n"
            << "discard_action = " << discardAction << "\n"
            << "# 重试切分：0=快速无损，1=精确（离开曲目后精修），2=直接重录（停录再开）\n"
            << "retry_split = " << retrySplit << "\n"
            << "refine_overlay = " << (refineOverlay ? "true" : "false") << "\n";
    }
    out.close();
    if (!out || !MoveFileExW(temporary.c_str(), path.c_str(), MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH)) {
        std::lock_guard<std::mutex> lock(guard);
        status = "OBS 设置自动保存失败，请检查模组目录写入权限";
    }
}

// 只在独立模块初始化时登记联动能力，不从原声状态反推是否装有卡拉OK。
void ObsManager::SetKaraokeLinked(bool linked) {
    std::lock_guard<std::mutex> lifecycleLock(lifecycleGuard);
    karaokeLinked = linked;
}

bool ObsManager::ShowGui() {
    std::lock_guard<std::mutex> lifecycleLock(lifecycleGuard);
    return showGui;
}

void ObsManager::SetShowGui(bool show) {
    std::lock_guard<std::mutex> lifecycleLock(lifecycleGuard);
    if (!initialized) return;
    const bool missing = !std::filesystem::exists(FullPathInDllFolder(L"obs-tools.toml"));
    if (showGui == show && !missing) return;
    showGui = show;
    Save();
}

// 初始化后才允许后台线程运行。
void ObsManager::Init() {
    std::lock_guard<std::mutex> lifecycleLock(lifecycleGuard);
    if (initialized) return;
    Load();
    nativeScore.Init();
    // 随机起始代号避免进程号重用或Helper持久账本把两次游戏启动认成同一局。
    unsigned long long seed = 0;
    if (BCryptGenRandom(nullptr, reinterpret_cast<PUCHAR>(&seed), sizeof(seed), BCRYPT_USE_SYSTEM_PREFERRED_RNG) >= 0)
        session.epoch = seed & 0x3fffffffffffffffULL;
    launchId = session.epoch;
    initialized = true;
    Publish();
    if (enabled) EnsureWorker();
}

// 启动一条常驻后台线程，实例与 DLL 均保持进程级生命周期。
void ObsManager::EnsureWorker() {
    if (!workerStarted.exchange(true))
        std::thread(&ObsManager::Worker, this).detach();
}

// 中文曲名编码成十六进制，避免空格、换行和管道协议分隔符冲突。
void ObsManager::Publish() {
    // PV与游戏都只认开播时的武装：播放中途才开启联动或启动助手，不补录半首。
    const bool record = enabled && session.armedAtStart && (session.rhythm ? autoRecordGame : autoRecord);
    std::ostringstream attempt;
    const int namingMode = session.rhythm ? 2 : (karaokeLinked ? 1 : 0);
    {
        attempt << (session.resultSeen ? 1 : 0) << " " << (session.finished ? 1 : 0) << " "
            << session.policy << " " << static_cast<int>(session.disposition) << " " << session.result.valid << " "
            << session.result.grade << " " << session.result.cool << " " << session.result.fine << " "
            << session.result.safe << " " << session.result.sad << " " << session.result.worst << " "
            << session.result.score << " " << session.result.maxCombo << " "
            << session.discardAction << " " << namingMode << " " << session.endReason << " " << session.playbackStarted << " " << retrySplit;
    }
    if (hasPublished && publishedEpoch == session.epoch && publishedPvid == session.pvid &&
        publishedActive == session.active && publishedAutoRecord == record &&
        publishedTestCounter == testCounter && publishedNonVocal == nonVocal && publishedTitle == title &&
        publishedAttempt == attempt.str())
        return;
    std::lock_guard<std::mutex> lock(guard);
    // 旧局终态不能被丢弃；通信长期阻塞时停止接收新快照，心跳丢失交Helper安全收尾。
    if (outgoing.size() >= 64) { status = "OBS积压过多，请检查Helper；新录像已暂停"; return; }
    std::ostringstream out;
    out << "v7 " << GetCurrentProcessId() << " " << session.epoch << " "
        << record << " " << (session.active ? 1 : 0)
        << " " << session.pvid << " " << testCounter << " " << (nonVocal ? 1 : 0) << " ";
    const char* digits = "0123456789abcdef";
    if (title.empty()) out << "-";
    else for (unsigned char byte : title) out << digits[byte >> 4] << digits[byte & 15];
    const bool finished = session.finished || (!session.rhythm && !session.active && session.playbackStarted);
    out << " " << ++sequence << " " << (session.resultSeen ? 1 : 0) << " " << (finished ? 1 : 0) << " "
        << session.policy << " " << static_cast<int>(session.disposition) << " " << session.result.valid << " "
        << session.result.grade << " " << session.result.cool << " " << session.result.fine << " "
        << session.result.safe << " " << session.result.sad << " " << session.result.worst << " "
        << session.result.score << " " << session.result.maxCombo << " "
        << std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::system_clock::now().time_since_epoch()).count()
        << " " << launchId << " " << session.discardAction << " " << namingMode << " " << session.endReason << " " << session.playbackStarted
        << " " << retrySplit;
    out << "\n";
    request = out.str();
    outgoing.push_back(request);
    publishedEpoch = session.epoch;
    publishedPvid = session.pvid;
    publishedActive = session.active;
    publishedAutoRecord = record;
    publishedTestCounter = testCounter;
    publishedNonVocal = nonVocal;
    publishedTitle = title;
    hasPublished = true;
    publishedAttempt = attempt.str();
    workerWake.notify_one();
}

// 游戏线程只排队，后台落盘；每秒采样一次，并立即记录边界事件。
void ObsManager::Trace(const char* reason) {
    if (!enabled) return;
    std::ostringstream out;
    out << "事件：" << reason << "；状态：" << gameState
        << "；PV：" << (pvsel ? static_cast<int>(pvsel->PVID) : -1)
        << "；模式：" << (pvsel ? pvsel->gameModeIndex : 0)
        << "；时钟：" << (playbackStatus ? playbackStatus->currentPlaybackTime : -1.0f)
        << "；播放：" << (playbackStatus2 ? playbackStatus2->isPlaying : 0)
        << "；会话：" << session.epoch << "；准备：" << session.prepared << "；录制：" << session.active
        << "；曲名：" << title << "；人声静音：" << nonVocal << "\n";
    std::lock_guard<std::mutex> lock(guard);
    if (diagnostics.size() < 128) diagnostics.push_back(out.str());
}

// 观察已有歌曲加载事件，补齐不返回选曲界面的连续切歌与同曲循环。
void ObsManager::OnSongAudio(const std::string& path) {
    std::lock_guard<std::mutex> lifecycleLock(lifecycleGuard);
    if (!initialized) return;
    std::string normalized = path;
    std::replace(normalized.begin(), normalized.end(), '\\', '/');
    if (normalized.find("sound/song/") == std::string::npos && normalized.find("pv_") == std::string::npos) return;
    if (session.loadingHold && !session.playbackStarted && !session.finished) {
        session.awaitingFirstSong = false;
        session.prepared = session.waitingForReset = true;
        session.previousTime = -1.0f;
        Trace("首次歌曲绑定，保持加载录像"); Publish(); return;
    }
    if (session.rhythm && session.began && !session.finished) {
        session.Finish(2);
        Publish();
    }
    else if (!session.rhythm && session.began && !session.finished) {
        const bool naturalEnd = session.IsNaturalClockEnd(GetTickCount64());
        session.FinishPv(naturalEnd, naturalEnd ? 0 : (session.paused ? 1 : 2));
        Publish();
    }
    else if (session.active) { session.active = session.prepared = false; Publish(); }
    session.OnSongLoaded();
    const bool supported = pvsel && static_cast<int>(pvsel->PVID) > 0 &&
        (pvsel->gameModeIndex == 0 || pvsel->gameModeIndex == 0x0101 || pvsel->gameModeIndex == 0x010101);
    if (includeLoading && supported) BeginLoading(static_cast<int>(pvsel->PVID), pvsel->gameModeIndex == 0, false);
    Trace("歌曲加载");
    Publish();
}

// 单曲结果画面与列表切歌均结束本首；准备事件仍在原游戏切换完成后读取标题。
void ObsManager::OnGameState(const char* state) {
    std::lock_guard<std::mutex> lifecycleLock(lifecycleGuard);
    if (!initialized || !state) return;
    gameState = state;
    const bool prepare = strcmp(state, "PV POST PROCESS TASK") == 0;
    const bool rhythm = pvsel && pvsel->gameModeIndex == 0;
    const bool loadingEntry = strcmp(state, "PV_STAGE") == 0 || strcmp(state, "PV_WATCH") == 0;
    const int selected = pvsel ? static_cast<int>(pvsel->PVID) : -1;
    const bool continuing = session.loadingHold && !session.playbackStarted && !session.finished && selected == session.pvid;
    if (loadingEntry && continuing) return;
    if (loadingEntry && includeLoading && selected > 0 && pvsel &&
        (rhythm || pvsel->gameModeIndex == 0x0101 || pvsel->gameModeIndex == 0x010101)) {
        if (!session.rhythm && session.began && !session.finished) {
            const bool naturalEnd = session.IsNaturalClockEnd(GetTickCount64());
            session.FinishPv(naturalEnd, naturalEnd ? 0 : (session.paused ? 1 : 2));
            Publish();
        }
        else if (session.active) {
            if (session.rhythm) session.Finish(1); else session.active = session.prepared = false;
            Publish();
        }
        BeginLoading(selected, rhythm, true);
        Trace("进入曲目加载，提前录制"); Publish(); return;
    }
    if (prepare && !continuing && session.rhythm && session.began && !session.finished) {
        session.Finish(2); Publish();
    }
    if (!session.rhythm && session.began && !session.finished) {
        if (strcmp(state, "GameResultTask") == 0) {
            session.FinishPv(true, 0); Publish();
        }
        else if ((loadingEntry || prepare) && !continuing) {
            const bool naturalEnd = session.IsNaturalClockEnd(GetTickCount64());
            session.FinishPv(naturalEnd, naturalEnd ? 0 : (session.paused ? 1 : 2)); Publish();
        }
        else if (ObsPvSession::IsEndState(state)) {
            const bool naturalEnd = session.IsNaturalClockEnd(GetTickCount64());
            session.FinishPv(naturalEnd, naturalEnd ? 0 : 1); Publish();
        }
    }
    session.OnState(state, pvsel ? static_cast<int>(pvsel->PVID) : -1, rhythm);
    if (prepare && !continuing) {
        session.policy = session.rhythm ? retentionPolicy : pvRetentionPolicy;
        session.discardAction = discardAction;
        session.difficulty = pvsel ? static_cast<int>(pvsel->diff) : -1;
        session.edition = pvsel && pvsel->diffEx ? 1 : 0;
    }
    if (strcmp(state, "PV POST PROCESS TASK") == 0) {
        title = PVWaitScreenInfo ? PVWaitScreenInfo->Name : std::string();
        // 标题沿用游戏当前生效的数据；过长或无标题时由 Helper 使用 PVID 后备。
        if (title.size() > 1000) title.clear();
    }
    Trace(state && strcmp(state, "GameResultTask") == 0 ? "单曲自然结束" : "状态切换");
    Publish();
}

// 开局只冻结设置和曲目身份，加载阶段不借用上一首等待画面标题或未应用的伴奏状态。
void ObsManager::FreezeAttempt(bool loading) {
    session.armedAtStart = enabled && (session.rhythm ? autoRecordGame : autoRecord) && HelperOnline();
    session.policy = session.rhythm ? retentionPolicy : pvRetentionPolicy;
    session.discardAction = discardAction;
    session.difficulty = pvsel ? static_cast<int>(pvsel->diff) : -1;
    session.edition = pvsel && pvsel->diffEx ? 1 : 0;
    nonVocal = loading ? false : NonVocalManager_Inst.IsNonVocalApplied();
    title = !loading && PVWaitScreenInfo ? PVWaitScreenInfo->Name : std::string();
    if (title.size() > 1000) title.clear();
}

// 后台每秒心跳，Helper忙于停录时回复可能延迟数秒，10秒内回复过即视为在线。
bool ObsManager::HelperOnline() const {
    const auto seen = helperSeenTick.load();
    return seen && GetTickCount64() - seen <= 10000;
}

// 加载与无加载页重试使用相同attempt；本地准备不触发任何游戏动作。
void ObsManager::BeginLoading(int pvid, bool rhythm, bool awaitAudio) {
    session.loadingHold = false;
    session.OnState("PV POST PROCESS TASK", pvid, rhythm);
    session.loadingHold = true; session.awaitingFirstSong = awaitAudio;
    session.active = session.began = true;
    session.prepared = !awaitAudio; session.waitingForReset = !awaitAudio;
    FreezeAttempt(true);
}

// 原状态函数完成后调用，避免尚未提交的结算数据被当作最终结果。
void ObsManager::OnResultReady() {
    std::lock_guard<std::mutex> lifecycleLock(lifecycleGuard);
    // 不合格也不在结算画面提前停录：玩家常在失败后直接重试，录像须保持到离开（停录）或重试（续录切分）。
    CaptureResult();
    Publish();
}

// 结算只冻结一次，重载歌曲时不再读取可能已重置的全局成绩。
void ObsManager::CaptureResult() {
    if (session.rhythm && session.resultSeen && !session.finished && !session.resultReadAttempted) {
        session.resultReadAttempted = true;
        session.result = nativeScore.Read(session.pvid, session.difficulty, session.edition);
        // 记录原始读回，便于对照结果画面核实评级字段。
        const auto& r = session.result;
        std::ostringstream detail;
        detail << "结算读回：有效" << r.valid << " 评级" << r.grade << " 达成率" << r.percent << " 通关线" << r.border
               << " 判定" << r.cool << "/" << r.fine << "/" << r.safe << "/" << r.sad << "/" << r.worst
               << " 分数" << r.score << " 最大连击" << r.maxCombo;
        Trace(detail.str().c_str());
    }
}

// 播放暂停不结束录制；重新开始或更换 PV 则生成新的会话。
void ObsManager::OnFrame() {
    std::lock_guard<std::mutex> lifecycleLock(lifecycleGuard);
    if (!initialized) return;
    const bool viewer = pvsel && static_cast<int>(pvsel->PVID) > 0 &&
        (pvsel->gameModeIndex == 0x0101 || pvsel->gameModeIndex == 0x010101 || pvsel->gameModeIndex == 0);
    const auto oldEpoch = session.epoch;
    const bool wasActive = session.active;
    const bool hadPlayback = session.playbackStarted;
    const auto tick = GetTickCount64();
    // 没有歌曲重载通知的时钟重置也必须先提交旧局弃片终态。
    const float now = playbackStatus ? playbackStatus->currentPlaybackTime : -1.0f;
    const bool playing = playbackStatus2 && playbackStatus2->isPlaying;
    if (session.rhythm && session.active && session.playbackStarted && !session.resultSeen && playing && now <= 1.0f && session.previousTime > 2.0f) {
        session.Finish(2); Publish(); session.OnSongLoaded();
    }
    if (session.rhythm && session.active && !session.resultSeen && viewer && static_cast<int>(pvsel->PVID) != session.pvid) {
        session.Finish(1); Publish(); session.OnSongLoaded();
    }
    if (session.rhythm && session.active && !session.loadingHold && !viewer && !session.resultSeen) { session.Finish(1); Publish(); }
    if (!session.rhythm && session.active && !session.finished) {
        if (session.playbackStarted && playing && now <= 1.0f && session.previousTime > 2.0f) {
            const bool naturalEnd = session.IsNaturalClockEnd(tick);
            session.FinishPv(naturalEnd, naturalEnd ? 0 : (session.paused ? 1 : 2)); Publish(); session.OnSongLoaded();
        }
        else if (viewer && static_cast<int>(pvsel->PVID) != session.pvid) {
            const bool naturalEnd = session.IsNaturalClockEnd(tick);
            session.FinishPv(naturalEnd, naturalEnd ? 0 : (session.paused ? 1 : 2)); Publish(); session.OnSongLoaded();
        }
        else if (!session.loadingHold && !viewer) {
            const bool naturalEnd = session.IsNaturalClockEnd(tick);
            session.FinishPv(naturalEnd, naturalEnd ? 0 : 1); Publish();
        }
    }
    session.OnFrame(viewer, viewer ? static_cast<int>(pvsel->PVID) : -1,
        playbackStatus2 && playbackStatus2->isPlaying,
        now, tick);
    if (session.epoch != oldEpoch) Trace("曲目变化或回到开头");
    if (!wasActive && session.active) {
        FreezeAttempt(false);
        // 在首帧递增时固定真实静音状态，录制中开关变化不重命名已有文件。
        nonVocal = NonVocalManager_Inst.IsNonVocalApplied();
        title = PVWaitScreenInfo ? PVWaitScreenInfo->Name : std::string();
        if (title.size() > 1000) title.clear();
        Trace("开始播放");
    }
    else if (!hadPlayback && session.playbackStarted) {
        nonVocal = NonVocalManager_Inst.IsNonVocalApplied();
        title = PVWaitScreenInfo ? PVWaitScreenInfo->Name : std::string();
        if (title.size() > 1000) title.clear();
        Trace("加载结束，同一录像继续播放");
    }
    if (enabled && tick - lastSampleTick >= 1000) {
        lastSampleTick = tick;
        Trace("每秒采样");
    }
    Publish();
}

// 所有等待限定在后台线程，事件完成或超时都回收资源。
std::string ObsManager::Exchange(const std::string& message) {
    HANDLE pipe = CreateFileW(L"\\\\.\\pipe\\DivaKaraokeObsV1", GENERIC_READ | GENERIC_WRITE,
        0, nullptr, OPEN_EXISTING, FILE_FLAG_OVERLAPPED, nullptr);
    if (pipe == INVALID_HANDLE_VALUE) return "录制助手未连接，请运行配套启动器";
    OVERLAPPED operation{};
    operation.hEvent = CreateEventW(nullptr, TRUE, FALSE, nullptr);
    if (!operation.hEvent) { CloseHandle(pipe); return "Helper 通信资源不足"; }
    DWORD count = 0;
    BOOL ok = WriteFile(pipe, message.data(), static_cast<DWORD>(message.size()), &count, &operation);
    if (!ok && GetLastError() == ERROR_IO_PENDING) {
        if (WaitForSingleObject(operation.hEvent, 1500) == WAIT_OBJECT_0)
            ok = GetOverlappedResult(pipe, &operation, &count, FALSE);
    }
    char reply[2048] = {};
    if (ok) {
        ResetEvent(operation.hEvent);
        operation.Internal = operation.InternalHigh = 0;
        ok = ReadFile(pipe, reply, sizeof(reply) - 1, &count, &operation);
        if (!ok && GetLastError() == ERROR_IO_PENDING) {
            if (WaitForSingleObject(operation.hEvent, 4000) == WAIT_OBJECT_0)
                ok = GetOverlappedResult(pipe, &operation, &count, FALSE);
        }
    }
    if (!ok) {
        CancelIoEx(pipe, &operation);
        // OVERLAPPED 内存只能在取消完成后释放；等待仍然只发生于后台。
        GetOverlappedResult(pipe, &operation, &count, TRUE);
    }
    CloseHandle(operation.hEvent);
    CloseHandle(pipe);
    return ok ? std::string(reply, count) : "Helper 通信超时；游戏继续运行";
}

// 变化立即发送，未变化时每秒心跳，游戏退出后由 Helper 看门狗收尾。
void ObsManager::Worker() {
    std::string previous;
    auto last = std::chrono::steady_clock::now() - std::chrono::seconds(2);
    for (;;) {
        std::string current;
        std::vector<std::string> pendingDiagnostics;
        bool queued = false;
        { std::lock_guard<std::mutex> lock(guard); queued = !outgoing.empty(); current = queued ? outgoing.front() : request; pendingDiagnostics.swap(diagnostics); }
        if (!pendingDiagnostics.empty()) {
            std::ofstream log(std::filesystem::path(FullPathInDllFolder(L"obs-runtime.log")), std::ios::app);
            for (const auto& line : pendingDiagnostics) log << line;
        }
        const auto now = std::chrono::steady_clock::now();
        bool retry = false;
        if (queued || current != previous || now - last >= std::chrono::seconds(1)) {
            const std::string reply = Exchange(current);
            { std::lock_guard<std::mutex> lock(guard); status = reply;
                if (reply.rfind("v7ok ", 0) == 0 || reply.rfind("v6ok ", 0) == 0) {
                    helperSeenTick = GetTickCount64();
                    // v7/v6回复为「v7ok 序号 R剩余精修段数 状态」。
                    auto text = reply.find(' ', 5);
                    if (text != std::string::npos && reply.compare(text + 1, 1, "R") == 0) {
                        const auto end = reply.find(' ', text + 1);
                        refinePending = (std::max)(0, std::atoi(reply.substr(text + 2, end - text - 2).c_str()));
                        text = end;
                    }
                    if (text != std::string::npos) status = reply.substr(text + 1);
                }
                if (queued && !outgoing.empty() && outgoing.front() == current) {
                    bool acknowledged = current.rfind("v7 ", 0) != 0 && current.rfind("v6 ", 0) != 0;
                    if (!acknowledged) {
                        std::istringstream packet(current), ack(reply);
                        std::string word;
                        unsigned long long sent = 0, received = 0;
                        for (int i = 0; i < 9; ++i) packet >> word;
                        packet >> sent;
                        ack >> word >> received;
                        acknowledged = (word == "v7ok" || word == "v6ok") && received == sent;
                    }
                    if (acknowledged) outgoing.pop_front(); else retry = true;
                }
            }
            previous = current;
            last = std::chrono::steady_clock::now();
        }
        if (retry) std::this_thread::sleep_for(std::chrono::milliseconds(200));
        std::unique_lock<std::mutex> lock(guard);
        workerWake.wait_until(lock, last + std::chrono::seconds(1), [&] {
            return request != previous || !diagnostics.empty() || !outgoing.empty();
        });
    }
}

namespace {
static void ShowTooltip(const char* text) {
    if (!text || !*text || ImGui::IsPopupOpen(nullptr, ImGuiPopupFlags_AnyPopup)) return;
    ImGui::BeginTooltip();
    ImGui::PushTextWrapPos(ImGui::GetFontSize() * 24.0f);
    ImGui::TextUnformatted(text);
    ImGui::PopTextWrapPos();
    ImGui::EndTooltip();
}

static void DrawDottedUnderline(ImVec2 min, ImVec2 max, ImU32 color) {
    const float y = max.y - ImGui::GetStyle().FramePadding.y + 1.0f;
    auto* drawList = ImGui::GetWindowDrawList();
    for (float x = min.x; x < max.x; x += 5.0f) {
        drawList->AddLine(ImVec2(x, y), ImVec2((std::min)(x + 2.0f, max.x), y), color, 1.0f);
    }
}

static bool DrawHelpBadge(ImVec2 center, float radius) {
    const ImVec2 bMin(center.x - radius, center.y - radius);
    const ImVec2 bMax(center.x + radius, center.y + radius);
    const bool hovered = !ImGui::IsPopupOpen(nullptr, ImGuiPopupFlags_AnyPopup) && ImGui::IsMouseHoveringRect(bMin, bMax);
    const ImU32 col = ImGui::GetColorU32(hovered ? ImGuiCol_Text : ImGuiCol_TextDisabled, hovered ? 0.95f : 0.70f);
    auto* drawList = ImGui::GetWindowDrawList();
    drawList->AddCircle(center, radius, col, 20, 1.0f);
    const float qSize = ImGui::GetFontSize() * 0.78f;
    const ImVec2 qDims = ImGui::GetFont()->CalcTextSizeA(qSize, FLT_MAX, 0.0f, "?");
    drawList->AddText(ImGui::GetFont(), qSize,
        ImVec2(center.x - qDims.x * 0.5f, center.y - qDims.y * 0.5f - 0.5f), col, "?");
    return hovered;
}

// ImGui 1.88 没有 AutoResizeY Child，使用 Group + 边框绘制实现自适应高度分组框。
struct ObsGroupBox {
    float width = 0.0f;
    static constexpr float padX = 8.0f;
    static constexpr float padY = 6.0f;

    explicit ObsGroupBox(const char* title, const char* tooltip = nullptr) {
        ImGui::Spacing();
        ImGui::BeginGroup();
        ImGui::PushID(title);
        width = (std::max)(120.0f, ImGui::GetContentRegionAvail().x);
        const float boxLeft = ImGui::GetCursorScreenPos().x;
        ImGui::Dummy(ImVec2(width, padY));
        ImGui::Indent(padX);
        const float inner = (std::max)(120.0f, width - padX * 2.0f);
        ImGui::PushTextWrapPos(ImGui::GetCursorPosX() + inner);
        ImGui::TextColored(ImVec4(0.78f, 0.88f, 1.0f, 1.0f), "%s", title);
        const ImVec2 tMin = ImGui::GetItemRectMin();
        const ImVec2 tMax = ImGui::GetItemRectMax();
        bool hovered = ImGui::IsItemHovered();
        if (tooltip && *tooltip) {
            constexpr float radius = 8.0f;
            const ImVec2 badgeCenter(boxLeft + width - padX - radius, (tMin.y + tMax.y) * 0.5f);
            if (DrawHelpBadge(badgeCenter, radius)) hovered = true;
        }
        if (hovered && tooltip && *tooltip) ShowTooltip(tooltip);
        const float lineY = ImGui::GetCursorScreenPos().y + 1.0f;
        ImGui::GetWindowDrawList()->AddLine(
            ImVec2(boxLeft + padX, lineY), ImVec2(boxLeft + width - padX, lineY),
            ImGui::GetColorU32(ImGuiCol_Separator), 1.0f);
        ImGui::Dummy(ImVec2(0.0f, 4.0f));
    }

    ~ObsGroupBox() {
        ImGui::PopTextWrapPos();
        ImGui::Unindent(padX);
        ImGui::Dummy(ImVec2(width, padY));
        ImGui::PopID();
        ImGui::EndGroup();
        ImGui::GetWindowDrawList()->AddRect(
            ImGui::GetItemRectMin(), ImGui::GetItemRectMax(),
            ImGui::GetColorU32(ImGuiCol_Border), 4.0f, 0, 1.0f);
        ImGui::Spacing();
    }
};

// 标签在左（带淡灰虚线提示）、下拉框在右，悬停标签或选框弹出说明。
static bool LabeledCombo(const char* label, const char* id, int* current, const char* items, const char* tooltip = nullptr, float rightMargin = 0.0f) {
    const float startX = ImGui::GetCursorPosX();
    const float avail = ImGui::GetContentRegionAvail().x - rightMargin;
    const float labelCol = (std::max)(148.0f, ImGui::CalcTextSize(label).x + 12.0f);
    ImGui::AlignTextToFramePadding();
    ImGui::TextUnformatted(label);
    bool hovered = ImGui::IsItemHovered();
    if (tooltip && *tooltip) {
        DrawDottedUnderline(ImGui::GetItemRectMin(), ImGui::GetItemRectMax(),
            ImGui::GetColorU32(ImGuiCol_TextDisabled, hovered ? 0.90f : 0.55f));
    }
    ImGui::SameLine();
    ImGui::SetCursorPosX(startX + labelCol);
    ImGui::SetNextItemWidth((std::max)(120.0f, avail - labelCol));
    const bool changed = ImGui::Combo(id, current, items);
    if (ImGui::IsItemHovered()) hovered = true;
    if (hovered && tooltip && *tooltip) ShowTooltip(tooltip);
    return changed;
}
} // namespace

// 联动与自动录制分别可关闭；关闭时停止本功能拥有的录制。
void ObsManager::OnImGUI() {
    std::lock_guard<std::mutex> lifecycleLock(lifecycleGuard);
    ImGui::Separator();
    ImGui::TextUnformatted("OBS 录制");
    bool changed = ImGui::Checkbox("启用 OBS 联动", &enabled);
    changed = ImGui::Checkbox("录制加载画面（PV与游戏共用）", &includeLoading) || changed;
    changed = LabeledCombo("弃片处理方式", "##discard_action", &discardAction, "移入弃片文件夹\0直接删除（不可恢复）\0",
        "对PV与游戏产生的所有弃片生效；\n移入弃片文件夹：移至 OBS弃片 子目录；\n直接删除：永久删除，不可恢复。\n异常录像始终进入待检查，不会被自动删除。") || changed;

    {
        ObsGroupBox pvGroup("PV / 播放列表录制", "独立时只用曲名；联动卡拉OK时附加Vocal状态。设置从下一首生效。");
        changed = ImGui::Checkbox("PV / 播放列表自动录制（持续待命）", &autoRecord) || changed;
        if (autoRecord) {
            static const char* pvHints[] = {
                "保留：开始播放后的每一首PV，包括中途手动退出和列表切歌。",
                "保留：自然播完或列表切歌（含手动切歌）的PV。\n丢弃：中途暂停后退出或重开等手动中断操作。",
                "保留：完整播完一首的PV（含单曲结束及播放列表自然播完）。\n丢弃：任何中途退出、切歌或重播中断。" };
            if (LabeledCombo("PV 录像保留条件", "##pv_retention_policy", &pvRetentionPolicy,
                "全部保留（含中途退出/切歌）\0仅手动退出视为弃片（切歌保留）\0仅播完整首保留（任何中断视为弃片）\0",
                pvHints[pvRetentionPolicy], ObsGroupBox::padX)) {
                changed = true;
            }
        }
    }

    {
        ObsGroupBox gameGroup("游戏录制", "按实际结果命名，不使用Vocal后缀。成绩读不出等异常录像进入待检查；离开结算画面时停录，重试时连续录制。设置从下一局生效。");
        changed = ImGui::Checkbox("游戏自动录制", &autoRecordGame) || changed;
        if (autoRecordGame) {
            // 下拉按从宽到严显示，配置值沿用旧编号，已保存的选择升级后含义不变。
            static const int order[] = { 4, 0, 1, 2, 3 };
            static const char* hints[] = {
                "保留：打完整首的录像，包括达成率未到通关线的NOT CLEAR。\n丢弃：FAILED、中途退出、重试。",
                "保留：达成率到通关线的录像（STANDARD及以上）。\n丢弃：NOT CLEAR、FAILED、中途退出、重试。",
                "保留：PERFECT且SAFE/SAD/WORST为0。\n丢弃：其余所有录像。",
                "保留：FC且FINE为0。\n丢弃：其余所有录像。",
                "保留：每一局录像，包括FAILED、中途退出和重试，文件名标注实际结果。" };
            int shown = 0;
            while (shown < 4 && order[shown] != retentionPolicy) ++shown;
            if (LabeledCombo("录像保留条件", "##retention_policy", &shown,
                "全部保留（含失败/退出/重试）\0打完整首（含未通关）\0通关（CLEAR）\0全连（FC）\0零FINE（F0）\0",
                hints[retentionPolicy], ObsGroupBox::padX)) {
                retentionPolicy = order[shown]; changed = true;
            }
            if (!nativeScore.Supported()) ImGui::TextUnformatted("当前版本无法确认成绩；完成的录像将进入待检查。");
            static const char* splitHints[] = {
                "快速：重试时录像不停，离开后把整段无损切成每局一个文件，几秒完成。切分要用ffmpeg；没有时自动改为直接重录。",
                "精确：先快速切分，离开曲目后用显卡重新编码新一局开头，约8倍实时；新一首开始录制时自动暂停，录完继续。需要ffmpeg。",
                "直接重录：重试时停止旧录像、立刻开始新录像，不需要ffmpeg；新一局开头约少0.35秒。" };
            changed = LabeledCombo("重试切分", "##retry_split", &retrySplit,
                "快速（新一局开头带约1秒重试画面）\0精确（离开曲目后精修开头）\0直接重录（停录再开）\0",
                splitHints[retrySplit], ObsGroupBox::padX) || changed;
            if (retrySplit == 1 || refinePending > 0)
                changed = ImGui::Checkbox("不录制时在游戏内显示精修进度", &refineOverlay) || changed;
        }
    }

    if (changed) {
        Save();
        Publish();
        if (enabled) EnsureWorker();
    }
    if (enabled && session.began && !session.armedAtStart && (session.rhythm ? autoRecordGame : autoRecord))
        ImGui::TextWrapped(HelperOnline() ? "本首开始时未开启录制，从下一首生效。" : "本首开始时录制助手未连接，从下一首生效。");
    if (ImGui::Button("测试 OBS 连接")) { ++testCounter; Publish(); EnsureWorker(); }
    std::string current;
    { std::lock_guard<std::mutex> lock(guard); current = status; }
    ImGui::TextWrapped("状态：%s", current.c_str());
    int pending = 0;
    { std::lock_guard<std::mutex> lock(guard); pending = refinePending; }
    if (pending > 0) ImGui::TextWrapped("录像精修：剩余 %d 段（录制时自动暂停）", pending);
    ImGui::TextDisabled("设置和窗口位置自动保存。");
}

// 只在不录制时显示：OBS游戏采集会录进屏幕上的一切，进入加载或播放的同一帧就不再绘制。
void ObsManager::OnOverlay() {
    std::lock_guard<std::mutex> lifecycleLock(lifecycleGuard);
    int pending = 0;
    { std::lock_guard<std::mutex> lock(guard); pending = refinePending; }
    if (!initialized || !enabled || !refineOverlay || pending <= 0 || session.active) return;
    const auto* viewport = ImGui::GetMainViewport();
    ImGui::SetNextWindowPos(ImVec2(viewport->WorkPos.x + 16.0f, viewport->WorkPos.y + viewport->WorkSize.y - 16.0f),
        ImGuiCond_Always, ImVec2(0.0f, 1.0f));
    ImGui::SetNextWindowBgAlpha(0.55f);
    ImGui::Begin("##录像精修提示", nullptr, ImGuiWindowFlags_NoDecoration | ImGuiWindowFlags_NoInputs |
        ImGuiWindowFlags_AlwaysAutoResize | ImGuiWindowFlags_NoSavedSettings | ImGuiWindowFlags_NoFocusOnAppearing | ImGuiWindowFlags_NoNav);
    ImGui::Text("录像精修中，剩余 %d 段", pending);
    ImGui::End();
}
