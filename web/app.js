"use strict";
const $ = (id) => document.getElementById(id);
const state = {
  root: "", episodes: [], platforms: [], selectedId: null,
  runId: null, pollTimer: null, pollGen: 0, parallel: true,
  loginToastShownFor: null,
  included: null,          // Set<platformId>: platforms taking part in filling (independent of the edit selection)
  detail: null,            // episode detail returned by /api/episode
  detailPid: null, detailValues: null, detailInitial: null,
  savingDetail: false,
  drafts: {},              // pid -> {values, initial} unsaved drafts (kept across platform switches)
  linksEpisodeId: null,
  fillToastShownFor: null,
  browser: null,           // GET /api/browser payload
  installRunId: null,
  installPollTimer: null,
  installPollGen: 0,
  waitingSince: {},        // `${runId}:${pid}` -> epoch ms when challenge waiting started
  lastRunRenderKey: null,  // diff key to avoid rebuilding progress DOM when unchanged
  currentRunId: null,
  refreshSeq: 0,
  detailSeq: 0,
  detailPromise: null,
  detailPromiseKey: null,
  validateSeq: 0,
  browserSeq: 0,
  calibSeq: 0,
  calibInspectSeq: 0,
};
let closeSettingsModalFn = null;


/* ------------------------------------------------------------ i18n (en default, zh toggle, persisted) */
const I18N = {
  en: {
    appName: "Fama", pwChecking: "Checking Playwright…",
    settings: "Settings", openSettings: "Open settings", closeSettings: "Close settings",
    root: "Root", refresh: "Refresh", rescanRoot: "Rescan root folder",
    workspaceTitle: "Workspace folder", workspaceCurrent: "Current folder",
    workspaceChange: "Change…", workspaceSwitchTitle: "Switch workspace folder",
    workspaceSwitchIntro: "Episodes will be read from the new folder: {to}",
    workspaceMigrate: "Migrate data from the previous folder",
    workspaceMigrateSub: "Copies episode folders and history from {from} to the new folder. Originals stay untouched; files that already exist there are skipped, never overwritten.",
    workspaceNoMigrateSub: "Only the folder setting changes. Nothing is copied; the previous folder stays as it is.",
    workspaceSwitch: "Switch", cancel: "Cancel",
    workspaceMigrated: "Switched. Migrated {episodes} episode folders, {files} files.",
    workspaceSkipped: "{n} existing files skipped.",
    workspaceFailed: "{n} files could not be copied.",
    choose: "Choose…", notSetParen: "(Not set)", notSet: "Not set",
    winExample: "Windows example:", macExample: "macOS example:",
    ok: "OK", loadExample: "Load example", episodes: "Episodes",
    nothingYet: "Nothing yet", history: "History", noRecords: "No records yet",
    collapse: "Collapse", fileCheck: "File check", platforms: "Platforms",
    selectAll: "All", clear: "Clear", fillMode: "Fill mode",
    parallel: "Parallel", serial: "Serial", log: "Log",
    notScheduled: "Not scheduled", scheduledAt: "Scheduled {time}",
    fill: "Fill", loginStatus: "Sign-in", publishLinks: "Published links",
    platformDetail: "Platform detail", noPlatformSelected: "No platform selected",
    results: "Results", back: "← Back", savedTo: "Saved to", save: "Save",
    fileCheckHint: "Files, covers, title and schedule", expand: "Expand",
    copyLog: "Copy log", appearance: "Appearance", followSystem: "System",
    light: "Light", dark: "Dark", glassTransparency: "Glass transparency",
    glassStandard: "Standard", glassClearer: "More transparent",
    glassOpaque: "More opaque", fillSection: "Filling", about: "About",
    language: "Language",
    aboutText: "Fama<br>Fills upload forms on each platform; never clicks Publish. Sign-in happens in the browser. No passwords or cookies are stored.",
    pwAvailable: "Playwright available", pwMissing: "Playwright not installed",
    pwNote: "Filling opens the browser.",
    noEpisodes: "No episodes found.", episodesHint: "Choose a root folder to list episodes.",
    rootFolderParen: "(root folder)", hasVideo: "Video", noVideo: "No video",
    noMetadata: "No metadata", scheduledChip: "Scheduled",
    coverHint: "Cover {ratios}", titleLimit: "Title ≤{n}", bodyLimit: "Text ≤{n}",
    noCoverReq: "No cover required", loading: "Loading…", ready: "Ready",
    titleNeedsFix: "Title needs fixing", missingCover: "Missing cover",
    nNeedAttention: "{n} need attention", noCopy: "No copy",
    customCopy: "Custom copy", unsaved: "Unsaved", selected: "Selected",
    notSelectedPill: "Not selected", selectedCount: "{n} / {total} selected",
    minSec: "{m}m {s}s", sec: "{s}s", missingCoverRatio: "Missing cover<br>{ratio}",
    coverAlt: "Cover {ratio}", missingCoverFile: "Missing cover-{ratio}.jpg",
    noVideoFile: "No video file", copySection: "Copy", noTags: "No tags",
    original: "Original", aiGenerated: "AI-generated", categoryPrefix: "Category {name}",
    noEpisodesTitle: "No episodes found", noRootTitle: "No root folder selected",
    folderConvention: "One folder per episode: video, covers, publish.json or metadata.md (a legacy metadata filename also works).",
    refreshed: "Refreshed", scannedN: "Scanned {n} episodes", exampleLoaded: "Example loaded",
    nothingSelected: "Nothing selected", fileCheckErrors: "{e} errors, {w} warnings",
    fileCheckWarns: "{w} warnings", noProblems: "No problems",
    filling: "Filling…", finishedAt: "Finished · {time}", skippedSuffix: " · skipped",
    view: "View", retry: "Retry", retrying: "Retrying…",
    logSummary: "{n} lines, {p} problems",
    loginUnknown: "unknown", signedIn: "signed in", notSignedIn: "not signed in",
    fillSummaryBad: "{ok} ready to publish, {bad} failed",
    fillSummaryOk: "{ok} ready to publish",
    noPlatformToast: "No platform selected",
    fillConfirm: "This opens the browser and fills each upload page; it never clicks Publish. Continue?",
    checking: "Checking…", platformLinkPlaceholder: "{name} link",
    noLinks: "No links yet", saved: "Saved", copied: "Copied", copyFailed: "Copy failed",
    historyLinks: "Links", historyFill: "Fill", nLinks: "{n} links",
    add: "Add", removeChip: "Remove {t}", currentValue: "{v} (current value)",
    missing: "Missing", groupPlatforms: "{group}", sharedCopy: "Shared copy",
    revert: "Revert", reverted: "Reverted", copyTextBtn: "Copy text", sectionCopy: "Copy",
    sectionCover: "Cover", sectionDecl: "Declarations", sectionSchedule: "Schedule",
    selectedCheck: "✓ Selected", maxItems: "{label}: max {n}",
    statusRunning: "Filling", statusPending: "Ready to publish", statusFailed: "Failed",
    statusNeedsHuman: "Needs human",
    browserEngineTitle: "Browser engine", browserEngine: "Engine",
    engineCamoucat: "Camoucat (default)", engineChrome: "Google Chrome",
    engineChromium: "Playwright Chromium", engineCdp: "Local CDP (loopback)",
    cdpUrl: "CDP URL", cdpUrlHint: "Loopback only: 127.0.0.1, localhost, or [::1]",
    camoucatIdentity: "Camoucat identity",
    camoucatIdentityHint: "Real host profile by default; telemetry always off, no proxy",
    identityPassthrough: "Passthrough", identityPinned: "Pinned", identityRotate: "Rotate",
    identityRotateWarn: "Warning: rotating device identity across sessions can trigger one-device-per-account risk control. Prefer Passthrough or Pinned.",
    pacingLabel: "Pacing", pacingHint: "Controls concurrency and human-like pauses (Safe=1, Normal=2, Fast=3)",
    pacingSafe: "Safe", pacingNormal: "Normal", pacingFast: "Fast",
    browserEffective: "Effective engine: {engine}",
    browserFallbackBanner: "Configured engine ({configured}) is unavailable ({reason}); falling back to {effective}.",
    fallback_python_too_old: "requires Python >= 3.11",
    fallback_not_installed: "Camoucat not installed",
    fallback_browser_not_fetched: "Camoucat browser binary not fetched",
    fallback_chrome_not_found: "Google Chrome not found",
    installCamoucat: "Install Camoucat now", installingCamoucat: "Installing…",
    installProgress: "Install log", installCamoucatDone: "Camoucat installed",
    installCamoucatFail: "Camoucat install failed: {error}",
    camoucatReady: "Installed & fetched ({version})",
    camoucatNotInstalled: "Not installed (requires Python >= 3.11)",
    camoucatBrowserMissing: "Package installed; browser binary not fetched",
    camoucatPythonTooOld: "Current Python < 3.11; switch to Python 3.11+ to install",
    browserSettingsBtn: "Browser settings",
    autoResumeLabel: "Auto-resume after manual verification",
    autoResumeSub: "Off by default (recommended). Requires risk confirmation.",
    autoResumeRiskTitle: "Enable auto-resume after verification?",
    autoResumeRiskBody: "When enabled, Fama automatically continues filling after you manually complete a CAPTCHA or sign-in check. Risk warning: resuming automation immediately after verification may be flagged as unusual behavior by platforms, leading to more frequent challenges, rate limiting, feature restrictions, or account suspension. Fama does not and cannot solve any CAPTCHA for you. You assume all account and content risks. Keeping this off is recommended.",
    autoResumeRiskConfirm: "I understand, enable",
    autoResumeEnabled: "Auto-resume enabled", autoResumeDisabled: "Auto-resume disabled",
    waitingAutoResume: "Waiting for you to finish verification (will continue automatically)",
    waitingCountdown: "Remaining {time}",
    viewTab: "View tab", retryAfterVerify: "Retry after verifying",
    challengeActionHint: "Complete this verification manually in the opened browser tab, then retry. Fama never solves or bypasses challenges.",
    challengeBrowserUnsupportedHint: "This site rejected the current browser engine. Switch Engine to Google Chrome in Settings and retry.",
    challengeSnapshot: "Redacted snapshot: {name}",
    challengeKind_login_wall: "Sign-in required",
    challengeKind_google_insecure_browser: "Google browser check",
    challengeKind_captcha_slider: "Slider verification",
    challengeKind_captcha_click: "Click CAPTCHA",
    challengeKind_captcha_turnstile: "Turnstile check",
    challengeKind_captcha_arkose: "Arkose challenge",
    challengeKind_sms_or_2fa: "SMS / 2FA verification",
    challengeKind_qr_verify: "QR verification",
    challengeKind_rate_limit: "Rate limited",
    challengeKind_account_restricted: "Account restricted",
    challengeKind_browser_unsupported: "Browser unsupported",
    fillSummaryNeedsHuman: "{ok} ready, {nh} need human verification, {bad} failed",
    preflightWarningsTitle: "Preflight warnings",
    sectionOptions: "Options", sectionInteraction: "Interaction", sectionPrivacy: "Privacy", sectionSettings: "Settings",
    calibTitle: "Selector calibration", calibSnapshots: "Failure snapshots",
    calibHint: "Inspect saved snapshots to propose and save safe CSS selectors.",
    calibNone: "No failure snapshots saved yet.", calibInspect: "Inspect",
    calibNoSuggestions: "No safe selector suggestions matched for {platform}.",
    calibApply: "Apply", calibReset: "Reset", calibApplied: "Saved selector override for {step}",
    calibResetDone: "Cleared custom selectors for {platform}",
    calibCount: "{n} snapshots available",
  },
  zh: {
    appName: "朱雀", pwChecking: "Playwright 检测中…",
    settings: "设置", openSettings: "打开设置", closeSettings: "关闭设置",
    root: "根目录", refresh: "刷新", rescanRoot: "重新扫描根目录",
    workspaceTitle: "工作资料夹", workspaceCurrent: "当前资料夹",
    workspaceChange: "切换…", workspaceSwitchTitle: "切换工作资料夹",
    workspaceSwitchIntro: "切换后将从新资料夹读取内容：{to}",
    workspaceMigrate: "迁移原资料夹数据",
    workspaceMigrateSub: "将 {from} 中的单集文件夹和历史记录复制到新资料夹。原文件不做改动；新资料夹中已存在的文件会跳过，不会覆盖。",
    workspaceNoMigrateSub: "仅切换资料夹设置，不复制任何内容；原资料夹保持原样。",
    workspaceSwitch: "切换", cancel: "取消",
    workspaceMigrated: "已切换。迁移了 {episodes} 个单集文件夹、{files} 个文件。",
    workspaceSkipped: "跳过 {n} 个已存在文件。",
    workspaceFailed: "{n} 个文件复制失败。",
    choose: "选择…", notSetParen: "（未设置）", notSet: "未设置",
    winExample: "Windows 例：", macExample: "macOS 例：",
    ok: "确定", loadExample: "载入示例", episodes: "各期",
    nothingYet: "暂无内容", history: "历史记录", noRecords: "暂无记录",
    collapse: "收起", fileCheck: "文件检查", platforms: "平台",
    selectAll: "全选", clear: "清空", fillMode: "填写方式",
    parallel: "并行", serial: "串行", log: "日志",
    notScheduled: "未设定时", scheduledAt: "定时 {time}",
    fill: "填写", loginStatus: "登录状态", publishLinks: "发布链接",
    platformDetail: "平台详情", noPlatformSelected: "未选择平台",
    results: "结果面板", back: "← 返回", savedTo: "保存到", save: "保存",
    fileCheckHint: "文件、封面、标题与定时", expand: "展开",
    copyLog: "复制日志", appearance: "外观", followSystem: "跟随系统",
    light: "浅色", dark: "深色", glassTransparency: "玻璃透明度",
    glassStandard: "标准", glassClearer: "更透明",
    glassOpaque: "更不透明", fillSection: "填写", about: "关于",
    language: "语言",
    aboutText: "朱雀<br>填写各平台上传表单，不点击发布。登录在浏览器中完成，工具不保存密码与登录凭据。",
    pwAvailable: "Playwright 可用", pwMissing: "Playwright 未安装",
    pwNote: "填写时打开浏览器。",
    noEpisodes: "没有找到期。", episodesHint: "选择根目录后显示各期。",
    rootFolderParen: "（根目录）", hasVideo: "有视频", noVideo: "无视频",
    noMetadata: "无元数据", scheduledChip: "定时",
    coverHint: "封面{ratios}", titleLimit: "标题≤{n}", bodyLimit: "文案≤{n}",
    noCoverReq: "无封面要求", loading: "读取中…", ready: "就绪",
    titleNeedsFix: "标题待改", missingCover: "缺封面",
    nNeedAttention: "{n} 项待处理", noCopy: "无文案",
    customCopy: "单独文案", unsaved: "未保存", selected: "已选",
    notSelectedPill: "未选", selectedCount: "已选 {n} / {total}",
    minSec: "{m}分{s}秒", sec: "{s}秒", missingCoverRatio: "缺封面<br>{ratio}",
    coverAlt: "封面 {ratio}", missingCoverFile: "缺 cover-{ratio}.jpg",
    noVideoFile: "无视频文件", copySection: "文案", noTags: "无标签",
    original: "原创", aiGenerated: "AI 生成", categoryPrefix: "分区 {name}",
    noEpisodesTitle: "没有找到期", noRootTitle: "未选择根目录",
    folderConvention: "每期一个文件夹：视频、封面、publish.json 或 metadata.md（旧名 发布素材.md 也可）。",
    refreshed: "已刷新", scannedN: "已扫描 {n} 期", exampleLoaded: "已载入示例",
    nothingSelected: "未选择内容", fileCheckErrors: "{e} 项错误，{w} 项提醒",
    fileCheckWarns: "{w} 项提醒", noProblems: "无问题",
    filling: "填写中…", finishedAt: "已结束 · {time}", skippedSuffix: " · 跳过",
    view: "查看", retry: "重试", retrying: "重试中",
    logSummary: "{n} 条，{p} 条问题",
    loginUnknown: "未知", signedIn: "已登录", notSignedIn: "未登录",
    fillSummaryBad: "{ok} 个待发布，{bad} 个失败",
    fillSummaryOk: "{ok} 个待发布",
    noPlatformToast: "未选择平台",
    fillConfirm: "将打开浏览器填写各平台上传页，不点击发布。继续？",
    checking: "检查中…", platformLinkPlaceholder: "{name}链接",
    noLinks: "暂无链接", saved: "已保存", copied: "已复制", copyFailed: "复制失败",
    historyLinks: "链接", historyFill: "填写", nLinks: "{n} 个链接",
    add: "添加", removeChip: "删除 {t}", currentValue: "{v}（当前值）",
    missing: "缺失", groupPlatforms: "{group}平台", sharedCopy: "跟随文案",
    revert: "还原", reverted: "已还原", copyTextBtn: "复制文案", sectionCopy: "文案",
    sectionCover: "封面", sectionDecl: "声明", sectionSchedule: "定时",
    selectedCheck: "✓ 已选", maxItems: "{label}最多 {n} 个",
    statusRunning: "填写中", statusPending: "待发布", statusFailed: "失败",
    statusNeedsHuman: "需要人工处理",
    browserEngineTitle: "浏览器引擎", browserEngine: "引擎",
    engineCamoucat: "Camoucat（默认）", engineChrome: "Google Chrome",
    engineChromium: "Playwright Chromium", engineCdp: "本地 CDP（仅回环）",
    cdpUrl: "CDP 地址", cdpUrlHint: "仅允许本机回环地址：127.0.0.1、localhost 或 [::1]",
    camoucatIdentity: "Camoucat 设备指纹模式",
    camoucatIdentityHint: "默认直通本机环境；遥测强制关闭，无代理功能",
    identityPassthrough: "直通本机", identityPinned: "固定指纹", identityRotate: "每次轮换",
    identityRotateWarn: "警告：频繁轮换设备指纹可能触发平台「一机一号」风控，导致额外验证或限流。建议保持「直通本机」或「固定指纹」。",
    pacingLabel: "填写节奏", pacingHint: "控制最大并发与拟人停顿（安全=1、普通=2、快速=3）",
    pacingSafe: "安全", pacingNormal: "普通", pacingFast: "快速",
    browserEffective: "当前生效引擎：{engine}",
    browserFallbackBanner: "已选引擎（{configured}）当前不可用（{reason}），已自动回退至 {effective}。",
    fallback_python_too_old: "需要 Python >= 3.11",
    fallback_not_installed: "未安装 Camoucat",
    fallback_browser_not_fetched: "未下载 Camoucat 浏览器内核",
    fallback_chrome_not_found: "未检测到本机 Google Chrome",
    installCamoucat: "立即安装 Camoucat", installingCamoucat: "安装中…",
    installProgress: "安装日志", installCamoucatDone: "Camoucat 安装完成",
    installCamoucatFail: "Camoucat 安装失败：{error}",
    camoucatReady: "已安装并就绪（{version}）",
    camoucatNotInstalled: "未安装（需要 Python >= 3.11）",
    camoucatBrowserMissing: "包已安装，浏览器内核尚未下载",
    camoucatPythonTooOld: "当前 Python < 3.11，请切换至 Python 3.11+ 后安装",
    browserSettingsBtn: "浏览器设置",
    autoResumeLabel: "验证完成后自动继续填写",
    autoResumeSub: "默认关闭（建议保持关闭），开启需确认风险提示。",
    autoResumeRiskTitle: "确认开启验证后自动继续？",
    autoResumeRiskBody: "开启后，你手动完成验证码/登录验证后，朱雀会自动继续填写。风险提示：验证刚通过就立刻继续自动化操作，可能被平台判定为异常行为，导致更频繁的验证、限流、功能受限甚至封号；朱雀不会也不能替你完成任何验证码。账号与内容风险由你自行承担。建议保持关闭。",
    autoResumeRiskConfirm: "我已知晓风险，开启",
    autoResumeEnabled: "已开启验证后自动继续", autoResumeDisabled: "已关闭验证后自动继续",
    waitingAutoResume: "等待你完成验证（完成后自动继续）",
    waitingCountdown: "剩余 {time}",
    viewTab: "查看标签页", retryAfterVerify: "验证后重试",
    challengeActionHint: "请在打开的浏览器标签页中手动完成验证后再点击重试。朱雀绝不代过或绕过验证码。",
    challengeBrowserUnsupportedHint: "当前站点提示不支持此浏览器引擎，请在设置中切换为 Google Chrome 后重试。",
    challengeSnapshot: "已脱敏快照：{name}",
    challengeKind_login_wall: "需要登录",
    challengeKind_google_insecure_browser: "Google 浏览器安全拦截",
    challengeKind_captcha_slider: "滑块验证",
    challengeKind_captcha_click: "点选验证",
    challengeKind_captcha_turnstile: "Turnstile 人机校验",
    challengeKind_captcha_arkose: "Arkose 验证",
    challengeKind_sms_or_2fa: "短信 / 二次验证",
    challengeKind_qr_verify: "扫码验证",
    challengeKind_rate_limit: "操作过于频繁 / 限流",
    challengeKind_account_restricted: "账号受限",
    challengeKind_browser_unsupported: "浏览器不受支持",
    fillSummaryNeedsHuman: "{ok} 个待发布，{nh} 个需人工处理，{bad} 个失败",
    preflightWarningsTitle: "预检提醒",
    sectionOptions: "选项", sectionInteraction: "互动", sectionPrivacy: "可见性", sectionSettings: "设置",
    calibTitle: "选择器校准", calibSnapshots: "失败快照",
    calibHint: "检查本地保存的页面快照，生成并保存安全的 CSS 选择器。",
    calibNone: "暂无失败快照。", calibInspect: "解析",
    calibNoSuggestions: "未能从 {platform} 的快照中匹配到可用的安全选择器建议。",
    calibApply: "应用", calibReset: "重置", calibApplied: "已保存 {step} 的自定义选择器",
    calibResetDone: "已清除 {platform} 的自定义选择器",
    calibCount: "共有 {n} 份快照",
  },
};
/* Canonical category values are Chinese in the data; English display only. */
const CATEGORY_EN = {
  "科技": "Tech", "知识": "Knowledge", "生活": "Lifestyle", "游戏": "Gaming",
  "影视": "Film & TV", "动画": "Animation", "音乐": "Music", "美食": "Food",
  "运动": "Sports", "汽车": "Cars", "时尚": "Fashion", "资讯": "News",
  "舞蹈": "Dance", "娱乐": "Entertainment", "动物圈": "Animals",
  "三农": "Agriculture", "体育": "Sports", "搞笑": "Comedy", "动漫": "Anime",
};
let lang = "en";
try {
  /* Migrate the pre-rename "onefish-lang" key once. */
  let savedLang = localStorage.getItem("multi-platform-publisher-lang");
  if (savedLang === null) {
    savedLang = localStorage.getItem("onefish-lang");
    if (savedLang !== null) {
      localStorage.setItem("multi-platform-publisher-lang", savedLang);
      localStorage.removeItem("onefish-lang");
    }
  }
  lang = savedLang === "zh" ? "zh" : "en";
} catch (e) {}
const t = (key, params = {}) => {
  let s = (I18N[lang] && I18N[lang][key]) || I18N.en[key] || key;
  Object.entries(params).forEach(([k, v]) => { s = s.replaceAll("{" + k + "}", v); });
  return s;
};
/* Localized variants from the API (name_en/name_zh, label_en/label_zh, ...) */
const loc = (obj, base) => (obj && (obj[base + "_" + lang] || obj[base])) || "";
const pName = (p) => loc(p, "name");
const categoryLabel = (v) => (lang === "en" ? (CATEGORY_EN[v] || v) : v);
const STATUS_KEY_BY_TEXT = {
  "填写中": "running", "待发布": "pending", "失败": "failed", "需要人工处理": "needs_human",
  "Filling": "running", "Ready to publish": "pending", "Failed": "failed", "Needs human": "needs_human",
};
const STATUS_I18N_KEY = {
  running: "statusRunning",
  pending: "statusPending",
  failed: "statusFailed",
  needs_human: "statusNeedsHuman",
};
const statusLabel = (card) => {
  const key = card.status_key || STATUS_KEY_BY_TEXT[card.status];
  return (key && STATUS_I18N_KEY[key]) ? t(STATUS_I18N_KEY[key]) : (card.status || "");
};
const ENGINE_LABEL_KEY = {
  camoucat: "engineCamoucat",
  chrome: "engineChrome",
  chromium: "engineChromium",
  cdp: "engineCdp",
};
const engineLabel = (id) => (ENGINE_LABEL_KEY[id] ? t(ENGINE_LABEL_KEY[id]) : String(id || ""));
const fallbackReasonLabel = (reason) => {
  if (!reason) return "";
  const k = "fallback_" + reason;
  return (I18N[lang] && I18N[lang][k]) || (I18N.en && I18N.en[k]) || reason;
};
const challengeKindLabel = (kind) => {
  const k = "challengeKind_" + kind;
  return (I18N[lang] && I18N[lang][k]) || (I18N.en && I18N.en[k]) || String(kind || "");
};
const fmtCountdown = (sec) => {
  const s = Math.max(0, Math.floor(sec));
  const m = Math.floor(s / 60);
  const r = s % 60;
  return `${String(m).padStart(2, "0")}:${String(r).padStart(2, "0")}`;
};
function applyStaticI18n() {
  document.documentElement.lang = lang === "zh" ? "zh-CN" : "en";
  document.title = t("appName");
  document.querySelectorAll("[data-i18n]").forEach((el) => {
    el.textContent = t(el.dataset.i18n);
  });
  document.querySelectorAll("[data-i18n-html]").forEach((el) => {
    el.innerHTML = t(el.dataset.i18nHtml);
  });
  document.querySelectorAll("[data-i18n-title]").forEach((el) => {
    el.title = t(el.dataset.i18nTitle);
  });
  document.querySelectorAll("[data-i18n-aria]").forEach((el) => {
    el.setAttribute("aria-label", t(el.dataset.i18nAria));
  });
  const seg = $("set-language");
  if (seg) seg.querySelectorAll("button").forEach((b) =>
    b.classList.toggle("active", b.dataset.value === lang));
}

