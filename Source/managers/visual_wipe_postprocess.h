#pragma once
#include <managers/character_timing.h>
#include <cmath>

// 局部视觉补丁保存实际像素位置及原时间映射，绝不修改原始或既有显示时间。
struct VisualWipePatch {
    long begin = 0, end = 0;
    size_t span = 0, boundary = 0;
    int stage = 0;
    double a = 0, b = 0, c = 0, d = 0;
    double maximumExtraShiftMs = 0, velocityRatio = 0;
    std::vector<double> originalTimes, originalPositions;
};

// 每项候选保留接受/拒绝原因，生成器和设置开关都不需要逐曲人工操作。
struct VisualWipeDecision {
    size_t span = 0, boundary = 0;
    long begin = 0, end = 0;
    double ratio = 0, extraShift = 0;
    int acceptedStage = 0;
    std::string reason;
};

// 只在字体和行几何准备阶段建立；帧内只二分查段，不分配内存。
struct VisualWipeCache {
    std::vector<VisualWipePatch> patches;
    std::vector<VisualWipeDecision> decisions;
};

// 按局部归一化时间计算实际几何位置。
inline double VisualWipePosition(const VisualWipePatch& patch, double time) {
    const double u = (time-patch.begin)/(patch.end-patch.begin);
    return ((patch.a*u+patch.b)*u+patch.c)*u+patch.d;
}

// 在原运动中反查同一几何位置经过的时刻，正文和Ruby共用此虚拟时间。
inline double VisualWipeInverse(const VisualWipePatch& patch, double position) {
    auto found = std::upper_bound(patch.originalPositions.begin(), patch.originalPositions.end(), position);
    size_t index = found == patch.originalPositions.begin() ? 0 : (size_t)(found-patch.originalPositions.begin()-1);
    index = (std::min)(index, patch.originalPositions.size()-2);
    const double fraction = (position-patch.originalPositions[index])/(patch.originalPositions[index+1]-patch.originalPositions[index]);
    return patch.originalTimes[index]+fraction*(patch.originalTimes[index+1]-patch.originalTimes[index]);
}

// 反算某个原经过锚点在新曲线中的实际经过时刻，用于独立起音/Ruby预算检查。
inline double VisualWipeCrossing(const VisualWipePatch& patch, double originalTime) {
    if (originalTime<=patch.begin || originalTime>=patch.end) return originalTime;
    auto found=std::upper_bound(patch.originalTimes.begin(),patch.originalTimes.end(),originalTime);
    const size_t i=(size_t)(found-patch.originalTimes.begin()-1);
    const double fraction=(originalTime-patch.originalTimes[i])/(patch.originalTimes[i+1]-patch.originalTimes[i]);
    const double position=patch.originalPositions[i]+fraction*(patch.originalPositions[i+1]-patch.originalPositions[i]);
    double left=patch.begin,right=patch.end;
    for(int n=0;n<48;++n) {const double middle=(left+right)*.5;if(VisualWipePosition(patch,middle)<position)left=middle;else right=middle;}
    return (left+right)*.5;
}

// 对一个时间应用至多一个局部补丁，阶段0严格返回旧显示，支持暂停、倒放及跳转。
inline double VisualWipeTime(const VisualWipeCache& cache, double time, int stage) {
    if (!stage || cache.patches.empty()) return time;
    const auto found = std::upper_bound(cache.patches.begin(), cache.patches.end(), time,
        [](double value, const VisualWipePatch& patch) { return value < patch.begin; });
    if (found == cache.patches.begin()) return time;
    const auto& patch = *std::prev(found);
    if (patch.stage > stage || time <= patch.begin || time >= patch.end) return time;
    return VisualWipeInverse(patch, VisualWipePosition(patch,time));
}

// 用double虚拟时间连续求值；旧路径仍调用原方法，确保开关关闭时像素不变。
inline float EvaluateVisualWipeSpan(const CharacterTimingSpan& span, double time) {
    const auto found = std::upper_bound(span.steps.begin(), span.steps.end(), time,
        [](double value, const CharacterTimingStep& step) { return value < step.startMs; });
    if (found == span.steps.begin()) return 0;
    const auto& step = *std::prev(found);
    const double fraction = (std::max)(0.0,(std::min)(1.0,(time-step.startMs)/(step.endMs-step.startMs)));
    return (float)((step.from+(step.to-step.from)*fraction)/step.denominator);
}

// 只把小拗音附在前假名，促音保留；数量不能对应原音拍时不猜边界。
inline std::vector<std::wstring> VisualWipeReadingUnits(const std::string& text) {
    std::vector<std::wstring> units;
    for (wchar_t ch : CharacterTimingWide(text)) {
        if (std::wstring(L"ぁぃぅぇぉゃゅょゎァィゥェォャュョヮ").find(ch) != std::wstring::npos && !units.empty()) units.back() += ch;
        else units.emplace_back(1,ch);
    }
    return units;
}

