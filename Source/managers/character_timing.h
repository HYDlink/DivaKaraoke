#pragma once
#include <Windows.h>
#include <bcrypt.h>
#include <algorithm>
#include <climits>
#include <filesystem>
#include <fstream>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>
#pragma comment(lib, "bcrypt.lib")

// 一个正文跨度内部的整数分数推进段，时间使用歌曲绝对毫秒。
struct CharacterTimingStep {
    // 本段开始与结束，不含结束端点。
    long startMs = 0, endMs = 0;
    // 起止进度分子与公用分母。
    long from = 0, to = 0, denominator = 1;
    // v5保留自动、人工、长音、尾音与混合来源，旧协议为空。
    std::string evidence;
};

// 正文单字、词组或假名簇，几何缓存不属于磁盘合同。
struct CharacterTimingSpan {
    // UTF-16码元范围，不能拆开代理项对。
    size_t start = 0, length = 0;
    // 读音与显示粒度。
    std::string reading, granularity;
    // 单调推进的发音时间段。
    std::vector<CharacterTimingStep> steps;
    // 当前字体下相对正文起点的绘制范围，仅在几何失效时更新。
    mutable float left = 0, width = 0;
};

// 一段Ruby发音簇，与实际加载的Ruby文本强绑定。
struct CharacterRubyTiming {
    // 从零开始的Ruby跨度编号及其内部UTF-16范围。
    size_t span = 0, start = 0, length = 0;
    // 实验代理时间，不冒充已测量的发声起止。
    long startMs = 0, endMs = 0;
    // 相对Ruby词组起点的字形单元范围。
    mutable float left = 0, width = 0;
    // v5注音跨度独立保存来源，不统一冒充原始CTC。
    std::string evidence;
};

// Ruby词组在当前字号下的共享绘制位置。
struct CharacterRubyGeometry {
    // 相对正文的偏移、字号和词组宽度。
    float x = 0, y = 0, fontSize = 0, width = 0;
};

// 行级显示/身份之外独立的字级数据，默认保持旧整句渐变。
struct CharacterLineTiming {
    // 只有整行数据完整通过校验才启用。
    bool timed = false;
    // 只记录显示行尾约束，不将它视为已验证的音频终点。
    bool displayTail = false;
    // v3首个口型代理可先于行显示窗，仍按原始绝对时钟求值。
    bool mouthLead = false;
    // v4独立音频候选，保留与口型代理不同的证据类型。
    bool audioCtc = false;
    // 原版MiliKara完整结果转换，与既有A/B隔离。
    bool miliKara = false;
    // 正文和注音各自的时间数据。
    std::vector<CharacterTimingSpan> spans;
    std::vector<CharacterRubyTiming> rubies;
    // 随既有行几何缓存更新的Ruby词组几何。
    mutable std::vector<CharacterRubyGeometry> rubyGeometry;
};

// 来源参数仅接受v5公开的五种类别，未知标签必须拒绝。
inline bool IsMiliKaraEvidence(const std::string& evidence) {
    return evidence == "milikara_ctc" || evidence == "milikara_manual" || evidence == "milikara_held"
        || evidence == "milikara_tail" || evidence == "milikara_mixed";
}

// 严格读取非负整数，拒绝溢出、符号和尾随字符。
inline long ParseCharacterTimingInteger(const std::string& text) {
    if (text.empty() || text.size() > 10 || text.find_first_not_of("0123456789") != std::string::npos)
        throw std::runtime_error("逐字时间整数无效");
    size_t consumed = 0;
    const long long value = std::stoll(text, &consumed);
    if (consumed != text.size() || value > INT_MAX) throw std::runtime_error("逐字时间整数越界");
    return (long)value;
}

// 在分列后恢复有限转义，不接受不完整或未知转义。
inline std::string UnescapeCharacterTimingText(const std::string& text) {
    std::string output;
    for (size_t i = 0; i < text.size(); ++i) {
        if (text[i] != '\\') { output += text[i]; continue; }
        if (++i == text.size()) throw std::runtime_error("逐字文本转义缺失");
        if (text[i] == '\\') output += '\\';
        else if (text[i] == 't') output += '\t';
        else if (text[i] == 'r') output += '\r';
        else if (text[i] == 'n') output += '\n';
        else throw std::runtime_error("逐字文本转义未知");
    }
    return output;
}

