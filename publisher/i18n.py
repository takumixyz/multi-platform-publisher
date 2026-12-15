"""Bilingual (en/zh) labels and messages for the Python web UI.

Canonical values stored in publish.json stay Chinese where the
platforms themselves use Chinese (categories, declaration options,
privacy choices, ...); only their *display labels* are translated
here. ``en_label`` maps a Chinese display string to English; unknown
strings (the user's own text) pass through unchanged.

Language codes: "en" and "zh". Anything else normalizes to "en" for
the web UI; library functions that predate i18n default to "zh" so
existing callers and tests keep their exact strings.
"""
from __future__ import annotations

import re


def norm_lang(lang) -> str:
    return "zh" if str(lang or "").lower().startswith("zh") else "en"


def pick(lang, zh: str, en: str) -> str:
    """One message, two languages: pick(lang, '中文', 'English')."""
    return zh if norm_lang(lang) == "zh" else en


# Run-card statuses: canonical key -> display text per language.
STATUS_TEXT = {
    "running": {"zh": "填写中", "en": "Filling"},
    "pending": {"zh": "待发布", "en": "Ready to publish"},
    "failed": {"zh": "失败", "en": "Failed"},
    "needs_human": {"zh": "需要人工处理", "en": "Needs human"},
}
# Reverse map for history records written before status_key existed.
STATUS_KEY_BY_TEXT = {v["zh"]: k for k, v in STATUS_TEXT.items()}

AUTO_RESUME_WAIT_ZH = "等待你完成验证（完成后自动继续）"
AUTO_RESUME_WAIT_EN = (
    "Waiting for you to finish verification (will continue automatically)"
)


def status_text(key: str, lang) -> str:
    return STATUS_TEXT[key][norm_lang(lang)]


