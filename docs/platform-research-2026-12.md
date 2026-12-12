# Platform upload features — research notes (2026-12)

Checked 2026-12-12 against official help/creator docs where available and
multiple 2025–2026 secondary sources otherwise. Confidence is noted where
sources conflict; uncertain limits are implemented as guidance, not hard blocks.

## Cross-platform changes (2025–2026)

- **2026-05, CN declaration labels**: China's CAC short-video labelling rules
  require Douyin, Kuaishou, WeChat Channels, Xiaohongshu, Bilibili, Weibo and
  others to offer six mandatory content labels at publish time: 含有虚构演绎内容 /
  含有AI生成内容 / 含有营销信息 / 内容为转载 / 内容为个人观点 / 无需标注.
  Names differ per platform （自主声明/创作声明/内容声明/作者声明/视频标注）.
  Integrate: yes — shared `declaration` select on all CN platforms except Xigua
  (its own multi-select declaration set; not modelled yet).
- **2025-12, Instagram hashtags**: app enforces 5 hashtags per post/Reel
  (was 30; Meta API docs still say 30). Integrate: yes — chips cap 5.
- **2025, TikTok hashtags**: reports of a 5-hashtag cap rolling out in-app,
  not confirmed universal. Integrate as guidance cap 5.
- **2025-06, Facebook**: all Facebook videos are shared as Reels; Page-video
  vs Reel feature boundaries (captions, playlists) are blurry in Meta docs.
  SRT captions on the Reels surface specifically: unconfirmed — field kept,
  fill is manual.
- **AI-content disclosure** is now a first-class field on TikTok, Instagram,
  YouTube (altered-content) and all CN platforms (via the six labels).
  Integrate: `ai_label` toggle (TikTok/Instagram) + CN declaration select.

## Per platform

### 抖音 Douyin
- 标题 ≤55 字 (web creator centre), 描述 ≤1000 字， 话题 ≤5 个 (must pick from
  suggestions; official activities consume one slot). Integrate: limits.
- 合集 (add/create at publish), 位置 POI, 定时 ≥2h ahead (upper bound 7/14
  days disputed). Integrate: collection, location.
- 自主声明 = six labels, mandatory. Integrate: declaration select.
- No SRT subtitle upload (in-editor smart captions only). Skip subtitles.

### 小红书 Xiaohongshu
- 标题 ≤20, 正文 ≤1000, 话题 ≤10 (pick real topics). Integrate: limits.
- 合集 (advanced options), 添加地点， @用户， 定时 1h–14d. Integrate.
- 原创声明 independent toggle + 内容类型声明 six labels. Integrate both.

### 视频号 WeChat Channels
- 短标题 6–16 字 with restricted character set. Already modelled.
- 合集 (name ≤10 字， immutable after creation), 位置， 原创声明 (gated
  accounts), 视频标注 six labels. Integrate.
- 添加链接： 公众号文章 / 小程序 / 微信小店. Integrate: linked_article.
- Description limit unconfirmed (~1000 reported). Not hard-coded.

### B站 Bilibili
- 标题 ≤80, 简介 ≤2000 (web), 标签 ≤10 (each ≤20 字）, 话题 ≤1 and immutable
  after posting, 分区 immutable after posting. Integrate: topic field + note.
- 类型 自制/转载， 转载来源 mandatory when 转载. Integrate: source.
- 合集 (create ≤20 字）, 创作声明 six labels, immutable once added. Integrate.
- CC字幕 SRT/ASS uploaded after approval in subtitle manager; 允许观众投稿字幕
  toggle at投稿. Integrate: subtitles + audience_subtitles (manual step).
- 定时 ≥2h; upper bound 15/30 days disputed. Not hard-coded.

### 快手 Kuaishou
- 文案 model differs app vs web; 话题 hard cap reported 3–4. Integrate cap 4
  as guidance. 合集， 位置， 作者声明 six labels. Integrate.

### 微博 Weibo
- 正文 ≤2000, 视频标题 6–30 字 separate field. Integrate title.
- 超话 entry, 投票 ≤8 options, 视频合集， 位置， 内容声明 six labels
  (default 个人观点）, independent 原创声明. Integrate.
- 定时 is quota-based (VIP tiers). Field kept; quota not modelled.

### 知乎 Zhihu
- 视频标题 5–50, 简介 ≤300, 领域 single-select, 话题 binding, 原创/转载，
  视频标注 six labels. Integrate: domain, originality, declaration.
- 专栏 is articles-only, not video. Skip. Video scheduling experimental. Skip.

### 西瓜视频 Xigua
- 标题 guidance ≤30 (input box reportedly ≤100). Keep 30.
- 话题 ≤5, 分类， 合集， 原创声明 (revenue prerequisite), 同步抖音 toggle.
  Integrate. Its declaration set differs (multi-select ≤3); not modelled.
- SRT import claims only from SEO sites. Skip subtitles.

### YouTube
- Title 100, description 5000, tags 500 chars total, hashtags >60 ignored.
  Integrate description limit.
- Category: 1 of 15 assignable. Made-for-kids yes/no required every upload.
  License: Standard or CC BY. Playlist add/create at upload. Integrate all.
- Chapters in description: first 00:00, ≥3 timestamps, ascending, ≥10s each.
  Integrate: validation step.
- Captions file per language (.srt etc.), end screens/cards in Studio.
  Integrate: subtitles field + end-screen reminder step.
  Sources: support.google.com/youtube/answer/2797468 (license),
  /answer/2734698 (caption files).

### TikTok
- Caption 4000 native / 2200 via API. Keep 2200 (web upload path).
- Comment/Duet/Stitch toggles per post. Branded-content disclosure:
  Your brand and/or paid partnership; branded post cannot be private.
  AI-generated label. Playlist (eligibility-gated). Cover frame + text.
  Integrate toggles/selects/playlist/ai_label.

### X
- 280 weighted chars (Premium 25,000). Thread: no documented maximum.
  Alt text 1000 chars, images only. Poll 2–4 options ≤25 chars, 5min–7days,
  no media on poll post. Integrate: thread split validation, alt_text,
  poll_options + poll_duration.

### Instagram
- Caption 2200, hashtags 5 (2025-12, see above), collab invite (cap 3 in
  Meta API reference vs 5 in scheduler docs — use 3), 1 location, cover
  frame or upload, product tags ≤30 (requires approved Shop; app-only),
  @mentions ≤20. Integrate: collab, location, mentions, product-tag reminder.

### Facebook
- Hashtags: no published cap; Meta guidance ≤5. Playlist (Page/pro accounts
  via Business Suite). Captions auto-generated; SRT for Page video
  (`name.en_US.srt`), Reels surface unconfirmed. Crossposting Page↔Page and
  IG→FB sharing. Integrate: tags cap 5 guidance, playlist, subtitles,
  crosspost toggle.

## Not integrated, and why

- Xigua multi-select declaration set, Weibo scheduling quotas, Bilibili
  level-2 category list (runtime-fetch territory), Zhihu column (articles
  only), subtitle upload on CN platforms other than Bilibili (no such entry),
  TikTok custom cover upload (region/account dependent, unconfirmed).