// 返回日语假名的元音类别，只用于重复元音弱界证据，不推断新发音。
inline int VisualWipeVowel(wchar_t ch) {
    const std::wstring vowels[] = {L"あかがさざただなはばぱまやらわぁゃアカガサザタダナハバパマヤラワァャ",L"いきぎしじちぢにひびぴみりぃイキギシジチヂニヒビピミリィ",L"うくぐすずつづぬふぶぷむゆるぅゅウクグスズツヅヌフブプムユルゥュ",L"えけげせぜてでねへべぺめれぇエケゲセゼテデネヘベペメレェ",L"おこごそぞとどのほぼぽもよろをぉょオコゴソゾトドノホボポモヨロヲォョ"};
    for (int i=0;i<5;++i) if (vowels[i].find(ch)!=std::wstring::npos) return i;
    return -1;
}

// 需要促音或同元音纯元音连读证据；普通同元音辅音起音并不属于弱边界。
inline bool VisualWipeWeakBoundary(const std::vector<std::wstring>& units, size_t boundary) {
    if (!boundary || boundary>=units.size()) return false;
    const auto& previous=units[boundary-1]; const auto& next=units[boundary];
    if (previous==L"っ" || previous==L"ッ" || next==L"っ" || next==L"ッ") return true;
    return next.size()==1 && std::wstring(L"あいうえおをアイウエオヲー").find(next[0])!=std::wstring::npos
        && (next[0]==L'ー' || (VisualWipeVowel(previous.back())>=0 && VisualWipeVowel(previous.back())==VisualWipeVowel(next[0])));
}

// 解析检查三次位置曲线导数极值，以及原经过位置在新曲线上的最大新增时间偏移。
inline bool ValidateVisualWipePatch(VisualWipePatch& patch, double maximumVelocity) {
    const double duration=patch.end-patch.begin;
    if (duration<=0 || patch.originalPositions.size()<2) return false;
    const auto velocity=[&](double u) { return (3*patch.a*u*u+2*patch.b*u+patch.c)/duration; };
    double minimum=(std::min)(velocity(0),velocity(1)), maximum=(std::max)(velocity(0),velocity(1));
    if (std::abs(patch.a)>1e-12) {
        const double u=-patch.b/(3*patch.a);
        if (u>0 && u<1) { minimum=(std::min)(minimum,velocity(u));maximum=(std::max)(maximum,velocity(u)); }
    }
    if (minimum<-1e-8 || maximum>maximumVelocity+1e-8) return false;
    // 虚拟时间偏移在每个原线性段中也是三次式；用导数二次根加端点完整解析枚举。
    patch.maximumExtraShiftMs=0;
    for (size_t i=0;i+1<patch.originalTimes.size();++i) {
        const auto invert=[&](double position) {
            double a=0,b=1;
            for (int n=0;n<48;++n) { const double m=(a+b)*.5; if (VisualWipePosition(patch,patch.begin+m*duration)<position) a=m; else b=m; }
            return (a+b)*.5;
        };
        const double lo=invert(patch.originalPositions[i]),hi=invert(patch.originalPositions[i+1]);
        const double slope=(patch.originalTimes[i+1]-patch.originalTimes[i])/(patch.originalPositions[i+1]-patch.originalPositions[i]);
        std::vector<double> candidates{lo,hi};
        const double a=3*patch.a*slope,b=2*patch.b*slope,c=patch.c*slope-duration;
        if (std::abs(a)<1e-10) { if (std::abs(b)>1e-10) candidates.push_back(-c/b); }
        else { const double discriminant=b*b-4*a*c; if (discriminant>=0) { candidates.push_back((-b+std::sqrt(discriminant))/(2*a));candidates.push_back((-b-std::sqrt(discriminant))/(2*a)); } }
        for (double u:candidates) if (u>=lo-1e-9 && u<=hi+1e-9) {
            const double time=patch.begin+u*duration;
            patch.maximumExtraShiftMs=(std::max)(patch.maximumExtraShiftMs,std::abs(VisualWipeInverse(patch,VisualWipePosition(patch,time))-time));
        }
    }
    return patch.maximumExtraShiftMs<=80.0+1e-6;
}

