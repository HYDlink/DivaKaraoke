#include <globals.h>
#include <atomic>
#include <thread>
#include <condition_variable>
#include <deque>
#include <managers/obs_native_score.h>
#define private public
#include <managers/obs_manager.h>
#undef private
#include <cstdio>
#include <managers/non_vocal_manager.h>

// 测试只检查协议发布，不控制真实歌曲音量。
NonVocalManager& GetNonVocalManager() { static NonVocalManager manager; return manager; }
// 隔离测试没有绑定歌曲，不请求静音。
bool NonVocalManager::IsNonVocalApplied() { return false; }

// 所有协议字段保持原格式，重复帧必须跳过编码；变化仍立即发布。
bool VerifyPublishChanges() {
    ObsManager manager;
    manager.Publish();
    manager.request = "重复帧哨兵";
    manager.Publish();
    if (manager.request != "重复帧哨兵") return false;
    manager.title = "测试曲目";
    manager.Publish();
    if (manager.request.find("e6b58be8af95e69bb2e79bae") == std::string::npos) return false;
    for (int field = 0; field < 7; ++field) {
        const auto previous = manager.request;
        if (field == 0) ++manager.session.epoch;
        if (field == 1) manager.session.pvid = 261;
        if (field == 2) manager.session.active = true;
        if (field == 3) { manager.enabled = true; manager.autoRecord = true; manager.session.armedAtStart = true; }
        if (field == 4) ++manager.testCounter;
        if (field == 5) manager.nonVocal = true;
        if (field == 6) manager.enabled = false;
        manager.Publish();
        if (manager.request == previous) return false;
        const auto current = manager.request;
        manager.Publish();
        if (manager.request != current) return false;
    }
    return true;
}

// 按现场单曲结束序列回放真实管理器，检查冻结时钟与错误的播放标记不会重启录制。
bool VerifySinglePvEnd() {
    PvSelector selector{};
    DivaPlaybackStatus clock{};
    DivaPlaybackStatus2 playing{};
    PVWaitScreenInfoStruct info{};
    selector.PVID = 805;
    selector.gameModeIndex = 0x0101;
    playing.isPlaying = 1;
    info.Name = "ロストワンの号哭";
    pvsel = &selector;
    playbackStatus = &clock;
    playbackStatus2 = &playing;
    PVWaitScreenInfo = &info;
    ObsManager manager;
    manager.initialized = true;
    manager.enabled = manager.autoRecord = true;
    manager.OnGameState("PV POST PROCESS TASK");
    manager.OnFrame();
    clock.currentPlaybackTime = 0.1f;
    manager.OnFrame();
    if (!manager.session.active) return false;
    const auto firstEpoch = manager.session.epoch;
    // 人工暂停只冻结时钟，当前文件继续保持录制。
    clock.currentPlaybackTime = 11.7773f;
    manager.OnGameState("PAUSE_MENU_SWITCH");
    playing.isPlaying = 0;
    manager.OnFrame();
    if (!manager.session.active || manager.session.epoch != firstEpoch) return false;
    playing.isPlaying = 1;
    clock.currentPlaybackTime = 218.339f;
    manager.OnFrame();
    const auto recordingSnapshot = manager.request;
    manager.OnGameState("GameResultTask");
    const auto endedSnapshot = manager.request;
    if (manager.session.active || manager.session.prepared || endedSnapshot == recordingSnapshot) return false;
    for (int frame = 0; frame < 600; ++frame) manager.OnFrame();
    if (manager.session.active || manager.request != endedSnapshot) return false;
    // 结果画面里的残余时钟继续增长也不能重新认领同一会话。
    clock.currentPlaybackTime += 1.0f;
    manager.OnFrame();
    if (manager.session.active || manager.session.epoch != firstEpoch) return false;
    manager.OnGameState("GameResultTask");
    if (manager.request != endedSnapshot) return false;
    std::ofstream output("artifacts/obs-single-end/session-snapshots.txt");
    output << "正常录制快照：" << recordingSnapshot << "自然结束快照：" << endedSnapshot;
    if (!output) return false;
    // 用户重播同曲建立独立文件；列表下一首亦使用相同准备流程。
    clock.currentPlaybackTime = 0.0f;
    manager.OnGameState("PV POST PROCESS TASK");
    manager.OnFrame();
    clock.currentPlaybackTime = 0.1f;
    manager.OnFrame();
    if (!manager.session.active || manager.session.epoch == firstEpoch) return false;
    manager.OnGameState("GameResultTask");
    selector.PVID = 249;
    info.Name = "アゲアゲアゲイン";
    clock.currentPlaybackTime = 0.0f;
    manager.OnGameState("PV POST PROCESS TASK");
    manager.OnFrame();
    clock.currentPlaybackTime = 0.1f;
    manager.OnFrame();
    const bool nextStarted = manager.session.active && manager.session.pvid == 249;
    pvsel = nullptr;
    playbackStatus = nullptr;
    playbackStatus2 = nullptr;
    PVWaitScreenInfo = nullptr;
    return nextStarted;
}