/* Real brand icons (web/icons/<id>.svg); letter is fallback only. */
const avatar = (p, cls = "") => {
  const color = p.color || "#6f6c63";
  const letter = p.letter || (pName(p) || "?").slice(0, 1);
  const icon = p.icon || `/icons/${p.id}.svg`;
  return `<span class="avatar ${cls}" style="background:${color};background-image:linear-gradient(160deg, color-mix(in srgb, ${color} 62%, white), ${color} 58%, color-mix(in srgb, ${color} 82%, black))"><img class="avatar-icon" src="${esc(icon)}" alt="" onload="this.parentElement.classList.add('has-icon')" onerror="this.remove()"><span class="avatar-letter">${esc(letter)}</span></span>`;
};
const platformColor = (p) => p.color || "#6f6c63";

async function copyText(text) {
  if (navigator.clipboard && typeof navigator.clipboard.writeText === "function") {
    try {
      await navigator.clipboard.writeText(text);
      return true;
    } catch {}
  }
  try {
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.setAttribute("readonly", "");
    ta.style.position = "fixed";
    ta.style.opacity = "0";
    ta.style.left = "-9999px";
    document.body.appendChild(ta);
    ta.select();
    const ok = document.execCommand("copy");
    ta.remove();
    return !!ok;
  } catch {
    return false;
  }
}

