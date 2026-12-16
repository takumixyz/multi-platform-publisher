"""Runtime challenge circuit-breaker (zero bypass, zero solving).

Detects 11 classes of login/anti-bot/verification/restriction challenges:
  1. login_wall
  2. google_insecure_browser
  3. captcha_slider
  4. captcha_click
  5. captcha_turnstile
  6. captcha_arkose
  7. sms_or_2fa
  8. qr_verify
  9. rate_limit
 10. account_restricted
 11. browser_unsupported

Hard invariants:
- NEVER attempt to solve, click, drag, type into, or bypass any challenge.
- On detection: stop automating that platform immediately, capture ONE
  redacted snapshot (no cookies, tokens, or passwords), bring tab to
  front, set card status_key="needs_human", attach challenge payload,
  record per-platform cooldown_until.
- Opt-in C8 auto-resume (default OFF): ONLY for eligible challenge kinds
  (NEVER rate_limit / account_restricted / browser_unsupported), read-only
  DOM/text polling every AUTO_RESUME_POLL_S seconds up to
  AUTO_RESUME_TIMEOUT_S seconds, max AUTO_RESUME_MAX resumes per platform
  per run, with ZERO mutating page interactions during waiting.
"""
from __future__ import annotations

import asyncio
import json
import random
import re
import time
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Awaitable, Callable, Sequence
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from .engine import _FILE_LOCK, app_home
from .i18n import pick

CHALLENGE_KINDS: tuple[str, ...] = (
    "login_wall",
    "google_insecure_browser",
    "captcha_slider",
    "captcha_click",
    "captcha_turnstile",
    "captcha_arkose",
    "sms_or_2fa",
    "qr_verify",
    "rate_limit",
    "account_restricted",
    "browser_unsupported",
)

# C8 auto-resume constants (opt-in, default OFF)
AUTO_RESUME_POLL_S = 3
AUTO_RESUME_TIMEOUT_S = 600
AUTO_RESUME_MAX = 2

AUTO_RESUME_ELIGIBLE_KINDS: frozenset[str] = frozenset({
    "login_wall",
    "captcha_slider",
    "captcha_click",
    "captcha_turnstile",
    "captcha_arkose",
    "sms_or_2fa",
    "qr_verify",
    "google_insecure_browser",
})

AUTO_RESUME_FORBIDDEN_KINDS: frozenset[str] = frozenset({
    "rate_limit",
    "account_restricted",
    "browser_unsupported",
})

COOLDOWN_SECONDS: dict[str, int] = {
    "rate_limit": 900,
    "account_restricted": 1800,
    "captcha_slider": 300,
    "captcha_click": 300,
    "captcha_turnstile": 300,
    "captcha_arkose": 300,
    "sms_or_2fa": 180,
    "qr_verify": 180,
    "google_insecure_browser": 120,
    "browser_unsupported": 120,
    "login_wall": 60,
}

# Read-only selectors probed during challenge detection (never clicked!).
CHALLENGE_PROBE_SELECTORS: tuple[tuple[str, str], ...] = (
    ("captcha_turnstile", "iframe[src*='challenges.cloudflare.com/turnstile']"),
    ("captcha_turnstile", "iframe[src*='cf-turnstile']"),
    ("captcha_turnstile", ".cf-turnstile"),
    ("captcha_turnstile", "#cf-turnstile"),
    ("captcha_arkose", "iframe[src*='arkoselabs.com']"),
    ("captcha_arkose", "iframe[src*='funcaptcha']"),
    ("captcha_arkose", "[data-arkose]"),
    ("captcha_slider", ".secsdk-captcha-wrapper"),
    ("captcha_slider", ".geetest_panel"),
    ("captcha_slider", ".geetest_slider"),
    ("captcha_slider", "#nc_1_n1z"),
    ("captcha_slider", ".tcaptcha-transform"),
    ("captcha_slider", ".yidun_slider"),
    ("captcha_click", "iframe[src*='google.com/recaptcha']"),
    ("captcha_click", "iframe[src*='hcaptcha.com']"),
    ("captcha_click", ".g-recaptcha"),
    ("captcha_click", ".h-captcha"),
)

_STRONG_LOGIN_MARKERS = (
    "扫码登录", "请登录", "登录后", "Sign in to continue",
    "Email or phone", "手机号登录", "验证码登录",
)

_GOOGLE_INSECURE_TEXT = (
    "this browser or app may not be secure",
    "try using a different browser",
    "couldn't sign you in",
    "此浏览器或应用可能不安全",
    "请尝试使用其他浏览器",
    "无法登录您的帐号",
    "无法登录您的账号",
)