// 用生产管理器验证结算后重试的旧局终态排队、冻结成绩和中途弃片。
bool VerifyRhythmAttempts() {
    ObsAttemptResult perfect{ true, 5, 100, 1, 0, 0, 0, 12345, 101 };
    for (int policy = 0; policy < 4; ++policy) {
        if (EvaluateObsResult(perfect, policy) != (policy == 3 ? ObsDisposition::Discard : ObsDisposition::Keep)) return false;
        auto failed = perfect; failed.grade = 0;
        if (EvaluateObsResult(failed, policy) != ObsDisposition::Discard) return false;
    }
    if (EvaluateObsResult({}, 0) != ObsDisposition::Review) return false;
    // 全部保留：FAILED与未结算终止都保留，坏数据仍待检查。
    auto failedAll = perfect; failedAll.grade = 0;
    if (EvaluateObsResult(failedAll, 4) != ObsDisposition::Keep || EvaluateObsResult(perfect, 4) != ObsDisposition::Keep) return false;
    if (EvaluateObsResult({}, 4) != ObsDisposition::Review) return false;
    ObsPvSession quitAll; quitAll.rhythm = true; quitAll.policy = 4; quitAll.Finish(1);
    ObsPvSession quitFinished; quitFinished.rhythm = true; quitFinished.policy = 0; quitFinished.Finish(1);
    if (quitAll.disposition != ObsDisposition::Keep || quitFinished.disposition != ObsDisposition::Discard) return false;
    PvSelector selector{};
    selector.PVID = 42; selector.diff = 2; selector.gameModeIndex = 0;
    DivaPlaybackStatus clock{};
    DivaPlaybackStatus2 playing{}; playing.isPlaying = 1;
    PVWaitScreenInfoStruct info{}; info.Name = "成绩测试";
    pvsel = &selector; playbackStatus = &clock; playbackStatus2 = &playing; PVWaitScreenInfo = &info;
    ObsManager manager;
    manager.initialized = true; manager.enabled = true; manager.autoRecordGame = true; manager.retentionPolicy = 2;
    manager.discardAction = 1;
    manager.OnGameState("PV POST PROCESS TASK");
    manager.OnFrame(); clock.currentPlaybackTime = 0.1f; manager.OnFrame();
    if (manager.session.discardAction != 1 || manager.session.policy != 2) return false;
    manager.discardAction = 0; manager.retentionPolicy = 3;
    manager.OnFrame();
    if (manager.session.discardAction != 1 || manager.session.policy != 2) return false;
    const auto first = manager.session.epoch;
    manager.OnGameState("GameResultTask");
    // 隔离样本只写测试管理器，不写游戏内存。
    manager.session.result = perfect;
    manager.session.resultReadAttempted = true;
    selector.PVID = static_cast<unsigned>(-1);
    manager.OnFrame();
    if (!manager.session.active || !manager.session.resultSeen) return false;
    manager.OnSongAudio("rom/sound/song/pv_042.ogg");
    if (manager.session.epoch == first || manager.session.resultSeen) return false;
    bool oldTerminal = false;
    for (const auto& packet : manager.outgoing) {
        std::istringstream input(packet);
        std::vector<std::string> fields;
        std::string word;
        while (input >> word) fields.push_back(word);
        if (fields.size() == 30 && fields[0] == "v7" && fields[2] == std::to_string(first) && fields[11] == "1") {
            oldTerminal = fields[13] == "1" && fields[15] == "5" && fields[17] == "1" && fields[26] == "2";
        }
    }
    if (!oldTerminal) return false;
    selector.PVID = 42; clock.currentPlaybackTime = 0.0f;
    manager.OnFrame(); clock.currentPlaybackTime = 0.1f; manager.OnFrame();
    if (!manager.session.active || manager.session.result.valid) return false;
    manager.OnGameState("PVsel");
    if (!manager.session.finished || manager.session.disposition != ObsDisposition::Discard) return false;
    // 结算不合格也继续录到离开结算画面，便于失败后直接重试时续录；离开时才以弃片结束。
    manager.OnGameState("PV POST PROCESS TASK");
    clock.currentPlaybackTime = 0.0f; manager.OnFrame();
    clock.currentPlaybackTime = 0.1f; manager.OnFrame();
    manager.OnGameState("GameResultTask");
    manager.session.result = perfect;
    manager.session.resultReadAttempted = true;
    manager.OnResultReady();
    if (manager.session.finished || !manager.session.active) return false;
    manager.OnGameState("PVsel");
    if (!manager.session.finished || manager.session.active || manager.session.disposition != ObsDisposition::Discard) return false;
    clock.currentPlaybackTime = 0.2f; manager.OnFrame();
    if (manager.session.active) return false;
    // 中途启用只从下一局开始，不能把半局录像当成完整成绩录像。
    manager.autoRecordGame = false;
    manager.OnGameState("PV POST PROCESS TASK");
    clock.currentPlaybackTime = 0.0f; manager.OnFrame();
    clock.currentPlaybackTime = 0.1f; manager.OnFrame();
    if (manager.session.armedAtStart) return false;
    manager.autoRecordGame = true; manager.OnFrame();
    if (manager.session.armedAtStart) return false;
    // 结算不合格也继续录到离开结算画面，便于失败后直接重试时续录；离开时才以弃片结束。
    manager.OnGameState("PV POST PROCESS TASK");
    clock.currentPlaybackTime = 0.0f; manager.OnFrame();
    clock.currentPlaybackTime = 0.1f; manager.OnFrame();
    manager.OnGameState("GameResultTask");
    manager.session.result = perfect;
    manager.session.resultReadAttempted = true;
    manager.OnResultReady();
    if (manager.session.finished || !manager.session.active) return false;
    manager.OnGameState("PVsel");
    if (!manager.session.finished || manager.session.active || manager.session.disposition != ObsDisposition::Discard) return false;
    clock.currentPlaybackTime = 0.2f; manager.OnFrame();
    if (manager.session.active) return false;
    // 中途启用只从下一局开始，不能把半局录像当成完整成绩录像。
    manager.autoRecordGame = false;
    manager.OnGameState("PV POST PROCESS TASK");
    clock.currentPlaybackTime = 0.0f; manager.OnFrame();
    clock.currentPlaybackTime = 0.1f; manager.OnFrame();
    if (manager.session.armedAtStart) return false;
    manager.autoRecordGame = true; manager.OnFrame();
    if (manager.session.armedAtStart) return false;
    pvsel = nullptr; playbackStatus = nullptr; playbackStatus2 = nullptr; PVWaitScreenInfo = nullptr;
    return true;
}

