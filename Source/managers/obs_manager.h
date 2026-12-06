#pragma once
#include <globals.h>
#include <atomic>
#include <thread>
#include <condition_variable>
#include <managers/obs_session.h>
#include <managers/obs_native_score.h>
#include <deque>

// OBS 联动只向独立 Helper 发送生命周期；网络与认证不会进入游戏帧线程。
class ObsManager {
private:
    bool initialized = false;
    bool enabled = false;
    bool showGui = true;
    bool autoRecord = false;
    bool autoRecordGame = false;
    bool includeLoading = false;
    int pvRetentionPolicy = 0;
    int retentionPolicy = 0;
    int discardAction = 0;
    // 重试切分：0快速无损、1精确（离开曲目后精修）、2直接重录（停录再开）；refinePending来自Helper回报的剩余精修段数。
    int retrySplit = 0;
    bool refineOverlay = true;
    int refinePending = 0;
    ObsNativeScore nativeScore;
    ObsPvSession session;
    unsigned long long testCounter = 0;
    std::string title;
    bool nonVocal = false;
    bool karaokeLinked = false;
    std::string gameState;
    std::vector<std::string> diagnostics;
    unsigned long long lastSampleTick = 0;
    // 将完整播放快照放入有界队列，由后台线程写入中文诊断日志。
    void Trace(const char* reason);
    // 生命周期由游戏事件与渲染线程共享，始终先持有此锁再访问快照锁。
    std::mutex lifecycleGuard;
    std::mutex guard;
    // 状态变化唤醒后台通信，不让游戏线程等待 OBS 或固定轮询间隔。
    std::condition_variable workerWake;
    std::string request;
    // 有界顺序队列保留旧局终态，新局的快照不能覆盖尚未确认的成绩。
    std::deque<std::string> outgoing;
    unsigned long long sequence = 0;
    unsigned long long launchId = 0;
    std::string publishedAttempt;
    // 仅协议字段变化时编码并发布，播放时钟采样不属于管道快照。
    std::string publishedTitle;
    unsigned long long publishedEpoch = 0;
    unsigned long long publishedTestCounter = 0;
    int publishedPvid = -1;
    bool publishedActive = false;
    bool publishedAutoRecord = false;
    bool publishedNonVocal = false;
    bool hasPublished = false;
    std::string status = "未启用；请先启动录制助手";
    std::atomic<bool> workerStarted{ false };
    // 最近一次Helper正常回复的时刻；开播时助手不在线就不武装本首，晚开助手不会补录半首。
    std::atomic<unsigned long long> helperSeenTick{ 0 };
    bool HelperOnline() const;
    // 加载独立配置，默认关闭，避免影响既有歌词配置。
    void Load();
    // 保存两个联动开关到模组自身目录。
    void Save();
    // 创建后台 IPC 工作线程，禁止在 DLL 装载期启动。
    void EnsureWorker();
    // 在后台发送快照和心跳；超时或 Helper 缺失不会阻塞游戏。
    void Worker();
    // 以有界超时完成一次 Named Pipe 收发。
    std::string Exchange(const std::string& message);
    // 发布生命周期快照，供后台线程读取。
    void Publish();
    // 结算入口后冻结本局成绩，读取失败保留未知而不猜测。
    void CaptureResult();
    // 加载开始时冻结本次策略；标题与实际伴奏在播放确认后补齐。
    void FreezeAttempt(bool loading);
    // 同一attempt可从加载持续到播放，awaitAudio区分首次加载与无加载页重试。
    void BeginLoading(int pvid, bool rhythm, bool awaitAudio);
public:
    // 命名只在确有卡拉OK桥接时使用Vocal后缀，独立PV保持纯曲名。
    void SetKaraokeLinked(bool linked);
    // 独立模式首次默认打开，之后记住上次 Ctrl+G 显隐状态。
    bool ShowGui();
    void SetShowGui(bool show);
    // 在游戏与 ImGui 初始化完成后加载独立设置。
    void Init();
    // 复用现有游戏状态事件；结束状态在原状态切换前通知，准备状态在切换后读取曲名。
    void OnGameState(const char* state);
    // 原游戏函数执行后补取结算快照，不新增游戏Hook。
    void OnResultReady();
    // 复用成功的歌曲音频加载通知，在播放列表加载下一曲时结束旧会话。
    void OnSongAudio(const std::string& path);
    // 仅在 PV 鉴赏且播放时钟开始递增时启动一个新录制会话。
    void OnFrame();
    // 在调用方 PV 工具面板中绘制可编辑开关与状态。
    void OnImGUI();
    // 不录制时在屏幕角落提示后台精修进度；任何录制状态下都不绘制，避免进入OBS画面。
    void OnOverlay();
};

// 首次使用时创建管理器，避开 DLL 装载期 STL 和线程初始化。
ObsManager& GetObsManager();
#define ObsManager_Inst GetObsManager()
