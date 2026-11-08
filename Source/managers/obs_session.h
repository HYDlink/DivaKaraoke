#pragma once
#include <cmath>
#include <cstring>
#include <managers/obs_attempt.h>

// 只观察现有游戏信号；不依赖新签名、音频增益或歌词时间线。
struct ObsPvSession {
    bool prepared = false;
    bool active = false;
    bool waitingForReset = false;
    int pvid = -1;
    float previousTime = -1.0f;
    unsigned long long epoch = 0;
    bool rhythm = false, resultSeen = false, finished = false, began = false, resultReadAttempted = false;
    bool armedAtStart = false;
    // 加载录像与真正播放分开；首次音频绑定不能被误判为重试。
    bool loadingHold = false, awaitingFirstSong = false, playbackStarted = false;
    int policy = 0, difficulty = -1, edition = -1, discardAction = 0;
    // 0为未确认终止原因，1为离曲，2为歌曲重载/重试；已冻结的成绩始终优先。
    int endReason = 0;
    ObsAttemptResult result;
    ObsDisposition disposition = ObsDisposition::Pending;

    // 本次尝试的结束决定只计算一次，结果页重试不能改写前一局的结算。
    void Finish(int reason = 0) {
        if (!rhythm || finished) return;
        endReason = reason;
        disposition = resultSeen ? EvaluateObsResult(result, policy) : policy == 4 ? ObsDisposition::Keep : ObsDisposition::Discard;
        active = prepared = false;
        finished = true;
    }

    // 自然结束进入结果画面，中途暂停不是结束，不能仅按 isPlaying 判断。
    static bool IsEndState(const char* state) {
        return state && (std::strcmp(state, "GameResultTask") == 0 ||
            std::strcmp(state, "PVsel") == 0 || std::strcmp(state, "PV_WATCH") == 0 ||
            std::strcmp(state, "PV_STAGE") == 0 || std::strcmp(state, "MAINMENU_SWITCH") == 0 ||
            std::strcmp(state, "MENU") == 0 || std::strcmp(state, "STARTUP") == 0);
    }

    // 已有准备事件每次建立新会话，加载/菜单状态只结束旧会话。
    void OnState(const char* state, int selectedPvid, bool rhythmMode = false) {
        if (!state) return;
        if (std::strcmp(state, "PV POST PROCESS TASK") == 0) {
            if (loadingHold && !playbackStarted && !finished && selectedPvid == pvid) {
                prepared = true;
                previousTime = -1.0f;
                return;
            }
            rhythm = rhythmMode;
            resultSeen = finished = began = resultReadAttempted = false;
            armedAtStart = false;
            result = {};
            loadingHold = awaitingFirstSong = playbackStarted = false;
            endReason = 0;
            disposition = ObsDisposition::Pending;
            prepared = true;
            active = false;
            waitingForReset = false;
            previousTime = -1.0f;
            pvid = selectedPvid;
            ++epoch;
        }
        else if (rhythm && std::strcmp(state, "GameResultTask") == 0 && !finished) {
            resultSeen = true;
        }
        else if (IsEndState(state)) {
            Finish(1);
            loadingHold = awaitingFirstSong = false;
            prepared = active = waitingForReset = false;
            previousTime = -1.0f;
        }
    }

    // 歌曲加载结束旧录像；没有准备事件时必须先看到新曲时钟归零再允许启动。
    void OnSongLoaded() {
        if (active || began || resultSeen || finished) ++epoch;
        resultSeen = finished = began = resultReadAttempted = false;
        armedAtStart = false;
        result = {};
        loadingHold = awaitingFirstSong = playbackStarted = false;
        endReason = 0;
        disposition = ObsDisposition::Pending;
        active = prepared = false;
        waitingForReset = true;
        previousTime = -1.0f;
    }

    // 暂停不分文件；曲目变更或播放时回到开头建立新会话，保持原来的递增启动时机。
    void OnFrame(bool viewer, int selectedPvid, bool playing, float now) {
        // 成绩停留阶段只等待离曲/重载，PVID清空或isPlaying残留不能结束或重开本局。
        if (rhythm && (resultSeen || finished)) return;
        if (loadingHold && (awaitingFirstSong || !viewer)) return;
        if (!viewer) {
            active = prepared = waitingForReset = false;
            previousTime = -1.0f;
            return;
        }
        if (!std::isfinite(now) || now < 0.0f) return;
        if (waitingForReset) {
            if (!playing || now > 1.0f) return;
            waitingForReset = false;
            prepared = true;
        }
        if (!prepared) return;
        if (pvid != selectedPvid || (active && playing && now <= 1.0f && previousTime > 2.0f)) {
            pvid = selectedPvid;
            active = false;
            ++epoch;
            previousTime = -1.0f;
        }
        if (playing && previousTime >= 0.0f && now > previousTime) {
            playbackStarted = true;
            loadingHold = false;
            active = began = true;
        }
        previousTime = now;
    }
};
