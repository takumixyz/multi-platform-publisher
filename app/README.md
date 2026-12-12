# Multi-Platform Publisher (Flutter)

Desktop app for Windows / macOS. Scans a local folder of finished episodes, edits per-platform copy, checks covers and character limits, opens upload pages and copies the text. It never clicks Publish.

Interface language defaults to English; change it in Settings (English / 简体中文 / 繁體中文 / 日本語 / 한국어 / Español). [中文说明](README.zh-CN.md)

Data format matches the Python version: `publish.json` / `metadata.md` (legacy `发布素材.md` still read), per-platform overrides written back to `platforms.<id>`, published links in `links.json`. See the repository root README for the format.

## Run

Requires the Flutter SDK (stable). The desktop build reads and writes local folders; the web build cannot. Choose the root folder on first launch (remembered).

```bash
flutter pub get
flutter run -d windows      # or macos / chrome
flutter build windows --release
flutter build macos --release
flutter build web --release
```

GitHub Actions (`.github/workflows/build.yml`) builds Windows and macOS artifacts.

Unsigned macOS app, first launch: right-click → Open. Windows SmartScreen: More info → Run anyway.

## Limitations

- No browser automation. Filling means opening the upload page and pasting the copied text; use the Python version for automatic filling.
- Sign-in opens the selected platforms' upload pages; sign in there. Login state is not detected.

## Code

- `lib/src/models.dart`: platform registry (fields, steps)
- `lib/src/l10n.dart`: strings tables, one per locale
- `lib/src/logic.dart`: metadata parsing, override merging, step derivation
- `lib/src/home.dart` / `detail.dart` / `sheets.dart`: UI
- `lib/src/glass.dart`, `shaders/liquid_glass.frag`: glass material
- `lib/src/fs_*.dart`: desktop / web file access
- `test/`: logic and file round-trip tests

Platform icons from [Simple Icons](https://simpleicons.org) (CC0), except the Xigua Video icon, which is from ByteDance [IconPark](https://iconpark.oceanengine.com/) under the Apache License 2.0, recoloured to #FE0944; see `../NOTICE`. Trademarks belong to their owners. Logo in `assets/logo.svg`.
