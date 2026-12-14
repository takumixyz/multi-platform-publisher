"""Platform registry (pluggable): one PlatformDef per platform.

Adding a platform = one more entry in PLATFORMS (name / group / upload
URL / cover ratios / title limit / step list / sign-in markers /
selector hints); step derivation, validation, UI checkboxes and the
fill engine then cover it automatically, with no other code changes.

A step's kind decides how readiness is derived from episode data and
which selector strategy filling uses:
  upload / title / short_title / description / body / tags / topics /
  cover / type / category / decl_ai / decl_original / save_permission /
  chapters / privacy / schedule
  plus generic optional steps (key = metadata key, see derive_step):
  opt_text / opt_select / opt_toggle / opt_chips / reminder /
  yt_chapters / poll / thread
"""
from __future__ import annotations

import math
import os
import re
from dataclasses import dataclass, field
from datetime import datetime

from .i18n import en_label, localize_label, norm_lang, pick, status_text
from .metadata import resolve_for_platform

DEFAULT_PLATFORMS = ["douyin", "xiaohongshu", "shipinhao", "bilibili", "youtube"]


@dataclass
class StepDef:
    key: str
    label: str
    kind: str
    ratios: tuple = ()          # cover ratio needed when kind=cover
    note_done: str = ""         # human-readable note when done (optional)
    max_items: int = 0          # chips/poll/tags count cap, 0 = unchecked
    limit: int = 0              # character cap (opt_text / single poll item / description), 0 = unchecked

    @property
    def label_zh(self) -> str:
        return self.label

    @property
    def label_en(self) -> str:
        return en_label(self.label)


@dataclass
class FieldDef:
    """One real fillable field in the platform detail panel.

    key is the metadata key (may be dotted, e.g. declarations.original),
    matching what metadata.resolve_for_platform / filler._do_step
    consume. type: text / textarea / chips / select / toggle / datetime
    / cover
    """
    key: str
    label: str
    type: str
    limit: int = 0              # character cap, 0 = unchecked
    help: str = ""
    placeholder: str = ""
    options: tuple = ()         # select options ((value, label) or plain strings)
    ratios: tuple = ()          # cover ratio slot
    max_items: int = 0          # chips count cap

    @property
    def label_zh(self) -> str:
        return self.label

    @property
    def label_en(self) -> str:
        return en_label(self.label)

    @property
    def help_en(self) -> str:
        return en_label(self.help)

    @property
    def placeholder_en(self) -> str:
        return en_label(self.placeholder)


@dataclass
class PlatformDef:
    id: str
    name: str
    group: str                  # domestic / overseas
    upload_url: str
    url_note: str = ""          # state it when the entry point is uncertain/needs calibration; no invented deep links
    title_limit: int = 0        # 0 = unchecked
    body_limit: int = 0         # body/copy cap, 0 = unchecked
    covers: tuple = ()          # cover ratios needed
    cover_strict: bool = True   # True: a missing ratio fails; False: another ratio may substitute, noted
    steps: list = field(default_factory=list)
    fields: list = field(default_factory=list)   # detail-panel field schema (see PLATFORM_FIELDS)
    login_markers: tuple = ("扫码登录", "请登录", "登录后", "Sign in", "Log in")
    selectors: dict = field(default_factory=dict)  # selector hints for filling (best-effort)

    @property
    def name_zh(self) -> str:
        return self.name

    @property
    def name_en(self) -> str:
        return en_label(self.name)

    def localized_name(self, lang) -> str:
        return localize_label(self.name, lang)


def _s(key, label, kind=None, ratios=(), note_done="", max_items=0, limit=0):
    return StepDef(key, label, kind or key, tuple(ratios), note_done,
                   max_items, limit)


# Placeholder selectors for generic optional steps (best-effort; calibrate
# on the real page at first use; when no control is found the filler
# honestly reports skipped/manual, never a fake success)
_SEL_COLLECTION = ["input[placeholder*='合集']", "input[placeholder*='选择合集']"]
_SEL_LOCATION = ["input[placeholder*='位置']", "input[placeholder*='地点']",
                 "input[placeholder*='添加地点']"]
_SEL_PLAYLIST = ["input[placeholder*='播放列表']", "input[placeholder*='Playlist']",
                 "input[placeholder*='playlist']"]


