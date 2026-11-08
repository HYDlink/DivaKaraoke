#pragma once
#include <globals.h>
#include <bcrypt.h>
#include <managers/obs_attempt.h>
#pragma comment(lib, "bcrypt.lib")

// 本机构建的只读成绩适配器；布局依据MultiDiva2固定提交的memory.h，非通用版本偏移。
class ObsNativeScore {
    uintptr_t base = 0;
public:
    // 向独立观察层报告精确游戏版本是否已通过身份校验。
    bool Supported() const { return base != 0; }
    // 精确核对游戏文件身份后才允许读候选布局，不安装任何新Hook。
    void Init() {
        wchar_t file[1024]{};
        GetModuleFileNameW(nullptr, file, 1024);
        std::ifstream input(std::filesystem::path(file), std::ios::binary);
        BCRYPT_ALG_HANDLE algorithm = nullptr;
        BCRYPT_HASH_HANDLE hash = nullptr;
        if (!input || BCryptOpenAlgorithmProvider(&algorithm, BCRYPT_SHA256_ALGORITHM, nullptr, 0) < 0) return;
        unsigned char digest[32]{};
        bool ok = BCryptCreateHash(algorithm, &hash, nullptr, 0, nullptr, 0, 0) >= 0;
        char buffer[65536];
        while (ok && input) {
            input.read(buffer, sizeof(buffer));
            if (input.gcount()) ok = BCryptHashData(hash, (PUCHAR)buffer, (ULONG)input.gcount(), 0) >= 0;
        }
        ok = ok && input.eof() && BCryptFinishHash(hash, digest, 32, 0) >= 0;
        if (hash) BCryptDestroyHash(hash);
        BCryptCloseAlgorithmProvider(algorithm, 0);
        const char* hex = "0123456789abcdef";
        std::string value;
        for (auto byte : digest) { value += hex[byte >> 4]; value += hex[byte & 15]; }
        if (ok && value == "6f4df714c28515c93b3023e7d6dafa9095dd8835f762d54db1726fb8bc04504d")
            base = reinterpret_cast<uintptr_t>(GetModuleHandleW(nullptr));
    }

    // 故障隔离的只读拷贝；地址不可读时整次快照无效，不尝试修补游戏数据。
    static bool Copy(void* target, uintptr_t source, size_t size) {
        __try { memcpy(target, reinterpret_cast<const void*>(source), size); return true; }
        __except (EXCEPTION_EXECUTE_HANDLER) { return false; }
    }

    // 仅在本次结算事件后读取，并绑定本次PVID、难度和谱面版本。
    ObsAttemptResult Read(int pvid, int difficulty, int edition) const {
        ObsAttemptResult result;
        if (!base) return result;
        int index = -1;
        if (!Copy(&index, base + 0x16E2B98, sizeof(index)) || index < 0 || index > 3) return result;
        const uintptr_t entry = base + 0x16E2BC0 + index * 0x6A8;
        int id = -1, diff = -1, extra = -1;
        if (!Copy(&id, entry + 0x2C, 4) || !Copy(&diff, entry + 0x34, 4) ||
            !Copy(&extra, entry + 0x38, 4) || id != pvid || diff != difficulty || extra != edition) return result;
        int counts[5]{};
        if (!Copy(&result.grade, entry + 0x140, 4) || !Copy(counts, entry + 0x170, sizeof(counts)) ||
            !Copy(&result.score, entry + 0x1A4, 4) || !Copy(&result.maxCombo, entry + 0x198, 4) ||
            !Copy(&result.percent, entry + 0x1A8, 4) || !Copy(&result.border, entry + 0x4C, 4)) return result;
        result.cool = counts[0]; result.fine = counts[1]; result.safe = counts[2];
        result.sad = counts[3]; result.worst = counts[4];
        result.valid = result.grade >= 0 && result.grade <= 5 && result.score >= 0 && result.maxCombo >= 0 &&
            result.cool >= 0 && result.fine >= 0 && result.safe >= 0 && result.sad >= 0 && result.worst >= 0;
        // 实机两局未到通关线（66.98%对70.00%）仍读到评级2：评级只是达成率档位，是否通关以达成率对通关线为准。
        // 未到线统一记为1（NOT CLEAR），评级0保持FAILED；到线却低于STANDARD或读不到通关线时不猜，整局待检查。
        if (result.valid && (result.border <= 0 || result.percent < 0)) result.valid = false;
        if (result.valid && result.percent < result.border && result.grade >= 1) result.grade = 1;
        else if (result.valid && result.percent >= result.border && result.grade < 2) result.valid = false;
        return result;
    }
};
