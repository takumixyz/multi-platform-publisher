# 朱雀 — 多平台发布助手

把本地文件夹里的视频、封面和文案填入 13 个平台的上传表单。不点击发布，发布由用户在各平台页面确认。

![朱雀](docs/images/main.png)

界面语言默认英语，可在设置中切换：English / 简体中文 / 繁體中文 / 日本語 / 한국어 / Español。

两个版本共用同一套文件夹约定：

- `app/`：Flutter 桌面版（Windows / macOS / Linux）。扫描、编辑、检查；当配置了 Python 引擎路径且已安装 Playwright 时，可直接驱动自动填写并实时流式展示步骤进度、重试与切换标签页，不可用时自动回退为打开上传页并复制文案。
- Python 版：本地 Web 界面（`web/` 静态资源已随 Python 包打包，可在任意目录运行 `pip install . && fama serve`）。装 Playwright 后可自动填写上传页。

## 下载

打包发行版在 GitHub Releases 页面：

- Windows：`Multi-Platform-Publisher-<版本>-windows-setup.exe`（安装包）或 `-windows-portable.zip`（解压即用）。安装包未签名，SmartScreen 首次可能警告，选「更多信息」→「仍要运行」。
- macOS：`Multi-Platform-Publisher-<版本>-macos.dmg`，打开后把应用拖到「应用程序」（另有 `.zip`）。应用为 ad-hoc 签名、未公证；首次打开请右键应用 →「打开」。
- macOS（Homebrew）：`brew install --cask takumixyz/tap/multi-platform-publisher`——cask 安装后会去掉 quarantine 标记，不会出现首次打开警告。
- Linux：`Multi-Platform-Publisher-<版本>-linux-x64.tar.gz`——解压后运行 `./install.sh` 安装到 `~/.local/share/multi-platform-publisher` 并创建 `~/.local/bin/multi-platform-publisher` 与桌面图标；`uninstall.sh` 提供保留用户数据卸载选项。

首次启动有配置引导：语言、根目录、默认平台、登录检查。选择未确认登录的平台时会提醒并提供检查入口；登录状态保存在本地，7 天后重新检查。

发行版由 `.github/workflows/release.yml` 在 `v*` 标签时构建（Windows 安装包用 Inno Setup，macOS DMG 用 `packaging/macos/make-dmg.sh`）。

## 卸载