_BROWSER_UNSUPPORTED_TEXT = (
    "browser is not supported",
    "browser not supported",
    "unsupported browser",
    "your browser is no longer supported",
    "please use google chrome",
    "switch to chrome",
    "not supported on firefox",
    "当前浏览器不支持",
    "不支持当前浏览器",
    "不支持该浏览器",
    "浏览器版本过低",
    "请更换浏览器",
    "建议使用 chrome",
    "请使用 chrome",
    "请使用谷歌浏览器",
    "暂不支持此浏览器",
    "请升级您的浏览器",
)

_TURNSTILE_FRAME_OR_URL = (
    "challenges.cloudflare.com/turnstile",
    "cf-turnstile",
    "cdn-cgi/challenge-platform",
)
_TURNSTILE_HTML_MARKERS = (
    "cf-turnstile",
    "challenges.cloudflare.com/turnstile",
    "cdn-cgi/challenge-platform",
)
_TURNSTILE_TEXT = (
    "verify you are human",
    "checking your browser",
    "just a moment...",
    "验证您是真人",
)

_ARKOSE_FRAME_OR_URL = (
    "arkoselabs.com",
    "funcaptcha",
    "client-api.arkoselabs.com",
    "enforcement-frame",
)
_ARKOSE_HTML_MARKERS = (
    "data-arkose",
    "funcaptcha",
    "enforcement-frame",
)
_ARKOSE_TEXT = (
    "funcaptcha",
    "arkose",
    "solve this puzzle to protect your account",
    "pick the image that is the correct way up",
)

_SLIDER_FRAME_OR_URL = (
    "verifycenter",
    "captcha_verify",
    "tcaptcha",
    "secsdk-captcha",
)
_SLIDER_HTML_MARKERS = (
    "secsdk-captcha",
    "geetest_slider",
    "geetest_panel",
    "gt_slider",
    "nc_1_n1z",
    "yidun_slider",
    "tcaptcha-transform",
    "baxia-dialog",
)
_SLIDER_TEXT = (
    "拖动滑块",
    "向右滑动",
    "滑动拼图",
    "滑块验证",
    "按住左边滑块",
    "拖动下方滑块",
    "拖动滑块使图片角度为正",
    "旋转图片完成验证",
    "slide to verify",
    "drag the slider",
    "slide to complete the puzzle",
    "slider captcha",
)

_CLICK_CAPTCHA_FRAME_OR_URL = (
    "google.com/recaptcha",
    "hcaptcha.com",
    "geetest_click",
)
_CLICK_CAPTCHA_HTML_MARKERS = (
    "g-recaptcha",
    "h-captcha",
    "geetest_click",
    "yidun_intellisense",
)
_CLICK_CAPTCHA_TEXT = (
    "依次点击",
    "按顺序点击",
    "点选文字",
    "请点击下图中的",
    "点击图片中",
    "进行人机验证",
    "人机身份验证",
    "select all images",
    "click each image",
    "i'm not a robot",
    "i am not a robot",
)

_SMS_2FA_URL = (
    "two_step_verification",
    "/checkpoint",
    "challenge/ipp",
    "challenge/totp",
    "/2fa",
    "/mfa",
    "sms_verify",
    "verify_code",
)
_SMS_2FA_TEXT = (
    "短信验证",
    "手机验证码",
    "输入验证码",
    "获取短信验证码",
    "两步验证",
    "双重验证",
    "二次验证",
    "身份验证器",
    "动态口令",
    "2-step verification",
    "two-step verification",
    "two-factor",
    "enter the verification code",
    "enter verification code",
    "verification code sent",
    "one-time code",
    "security code",
    "authenticator app",
    "confirm your identity",
    "verify it's you",
    "approve this sign-in",
)

_QR_VERIFY_URL = (
    "qrverify",
    "verify_qr",
    "qr_verify",
    "qrcode_verify",
)
_QR_VERIFY_TEXT = (
    "扫码验证",
    "微信扫码验证",
    "手机扫码验证",
    "扫描二维码验证",
    "请使用手机扫码确认",
    "扫描下方二维码完成验证",
    "扫码完成安全验证",
    "scan the qr code to verify",
    "qr code verification",
    "verify with qr",
    "scan qr to confirm",
)

_RATE_LIMIT_URL = (
    "rate_limit",
    "ratelimit",
    "too_many_requests",
    "throttl",
)
_RATE_LIMIT_TEXT = (
    "操作频繁",
    "操作过于频繁",
    "请求过于频繁",
    "验证过于频繁",
    "访问过于频繁",
    "请稍后再试",
    "触发风控",
    "风控拦截",
    "v_voucher",
    "too many requests",
    "rate limit",
    "rate limited",
    "slow down",
    "temporarily blocked",
    "unusual traffic",
    "we suspect automated behavior",
    "automated behavior on your account",
)
_RATE_LIMIT_RE = re.compile(
    r"(?:\b-352\b|(?:http|error|code|status|错误码)[:：\s]*4(?:12|29|61)\b)",
    re.I,
)