PLATFORMS = {p.id: p for p in [
    # ---------------- domestic ----------------
    PlatformDef(
        id="douyin", name="抖音", group="国内",
        upload_url="https://creator.douyin.com/creator-micro/content/upload",
        title_limit=55, covers=("4x3", "3x4"),
        steps=[
            _s("upload", "上传视频"),
            _s("title", "标题"),
            _s("description", "简介", limit=1000),
            _s("topics", "话题", max_items=5),
            _s("cover", "封面（横 4:3 + 竖 3:4）", ratios=("4x3", "3x4")),
            _s("collection", "合集", kind="opt_text"),
            _s("location", "位置", kind="opt_text"),
            _s("declaration", "自主声明", kind="opt_select"),
            _s("decl_ai", "AI 生成标注"),
            _s("save_permission", "保存权限"),
            _s("schedule", "定时发布"),
            _s("chapters", "视频章节"),
        ],
        selectors={"title": ["input[placeholder*='标题']", "input[placeholder*='≤55 字']",
                             "input[placeholder*='填写作品标题']"],
                   "description": ["div[contenteditable='true'][data-placeholder*='简介']",
                                   "div[contenteditable][data-placeholder*='简介']",
                                   "textarea[placeholder*='简介']",
                                   "div[contenteditable='true'][aria-placeholder*='简介']"],
                   "topics": ["div[contenteditable='true'][data-placeholder*='简介']",
                              "div[contenteditable='true'][data-placeholder*='话题']",
                              "div[contenteditable='true']"],
                   "collection": _SEL_COLLECTION, "location": _SEL_LOCATION},
    ),
    PlatformDef(
        id="xiaohongshu", name="小红书", group="国内",
        upload_url="https://creator.xiaohongshu.com/publish/publish?source=official",
        title_limit=20, covers=("3x4",),
        steps=[
            _s("upload", "上传视频"),
            _s("title", "标题"),
            _s("body", "正文", limit=1000),
            _s("topics", "话题", max_items=10),
            _s("collection", "合集", kind="opt_text"),
            _s("location", "位置", kind="opt_text"),
            _s("mentions", "@用户", kind="opt_chips"),
            _s("declaration", "内容类型声明", kind="opt_select"),
            _s("decl_original", "原创声明"),
            _s("schedule", "定时发布"),
            _s("cover", "封面 3:4", ratios=("3x4",)),
        ],
        selectors={"title": ["input[placeholder*='标题']", "input.d-text[placeholder*='标题']"],
                   "body": ["div#post-textarea[contenteditable='true']",
                            "div[contenteditable='true'][data-placeholder*='正文']",
                            "div[contenteditable]", "textarea[placeholder*='正文']"],
                   "topics": ["div#post-textarea[contenteditable='true']",
                              "div[contenteditable='true']"],
                   "mentions": ["input[placeholder*='@']",
                                "div#post-textarea[contenteditable='true']"],
                   "collection": _SEL_COLLECTION, "location": _SEL_LOCATION},
    ),
    PlatformDef(
        id="shipinhao", name="视频号", group="国内",
        upload_url="https://channels.weixin.qq.com/platform/post/create",
        title_limit=16, covers=("3x4",), cover_strict=False,
        steps=[
            _s("upload", "上传视频"),
            _s("short_title", "短标题"),
            _s("description", "简介"),
            _s("topics", "话题"),
            _s("cover", "封面", ratios=("3x4",)),
            _s("collection", "合集", kind="opt_text"),
            _s("location", "位置", kind="opt_text"),
            _s("linked_article", "关联公众号文章", kind="opt_text"),
            _s("declaration", "视频标注", kind="opt_select"),
            _s("decl_original", "原创声明"),
            _s("schedule", "定时发布"),
        ],
        selectors={"short_title": ["input[placeholder*='短标题']",
                                   "input[placeholder*='概括视频主要内容']",
                                   "input[placeholder*='标题']"],
                   "description": ["div[contenteditable='true'][data-placeholder*='描述']",
                                   "div[contenteditable='true'][data-placeholder*='简介']",
                                   "div[contenteditable]", "textarea[placeholder*='简介']"],
                   "collection": _SEL_COLLECTION, "location": _SEL_LOCATION},
    ),
    PlatformDef(
        id="bilibili", name="B站", group="国内",
        upload_url="https://member.bilibili.com/platform/upload/video/frame",
        title_limit=80, covers=("4x3",),
        steps=[
            _s("upload", "上传视频"),
            _s("title", "标题"),
            _s("type", "类型"),
            _s("category", "分区"),
            _s("tags", "标签", max_items=10),
            _s("description", "简介", limit=2000),
            _s("cover", "封面 4:3", ratios=("4x3",)),
            _s("collection", "合集", kind="opt_text"),
            _s("topic", "话题", kind="opt_text"),
            _s("source", "转载来源", kind="opt_text"),
            _s("subtitles", "字幕文件", kind="opt_text"),
            _s("audience_subtitles", "允许观众投稿字幕", kind="opt_toggle"),
            _s("declaration", "创作声明", kind="opt_select"),
            _s("decl_ai", "AI 生成标注"),
            _s("schedule", "定时发布"),
        ],
        selectors={"title": ["input[placeholder*='标题']", "input[placeholder*='稿件标题']"],
                   "description": ["div.ql-editor[contenteditable='true']",
                                   "div[contenteditable='true'][data-placeholder*='简介']",
                                   "div[contenteditable]", "textarea[placeholder*='简介']"],
                   "tags": ["input[placeholder*='按回车键Enter创建标签']",
                            "input[placeholder*='标签']", "input[placeholder*='tag']"],
                   "collection": _SEL_COLLECTION},
    ),
    PlatformDef(
        id="kuaishou", name="快手", group="国内",
        upload_url="https://cp.kuaishou.com/article/publish/video",
        title_limit=50, covers=("3x4",), cover_strict=False,
        steps=[
            _s("upload", "上传视频"),
            _s("title", "标题"),
            _s("topics", "话题", max_items=4),
            _s("cover", "封面 3:4", ratios=("3x4",)),
            _s("collection", "合集", kind="opt_text"),
            _s("location", "位置", kind="opt_text"),
            _s("declaration", "作者声明", kind="opt_select"),
            _s("decl_original", "原创声明"),
            _s("schedule", "定时发布"),
        ],
        selectors={"title": ["input[placeholder*='标题']", "textarea[placeholder*='描述']",
                             "div[contenteditable='true'][placeholder*='描述']",
                             "div[contenteditable='true']"],
                   "topics": ["div[contenteditable='true']", "textarea[placeholder*='描述']"],
                   "collection": _SEL_COLLECTION, "location": _SEL_LOCATION},
    ),
    PlatformDef(
        id="weibo", name="微博", group="国内",
        upload_url="https://studio.weibo.com",
        url_note="入口待校准",
        body_limit=2000, covers=("16x9",), cover_strict=False,
        steps=[
            _s("upload", "上传视频"),
            _s("title", "视频标题", kind="opt_text", limit=30),
            _s("body", "正文"),
            _s("topics", "话题"),
            _s("cover", "封面 16:9", ratios=("16x9",)),
            _s("super_topic", "超话", kind="opt_text"),
            _s("collection", "合集", kind="opt_text"),
            _s("location", "位置", kind="opt_text"),
            _s("poll_options", "投票选项", kind="poll", max_items=8),
            _s("declaration", "内容声明", kind="opt_select"),
            _s("decl_original", "原创声明"),
            _s("schedule", "定时发布"),
        ],
        selectors={"title": ["input[placeholder*='视频标题']", "input[placeholder*='标题']"],
                   "body": ["textarea[placeholder*='新鲜事']",
                            "textarea[placeholder*='微博正文']", "div[contenteditable]"],
                   "super_topic": ["input[placeholder*='超话']", "input[placeholder*='搜索超话']"],
                   "collection": _SEL_COLLECTION, "location": _SEL_LOCATION},
    ),
    PlatformDef(
        id="zhihu", name="知乎", group="国内",
        upload_url="https://www.zhihu.com/creator",
        url_note="进站后点「发视频」",
        title_limit=50, covers=("16x9",), cover_strict=False,
        steps=[
            _s("upload", "上传视频"),
            _s("title", "标题"),
            _s("description", "简介", limit=300),
            _s("topics", "话题"),
            _s("cover", "封面 16:9", ratios=("16x9",)),
            _s("domain", "领域", kind="opt_text"),
            _s("originality", "原创/转载", kind="opt_select"),
            _s("declaration", "视频标注", kind="opt_select"),
        ],
        selectors={"title": ["input[placeholder*='标题']", "textarea[placeholder*='标题']"],
                   "description": ["textarea[placeholder*='简介']",
                                   "div.public-DraftEditor-content[contenteditable='true']",
                                   "div[contenteditable]"],
                   "topics": ["input[placeholder*='话题']", "div[contenteditable='true']"],
                   "domain": ["input[placeholder*='领域']"]},
    ),
    PlatformDef(
        id="xigua", name="西瓜视频", group="国内",
        upload_url="https://studio.ixigua.com",
        url_note="进站后点「发布视频」",
        title_limit=30, covers=("16x9",),
        steps=[
            _s("upload", "上传视频"),
            _s("title", "标题"),
            _s("description", "简介"),
            _s("category", "分区"),
            _s("tags", "标签", max_items=5),
            _s("cover", "封面 16:9", ratios=("16x9",)),
            _s("collection", "合集", kind="opt_text"),
            _s("decl_original", "原创声明"),
            _s("sync_douyin", "同步到抖音", kind="opt_toggle"),
            _s("schedule", "定时发布"),
        ],
        selectors={"title": ["input[placeholder*='标题']"],
                   "description": ["textarea[placeholder*='简介']", "div[contenteditable]"],
                   "tags": ["input[placeholder*='标签']"],
                   "collection": _SEL_COLLECTION},
    ),
    # ---------------- overseas ----------------
    PlatformDef(
        id="youtube", name="YouTube", group="海外",
        upload_url="https://studio.youtube.com",
        url_note="创建 → 上传视频",
        title_limit=100, covers=("16x9",),
        steps=[
            _s("upload", "上传视频"),
            _s("title", "标题"),
            _s("description", "说明", limit=5000),
            _s("tags", "标签"),
            _s("cover", "自定义缩略图", ratios=("16x9",)),
            _s("playlist", "播放列表", kind="opt_text"),
            _s("yt_category", "类别", kind="opt_select"),
            _s("made_for_kids", "面向儿童", kind="opt_select"),
            _s("license", "许可", kind="opt_select"),
            _s("subtitles", "字幕文件", kind="opt_text"),
            _s("yt_chapters", "视频章节", kind="yt_chapters"),
            _s("end_screen", "片尾画面/信息卡", kind="reminder"),
            _s("privacy", "隐私"),
            _s("schedule", "定时发布"),
        ],
        selectors={"title": ["#title-textarea #textbox",
                             "div[aria-label*='标题'][contenteditable='true']",
                             "div[aria-label*='Title'][contenteditable='true']",
                             "div[aria-label*='标题']", "div[aria-label*='Title']"],
                   "description": ["#description-textarea #textbox",
                                   "div[aria-label*='说明'][contenteditable='true']",
                                   "div[aria-label*='Description'][contenteditable='true']",
                                   "div[aria-label*='说明']", "div[aria-label*='Description']"],
                   "tags": ["input[aria-label*='Tags']", "input[aria-label*='标签']",
                            "input[placeholder*='Add tag']", "input[placeholder*='添加标签']"],
                   "playlist": _SEL_PLAYLIST},
    ),
    PlatformDef(
        id="tiktok", name="TikTok", group="海外",
        upload_url="https://www.tiktok.com/tiktokstudio/upload",
        body_limit=2200, covers=("3x4",), cover_strict=False,
        steps=[
            _s("upload", "上传视频"),
            _s("body", "文案"),
            _s("topics", "话题", max_items=5),
            _s("cover", "封面", ratios=("3x4",)),
            _s("playlist", "播放列表", kind="opt_text"),
            _s("allow_comments", "允许评论", kind="opt_select"),
            _s("allow_duet", "允许合拍", kind="opt_select"),
            _s("allow_stitch", "允许拼接", kind="opt_select"),
            _s("branded_content", "商业内容披露", kind="opt_select"),
            _s("ai_label", "AI 生成标签", kind="opt_toggle"),
            _s("privacy", "隐私"),
            _s("schedule", "定时发布"),
        ],
        selectors={"body": ["div.public-DraftEditor-content[contenteditable='true']",
                            "div[contenteditable='true'][role='textbox']",
                            "div[contenteditable]", "textarea[placeholder*='caption']"],
                   "topics": ["div.public-DraftEditor-content[contenteditable='true']",
                              "div[contenteditable='true']"],
                   "playlist": _SEL_PLAYLIST},
    ),
    PlatformDef(
        id="x", name="X", group="海外",
        upload_url="https://x.com/compose/post",
        body_limit=280, covers=(),
        steps=[
            _s("upload", "上传视频"),
            _s("body", "正文"),
            _s("alt_text", "图片替代文本", kind="opt_text", limit=1000),
            _s("poll_options", "投票选项", kind="poll", max_items=4, limit=25),
            _s("poll_duration", "投票时长", kind="opt_select"),
            _s("thread", "长文拆串", kind="thread"),
            _s("schedule", "定时发布"),
        ],
        selectors={"upload": ["input[data-testid='fileInput']", "input[type='file']"],
                   "body": ["div[data-testid='tweetTextarea_0']",
                            "div[role='textbox'][contenteditable='true']",
                            "div[contenteditable]"],
                   "alt_text": ["textarea[data-testid='altTextInput']",
                                "textarea[placeholder*='description']",
                                "textarea[aria-label*='Alt']"]},
    ),
    PlatformDef(
        id="instagram", name="Instagram", group="海外",
        upload_url="https://www.instagram.com",
        url_note="创建 → 帖子/Reels",
        body_limit=2200, covers=("3x4",), cover_strict=False,
        steps=[
            _s("upload", "上传视频"),
            _s("body", "说明"),
            _s("topics", "话题", max_items=5),
            _s("cover", "封面", ratios=("3x4",)),
            _s("collab", "合作者邀请", kind="opt_chips", max_items=3),
            _s("location", "位置", kind="opt_text"),
            _s("mentions", "@提及", kind="opt_chips", max_items=20),
            _s("ai_label", "AI 标签", kind="opt_toggle"),
            _s("product_tags", "商品标签", kind="reminder"),
        ],
        selectors={"body": ["div[aria-label*='Write a caption'][contenteditable='true']",
                            "div[aria-label*='说明'][contenteditable='true']",
                            "textarea[aria-label*='说明']", "textarea[aria-label*='caption']",
                            "div[contenteditable]"],
                   "location": ["input[placeholder*='Add location']",
                                "input[placeholder*='添加地点']"] + _SEL_LOCATION},
    ),
    PlatformDef(
        id="facebook", name="Facebook", group="海外",
        upload_url="https://business.facebook.com",
        url_note="内容 → 创建 Reel/帖子",
        covers=("3x4",), cover_strict=False,
        steps=[
            _s("upload", "上传视频"),
            _s("title", "标题"),
            _s("body", "说明"),
            _s("tags", "话题", kind="opt_chips", max_items=5),
            _s("cover", "封面", ratios=("3x4",)),
            _s("playlist", "播放列表", kind="opt_text"),
            _s("subtitles", "字幕文件", kind="opt_text"),
            _s("crosspost", "跨平台发布/交叉发布", kind="opt_toggle"),
            _s("schedule", "定时发布"),
        ],
        selectors={"title": ["input[placeholder*='标题']", "input[placeholder*='Title']",
                             "input[aria-label*='Title']"],
                   "body": ["div[role='textbox'][contenteditable='true']",
                            "div[contenteditable]"],
                   "playlist": _SEL_PLAYLIST},
    ),
]}