// 在已测量的实际正文/Ruby几何上选弱界，逐项预算失败即保持旧效果。
template<class Line>
inline void PrepareVisualWipePostprocess(const Line& line, float fontSize) {
    auto& cache=line.visualWipe; cache={};
    const auto& timing=DisplayedCharacterTiming(line);
    // 用户要求本轮脱离MiliKara，在自有A/B基础继续；v5及其所有人工锁定完整保持。
    if (!timing.timed || timing.miliKara || fontSize<=0) return;
    for (size_t s=0;s<timing.spans.size();++s) {
        const auto& span=timing.spans[s];
        if (span.steps.size()<2 || span.width<=0) continue;
        const auto units=VisualWipeReadingUnits(span.reading);
        if (units.size()!=(size_t)span.steps.front().denominator) continue;
        for (size_t j=1;j<span.steps.size();++j) {
            const auto& left=span.steps[j-1];const auto& right=span.steps[j];
            if (!VisualWipeWeakBoundary(units,right.from)) continue;
            const double v0=span.width*(left.to-left.from)/left.denominator/(left.endMs-left.startMs);
            const double v1=span.width*(right.to-right.from)/right.denominator/(right.endMs-right.startMs);
            const double ratio=(std::max)(v0,v1)/(std::min)(v0,v1);
            VisualWipeDecision decision{s,j,left.endMs,right.startMs,ratio,0,0,u8"正常速度：保持"};
            if (ratio<=3.0 || (std::max)(v0,v1)/fontSize<.001) { cache.decisions.push_back(decision);continue; }
            if ((!left.evidence.empty() && left.evidence!="milikara_ctc") || (!right.evidence.empty() && right.evidence!="milikara_ctc")) {
                decision.reason=u8"人工/长音/尾音/混合来源保护";cache.decisions.push_back(decision);continue;
            }
            if (right.startMs!=left.endMs) { decision.reason=u8"间隙保持：首版不跨任何未证明休止";cache.decisions.push_back(decision);continue; }
            VisualWipePatch patch;patch.span=s;patch.boundary=j;patch.velocityRatio=ratio;
            bool allWeak=span.steps.size()<=4;
            for (size_t k=1;k<span.steps.size();++k) allWeak &= VisualWipeWeakBoundary(units,span.steps[k].from)
                && span.steps[k].startMs==span.steps[k-1].endMs;
            // P1仅在整体弱组且组外休止充分时合为一段，避免把速度突变移到邻词。
            if (allWeak && (s==0 || span.steps.front().startMs-timing.spans[s-1].steps.back().endMs>=180)
                && (s+1==timing.spans.size() || timing.spans[s+1].steps.front().startMs-span.steps.back().endMs>=180)) {
                patch.stage=1;patch.begin=span.steps.front().startMs;patch.end=span.steps.back().endMs;
                patch.d=span.left;patch.c=span.width;
                patch.originalTimes.push_back(patch.begin);patch.originalPositions.push_back(span.left);
                for (const auto& step:span.steps) { patch.originalTimes.push_back(step.endMs);patch.originalPositions.push_back(span.left+span.width*step.to/step.denominator); }
                if (!ValidateVisualWipePatch(patch,(std::max)(v0,v1))) patch={};
            }
            if (!patch.stage) {
                const long half=(std::min)(40L,(std::min)(left.endMs-left.startMs,right.endMs-right.startMs)/2);
                if (half<20) {decision.reason=u8"过渡余量不足";cache.decisions.push_back(decision);continue;}
                patch={};patch.span=s;patch.boundary=j;patch.velocityRatio=ratio;patch.stage=2;
                patch.begin=left.endMs-half;patch.end=right.startMs+half;
                const double joint=span.left+span.width*left.to/left.denominator;
                const double x0=joint-v0*half,x1=joint+v1*half,duration=patch.end-patch.begin;
                patch.d=x0;patch.c=v0*duration;patch.b=3*(x1-x0)-2*v0*duration-v1*duration;
                patch.a=2*(x0-x1)+(v0+v1)*duration;
                patch.originalTimes={(double)patch.begin,(double)left.endMs,(double)patch.end};patch.originalPositions={x0,joint,x1};
            }
            bool protectedAnchor=false;
            for (const auto& step:span.steps) if (!step.evidence.empty() && step.evidence!="milikara_ctc"
                && step.startMs<patch.end && step.endMs>patch.begin) protectedAnchor=true;
            for (const auto& ruby:timing.rubies) if (ruby.startMs<patch.end && ruby.endMs>patch.begin) {
                const auto& source=line.rubySpans[ruby.span];
                if (source.start<span.start || source.start+source.length>span.start+span.length
                    || (!ruby.evidence.empty() && ruby.evidence!="milikara_ctc")) protectedAnchor=true;
            }
            bool valid=!protectedAnchor && ValidateVisualWipePatch(patch,(std::max)(v0,v1));
            // 非弱起音和Ruby经过点最多新增40ms；锁定/推定来源已在上方拒绝整块。
            if (valid) for (const auto& ruby:timing.rubies) for (long anchor:{ruby.startMs,ruby.endMs}) if (anchor>patch.begin && anchor<patch.end)
                valid &= std::abs(VisualWipeCrossing(patch,anchor)-anchor)<=40.0+1e-6;
            if (valid && !cache.patches.empty() && cache.patches.back().end>patch.begin) valid=false;
            decision.begin=patch.begin;decision.end=patch.end;decision.extraShift=patch.maximumExtraShiftMs;
            decision.acceptedStage=valid?patch.stage:0;decision.reason=valid?(patch.stage==1?u8"P1弱组匀速合并":u8"P2弱界局部速度衔接"):(protectedAnchor?u8"正文/Ruby保护锚拒绝":u8"偏移/过冲/重叠预算拒绝");
            cache.decisions.push_back(decision);
            if (valid) {cache.patches.push_back(patch);if(patch.stage==1)break;}
        }
    }
}