_ACCOUNT_RESTRICTED_URL = (
    "account_locked",
    "account_suspended",
    "/suspended",
    "/restricted",
    "account/access",
)
_ACCOUNT_RESTRICTED_TEXT = (
    "账号异常",
    "帐号异常",
    "账号已被封禁",
    "账号已封禁",
    "账号受限",
    "帐号受限",
    "功能受限",
    "禁止投稿",
    "禁止发布",
    "违规限制",
    "账号冻结",
    "account suspended",
    "account locked",
    "account restricted",
    "account has been locked",
    "account has been suspended",
    "account is restricted",
    "permanently suspended",
    "temporarily locked",
    "your account is locked",
    "temporarily restricted",
    "publishing is disabled",
    "upload disabled",
)


@dataclass
class ChallengeHit:
    kind: str
    detail: str
    evidence: str = ""
    url: str = ""
    snapshot: str = ""

    def to_card_dict(self) -> dict:
        return {
            "kind": self.kind,
            "detail": self.detail,
            "snapshot": self.snapshot,
        }


def _default_detail(kind: str, lang: str = "zh") -> str:
    msgs = {
        "login_wall": (
            "检测到登录墙：请在前台浏览器标签页手动登录，完成后再重试",
            "Sign-in wall detected: sign in manually in the front browser tab, then retry",
        ),
        "google_insecure_browser": (
            "Google 提示当前浏览器可能不安全：请切换浏览器引擎为 chrome 或使用 CDP 接管已登录浏览器",
            "Google flagged this browser as insecure: switch the browser engine to 'chrome' or connect via CDP",
        ),
        "captcha_slider": (
            "检测到滑块/拼图验证码：已立即停止自动化，请在前台标签页手动完成验证",
            "Slider/puzzle CAPTCHA detected: automation stopped immediately; complete verification manually in the front tab",
        ),
        "captcha_click": (
            "检测到点选/图文人机验证：已立即停止自动化，请在前台标签页手动完成验证",
            "Click/image CAPTCHA detected: automation stopped immediately; complete verification manually in the front tab",
        ),
        "captcha_turnstile": (
            "检测到 Cloudflare Turnstile 人机验证：已立即停止自动化，请在前台标签页手动完成验证",
            "Cloudflare Turnstile challenge detected: automation stopped immediately; verify manually in the front tab",
        ),
        "captcha_arkose": (
            "检测到 Arkose/FunCaptcha 人机验证：已立即停止自动化，请在前台标签页手动完成验证",
            "Arkose/FunCaptcha challenge detected: automation stopped immediately; verify manually in the front tab",
        ),
        "sms_or_2fa": (
            "检测到短信验证码或二次验证（2FA）：已立即停止自动化，请在前台标签页手动完成验证",
            "SMS or 2FA verification detected: automation stopped immediately; complete verification manually in the front tab",
        ),
        "qr_verify": (
            "检测到扫码安全验证：已立即停止自动化，请在前台标签页用手机扫码确认",
            "QR security verification detected: automation stopped immediately; scan the QR code in the front tab",
        ),
        "rate_limit": (
            "检测到平台限流/风控拦截：已立即停止操作并进入冷却期，请稍后再试",
            "Platform rate limit / risk control detected: stopped immediately and entered cooldown; try again later",
        ),
        "account_restricted": (
            "检测到账号受限或封禁提示：已立即停止操作，请在前台标签页检查账号状态",
            "Account restriction or lock detected: stopped immediately; check your account status in the front tab",
        ),
        "browser_unsupported": (
            "平台提示当前浏览器内核不受支持（Camoucat/Firefox 可能不兼容该页）：建议将浏览器引擎切换为 chrome 后重试",
            "Platform reported this browser is not supported (Camoucat/Firefox may be unsupported here): switch browser engine to 'chrome' and try again",
        ),
    }
    zh, en = msgs.get(kind, (
        f"检测到需要人工处理的验证（{kind}）",
        f"Human intervention required ({kind})",
    ))
    return pick(lang, zh, en)


# ---------------------------------------------------------------- redaction

_SENSITIVE_PARAM_KEYS = (
    "token", "code", "auth", "key", "secret", "pass", "pwd", "cookie",
    "session", "sid", "ticket", "sig", "csrf", "xsrf", "nonce", "state",
    "jwt", "bearer", "access", "refresh", "verify", "credential",
)