PLATFORM_ORDER = list(PLATFORMS.keys())
CRITICAL_KINDS = {"upload", "title", "short_title", "body"}


# ---------------- brand colors / avatar fallback monograms ----------------
# The web UI shows the real brand icons (web/icons/<id>.svg, same set as
# the Flutter app); the letter is only a fallback if an icon fails to
# load, so it is a Latin monogram in both languages.
PLATFORM_BRAND = {
    "douyin": ("D", "#161823"), "xiaohongshu": ("R", "#ff2442"),
    "shipinhao": ("W", "#07c160"), "bilibili": ("B", "#00a1d6"),
    "kuaishou": ("K", "#ff4906"), "weibo": ("W", "#e6162d"),
    "zhihu": ("Z", "#0066ff"), "xigua": ("X", "#fe2c55"),
    "youtube": ("Y", "#ff0000"), "tiktok": ("T", "#010101"),
    "x": ("X", "#000000"), "instagram": ("I", "#c13584"),
    "facebook": ("f", "#1877f2"),
}

# ---------------- per-platform field schemas (detail panel renders from these) ----------------
_BILI_CATEGORIES = ("科技", "知识", "生活", "游戏", "影视", "动画", "音乐",
                    "美食", "运动", "汽车", "时尚", "资讯", "舞蹈", "娱乐", "动物圈")