// 生产管理器回放加载长停留、初次音频绑定、无加载页重试，PV与游戏都只建一个录像。
bool VerifyLoadingRecording() {
    for (const unsigned long long mode : {0ULL, 0x0101ULL}) {
        PvSelector selector{}; selector.PVID = 207; selector.gameModeIndex = mode;
        DivaPlaybackStatus clock{}; clock.currentPlaybackTime = 180.0f;
        DivaPlaybackStatus2 playing{}; playing.isPlaying = 1;
        PVWaitScreenInfoStruct info{}; info.Name = "上一首旧标题";
        pvsel = &selector; playbackStatus = &clock; playbackStatus2 = &playing; PVWaitScreenInfo = &info;
        ObsManager manager; manager.initialized = manager.enabled = manager.autoRecord = manager.autoRecordGame = true;
        manager.includeLoading = true;
        manager.OnGameState("PV_STAGE");
        const auto first = manager.session.epoch;
        if (!manager.session.active || !manager.session.loadingHold || !manager.title.empty()) return false;
        for (int i = 0; i < 180; ++i) manager.OnFrame();
        if (manager.session.epoch != first || manager.session.playbackStarted) return false;
        // 局中改选项只能影响下一次；初次音频绑定不是重试，不得切成两个文件。
        manager.includeLoading = false;
        info.Name = "本曲正确标题";
        manager.OnGameState("PV POST PROCESS TASK");
        manager.OnSongAudio("rom/sound/song/pv_207.ogg");
        if (manager.session.epoch != first || !manager.session.active) return false;
        // 加载中选择对象暂时清空不等于取消；明确离曲事件仍负责结束。
        selector.PVID = static_cast<unsigned>(-1); manager.OnFrame();
        if (!manager.session.active || manager.session.epoch != first) return false;
        selector.PVID = 207;
        clock.currentPlaybackTime = 0.0f; manager.OnFrame();
        clock.currentPlaybackTime = 0.1f; manager.OnFrame();
        if (!manager.session.playbackStarted || manager.title != info.Name || manager.session.epoch != first) return false;
        // 重试没有加载状态也必须建新attempt；勾选时在歌曲重载通知就开始，非等待加载画面出现。
        manager.includeLoading = true;
        clock.currentPlaybackTime = 30.0f; manager.OnFrame();
        manager.OnSongAudio("rom/sound/song/pv_207.ogg");
        if (!manager.session.active || manager.session.epoch == first || manager.session.awaitingFirstSong) return false;
        const auto retry = manager.session.epoch;
        clock.currentPlaybackTime = 0.0f; manager.OnFrame();
        clock.currentPlaybackTime = 0.1f; manager.OnFrame();
        if (!manager.session.playbackStarted || manager.session.epoch != retry) return false;
        manager.OnGameState("PVsel");
        if (manager.session.active) return false;
        // 未勾选时维持原来播放时钟递增才录，加载中不提前；无加载状态的重试仍能录。
        manager.includeLoading = false;
        manager.OnGameState("PV_STAGE");
        if (manager.session.active) return false;
        manager.OnGameState("PV POST PROCESS TASK");
        manager.OnSongAudio("rom/sound/song/pv_207.ogg");
        clock.currentPlaybackTime = 0.0f; manager.OnFrame();
        clock.currentPlaybackTime = 0.1f; manager.OnFrame();
        if (!manager.session.active || !manager.session.playbackStarted) return false;
    }
    pvsel = nullptr; playbackStatus = nullptr; playbackStatus2 = nullptr; PVWaitScreenInfo = nullptr;
    return true;
}

