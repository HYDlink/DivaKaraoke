#pragma once
#include <managers/character_timing.h>
#include <cmath>
#include <map>

// 显示约束独立于原始音频证据；切换、暂停或跳转均从绝对时间求值。
struct CharacterDisplayTiming {
    CharacterLineTiming timing;
    long startMs = 0, endMs = 0, maximumShiftMs = 0;
    size_t shortBody = 0, shortRuby = 0;
    bool ready = false, adjusted = false, capacityLimited = false;
};

// 返回实际用于绘制的时间副本，原音频/口型时间始终保留供审计。
template<class Line>
inline const CharacterLineTiming& DisplayedCharacterTiming(const Line& line) {
    return line.displayTiming.ready ? line.displayTiming.timing : line.characterTiming;
}

// 把共享时间节点投影到有序区间；每条运动边保留最短可见时长，不均分整行。
inline std::vector<long> ProjectCharacterDisplayNodes(const std::vector<long>& times,
    const std::vector<long>& offsets, long lower, long upper) {
    struct Pool { size_t first, last; double sum, weight; };
    std::vector<Pool> pools;
    const long ceiling = upper - offsets.back();
    for (size_t i = 0; i < times.size(); ++i) {
        const double desired = (std::max)((double)lower, (std::min)((double)ceiling, (double)times[i] - offsets[i]));
        pools.push_back({i, i, desired, 1});
        while (pools.size() > 1) {
            auto& a = pools[pools.size() - 2]; const auto& b = pools.back();
            if (a.sum / a.weight <= b.sum / b.weight) break;
            a.last = b.last; a.sum += b.sum; a.weight += b.weight; pools.pop_back();
        }
    }
    std::vector<long> result(times.size());
    for (const auto& pool : pools) for (size_t i = pool.first; i <= pool.last; ++i)
        result[i] = (long)std::llround(pool.sum / pool.weight) + offsets[i];
    return result;
}