_XIGUA_CATEGORIES = ("科技", "生活", "游戏", "影视", "音乐", "美食", "三农",
                     "体育", "汽车", "时尚", "资讯", "搞笑", "动漫")


def _t(key, label, limit=0, help="", placeholder=""):
    return FieldDef(key, label, "text", limit=limit, help=help, placeholder=placeholder)


def _ta(key, label, limit=0, help="", placeholder=""):
    return FieldDef(key, label, "textarea", limit=limit, help=help, placeholder=placeholder)


def _chips(key, label, max_items=0, help=""):
    return FieldDef(key, label, "chips", help=help, max_items=max_items)


def _sel(key, label, options, help=""):
    return FieldDef(key, label, "select", help=help, options=tuple(options))


def _tog(key, label, help=""):
    return FieldDef(key, label, "toggle", help=help)


def _cover(ratios, label="封面", help=""):
    return FieldDef("cover", label, "cover", ratios=tuple(ratios),
                    help=help or "")


# Content-declaration options per domestic platform ('' = keep platform default)
_DECL_OPTIONS = [("", "保留平台默认"), "含有虚构演绎内容", "含有AI生成内容",
                 "含有营销信息", "内容为转载", "内容为个人观点", "无需标注"]
_YT_CATEGORIES = ("Film & Animation", "Autos & Vehicles", "Music",
                  "Pets & Animals", "Sports", "Travel & Events", "Gaming",
                  "People & Blogs", "Comedy", "Entertainment",
                  "News & Politics", "Howto & Style", "Education",
                  "Science & Technology", "Nonprofits & Activism")


def _schedule():
    return FieldDef("schedule", "定时发布", "datetime",
                    help="留空为不定时")