_JWT_RE = re.compile(r"eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}")
_BEARER_RE = re.compile(r"(Bearer\s+)[A-Za-z0-9._~+/=-]{10,}", re.I)
_JSON_SECRET_RE = re.compile(
    r'(["\'](?:access_token|refresh_token|id_token|csrf_token|xsrf_token|'
    r'session_id|sessionid|cookie|cookies|password|passwd|secret|auth_token|'
    r'token|api_key|apikey)["\']\s*[:=]\s*["\'])([^"\']*)(["\'])',
    re.I,
)
_PASSWORD_INPUT_VAL_RE = re.compile(
    r'(<input\b[^>]*\btype\s*=\s*["\']?password["\']?[^>]*\bvalue\s*=\s*["\'])([^"\']*)(["\'])',
    re.I,
)
_PASSWORD_INPUT_VAL_REV_RE = re.compile(
    r'(<input\b[^>]*\bvalue\s*=\s*["\'])([^"\']*)(["\'][^>]*\btype\s*=\s*["\']?password["\']?)',
    re.I,
)
_SENSITIVE_INPUT_VAL_RE = re.compile(
    r'(<input\b[^>]*\bname\s*=\s*["\']?[^"\'>\s]*(?:pass|pwd|token|csrf|otp|secret|code)[^"\'>\s]*["\']?[^>]*\bvalue\s*=\s*["\'])([^"\']*)(["\'])',
    re.I,
)
_SENSITIVE_INPUT_VAL_REV_RE = re.compile(
    r'(<input\b[^>]*\bvalue\s*=\s*["\'])([^"\']*)(["\'][^>]*\bname\s*=\s*["\']?[^"\'>\s]*(?:pass|pwd|token|csrf|otp|secret|code)[^"\'>\s]*["\']?)',
    re.I,
)
_IFRAME_SRC_RE = re.compile(r'<iframe\b[^>]*\bsrc\s*=\s*["\']([^"\']+)["\']', re.I)
_COOKIE_HEADER_RE = re.compile(
    r'((?:set-cookie|cookie|document\.cookie)\s*[:=]\s*)([^\r\n;<>"]{4,})',
    re.I,
)
_URL_IN_HTML_RE = re.compile(r'https?://[^\s"\'<>]+', re.I)


def redact_url(url: str) -> str:
    """Strip userinfo and redact sensitive query/fragment parameters."""
    raw = str(url or "")
    if not raw:
        return ""
    try:
        parts = urlsplit(raw)
    except Exception:
        return raw
    netloc = parts.netloc
    if "@" in netloc:
        netloc = netloc.rsplit("@", 1)[1]
    query_pairs = parse_qsl(parts.query, keep_blank_values=True)
    redacted_q = []
    for k, v in query_pairs:
        kl = k.lower()
        if any(s in kl for s in _SENSITIVE_PARAM_KEYS):
            redacted_q.append((k, "REDACTED"))
        else:
            redacted_q.append((k, v))
    new_query = urlencode(redacted_q, doseq=True) if redacted_q else ""
    frag = parts.fragment
    if frag and any(s in frag.lower() for s in _SENSITIVE_PARAM_KEYS):
        frag = "REDACTED"
    return urlunsplit((parts.scheme, netloc, parts.path, new_query, frag))


def redact_html(html: str, max_chars: int = 200_000) -> str:
    """Scrub passwords, cookies, JWTs, bearer tokens, and sensitive query params."""
    text = str(html or "")[:max_chars]
    text = _PASSWORD_INPUT_VAL_RE.sub(r"\1[REDACTED]\3", text)
    text = _PASSWORD_INPUT_VAL_REV_RE.sub(r"\1[REDACTED]\3", text)
    text = _SENSITIVE_INPUT_VAL_RE.sub(r"\1[REDACTED]\3", text)
    text = _SENSITIVE_INPUT_VAL_REV_RE.sub(r"\1[REDACTED]\3", text)
    text = _JSON_SECRET_RE.sub(r"\1[REDACTED]\3", text)
    text = _JWT_RE.sub("[REDACTED_JWT]", text)
    text = _BEARER_RE.sub(r"\1[REDACTED]", text)
    text = _COOKIE_HEADER_RE.sub(r"\1[REDACTED]", text)
    text = _URL_IN_HTML_RE.sub(lambda m: redact_url(m.group(0)), text)
    return text


_SNAPSHOT_MAX_FILES = 100


