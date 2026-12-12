# Packaging

Release builds for Windows and macOS, produced by
`.github/workflows/release.yml` on `v*` tags (or manual dispatch):

- Windows: Inno Setup installer (`windows/installer.iss`, unsigned —
  SmartScreen may warn) + portable zip of the Flutter release build.
- macOS: `macos/make-dmg.sh` ad-hoc signs the app and builds a DMG
  (drag to Applications) + zip. Not notarized; first open via
  right-click → Open.

Local packaging after `flutter build windows/macos --release`:

```powershell
# Windows (Inno Setup 6 installed)
ISCC.exe /DAppVersion=1.0.0 packaging\windows\installer.iss
```

```bash
# macOS
bash packaging/macos/make-dmg.sh 1.0.0
```

Artifacts land in `dist/`.