async function api(path, body) {
  const opts = body === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ lang, ...body }),
  };
  const url = body === undefined
    ? path + (path.includes("?") ? "&" : "?") + "lang=" + lang : path;
  try {
    const res = await fetch(url, opts);
    const text = await res.text();
    try {
      return JSON.parse(text);
    } catch {
      return { ok: false, message: `HTTP ${res.status}` };
    }
  } catch (err) {
    return { ok: false, networkError: true, message: (err && err.message) || "Network error" };
  }
}
const esc = (s) => String(s ?? "").replace(/[&<>"']/g,
  (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const selectedPlatforms = () =>
  state.platforms.filter((p) => state.included && state.included.has(p.id)).map((p) => p.id);
const currentEpisode = () => state.episodes.find((e) => e.id === state.selectedId);

/* Persisted preferences (localStorage): theme / fill mode / debug log / language */
const PREF_PREFIX = "multi-platform-publisher-";
/* Pre-rename prefix: values migrate to PREF_PREFIX on first read. */
const LEGACY_PREF_PREFIX = "onefish-";
function loadPref(key, fallback) {
  try {
    const value = localStorage.getItem(PREF_PREFIX + key);
    if (value !== null) return value;
    const legacy = localStorage.getItem(LEGACY_PREF_PREFIX + key);
    if (legacy !== null) {
      localStorage.setItem(PREF_PREFIX + key, legacy);
      localStorage.removeItem(LEGACY_PREF_PREFIX + key);
      return legacy;
    }
    return fallback;
  } catch (e) { return fallback; }
}
function savePref(key, value) {
  try {
    localStorage.setItem(PREF_PREFIX + key, value);
    localStorage.removeItem(LEGACY_PREF_PREFIX + key);
  } catch (e) {}
}

/* ------------------------------------------------------------ toast */
function toast(message, kind = "", ms = 4200) {
  const el = document.createElement("div");
  el.className = "toast" + (kind ? " " + kind : "");
  el.textContent = message;
  $("toasts").appendChild(el);
  setTimeout(() => {
    el.classList.add("leaving");
    setTimeout(() => el.remove(), 280);
  }, ms);
}
const toastError = (m) => toast(m, "error", 6000);

/* ------------------------------------------------------------ rendering */
function renderState(data) {
  if (!data || !data.ok) {
    if (data && data.message) toastError(data.message);
    return;
  }
  const prevRoot = state.root;
  const prevSelectedId = state.selectedId;
  state.root = data.root || "";
  state.episodes = data.episodes || [];
  state.platforms = data.platforms || state.platforms;
  const rootChanged = prevRoot !== state.root;
  $("root-name").textContent = data.root_name || t("notSetParen");
  $("root-path").textContent = state.root || t("notSet");
  $("set-root-path").textContent = state.root || t("notSet");
  if (state.root) $("root-input").value = state.root;
  const pw = data.playwright || {};
  $("pw-pill").textContent = pw.available ? t("pwAvailable") : t("pwMissing");
  $("playwright-note").textContent = pw.available
    ? t("pwNote")
    : (pw.message || "");
  if (data.browser) renderBrowserStatus(data.browser);
  if (rootChanged || !state.episodes.find((e) => e.id === state.selectedId)) {
    state.selectedId = state.episodes.length ? state.episodes[0].id : null;
  }
  if (rootChanged || state.selectedId !== prevSelectedId) {
    state.detailSeq += 1;
    state.validateSeq += 1;
    state.detail = null;
    state.drafts = {};
    state.detailValues = null;
    state.detailInitial = null;
    state.linksEpisodeId = null;
    if (!$("sheet").classList.contains("hidden") &&
        (!$("links-card").classList.contains("hidden") || !$("validate-card").classList.contains("hidden"))) {
      closeSheet();
    }
    $("validate-result").innerHTML = "";
    if (state.selectedId !== null) {
      $("detail-content").innerHTML = `<div class="detail-empty"><p>${esc(t("loading"))}</p></div>`;
    }
  } else {
    Object.keys(state.drafts).forEach((pid) => {
      const d = state.drafts[pid];
      if (!d || !d.values || JSON.stringify(d.values) === d.initial) {
        delete state.drafts[pid];
      }
    });
  }
  if (!state.included) {
    state.included = new Set(state.platforms.filter((p) => p.default).map((p) => p.id));
  }
  renderEpisodes();
  renderPlatforms();
  renderCurrent();
  if (!$("history-block").classList.contains("hidden")) loadHistory();
  loadDetail();
}

function renderEpisodes() {
  const box = $("episode-list");
  if (!state.episodes.length) {
    box.innerHTML = `<p class="hint">${state.root ? t("noEpisodes") : t("episodesHint")}</p>`;
    return;
  }
  box.innerHTML = state.episodes.map((ep) => `
    <div class="episode ${ep.id === state.selectedId ? "selected" : ""}" data-id="${esc(ep.id)}"
         role="button" tabindex="0" title="${esc(ep.path)}">
      <div class="name">${esc(ep.title || ep.name)}</div>
      <div class="meta">${ep.is_root ? t("rootFolderParen") : esc(ep.name)} · ${esc((ep.mtime_text || "").slice(5, 16))}</div>
      <div class="chips">
        <span class="chip ${ep.video ? "ok" : "bad"}">${ep.video ? t("hasVideo") : t("noVideo")}</span>
        <span class="chip ${ep.meta_source ? "" : "bad"}">${ep.meta_source ? esc(ep.meta_source) : t("noMetadata")}</span>
        ${ep.schedule ? `<span class="chip">${t("scheduledChip")}</span>` : ""}
      </div>
    </div>`).join("");
  const pick = (el) => {
    if (el.dataset.id === state.selectedId) return;
    state.selectedId = el.dataset.id;
    state.detailSeq += 1;
    state.validateSeq += 1;
    state.detail = null;
    state.drafts = {};
    state.detailValues = null;
    state.detailInitial = null;
    state.linksEpisodeId = null;
    if (!$("sheet").classList.contains("hidden") &&
        (!$("links-card").classList.contains("hidden") || !$("validate-card").classList.contains("hidden"))) {
      closeSheet();
    }
    $("validate-result").innerHTML = "";
    $("detail-content").innerHTML = `<div class="detail-empty"><p>${esc(t("loading"))}</p></div>`;
    renderEpisodes();
    const refocused = box.querySelector(`.episode[data-id="${CSS.escape(state.selectedId)}"]`);
    if (refocused) refocused.focus();
    renderCurrent(); renderPlatforms();
    loadDetail();
  };
  box.querySelectorAll(".episode").forEach((el) => {
    el.addEventListener("click", () => pick(el));
    el.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") { e.preventDefault(); pick(el); }
    });
  });
}

function platformHint(p) {
  const parts = [];
  if (p.covers && p.covers.length)
    parts.push(t("coverHint", { ratios: p.covers.map((c) => c.replace("x", ":")).join("+") }));
  if (p.title_limit) parts.push(t("titleLimit", { n: p.title_limit }));
  else if (p.body_limit) parts.push(t("bodyLimit", { n: p.body_limit }));
  return parts.join(" · ") || t("noCoverReq");
}

function readinessBadge(pid) {
  const r = state.detail && state.detail.readiness[pid];
  if (!r) return `<span class="ready-badge pending">${t("loading")}</span>`;
  if (r.ready) return `<span class="ready-badge ok">${t("ready")}</span>`;
  const first = r.issues[0];
  const label = first.kind === "title" || first.kind === "short_title"
    ? t("titleNeedsFix") : first.kind === "cover" ? t("missingCover")
    : first.kind === "upload" ? t("noVideo") : t("nNeedAttention", { n: r.issues.length });
  return `<span class="ready-badge bad" title="${esc(r.issues.map((i) => i.label + "：" + i.note).join("\n"))}">${esc(label)}</span>`;
}
const draftDirty = (pid) => {
  const d = pid === state.detailPid
    ? { values: state.detailValues, initial: state.detailInitial }
    : state.drafts[pid];
  return !!(d && d.values && JSON.stringify(d.values) !== d.initial);
};

function renderPlatforms() {
  if (!state.platforms.length) return;
  const groupsEl = $("platform-groups");
  const active = document.activeElement;
  let restoreSelector = null;
  if (active && groupsEl.contains(active)) {
    if (active.dataset && active.dataset.include) {
      restoreSelector = `[data-include="${CSS.escape(active.dataset.include)}"]`;
    } else if (active.dataset && active.dataset.pid) {
      restoreSelector = `.prow[data-pid="${CSS.escape(active.dataset.pid)}"]`;
    }
  }
  const groups = {};
  state.platforms.forEach((p) => { const g = loc(p, "group"); (groups[g] = groups[g] || []).push(p); });
  groupsEl.innerHTML = Object.entries(groups).map(([group, ps]) => `
    <div class="group-name">${esc(t("groupPlatforms", { group }))} <span class="group-count">${String(ps.length).padStart(2, "0")}</span></div>
    <div class="platform-rows">${ps.map((p) => {
      const on = state.included.has(p.id);
      const r = state.detail && state.detail.readiness[p.id];
      const preview = r && r.preview ? r.preview : t("noCopy");
      const custom = state.detail && state.detail.overrides.includes(p.id);
      return `
      <div class="prow ${on ? "on" : ""} ${state.detailPid === p.id ? "selected" : ""}"
           data-pid="${esc(p.id)}" role="button" tabindex="0"
           title="${esc(pName(p))}">
        ${avatar(p)}
        <span class="prow-main min0">
          <span class="prow-line1">
            <span class="pname">${esc(pName(p))}</span>
            <span class="phint">${esc(platformHint(p))}</span>
            ${custom ? `<span class="ready-badge custom">${t("customCopy")}</span>` : ""}
            ${draftDirty(p.id) ? `<span class="draft-dot" title="${t("unsaved")}"></span>` : ""}
          </span>
          <span class="prow-preview">${esc(preview)}</span>
        </span>
        ${readinessBadge(p.id)}
        <button type="button" class="include-toggle ${on ? "on" : ""}" data-include="${esc(p.id)}"
                title="${on ? t("selected") : t("notSelectedPill")}"
                aria-label="${esc(pName(p))}">${on ? "✓" : ""}</button>
      </div>`;
    }).join("")}
    </div>`).join("");
  $("platform-groups").querySelectorAll(".prow").forEach((el) => {
    el.addEventListener("click", (e) => {
      if (e.target.closest("[data-include]")) return;
      selectPlatform(el.dataset.pid);
    });
    el.addEventListener("keydown", (e) => {
      if (e.target.closest("[data-include]")) return;
      if (e.key === "Enter" || e.key === " ") { e.preventDefault(); selectPlatform(el.dataset.pid); }
    });
  });
  $("platform-groups").querySelectorAll("[data-include]").forEach((btn) =>
    btn.addEventListener("click", (e) => {
      e.stopPropagation();
      const pid = btn.dataset.include;
      state.included.has(pid) ? state.included.delete(pid) : state.included.add(pid);
      renderPlatforms();
      if (state.detailPid === pid) renderDetailInclude();
    }));
  if (restoreSelector) {
    const target = groupsEl.querySelector(restoreSelector);
    if (target) target.focus();
  }
  renderSelectedCount();
}

function renderSelectedCount() {
  const n = selectedPlatforms().length;
  $("selected-count").textContent = t("selectedCount", { n, total: state.platforms.length });
}

function fmtDuration(sec) {
  if (!sec && sec !== 0) return "";
  const m = Math.floor(sec / 60), s = Math.round(sec % 60);
  return m ? t("minSec", { m, s: String(s).padStart(2, "0") }) : t("sec", { s });
}

function renderAssets() {
  const box = $("assets-strip");
  const ep = currentEpisode();
  if (!ep) {
    box.innerHTML = `<button class="linklike" id="btn-sample-empty">${t("loadExample")}</button>`;
    $("btn-sample-empty").addEventListener("click", () => $("btn-sample").click());
    return;
  }
  const d = state.detail;
  if (!d) { box.innerHTML = `<span class="assets-loading">${t("loading")}</span>`; return; }
  const v = d.assets.video;
  const coverTiles = d.assets.covers.filter((c) => c.ratio !== "any").map((c) => {
    const pretty = c.ratio.replace("x", ":");
    return `
    <figure class="asset-cover ratio-${c.ratio} ${c.url ? "" : "missing"}"
            title="${c.url ? esc(c.name) : t("missingCoverFile", { ratio: c.ratio })}">
      ${c.url ? `<img src="${esc(c.url)}" alt="${t("coverAlt", { ratio: pretty })}">`
              : `<span class="asset-missing">${esc(t("missing"))}</span>`}
      <figcaption>${pretty}</figcaption>
    </figure>`;
  }).join("");
  box.innerHTML = `
    <div class="asset-video">
      <span class="asset-video-icon"><svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2"><rect x="2.5" y="5" width="15" height="14" rx="3"/><path d="M17.5 10.5 21.5 8v8l-4-2.5" fill="currentColor" stroke="none"/></svg></span>
      <span class="min0">
        <span class="asset-video-name">${v ? esc(v.name) : t("noVideoFile")}</span>
        <span class="asset-video-meta">${v
          ? esc(v.size_text) + (v.duration ? " · " + fmtDuration(v.duration) : "")
          : ".mp4 / .mov"}</span>
      </span>
      <span class="chip ${d.meta.source ? "" : "bad"}">${d.meta.source ? esc(d.meta.source) : t("noMetadata")}</span>
    </div>
    <div class="asset-meta">
      <div class="asset-meta-label">${t("copySection")}</div>
      <div class="asset-tags">${(d.meta.tags || []).length
        ? d.meta.tags.map((t) => `<span class="tag-chip static">#${esc(t)}</span>`).join("")
        : `<span class="muted">${t("noTags")}</span>`}</div>
      <div class="asset-decl">${[
        d.meta.declarations && d.meta.declarations.original ? t("original") : "",
        d.meta.declarations && d.meta.declarations.ai_generated ? t("aiGenerated") : "",
        d.meta.category ? t("categoryPrefix", { name: categoryLabel(d.meta.category) }) : "",
        d.meta.schedule ? t("scheduledAt", { time: d.meta.schedule }) : "",
      ].filter(Boolean).map(esc).join(" · ") || "—"}</div>
    </div>
    <div class="asset-covers">${coverTiles}</div>`;
}

function renderCurrent() {
  const ep = currentEpisode();
  $("cur-name").textContent = ep ? (ep.title || ep.name)
    : state.root ? t("noEpisodesTitle") : t("noRootTitle");
  $("cur-path").textContent = ep ? ep.path
    : t("folderConvention");
  $("schedule-note").textContent = ep && ep.schedule
    ? t("scheduledAt", { time: ep.schedule })
    : t("notScheduled");
  renderAssets();
}

function loadDetail() {
  if (state.selectedId === null) {
    state.detailSeq += 1;
    state.detailPromise = null;
    state.detailPromiseKey = null;
    state.detail = null;
    state.detailValues = null;
    state.detailInitial = null;
    renderAssets();
    $("detail-content").innerHTML = `<div class="detail-empty"><p>${esc(t("noPlatformSelected"))}</p></div>`;
    return Promise.resolve();
  }
  const forId = state.selectedId;
  const forRoot = state.root;
  const key = `${forRoot}\0${forId}\0${lang}`;
  const seq = ++state.detailSeq;
  const promise = (async () => {
    const data = await api(`/api/episode?episode_id=${encodeURIComponent(forId)}`);
    if (seq !== state.detailSeq || state.selectedId !== forId || state.root !== forRoot) return;   // episode/workspace switched or superseded
    if (!data.ok) {
      toastError(data.message);
      if (!state.detail) {
        $("detail-content").innerHTML = `<div class="detail-empty"><p>${esc(t("noPlatformSelected"))}</p></div>`;
      }
      return;
    }
    state.detail = data;
    renderAssets();
    if (!state.detailPid || !state.platforms.find((p) => p.id === state.detailPid)) {
      const first = state.platforms.find((p) => state.included.has(p.id)) || state.platforms[0];
      state.detailPid = first ? first.id : null;
      state.detailValues = null;
      state.detailInitial = null;
    } else if (!detailDirty()) {
      state.detailValues = null;
      state.detailInitial = null;
    }
    if (state.detailPid && !state.detailValues) initDetailValues(state.detailPid);
    renderPlatforms();
    renderDetail();
  })();
  state.detailPromise = promise;
  state.detailPromiseKey = key;
  promise.finally(() => {
    if (state.detailPromise === promise) {
      state.detailPromise = null;
      state.detailPromiseKey = null;
    }
  });
  return promise;
}

/* Segmented control (fill mode) */
function bindSegmented(id, onChange) {
  const box = $(id);
  box.querySelectorAll("button").forEach((btn) =>
    btn.addEventListener("click", () => {
      box.querySelectorAll("button").forEach((b) => b.classList.toggle("active", b === btn));
      onChange(btn.dataset.value);
    }));
}
bindSegmented("seg-parallel", (v) => {
  state.parallel = v === "parallel";
  savePref("parallel", v);
});

/* ------------------------------------------------------------ actions */
async function refresh() {
  const seq = ++state.refreshSeq;
  const data = await api("/api/state");
  if (seq !== state.refreshSeq) return null;
  renderState(data);
  return data;
}

$("btn-refresh").addEventListener("click", async () => {
  await refresh();
  toast(t("refreshed"));
});
$("btn-choose").addEventListener("click", () => {
  const ed = $("root-editor");
  ed.classList.toggle("hidden");
  if (!ed.classList.contains("hidden")) $("root-input").focus();
});
/* Switching the workspace folder: when a previous folder is set
   and the path differs, a dialog asks whether to migrate its
   data — the checkbox starts checked; unchecking switches only.
   Cancelling changes nothing. */
let pendingRoot = "";
async function switchRoot(path, migrate) {
  const data = await api("/api/root", { path, migrate });
  if (!data.ok) return toastError(data.message);
  $("root-editor").classList.add("hidden");
  state.refreshSeq += 1;
  renderState(data);
  const m = data.migration;
  if (m) {
    const parts = [t("workspaceMigrated",
      { episodes: m.copied_episodes, files: m.copied_files })];
    if (m.skipped.length) parts.push(t("workspaceSkipped", { n: m.skipped.length }));
    const failed = Object.keys(m.failures).length;
    if (failed) parts.push(t("workspaceFailed", { n: failed }));
    toast(parts.join(" "), failed ? "error" : "success", 6000);
  } else {
    toast(t("scannedN", { n: data.episodes.length }), "success");
  }
}
let workspaceCloseTimer = null;
function requestRootSwitch(path) {
  if (!path || path === state.root) return;
  if (!state.root) return switchRoot(path, false);
  clearTimeout(workspaceCloseTimer);
  pendingRoot = path;
  $("workspace-intro").textContent = t("workspaceSwitchIntro", { to: path });
  const check = $("workspace-migrate-check");
  check.checked = true; // migrate by default; user may uncheck
  updateWorkspaceSub();
  $("workspace-backdrop").classList.remove("hidden");
  $("workspace-modal").classList.remove("hidden");
  requestAnimationFrame(() => $("workspace-modal").classList.add("open"));
}
function updateWorkspaceSub() {
  $("workspace-migrate-sub").textContent = $("workspace-migrate-check").checked
    ? t("workspaceMigrateSub", { from: state.root })
    : t("workspaceNoMigrateSub");
}
function closeWorkspaceModal() {
  clearTimeout(workspaceCloseTimer);
  $("workspace-modal").classList.remove("open");
  workspaceCloseTimer = setTimeout(() => {
    $("workspace-modal").classList.add("hidden");
    $("workspace-backdrop").classList.add("hidden");
  }, 240);
  pendingRoot = "";
}
$("workspace-migrate-check").addEventListener("change", updateWorkspaceSub);
$("workspace-cancel").addEventListener("click", closeWorkspaceModal);
$("workspace-backdrop").addEventListener("click", closeWorkspaceModal);
$("workspace-confirm").addEventListener("click", async () => {
  const path = pendingRoot;
  const migrate = $("workspace-migrate-check").checked;
  closeWorkspaceModal();
  if (path) await switchRoot(path, migrate);
});
$("btn-root-save").addEventListener("click", () =>
  requestRootSwitch($("root-input").value.trim()));
$("btn-settings-root").addEventListener("click", () => {
  if (typeof closeSettingsModalFn === "function") closeSettingsModalFn();
  const ed = $("root-editor");
  ed.classList.remove("hidden");
  $("root-input").focus();
  $("root-input").select();
});
$("root-input").addEventListener("keydown", (e) => {
  if (e.isComposing || e.keyCode === 229) return;
  if (e.key === "Enter") $("btn-root-save").click();
});
$("btn-sample").addEventListener("click", async () => {
  const data = await api("/api/make-sample", {});
  if (!data.ok) return toastError(data.message);
  $("root-editor").classList.add("hidden");
  state.refreshSeq += 1;
  renderState(data);
  toast(t("exampleLoaded"), "success");
});
$("btn-select-all").addEventListener("click", () => {
  state.platforms.forEach((p) => state.included.add(p.id));
  renderPlatforms();
});
$("btn-select-none").addEventListener("click", () => {
  state.included.clear();
  renderPlatforms();
});

let sheetCloseTimer = null;
function openSheet(title) {
  clearTimeout(sheetCloseTimer);
  $("sheet-title").textContent = title;
  $("sheet").classList.remove("hidden");
  requestAnimationFrame(() => $("sheet").classList.add("open"));
}
function closeSheet() {
  clearTimeout(sheetCloseTimer);
  $("sheet").classList.remove("open");
  sheetCloseTimer = setTimeout(() => $("sheet").classList.add("hidden"), 240);
}
$("btn-sheet-back").addEventListener("click", closeSheet);
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && !$("sheet").classList.contains("hidden") &&
      $("settings-modal").classList.contains("hidden")) closeSheet();
});
function showSheetSection(id) {
  ["progress-section", "links-card", "validate-card"].forEach((x) =>
    $(x).classList.toggle("hidden", x !== id));
  if (id !== "progress-section") {
    $("log-card").classList.add("hidden");
    $("progress-state").classList.add("hidden");
  }
}

$("btn-validate").addEventListener("click", async () => {
  if (state.selectedId === null) return toastError(t("nothingSelected"));
  const seq = ++state.validateSeq;
  const forId = state.selectedId;
  const forRoot = state.root;
  const data = await api("/api/validate",
    { episode_id: forId, platforms: selectedPlatforms() });
  if (seq !== state.validateSeq || state.selectedId !== forId || state.root !== forRoot) return;
  if (!data.ok) return toastError(data.message);
  const mark = { ok: "✓", warn: "!", error: "✗" };
  const checkDetails = new Set((data.checks || []).map((c) => c.detail || ""));
  const pf = (data.preflight_warnings || []).filter((w) => !checkDetails.has(w));
  const pfHtml = pf.length
    ? `<div class="preflight-warnings"><strong>${esc(t("preflightWarningsTitle"))}</strong>` +
      pf.map((w) => `<div class="preflight-item"><span>!</span><span>${esc(w)}</span></div>`).join("") +
      "</div>"
    : "";
  $("validate-result").innerHTML = pfHtml + '<div class="checks">' + data.checks.map((c) => `
    <div class="item"><span class="mark-${c.level}">${mark[c.level]}</span>
      <div class="min0"><strong>${esc(c.label)}</strong>
      ${c.detail ? `<div class="detail">${esc(c.detail)}</div>` : ""}</div></div>`).join("") + "</div>";
  showSheetSection("validate-card");
  openSheet(t("fileCheck"));
  const errors = data.checks.filter((c) => c.level === "error").length;
  const warns = data.checks.filter((c) => c.level === "warn").length;
  toast(errors ? t("fileCheckErrors", { e: errors, w: warns })
               : warns ? t("fileCheckWarns", { w: warns }) : t("noProblems"),
        errors ? "error" : "success");
});

/* Event delegation on #progress-cards so clicks are never lost across polls. */
$("progress-cards").addEventListener("click", async (e) => {
  const viewBtn = e.target.closest("[data-view]");
  if (viewBtn) {
    const data = await api("/api/view", { platform: viewBtn.dataset.view });
    toast(data.message, data.ok ? "" : "error");
    return;
  }
  const retryBtn = e.target.closest("[data-retry]");
  if (retryBtn && state.currentRunId) {
    const rid = state.currentRunId;
    const data = await api("/api/retry", { run_id: rid, platform: retryBtn.dataset.retry });
    if (!data.ok) return toastError(data.message);
    toast(t("retrying"));
    pollRun(rid);
  }
});

function _effectiveCardStatusKey(run, card) {
  const raw = card.status_key || STATUS_KEY_BY_TEXT[card.status];
  if (run.status !== "running" && raw === "running") return "failed";
  return raw;
}

function _runStructureKey(run) {
  return JSON.stringify({
    lang,
    id: run.id,
    status: run.status,
    error: run.error || "",
    warnings: run.warnings || [],
    platforms: (run.platforms || []).map((c) => ({
      id: c.id,
      status_key: _effectiveCardStatusKey(run, c),
      status: c.status,
      steps: c.steps,
      challenge: c.challenge ? {
        kind: c.challenge.kind,
        detail: c.challenge.detail,
        snapshot: c.challenge.snapshot,
        waiting: !!c.challenge.waiting,
      } : null,
      waiting: !!c.waiting,
      retry_refused: c.retry_refused ? c.retry_refused.message : null,
    })),
  });
}

function _updateWaitingCountdowns(run) {
  (run.platforms || []).forEach((card) => {
    const ch = card.challenge || null;
    const waiting = !!(card.waiting || (ch && ch.waiting));
    const waitKey = `${run.id}:${card.id}`;
    if (!waiting) {
      delete state.waitingSince[waitKey];
      return;
    }
    const timeoutS = Number((ch && ch.timeout_s) || 600);
    const startedMs = ch && ch.wait_started_at ? Date.parse(ch.wait_started_at) : NaN;
    if (!Number.isNaN(startedMs)) {
      state.waitingSince[waitKey] = startedMs;
    } else if (!state.waitingSince[waitKey]) {
      state.waitingSince[waitKey] = Date.now();
    }
    const elapsed = (Date.now() - state.waitingSince[waitKey]) / 1000;
    const remain = (ch && typeof ch.wait_remaining_s === "number")
      ? ch.wait_remaining_s
      : Math.max(0, timeoutS - elapsed);
    const codeEl = $("progress-cards").querySelector(`[data-wait-countdown="${CSS.escape(card.id)}"]`);
    if (codeEl) codeEl.textContent = t("waitingCountdown", { time: fmtCountdown(remain) });
  });
}

function renderRun(run) {
  state.currentRunId = run.id;
  $("progress-section").classList.remove("hidden");
  $("progress-title").textContent = run.episode_name || t("loginStatus");
  const time = run.finished_at ? run.finished_at.slice(11, 19) : "";
  $("progress-state").classList.remove("hidden");
  $("progress-state").textContent =
    run.status === "running"
      ? t("filling")
      : (time ? t("finishedAt", { time }) : (run.status === "error" ? t("statusFailed") : t("finishedAt", { time: "" })));
  $("btn-fill").disabled = run.status === "running";
  const runWarnEl = $("run-warnings");
  if (runWarnEl) {
    const rWarnings = [...(run.warnings || [])];
    if (run.error && !rWarnings.includes(run.error)) rWarnings.unshift(run.error);
    const warnKey = JSON.stringify(rWarnings);
    if (runWarnEl.dataset.warnKey !== warnKey) {
      runWarnEl.dataset.warnKey = warnKey;
      if (rWarnings.length) {
        runWarnEl.classList.remove("hidden");
        runWarnEl.innerHTML = rWarnings.map((w) =>
          `<div class="preflight-item"><span>!</span><span>${esc(w)}</span></div>`).join("");
      } else {
        runWarnEl.classList.add("hidden");
        runWarnEl.innerHTML = "";
      }
    }
  }
  const structKey = _runStructureKey(run);
  if (structKey !== state.lastRunRenderKey) {
    state.lastRunRenderKey = structKey;
    const mark = { done: "✓", skip: "–", fail: "✗" };
    $("progress-cards").innerHTML = (run.platforms || []).map((card) => {
      const p = state.platforms.find((x) => x.id === card.id) || { id: card.id, name: card.name };
      const skey = _effectiveCardStatusKey(run, card);
      const displayCard = skey !== card.status_key ? { ...card, status_key: skey } : card;
      const cls = skey === "pending" ? "done"
                : skey === "failed" ? "failed"
                : skey === "needs_human" ? "needs-human"
                : skey === "running" ? "running" : "";
      const ch = card.challenge || null;
      const waitKey = `${run.id}:${card.id}`;
      let challengeHtml = "";
      if (skey === "needs_human" || ch) {
        const kind = (ch && ch.kind) || "";
        const detail = (ch && ch.detail) || "";
        const snap = (ch && ch.snapshot) || "";
        const waiting = !!(card.waiting || (ch && ch.waiting));
        let waitingHtml = "";
        if (waiting) {
          const timeoutS = Number((ch && ch.timeout_s) || 600);
          const startedMs = ch && ch.wait_started_at ? Date.parse(ch.wait_started_at) : NaN;
          if (!Number.isNaN(startedMs)) {
            state.waitingSince[waitKey] = startedMs;
          } else if (!state.waitingSince[waitKey]) {
            state.waitingSince[waitKey] = Date.now();
          }
          const elapsed = (Date.now() - state.waitingSince[waitKey]) / 1000;
          const remain = (ch && typeof ch.wait_remaining_s === "number")
            ? ch.wait_remaining_s
            : Math.max(0, timeoutS - elapsed);
          waitingHtml = `<div class="challenge-waiting">
            <span>${esc(t("waitingAutoResume"))}</span>
            <code data-wait-countdown="${esc(card.id)}">${esc(t("waitingCountdown", { time: fmtCountdown(remain) }))}</code>
          </div>`;
        } else {
          delete state.waitingSince[waitKey];
        }
        const refusedMsg = card.retry_refused && card.retry_refused.message
          ? `<div class="challenge-detail">${esc(card.retry_refused.message)}</div>`
          : "";
        const hint = kind === "browser_unsupported"
          ? t("challengeBrowserUnsupportedHint")
          : t("challengeActionHint");
        challengeHtml = `<div class="challenge-box">
          <div class="challenge-head">
            ${kind ? `<span class="challenge-kind">${esc(challengeKindLabel(kind))}</span>` : ""}
          </div>
          ${waitingHtml}
          ${detail ? `<div class="challenge-detail">${esc(detail)}</div>` : ""}
          ${refusedMsg}
          ${snap ? `<div class="challenge-snap">${esc(t("challengeSnapshot", { name: snap }))}</div>` : ""}
          <div class="challenge-hint">${esc(hint)}</div>
          <div class="challenge-actions">
            <button class="btn outline small" data-view="${esc(card.id)}">${esc(t("viewTab"))}</button>
            <button class="btn primary small" data-retry="${esc(card.id)}">${esc(t("retryAfterVerify"))}</button>
          </div>
        </div>`;
      } else {
        delete state.waitingSince[waitKey];
      }
      return `
      <div class="platform-card ${cls}">
        <div class="head">
          ${avatar(p)}
          <span class="pname">${esc(pName(p) || loc(card, "name"))}</span>
          <span class="status ${esc(skey || "")}">${esc(statusLabel(displayCard))}</span>
          <span class="btns">
            <button class="btn ghost small" data-view="${esc(card.id)}">${t("view")}</button>
            <button class="btn ghost small" data-retry="${esc(card.id)}" ${skey === "running" ? "disabled" : ""}>${t("retry")}</button>
          </span>
        </div>
        ${challengeHtml}
        <div class="steps">${(card.steps || []).map((s) => `
          <div class="step ${s.status}">
            <span class="mark">${mark[s.status] || "•"}</span>
            <div class="min0">${esc(loc(s, "label"))}${s.status === "skip" ? t("skippedSuffix") : ""}
              ${s.note ? `<div class="note">${esc(s.note)}</div>` : ""}</div>
          </div>`).join("")}
        </div>
      </div>`;
    }).join("");
  } else {
    _updateWaitingCountdowns(run);
  }
  const logs = run.log || [];
  if ($("opt-debug").checked || logs.length) {
    $("log-card").classList.remove("hidden");
    const problems = logs.filter((l) => l.includes("✗")).length;
    $("log-summary").textContent =
      t("logSummary", { n: logs.length, p: problems });
    const logText = logs.join("\n");
    if ($("log-body").textContent !== logText) {
      $("log-body").textContent = logText;
    }
  }
  if (run.kind === "login" && run.status !== "running" &&
      state.loginToastShownFor !== run.id) {
    state.loginToastShownFor = run.id;
    const lines = Object.entries(run.login_results || {}).map(([pid, r]) => {
      const p = state.platforms.find((x) => x.id === pid);
      return `${p ? pName(p) : pid}: ${r.logged_in === null ? t("loginUnknown") : r.logged_in ? t("signedIn") : t("notSignedIn")}`;
    });
    if (lines.length) toast(lines.join("\n"), run.status === "error" ? "error" : "", 9000);
    else if (run.error) toastError(run.error);
  }
  const fillDoneKey = run.id + ":" + (run.finished_at || run.status);
  if (run.kind === "fill" && run.status !== "running" &&
      state.fillToastShownFor !== fillDoneKey) {
    state.fillToastShownFor = fillDoneKey;
    const keyOf = (c) => _effectiveCardStatusKey(run, c);
    const ok = (run.platforms || []).filter((c) => keyOf(c) === "pending").length;
    const nh = (run.platforms || []).filter((c) => keyOf(c) === "needs_human").length;
    const bad = (run.platforms || []).filter((c) => keyOf(c) === "failed").length;
    if (run.status === "error" && !ok && !nh && run.error) {
      toastError(run.error);
    } else if (nh) {
      toast(t("fillSummaryNeedsHuman", { ok, nh, bad }), "error", 8000);
    } else if (run.status === "error" && !bad) {
      toastError(run.error || t("statusFailed"));
    } else {
      toast(bad ? t("fillSummaryBad", { ok, bad }) : t("fillSummaryOk", { ok }),
            bad ? "error" : "success", 7000);
    }
  }
}

function pollRun(runId) {
  state.runId = runId;
  state.lastRunRenderKey = null;
  clearTimeout(state.pollTimer);
  const myGen = ++state.pollGen;
  let consecutiveErrors = 0;
  const tick = async () => {
    if (myGen !== state.pollGen) return;
    const data = await api(`/api/run?id=${encodeURIComponent(runId)}`);
    if (myGen !== state.pollGen) return;
    if (!data || !data.ok) {
      consecutiveErrors += 1;
      const retryable = !data || !!data.networkError;
      if (consecutiveErrors >= 5 || !retryable) {
        $("btn-fill").disabled = false;
        const pState = $("progress-state");
        if (pState && !pState.classList.contains("hidden")) {
          pState.textContent = t("statusFailed");
        }
        $("progress-cards").querySelectorAll(".platform-card.running").forEach((cardEl) => {
          cardEl.classList.remove("running");
          cardEl.classList.add("failed");
          const stEl = cardEl.querySelector(".status");
          if (stEl) {
            stEl.classList.remove("running");
            stEl.classList.add("failed");
            stEl.textContent = t("statusFailed");
          }
          const retryEl = cardEl.querySelector("[data-retry]");
          if (retryEl) retryEl.disabled = false;
        });
        toastError((data && data.message) || "Network error");
        return;
      }
      state.pollTimer = setTimeout(tick, 1200);
      return;
    }
    consecutiveErrors = 0;
    renderRun(data.run);
    if (data.run.status !== "running") {
      $("btn-fill").disabled = false;
      if (!$("history-block").classList.contains("hidden")) loadHistory();
      return;
    }
    state.pollTimer = setTimeout(tick, 600);
  };
  tick();
}

$("btn-fill").addEventListener("click", async () => {
  if (state.selectedId === null) return toastError(t("nothingSelected"));
  const platforms = selectedPlatforms();
  if (!platforms.length) return toastError(t("noPlatformToast"));
  if (!confirm(t("fillConfirm"))) return;
  const browserPayload = state.browser && state.browser.settings
    ? {
        engine: state.browser.settings.engine,
        identity: state.browser.settings.identity,
        pacing: state.browser.settings.pacing,
        cdp_url: state.browser.settings.cdp_url || "",
      }
    : undefined;
  const data = await api("/api/fill", {
    episode_id: state.selectedId, platforms,
    parallel: state.parallel, debug: $("opt-debug").checked,
    ...(browserPayload ? { browser: browserPayload } : {}),
  });
  if (!data.ok) return toastError(data.message);
  showSheetSection("progress-section");
  openSheet(t("fill"));
  pollRun(data.run_id);
});

$("btn-login").addEventListener("click", async () => {
  const platforms = selectedPlatforms();
  if (!platforms.length) return toastError(t("noPlatformToast"));
  const data = await api("/api/check-login", { platforms });
  if (!data.ok) return toastError(data.message);
  toast(t("checking"));
  showSheetSection("progress-section");
  openSheet(t("loginStatus"));
  pollRun(data.run_id);
});

/* ------------------------------------------------------------ report links */
$("btn-links").addEventListener("click", async () => {
  if (state.selectedId === null) return toastError(t("nothingSelected"));
  const forId = state.selectedId;
  const forRoot = state.root;
  const data = await api(`/api/links?episode_id=${encodeURIComponent(forId)}`);
  if (state.selectedId !== forId || state.root !== forRoot) return;
  if (!data.ok) return toastError(data.message);
  state.linksEpisodeId = forId;
  const links = data.links || {};
  $("links-form").innerHTML = state.platforms.map((p) => `
    <div class="link-row">
      ${avatar(p)}
      <span class="pname">${esc(pName(p))}</span>
      <input type="text" class="link-input" data-platform="${esc(p.id)}" spellcheck="false"
        placeholder="${esc(t("platformLinkPlaceholder", { name: pName(p) }))}" value="${esc((links[p.id] || {}).url || "")}">
    </div>`).join("");
  renderSavedLinks(links);
  showSheetSection("links-card");
  openSheet(t("publishLinks"));
});

function renderSavedLinks(links) {
  const entries = Object.entries(links || {});
  $("links-saved").innerHTML = entries.length
    ? entries.map(([pid, v]) => {
        const p = state.platforms.find((x) => x.id === pid);
        return `<div class="muted">${esc(p ? pName(p) : pid)}: 
          <a href="${esc(v.url)}" target="_blank" rel="noopener">${esc(v.url)}</a>
          (${esc((v.saved_at || "").replace("T", " ").slice(0, 19))})</div>`;
      }).join("")
    : `<p class="hint">${t("noLinks")}</p>`;
}

$("btn-links-save").addEventListener("click", async () => {
  const targetId = state.linksEpisodeId;
  if (targetId === null) return toastError(t("nothingSelected"));
  const links = {};
  $("links-form").querySelectorAll(".link-input").forEach((el) => {
    if (el.dataset.platform && el.value.trim()) links[el.dataset.platform] = el.value.trim();
  });
  const data = await api("/api/links", { episode_id: targetId, links, replace: true });
  if (!data.ok) return toastError(data.message);
  if (state.linksEpisodeId === targetId) {
    renderSavedLinks(data.links);
  }
  if (!$("history-block").classList.contains("hidden")) loadHistory();
  toast(t("saved"), "success");
});

/* ------------------------------------------------------------ log/history */
$("btn-copy-log").addEventListener("click", async () => {
  const ok = await copyText($("log-body").textContent);
  ok ? toast(t("copied"), "success") : toastError(t("copyFailed"));
});
$("btn-toggle-log").addEventListener("click", () => {
  const body = $("log-body");
  body.classList.toggle("hidden");
  $("btn-toggle-log").textContent = body.classList.contains("hidden") ? t("expand") : t("collapse");
});

async function loadHistory() {
  const data = await api("/api/history");
  const list = (data.history || []).slice(0, 20);
  $("history-list").innerHTML = list.length ? list.map((h) => {
    const when = (h.started_at || "").replace("T", " ").slice(0, 19);
    if (h.kind === "links") {
      return `<div class="history-item"><span class="when">${esc(when)}</span>
        · ${t("historyLinks")} · ${esc(h.episode_name || "")}
        <div class="summary">${t("nLinks", { n: Object.keys(h.links || {}).length })}</div></div>`;
    }
    const summary = (h.platforms || []).map((hp) => {
      const known = state.platforms.find((x) => x.id === hp.id);
      return `${known ? pName(known) : loc(hp, "name")} ${statusLabel(hp)}`;
    }).join(" · ");
    return `<div class="history-item"><span class="when">${esc(when)}</span>
      · ${t("historyFill")} · ${esc(h.episode_name || "")}
      <div class="summary">${esc(summary)}</div></div>`;
  }).join("") : `<p class="hint">${t("noRecords")}</p>`;
}
$("btn-history").addEventListener("click", async () => {
  await loadHistory();
  toast(t("refreshed"));
});
$("btn-history-toggle").addEventListener("click", () => {
  const block = $("history-block");
  block.classList.toggle("hidden");
  $("btn-history-toggle").textContent =
    block.classList.contains("hidden") ? t("history") : t("collapse");
  if (!block.classList.contains("hidden")) loadHistory();
});

/* ------------------------------------------------------------ platform detail drawer */
const getPath = (obj, key) => key.split(".").reduce((o, k) => (o == null ? o : o[k]), obj);

function fieldValue(pid, field) {
  const resolved = (state.detail && state.detail.resolved[pid]) || {};
  let v = getPath(resolved, field.key);
  if (field.key === "chapters") v = !!(v && String(v).trim());
  if (field.type === "toggle") return !!v;
  if (field.type === "chips") return Array.isArray(v) ? [...v] : [];
  if (field.type === "datetime") {
    if (!v) return "";
    const m = String(v).match(/(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2})/);
    return m ? `${m[1]}T${m[2]}` : "";
  }
  return v == null ? "" : String(v);
}

function initDetailValues(pid) {
  const p = state.platforms.find((x) => x.id === pid);
  if (!p || !state.detail) return;
  const draft = state.drafts[pid];
  if (draft && draft.values) {
    state.detailValues = draft.values;
    state.detailInitial = draft.initial;
    return;
  }
  state.detailValues = {};
  p.fields.forEach((f) => { if (f.type !== "cover") state.detailValues[f.key] = fieldValue(pid, f); });
  state.detailInitial = JSON.stringify(state.detailValues);
}

function stashDraft() {
  if (!state.detailPid || !state.detailValues) return;
  if (JSON.stringify(state.detailValues) !== state.detailInitial) {
    state.drafts[state.detailPid] =
      { values: state.detailValues, initial: state.detailInitial };
  } else {
    delete state.drafts[state.detailPid];
  }
}

function selectPlatform(pid) {
  if (!state.detail) {
    toast(t("loading"));
    state.detailPid = pid;
    const key = `${state.root}\0${state.selectedId}\0${lang}`;
    if (!state.detailPromise || state.detailPromiseKey !== key) {
      loadDetail();
    }
    return;
  }
  if (pid === state.detailPid) return;
  stashDraft();
  state.detailPid = pid;
  initDetailValues(pid);
  renderPlatforms();
  const refocused = $("platform-groups").querySelector(`.prow[data-pid="${CSS.escape(pid)}"]`);
  if (refocused) refocused.focus();
  renderDetail();
}

const detailDirty = () =>
  state.detailValues && JSON.stringify(state.detailValues) !== state.detailInitial;

function counterHtml(field, value) {
  if (!field.limit) return "";
  const n = [...String(value || "")].length;
  return `<span class="counter ${n > field.limit ? "over" : ""}" data-counter="${esc(field.key)}">${n} / ${field.limit}</span>`;
}

function coverSlotHtml(ratio) {
  const c = state.detail.assets.covers.find((x) => x.ratio === ratio);
  const pretty = ratio.replace("x", ":");
  if (c && c.url) {
    return `<figure class="cover-slot ratio-${ratio}">
      <img src="${esc(c.url)}" alt="${t("coverAlt", { ratio: pretty })}">
      <figcaption><span>${pretty}</span><span class="cover-name">${esc(c.name)}</span></figcaption>
    </figure>`;
  }
  return `<figure class="cover-slot ratio-${ratio} missing">
    <span class="cover-missing-icon"><svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="1.8"><rect x="3" y="5" width="18" height="14" rx="2.5"/><circle cx="9" cy="10" r="1.6"/><path d="m5 17 4.5-4.5 3 3L16 12l3 3"/></svg></span>
    <span class="cover-missing-text">${t("missingCoverFile", { ratio })}</span>
    <figcaption><span>${pretty}</span><span class="cover-name">${t("missing")}</span></figcaption>
  </figure>`;
}

function fieldHtml(p, f) {
  const v = state.detailValues[f.key];
  const head = `<div class="field-head"><label for="df-${esc(f.key)}">${esc(loc(f, "label"))}</label>
    ${counterHtml(f, v)}</div>`;
  const helpText = loc(f, "help");
  const help = helpText ? `<p class="field-help">${esc(helpText)}</p>` : "";
  if (f.type === "cover") {
    return `<div class="field"><div class="field-head"><label>${esc(loc(f, "label"))}</label></div>
      <div class="cover-slots">${f.ratios.map(coverSlotHtml).join("")}</div>${help}</div>`;
  }
  if (f.type === "text") {
    return `<div class="field">${head}
      <input type="text" id="df-${esc(f.key)}" data-field="${esc(f.key)}"
             value="${esc(v)}" placeholder="${esc(loc(f, "placeholder"))}" spellcheck="false">${help}</div>`;
  }
  if (f.type === "textarea") {
    return `<div class="field">${head}
      <textarea id="df-${esc(f.key)}" data-field="${esc(f.key)}" rows="${f.limit && f.limit <= 300 ? 3 : 5}"
        placeholder="${esc(loc(f, "placeholder"))}">${esc(v)}</textarea>${help}</div>`;
  }
  if (f.type === "chips") {
    const chips = v.map((tag) => `<span class="tag-chip">${f.key === "tags" && ["douyin","xiaohongshu","shipinhao","kuaishou","weibo","zhihu","tiktok","instagram"].includes(p.id) ? "#" : ""}${esc(tag)}
      <button type="button" data-remove-chip="${esc(tag)}" aria-label="${esc(t("removeChip", { t: tag }))}">×</button></span>`).join("");
    return `<div class="field">${head}
      <div class="chips-editor" data-chips="${esc(f.key)}">${chips}
        <input type="text" class="chip-input" data-chip-input="${esc(f.key)}"
               placeholder="${t("add")}" spellcheck="false">
      </div>${help}</div>`;
  }
  if (f.type === "select") {
    const opts = [...f.options];
    if (v && !opts.some((o) => o.value === v)) opts.push({ value: v, label: t("currentValue", { v: categoryLabel(v) }) });
    return `<div class="field field-row">
      <div class="field-main"><label for="df-${esc(f.key)}">${esc(loc(f, "label"))}</label>${help}</div>
      <div class="select-wrap"><select id="df-${esc(f.key)}" data-field="${esc(f.key)}">
        ${opts.map((o) => `<option value="${esc(o.value)}" ${o.value === v ? "selected" : ""}>${esc(loc(o, "label"))}</option>`).join("")}
      </select></div></div>`;
  }
  if (f.type === "toggle") {
    return `<div class="field field-toggle">
      <div class="min0"><label>${esc(loc(f, "label"))}</label>${help}</div>
      <span class="switch"><input type="checkbox" data-field="${esc(f.key)}" ${v ? "checked" : ""}><span class="track"></span></span>
    </div>`;
  }
  if (f.type === "datetime") {
    return `<div class="field field-row">
      <div class="field-main"><label for="df-${esc(f.key)}">${esc(loc(f, "label"))}</label>${help}</div>
      <input type="datetime-local" id="df-${esc(f.key)}" data-field="${esc(f.key)}" value="${esc(v)}"></div>`;
  }
  return "";
}


/* Fields grouped macOS Settings-style, inset grouped */
function groupedFieldsHtml(p) {
  const sectionKeyMap = {
    copy: "sectionCopy",
    cover: "sectionCover",
    declarations: "sectionDecl",
    decl: "sectionDecl",
    declaration: "sectionDecl",
    privacy: "sectionPrivacy",
    interaction: "sectionInteraction",
    options: "sectionOptions",
    settings: "sectionSettings",
    schedule: "sectionSchedule",
  };
  const bucket = (f) => {
    if (f.section) {
      const norm = String(f.section).trim().toLowerCase();
      return sectionKeyMap[norm] || f.section;
    }
    return f.type === "cover" ? "sectionCover"
      : f.type === "datetime" ? "sectionSchedule"
      : (f.type === "toggle" || f.key.startsWith("declarations") ||
         ["privacy", "save_permission", "chapters"].includes(f.key)) ? "sectionDecl"
      : "sectionCopy";
  };
  const baseOrder = [
    "sectionCopy", "sectionCover", "sectionDecl",
    "sectionPrivacy", "sectionInteraction", "sectionOptions",
    "sectionSettings", "sectionSchedule",
  ];
  const seen = new Set(baseOrder);
  const extraOrder = [];
  p.fields.forEach((f) => {
    const b = bucket(f);
    if (!seen.has(b)) { seen.add(b); extraOrder.push(b); }
  });
  return [...baseOrder, ...extraOrder].map((titleKey) => {
    const fs = p.fields.filter((f) => bucket(f) === titleKey);
    if (!fs.length) return "";
    const heading = (I18N[lang] && I18N[lang][titleKey]) || (I18N.en && I18N.en[titleKey]) || titleKey;
    return `<section class="form-section">
      <h3 class="form-section-title">${esc(heading)}</h3>
      <div class="form-group">${fs.map((f) => fieldHtml(p, f)).join("")}</div>
    </section>`;
  }).join("");
}

function renderDetailInclude() {
  const el = $("detail-include");
  if (!el || !state.detailPid) return;
  const on = state.included.has(state.detailPid);
  el.className = "include-pill " + (on ? "on" : "");
  el.textContent = on ? t("selectedCheck") : t("notSelectedPill");
}

function renderDetail() {
  const pid = state.detailPid;
  if (!state.detail || !pid) return;
  const p = state.platforms.find((x) => x.id === pid);
  const r = state.detail.readiness && state.detail.readiness[pid];
  if (!p || !r) return;
  if (!state.detailValues) initDetailValues(pid);
  if (!state.detailValues) return;
  const color = platformColor(p);
  const issues = r.issues.length
    ? `<div class="drawer-issues">${r.issues.map((i) =>
        `<div class="drawer-issue"><span class="mark-error">✗</span><span><strong>${esc(i.label)}</strong> · ${esc(i.note)}</span></div>`).join("")}</div>`
    : `<div class="drawer-ready">✓ ${t("ready")}</div>`;
  const preflightItems = [];
  const mw = (state.detail.media_warnings && state.detail.media_warnings[pid]) || [];
  mw.forEach((item) => {
    const msg = typeof item === "string" ? item : (item.detail || item.message || item.label || "");
    if (msg) preflightItems.push(msg);
  });
  const q = state.detail.quota && state.detail.quota[pid];
  if (q && typeof q === "object") {
    [...(q.blockers || []), ...(q.warnings || [])].forEach((item) => {
      const msg = typeof item === "string" ? item : (item.detail || item.message || item.label || "");
      if (msg) preflightItems.push(msg);
    });
  }
  const preflightHtml = preflightItems.length
    ? `<div class="preflight-warnings"><strong>${esc(t("preflightWarningsTitle"))}</strong>${preflightItems.map((m) =>
        `<div class="preflight-item"><span>!</span><span>${esc(m)}</span></div>`).join("")}</div>`
    : "";
  $("detail-content").innerHTML = `
    <div class="drawer-header" style="--brand:${color}">
      <div class="drawer-header-top">
        ${avatar(p, "avatar-lg")}
        <div class="min0">
          <div class="drawer-title">${esc(pName(p))}<span class="drawer-group">${esc(loc(p, "group"))}</span></div>
          <a class="drawer-url" href="${esc(p.upload_url)}" target="_blank" rel="noopener">${esc(p.upload_url.replace(/^https?:\/\//, ""))}</a>
          ${loc(p, "url_note") ? `<div class="drawer-url-note">${esc(loc(p, "url_note"))}</div>` : ""}
        </div>
      </div>
      <div class="drawer-header-meta">
        <button type="button" id="detail-include" class="include-pill"></button>
        ${r.ready ? `<span class="ready-badge ok">${t("ready")}</span>`
                  : `<span class="ready-badge bad">${t("nNeedAttention", { n: r.issues.length })}</span>`}
        ${state.detail.overrides.includes(pid) ? `<span class="ready-badge custom">${t("customCopy")}</span>` : `<span class="ready-badge pending">${t("sharedCopy")}</span>`}
        <span class="drawer-dirty hidden" id="detail-dirty">● ${t("unsaved")}</span>
      </div>
    </div>
    <div class="drawer-body">
      ${issues}
      ${preflightHtml}
      ${groupedFieldsHtml(p)}
    </div>
    <div class="drawer-footer">
      <button class="btn ghost" id="detail-revert">${t("revert")}</button>
      <button class="btn outline small" id="detail-copy">${t("copyTextBtn")}</button>
      <span class="spacer"></span>
      <button class="btn primary" id="detail-save">${t("save")}</button>
    </div>`;
  renderDetailInclude();
  $("detail-revert").addEventListener("click", () => {
    if (!state.detail) return;
    delete state.drafts[pid];
    state.detailValues = null;
    initDetailValues(pid);
    renderDetail();
    renderPlatforms();
    toast(t("reverted"));
  });
  $("detail-copy").addEventListener("click", async () => {
    const text = buildCopyText(pid, state.detailValues || {});
    if (!text) return toast(t("noCopy"));
    const ok = await copyText(text);
    ok ? toast(t("copied"), "success") : toastError(t("copyFailed"));
  });
  $("detail-include").addEventListener("click", () => {
    state.included.has(pid) ? state.included.delete(pid) : state.included.add(pid);
    renderDetailInclude(); renderPlatforms();
  });
  $("detail-save").addEventListener("click", saveDetail);
  bindDetailFields(p);
  updateDetailDirty();
}

function updateDetailDirty() {
  const dirty = detailDirty();
  const prow = document.querySelector(`.prow[data-pid="${CSS.escape(state.detailPid || "")}"]`);
  if (prow) {
    const line1 = prow.querySelector(".prow-line1");
    const existingDot = line1 && line1.querySelector(".draft-dot");
    if (dirty && line1 && !existingDot) {
      const dot = document.createElement("span");
      dot.className = "draft-dot";
      dot.title = t("unsaved");
      line1.appendChild(dot);
    } else if (!dirty && existingDot) {
      existingDot.remove();
    }
  }
  const badge = $("detail-dirty");
  if (badge) badge.classList.toggle("hidden", !dirty);
  const save = $("detail-save");
  if (save) save.disabled = !dirty || state.savingDetail;
}

function _refreshChipsInPlace(editorEl, p, key) {
  const arr = (state.detailValues && Array.isArray(state.detailValues[key])) ? state.detailValues[key] : [];
  const prefix = (key === "tags" && ["douyin","xiaohongshu","shipinhao","kuaishou","weibo","zhihu","tiktok","instagram"].includes(p.id)) ? "#" : "";
  const input = editorEl.querySelector("[data-chip-input]");
  editorEl.querySelectorAll(".tag-chip").forEach((n) => n.remove());
  arr.forEach((tag) => {
    const span = document.createElement("span");
    span.className = "tag-chip";
    span.appendChild(document.createTextNode(prefix + tag + " "));
    const rm = document.createElement("button");
    rm.type = "button";
    rm.dataset.removeChip = tag;
    rm.setAttribute("aria-label", t("removeChip", { t: tag }));
    rm.textContent = "×";
    span.appendChild(rm);
    editorEl.insertBefore(span, input);
  });
}

function bindDetailFields(p) {
  $("detail-content").querySelectorAll("[data-field]").forEach((el) => {
    const key = el.dataset.field;
    const field = p.fields.find((f) => f.key === key);
    el.addEventListener("input", () => {
      if (!state.detailValues) return;
      state.detailValues[key] = el.type === "checkbox" ? el.checked : el.value;
      const counter = $("detail-content").querySelector(`[data-counter="${CSS.escape(key)}"]`);
      if (counter && field.limit) {
        const n = [...String(el.value)].length;
        counter.textContent = `${n} / ${field.limit}`;
        counter.classList.toggle("over", n > field.limit);
      }
      updateDetailDirty();
    });
    el.addEventListener("change", () => {
      if (!state.detailValues) return;
      state.detailValues[key] = el.type === "checkbox" ? el.checked : el.value;
      updateDetailDirty();
    });
  });
  $("detail-content").querySelectorAll("[data-chips]").forEach((editor) => {
    const key = editor.dataset.chips;
    const field = p.fields.find((f) => f.key === key);
    const input = editor.querySelector("[data-chip-input]");
    editor.addEventListener("click", (e) => {
      const rmBtn = e.target.closest("[data-remove-chip]");
      if (!rmBtn || !state.detailValues) return;
      const cur = Array.isArray(state.detailValues[key]) ? state.detailValues[key] : [];
      state.detailValues[key] = cur.filter((x) => x !== rmBtn.dataset.removeChip);
      _refreshChipsInPlace(editor, p, key);
      updateDetailDirty();
      if (input) input.focus();
    });
    if (input) {
      input.addEventListener("keydown", (e) => {
        if (e.isComposing || e.keyCode === 229) return;
        if (!state.detailValues) return;
        if (!Array.isArray(state.detailValues[key])) state.detailValues[key] = [];
        if (e.key === "Enter" || e.key === "," || e.key === "，") {
          e.preventDefault();
          let val = input.value.trim();
          if (key === "tags") val = val.replace(/^#+/, "").trim();
          if (key === "mentions" || key === "collab") val = val.replace(/^@+/, "").trim();
          if (!val) return;
          if (field.max_items && state.detailValues[key].length >= field.max_items) {
            return toastError(t("maxItems", { label: loc(field, "label"), n: field.max_items }));
          }
          if (!state.detailValues[key].includes(val)) state.detailValues[key].push(val);
          input.value = "";
          _refreshChipsInPlace(editor, p, key);
          updateDetailDirty();
          input.focus();
        } else if (e.key === "Backspace" && !input.value && state.detailValues[key].length) {
          state.detailValues[key].pop();
          _refreshChipsInPlace(editor, p, key);
          updateDetailDirty();
          input.focus();
        }
      });
    }
  });
}

function buildCopyText(pid, values) {
  const resolved = (state.detail && state.detail.resolved && state.detail.resolved[pid]) || {};
  const title = (pid === "shipinhao" ? (values.short_title || resolved.title) : values.title) || "";
  const body = values.description || "";
  const lines = [title, body].map((s) => String(s || "").trim()).filter(Boolean);
  const tags = Array.isArray(values.tags) ? values.tags : [];
  if (tags.length) {
    lines.push(tags.map((tag) => "#" + String(tag).replace(/^#+/, "")).join(" "));
  }
  ["collection", "location", "playlist"].forEach((k) => {
    const v = String(values[k] || "").trim();
    if (v) lines.push(v);
  });
  ["mentions", "collab"].forEach((k) => {
    const arr = Array.isArray(values[k]) ? values[k] : [];
    if (arr.length) lines.push(arr.map((u) => "@" + String(u).replace(/^@+/, "")).join(" "));
  });
  if (Array.isArray(values.poll_options) && values.poll_options.length) {
    lines.push(values.poll_options.join(" / "));
  }
  return lines.join("\n\n");
}

async function saveDetail() {
  if (state.savingDetail || state.selectedId === null || !state.detailPid || !state.detailValues) return;
  const forEpisodeId = state.selectedId;
  const forRoot = state.root;
  const pid = state.detailPid;
  const savedSnapshot = JSON.stringify(state.detailValues);
  const values = { ...state.detailValues };
  if (values.schedule) values.schedule = values.schedule.replace("T", " ") + ":00";
  else if ("schedule" in values) values.schedule = null;
  state.savingDetail = true;
  updateDetailDirty();
  try {
    const data = await api("/api/platform-config",
      { episode_id: forEpisodeId, platform: pid, values });
    if (!data.ok) return toastError(data.message);
    if (state.selectedId !== forEpisodeId || state.root !== forRoot) {
      toast(data.note || t("saved"), "success", 5000);
      return;
    }
    state.detailSeq += 1;
    state.detail = data;
    if (state.detailPid === pid) {
      state.detailInitial = savedSnapshot;
      const unchangedDuringSave = JSON.stringify(state.detailValues) === savedSnapshot;
      if (unchangedDuringSave) {
        delete state.drafts[pid];
      } else if (state.drafts[pid]) {
        state.drafts[pid].initial = savedSnapshot;
      }
      toast(data.note || t("saved"), "success", 6000);
      if (unchangedDuringSave) renderDetail();
      else updateDetailDirty();
    } else {
      const stashed = state.drafts[pid];
      if (stashed && stashed.values && JSON.stringify(stashed.values) !== savedSnapshot) {
        stashed.initial = savedSnapshot;
      } else {
        delete state.drafts[pid];
      }
      toast(data.note || t("saved"), "success", 6000);
    }
    renderPlatforms();
    renderAssets();
  } finally {
    state.savingDetail = false;
    updateDetailDirty();
  }
}


/* ------------------------------------------------------------ browser engine settings & install */
function renderBrowserStatus(data) {
  if (!data) return;
  state.browser = data;
  const s = data.settings || {};
  const eng = s.engine || "camoucat";
  const ident = s.identity || "passthrough";
  const pac = s.pacing || "safe";
  const cdp = s.cdp_url || "";
  const autoRes = !!s.auto_resume;
  const eff = data.effective_engine || eng;
  const fb = data.fallback_reason || "";
  const cam = data.camoucat || {};
  const isFallback = !!(fb && eff !== eng);

  const engSel = $("set-browser-engine");
  if (engSel) engSel.value = eng;
  const cdpRow = $("row-cdp-url");
  if (cdpRow) cdpRow.classList.toggle("hidden", eng !== "cdp");
  const cdpInput = $("set-cdp-url");
  if (cdpInput && document.activeElement !== cdpInput) cdpInput.value = cdp;
  const identRow = $("row-camoucat-identity");
  if (identRow) identRow.classList.toggle("hidden", eng !== "camoucat");
  const identSeg = $("set-browser-identity");
  if (identSeg) identSeg.querySelectorAll("button").forEach((b) =>
    b.classList.toggle("active", b.dataset.value === ident));
  const rotWarn = $("identity-rotate-warn");
  if (rotWarn) rotWarn.classList.toggle("hidden", !(eng === "camoucat" && ident === "rotate"));
  const pacSeg = $("set-browser-pacing");
  if (pacSeg) pacSeg.querySelectorAll("button").forEach((b) =>
    b.classList.toggle("active", b.dataset.value === pac));
  const arBox = $("set-auto-resume");
  if (arBox) arBox.checked = autoRes;

  const effSub = $("browser-effective-sub");
  if (effSub) effSub.textContent = t("browserEffective", { engine: engineLabel(eff) });

  const camStatusEl = $("camoucat-install-status");
  if (camStatusEl) {
    if (cam.installed && cam.browser_fetched) {
      camStatusEl.textContent = t("camoucatReady", { version: cam.version || "ok" });
    } else if (!cam.python_ok) {
      camStatusEl.textContent = t("camoucatPythonTooOld");
    } else if (cam.installed && !cam.browser_fetched) {
      camStatusEl.textContent = t("camoucatBrowserMissing");
    } else {
      camStatusEl.textContent = t("camoucatNotInstalled");
    }
  }

  const bannerMsg = isFallback
    ? t("browserFallbackBanner", {
        configured: engineLabel(eng),
        reason: fallbackReasonLabel(fb),
        effective: engineLabel(eff),
      })
    : t("browserEffective", { engine: engineLabel(eff) });

  const statusCard = $("browser-status-banner");
  if (statusCard) {
    statusCard.classList.toggle("is-fallback", isFallback);
    statusCard.innerHTML = `<span>${esc(bannerMsg)}</span>`;
  }

  const mainBanner = $("browser-fallback-banner");
  if (mainBanner) {
    if (isFallback) {
      const canInstall = eng === "camoucat" && cam.python_ok && !(cam.installed && cam.browser_fetched);
      mainBanner.classList.remove("hidden");
      mainBanner.innerHTML = `<span>${esc(bannerMsg)}</span>
        <span class="btns">
          ${canInstall ? `<button type="button" class="btn primary small" id="btn-banner-install-camoucat">${esc(t("installCamoucat"))}</button>` : ""}
          <button type="button" class="btn outline small" id="btn-banner-browser-settings">${esc(t("browserSettingsBtn"))}</button>
        </span>`;
      const bInst = $("btn-banner-install-camoucat");
      if (bInst) bInst.addEventListener("click", () => {
        $("btn-settings").click();
        startCamoucatInstall();
      });
      const bSet = $("btn-banner-browser-settings");
      if (bSet) bSet.addEventListener("click", () => $("btn-settings").click());
    } else {
      mainBanner.classList.add("hidden");
      mainBanner.innerHTML = "";
    }
  }
}

async function loadBrowserStatus() {
  const seq = ++state.browserSeq;
  const data = await api("/api/browser");
  if (seq !== state.browserSeq) return;
  if (data && data.ok) renderBrowserStatus(data);
}

async function saveBrowserSetting(patch, successToast = "") {
  const seq = ++state.browserSeq;
  const data = await api("/api/browser", patch);
  if (seq !== state.browserSeq) return false;
  if (!data.ok) {
    toastError(data.message || data.error || "Failed");
    if (state.browser) renderBrowserStatus(state.browser);
    return false;
  }
  renderBrowserStatus(data);
  if (successToast) toast(successToast, "success");
  return true;
}

function pollInstallRun(runId) {
  state.installRunId = runId;
  clearTimeout(state.installPollTimer);
  const myGen = ++state.installPollGen;
  const btn = $("btn-install-camoucat");
  const box = $("camoucat-install-box");
  const logEl = $("camoucat-install-log");
  const stateEl = $("camoucat-install-state");
  if (box) box.classList.remove("hidden");
  if (btn) btn.disabled = true;
  if (stateEl) stateEl.textContent = t("installingCamoucat");
  let consecutiveErrors = 0;

  const tick = async () => {
    if (myGen !== state.installPollGen) return;
    const data = await api(`/api/run?id=${encodeURIComponent(runId)}`);
    if (myGen !== state.installPollGen) return;
    if (!data || !data.ok) {
      consecutiveErrors += 1;
      const retryable = !data || !!data.networkError;
      if (consecutiveErrors >= 5 || !retryable) {
        if (btn) btn.disabled = false;
        const errMsg = (data && data.message) || "Network error";
        if (stateEl) stateEl.textContent = t("installCamoucatFail", { error: errMsg });
        toastError(t("installCamoucatFail", { error: errMsg }));
        return;
      }
      state.installPollTimer = setTimeout(tick, 1200);
      return;
    }
    consecutiveErrors = 0;
    const run = data.run || {};
    if (logEl) {
      const text = (run.log || []).join("\n");
      if (logEl.textContent !== text) {
        logEl.textContent = text;
        logEl.scrollTop = logEl.scrollHeight;
      }
    }
    if (run.status !== "running") {
      if (btn) btn.disabled = false;
      const ok = run.status === "done";
      const err = (run.result && run.result.error) || "";
      if (stateEl) stateEl.textContent = ok ? t("installCamoucatDone") : t("installCamoucatFail", { error: err || "error" });
      await loadBrowserStatus();
      toast(ok ? t("installCamoucatDone") : t("installCamoucatFail", { error: err || "error" }),
            ok ? "success" : "error", 7000);
      return;
    }
    state.installPollTimer = setTimeout(tick, 600);
  };
  tick();
}

async function startCamoucatInstall() {
  const data = await api("/api/browser/install", { target: "camoucat" });
  if (!data.ok) return toastError(data.message || data.error || "Install failed");
  pollInstallRun(data.run_id);
}

/* ------------------------------------------------------------ settings (appearance / fill defaults) */
(function initSettings() {
  const mq = window.matchMedia("(prefers-color-scheme: dark)");

  /* ---- Theme: follows the system by default; a manual choice is remembered ---- */
  const applyTheme = (mode) => {
    document.documentElement.dataset.theme = mode;
    $("theme-cards").querySelectorAll(".theme-card").forEach((c) =>
      c.classList.toggle("active", c.dataset.themeValue === mode));
  };
  const savedTheme = loadPref("theme", "system");
  applyTheme(["light", "dark", "system"].includes(savedTheme) ? savedTheme : "system");
  $("theme-cards").querySelectorAll(".theme-card").forEach((card) =>
    card.addEventListener("click", () => {
      const mode = card.dataset.themeValue;
      applyTheme(mode);
      savePref("theme", mode);
      toast(mode === "system" ? t("followSystem")
        : mode === "dark" ? t("dark") : t("light"));
    }));
  /* System light/dark switch: in follow-system mode the CSS media query applies automatically */
  mq.addEventListener("change", () => {
    if (document.documentElement.dataset.theme === "system") applyTheme("system");
  });

  /* ---- Fill defaults: applied at startup; main-view changes are remembered too ---- */
  const setSegmented = (id, value) =>
    $(id).querySelectorAll("button").forEach((b) =>
      b.classList.toggle("active", b.dataset.value === value));
  const applyParallel = (v) => {
    state.parallel = v === "parallel";
    setSegmented("seg-parallel", v); setSegmented("set-parallel", v);
  };
  const applyDebug = (on) => {
    $("opt-debug").checked = on;
    $("set-debug").checked = on;
  };
  applyParallel(loadPref("parallel", "parallel") === "serial" ? "serial" : "parallel");
  applyDebug(loadPref("debug", "1") !== "0");
  $("set-parallel").querySelectorAll("button").forEach((b) =>
    b.addEventListener("click", () => { applyParallel(b.dataset.value); savePref("parallel", b.dataset.value); }));
  $("set-debug").addEventListener("change", (e) => {
    applyDebug(e.target.checked); savePref("debug", e.target.checked ? "1" : "0");
  });
  $("opt-debug").addEventListener("change", (e) => {
    $("set-debug").checked = e.target.checked;
    savePref("debug", e.target.checked ? "1" : "0");
  });

  /* ---- Glass opacity (macOS 27): controls --glass-a, persisted ---- */
  const glassSlider = $("set-glass");
  let glassSaveTimer = null;
  const applyGlass = (v) => {
    document.documentElement.style.setProperty("--glass-a", String(v / 100));
    if (glassSlider) glassSlider.value = String(v);
    const lab = $("glass-value");
    if (lab) lab.textContent = v <= 78 ? t("glassClearer") : v >= 112 ? t("glassOpaque") : t("glassStandard");
  };
  applyGlass(Math.min(130, Math.max(45, parseInt(loadPref("glass", "100"), 10) || 100)));
  if (glassSlider) {
    glassSlider.addEventListener("input", (e) => {
      applyGlass(parseInt(e.target.value, 10));
      clearTimeout(glassSaveTimer);
      glassSaveTimer = setTimeout(() => savePref("glass", e.target.value), 250);
    });
    glassSlider.addEventListener("change", (e) => {
      clearTimeout(glassSaveTimer);
      savePref("glass", e.target.value);
    });
  }

  /* ---- Browser engine controls + C8 auto-resume risk modal ---- */
  const engSel = $("set-browser-engine");
  if (engSel) engSel.addEventListener("change", () =>
    saveBrowserSetting({ engine: engSel.value }, t("saved")));
  const identSeg = $("set-browser-identity");
  if (identSeg) identSeg.querySelectorAll("button").forEach((b) =>
    b.addEventListener("click", () =>
      saveBrowserSetting({ identity: b.dataset.value }, t("saved"))));
  const pacSeg = $("set-browser-pacing");
  if (pacSeg) pacSeg.querySelectorAll("button").forEach((b) =>
    b.addEventListener("click", () =>
      saveBrowserSetting({ pacing: b.dataset.value }, t("saved"))));
  const saveCdp = () => {
    const inp = $("set-cdp-url");
    if (inp) saveBrowserSetting({ cdp_url: inp.value.trim() }, t("saved"));
  };
  const cdpSaveBtn = $("btn-cdp-save");
  if (cdpSaveBtn) cdpSaveBtn.addEventListener("click", saveCdp);
  const cdpInput = $("set-cdp-url");
  if (cdpInput) cdpInput.addEventListener("keydown", (e) => {
    if (e.isComposing || e.keyCode === 229) return;
    if (e.key === "Enter") { e.preventDefault(); saveCdp(); }
  });
  const installBtn = $("btn-install-camoucat");
  if (installBtn) installBtn.addEventListener("click", startCamoucatInstall);

  let autoResumeCloseTimer = null;
  const closeAutoResumeModal = (revertCheckbox = true) => {
    clearTimeout(autoResumeCloseTimer);
    $("auto-resume-modal").classList.remove("open");
    autoResumeCloseTimer = setTimeout(() => {
      $("auto-resume-modal").classList.add("hidden");
      $("auto-resume-backdrop").classList.add("hidden");
    }, 240);
    if (revertCheckbox) {
      const box = $("set-auto-resume");
      if (box) box.checked = !!(state.browser && state.browser.settings && state.browser.settings.auto_resume);
    }
  };
  const openAutoResumeModal = () => {
    clearTimeout(autoResumeCloseTimer);
    $("auto-resume-backdrop").classList.remove("hidden");
    $("auto-resume-modal").classList.remove("hidden");
    requestAnimationFrame(() => $("auto-resume-modal").classList.add("open"));
  };
  const arCheck = $("set-auto-resume");
  if (arCheck) arCheck.addEventListener("change", async () => {
    if (arCheck.checked) {
      arCheck.checked = false; // stays off until user explicitly confirms risk dialog
      openAutoResumeModal();
    } else {
      await saveBrowserSetting({ auto_resume: false }, t("autoResumeDisabled"));
    }
  });
  const arCancel = $("auto-resume-cancel");
  if (arCancel) arCancel.addEventListener("click", () => closeAutoResumeModal(true));
  const arBackdrop = $("auto-resume-backdrop");
  if (arBackdrop) arBackdrop.addEventListener("click", () => closeAutoResumeModal(true));
  const arConfirm = $("auto-resume-confirm");
  if (arConfirm) arConfirm.addEventListener("click", async () => {
    closeAutoResumeModal(false);
    const ok = await saveBrowserSetting(
      { auto_resume: true, accept_risk: true }, t("autoResumeEnabled"));
    if (!ok && arCheck) arCheck.checked = false;
  });

  /* ---- Language: English by default, choice persisted ---- */
  const langSeg = $("set-language");
  if (langSeg) langSeg.querySelectorAll("button").forEach((btn) =>
    btn.addEventListener("click", async () => {
      if (btn.dataset.value === lang) return;
      lang = btn.dataset.value === "zh" ? "zh" : "en";
      savePref("lang", lang);
      applyStaticI18n();
      if (state.browser) renderBrowserStatus(state.browser);
      const glass = $("set-glass");
      if (glass) glass.dispatchEvent(new Event("input"));
      await refresh();   // server-localized labels/notes in the new language
    }));

  /* ---- Selector calibration ---- */
  async function loadCalibration() {
    const body = $("calib-body");
    const summary = $("calib-snap-summary");
    if (!body) return;
    const seq = ++state.calibSeq;
    const data = await api("/api/snapshots");
    if (seq !== state.calibSeq) return;
    const snaps = (data && data.snapshots) || [];
    if (summary) summary.textContent = snaps.length ? t("calibCount", { n: snaps.length }) : t("calibHint");
    if (!snaps.length) {
      body.innerHTML = `<div class="settings-row"><span class="settings-sub">${esc(t("calibNone"))}</span></div>`;
      return;
    }
    body.innerHTML = snaps.slice(0, 6).map((s) => `
      <div class="settings-row">
        <div>
          <div class="settings-label">${esc(s.name)}</div>
          <div class="settings-sub">${esc((s.platform || "unknown") + (s.step ? " · " + s.step : ""))}</div>
        </div>
        <button class="btn ghost small" data-inspect-snap="${esc(s.name)}" data-inspect-plat="${esc(s.platform || "")}">${esc(t("calibInspect"))}</button>
      </div>`).join("") + `<div id="calib-result"></div>`;
    body.querySelectorAll("[data-inspect-snap]").forEach((btn) =>
      btn.addEventListener("click", async () => {
        const inspectSeq = ++state.calibInspectSeq;
        const snap = btn.dataset.inspectSnap;
        const plat = btn.dataset.inspectPlat || state.detailPid || "";
        const res = await api("/api/snapshots/inspect", { snapshot: snap, platform: plat || undefined });
        if (inspectSeq !== state.calibInspectSeq || seq !== state.calibSeq) return;
        if (!res.ok) return toastError(res.message);
        const resultEl = $("calib-result");
        if (!resultEl) return;
        const suggs = res.suggestions || {};
        const pid = res.platform || plat || "unknown";
        const entries = Object.entries(suggs);
        if (!entries.length) {
          resultEl.innerHTML = `<div class="settings-row"><span class="settings-sub">${esc(t("calibNoSuggestions", { platform: pid }))}</span></div>`;
          return;
        }
        resultEl.innerHTML = entries.map(([stepKey, cands]) => {
          const top = cands[0] ? cands[0].selector : "";
          const list = cands.slice(0, 3).map((c) => c.selector);
          return `<div class="settings-row">
            <div style="min-width:0;flex:1">
              <div class="settings-label">${esc(pid)} · ${esc(stepKey)}</div>
              <div class="settings-sub" style="word-break:break-all">${esc(top)}</div>
            </div>
            <button class="btn ghost small" data-apply-plat="${esc(pid)}" data-apply-step="${esc(stepKey)}" data-apply-sels="${esc(JSON.stringify(list))}">${esc(t("calibApply"))}</button>
          </div>`;
        }).join("") + `<div class="settings-row"><span></span><button class="btn ghost small" data-reset-plat="${esc(pid)}">${esc(t("calibReset"))}</button></div>`;
        resultEl.querySelectorAll("[data-apply-step]").forEach((applyBtn) =>
          applyBtn.addEventListener("click", async () => {
            const targetPlat = applyBtn.dataset.applyPlat;
            const stepKey = applyBtn.dataset.applyStep;
            const sels = JSON.parse(applyBtn.dataset.applySels || "[]");
            const saved = await api("/api/selectors", { platform: targetPlat, selectors: { [stepKey]: sels } });
            if (!saved.ok) return toastError(saved.message);
            toast(t("calibApplied", { step: `${targetPlat}.${stepKey}` }), "success");
          }));
        const resetBtn = resultEl.querySelector("[data-reset-plat]");
        if (resetBtn) {
          resetBtn.addEventListener("click", async () => {
            const targetPlat = resetBtn.dataset.resetPlat;
            const cleared = await api("/api/selectors", { platform: targetPlat, reset: true });
            if (!cleared.ok) return toastError(cleared.message);
            toast(t("calibResetDone", { platform: targetPlat }), "success");
          });
        }
      }));
  }
  const calibRefresh = $("btn-calib-refresh");
  if (calibRefresh) calibRefresh.addEventListener("click", loadCalibration);

  /* ---- Settings dialog open/close ---- */
  let settingsCloseTimer = null;
  const open = () => {
    clearTimeout(settingsCloseTimer);
    $("settings-modal").classList.remove("hidden");
    $("settings-backdrop").classList.remove("hidden");
    requestAnimationFrame(() => $("settings-modal").classList.add("open"));
    loadBrowserStatus();
    loadCalibration();
  };
  const close = () => {
    clearTimeout(settingsCloseTimer);
    $("settings-modal").classList.remove("open");
    settingsCloseTimer = setTimeout(() => {
      $("settings-modal").classList.add("hidden");
      $("settings-backdrop").classList.add("hidden");
    }, 240);
  };
  closeSettingsModalFn = close;
  $("btn-settings").addEventListener("click", open);
  $("settings-close").addEventListener("click", close);
  $("settings-backdrop").addEventListener("click", close);
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      if (!$("auto-resume-modal").classList.contains("hidden")) {
        closeAutoResumeModal(true);
      } else if (!$("settings-modal").classList.contains("hidden")) {
        close();
      }
    }
  });
})();

applyStaticI18n();
refresh();