PLATFORM_FIELDS = {
    "bilibili": [
        _t("title", "标题", 80, "≤80 字", "标题"),
        _sel("type", "类型", [("", "保留平台默认"), "自制", "转载"],
             "投稿页可能无此项"),
        _sel("category", "分区", [("", "保留 B站推荐")] + list(_BILI_CATEGORIES),
             "不选为平台推荐"),
        _chips("tags", "标签", 10, "最多 10 个，回车添加"),
        _ta("description", "简介", 2000, "≤2000 字", "简介"),
        _cover(("4x3",), "封面 4:3"),
        _t("collection", "合集", 0, "", "合集名称"),
        _t("topic", "话题", 0, "≤1 个，投后不可改", "话题"),
        _t("source", "转载来源", 0, "类型为转载时必填", "转载来源"),
        _t("subtitles", "字幕文件", 0, "SRT/ASS，发布后在字幕管理上传",
           "字幕文件路径"),
        _tog("audience_subtitles", "允许观众投稿字幕", ""),
        _sel("declaration", "创作声明", _DECL_OPTIONS, "可选，不选保留平台默认"),
        _tog("declarations.ai_generated", "创作声明 · 含 AI 生成内容",
             "可选，开启后标注含 AI 生成内容；不开启不标注"),
        _schedule(),
    ],
    "douyin": [
        _t("title", "标题", 55, "≤55 字", "标题"),
        _ta("description", "简介", 1000, "≤1000 字", "简介"),
        _chips("tags", "话题", 5, "最多 5 个，以 #话题 写入简介"),
        _cover(("4x3", "3x4"), "封面（横 4:3 + 竖 3:4）",
               "横、竖各一张"),
        _t("collection", "合集", 0, "", "合集名称"),
        _t("location", "位置", 0, "", "位置"),
        _sel("declaration", "自主声明", _DECL_OPTIONS, "可选，不选保留平台默认"),
        _tog("declarations.ai_generated", "自主声明 · 含 AI 生成内容",
             "可选，开启后标注含 AI 生成内容；不开启不标注"),
        _sel("save_permission", "保存权限",
             [("", "保留平台默认"), "允许保存", "不允许保存"],
             ""),
        _tog("chapters", "视频章节 · 智能生成", ""),
        _schedule(),
    ],
    "xiaohongshu": [
        _t("title", "标题", 20, "≤20 字", "标题"),
        _ta("description", "正文", 1000, "≤1000 字", "正文"),
        _chips("tags", "话题", 10, "最多 10 个，以 #话题 写入正文"),
        _t("collection", "合集", 0, "", "合集名称"),
        _t("location", "位置", 0, "", "位置"),
        _chips("mentions", "@用户", 0, "用户名，不带 @，回车添加"),
        _sel("declaration", "内容类型声明", _DECL_OPTIONS, "可选，不选保留平台默认"),
        _tog("declarations.original", "原创声明", ""),
        _cover(("3x4",), "封面 3:4"),
        _schedule(),
    ],
    "shipinhao": [
        _t("short_title", "短标题", 16, "6–16 字", "短标题"),
        _ta("description", "简介", 0, "", "简介"),
        _chips("tags", "话题", 0, "以 #话题 写入简介"),
        _cover(("3x4",), "封面 3:4"),
        _t("collection", "合集", 0, "", "合集名称"),
        _t("location", "位置", 0, "", "位置"),
        _t("linked_article", "关联公众号文章", 0,
           "粘贴已发布文章链接", "文章链接"),
        _sel("declaration", "视频标注", _DECL_OPTIONS, "可选，不选保留平台默认"),
        _tog("declarations.original", "原创声明", ""),
        _schedule(),
    ],
    "kuaishou": [
        _t("title", "标题 / 描述", 50, "≤50 字", "描述"),
        _chips("tags", "话题", 4, "最多 4 个，以 #话题 写入描述"),
        _cover(("3x4",), "封面 3:4"),
        _t("collection", "合集", 0, "", "合集名称"),
        _t("location", "位置", 0, "", "位置"),
        _sel("declaration", "作者声明", _DECL_OPTIONS, "可选，不选保留平台默认"),
        _tog("declarations.original", "原创声明", ""),
        _schedule(),
    ],
    "weibo": [
        _t("title", "视频标题", 30, "≤30 字", "视频标题"),
        _ta("description", "正文", 2000, "≤2000 字", "正文"),
        _chips("tags", "话题", 0, "以 #话题# 写入正文"),
        _cover(("16x9",), "封面 16:9"),
        _t("super_topic", "超话", 0, "", "超话名称"),
        _t("collection", "合集", 0, "", "合集名称"),
        _t("location", "位置", 0, "", "位置"),
        _chips("poll_options", "投票选项", 8, "最多 8 个，至少 2 个，回车添加"),
        _sel("declaration", "内容声明", _DECL_OPTIONS, "可选，不选保留平台默认"),
        _tog("declarations.original", "原创声明", ""),
        _schedule(),
    ],
    "zhihu": [
        _t("title", "标题", 50, "≤50 字", "标题"),
        _ta("description", "简介", 300, "≤300 字", "简介"),
        _chips("tags", "话题", 0, ""),
        _cover(("16x9",), "封面 16:9"),
        _t("domain", "领域", 0, "", "领域"),
        _sel("originality", "原创/转载",
             [("", "保留平台默认"), "原创", "转载"]),
        _sel("declaration", "视频标注", _DECL_OPTIONS, "可选，不选保留平台默认"),
    ],
    "xigua": [
        _t("title", "标题", 30, "≤30 字", "标题"),
        _ta("description", "简介", 0, "", "简介"),
        _sel("category", "分区", [("", "保留平台推荐")] + list(_XIGUA_CATEGORIES)),
        _chips("tags", "标签", 5, "最多 5 个，回车添加"),
        _cover(("16x9",), "封面 16:9"),
        _t("collection", "合集", 0, "", "合集名称"),
        _tog("declarations.original", "原创声明", ""),
        _tog("sync_douyin", "同步到抖音", ""),
        _schedule(),
    ],
    "youtube": [
        _t("title", "标题", 100, "≤100 字", "标题"),
        _ta("description", "说明", 5000,
            "≤5000 字；章节在说明里写 00:00 开头的时间戳", "说明"),
        _chips("tags", "标签", 0, "回车添加"),
        _cover(("16x9",), "自定义缩略图 16:9"),
        _t("playlist", "播放列表", 0, "", "播放列表名称"),
        _sel("yt_category", "类别",
             [("", "保留平台默认")] + list(_YT_CATEGORIES)),
        _sel("made_for_kids", "面向儿童",
             [("", "保留平台默认"), "是", "否"]),
        _sel("license", "许可",
             [("", "保留平台默认"), "标准 YouTube 许可",
              "Creative Commons (CC BY)"]),
        _t("subtitles", "字幕文件", 0, "发布后在字幕管理上传",
           "字幕文件路径"),
        _sel("privacy", "隐私",
             [("", "保留平台默认"), "公开", "不公开", "私享"]),
        _schedule(),
    ],
    "tiktok": [
        _ta("description", "文案", 2200, "≤2200 字", "文案"),
        _chips("tags", "话题", 5, "建议≤5 个，以 #话题 写入文案"),
        _cover(("3x4",), "封面 3:4"),
        _t("playlist", "播放列表", 0, "", "播放列表名称"),
        _sel("allow_comments", "允许评论",
             [("", "保留平台默认"), "允许", "不允许"]),
        _sel("allow_duet", "允许合拍",
             [("", "保留平台默认"), "允许", "不允许"]),
        _sel("allow_stitch", "允许拼接",
             [("", "保留平台默认"), "允许", "不允许"]),
        _sel("branded_content", "商业内容披露",
             [("", "保留平台默认"), "自己的品牌", "付费合作"]),
        _tog("ai_label", "AI 生成标签", "含 AI 生成内容时开启"),
        _sel("privacy", "隐私",
             [("", "保留平台默认"), "公开", "好友可见", "仅自己可见"]),
        _schedule(),
    ],
    "x": [
        _ta("description", "正文", 280,
            "≤280 字（x_char_limit 可调）",
            "正文"),
        _ta("alt_text", "图片替代文本", 1000, "仅图片，≤1000 字",
            "图片替代文本"),
        _chips("poll_options", "投票选项", 4,
               "最多 4 个，至少 2 个，每项≤25 字，回车添加"),
        _sel("poll_duration", "投票时长",
             [("", "保留平台默认"), "5分钟", "1小时", "6小时",
              "1天", "3天", "7天"]),
        _tog("thread", "长文拆串", "超限时拆为多条"),
        _schedule(),
    ],
    "instagram": [
        _ta("description", "说明 / 文案", 2200, "≤2200 字", "说明"),
        _chips("tags", "话题", 5, "最多 5 个，以 #话题 写入说明"),
        _cover(("3x4",), "封面 3:4"),
        _chips("collab", "合作者邀请", 3,
               "最多 3 个，用户名不带 @，回车添加"),
        _t("location", "位置", 0, "", "位置"),
        _chips("mentions", "@提及", 20,
               "最多 20 个，用户名不带 @，回车添加"),
        _tog("ai_label", "AI 标签", "含 AI 生成内容时开启"),
    ],
    "facebook": [
        _t("title", "标题", 0, "", "标题"),
        _ta("description", "说明", 0, "", "说明"),
        _chips("tags", "话题", 5, "最多 5 个，回车添加"),
        _cover(("3x4",), "封面 3:4"),
        _t("playlist", "播放列表", 0, "", "播放列表名称"),
        _t("subtitles", "字幕文件", 0, "发布后在字幕管理上传",
           "字幕文件路径"),
        _tog("crosspost", "跨平台发布/交叉发布", ""),
        _schedule(),
    ],
}

for _p in PLATFORMS.values():
    _p.fields = PLATFORM_FIELDS[_p.id]


def _field_public(f: FieldDef, lang=None) -> dict:
    # Legacy label/help/placeholder keys stay Chinese unless a language
    # is requested; label_en/label_zh (etc.) are always present so the
    # UI can switch language without refetching.
    loc = (lambda s: localize_label(s, lang)) if lang else (lambda s: s)
    options = []
    for o in f.options:
        value, label = (o[0], o[1]) if isinstance(o, (list, tuple)) else (o, o)
        options.append({"value": value, "label": loc(label),
                        "label_zh": label, "label_en": en_label(label)})
    return {"key": f.key, "label": loc(f.label),
            "label_zh": f.label_zh, "label_en": f.label_en,
            "type": f.type, "limit": f.limit,
            "help": loc(f.help), "help_zh": f.help, "help_en": f.help_en,
            "placeholder": loc(f.placeholder),
            "placeholder_zh": f.placeholder,
            "placeholder_en": f.placeholder_en,
            "options": options,
            "ratios": list(f.ratios), "max_items": f.max_items}