// 检查核心会话边界；失败时只输出中文，不访问真实游戏或 OBS。
// 读出快照里的录制请求位（第4个字段）。
static bool RequestsRecording(const std::string& request) {
    std::istringstream in(request);
    std::string version, pid, epoch, record;
    in >> version >> pid >> epoch >> record;
    return record == "1";
}

// PV也只认开播时的武装：助手没在线或中途才勾选自动录制，都不补录半首。
bool VerifyPvArmGate() {
    PvSelector selector{}; selector.PVID = 28; selector.gameModeIndex = 0x0101;
    DivaPlaybackStatus clock{}; DivaPlaybackStatus2 playing{}; playing.isPlaying = 1;
    PVWaitScreenInfoStruct info{}; info.Name = "测试PV";
    pvsel = &selector; playbackStatus = &clock; playbackStatus2 = &playing; PVWaitScreenInfo = &info;
    ObsManager manager; manager.initialized = manager.enabled = manager.autoRecord = true;
    auto play = [&] {
        manager.OnGameState("PV POST PROCESS TASK");
        clock.currentPlaybackTime = 0.0f; manager.OnFrame();
        clock.currentPlaybackTime = 0.1f; manager.OnFrame();
    };
    play();
    bool ok = manager.session.active && !manager.session.armedAtStart && !RequestsRecording(manager.request);
    manager.helperSeenTick = GetTickCount64();
    play();
    ok = ok && manager.session.armedAtStart && RequestsRecording(manager.request);
    manager.autoRecord = false;
    play();
    manager.autoRecord = true;
    clock.currentPlaybackTime = 4.0f; manager.OnFrame();
    ok = ok && !manager.session.armedAtStart && !RequestsRecording(manager.request);
    pvsel = nullptr; playbackStatus = nullptr; playbackStatus2 = nullptr; PVWaitScreenInfo = nullptr;
    return ok;
}

