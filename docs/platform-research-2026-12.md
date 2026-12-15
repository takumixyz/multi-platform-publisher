# Platform upload features — research notes (2026-12)

Checked 2026-12-12 and re-audited 2026-12-15 against official help/creator docs
where available and multiple 2025–2026 secondary sources otherwise. Confidence
is noted where sources conflict; uncertain limits are implemented as guidance
warnings, not hard blocks. All new platform fields are opt-in (unset = skip,
keeping platform defaults); AI disclosures remain strictly opt-in (default off).

## Cross-platform changes (2025–2026)

- **2025-09 & 2026-05, CN AIGC & six mandatory declaration labels**: China's
  AIGC labelling rules (GB 45438-2025, effective 2025-09-01) and CAC
  short-video rules require Douyin, Kuaishou, WeChat Channels, Xiaohongshu,
  Bilibili, Weibo, Zhihu, and Xigua to provide content declarations at publish
  time (`含有虚构演绎内容` / `含有AI生成内容` / `含有营销信息` / `内容为转载` /
  `内容为个人观点` / `无需标注`; Weibo uses `内容由AI生成`).
  Integrated: single-select `declaration` across CN platforms (Weibo uses
  `内容由AI生成`), multi-select `content_declarations` on Bilibili (≤6) and
  Xigua (≤3), and opt-in `declarations.ai_generated` toggles everywhere.
- **2025-12, Instagram hashtags**: app enforces 5 hashtags per post/Reel
  (was 30; Meta API docs still say 30). Integrated: `tags` max 5 + combined
  inline `#hashtag` validation warning.
- **2025, TikTok hashtags & commercial disclosure**: 5-hashtag guidance cap;
  commercial disclosure uses two independent checkboxes (`Your brand` /
  `brand_organic` and `Branded content` / `branded_content`, where `Branded
  content` cannot be combined with `Only you` / private visibility); comments,
  duet, and stitch are boolean toggles. Integrated with backward-compatible
  string parsing for existing `publish.json` files.
- **2025-06, Facebook Reels unification**: all Facebook videos are shared as
  Reels (natural web upload lifted the 90s cap; title ≤255, Reels caption
  ≤2200). Integrated: title/description limits + Reels P1 fields.
- **AI-content disclosure**: first-class opt-in fields on YouTube
  (`altered_content` -> `containsSyntheticMedia`), TikTok/Instagram/Facebook
  (`ai_label`), and all CN platforms (`declarations.ai_generated` /
  `declaration`). Default off everywhere.
- **Visibility / privacy across CN & global platforms**: added opt-in `privacy`
  to all 8 CN platforms + updated `PlatformDef.privacy_labels` (YouTube adds
  `Visibility` / `公开范围`, TikTok adds `Who can watch`).
- **Explicit UI grouping (`FieldDef.section`)**: every field declares
  `section` ∈ `{copy, cover, declaration, schedule}` so Web UI and Flutter
  detail panels group fields identically.
- **Preflight media & quota checks**: `publisher/media_probe.py` checks file
  size, duration, codec, 10-bit pixel format, and filename length via optional
  `ffprobe` (graceful degradation when missing); `publisher/quota_guard.py`
  checks `history.json` / `cooldowns.json` for active cooldowns, 30-minute
  failure bursts (≥3), and 24-hour duplicate fills.

## Per platform

### 抖音 Douyin
- URL: `https://creator.douyin.com/creator-micro/content/upload`
- Title hard cap 55 chars with web **30-char recommended warning**; description
  ≤1000; topics ≤5.
- Covers: `4x3` + `3x4` with `cover_strict=False` (portrait 3:4 primary,
  landscape 4:3/16:9).
- P1 fields: `privacy` (`谁可以看`), `collab` (≤5), `mentions`,
  `sync_toutiao`, `sync_xigua`, `collection`, `location`, `declaration`,
  `declarations.ai_generated` (opt-in), `save_permission`, `chapters`,
  `schedule` (typical window +2h to +15d).
- Media preflight: ≤4 GB standard / 8 GB cap, ≤15 min standard / 60 min cap.

### 小红书 Xiaohongshu
- URL upgraded to `https://creator.xiaohongshu.com/publish/publish?from=menu&target=video`
  (replaces `?source=official` which could land on the image/text tab).