Windows：在设置 → 应用中卸载（或用开始菜单入口）。程序文件、快捷方式、缓存和填充快照总是会被删除。卸载程序会显示「保留用户数据」选项，默认勾选：`%USERPROFILE%\.multi-platform-publisher\` 与 `%USERPROFILE%\.multi-platform-publisher-flutter\`（及改名前的 `.onefish` 位置）中的设置、配置和平台登录状态会保留，除非你取消勾选。静默卸载默认保留用户数据，除非加 `/DELETEUSERDATA=1`。无论哪种选择，素材文件夹都不会被触碰。

macOS：运行 DMG 里的 `uninstall.command`（或仓库中的 `packaging/macos/uninstall.command`）。它会删除应用、缓存、偏好设置、日志和保存状态，并询问「Keep user data? [Y/n]」——默认保留；只有回答 `n` 才会一并删除设置、平台登录 profile 和快照（`~/.multi-platform-publisher`、`~/.multi-platform-publisher-flutter` 及改名前的 `.onefish` 位置）。`--dry-run` 预览，`--keep-data` / `--delete-data` 跳过询问。Homebrew：`brew uninstall --cask multi-platform-publisher` 保留用户数据，加 `--zap` 一并删除。无论哪种选择，素材文件夹都不会被触碰。

## 从源码运行

### Flutter 版

需要 Flutter SDK（stable）。

```bash
cd app
flutter pub get
flutter run -d windows    # 或 macos
flutter build windows --release
flutter build macos --release
```

仓库带 GitHub Actions（`.github/workflows/build.yml`），构建 Windows、macOS 与 Linux 产物。

### Python 版

需要 Python 3.10+。Windows 双击 `start-windows.bat`，macOS 双击 `start-macos.command`，浏览器打开 <http://127.0.0.1:8765>。

```bash
python -m publisher serve            # --no-open 不自动开浏览器，--port 换端口
python -m unittest discover -s tests
```

## 给 Agent 的使用指南

本项目自带 agent skill，你的 AI agent 可以直接调用朱雀。三种接入方式，
按你的 agent 支持哪种选：

**1. Skill（推荐）。** 把 [`skills/fama/`](skills/fama/SKILL.md) 复制到
你的 agent 的 skills 目录：

```bash
git clone https://github.com/takumixyz/multi-platform-publisher
cp -r multi-platform-publisher/skills/fama ~/.claude/skills/   # Claude Code
cp -r multi-platform-publisher/skills/fama ~/.codex/skills/    # Codex
# 其他 agent：复制到其 skills 目录（见该 agent 的文档）
```

没有 skills 目录就直接让 agent 读文件：「读 `skills/fama/SKILL.md`
并照做」。Skill 是基于 CLI 的操作手册，安全规则写死在里面（永不发布、
AI 披露可选、登录归用户），`skills/fama/references/` 下有各平台字段/上限
表和 `publish.json` schema。CLI 装不了时，skill 内置独立兜底 wrapper
（`skills/fama/scripts/fama.py`，设 `FAMA_HOME` 指向仓库根目录）。

**2. CLI。** `pip install .` 提供 `fama` 命令（别名
`multi-platform-publisher`），`python -m publisher` 等价。每个命令都支持
`--json`（stdout 只输出一个稳定的 JSON 信封）、有意义的退出码，机器模式
下不弹任何提示：

```bash
cd multi-platform-publisher && pip install .
pip install playwright && playwright install chromium   # 真实填写才需要
```

推荐的 agent 工作流（始终带 `--json`，解析 stdout 上唯一的 JSON 信封，
并检查退出码）：

```bash
fama doctor --json                                   # 环境检查
fama workspace switch ~/videos --json                # 设置成品根目录
fama scan --json                                     # 选一期
fama plan ep01 --all --json                          # 各平台就绪情况
fama fill ep01 --platforms bilibili,youtube --dry-run --json
# 把计划给用户看，用户确认平台后再真实填写：
fama fill ep01 --platforms bilibili,youtube --hold --json
# 页面保持打开，用户自己检查并点击发布；之后记录发布链接：
echo '{"bilibili":"https://www.bilibili.com/video/BV..."}' \
  | fama links ep01 set --stdin --json