def public_platforms(lang=None) -> list:
    """Platform list for the UI (field schemas and brand colors,
    no selector details).

    With no ``lang`` the legacy name/group/label fields are Chinese
    (API compat); ``name_en``/``name_zh``/``label_en``/``label_zh``
    variants are always included. With ``lang`` ("en"/"zh") the
    legacy fields are localized to that language instead.
    """
    loc = (lambda s: localize_label(s, lang)) if lang else (lambda s: s)
    out = []
    for p in PLATFORMS.values():
        letter, color = PLATFORM_BRAND.get(p.id, (p.name_en[:1], "#6f6c63"))
        out.append({
            "id": p.id, "name": loc(p.name),
            "name_zh": p.name_zh, "name_en": p.name_en,
            "group": loc(p.group),
            "group_zh": p.group, "group_en": en_label(p.group),
            "upload_url": p.upload_url, "url_note": loc(p.url_note),
            "url_note_zh": p.url_note, "url_note_en": en_label(p.url_note),
            "title_limit": p.title_limit, "body_limit": p.body_limit,
            "covers": list(p.covers), "cover_strict": p.cover_strict,
            "default": p.id in DEFAULT_PLATFORMS,
            "letter": letter, "color": color,
            "icon": f"/icons/{p.id}.svg",
            "steps": [loc(s.label) for s in p.steps],
            "steps_zh": [s.label_zh for s in p.steps],
            "steps_en": [s.label_en for s in p.steps],
            "fields": [_field_public(f, lang) for f in p.fields],
        })
    return out


def platform_readiness(episode: dict, meta: dict, now=None, lang="zh") -> dict:
    """Readiness per platform: pending items from the same derivation,
    plus a preview of the title that will be filled.

    Returns {platform_id: {ready, issues:[{label,note,kind}], preview}}.
    ready = no fail steps (skips are not problems, e.g. no schedule set).
    Labels/notes are localized to ``lang`` ("en"/"zh", default zh for
    API compat; the web UI passes its UI language).
    """
    out = {}
    for pid, p in PLATFORMS.items():
        resolved = resolve_for_platform(meta, pid)
        issues = []
        for step in p.steps:
            status, note = derive_step(p, step, episode, resolved, now=now,
                                       lang=lang)
            if status == "fail":
                issues.append({"label": localize_label(step.label, lang),
                               "note": note, "kind": step.kind})
        preview = (resolved.get("short_title") if pid == "shipinhao" else "") \
            or resolved.get("title") or resolved.get("description") or ""
        out[pid] = {"ready": not issues, "issues": issues,
                    "preview": preview.strip()[:80]}
    return out


def parse_schedule(raw):
    """Parse a schedule string into an aware datetime; None if unparsable."""
    if not raw:
        return None
    s = str(raw).strip().replace(" ", "T", 1) if "T" not in str(raw) else str(raw).strip()
    try:
        dt = datetime.fromisoformat(s)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.astimezone()
    return dt



def _fmt_size(n) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024



def _cover_step(p: PlatformDef, step: StepDef, episode: dict, lang="zh"):
    covers = episode.get("covers") or {}
    want = list(step.ratios)
    have = [r for r in want if covers.get(r)]
    missing = [r for r in want if not covers.get(r)]
    pretty = lambda r: r.replace("x", ":")
    joiner = pick(lang, "、", ", ")
    if not missing:
        names = joiner.join(os.path.basename(covers[r]) for r in want)
        if p.id == "youtube":
            return "done", pick(lang, f"已提交 {names}", f"Submitted {names}")
        if len(want) > 1:
            ratios = joiner.join(pretty(r) for r in want)
            return "done", pick(lang, f"已传 {ratios}（检查裁剪）",
                                f"Uploaded {ratios}; check cropping")
        return "done", pick(lang, "已上传，检查裁剪",
                            "Uploaded; check cropping")
    if have:  # some ratios present (e.g. Douyin with only landscape)
        have_s = joiner.join(pretty(r) for r in have)
        miss_s = joiner.join(pretty(r) for r in missing)
        return "done", pick(
            lang, f"已传 {have_s}；缺 {miss_s}，请手动补一张",
            f"Uploaded {have_s}; missing {miss_s}, add one manually")
    # all specified ratios missing
    fallback = next((r for r in ("4x3", "3x4", "16x9", "any") if covers.get(r)), None)
    if fallback and not p.cover_strict:
        name = os.path.basename(covers[fallback])
        return "done", pick(
            lang, f"没有 {pretty(want[0])} 封面，已用 {name} 代替，检查裁剪",
            f"No {pretty(want[0])} cover; using {name}, check cropping")
    names = " / ".join(f"cover-{r}.jpg" for r in missing)
    return "fail", pick(lang, f"缺 {names}", f"Missing {names}")


def _truthy(val) -> bool:
    if isinstance(val, bool):
        return val
    return str(val).strip().lower() in ("true", "yes", "y", "1", "是", "有", "开启")



def _as_items(val) -> list:
    """Normalize a chips value in meta to a string list (tolerates the
    string form in hand-written publish.json)."""
    if val is None:
        return []
    if isinstance(val, (list, tuple)):
        return [str(x).strip() for x in val if str(x).strip()]
    return [x for x in re.split(r"[,，、\s]+", str(val)) if x]



# A chapter timestamp line in the description: 00:00 / 0:00 / 1:02:03
# (line start, optional bullet)
_CHAPTER_RE = re.compile(
    r"^\s*[-*•]?\s*(?:(\d+):)?(\d{1,2}):(\d{2})(?=\s|$|[-–—:：])")


def _derive_yt_chapters(meta: dict, lang="zh"):
    """YouTube chapters: timestamps in the description must start at
    00:00, number at least 3, increase, and be >=10s apart."""
    stamps = []
    for line in str(meta.get("description") or "").splitlines():
        m = _CHAPTER_RE.match(line)
        if not m:
            continue
        hours, minutes, seconds = (int(m.group(1) or 0), int(m.group(2)),
                                   int(m.group(3)))
        raw = m.group(0).strip().lstrip("-*•").strip()
        if minutes >= 60 or seconds >= 60:
            return "fail", pick(
                lang, f"章节时间戳 {raw} 不合法（分/秒须小于 60）",
                f"Chapter timestamp {raw} is invalid (minutes/seconds must be under 60)")
        stamps.append((hours * 3600 + minutes * 60 + seconds, raw))
    if not stamps:
        return "skip", pick(lang, "未设置章节", "No chapters set")
    if stamps[0][0] != 0:
        return "fail", pick(
            lang, f"章节须从 00:00 开始（首个时间戳是 {stamps[0][1]}）",
            f"Chapters must start at 00:00 (first timestamp is {stamps[0][1]})")
    if len(stamps) < 3:
        return "fail", pick(
            lang, f"章节至少需要 3 个时间戳（当前 {len(stamps)} 个）",
            f"Chapters need at least 3 timestamps (currently {len(stamps)})")
    for (prev_s, prev_raw), (cur_s, cur_raw) in zip(stamps, stamps[1:]):
        if cur_s <= prev_s:
            return "fail", pick(
                lang, f"章节时间戳须递增（{prev_raw} 之后是 {cur_raw}）",
                f"Chapter timestamps must increase ({prev_raw} is followed by {cur_raw})")
        if cur_s - prev_s < 10:
            return "fail", pick(
                lang, f"章节间隔至少 10 秒（{prev_raw} 与 {cur_raw} 只差 {cur_s - prev_s} 秒）",
                f"Chapters must be at least 10s apart ({prev_raw} and {cur_raw} are {cur_s - prev_s}s apart)")
    return "done", pick(lang, f"章节 {len(stamps)} 个",
                        f"{len(stamps)} chapters")