- Title ≤20, body ≤1000, topics ≤10, cover `3x4` strict.
- P1 fields: `privacy` (`谁可以看`), `save_permission`, `collab`, `mentions`,
  `collection`, `location`, `declaration`, `declarations.ai_generated` (opt-in),
  `declarations.original`, `schedule` (typical window +1h to +14d).
- Media preflight: ≤10 GB, ≤5 min standard / 15 min cap.

### 视频号 WeChat Channels
- URL: `https://channels.weixin.qq.com/platform/post/create`
- Short title **6–16 chars** (both `<6` and `>16` now validated), description
  **≤1000 chars**.
- Cover ratios corrected to **`6x7` (1080×1260) / `16x9` (1080×608)** with
  `cover_strict=False` (replaces outdated `3x4`).
- `linked_article` updated to note Official Account articles, Mini Programs,
  and WeChat Shop links; `collection` ≤10 chars.
- P1 fields: `privacy`, `allow_comments`, `allow_danmaku`, `save_permission`,
  `declaration`, `declarations.ai_generated` (opt-in), `declarations.original`
  (warns if paired with private visibility), `schedule`.
- Media preflight: **hard ≤2 GB, ≤60 min**, `.mp4`/`.mov`.

### B站 Bilibili
- URL: `https://member.bilibili.com/platform/upload/video/frame`
- Title ≤80, description ≤2000, tags ≤10 (single tag >20 chars warned),
  topic ≤1 (immutable after posting).
- Categories: added **`鬼畜` (`tid=119`)**, kept **`资讯` (`tid=202`)**,
  exported `BILI_CATEGORY_TIDS`, added optional `sub_category` (level-2 name
  or numeric `tid`).
- Dual covers: **`16x9` (web player) + `4x3` (mobile feed)**.
- P1 fields: `dynamic` (≤233), `privacy`, `no_reprint`, `commercial` (warns if
  combined with `schedule`), `allow_comments`, `allow_danmaku`, `declaration`
  (single select), `content_declarations` (multi-select ≤6),
  `declarations.ai_generated` (opt-in), `subtitles`, `audience_subtitles`,
  `source` (warns if `type == "转载"` and empty), `schedule` (typical +2h to +15d).
- Media preflight: ≤16 GB, ≤10h, **filename ≤80 chars** (prevents code 21104).

### 快手 Kuaishou
- URL: `https://cp.kuaishou.com/article/publish/video`
- Relaxed `title_limit` from 50 to **2000** (matching web `作品描述` long
  description) and added `description` (≤2000); topics ≤4; cover `3x4` flexible.
- P1 fields: `domain`, `collab`, `privacy`, `allow_comments`,
  `save_permission`, `collection`, `location`, `declaration`,
  `declarations.ai_generated` (opt-in), `declarations.original`, `schedule`
  (typical +15m to +7d).
- Media preflight: ≤4 GB standard / 8 GB cap, ≤15 min standard / 30 min cap.

### 微博 Weibo
- URL fixed to **`https://creator.weibo.com`** (replacing invalid `studio.weibo.com`).
- `topic_format` set to **`"#{tag}#"`** so topics include the required trailing `#`.
- `declaration` AI option aligned to **`"内容由AI生成"`** plus opt-in
  `declarations.ai_generated`.
- Title ≤30 (optional), body ≤2000, poll ≤8 options, cover `16x9` flexible.
- P1 fields: `channel`, `super_topic`, `collection`, `location`, `privacy`,
  `allow_comments`, `allow_repost`, `declarations.original`, `schedule`
  (≤14d web; VIP quota 4/12/20 noted in help).

### 知乎 Zhihu
- URL upgraded to direct **`https://www.zhihu.com/zvideo/upload`**.
- Title **5–50 chars** (`<5` now validated), description ≤300, cover `16x9` flexible.
- P1 fields: `bind_question` (link to Zhihu question), `source` (repost source),
  `domain`, `originality`, `privacy`, `commercial`, `allow_comments`,
  `save_permission`, `declaration`, `declarations.ai_generated` (opt-in).
- Media preflight: >100 KB, ≤20 GB, ≤4h.

### 西瓜视频 Xigua Video
- URL kept at `https://studio.ixigua.com` (noting integration into Douyin
  Creator Center).