// 对完整B曲库统一限速及消除相邻行交叠；合格行直接保持原始时刻，A不进入此规则。
template<class Line>
inline void BuildCharacterDisplayTiming(std::vector<Line>& lines) {
    bool audio = false;
    for (auto& line : lines) { line.displayTiming = {}; audio |= line.characterTiming.audioCtc || line.characterTiming.miliKara; }
    if (!audio) return;
    std::vector<long> starts, ends;
    for (auto& line : lines) {
        auto& display = line.displayTiming;
        display.ready = true; display.timing = line.characterTiming;
        long begin = line.startMs, end = line.endMs;
        if (line.characterTiming.timed) {
            begin = line.characterTiming.spans.front().steps.front().startMs;
            end = line.characterTiming.spans.back().steps.back().endMs;
            for (const auto& ruby : line.characterTiming.rubies) {
                begin = (std::min)(begin, ruby.startMs); end = (std::max)(end, ruby.endMs);
            }
        }
        starts.push_back(begin); ends.push_back(end);
    }
    auto lower = starts, upper = ends;
    for (size_t i = 1; i < lines.size(); ++i) if (ends[i - 1] > starts[i]) {
        // 争抢前后句的片段以既有SRT换行点分界，正文显示和歌手边界不改。
        upper[i - 1] = lines[i].startMs; lower[i] = lines[i].startMs;
    }
    for (size_t row = 0; row < lines.size(); ++row) {
        auto& line = lines[row]; auto& display = line.displayTiming;
        display.startMs = lower[row]; display.endMs = upper[row];
        if (lower[row] >= upper[row]) {
            display.startMs = lower[row] = line.startMs;
            display.endMs = upper[row] = (std::max)(line.startMs + 1, line.endMs);
        }
        display.adjusted = lower[row] != starts[row] || upper[row] != ends[row];
        if (!display.timing.timed) continue;
        struct Motion { long begin, end, minimum, baselineMinimum; };
        std::vector<Motion> motions;
        for (const auto& span : display.timing.spans) for (const auto& step : span.steps) {
            long minimum = (std::max)(1L, (long)std::ceil(80.0 * span.length * (step.to - step.from) / step.denominator));
            const long baselineMinimum = minimum;
            // 原本持续较久的起音/收音若被换行窗截断，不能压成仅80毫秒的一闪。
            // 只保护被截断的长运动，不放慢原始短促音；无容量仍走明确整句回退。
            if (!display.timing.miliKara && step.endMs - step.startMs >= 240 && (step.startMs < lower[row] || step.endMs > upper[row]))
                minimum = (std::max)(minimum, 160L);
            display.shortBody += step.endMs - step.startMs < minimum;
            motions.push_back({step.startMs, step.endMs, minimum, baselineMinimum});
        }
        for (const auto& ruby : display.timing.rubies) {
            // 注音也要可见；UTF-16簇长度仅为显示速度约束，不推断新发音。
            long minimum = (long)(80 * ruby.length);
            const long baselineMinimum = minimum;
            if (!display.timing.miliKara && ruby.endMs - ruby.startMs >= 240 && (ruby.startMs < lower[row] || ruby.endMs > upper[row]))
                minimum = (std::max)(minimum, 160L);
            display.shortRuby += ruby.endMs - ruby.startMs < minimum;
            motions.push_back({ruby.startMs, ruby.endMs, minimum, baselineMinimum});
        }
        if (!display.adjusted && !display.shortBody && !display.shortRuby && !display.capacityLimited) continue;
        display.adjusted = true;
        std::vector<long> times;
        for (const auto& motion : motions) { times.push_back(motion.begin); times.push_back(motion.end); }
        std::sort(times.begin(), times.end()); times.erase(std::unique(times.begin(), times.end()), times.end());
        std::map<long, size_t> index;
        for (size_t i = 0; i < times.size(); ++i) index[times[i]] = i;
        std::vector<std::vector<std::pair<size_t, long>>> incoming(times.size());
        for (const auto& motion : motions) incoming[index[motion.end]].push_back({index[motion.begin], motion.minimum});
        std::vector<long> offsets(times.size(), 0);
        for (size_t i = 0; i < times.size(); ++i) {
            if (i) offsets[i] = offsets[i - 1];
            for (const auto& edge : incoming[i]) offsets[i] = (std::max)(offsets[i], offsets[edge.first] + edge.second);
        }
        // 新增长音防压缩保护若没有容量，按原80毫秒规则重算；不能因本轮修整额外丢失逐字行。
        if (offsets.back() > upper[row] - lower[row]) {
            for (auto& edges : incoming) edges.clear();
            for (const auto& motion : motions) incoming[index[motion.end]].push_back({index[motion.begin], motion.baselineMinimum});
            std::fill(offsets.begin(), offsets.end(), 0);
            for (size_t i = 0; i < times.size(); ++i) {
                if (i) offsets[i] = offsets[i - 1];
                for (const auto& edge : incoming[i]) offsets[i] = (std::max)(offsets[i], offsets[edge.first] + edge.second);
            }
        }
        if (offsets.back() > upper[row] - lower[row]) {
            // 可用显示窗不足时明确降为连续整句显示，不能伪称满足逐字最短时长。
            display.capacityLimited = true; display.timing = {}; continue;
        }
        const auto projected = ProjectCharacterDisplayNodes(times, offsets, lower[row], upper[row]);
        for (size_t i = 0; i < times.size(); ++i)
            display.maximumShiftMs = (std::max)(display.maximumShiftMs, (long)std::llabs((long long)projected[i] - times[i]));
        for (auto& span : display.timing.spans) for (auto& step : span.steps) {
            step.startMs = projected[index[step.startMs]]; step.endMs = projected[index[step.endMs]];
        }
        for (auto& ruby : display.timing.rubies) {
            ruby.startMs = projected[index[ruby.startMs]]; ruby.endMs = projected[index[ruby.endMs]];
        }
    }
}
