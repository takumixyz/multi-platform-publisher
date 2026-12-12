# Residual audit (2026-12-12)

Read-only sweep while the rename/UI round is in progress; counts are a
snapshot and may shrink as that work lands. Excludes `build/`,
`.dart_tool/`, `__pycache__/`, `ephemeral/`, `.git/`.

## "onefish" / "one-fish" — 25 hits, 0 must-fix

All remaining hits are intentional migration compatibility or changelog
history. No user-facing branding remains (pubspec, macOS/Windows runners,
packaging, README: clean).

### Migration-compat (keep)

- `web/index.html:10,16,19` — migrates old `onefish-` localStorage keys.
- `web/app.js:148,151,154,222` — migrates `onefish-lang` / `onefish-` keys.
- `app/lib/src/fs_io.dart:33` — legacy settings dir `~/.onefish-flutter`.
- `app/lib/src/fs_web.dart:103,106,118,144` — legacy `onefish.<key>` storage.
- `publisher/engine.py:10,11,32,33` — legacy `~/.onefish/`, `ONEFISH_HOME`,
  `<root>/.onefish/history.json` read-once migration.

### Changelog history (keep)

- `CHANGELOG.md:17,21,24,31,33,35,37,40,42` — documents the rename itself
  (old CLI, old bundle id `fun.onefish.onefishPublisher`, old paths).

## Hardcoded CJK in app/lib (outside l10n.dart, demo_data.dart) — 104 lines

None are raw UI labels; all fall into data/compat categories:

- `app/lib/src/models.dart` (59) — platform option *values* that must match
  the platforms' own Chinese option text (categories 科技/知识/…, declaration
  labels 含有AI生成内容/无需标注， privacy/visibility options). Display goes
  through `opt.<value>` l10n keys (207 present in l10n.dart). Legitimate,
  but the stored value is Chinese — renaming values would break
  publish.json compatibility.
- `app/lib/src/logic.dart` (37) — metadata key aliases （标题→title, 简介→
  description, …) and boolean words （是/否/原创） for parsing user files.
  Legitimate input compatibility.
- `app/lib/src/fs_io.dart` (6) — legacy filename 发布素材.md (88), example
  marker 示例数据 (176, 293, 499), 抖音's own 智能生成 feature value
  (212, 250). Legitimate.
- `app/lib/src/fs_web.dart:71`, `app/lib/src/store.dart:146` — same
  智能生成 value. Legitimate.

## Outside app/lib (context, not in scope)

- `publisher/` — 704 CJK lines: platform registry labels/selectors and
  metadata aliases; server-side labels for the Python web UI (has en/zh
  toggle; labels localized via pick()).
- `web/app.js` — 65 lines: the zh string table + category translation map;
  English is the other table. Not hardcoded UI text.

## Verdict

- must-fix onefish: **0**
- must-fix hardcoded Chinese UI strings in Flutter: **0**
- Watch item: option values stored in Chinese in publish.json
  (models.dart) — by design for platform matching; flag only if Moritz
  wants English stored values with a migration.