def _prune_snapshots(snap_dir: Path, max_files: int = _SNAPSHOT_MAX_FILES) -> None:
    try:
        files = [p for p in snap_dir.iterdir() if p.is_file()]
        if len(files) <= max_files:
            return

        def _mtime(p: Path) -> int:
            try:
                return p.stat().st_mtime_ns
            except OSError:
                return 0

        files.sort(key=_mtime, reverse=True)
        for old in files[max_files:]:
            try:
                old.unlink()
            except OSError:
                pass
    except OSError:
        pass


async def capture_redacted_snapshot(
    page,
    platform_id: str,
    kind: str,
    *,
    base_dir: Path | None = None,
) -> str:
    """Capture ONE redacted snapshot (.png + redacted .html) on challenge hit."""
    try:
        snap_dir = base_dir if base_dir is not None else (app_home() / "snapshots")
        snap_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        base = snap_dir / f"{platform_id}-challenge-{kind}-{stamp}"
        saved = []
        shot_fn = getattr(page, "screenshot", None)
        if callable(shot_fn):
            try:
                await shot_fn(path=str(base) + ".png")
                saved.append(str(base) + ".png")
            except Exception:
                pass
        content_fn = getattr(page, "content", None)
        if callable(content_fn):
            try:
                raw_html = await content_fn()
                header = f"<!-- url: {redact_url(getattr(page, 'url', ''))} | kind: {kind} -->\n"
                Path(str(base) + ".html").write_text(
                    header + redact_html(raw_html), encoding="utf-8"
                )
                saved.append(str(base) + ".html")
            except Exception:
                pass
        if saved:
            _prune_snapshots(snap_dir)
        return saved[0] if saved else ""
    except Exception:
        return ""


# ---------------------------------------------------------------- classification

def _any_substr(haystack: str, needles: Sequence[str]) -> str:
    for n in needles:
        if n and n.lower() in haystack:
            return n
    return ""


def _is_login_wall(url_low: str, head: str, login_markers: Sequence[str]) -> str:
    for k in ("login", "passport", "signin", "sign_in", "/auth/login"):
        if k in url_low:
            return f"url:{k}"
    for m in _STRONG_LOGIN_MARKERS:
        if m in head:
            return m
    if len(head.strip()) < 30:
        return ""
    if any(m in head for m in login_markers) and not any(
        k in head for k in ("上传视频", "发布视频", "Upload video")
    ):
        for m in login_markers:
            if m in head:
                return m
    return ""


