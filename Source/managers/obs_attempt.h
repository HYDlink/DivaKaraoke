#pragma once
#include <cstdint>

// 每次游玩独立保存结算；评级0为FAILED、1为未到通关线（NOT CLEAR），2至5为通关后的游戏评级。
struct ObsAttemptResult {
    bool valid = false;
    int grade = -1;
    int cool = 0, fine = 0, safe = 0, sad = 0, worst = 0;
    int score = -1, maxCombo = 0;
    // 达成率与通关线均为百分比×100，仅用于核对评级，不进入管道协议。
    int percent = -1, border = -1;
};

// 0待定、1保留、2弃片、3待检查；除策略4全部保留外，失败和中途离曲均不保留。
enum class ObsDisposition { Pending, Keep, Discard, Review };

// 策略编号保持旧配置含义：0打完整首、1通关、2FC、3F0；4为后加的全部保留。
// 对已冻结的结算快照作确定性筛选，未知数据优先保留供人工检查。
inline ObsDisposition EvaluateObsResult(const ObsAttemptResult& r, int policy) {
    if (!r.valid || r.grade < 0 || r.grade > 5 || r.score < 0 ||
        r.cool < 0 || r.fine < 0 || r.safe < 0 || r.sad < 0 || r.worst < 0)
        return ObsDisposition::Review;
    if (r.grade == 0) return policy == 4 ? ObsDisposition::Keep : ObsDisposition::Discard;
    const bool perfect = r.grade == 5 && r.safe == 0 && r.sad == 0 && r.worst == 0 && r.cool + r.fine > 0;
    if (r.grade == 5 && !perfect) return ObsDisposition::Review;
    if (policy == 0 || policy == 4) return ObsDisposition::Keep;
    if (policy == 1) return r.grade >= 2 ? ObsDisposition::Keep : ObsDisposition::Discard;
    if (policy == 2) return perfect ? ObsDisposition::Keep : ObsDisposition::Discard;
    if (policy == 3) return perfect && r.fine == 0 ? ObsDisposition::Keep : ObsDisposition::Discard;
    return ObsDisposition::Review;
}

// PV 录像保留策略：0=全部保留(含中途退出/切歌)，1=仅手动退出视为弃片(切歌保留)，2=仅播完整首保留(任何中断视为弃片)。
inline ObsDisposition EvaluateObsPvResult(int policy, bool completed, int endReason, bool playbackStarted) {
    if (policy < 0 || policy > 2) return ObsDisposition::Review;
    if (!playbackStarted) {
        return (policy == 1 && endReason == 1) || (policy == 2 && (endReason == 1 || endReason == 2))
            ? ObsDisposition::Discard : ObsDisposition::Review;
    }
    if (policy == 0 || completed) return ObsDisposition::Keep;
    if (policy == 1) return endReason == 1 ? ObsDisposition::Discard : ObsDisposition::Keep;
    return ObsDisposition::Discard;
}