def _x_body(meta: dict):
    body = (meta.get("description") or "").strip() or \
        (meta.get("title") or "").strip()
    try:
        limit = int(meta.get("x_char_limit") or 280)
    except (TypeError, ValueError):
        limit = 280
    return body, limit


def derive_step(p: PlatformDef, step: StepDef, episode: dict, meta: dict,
                now=None, lang="zh"):
    """Derive one step's readiness from real episode data -> (status, note).

    status: done / skip / fail. Never an unconditional success: missing
    files, missing fields and over-limit text all land in skip/fail with
    a reason. The fill engine reuses the same pre-checks (data-level
    skip reasons match readiness derivation; page-level failures are
    reported separately). Notes are localized to ``lang``.
    """
    now = now or datetime.now().astimezone()
    kind = step.kind
    decl = meta.get("declarations") or {}
    name = p.localized_name(lang)
    label = localize_label(step.label, lang)
    joiner = pick(lang, "、", ", ")

    if kind == "upload":
        video = episode.get("video")
        if not video:
            return "fail", pick(lang, "无视频文件", "No video file")
        try:
            size = _fmt_size(os.path.getsize(video))
        except OSError:
            size = pick(lang, "大小未知", "size unknown")
        return "done", pick(lang, f"{os.path.basename(video)}（{size}）",
                            f"{os.path.basename(video)} ({size})")

    if kind == "title":
        title = (meta.get("title") or "").strip()
        if not title:
            return "fail", pick(lang, "未填写标题", "No title")
        if p.title_limit and len(title) > p.title_limit:
            return "fail", pick(
                lang,
                f"标题 {len(title)} 字，超过{p.name}上限 {p.title_limit} 字，"
                f"请改短或在 platforms.{p.id}.title 写平台版标题",
                f"Title is {len(title)} characters, over the {name} limit "
                f"of {p.title_limit}; shorten it or set platforms.{p.id}.title")
        return "done", ""

    if kind == "short_title":
        short = (meta.get("short_title") or "").strip()
        title = (meta.get("title") or "").strip()
        text = short or title
        if not text:
            return "fail", pick(lang, "未填写标题/短标题", "No title/short title")
        if p.title_limit and len(text) > p.title_limit:
            return "fail", pick(
                lang,
                f"{'短标题' if short else '标题'} {len(text)} 字，超过{p.name}短标题"
                f"上限 {p.title_limit} 字，请在 publish.json 写 short_title（6–16 字）",
                f"{'Short title' if short else 'Title'} is {len(text)} characters, "
                f"over the {name} short-title limit of {p.title_limit}; "
                f"set short_title (6-16 characters) in publish.json")
        return "done", "" if short else pick(lang, "用标题作短标题",
                                             "Using title as short title")

    if kind == "description":
        text = (meta.get("description") or "").strip()
        if not text:
            return "skip", pick(lang, "无简介，", "No description, ")
        if step.limit and len(text) > step.limit:
            return "fail", pick(
                lang, f"简介 {len(text)} 字，超过{p.name}上限 {step.limit} 字",
                f"Description is {len(text)} characters, over the {name} "
                f"limit of {step.limit}")
        return "done", ""

    if kind == "body":
        body = (meta.get("description") or "").strip()
        note = ""
        if not body:
            body = (meta.get("title") or "").strip()
            note = pick(lang, "无正文，用标题代替", "No text; using title")
        if not body:
            return "fail", pick(lang, "无正文", "No text")
        if p.id == "x":
            _, limit = _x_body(meta)
        else:
            limits = [x for x in (p.body_limit, step.limit) if x]
            limit = min(limits) if limits else 0
        if limit and len(body) > limit:
            if p.id == "x" and _truthy(meta.get("thread")):
                n = math.ceil(len(body) / limit)
                return "done", pick(
                    lang, f"正文 {len(body)} 字，超过上限 {limit} 字，将拆为 {n} 条",
                    f"Text is {len(body)} characters, over the {limit} limit; "
                    f"will split into {n} posts")
            extra = pick(lang, "（Premium 账号可在 publish.json 调 x_char_limit）",
                         " (Premium accounts can raise x_char_limit in publish.json)") \
                if p.id == "x" else ""
            return "fail", pick(
                lang, f"正文 {len(body)} 字，超过{p.name}上限 {limit} 字{extra}",
                f"Text is {len(body)} characters, over the {name} limit "
                f"of {limit}{extra}")
        return "done", note

    if kind in ("tags", "topics"):
        tags = _as_items(meta.get("tags"))
        if step.max_items and len(tags) > step.max_items:
            return "fail", pick(
                lang, f"{step.label} {len(tags)} 个，超过上限 {step.max_items} 个",
                f"{len(tags)} {label.lower()}, over the max of {step.max_items}")
        if tags:
            return "done", joiner.join(("#" + t) if kind == "topics" else t
                                       for t in tags)
        return "skip", pick(lang, f"未填写{'话题' if kind == 'topics' else '标签'}，",
                            f"No {'topics' if kind == 'topics' else 'tags'}, ")

    if kind == "cover":
        return _cover_step(p, step, episode, lang)

    if kind == "type":
        if (meta.get("type") or "").strip():
            return "done", localize_label(meta["type"].strip(), lang)
        return "skip", pick(lang, "未设置，保留平台默认",
                            "Not set; keeping platform default")

    if kind == "category":
        if (meta.get("category") or "").strip():
            return "done", localize_label(meta["category"].strip(), lang)
        return "skip", pick(lang, "未设置，保留平台推荐",
                            "Not set; keeping platform recommendation")

    if kind == "decl_ai":
        # AI disclosure is optional: unset neither blocks nor warns;
        # the platform default stands
        if decl.get("ai_generated"):
            return "done", pick(lang, "已标注 AI 生成",
                                "AI-generated content declared")
        return "skip", pick(lang, "未设置（可选），保留平台默认",
                            "Not set (optional); keeping platform default")

    if kind == "decl_original":
        if decl.get("original"):
            return "done", pick(lang, "已声明原创", "Declared original")
        return "skip", pick(lang, "未声明原创，保留平台默认",
                            "Not declared; keeping platform default")

    if kind == "save_permission":
        if (meta.get("save_permission") or "").strip():
            return "done", localize_label(meta["save_permission"].strip(), lang)
        return "skip", pick(lang, "未设置，保留平台默认",
                            "Not set; keeping platform default")

    if kind == "chapters":
        if (meta.get("chapters") or "").strip():
            return "done", localize_label(meta["chapters"].strip(), lang)
        return "skip", pick(lang, "未设置，保留平台默认",
                            "Not set; keeping platform default")

    if kind == "privacy":
        if (meta.get("privacy") or "").strip():
            return "done", localize_label(meta["privacy"].strip(), lang)
        return "skip", pick(lang, "未填写隐私，保留平台默认",
                            "Privacy not set; keeping platform default")

    if kind in ("opt_text", "opt_select"):
        val = meta.get(step.key)
        text = "" if val is None or isinstance(val, bool) else str(val).strip()
        if not text:
            return "skip", pick(lang, "未设置，保留平台默认",
                                "Not set; keeping platform default")
        if step.limit and len(text) > step.limit:
            return "fail", pick(
                lang, f"{step.label} {len(text)} 字，超过上限 {step.limit} 字",
                f"{label} is {len(text)} characters, over the limit of {step.limit}")
        return "done", localize_label(text, lang) if kind == "opt_select" else text

    if kind == "opt_toggle":
        if _truthy(meta.get(step.key)):
            return "done", pick(lang, "已开启", "On")
        return "skip", pick(lang, "未开启，保留平台默认",
                            "Off; keeping platform default")

    if kind == "opt_chips":
        items = _as_items(meta.get(step.key))
        if not items:
            return "skip", pick(lang, "未设置，保留平台默认",
                                "Not set; keeping platform default")
        if step.max_items and len(items) > step.max_items:
            return "fail", pick(
                lang, f"{step.label} {len(items)} 个，超过上限 {step.max_items} 个",
                f"{len(items)} {label.lower()}, over the max of {step.max_items}")
        return "done", joiner.join(items)

    if kind == "reminder":
        return "skip", pick(lang, "需在平台页面手动完成",
                            "Do this manually on the upload page")

    if kind == "yt_chapters":
        return _derive_yt_chapters(meta, lang)

    if kind == "poll":
        options = _as_items(meta.get(step.key) or meta.get("poll_options"))
        if not options:
            return "skip", pick(lang, "未设置投票，保留平台默认",
                                "No poll set; keeping platform default")
        if len(options) < 2:
            return "fail", pick(
                lang, f"投票至少需要 2 个选项（当前 {len(options)} 个）",
                f"A poll needs at least 2 options (currently {len(options)})")
        if step.max_items and len(options) > step.max_items:
            return "fail", pick(
                lang, f"投票选项 {len(options)} 个，超过上限 {step.max_items} 个",
                f"{len(options)} poll options, over the max of {step.max_items}")
        if step.limit:
            for opt in options:
                if len(opt) > step.limit:
                    return "fail", pick(
                        lang, f"投票选项「{opt}」{len(opt)} 字，超过上限 {step.limit} 字",
                        f"Poll option “{opt}” is {len(opt)} characters, "
                        f"over the limit of {step.limit}")
        return "done", joiner.join(options)

    if kind == "thread":
        if not _truthy(meta.get("thread")):
            return "skip", pick(lang, "未开启长文拆串，保留平台默认",
                                "Thread splitting off; keeping platform default")
        body, limit = _x_body(meta)
        if limit and len(body) > limit:
            n = math.ceil(len(body) / limit)
            return "done", pick(
                lang, f"拆为 {n} 条（正文 {len(body)} 字 / 上限 {limit} 字）",
                f"Split into {n} posts (text {len(body)} characters / limit {limit})")
        return "done", pick(lang, "已开启，正文未超限，无需拆分",
                            "On; text is within the limit, no split needed")

    if kind == "schedule":
        raw = meta.get("schedule")
        if not raw:
            return "skip", pick(lang, "未设定时", "Not scheduled")
        dt = parse_schedule(raw)
        if dt is None:
            return "fail", pick(lang, f"定时格式错误：{raw}",
                                f"Invalid schedule format: {raw}")
        if dt <= now:
            return "fail", pick(lang, f"定时时间 {dt:%Y-%m-%d %H:%M} 已过期",
                                f"Schedule {dt:%Y-%m-%d %H:%M} has passed")
        return "done", pick(lang, f"定时 {dt:%Y-%m-%d %H:%M}",
                            f"Scheduled {dt:%Y-%m-%d %H:%M}")

    return "skip", pick(lang, f"未知步骤 {kind}", f"Unknown step {kind}")