# Chinese display string -> English. Covers platform names/groups,
# step labels, field labels/help/placeholders, option and category
# labels, and url notes (see platforms.public_platforms).
LABEL_EN = {
    # platforms / groups
    "抖音": "Douyin", "小红书": "Xiaohongshu", "视频号": "WeChat Channels",
    "B站": "Bilibili", "快手": "Kuaishou", "微博": "Weibo", "知乎": "Zhihu",
    "西瓜视频": "Xigua Video", "国内": "China", "海外": "International",
    "入口待校准": "Entry point to verify",
    "进站后点「发视频」": "Open, then tap “Post video”",
    "进站后点「发布视频」": "Open, then tap “Publish video”",
    "创建 → 上传视频": "Create → Upload video",
    "创建 → 帖子/Reels": "Create → Post/Reel",
    "内容 → 创建 Reel/帖子": "Content → Create Reel/post",
    # steps / fields
    "上传视频": "Upload video", "标题": "Title", "简介": "Description",
    "话题": "Topics", "封面": "Cover",
    "封面（横 4:3 + 竖 3:4）": "Cover (landscape 4:3 + portrait 3:4)",
    "合集": "Collection", "合集名称": "Collection name", "位置": "Location",
    "自主声明": "Content declaration", "AI 生成标注": "AI-generated label",
    "保存权限": "Save permission", "定时发布": "Schedule",
    "视频章节": "Chapters", "视频章节 · 智能生成": "Chapters · auto-generate",
    "正文": "Text", "@用户": "Mentions (@)", "@提及": "Mentions (@)",
    "内容类型声明": "Content declaration", "原创声明": "Original declaration",
    "短标题": "Short title", "关联公众号文章": "Linked article",
    "视频标注": "Content label", "类型": "Type", "分区": "Category",
    "标签": "Tags", "话题活动": "Topic activity", "转载来源": "Source (repost)",
    "字幕文件": "Subtitles", "字幕文件路径": "Subtitle file path",
    "允许观众投稿字幕": "Audience subtitles", "创作声明": "Content declaration",
    "创作声明 · 含 AI 生成内容": "Content declaration · contains AI-generated content",
    "自主声明 · 含 AI 生成内容": "Content declaration · contains AI-generated content",
    "作者声明": "Content declaration", "视频标题": "Video title",
    "超话": "Super topic", "超话名称": "Super topic name",
    "投票选项": "Poll options", "内容声明": "Content declaration",
    "领域": "Domain", "原创/转载": "Original or repost",
    "同步到抖音": "Sync to Douyin", "说明": "Description",
    "说明 / 文案": "Caption", "文案": "Caption",
    "自定义缩略图": "Custom thumbnail", "播放列表": "Playlist",
    "播放列表名称": "Playlist name", "类别": "Category",
    "面向儿童": "Made for kids", "许可": "License",
    "片尾画面/信息卡": "End screen & cards", "隐私": "Privacy",
    "允许评论": "Allow comments", "允许合拍": "Allow duet",
    "允许拼接": "Allow stitch", "商业内容披露": "Branded content",
    "AI 生成标签": "AI-generated label", "AI 标签": "AI-generated label",
    "图片替代文本": "Alt text", "投票时长": "Poll duration",
    "长文拆串": "Post as thread", "合作者邀请": "Collaborators",
    "商品标签": "Product tags", "跨平台发布/交叉发布": "Crosspost",
    "标题 / 描述": "Title / description", "描述": "Description",
    "文章链接": "Article link", "环境": "Environment",
    "需要人工处理": "Needs human",
    AUTO_RESUME_WAIT_ZH: AUTO_RESUME_WAIT_EN,
    # P1 platform parity steps / fields / labels
    "谁可以看": "Who can watch",
    "可见范围": "Visibility",
    "公开范围": "Visibility",
    "鬼畜": "MAD / Remix",
    "Media Studio 标题": "Media Studio title",
    "SRT 字幕文件": "SRT subtitle file",
    "Shorts 混剪权限": "Shorts remixing",
    "二级分区 / TID": "Subcategory / TID",
    "二级分区名或 TID": "Subcategory name or TID",
    "修改或合成的内容": "Altered or synthetic content",
    "允许弹幕": "Allow danmaku",
    "允许混剪/二创": "Allow remixing",
    "允许自动生成章节": "Allow automatic chapters",
    "允许转发": "Allow reposts",
    "关闭评论": "Turn off comments",
    "内容声明 · 内容由AI生成": "Content declaration · AI-generated",
    "内容由AI生成": "Content generated by AI",
    "创作声明（多选）": "Content declarations (multi-select)",
    "包含付费宣传内容": "Includes paid promotion",
    "受众限制": "Restricted audience",
    "付费合作标签": "Paid partnership label",
    "同时显示在个人主页网格": "Also show on profile grid",
    "同步分享到 Facebook": "Share to Facebook",
    "同步抖音专属标题": "Douyin sync title",
    "同步至今日头条": "Sync to Toutiao",
    "同步至西瓜视频": "Sync to Xigua Video",
    "品牌内容 / 付费合作": "Branded content / Paid partnership",
    "商业推广声明": "Commercial promotion",
    "宣传自己的品牌": "Your own brand",
    "封面（横 16:9 + 4:3）": "Cover (16:9 + 4:3)",
    "封面（竖 6:7 + 横 16:9）": "Cover (portrait 6:7 + landscape 16:9)",
    "年龄限制 (18+)": "Age restriction (18+)",
    "所属领域": "Domain",
    "扩展链接": "Extended link",
    "抖音版标题": "Douyin title",
    "敏感媒体标记": "Sensitive media flag",
    "替代文本": "Alt text",
    "未经作者授权禁止转载": "No repost without permission",
    "版权预检": "Copyright check",
    "知乎问题链接或标题": "Zhihu question link or title",
    "社群": "Community",
    "社群名称": "Community name",
    "粉丝动态": "Follower feed post",
    "绑定问题": "Linked question",
    "自主声明（多选）": "Content declarations (multi-select)",
    "自动字幕": "Auto-captions",
    "视频语言": "Video language",
    "视频频道": "Video channel",
    "设为首映": "Set as Premiere",
    "评论设置": "Comments",
    "试播 Reels": "Trial Reels",
    "谁可以回复": "Who can reply",
    "隐藏点赞和播放数": "Hide likes and views",
    # P1 platform options
    "不允许混剪": "Disable remixing",
    "仅允许音频混剪": "Allow audio remixing only",
    "允许视频和音频混剪": "Allow video and audio remixing",
    "互关好友可见": "Mutual friends",
    "仅关注者可见": "Followers only",
    "仅粉丝可见": "Followers only",
    "粉丝可见": "Followers only",
    "部分可见": "Selected people",
    "部分好友可见": "Selected friends",
    "好友圈": "Close friends",
    "开启": "On",
    "关闭": "Off",
    "暂停": "Pause",
    "所有人": "Everyone",
    "你关注的账号": "Accounts you follow",
    "认证账号": "Verified accounts",
    "提及的账号": "Mentioned accounts",
    "年龄/地区受限": "Age / region restricted",
    # P1 url notes & help / placeholders
    "5–50 字": "5–50 characters",
    "PC 播放页 16:9 + App 列表 4:3": "16:9 for web player + 4:3 for mobile feed",
    "SRT/VTT，可在上传第 2 步「视频元素」直接上传":
        "SRT/VTT; can be uploaded directly in Step 2 (Video elements)",
    "SRT，在 studio.x.com 上传": "SRT; upload in studio.x.com",
    "≤280 加权字（中日韩/Emoji 计 2，URL 计 23；x_char_limit 可调）":
        "≤280 weighted chars (CJK/Emoji=2, URL=23; x_char_limit)",
    "先向非粉丝试播测试表现": "Test with non-followers first",
    "内容 → 创建 Reel/帖子（视频统一为 Reels，支持存为草稿）":
        "Content → Create Reel/post (videos unified as Reels; supports Save as Draft)",
    "创建 → 帖子/Reels（桌面定时请用 business.facebook.com）":
        "Create → Post/Reel (use business.facebook.com for desktop scheduling)",
    "仅限 18 岁以上观众时开启": "Turn on if restricted to viewers aged 18+",
    "可与品牌内容同勾": "Can be checked together with Branded content",
    "可选，同步推送给粉丝的动态文案": "Optional feed text pushed to followers",
    "可选，含逼真 AI/合成内容时开启":
        "Optional. Turn on if it contains realistic AI/synthetic content",
    "可选，在 studio.x.com 填写": "Optional; fill in studio.x.com",
    "可选，填写二级分区名或 TID（如 231/119）":
        "Optional; subcategory name or numeric TID (e.g. 231/119)",
    "可选，多选创作声明，回车添加":
        "Optional; multi-select declarations, press Enter to add",
    "可选，开启同步抖音时使用，≤30 字":
        "Optional; used when syncing to Douyin, ≤30 characters",
    "可选，视频分类/频道": "Optional; video category or channel",
    "可选，输入知乎问题链接或关键词":
        "Optional; enter a Zhihu question link or keyword",
    "合集名称≤10 字": "Collection name ≤10 characters",
    "含商业推广或好物推荐时开启":
        "Turn on if it includes commercial promotion or product links",
    "含敏感内容时开启": "Turn on if it contains sensitive media",
    "含花火/商单/商业合作时开启":
        "Turn on if it includes sponsored or commercial content",
    "含赞助/商单植入时开启":
        "Turn on if it includes paid sponsorship or product placement",
    "已并入抖音创作者中心，进站后点「发布视频」":
        "Merged into Douyin Creator Center; open, then tap “Publish video”",
    "建议≤30 字，上限 55 字": "Recommended ≤30 characters (hard cap 55)",
    "开启后不可选「仅自己可见」": "Cannot be combined with Only me visibility",
    "开启音频版权检查": "Run audio copyright check",
    "总字符数≤500，回车添加": "Total length ≤500 characters; press Enter to add",
    "最多 3 项，回车添加": "Up to 3 items; press Enter to add",
    "留空为不定时（1–14 天内）": "Leave empty for no schedule (1–14 days)",
    "留空为不定时（PC 端≤14 天，按会员配额 4/12/20 条）":
        "Leave empty for no schedule (web ≤14 days; VIP quota 4/12/20)",
    "留空为不定时（支持 Business Suite 定时或存为草稿）":
        "Leave empty for no schedule (supports Business Suite schedule or Save as Draft)",
    "留空为不定时（需提前 1 小时～14 天）":
        "Leave empty for no schedule (1 hour to 14 days ahead)",
    "留空为不定时（需提前 15 分钟～10 天）":
        "Leave empty for no schedule (15 minutes to 10 days ahead)",
    "留空为不定时（需提前 15 分钟～7 天）":
        "Leave empty for no schedule (15 minutes to 7 days ahead)",
    "留空为不定时（需提前 2 小时～14 天）":
        "Leave empty for no schedule (2 hours to 14 days ahead)",
    "留空为不定时（需提前 2 小时～15 天）":
        "Leave empty for no schedule (2 hours to 15 days ahead)",
    "留空为不定时（需经 Meta Business Suite，最多提前 75 天）":
        "Leave empty for no schedule (via Meta Business Suite, up to 75 days ahead)",
    "竖屏主用 3:4，横屏 4:3/16:9": "Portrait 3:4 primary; landscape 4:3 or 16:9",
    "竖版 6:7 (1080×1260) / 横版 16:9 (1080×608)":
        "Portrait 6:7 (1080×1260) / Landscape 16:9 (1080×608)",
    "粘贴已发布文章链接（支持公众号文章/小程序/微信小店）":
        "Paste published article link (Official Account / Mini Program / WeChat Shop)",
    "网页作品描述支持至 2000 字": "Web description supports up to 2,000 characters",
    "长视频与自定义封面可使用 studio.x.com":
        "Use studio.x.com for long videos and custom thumbnails",
    # options / categories (canonical values stay Chinese in the data)
    "保留平台默认": "Keep platform default",
    "保留 B站推荐": "Keep Bilibili recommendation",
    "保留平台推荐": "Keep platform recommendation",
    "自制": "Original", "转载": "Repost", "原创": "Original",
    "允许保存": "Allow saving", "不允许保存": "Disallow saving",
    "允许": "Allow", "不允许": "Disallow",
    "公开": "Public", "不公开": "Unlisted", "私享": "Private",
    "好友可见": "Friends", "仅自己可见": "Only me",
    "是": "Yes", "否": "No", "智能生成": "Auto-generate",
    "标准 YouTube 许可": "Standard YouTube License",
    "自己的品牌": "Your own brand", "付费合作": "Paid partnership",
    "含有虚构演绎内容": "Contains fictional dramatization",
    "含有AI生成内容": "Contains AI-generated content",
    "含有营销信息": "Contains marketing",
    "内容为转载": "Reposted content",
    "内容为个人观点": "Personal opinion",
    "无需标注": "No label needed",
    "5分钟": "5 minutes", "1小时": "1 hour", "6小时": "6 hours",
    "1天": "1 day", "3天": "3 days", "7天": "7 days",
    "科技": "Tech", "知识": "Knowledge", "生活": "Lifestyle",
    "游戏": "Gaming", "影视": "Film & TV", "动画": "Animation",
    "音乐": "Music", "美食": "Food", "运动": "Sports", "汽车": "Cars",
    "时尚": "Fashion", "资讯": "News", "舞蹈": "Dance",
    "娱乐": "Entertainment", "动物圈": "Animals", "三农": "Agriculture",
    "体育": "Sports", "搞笑": "Comedy", "动漫": "Anime",
    # help / placeholders
    "6–16 字": "6–16 characters",
    "≤1 个，投后不可改": "At most 1; cannot change after posting",
    "≤280 字（x_char_limit 可调）": "≤280 characters (x_char_limit)",
    "≤5000 字；章节在说明里写 00:00 开头的时间戳":
        "≤5000 characters; chapters are timestamps in the description starting at 00:00",
    "SRT/ASS，发布后在字幕管理上传": "SRT/ASS; upload in subtitle settings after publishing",
    "发布后在字幕管理上传": "Upload in subtitle settings after publishing",
    "不选为平台推荐": "Leave empty to keep the platform recommendation",
    "以 #话题 写入简介": "Written into the description as #topics",
    "以 #话题 写入正文": "Written into the text as #topics",
    "以 #话题 写入描述": "Written into the description as #topics",
    "以 #话题 写入文案": "Written into the caption as #topics",
    "以 #话题 写入说明": "Written into the caption as #topics",
    "以 #话题# 写入正文": "Written into the text as #topics#",
    "可选，不选保留平台默认": "Optional. Leave unset to keep the platform default",
    "可选，开启后标注含 AI 生成内容；不开启不标注":
        "Optional. Turn on only if you choose to declare AI-generated content",
    "含 AI 生成内容时开启": "Turn on if it contains AI-generated content",
    "回车添加": "Press Enter to add",
    "投稿页可能无此项": "May not appear on the upload page",
    "横、竖各一张": "One landscape, one portrait",
    "留空为不定时": "Leave empty for no schedule",
    "粘贴已发布文章链接": "Paste the link of the published article",
    "类型为转载时必填": "Required when reposting",
    "用户名，不带 @，回车添加": "Username without @; press Enter to add",
    "超限时拆为多条": "Split long text into a thread of posts",
    "仅图片，≤1000 字": "Images only, ≤1000 characters",
    "建议≤5 个，以 #话题 写入文案": "Up to 5; written into the caption as #topics",
}

