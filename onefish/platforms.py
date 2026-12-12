"""平台注册表（可插拔）：每个平台一个 PlatformDef 定义。

新增平台 = 在 PLATFORMS 里加一条定义（名称/分组/上传页 URL/封面比例/
标题字数上限/步骤清单/登录检测标记/选择器提示），步骤推导、校验、
UI 勾选、填写引擎都会自动覆盖它，不用改别处代码。

步骤 kind 决定如何根据一期数据推导就绪状态、以及填写时
用哪种选择器策略：
  upload / title / short_title / description / body / tags / topics /
  cover / type / category / decl_ai / decl_original / save_permission /
  chapters / privacy / schedule
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import datetime

from .metadata import resolve_for_platform

DEFAULT_PLATFORMS = ["douyin", "xiaohongshu", "shipinhao", "bilibili", "youtube"]


@dataclass
class StepDef:
    key: str
    label: str
    kind: str
    ratios: tuple = ()          # kind=cover 时需要的封面比例
    note_done: str = ""         # 完成时附带的人话说明（可选）


@dataclass
class FieldDef:
    """平台详情面板里的一个真实可填字段。

    key 对应元数据键（可带点，如 declarations.original），与
    metadata.resolve_for_platform / filler._do_step 消费的键保持一致。
    type: text / textarea / chips / select / toggle / datetime / cover
    """
    key: str
    label: str
    type: str
    limit: int = 0              # 字数上限，0 = 不校验
    help: str = ""
    placeholder: str = ""
    options: tuple = ()         # select 的选项（(value, label) 或纯字符串）
    ratios: tuple = ()          # cover 的比例槽位
    max_items: int = 0          # chips 个数上限


@dataclass
class PlatformDef:
    id: str
    name: str
    group: str                  # 国内 / 海外
    upload_url: str
    url_note: str = ""          # 入口不确定/需校准时写明，不编造深链
    title_limit: int = 0        # 0 = 不校验
    body_limit: int = 0         # 正文/文案上限，0 = 不校验
    covers: tuple = ()          # 需要的封面比例
    cover_strict: bool = True   # True: 缺指定比例即失败；False: 可用其它比例代替并注明
    steps: list = field(default_factory=list)
    fields: list = field(default_factory=list)   # 详情面板字段 schema（见 PLATFORM_FIELDS）
    login_markers: tuple = ("扫码登录", "请登录", "登录后", "Sign in", "Log in")
    selectors: dict = field(default_factory=dict)  # 填写的选择器提示（best-effort）


def _s(key, label, kind=None, ratios=(), note_done=""):
    return StepDef(key, label, kind or key, tuple(ratios), note_done)


PLATFORMS = {p.id: p for p in [
    # ---------------- 国内 ----------------
    PlatformDef(
        id="douyin", name="抖音", group="国内",
        upload_url="https://creator.douyin.com/creator-micro/content/upload",
        title_limit=55, covers=("4x3", "3x4"),
        steps=[
            _s("upload", "上传视频"),
            _s("title", "标题"),
            _s("description", "简介"),
            _s("topics", "话题"),
            _s("cover", "封面（横 4:3 + 竖 3:4）", ratios=("4x3", "3x4")),
            _s("decl_ai", "自主声明"),
            _s("save_permission", "保存权限"),
            _s("schedule", "定时发布"),
            _s("chapters", "视频章节"),
        ],
        selectors={"title": ["input[placeholder*='标题']", "input[placeholder*='≤55 字']"],
                   "description": ["div[contenteditable][data-placeholder*='简介']",
                                   "textarea[placeholder*='简介']"]},
    ),
    PlatformDef(
        id="xiaohongshu", name="小红书", group="国内",
        upload_url="https://creator.xiaohongshu.com/publish/publish?source=official",
        title_limit=20, covers=("3x4",),
        steps=[
            _s("upload", "上传视频"),
            _s("title", "标题"),
            _s("body", "正文"),
            _s("topics", "话题"),
            _s("decl_original", "原创声明"),
            _s("schedule", "定时发布"),
            _s("cover", "封面 3:4", ratios=("3x4",)),
        ],
        selectors={"title": ["input[placeholder*='标题']"],
                   "body": ["div[contenteditable]", "textarea[placeholder*='正文']"]},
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
            _s("decl_original", "原创声明"),
            _s("schedule", "定时发布"),
        ],
        selectors={"short_title": ["input[placeholder*='短标题']", "input[placeholder*='标题']"],
                   "description": ["div[contenteditable]", "textarea[placeholder*='简介']"]},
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
            _s("tags", "标签"),
            _s("description", "简介"),
            _s("cover", "封面 4:3", ratios=("4x3",)),
            _s("decl_ai", "创作声明"),
            _s("schedule", "定时发布"),
        ],
        selectors={"title": ["input[placeholder*='标题']"],
                   "description": ["div[contenteditable]", "textarea[placeholder*='简介']"],
                   "tags": ["input[placeholder*='标签']"]},
    ),
    PlatformDef(
        id="kuaishou", name="快手", group="国内",
        upload_url="https://cp.kuaishou.com/article/publish/video",
        title_limit=50, covers=("3x4",), cover_strict=False,
        steps=[
            _s("upload", "上传视频"),
            _s("title", "标题"),
            _s("topics", "话题"),
            _s("cover", "封面 3:4", ratios=("3x4",)),
            _s("decl_original", "原创声明"),
            _s("schedule", "定时发布"),
        ],
        selectors={"title": ["input[placeholder*='标题']", "textarea[placeholder*='描述']"]},
    ),
    PlatformDef(
        id="weibo", name="微博", group="国内",
        upload_url="https://studio.weibo.com",
        url_note="入口待校准",
        body_limit=2000, covers=("16x9",), cover_strict=False,
        steps=[
            _s("upload", "上传视频"),
            _s("body", "正文"),
            _s("topics", "话题"),
            _s("cover", "封面 16:9", ratios=("16x9",)),
            _s("schedule", "定时发布"),
        ],
        selectors={"body": ["textarea[placeholder*='新鲜事']", "div[contenteditable]"]},
    ),
    PlatformDef(
        id="zhihu", name="知乎", group="国内",
        upload_url="https://www.zhihu.com/creator",
        url_note="进站后点「发视频」",
        title_limit=50, covers=("16x9",), cover_strict=False,
        steps=[
            _s("upload", "上传视频"),
            _s("title", "标题"),
            _s("description", "简介"),
            _s("topics", "话题"),
            _s("cover", "封面 16:9", ratios=("16x9",)),
        ],
        selectors={"title": ["input[placeholder*='标题']"],
                   "description": ["textarea[placeholder*='简介']", "div[contenteditable]"]},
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
            _s("tags", "标签"),
            _s("cover", "封面 16:9", ratios=("16x9",)),
            _s("schedule", "定时发布"),
        ],
        selectors={"title": ["input[placeholder*='标题']"],
                   "description": ["textarea[placeholder*='简介']", "div[contenteditable]"]},
    ),
    # ---------------- 海外 ----------------
    PlatformDef(
        id="youtube", name="YouTube", group="海外",
        upload_url="https://studio.youtube.com",
        url_note="创建 → 上传视频",
        title_limit=100, covers=("16x9",),
        steps=[
            _s("upload", "上传视频"),
            _s("title", "标题"),
            _s("description", "说明"),
            _s("tags", "标签"),
            _s("cover", "自定义缩略图", ratios=("16x9",)),
            _s("privacy", "隐私"),
            _s("schedule", "定时发布"),
        ],
        selectors={"title": ["div[aria-label*='标题']", "div[aria-label*='Title']"],
                   "description": ["div[aria-label*='说明']", "div[aria-label*='Description']"]},
    ),
    PlatformDef(
        id="tiktok", name="TikTok", group="海外",
        upload_url="https://www.tiktok.com/tiktokstudio/upload",
        body_limit=2200, covers=("3x4",), cover_strict=False,
        steps=[
            _s("upload", "上传视频"),
            _s("body", "文案"),
            _s("topics", "话题"),
            _s("cover", "封面", ratios=("3x4",)),
            _s("privacy", "隐私"),
            _s("schedule", "定时发布"),
        ],
        selectors={"body": ["div[contenteditable]", "textarea[placeholder*='caption']"]},
    ),
    PlatformDef(
        id="x", name="X", group="海外",
        upload_url="https://x.com/compose/post",
        body_limit=280, covers=(),
        steps=[
            _s("upload", "上传视频"),
            _s("body", "正文"),
            _s("schedule", "定时发布"),
        ],
        selectors={"body": ["div[data-testid='tweetTextarea_0']", "div[contenteditable]"]},
    ),
    PlatformDef(
        id="instagram", name="Instagram", group="海外",
        upload_url="https://www.instagram.com",
        url_note="创建 → 帖子/Reels",
        body_limit=2200, covers=("3x4",), cover_strict=False,
        steps=[
            _s("upload", "上传视频"),
            _s("body", "说明"),
            _s("topics", "话题"),
            _s("cover", "封面", ratios=("3x4",)),
        ],
        selectors={"body": ["textarea[aria-label*='说明']", "textarea[aria-label*='caption']",
                            "div[contenteditable]"]},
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
            _s("cover", "封面", ratios=("3x4",)),
            _s("schedule", "定时发布"),
        ],
        selectors={"title": ["input[placeholder*='标题']", "input[placeholder*='Title']"],
                   "body": ["div[contenteditable]"]},
    ),
]}

PLATFORM_ORDER = list(PLATFORMS.keys())
CRITICAL_KINDS = {"upload", "title", "short_title", "body"}


# ---------------- 平台品牌色 / 头像字（UI 用，无外部 Logo） ----------------
PLATFORM_BRAND = {
    "douyin": ("抖", "#161823"), "xiaohongshu": ("红", "#ff2442"),
    "shipinhao": ("视", "#07c160"), "bilibili": ("B", "#00a1d6"),
    "kuaishou": ("快", "#ff4906"), "weibo": ("微", "#e6162d"),
    "zhihu": ("知", "#0066ff"), "xigua": ("西", "#fe2c55"),
    "youtube": ("Y", "#ff0000"), "tiktok": ("T", "#010101"),
    "x": ("X", "#000000"), "instagram": ("I", "#c13584"),
    "facebook": ("f", "#1877f2"),
}

# ---------------- 每平台真实字段 schema（详情面板据此渲染表单） ----------------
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
        _ta("description", "简介", 0, "", "简介"),
        _cover(("4x3",), "封面 4:3"),
        _tog("declarations.ai_generated", "创作声明 · 含 AI 生成内容",
             "含 AI 生成时开启"),
        _schedule(),
    ],
    "douyin": [
        _t("title", "标题", 55, "≤55 字", "标题"),
        _ta("description", "简介", 0, "", "简介"),
        _chips("tags", "话题", 0, "以 #话题 写入简介"),
        _cover(("4x3", "3x4"), "封面（横 4:3 + 竖 3:4）",
               "横、竖各一张"),
        _tog("declarations.ai_generated", "自主声明 · 含 AI 生成内容",
             "含 AI 生成时开启"),
        _sel("save_permission", "保存权限",
             [("", "保留平台默认"), "允许保存", "不允许保存"],
             ""),
        _tog("chapters", "视频章节 · 智能生成", ""),
        _schedule(),
    ],
    "xiaohongshu": [
        _t("title", "标题", 20, "≤20 字", "标题"),
        _ta("description", "正文", 0, "", "正文"),
        _chips("tags", "话题", 0, "以 #话题 写入正文"),
        _tog("declarations.original", "原创声明", ""),
        _cover(("3x4",), "封面 3:4"),
        _schedule(),
    ],
    "shipinhao": [
        _t("short_title", "短标题", 16, "6–16 字", "短标题"),
        _ta("description", "简介", 0, "", "简介"),
        _chips("tags", "话题", 0, "以 #话题 写入简介"),
        _cover(("3x4",), "封面 3:4"),
        _tog("declarations.original", "原创声明", ""),
        _schedule(),
    ],
    "kuaishou": [
        _t("title", "标题 / 描述", 50, "≤50 字", "描述"),
        _chips("tags", "话题", 0, "以 #话题 写入描述"),
        _cover(("3x4",), "封面 3:4"),
        _tog("declarations.original", "原创声明", ""),
        _schedule(),
    ],
    "weibo": [
        _ta("description", "正文", 2000, "≤2000 字", "正文"),
        _chips("tags", "话题", 0, "以 #话题# 写入正文"),
        _cover(("16x9",), "封面 16:9"),
        _schedule(),
    ],
    "zhihu": [
        _t("title", "标题", 50, "≤50 字", "标题"),
        _ta("description", "简介", 0, "", "简介"),
        _chips("tags", "话题", 0, ""),
        _cover(("16x9",), "封面 16:9"),
    ],
    "xigua": [
        _t("title", "标题", 30, "≤30 字", "标题"),
        _ta("description", "简介", 0, "", "简介"),
        _sel("category", "分区", [("", "保留平台推荐")] + list(_XIGUA_CATEGORIES)),
        _chips("tags", "标签", 0, "回车添加"),
        _cover(("16x9",), "封面 16:9"),
        _schedule(),
    ],
    "youtube": [
        _t("title", "标题", 100, "≤100 字", "标题"),
        _ta("description", "说明", 0, "", "说明"),
        _chips("tags", "标签", 0, "回车添加"),
        _cover(("16x9",), "自定义缩略图 16:9"),
        _sel("privacy", "隐私",
             [("", "保留平台默认"), "公开", "不公开", "私享"]),
        _schedule(),
    ],
    "tiktok": [
        _ta("description", "文案", 2200, "≤2200 字", "文案"),
        _chips("tags", "话题", 0, "以 #话题 写入文案"),
        _cover(("3x4",), "封面 3:4"),
        _sel("privacy", "隐私",
             [("", "保留平台默认"), "公开", "好友可见", "仅自己可见"]),
        _schedule(),
    ],
    "x": [
        _ta("description", "正文", 280,
            "≤280 字（x_char_limit 可调）",
            "正文"),
        _schedule(),
    ],
    "instagram": [
        _ta("description", "说明 / 文案", 2200, "≤2200 字", "说明"),
        _chips("tags", "话题", 0, "以 #话题 写入说明"),
        _cover(("3x4",), "封面 3:4"),
    ],
    "facebook": [
        _t("title", "标题", 0, "", "标题"),
        _ta("description", "说明", 0, "", "说明"),
        _cover(("3x4",), "封面 3:4"),
        _schedule(),
    ],
}

for _p in PLATFORMS.values():
    _p.fields = PLATFORM_FIELDS[_p.id]


def _field_public(f: FieldDef) -> dict:
    options = []
    for o in f.options:
        if isinstance(o, (list, tuple)):
            options.append({"value": o[0], "label": o[1]})
        else:
            options.append({"value": o, "label": o})
    return {"key": f.key, "label": f.label, "type": f.type, "limit": f.limit,
            "help": f.help, "placeholder": f.placeholder, "options": options,
            "ratios": list(f.ratios), "max_items": f.max_items}


def public_platforms() -> list:
    """给 UI 的平台清单（含字段 schema 与品牌色，不含选择器细节）。"""
    out = []
    for p in PLATFORMS.values():
        letter, color = PLATFORM_BRAND.get(p.id, (p.name[:1], "#6f6c63"))
        out.append({
            "id": p.id, "name": p.name, "group": p.group,
            "upload_url": p.upload_url, "url_note": p.url_note,
            "title_limit": p.title_limit, "body_limit": p.body_limit,
            "covers": list(p.covers), "cover_strict": p.cover_strict,
            "default": p.id in DEFAULT_PLATFORMS,
            "letter": letter, "color": color,
            "steps": [s.label for s in p.steps],
            "fields": [_field_public(f) for f in p.fields],
        })
    return out


def platform_readiness(episode: dict, meta: dict, now=None) -> dict:
    """每平台就绪度：用同一套推导算出待处理项 + 将填标题预览。

    返回 {platform_id: {ready, issues:[{label,note,kind}], preview}}。
    ready = 没有 fail 步骤（skip 不算问题，如没设定时）。
    """
    out = {}
    for pid, p in PLATFORMS.items():
        resolved = resolve_for_platform(meta, pid)
        issues = []
        for step in p.steps:
            status, note = derive_step(p, step, episode, resolved, now=now)
            if status == "fail":
                issues.append({"label": step.label, "note": note, "kind": step.kind})
        preview = (resolved.get("short_title") if pid == "shipinhao" else "") \
            or resolved.get("title") or resolved.get("description") or ""
        out[pid] = {"ready": not issues, "issues": issues,
                    "preview": preview.strip()[:80]}
    return out


def parse_schedule(raw):
    """把定时字符串解析成 aware datetime；解析不了返回 None。"""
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


def _cover_step(p: PlatformDef, step: StepDef, episode: dict):
    covers = episode.get("covers") or {}
    want = list(step.ratios)
    have = [r for r in want if covers.get(r)]
    missing = [r for r in want if not covers.get(r)]
    pretty = lambda r: r.replace("x", ":")
    if not missing:
        names = "、".join(os.path.basename(covers[r]) for r in want)
        if p.id == "youtube":
            return "done", f"已提交 {names}"
        if len(want) > 1:
            return "done", f"已传 {'、'.join(pretty(r) for r in want)}（检查裁剪）"
        return "done", "已上传，检查裁剪"
    if have:  # 部分比例齐全（如抖音只有横版）
        return "done", (f"已传 {'、'.join(pretty(r) for r in have)}；"
                        f"缺 {'、'.join(pretty(r) for r in missing)}，请手动补一张")
    # 指定比例全缺
    fallback = next((r for r in ("4x3", "3x4", "16x9", "any") if covers.get(r)), None)
    if fallback and not p.cover_strict:
        return "done", (f"没有 {pretty(want[0])} 封面，已用 {os.path.basename(covers[fallback])} "
                        f"代替，检查裁剪")
    names = " / ".join(f"封面-{r}.jpg" for r in missing)
    return "fail", f"缺 {names}"


def derive_step(p: PlatformDef, step: StepDef, episode: dict, meta: dict, now=None):
    """根据一期真实数据推导单步就绪状态 -> (status, note)。

    status: done / skip / fail。绝不无条件报成功：缺文件、缺字段、超字数
    都会如实落到 skip/fail 并写明原因。填写引擎复用同一套前置判断
    （数据层面的 skip 原因与就绪推导一致，页面层面的失败另行报告）。
    """
    now = now or datetime.now().astimezone()
    kind = step.kind
    decl = meta.get("declarations") or {}

    if kind == "upload":
        video = episode.get("video")
        if not video:
            return "fail", "无视频文件"
        try:
            size = _fmt_size(os.path.getsize(video))
        except OSError:
            size = "大小未知"
        return "done", f"{os.path.basename(video)}（{size}）"

    if kind == "title":
        title = (meta.get("title") or "").strip()
        if not title:
            return "fail", "未填写标题"
        if p.title_limit and len(title) > p.title_limit:
            return "fail", (f"标题 {len(title)} 字，超过{p.name}上限 {p.title_limit} 字，"
                            f"请改短或在 platforms.{p.id}.title 写平台版标题")
        return "done", ""

    if kind == "short_title":
        short = (meta.get("short_title") or "").strip()
        title = (meta.get("title") or "").strip()
        text = short or title
        if not text:
            return "fail", "未填写标题/短标题"
        if p.title_limit and len(text) > p.title_limit:
            return "fail", (f"{'短标题' if short else '标题'} {len(text)} 字，超过{p.name}短标题"
                            f"上限 {p.title_limit} 字，请在 publish.json 写 short_title（6–16 字）")
        return "done", "" if short else "用标题作短标题"

    if kind == "description":
        if (meta.get("description") or "").strip():
            return "done", ""
        return "skip", "无简介，"

    if kind == "body":
        body = (meta.get("description") or "").strip()
        note = ""
        if not body:
            body = (meta.get("title") or "").strip()
            note = "无正文，用标题代替"
        if not body:
            return "fail", "无正文"
        limit = meta.get("x_char_limit", 280) if p.id == "x" else p.body_limit
        if limit and len(body) > limit:
            extra = "（Premium 账号可在 publish.json 调 x_char_limit）" if p.id == "x" else ""
            return "fail", f"正文 {len(body)} 字，超过{p.name}上限 {limit} 字{extra}"
        return "done", note

    if kind in ("tags", "topics"):
        tags = meta.get("tags") or []
        if tags:
            return "done", "、".join(("#" + t) if kind == "topics" else t for t in tags)
        return "skip", f"未填写{'话题' if kind == 'topics' else '标签'}，"

    if kind == "cover":
        return _cover_step(p, step, episode)

    if kind == "type":
        if (meta.get("type") or "").strip():
            return "done", meta["type"].strip()
        return "skip", "未设置，保留平台默认"

    if kind == "category":
        if (meta.get("category") or "").strip():
            return "done", meta["category"].strip()
        return "skip", f"未设置，保留平台推荐"

    if kind == "decl_ai":
        if decl.get("ai_generated"):
            return "done", "已标注 AI 生成"
        return "done", "无需标注" if p.id == "bilibili" else "无需添加"

    if kind == "decl_original":
        if decl.get("original"):
            return "done", "已声明原创"
        return "skip", "未声明原创，保留平台默认"

    if kind == "save_permission":
        if (meta.get("save_permission") or "").strip():
            return "done", meta["save_permission"].strip()
        return "skip", "未设置，保留平台默认"

    if kind == "chapters":
        if (meta.get("chapters") or "").strip():
            return "done", meta["chapters"].strip()
        return "skip", "未设置，保留平台默认"

    if kind == "privacy":
        if (meta.get("privacy") or "").strip():
            return "done", meta["privacy"].strip()
        return "skip", "未填写隐私，保留平台默认"

    if kind == "schedule":
        raw = meta.get("schedule")
        if not raw:
            return "skip", "未设定时"
        dt = parse_schedule(raw)
        if dt is None:
            return "fail", f"定时格式错误：{raw}"
        if dt <= now:
            return "fail", f"定时时间 {dt:%Y-%m-%d %H:%M} 已过期"
        return "done", f"定时 {dt:%Y-%m-%d %H:%M}"

    return "skip", f"未知步骤 {kind}"


def derive_platform_result(platform_id: str, episode: dict, meta: dict, now=None) -> dict:
    """一个平台的完整结果卡（步骤清单 + 平台状态）。"""
    p = PLATFORMS[platform_id]
    resolved = resolve_for_platform(meta, platform_id)
    steps = []
    for step in p.steps:
        status, note = derive_step(p, step, episode, resolved, now=now)
        steps.append({"key": step.key, "label": step.label, "kind": step.kind,
                      "status": status, "note": note})
    critical_fail = any(s["status"] == "fail" and s["kind"] in CRITICAL_KINDS
                        for s in steps)
    return {
        "id": p.id, "name": p.name, "group": p.group,
        "upload_url": p.upload_url,
        "status": "失败" if critical_fail else "待发布",
        "steps": steps,
    }