// 解析出指定 epoch 的终态快照（finished=1），返回是否找到并提取 seen / policy / disposition / endReason。
static bool FindTerminalPacket(const std::deque<std::string>& packets, unsigned long long epoch,
    int& seen, int& policy, int& disposition, int& endReason) {
    for (const auto& packet : packets) {
        std::istringstream input(packet);
        std::vector<std::string> fields;
        std::string word;
        while (input >> word) fields.push_back(word);
        if (fields.size() == 30 && fields[0] == "v7" && fields[2] == std::to_string(epoch) && fields[11] == "1") {
            seen = std::stoi(fields[10]);
            policy = std::stoi(fields[12]);
            disposition = std::stoi(fields[13]);
            endReason = std::stoi(fields[27]);
            return true;
        }
    }
    return false;
}

// PV 三种保留策略：全部保留、仅手动退出弃片（切歌保留）、仅播完整首保留（任何中断弃片）。
bool VerifyPvRetentionPolicies() {
    if (EvaluateObsPvResult(0, false, 1, true) != ObsDisposition::Keep) return false;
    if (EvaluateObsPvResult(1, false, 1, true) != ObsDisposition::Discard) return false;
    if (EvaluateObsPvResult(1, false, 2, true) != ObsDisposition::Keep) return false;
    if (EvaluateObsPvResult(2, false, 1, true) != ObsDisposition::Discard) return false;
    if (EvaluateObsPvResult(2, false, 2, true) != ObsDisposition::Discard) return false;
    if (EvaluateObsPvResult(2, true, 0, true) != ObsDisposition::Keep) return false;
    if (EvaluateObsPvResult(0, false, 1, false) != ObsDisposition::Review) return false;
    if (EvaluateObsPvResult(1, false, 1, false) != ObsDisposition::Discard) return false;
    if (EvaluateObsPvResult(2, false, 2, false) != ObsDisposition::Discard) return false;

    // 会话级列表自然停钟 vs 暂停退出：使用确定性时间戳检查 IsNaturalClockEnd。
    ObsPvSession s;
    s.policy = 2;
    s.OnState("PV POST PROCESS TASK", 249, false);
    s.OnFrame(true, 249, true, 0.0f, 100);
    s.OnFrame(true, 249, true, 10.0f, 200);
    s.OnFrame(true, 249, true, 223.0f, 1000);
    if (s.IsNaturalClockEnd(1150)) return false;
    s.OnFrame(true, 249, true, 223.0f, 1100);
    if (!s.IsNaturalClockEnd(1350)) return false;
    // 暂停后即使时钟曾停住，也不能被误判成自然结束。
    s.OnState("PAUSE_MENU_SWITCH", 249, false);
    if (s.IsNaturalClockEnd(1600)) return false;

    PvSelector selector{};
    DivaPlaybackStatus clock{};
    DivaPlaybackStatus2 playing{};
    PVWaitScreenInfoStruct info{};
    pvsel = &selector; playbackStatus = &clock; playbackStatus2 = &playing; PVWaitScreenInfo = &info;
    auto cleanup = [&] {
        pvsel = nullptr; playbackStatus = nullptr; playbackStatus2 = nullptr; PVWaitScreenInfo = nullptr;
    };

    // 1. 单曲自然结束（GameResultTask）：三种策略都保留，completed=1, endReason=0。
    for (int policy = 0; policy <= 2; ++policy) {
        selector.PVID = 805; selector.gameModeIndex = 0x0101;
        playing.isPlaying = 1; info.Name = "自然结束";
        ObsManager manager;
        manager.initialized = manager.enabled = manager.autoRecord = true;
        manager.pvRetentionPolicy = policy;
        manager.OnGameState("PV POST PROCESS TASK");
        clock.currentPlaybackTime = 0.0f; manager.OnFrame();
        clock.currentPlaybackTime = 0.1f; manager.OnFrame();
        const auto ep = manager.session.epoch;
        manager.OnGameState("GameResultTask");
        int seen = -1, pol = -1, disp = -1, reason = -1;
        if (!FindTerminalPacket(manager.outgoing, ep, seen, pol, disp, reason) ||
            seen != 1 || pol != policy || disp != static_cast<int>(ObsDisposition::Keep) || reason != 0) {
            cleanup(); return false;
        }
    }

    // 2. 手动暂停并退出（PlaylistSwitch / PVsel）：0保留、1和2弃片，endReason=1，开局冻结策略。
    for (int policy = 0; policy <= 2; ++policy) {
        selector.PVID = 249; selector.gameModeIndex = 0x0101;
        playing.isPlaying = 1; info.Name = "手动退出";
        ObsManager manager;
        manager.initialized = manager.enabled = manager.autoRecord = true;
        manager.pvRetentionPolicy = policy;
        manager.discardAction = 1;
        manager.OnGameState("PV POST PROCESS TASK");
        clock.currentPlaybackTime = 0.0f; manager.OnFrame();
        clock.currentPlaybackTime = 0.1f; manager.OnFrame();
        // 播到一半修改策略和弃片方式，当前这首仍沿用开局设置。
        manager.pvRetentionPolicy = (policy + 1) % 3;
        manager.discardAction = 0;
        if (manager.session.policy != policy || manager.session.discardAction != 1) { cleanup(); return false; }
        const auto ep = manager.session.epoch;
        clock.currentPlaybackTime = 22.0f; manager.OnFrame();
        manager.OnGameState("PAUSE_MENU_SWITCH");
        playing.isPlaying = 0; manager.OnFrame();
        manager.OnGameState("CMN_MENU");
        manager.OnGameState("PlaylistSwitch");
        int seen = -1, pol = -1, disp = -1, reason = -1;
        const int expectedDisp = static_cast<int>(policy == 0 ? ObsDisposition::Keep : ObsDisposition::Discard);
        if (!FindTerminalPacket(manager.outgoing, ep, seen, pol, disp, reason) ||
            seen != 0 || pol != policy || disp != expectedDisp || reason != 1) {
            cleanup(); return false;
        }
        // 下一首才使用新修改的策略。
        manager.OnGameState("PVsel");
        playing.isPlaying = 1;
        manager.OnGameState("PV POST PROCESS TASK");
        clock.currentPlaybackTime = 0.0f; manager.OnFrame();
        clock.currentPlaybackTime = 0.1f; manager.OnFrame();
        if (manager.session.policy != (policy + 1) % 3 || manager.session.discardAction != 0) { cleanup(); return false; }
    }

    // 3. 播放列表手动切歌（时钟仍在推进时 PVID 变化）：0/1保留、2弃片，endReason=2。
    for (int policy = 0; policy <= 2; ++policy) {
        selector.PVID = 249; selector.gameModeIndex = 0x0101;
        playing.isPlaying = 1; info.Name = "切歌前";
        ObsManager manager;
        manager.initialized = manager.enabled = manager.autoRecord = true;
        manager.pvRetentionPolicy = policy;
        manager.OnGameState("PV POST PROCESS TASK");
        clock.currentPlaybackTime = 0.0f; manager.OnFrame();
        clock.currentPlaybackTime = 0.1f; manager.OnFrame();
        const auto ep = manager.session.epoch;
        clock.currentPlaybackTime = 35.0f; manager.OnFrame();
        clock.currentPlaybackTime = 35.5f; manager.OnFrame();
        selector.PVID = 253;
        manager.OnFrame();
        int seen = -1, pol = -1, disp = -1, reason = -1;
        const int expectedDisp = static_cast<int>(policy == 2 ? ObsDisposition::Discard : ObsDisposition::Keep);
        if (!FindTerminalPacket(manager.outgoing, ep, seen, pol, disp, reason) ||
            seen != 0 || pol != policy || disp != expectedDisp || reason != 2) {
            cleanup(); return false;
        }
    }

    // 4. 播放列表自然播完切下一首（尾奏时钟停住 >=200ms 且仍在播放，随后 PVID 变化）：策略2也保留。
    {
        selector.PVID = 249; selector.gameModeIndex = 0x0101;
        playing.isPlaying = 1; info.Name = "列表自然播完";
        ObsManager manager;
        manager.initialized = manager.enabled = manager.autoRecord = true;
        manager.pvRetentionPolicy = 2;
        manager.OnGameState("PV POST PROCESS TASK");
        clock.currentPlaybackTime = 0.0f; manager.OnFrame();
        clock.currentPlaybackTime = 0.1f; manager.OnFrame();
        const auto ep = manager.session.epoch;
        clock.currentPlaybackTime = 223.018f; manager.OnFrame();
        manager.OnFrame();
        Sleep(230);
        manager.OnFrame();
        selector.PVID = 253;
        manager.OnFrame();
        int seen = -1, pol = -1, disp = -1, reason = -1;
        if (!FindTerminalPacket(manager.outgoing, ep, seen, pol, disp, reason) ||
            seen != 1 || pol != 2 || disp != static_cast<int>(ObsDisposition::Keep) || reason != 0) {
            cleanup(); return false;
        }
    }

    // 5. 暂停菜单点「重开」（PAUSE_MENU_SWITCH -> CMN_MENU -> PV_WATCH -> PV_STAGE -> PV POST PROCESS TASK）：
    // 视为手动中断(endReason=1)，策略1和2均弃片旧局，策略0保留；重开后建立新有效录像。
    for (int policy = 0; policy <= 2; ++policy) {
        selector.PVID = 249; selector.gameModeIndex = 0x0101;
        playing.isPlaying = 1; info.Name = "暂停重开";
        ObsManager manager;
        manager.initialized = manager.enabled = manager.autoRecord = true;
        manager.pvRetentionPolicy = policy;
        manager.OnGameState("PV POST PROCESS TASK");
        clock.currentPlaybackTime = 0.0f; manager.OnFrame();
        clock.currentPlaybackTime = 0.1f; manager.OnFrame();
        const auto ep = manager.session.epoch;
        clock.currentPlaybackTime = 25.0f; manager.OnFrame();
        manager.OnGameState("PAUSE_MENU_SWITCH");
        playing.isPlaying = 0; manager.OnFrame();
        manager.OnGameState("CMN_MENU");
        manager.OnGameState("PV_WATCH");
        manager.OnGameState("PV_STAGE");
        int seen = -1, pol = -1, disp = -1, reason = -1;
        const int expectedDisp = static_cast<int>(policy == 0 ? ObsDisposition::Keep : ObsDisposition::Discard);
        if (!FindTerminalPacket(manager.outgoing, ep, seen, pol, disp, reason) ||
            seen != 0 || pol != policy || disp != expectedDisp || reason != 1) {
            cleanup(); return false;
        }
        manager.OnGameState("PV POST PROCESS TASK");
        playing.isPlaying = 1;
        clock.currentPlaybackTime = 0.0f; manager.OnFrame();
        clock.currentPlaybackTime = 0.1f; manager.OnFrame();
        if (!manager.session.active || manager.session.epoch == ep) { cleanup(); return false; }
    }

    cleanup();
    return true;
}