// 用严格UTF-8转换取得UTF-16范围，非法文本不允许进入几何层。
inline std::wstring CharacterTimingWide(const std::string& text) {
    if (text.empty()) return {};
    const int count = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, text.data(), (int)text.size(), nullptr, 0);
    if (!count) throw std::runtime_error("逐字文本不是有效UTF-8");
    std::wstring result(count, L'\0');
    MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, text.data(), (int)text.size(), result.data(), count);
    return result;
}

// 判断UTF-16边界，拒绝把代理项对截成两个字符。
inline bool IsCharacterTimingBoundary(const std::wstring& text, size_t position) {
    return position <= text.size() && !(position > 0 && position < text.size()
        && text[position] >= 0xDC00 && text[position] <= 0xDFFF && text[position - 1] >= 0xD800 && text[position - 1] <= 0xDBFF);
}

// 只允许明确无声标点和空白不参与正文计时，其余字符必须被跨度覆盖。
inline bool IsCharacterTimingDecoration(wchar_t ch) {
    return ch == L' ' || ch == L'\t' || ch == L'\n' || ch == L'\r' || ch == 0x3000
        || std::wstring(L"、。！？!?…‥・･「」『』（）()［］[]\"“”‘’,.，：:;；〜～―♪♫♬♡♥☆★").find(ch) != std::wstring::npos;
}

// 计算实际SRT/Ruby文件SHA-256，使用系统CNG且仅在加载阶段执行。
inline std::string CharacterTimingFileHash(const std::filesystem::path& path) {
    std::ifstream input(path, std::ios::binary);
    if (!input) return {};
    BCRYPT_ALG_HANDLE algorithm = nullptr;
    BCRYPT_HASH_HANDLE hash = nullptr;
    if (BCryptOpenAlgorithmProvider(&algorithm, BCRYPT_SHA256_ALGORITHM, nullptr, 0) < 0) return {};
    std::vector<unsigned char> object;
    unsigned char digest[32] = {};
    DWORD objectSize = 0, returned = 0;
    bool ok = BCryptGetProperty(algorithm, BCRYPT_OBJECT_LENGTH, (PUCHAR)&objectSize, sizeof(objectSize), &returned, 0) >= 0;
    if (ok) { object.resize(objectSize); ok = BCryptCreateHash(algorithm, &hash, object.data(), objectSize, nullptr, 0, 0) >= 0; }
    char buffer[16384];
    while (ok && input) {
        input.read(buffer, sizeof(buffer));
        if (input.gcount()) ok = BCryptHashData(hash, (PUCHAR)buffer, (ULONG)input.gcount(), 0) >= 0;
    }
    ok = ok && input.eof() && BCryptFinishHash(hash, digest, sizeof(digest), 0) >= 0;
    if (hash) BCryptDestroyHash(hash);
    BCryptCloseAlgorithmProvider(algorithm, 0);
    if (!ok) return {};
    std::string result;
    const char* hex = "0123456789abcdef";
    for (auto value : digest) { result += hex[value >> 4]; result += hex[value & 15]; }
    return result;
}

