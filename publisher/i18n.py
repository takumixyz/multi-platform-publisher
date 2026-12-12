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
}
# Reverse map for history records written before status_key existed.
STATUS_KEY_BY_TEXT = {v["zh"]: k for k, v in STATUS_TEXT.items()}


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