// 首次默认打开面板；按 Ctrl+G 切换后自动保存 show_gui，重读恢复上次显隐状态。
bool VerifyShowGuiPersistence() {
    InitializeDllFilePath();
    const auto cfgPath = FullPathInDllFolder(L"obs-tools.toml");
    const bool hadBefore = std::filesystem::exists(cfgPath);
    std::string backup;
    if (hadBefore) {
        std::ifstream in(cfgPath, std::ios::binary);
        backup.assign((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
    }
    auto restore = [&] {
        std::error_code ec;
        if (hadBefore) {
            std::ofstream out(cfgPath, std::ios::binary | std::ios::trunc);
            out.write(backup.data(), backup.size());
        } else {
            std::filesystem::remove(cfgPath, ec);
        }
    };
    {
        std::error_code ec;
        std::filesystem::remove(cfgPath, ec);
    }
    ObsManager first;
    first.initialized = true;
    first.Load();
    if (!first.ShowGui()) { restore(); return false; }
    first.SetShowGui(false);

    ObsManager second;
    second.initialized = true;
    second.Load();
    const bool ok = !second.ShowGui();
    restore();
    return ok;
}

int main() {
    SetConsoleOutputCP(CP_UTF8);
    if (!VerifyShowGuiPersistence()) { puts("面板显隐自动记忆回归失败。"); return 19; }
    puts("面板显隐记忆回归通过：首次默认显示，Ctrl+G 隐藏后自动保存并重读生效。");
    if (!VerifyLoadingRecording()) { puts("加载画面及无加载页重试回归失败。"); return 16; }
    puts("加载录制回归通过：PV/游戏、旧时钟/标题、初次音频不切片、无加载页重试及开关下一次生效。");
    if (!VerifyPvArmGate()) { puts("PV开播武装回归失败：中途开启或助手离线时不应录制。"); return 17; }
    puts("PV开播武装回归通过：助手离线、中途勾选均不补录半首。");
    if (!VerifyPvRetentionPolicies()) { puts("PV 三种保留策略与自然结束/手动退出/列表切歌判定回归失败。"); return 18; }
    puts("PV 保留策略回归通过：三种策略、单曲/列表自然播完、暂停手动退出、手动切歌与开局冻结。");
    if (!VerifyPublishChanges()) { puts("OBS 快照去重失败。"); return 12; }
    if (!VerifyRhythmAttempts()) { puts("打歌attempt与结算冻结回归失败。"); return 15; }
    std::filesystem::create_directories("artifacts/obs-single-end");
    if (!VerifySinglePvEnd()) { puts("单曲自然结束、结束锁定或重播回归失败。"); return 13; }
    if (ObsPvSession::IsEndState("PAUSE_MENU_SWITCH") || ObsPvSession::IsEndState(nullptr)) return 14;
    ObsPvSession session;
    session.OnState("PV POST PROCESS TASK", 424);
    session.OnFrame(true, 424, true, 0.0f);
    if (session.active) return 1;
    session.OnFrame(true, 424, true, 0.1f);
    if (!session.active) return 2;
    auto first = session.epoch;
    session.OnFrame(true, 424, true, 100.0f);
    session.OnState("PAUSE_MENU_SWITCH", 424);
    session.OnFrame(true, 424, false, 100.0f);
    if (!session.active || session.epoch != first) return 3;
    // 不返回 PVsel 的不同歌曲连续切换。
    session.OnSongLoaded();
    if (session.active) return 4;
    session.OnFrame(true, 824, true, 100.0f);
    if (session.active || session.prepared) return 5;
    session.OnState("PV POST PROCESS TASK", 824);
    session.OnFrame(true, 824, true, 0.0f);
    session.OnFrame(true, 824, true, 0.1f);
    if (!session.active || session.pvid != 824 || session.epoch == first) return 6;
    // 没有再次发出准备事件时，同曲加载必须等时钟归零再开始。
    session.OnFrame(true, 824, true, 100.0f);
    first = session.epoch;
    session.OnSongLoaded();
    session.OnFrame(true, 824, true, 100.1f);
    if (session.active) return 7;
    session.OnFrame(true, 824, true, 0.0f);
    session.OnFrame(true, 824, true, 0.1f);
    if (!session.active || session.epoch == first) return 8;
    // 不发歌曲加载或准备事件，仍能识别同曲播放中的时钟重置。
    session.OnFrame(true, 824, true, 100.0f);
    first = session.epoch;
    session.OnFrame(true, 824, true, 0.0f);
    session.OnFrame(true, 824, true, 0.1f);
    if (!session.active || session.epoch == first) return 9;
    session.OnState("PVsel", -1);
    session.OnFrame(false, -1, false, 0.0f);
    if (session.active || session.prepared) return 10;
    session.OnFrame(true, 424, true, 50.0f);
    if (session.active) return 11;
    puts("OBS 会话回归通过：连续切歌、同曲循环、旧时钟保护、暂停及退出；未运行游戏。");
    puts("OBS 快照回归通过：重复帧跳过编码，全部协议字段变化仍立即发布。");
    puts("单曲结束回归通过：现场 PV805 结果状态、600 帧结尾停钟、播放标记仍为真、重播与下一首；人工暂停继续录制。");
    puts("打歌回归通过：四策略、结果页PVID失效、旧局成绩冻结、终态队列、同曲重试和中途退出。");
    return 0;
}
