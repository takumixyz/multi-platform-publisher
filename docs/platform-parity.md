# Windows / macOS / Linux parity

Rule (Moritz, 2026-12-12): the desktop platforms must match — UI,
features, animation and defaults identical. Only OS-mandated
differences remain: signing prompts, native dialogs, shortcut
modifier (Ctrl vs Cmd), path separators, and OS-standard locations.

One Flutter codebase renders Windows, macOS, and Linux; platform branches live almost
entirely in `app/lib/src/fs_io.dart` (folder picker, security-scoped bookmarks on
macOS, open URL, home directory, Python interpreter + sidecar lookup). Everything above
that layer — layout, Liquid Glass materials, radius/motion tokens, 13-platform
registry, i18n (6 languages, English default), onboarding, login
status, live Python/Playwright fill sidecar + fallback, diagnostics/developer modes,
uninstall data choices — is shared code with no platform conditionals.

## Matrix

| Feature | Windows | macOS | Linux | Status |
|---|---|---|---|---|
| UI layout / glass / radius / motion | shared Flutter | shared Flutter | shared Flutter | identical |
| Default window size | 1280×720 | 1280×720 | 1280×720 | identical |
| Sidebar shortcut | Ctrl+S | Cmd+S | Ctrl+S | OS modifier only |
| Python/Playwright desktop sidecar fill | `py`/`python`/`python3` sidecar (`serve --port 0 --parent-stdin`), browser-open fallback | `python3`/`python` sidecar, browser-open fallback | `python3`/`python` sidecar, browser-open fallback | shared UI & fallback |
| Esc / Enter / arrows / focus | shared | shared | shared | identical |
| Fonts | Segoe UI fallback chain | SF Pro fallback chain | system sans fallback chain | OS font, same metrics scale |
| Scrollbars | themed in-app | themed in-app | themed in-app | identical |
| Context/popup menus | in-app MacPopup | in-app MacPopup | in-app MacPopup | identical |
| Folder picker | PowerShell FolderBrowserDialog (`-STA`) | Native `NSOpenPanel` + security-scoped bookmarks (`osascript` fallback when headless) | `zenity --file-selection --directory` | native dialog (allowed) |
| Open upload page | rundll32 FileProtocolHandler | `open` | `xdg-open` | OS mechanism, same result |
| Home / data dirs | `%USERPROFILE%\.multi-platform-publisher*` | `~/.multi-platform-publisher*` (sandbox container for the Flutter app; engine uses real home) | `~/.multi-platform-publisher*` | same layout; sandbox note below |
| `~/` and `~\` root paths | both expand | both expand | both expand | identical |
| Python engine lookup | `py` → `python` → `python3`, failing stub falls through | `python3` → `python` | `python3` → `python` | identical behavior |
| Workspace switch + migrate | shared logic, case-insensitive same/nested check | shared logic, case-insensitive check | shared logic | identical |
| Install | Inno Setup installer + portable zip | DMG (drag to Applications) + zip, Homebrew cask | `.tar.gz` bundle + `install.sh` (`.desktop` + `~/.local/bin` symlink) | OS packaging |
| First-run warning | SmartScreen (unsigned) | Gatekeeper right-click Open (ad-hoc signed) | `chmod` / standard tarball extract | OS signing (allowed) |
| Uninstall | uninstaller, keep-user-data checkbox default on | `uninstall.command` in DMG, keep-data default; `brew uninstall` keeps, `--zap` deletes | `uninstall.sh`, keep-data default | same choice/default |
| In-app remove data | shared, keep-user-data default checked | shared (sandbox limits reach, script/zap completes) | shared | identical UI |
| Launchers (Python web UI) | `start-windows.bat` (`py -3` → `python`) | `start-macos.command` (`python3`) | `fama serve` (`python3 -m publisher serve`) | same behavior |
| Defaults (language/theme/platforms/AI disclosure) | English / follow system / original 5 / optional unset | same | same | identical |

## Known OS-mandated differences

- macOS App Sandbox: `app/macos/Runner/*.entitlements` enable
  `com.apple.security.network.client`,
  `com.apple.security.files.user-selected.read-write`, and
  `com.apple.security.files.bookmarks.app-scope`.
  `MainFlutterWindow.swift` exposes security-scoped bookmarks over
  `com.takumixyz.multiPlatformPublisher/bookmarks` so picked folders
  remain readable across relaunches (`macosBookmarks` in `settings.json`).
  Typed arbitrary paths outside the container without a bookmark still
  require picking via Settings/Sidebar once.
  In-app data removal cannot reach the outside-container
  `~/.multi-platform-publisher`; `uninstall.command` / Homebrew `--zap`
  complete full removal there. Windows and Linux have no equivalent restriction.
- Signing: neither build is signed with a paid certificate;
  SmartScreen vs Gatekeeper prompts differ by OS.
- Native folder dialogs look different; prompts and results match.

## Audit notes (2026-12-12)

Grepped all platform conditionals (`Platform.`, `TargetPlatform`,
`sys.platform`, packaging, launchers). Fixes applied: sidebar
shortcut modifier, macOS default window size, Windows Python
interpreter order + fall-through, `~\` expansion, Windows home-dir
precedence (USERPROFILE before HOME), PowerShell `-STA` for the
folder dialog, AppleScript prompt escaping, case-insensitive
workspace same/nested checks. No other behavioral branches found;
theme/motion/sheets were owned by parallel work and not touched.