def classify_challenge(
    url: str,
    text: str,
    *,
    html: str = "",
    frame_urls: Sequence[str] = (),
    selector_hits: Sequence[tuple[str, str]] = (),
    login_markers: Sequence[str] = (),
    lang: str = "zh",
) -> ChallengeHit | None:
    """Pure, deterministic classifier covering all 11 challenge kinds.

    Priority puts specific blockers (Google insecure browser, browser
    unsupported, CAPTCHAs, 2FA/QR, rate limit, account restricted) ahead
    of generic `login_wall` so specific guidance is never masked.
    """
    safe_url = redact_url(url)
    url_low = str(url or "").lower()
    head_raw = (text or "")[:8000]
    head_low = head_raw.lower()
    html_raw = (html or "")[:60000]
    html_low = html_raw.lower()
    iframe_srcs = " ".join(m.group(1).lower() for m in _IFRAME_SRC_RE.finditer(html_raw))
    frames_low = " ".join(str(u or "").lower() for u in (frame_urls or ()))
    url_and_frames = f"{url_low}\n{frames_low}\n{iframe_srcs}"

    def make(kind: str, ev: str) -> ChallengeHit:
        return ChallengeHit(
            kind=kind,
            detail=_default_detail(kind, lang),
            evidence=ev,
            url=safe_url,
        )

    # 1. Google insecure browser block
    ev = _any_substr(head_low, _GOOGLE_INSECURE_TEXT)
    if ev or ("accounts.google.com" in url_low and ("not be secure" in head_low or "不安全" in head_low)):
        return make("google_insecure_browser", ev or "accounts.google.com:insecure")

    # 2. Browser unsupported (Camoucat/Firefox incompatibility -> advise chrome)
    ev = _any_substr(head_low, _BROWSER_UNSUPPORTED_TEXT)
    if ev:
        return make("browser_unsupported", ev)

    # 3. Direct DOM selector hits (Turnstile / Arkose / Slider / Click)
    for hit_kind, hit_sel in (selector_hits or ()):
        if hit_kind in CHALLENGE_KINDS:
            return make(hit_kind, f"selector:{hit_sel}")

    # 4. Cloudflare Turnstile
    ev = (
        _any_substr(url_and_frames, _TURNSTILE_FRAME_OR_URL)
        or _any_substr(html_low, _TURNSTILE_HTML_MARKERS)
        or _any_substr(head_low, _TURNSTILE_TEXT)
    )
    if ev:
        return make("captcha_turnstile", ev)
    if "cloudflare" in head_low and any(w in head_low for w in ("human", "verify", "security", "真人", "验证")):
        return make("captcha_turnstile", "cloudflare+verify")

    # 5. Arkose / FunCaptcha
    ev = (
        _any_substr(url_and_frames, _ARKOSE_FRAME_OR_URL)
        or _any_substr(html_low, _ARKOSE_HTML_MARKERS)
        or _any_substr(head_low, _ARKOSE_TEXT)
    )
    if ev:
        return make("captcha_arkose", ev)

    # 6. Slider / puzzle CAPTCHA
    ev = (
        _any_substr(url_and_frames, _SLIDER_FRAME_OR_URL)
        or _any_substr(html_low, _SLIDER_HTML_MARKERS)
        or _any_substr(head_low, _SLIDER_TEXT)
    )
    if ev:
        return make("captcha_slider", ev)

    # 7. Click / image CAPTCHA (reCAPTCHA / hCaptcha / Geetest click)
    ev = (
        _any_substr(url_and_frames, _CLICK_CAPTCHA_FRAME_OR_URL)
        or _any_substr(html_low, _CLICK_CAPTCHA_HTML_MARKERS)
        or _any_substr(head_low, _CLICK_CAPTCHA_TEXT)
    )
    if ev:
        return make("captcha_click", ev)

    # 8. Account restricted / suspended / locked
    ev = _any_substr(url_low, _ACCOUNT_RESTRICTED_URL) or _any_substr(head_low, _ACCOUNT_RESTRICTED_TEXT)
    if ev:
        return make("account_restricted", ev)

    # 9. Rate limit / anti-bot throttle
    ev = _any_substr(url_low, _RATE_LIMIT_URL) or _any_substr(head_low, _RATE_LIMIT_TEXT)
    if ev:
        return make("rate_limit", ev)
    m_rl = _RATE_LIMIT_RE.search(head_raw)
    if m_rl:
        return make("rate_limit", m_rl.group(0))

    # 10. QR verification (distinct from plain QR login wall)
    ev = _any_substr(url_low, _QR_VERIFY_URL) or _any_substr(head_low, _QR_VERIFY_TEXT)
    if ev:
        return make("qr_verify", ev)

    # 11. SMS / 2FA / Checkpoint
    ev = _any_substr(url_low, _SMS_2FA_URL) or _any_substr(head_low, _SMS_2FA_TEXT)
    if ev:
        return make("sms_or_2fa", ev)

    # 12. Generic login wall
    ev = _is_login_wall(url_low, head_raw, login_markers)
    if ev:
        return make("login_wall", ev)

    return None


async def detect(page, platform=None, *, lang: str = "zh") -> ChallengeHit | None:
    """Read-only probe of `page` for any of the 11 challenge kinds.

    NEVER clicks, types, fills, moves the mouse, or reloads the page.
    """
    if page is None:
        return None
    url = str(getattr(page, "url", "") or "")

    text = ""
    inner_fn = getattr(page, "inner_text", None)
    if callable(inner_fn):
        try:
            text = await inner_fn("body", timeout=2000)
        except TypeError:
            try:
                text = await inner_fn("body")
            except Exception:
                text = ""
        except Exception:
            text = ""

    frame_urls = []
    frames = getattr(page, "frames", None)
    if frames:
        try:
            for fr in frames:
                fu = getattr(fr, "url", None)
                if fu:
                    frame_urls.append(str(fu))
        except Exception:
            pass

    html = ""
    content_fn = getattr(page, "content", None)
    if callable(content_fn):
        try:
            html = str(await content_fn() or "")
        except Exception:
            html = ""

    selector_hits: list[tuple[str, str]] = []
    locator_fn = getattr(page, "locator", None)
    if callable(locator_fn):
        for kind, sel in CHALLENGE_PROBE_SELECTORS:
            try:
                group = locator_fn(sel)
                count_fn = getattr(group, "count", None)
                if callable(count_fn):
                    cnt = await count_fn()
                    if isinstance(cnt, int) and cnt > 0:
                        first = getattr(group, "first", group)
                        vis_fn = getattr(first, "is_visible", None)
                        if callable(vis_fn):
                            try:
                                visible = bool(await vis_fn(timeout=300))
                            except TypeError:
                                visible = bool(await vis_fn())
                            except Exception:
                                visible = False
                            if not visible:
                                continue
                        selector_hits.append((kind, sel))
                        break
            except Exception:
                continue

    markers = getattr(platform, "login_markers", ()) if platform is not None else ()
    return classify_challenge(
        url,
        text,
        html=html,
        frame_urls=frame_urls,
        selector_hits=selector_hits,
        login_markers=markers,
        lang=lang,
    )