- Title ≤30, tags ≤5, cover `16x9` (warns when `sync_douyin` is enabled without
  a `3x4` vertical cover).
- P1 fields: `douyin_title` (≤30), `privacy`, multi-select
  `content_declarations` (**≤3**), `declarations.ai_generated` (opt-in),
  `declarations.original`, `sync_douyin`, `sync_toutiao`, `commercial`,
  `collection`, `schedule` (≤14d).

### YouTube
- URL: `https://studio.youtube.com`
- `privacy_labels` includes **`Visibility`** / **`公开范围`** (fixes mismatch
  with Studio Step 4).
- `subtitles` help fixed: SRT/VTT can be uploaded directly in Step 2 (Video
  elements).
- `tags` combined character length validated against **500-char limit**.
- Title ≤100, description ≤5000, chapters validated (start `00:00`, ≥3,
  ascending, ≥10s apart), cover `16x9`.
- P1 fields: `language`, `age_restricted`, **`altered_content`** (opt-in
  synthetic/AI disclosure), `paid_promotion`, `auto_chapters`, `allow_remix`,
  `comments_mode`, `premiere`, `playlist`, `yt_category`, `made_for_kids`,
  `license`, `privacy`, `schedule`.
- Media preflight: ≤256 GB, ≤15 min unverified warning / ≤12h verified.

### TikTok
- URL: `https://www.tiktok.com/tiktokstudio/upload`
- `privacy_labels` includes **`Who can watch`**.
- `allow_comments`, `allow_duet`, `allow_stitch`, `brand_organic`, and
  `branded_content` modelled as boolean toggles (with backward-compatible string
  parsing for existing `publish.json` files).
- **Conflict validation**: `branded_content=True` conflicts with private /
  `Only you` / `仅自己可见` visibility (hard error).
- **Schedule bounds validation**: enforces **+15 minutes to +10 days**.
- Body ≤2200, topics ≤5, cover `3x4` flexible.
- P1 fields: `location`, `playlist`, `brand_organic`, `branded_content`,
  `ai_label` (opt-in), `copyright_check`, `auto_captions`, `privacy`, `schedule`.

### X
- URL: `https://x.com/compose/post` (noting `studio.x.com` for long video /
  custom thumbnails).
- **Weighted character count** (`x_weighted_len`): CJK/full-width/Emoji = **2**,
  any `http(s)://` URL with domain = **23**, standard Latin = **1**; cap 280
  (or `x_char_limit` for Premium; thread split uses weighted length).
- **Poll vs media conflict**: setting `poll_options` on an episode with a video
  fails validation (hard error).
- **Media preflight**: **forbids HEVC / H.265** codec; soft warns >512 MB or
  >140s (free-tier limits).
- P1 fields: `community`, `video_title`, `subtitles` (Media Studio),
  `reply_setting`, `sensitive_media`, `alt_text` (≤1000), `poll_options` (2–4,
  ≤25 chars), `poll_duration`, `thread`, `schedule`.

### Instagram
- URL: `https://www.instagram.com` (noting `business.facebook.com` for desktop
  scheduling up to 75 days).
- Body ≤2200, hashtags **≤5** (2025-12 cap; also warns if caption `#hashtags` +
  `tags` exceed 5), cover `3x4` (2025-01 portrait grid), `collab` ≤5 (web/App;
  Graph API limit is 3), `mentions` ≤20.
- P1 fields: `alt_text` (≤1000), `trial_reel`, `hide_likes`,
  `turn_off_comments`, `paid_partnership`, `crosspost`, `allow_remix`,
  `share_to_feed`, `ai_label` (opt-in), `schedule` (≤75d enforced), plus
  `product_tags` reminder.
- Media preflight: ≤4 GB, Reels ≤3 min (warns >90s for non-follower reach).

### Facebook
- URL: `https://business.facebook.com` (unified Reels flow, supports Save as Draft).
- Added caps: **title ≤255**, **Reels description ≤2200**; tags ≤5; cover `3x4`
  flexible.
- P1 fields: `collab`, `restricted_audience`, `branded_content`, `ai_label`
  (opt-in, Made with AI), `auto_captions`, `allow_remix`, `playlist`,
  `subtitles`, `crosspost`, `schedule`.