// 校验整份时间旁路后一次性提交，不修改行级正文、歌手身份或Ruby内容。
template<class Line>
bool ReadCharacterTiming(std::istream& input, int pvId, std::vector<Line>& lines,
    const std::string& srtHash, const std::string& rubyHash) {
    std::vector<CharacterLineTiming> parsed(lines.size());
    size_t current = 0, records = 0, bytes = 0;
    bool metadata = false, allowDisplayTail = false, allowMouthLead = false, allowAudioCtc = false, allowMiliKara = false;
    std::string record;
    try {
        while (std::getline(input, record)) {
            bytes += record.size();
            if (++records > 200000 || bytes > 8 * 1024 * 1024 || record.size() > 65536) return false;
            if (!record.empty() && record.back() == '\r') record.pop_back();
            if (record.empty()) continue;
            std::vector<std::string> fields;
            size_t begin = 0;
            for (;;) {
                const size_t tab = record.find('\t', begin);
                fields.push_back(record.substr(begin, tab == std::string::npos ? tab : tab - begin));
                if (tab == std::string::npos) break;
                begin = tab + 1;
            }
            if (!metadata) {
                if (fields.size() != 8 || fields[0] != "META" || (fields[1] != "1" && fields[1] != "2" && fields[1] != "3" && fields[1] != "4" && fields[1] != "5") || fields[4] != "ms" || fields[5] != "utf16"
                    || ParseCharacterTimingInteger(fields[2]) != pvId || ParseCharacterTimingInteger(fields[3]) != lines.size()
                    || srtHash.size() != 64 || rubyHash.size() != 64 || fields[6] != srtHash || fields[7] != rubyHash) return false;
                metadata = true;
                allowDisplayTail = fields[1] != "1";
                allowMouthLead = fields[1] == "3";
                allowAudioCtc = fields[1] == "4";
                allowMiliKara = fields[1] == "5";
                continue;
            }
            if (fields.size() < 2) return false;
            const size_t number = ParseCharacterTimingInteger(fields[1]);
            if (fields[0] == "LINE") {
                if (fields.size() != 6 || number != current + 1 || number > lines.size()) return false;
                const auto& line = lines[current];
                if (ParseCharacterTimingInteger(fields[2]) != line.startMs || ParseCharacterTimingInteger(fields[3]) != line.endMs
                    || UnescapeCharacterTimingText(fields[5]) != line.text || (fields[4] != "timed" && fields[4] != "fallback")) return false;
                parsed[current++].timed = fields[4] == "timed";
                parsed[current - 1].miliKara = allowMiliKara;
                continue;
            }
            if (!current || number != current || !parsed[current - 1].timed) return false;
            auto& timing = parsed[current - 1];
            const auto& line = lines[current - 1];
            if (fields[0] == "SPAN") {
                if (fields.size() != 7 || ParseCharacterTimingInteger(fields[2]) != timing.spans.size() + 1 || timing.spans.size() >= 4096) return false;
                CharacterTimingSpan span;
                span.start = ParseCharacterTimingInteger(fields[3]); span.length = ParseCharacterTimingInteger(fields[4]);
                span.reading = UnescapeCharacterTimingText(fields[5]); span.granularity = fields[6];
                const auto text = CharacterTimingWide(line.text);
                if (!span.length || span.start > text.size() || span.length > text.size() - span.start || span.reading.empty()
                    || !IsCharacterTimingBoundary(text, span.start) || !IsCharacterTimingBoundary(text, span.start + span.length)
                    || (span.granularity != "character" && span.granularity != "group" && span.granularity != "cluster")) return false;
                CharacterTimingWide(span.reading);
                if (!timing.spans.empty() && span.start < timing.spans.back().start + timing.spans.back().length) return false;
                timing.spans.push_back(span);
            } else if (fields[0] == "STEP") {
                if (fields.size() != 10 || timing.spans.empty() || ParseCharacterTimingInteger(fields[2]) != timing.spans.size()
                    || (allowMiliKara ? !IsMiliKaraEvidence(fields[9]) : allowAudioCtc ? fields[9] != "audio_ctc" : (fields[9] != "mouth_proxy" && !(allowDisplayTail && fields[9] == "display_end_proxy")
                        && !(allowMouthLead && fields[9] == "mouth_lead_proxy")))) return false;
                timing.audioCtc |= allowAudioCtc;
                timing.displayTail |= fields[9] == "display_end_proxy";
                auto& steps = timing.spans.back().steps;
                if (ParseCharacterTimingInteger(fields[3]) != steps.size() + 1 || steps.size() >= 4096) return false;
                CharacterTimingStep step{ ParseCharacterTimingInteger(fields[4]), ParseCharacterTimingInteger(fields[5]),
                    ParseCharacterTimingInteger(fields[6]), ParseCharacterTimingInteger(fields[7]), ParseCharacterTimingInteger(fields[8]) };
                if (allowMiliKara) step.evidence = fields[9];
                const bool lead = fields[9] == "mouth_lead_proxy";
                if (lead && (timing.spans.size() != 1 || !steps.empty() || step.startMs >= line.startMs
                    || step.startMs < (std::max)(0L, line.startMs - 1000) || step.endMs <= line.startMs)) return false;
                timing.mouthLead |= lead;
                if (step.endMs <= step.startMs || (!lead && step.startMs < ((allowAudioCtc || allowMiliKara) ? (std::max)(0L, line.startMs - 1000) : line.startMs))
                    || (long long)step.endMs > (long long)line.endMs + ((allowAudioCtc || allowMiliKara) ? 1000 : 0) || !step.denominator
                    || step.from >= step.to || step.to > step.denominator || (!steps.empty()
                    && (step.startMs < steps.back().endMs || step.from != steps.back().to || step.denominator != steps.back().denominator))
                    || (steps.empty() && step.from != 0)) return false;
                steps.push_back(step);
            } else if (fields[0] == "RUBY") {
                if (fields.size() != 8 || (allowMiliKara ? !IsMiliKaraEvidence(fields[7]) : allowAudioCtc ? fields[7] != "audio_ctc" : (fields[7] != "mouth_proxy" && !(allowDisplayTail && fields[7] == "display_end_proxy")
                    && !(allowMouthLead && fields[7] == "mouth_lead_proxy")))
                    || timing.rubies.size() >= 16384) return false;
                timing.displayTail |= fields[7] == "display_end_proxy";
                const size_t id = ParseCharacterTimingInteger(fields[2]);
                if (!id || id > line.rubySpans.size()) return false;
                CharacterRubyTiming ruby{ id - 1, (size_t)ParseCharacterTimingInteger(fields[3]), (size_t)ParseCharacterTimingInteger(fields[4]),
                    ParseCharacterTimingInteger(fields[5]), ParseCharacterTimingInteger(fields[6]) };
                if (allowMiliKara) ruby.evidence = fields[7];
                const auto text = CharacterTimingWide(line.rubySpans[ruby.span].ruby);
                const bool lead = fields[7] == "mouth_lead_proxy";
                if (lead && (!timing.rubies.empty() || ruby.start != 0 || ruby.startMs >= line.startMs
                    || ruby.startMs < (std::max)(0L, line.startMs - 1000) || ruby.endMs <= line.startMs || !timing.mouthLead)) return false;
                if (!ruby.length || ruby.start > text.size() || ruby.length > text.size() - ruby.start
                    || !IsCharacterTimingBoundary(text, ruby.start) || !IsCharacterTimingBoundary(text, ruby.start + ruby.length)
                    || ruby.endMs <= ruby.startMs || (!lead && ruby.startMs < ((allowAudioCtc || allowMiliKara) ? (std::max)(0L, line.startMs - 1000) : line.startMs))
                    || (long long)ruby.endMs > (long long)line.endMs + ((allowAudioCtc || allowMiliKara) ? 1000 : 0)) return false;
                timing.rubies.push_back(ruby);
            } else return false;
        }
        if (!metadata || current != lines.size() || !input.eof()) return false;
        for (size_t i = 0; i < lines.size(); ++i) {
            auto& timing = parsed[i];
            if (!timing.timed) continue;
            if (timing.spans.empty()) return false;
            const auto text = CharacterTimingWide(lines[i].text);
            std::vector<bool> covered(text.size(), false);
            long previousEnd = (timing.mouthLead || timing.audioCtc || timing.miliKara) ? (std::max)(0L, lines[i].startMs - 1000) : lines[i].startMs;
            for (const auto& span : timing.spans) {
                if (span.steps.empty() || span.steps.back().to != span.steps.back().denominator || span.steps.front().startMs < previousEnd) return false;
                previousEnd = span.steps.back().endMs;
                for (size_t c = span.start; c < span.start + span.length; ++c) covered[c] = true;
            }
            for (size_t c = 0; c < text.size(); ++c) if (!covered[c] && !IsCharacterTimingDecoration(text[c])) return false;
            for (size_t group = 0; group < lines[i].rubySpans.size(); ++group) {
                size_t cursor = 0;
                long end = (timing.mouthLead || timing.audioCtc || timing.miliKara) ? (std::max)(0L, lines[i].startMs - 1000) : lines[i].startMs;
                for (const auto& ruby : timing.rubies) if (ruby.span == group) {
                    if (ruby.start != cursor || ruby.startMs < end) return false;
                    cursor += ruby.length; end = ruby.endMs;
                }
                if (cursor != CharacterTimingWide(lines[i].rubySpans[group].ruby).size()) return false;
            }
        }
    } catch (const std::exception&) { return false; }
    for (size_t i = 0; i < lines.size(); ++i) lines[i].characterTiming = std::move(parsed[i]);
    return true;
}

// 从绝对时钟直接计算单段进度，支持暂停、倒放和跳转。
inline float CharacterTimingFraction(long time, long start, long end) {
    return (std::max)(0.0f, (std::min)(1.0f, (float)(((double)time - start) / ((double)end - start))));
}

// 段间空白保持前一进度，一个字的多个音节可按不同速度连续推进。
inline float EvaluateCharacterTimingSpan(const CharacterTimingSpan& span, long time) {
    const auto iterator = std::upper_bound(span.steps.begin(), span.steps.end(), time,
        [](long value, const CharacterTimingStep& step) { return value < step.startMs; });
    if (iterator == span.steps.begin()) return 0;
    const auto& step = *std::prev(iterator);
    return ((float)step.from + (float)(step.to - step.from) * CharacterTimingFraction(time, step.startMs, step.endMs)) / step.denominator;
}