_PATTERNS = [
    (re.compile(r"^≤(\d+) 字$"), r"≤\1 characters"),
    (re.compile(r"^封面 (\d+:\d+)$"), r"Cover \1"),
    (re.compile(r"^自定义缩略图 (\d+:\d+)$"), r"Custom thumbnail \1"),
    (re.compile(r"^最多 (\d+) 个，回车添加$"), r"Up to \1; press Enter to add"),
    (re.compile(r"^最多 (\d+) 个，以 #话题 写入(简介|正文|描述|文案|说明)$"),
     r"Up to \1; written in as #topics"),
    (re.compile(r"^最多 (\d+) 个，至少 2 个，回车添加$"),
     r"Up to \1, at least 2; press Enter to add"),
    (re.compile(r"^最多 (\d+) 个，至少 2 个，每项≤25 字，回车添加$"),
     r"Up to \1, at least 2, each ≤25 characters; press Enter to add"),
    (re.compile(r"^最多 (\d+) 个，用户名不带 @，回车添加$"),
     r"Up to \1; usernames without @, press Enter to add"),
]


def en_label(text: str) -> str:
    """English display label for a Chinese label; pass-through if unknown."""
    if not text:
        return text
    if text in LABEL_EN:
        return LABEL_EN[text]
    for pat, repl in _PATTERNS:
        if pat.match(text):
            return pat.sub(repl, text)
    return text


def localize_label(text: str, lang) -> str:
    return text if norm_lang(lang) == "zh" else en_label(text)