fama links ep01 get --json
```

其他常用命令：`fama platforms [--fields] --json`、
`fama validate|show|copy ep01 --json`、`fama batch-plan --all --json`、
`fama override ep01 bilibili title="..." --json`、
`fama browser status|set|install --json`、
`fama selectors get|set|snapshots|inspect|test|apply ... --json`、`fama watch --json`、`fama history --json`、
`fama check-login --all --json`、
`fama init <目录> --json`、`fama schema [命令] --json`。
完整约定见 [docs/cli.md](docs/cli.md)。

**3. MCP。** 支持 MCP 的 agent 可以把同一套操作当工具调用（25 个工具，
支持 `ToolAnnotations` 与 `notifications/progress`，fill 默认 dry-run，永不点击发布）：

```json
{"mcpServers": {"fama": {"command": "fama", "args": ["mcp"]}}}
```

agent 进仓库先读 [AGENTS.md](AGENTS.md)。Python API 与 schema 见
[docs/agent-api.md](docs/agent-api.md)。

**4. 单集约定（agent 读写的数据）。** 工作根目录下每个子文件夹为一期：
视频文件（`.mp4/.mov/.mkv/.webm`，多个取最大）、封面
`cover-4x3.jpg` / `cover-3x4.jpg` / `cover-16x9.jpg`（旧名
`封面-*.jpg` 也认）、`publish.json`（或 `metadata.md`，旧名
`发布素材.md` 也认），含 `title`、`description`、`tags`，可选
`schedule`、`declarations`，各平台覆盖写在 `platforms.<id>` 下；
`links.json` 存发布链接，由工具写入。完整示例见下方「文件夹约定」；
schema 见 `skills/fama/references/schema.md` 与
`docs/schemas/publish.schema.json`。新建一期：
`fama init <目录> --title "..." --json`。

**5. Agent 硬规则。**

- 只填不发：永不点击发布或定时确认，永不声称已发布。
- 零验证码绕过：永不破解、点击或自动重试滑块、点选、短信、2FA、扫码、Turnstile 或 Arkose 验证；遇挑战立即停止该平台，标记 `needs_human` 并将标签页切至前台交由人工处理。可选的「验证完成后自动继续」默认关闭，必须显式确认风险提示（`--accept-risk` / `accept_risk=true`）方可开启。
- AI/内容披露是可选项：`declarations.ai_generated` 与各平台声明字段
  默认关/未设置，只有用户明确要求才设置，永不因此阻塞就绪。
- 登录归用户：用户在朱雀打开的浏览器 profile 里自己扫码/OAuth 登录；
  永不索要或输入密码、验证码。`check-login` 是启发式判断，
  `logged_in: null` 表示未知，不等于已登录。
- 真实填写前先 dry-run、把计划给用户看、用户确认平台后再填。
  自动化上传可能违反平台使用条款，后果由用户自负。

**6. 退出码与错误处理。** `0` 成功（plan 表示全部就绪）· `1` 通用错误
· `2` 用法错误（平台 id 写错、stdin JSON 不合法）· `3` 未找到
（单集/根目录/配置键）· `4` 校验问题（plan 未就绪、未登录/登录未知），
按报告的问题修复后重试 · `5` 环境问题（缺 Playwright、doctor 不健康）
· `6` fill 完成但有平台失败。`--json` 模式下错误也是单个信封：
`{"ok":false,"schema":"fama.error/v1","error":{"code":...,
"message":...,"hint":...}}`，按 `code`/`hint` 行动，不要解析人类文本。
机器模式不弹提示；真实 `fill --hold` 等 stdin EOF，应放后台会话运行，
用户发布完再结束 stdin。

自动填写需要 Playwright（在 Python ≥ 3.11 下可选安装反指纹引擎 Camoucat）：

```bash
pip install -r requirements-optional.txt
playwright install chromium
# 可选反指纹引擎（需 Python >= 3.11；强制 telemetry=False，默认直通本机指纹）：
pip install ".[camoucat]" && python -m camoucat fetch
# 也可通过 CLI / Web 界面 / 桌面端设置一键安装：
fama browser install --target camoucat
```

浏览器引擎默认配置为 `camoucat`（强制关闭遥测，默认 `passthrough` 直通模式，不提供代理/GeoIP/多号轮换），在 Python < 3.11 或未安装时自动回退至本机 `chrome`（绝不使用 Microsoft Edge）→ `chromium`。填写节奏默认 `safe`（最大并发 1、拟人停顿与同集团平台冷却）；本地 CDP（`--browser cdp --cdp-url ...`）仅允许回环地址（`127.0.0.1` / `localhost` / `[::1]`）且断开时不关闭用户标签页。首次打开先选择成品根目录（会记住，下次自动扫描）。点「填写」后在打开的浏览器里登录各平台。

## 文件夹约定

根目录下每个子文件夹为一期：

```
成品/
  第01期-洱海骑行/
    正片.mp4            # .mp4/.mov/.mkv/.webm，多个时取最大的
    封面-4x3.jpg        # 也认 cover-4x3.jpg
    封面-3x4.jpg
    封面-16x9.jpg
    publish.json        # 或 metadata.md（旧名 发布素材.md 也可）
    links.json          # 发布链接，工具写入