# Backward-friendly alias
probe_page = detect


# ---------------------------------------------------------------- C8 read-only auto-resume

_GENERIC_FORM_ANCHOR_SELECTORS: tuple[str, ...] = (
    "input[type='file']",
    "input[placeholder*='标题']",
    "input[placeholder*='Title']",
    "div[contenteditable='true']",
    "textarea",
)
_GENERIC_FORM_ANCHOR_TEXTS: tuple[str, ...] = (
    "上传视频",
    "发布视频",
    "选择视频",
    "Upload video",
    "Select files",
    "标题",
    "简介",
    "文案",
    "Caption",
    "Title",
)


async def has_form_anchor(page, platform=None) -> bool:
    """Strictly read-only check that the platform's upload/form page is ready.

    NEVER clicks, types, presses keys, moves mouse, or reloads.
    """
    if page is None:
        return False

    selectors: list[str] = []
    if platform is not None:
        spec = getattr(platform, "upload_ready", None) or {}
        if isinstance(spec, dict):
            for key in ("ready_selectors", "selectors"):
                vals = spec.get(key) or ()
                if isinstance(vals, str):
                    vals = (vals,)
                for s in vals:
                    if s and s not in selectors:
                        selectors.append(str(s))
        plat_sels = getattr(platform, "selectors", None) or {}
        for key in ("upload", "title", "short_title", "description", "body"):
            vals = plat_sels.get(key) or ()
            if isinstance(vals, str):
                vals = (vals,)
            for s in vals:
                if s and s not in selectors:
                    selectors.append(str(s))
    for s in _GENERIC_FORM_ANCHOR_SELECTORS:
        if s not in selectors:
            selectors.append(s)

    locator_fn = getattr(page, "locator", None)
    if callable(locator_fn):
        for sel in selectors:
            try:
                group = locator_fn(sel)
                count_fn = getattr(group, "count", None)
                if callable(count_fn):
                    cnt = await count_fn()
                    if isinstance(cnt, int) and cnt > 0:
                        first = getattr(group, "first", group)
                        vis_fn = getattr(first, "is_visible", None)
                        if callable(vis_fn):
                            try:
                                if await vis_fn(timeout=300):
                                    return True
                            except TypeError:
                                if await vis_fn():
                                    return True
                            except Exception:
                                continue
                        else:
                            return True
            except Exception:
                continue

    text = ""
    inner_fn = getattr(page, "inner_text", None)
    if callable(inner_fn):
        try:
            text = await inner_fn("body", timeout=1500)
        except TypeError:
            try:
                text = await inner_fn("body")
            except Exception:
                text = ""
        except Exception:
            text = ""
    if len(text.strip()) >= 20:
        ready_texts = list(_GENERIC_FORM_ANCHOR_TEXTS)
        if platform is not None:
            spec = getattr(platform, "upload_ready", None) or {}
            if isinstance(spec, dict):
                for key in ("ready_texts", "texts"):
                    vals = spec.get(key) or ()
                    if isinstance(vals, str):
                        vals = (vals,)
                    ready_texts.extend(str(v) for v in vals if v)
        t_low = text.lower()
        if any(tok.lower() in t_low for tok in ready_texts):
            return True
    return False


def can_auto_resume(kind: str, *, auto_resume: bool, resume_count: int) -> bool:
    """Return True iff C8 auto-resume waiting is allowed for this hit."""
    if not auto_resume:
        return False
    if kind in AUTO_RESUME_FORBIDDEN_KINDS or kind not in AUTO_RESUME_ELIGIBLE_KINDS:
        return False
    return int(resume_count) < AUTO_RESUME_MAX