def allowed_override_keys(platform_id: str) -> set[str]:
    """Editable metadata override keys allowed for a platform."""
    keys = {f.key for f in PLATFORMS[platform_id].fields if f.type != "cover"}
    if platform_id == "x":
        keys.add("x_char_limit")
    return keys


def copy_bundle(episode: dict, platform_ids, lang="en") -> list[dict]:
    """Resolved copy bundle per platform (shared by CLI, API, and Web UI)."""
    from .metadata import load_meta

    meta = load_meta(episode["path"], lang)
    bundles = []
    for pid in platform_ids:
        resolved = resolve_for_platform(meta, pid)
        fields = {}
        for f in PLATFORMS[pid].fields:
            if f.type == "cover":
                continue
            val = resolved.get(f.key)
            if val in (None, "", [], {}):
                continue
            fields[f.key] = val
        title = (resolved.get("short_title") if pid == "shipinhao"
                 else "") or resolved.get("title") or ""
        body = resolved.get("description") or ""
        tags = resolved.get("tags") or []
        lines = [t for t in (title, body) if t]
        if tags:
            lines.append(" ".join("#" + str(t).lstrip("#") for t in tags))
        bundles.append({
            "platform": pid,
            "name": PLATFORMS[pid].localized_name(lang),
            "upload_url": PLATFORMS[pid].upload_url,
            "title": title,
            "description": body,
            "tags": tags,
            "fields": fields,
            "text": "\n\n".join(lines),
        })
    return bundles


def derive_platform_result(platform_id: str, episode: dict, meta: dict,
                           now=None, lang="zh") -> dict:
    """One platform's full result card (step list + platform status)."""
    p = PLATFORMS[platform_id]
    resolved = resolve_for_platform(meta, platform_id)
    steps = []
    for step in p.steps:
        status, note = derive_step(p, step, episode, resolved, now=now,
                                   lang=lang)
        steps.append({"key": step.key,
                      "label": localize_label(step.label, lang),
                      "label_zh": step.label_zh, "label_en": step.label_en,
                      "kind": step.kind, "status": status, "note": note})
    critical_fail = any(s["status"] == "fail" and s["kind"] in CRITICAL_KINDS
                        for s in steps)
    status_key = "failed" if critical_fail else "pending"
    return {
        "id": p.id, "name": p.localized_name(lang),
        "name_zh": p.name_zh, "name_en": p.name_en,
        "group": localize_label(p.group, lang),
        "group_zh": p.group, "group_en": en_label(p.group),
        "upload_url": p.upload_url,
        "status": status_text(status_key, lang),
        "status_key": status_key,
        "steps": steps,
    }