```

`publish.json`：

```json
{
  "title": "周末去大理：沿洱海骑行 40 公里",
  "short_title": "洱海骑行40公里",
  "description": "从才村码头出发，沿生态廊道骑到喜洲。",
  "tags": ["旅行", "大理", "洱海"],
  "schedule": "2026-12-13T20:00:00+08:00",
  "declarations": {"ai_generated": false, "original": true},
  "category": "生活",
  "type": "自制",
  "save_permission": "允许保存",
  "chapters": "智能生成",
  "privacy": "公开",
  "platforms": {
    "xiaohongshu": {"title": "洱海骑行40公里"}
  }
}
```

- `schedule` 不写为不定时。`category` 不写为平台推荐。`short_title` 为视频号短标题（6–16 字）。`x_char_limit` 为 X 正文上限，默认 280。
- `platforms.<id>` 覆盖该平台的任意字段。界面里保存的修改也写到这里。
- 也可以用 `metadata.md`（旧名 `发布素材.md` 仍可读），格式见 `examples/sample-episode/`（格式参考）。

## 平台

| 平台 | id | 上传入口 | 封面 | 字数 |
|---|---|---|---|---|
| 抖音 | douyin | creator.douyin.com/creator-micro/content/upload | 4:3 + 3:4 | 标题 ≤55（建议 ≤30） |
| 小红书 | xiaohongshu | creator.xiaohongshu.com/publish/publish?from=menu&target=video | 3:4 | 标题 ≤20 |
| 视频号 | shipinhao | channels.weixin.qq.com/platform/post/create | 6:7 + 16:9 | 短标题 6–16，描述 ≤1000 |
| B站 | bilibili | member.bilibili.com/platform/upload/video/frame | 16:9 + 4:3 | 标题 ≤80 |
| 快手 | kuaishou | cp.kuaishou.com/article/publish/video | 3:4 | 作品描述 ≤2000 |
| 微博 | weibo | creator.weibo.com | 16:9 | 正文 ≤2000 |
| 知乎 | zhihu | www.zhihu.com/zvideo/upload | 16:9 | 标题 5–50 |
| 西瓜视频 | xigua | studio.ixigua.com | 16:9 | 标题 ≤30 |
| YouTube | youtube | studio.youtube.com | 16:9 | 标题 ≤100 |
| TikTok | tiktok | tiktok.com/tiktokstudio/upload | 3:4 | 文案 ≤2200 |
| X | x | x.com/compose/post | — | 加权正文 ≤280 |
| Instagram | instagram | instagram.com | 3:4 | 说明 ≤2200，话题 ≤5 |
| Facebook | facebook | business.facebook.com | 3:4 | 标题 ≤255，Reels ≤2200 |

各平台专属字段（标题/简介/封面之外）：合集/播放列表与位置、国内与海外可见范围（`privacy`）、国内六类内容声明标签（含 B站/西瓜多选）、B站二级分区/粉丝动态/禁转/商业推广/话题/转载来源/字幕文件、视频号关联公众号文章与评论弹幕开关、微博频道/超话/投票、知乎绑定问题/领域/原创转载/来源、西瓜同步抖音标题、YouTube 类别/面向儿童/合成内容声明/付费推广/18+/首映/许可/字幕/章节校验、TikTok 评论/合拍/拼接/版权预检/自动字幕及双商业披露开关、X 加权字数/回复权限/社群/敏感标记/长文拆串/替代文本/投票、Instagram 合作者邀请（≤5）/定时/Trial Reel/隐藏点赞/@提及、Facebook 合作者/受众/商业披露/AI 标识/交叉发布。均为可选，按平台存入 `publish.json`，并配合 `media_probe` 与 `quota_guard` 执行预检。AI/内容声明类字段均为可选项，默认不选；不主动选择则不做任何声明。调研记录见 `docs/platform-research-2026-12.md`。

## 限制

自动化填写/上传可能违反部分平台的使用条款，请自行评估风险；账号与内容后果由使用者自行承担。

- 自动填写的选择器未在真实账号上验证。平台页面改版后，填不上的步骤会报失败，日志里有脱敏页面快照（`~/.multi-platform-publisher/snapshots/`）；可按快照用 `fama selectors set` 将自定义选择器写入 `~/.multi-platform-publisher/selectors.json`（或修改 `publisher/platforms.py` 的 `selectors`）。
- 登录在浏览器中完成。工具不保存密码与 Cookie；登录态保存在本地浏览器 profile（Chrome/Chromium 位于 `~/.multi-platform-publisher/browser-profile/`，Camoucat 位于 `~/.multi-platform-publisher/browser-profile-camoucat/`）。
- 本地运行，界面只绑 `127.0.0.1`。

## 目录

```
app/        Flutter 桌面版
publisher/  Python 核心（扫描、解析、校验、填写）
web/        Python 版界面
examples/   格式参考
tests/      测试
```

平台图标来自 [Simple Icons](https://simpleicons.org)（CC0）；西瓜视频图标来自字节跳动 [IconPark](https://iconpark.oceanengine.com/)，采用 Apache License 2.0，颜色改为 #FE0944，见 `NOTICE`。商标归各权利人所有。

MIT License