async def wait_for_manual_verification(
    page,
    platform=None,
    *,
    lang: str = "zh",
    poll_s: float = AUTO_RESUME_POLL_S,
    timeout_s: float = AUTO_RESUME_TIMEOUT_S,
    sleep: Callable[[float], Awaitable[Any]] = asyncio.sleep,
    clock: Callable[[], float] = time.monotonic,
    rng: random.Random | None = None,
) -> bool:
    """C8 read-only wait loop for manual verification completion.

    Polls every `poll_s` seconds up to `timeout_s` seconds using ONLY
    read-only DOM/text probes (`detect()` + `has_form_anchor()`).
    NEVER clicks, types, presses keys, moves mouse, or reloads.
    Returns True if the challenge cleared AND the form anchor is present
    (after a random 2-5s human settle delay), or False on timeout or if a
    non-resumable challenge appears while waiting.
    """
    rand = rng or random.Random()
    deadline = clock() + max(0.0, float(timeout_s))
    step = max(0.0, float(poll_s))
    max_zero_step_iters = 200
    iters = 0

    while True:
        now = clock()
        if now >= deadline:
            return False
        wait_step = min(step, max(0.0, deadline - now))
        if wait_step > 0:
            await sleep(wait_step)
        elif step > 0:
            return False
        else:
            iters += 1
            if iters > max_zero_step_iters:
                return False
            await sleep(0)

        hit = await detect(page, platform, lang=lang)
        if hit is not None:
            if hit.kind in AUTO_RESUME_FORBIDDEN_KINDS:
                return False
            if clock() >= deadline:
                return False
            continue

        if await has_form_anchor(page, platform):
            settle = rand.uniform(2.0, 5.0)
            await sleep(settle)
            return True

        if clock() >= deadline:
            return False


# ---------------------------------------------------------------- cooldown persistence

def cooldowns_file() -> Path:
    return app_home() / "cooldowns.json"


def load_cooldowns() -> dict:
    f = cooldowns_file()
    if not f.is_file():
        return {}
    try:
        data = json.loads(f.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (ValueError, OSError):
        return {}


def _save_cooldowns(data: dict) -> None:
    from .engine import write_json_atomic
    write_json_atomic(cooldowns_file(), data, trailing_newline=True)


def _parse_iso(raw: str | None) -> datetime | None:
    if not raw:
        return None
    s = str(raw).strip()
    if not s:
        return None
    if "T" not in s and " " in s:
        s = s.replace(" ", "T", 1)
    if s.endswith(("Z", "z")):
        s = s[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(s)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.astimezone()
    return dt


def record_cooldown(
    platform_id: str,
    kind: str,
    *,
    detail: str = "",
    seconds: int | None = None,
    now: datetime | None = None,
) -> str:
    """Record a per-platform cooldown and return ISO `cooldown_until`."""
    cur = now or datetime.now().astimezone()
    if cur.tzinfo is None:
        cur = cur.astimezone()
    dur = int(seconds if seconds is not None else COOLDOWN_SECONDS.get(kind, 180))
    until = cur + timedelta(seconds=max(1, dur))
    until_iso = until.isoformat(timespec="seconds")
    with _FILE_LOCK:
        data = load_cooldowns()
        data[platform_id] = {
            "cooldown_until": until_iso,
            "kind": kind,
            "reason": kind,
            "detail": detail,
            "recorded_at": cur.isoformat(timespec="seconds"),
        }
        try:
            _save_cooldowns(data)
        except OSError:
            pass
    return until_iso


def get_active_cooldown(
    platform_id: str,
    *,
    now: datetime | None = None,
    card: dict | None = None,
) -> dict | None:
    """Return active cooldown info if `platform_id` is still cooling down, else None."""
    cur = now or datetime.now().astimezone()
    if cur.tzinfo is None:
        cur = cur.astimezone()

    best_until: datetime | None = None
    best_entry: dict | None = None

    stored = load_cooldowns().get(platform_id)
    if isinstance(stored, dict):
        dt = _parse_iso(stored.get("cooldown_until"))
        if dt is not None and dt > cur:
            best_until = dt
            best_entry = dict(stored)
    elif isinstance(stored, str):
        dt = _parse_iso(stored)
        if dt is not None and dt > cur:
            best_until = dt
            best_entry = {"cooldown_until": dt.isoformat(timespec="seconds"), "kind": "", "detail": ""}

    if isinstance(card, dict) and card.get("cooldown_until"):
        dt = _parse_iso(card.get("cooldown_until"))
        if dt is not None and dt > cur:
            if best_until is None or dt > best_until:
                best_until = dt
                ch = card.get("challenge") or {}
                best_entry = {
                    "cooldown_until": dt.isoformat(timespec="seconds"),
                    "kind": ch.get("kind", ""),
                    "detail": ch.get("detail", ""),
                }

    if best_until is None or best_entry is None:
        return None
    rem = max(1, int((best_until - cur).total_seconds()))
    return {
        "platform_id": platform_id,
        "cooldown_until": best_until.isoformat(timespec="seconds"),
        "remaining_seconds": rem,
        "kind": best_entry.get("kind") or best_entry.get("reason") or "",
        "detail": best_entry.get("detail", ""),
    }


def clear_cooldown(platform_id: str) -> None:
    data = load_cooldowns()
    if platform_id in data:
        data.pop(platform_id, None)
        try:
            _save_cooldowns(data)
        except OSError:
            pass
