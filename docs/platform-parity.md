# Windows / macOS parity

Rule (Moritz, 2026-12-12): the two platforms must be the same — UI,
features, animation and defaults identical. Only OS-mandated
differences remain: signing prompts, native dialogs, shortcut
modifier (Ctrl vs Cmd), path separators, and OS-standard locations.

One Flutter codebase renders both; platform branches live almost
entirely in `app/lib/src/fs_io.dart` (folder picker, open URL, home
directory, Python interpreter lookup). Everything above that layer —
layout, Liquid Glass materials, radius/motion tokens, 13-platform
registry, i18n (6 languages, English default), onboarding, login
status, diagnostics/developer modes, uninstall data choices — is
shared code with no platform conditionals.

## Matrix

| Feature | Windows | macOS | Status |
|---|---|---|---|
| UI layout / glass / radius / motion | shared Flutter | shared Flutter | identical |
| Default window size | 1280×720 | 1280×720 (was 800×600, fixed 2026-12-12) | identical |
| Sidebar shortcut | Ctrl+S | Cmd+S (was Ctrl+Cmd both, fixed) | OS modifier only |
| Esc / Enter / arrows / focus | shared | shared | identical |
| Fonts | Segoe UI fallback chain | SF Pro fallback chain | OS font, same metrics scale |
| Scrollbars | themed in-app | themed in-app | identical |
| Context/popup menus | in-app MacPopup | in-app MacPopup | identical |
| Folder picker | PowerShell FolderBrowserDialog (`-STA`) | osascript choose folder | native dialog (allowed) |
| Open upload page | rundll32 FileProtocolHandler | `open` | OS mechanism, same result |
| Home / data dirs | `%USERPROFILE%\.multi-platform-publisher*` | `~/.multi-platform-publisher*` (sandbox container for the Flutter app; engine uses real home) | same layout; sandbox note below |
| `~/` and `~\` root paths | both expand | both expand | identical |
| Python engine lookup | `py` → `python` → `python3`, failing stub falls through | `python3` → `python` | fixed 2026-12-12 (Store stub no longer ends search) |
| Workspace switch + migrate | shared logic, case-insensitive same/nested check | shared logic, case-insensitive check | identical |
| Install | Inno Setup installer + portable zip | DMG (drag to Applications) + zip, Homebrew cask | OS packaging |
| First-run warning | SmartScreen (unsigned) | Gatekeeper right-click Open (ad-hoc signed) | OS signing (allowed) |
| Uninstall | uninstaller, keep-user-data checkbox default on | `uninstall.command` in DMG, keep-data default; `brew uninstall` keeps, `--zap` deletes | same choice/default |
| In-app remove data | shared, keep-user-data default checked | shared (sandbox limits reach, script/zap completes) | identical UI |
| Launchers (Python web UI) | `start-windows.bat` (`py -3` → `python`) | `start-macos.command` (`python3`) | same behavior |
| Defaults (language/theme/platforms/AI disclosure) | English / follow system / original 5 / optional unset | same | identical |

## Known OS-mandated differences

- macOS App Sandbox: the Flutter app's home is its container, so
  in-app data removal cannot reach the Python engine's real
  `~/.multi-platform-publisher`; the DMG uninstall script and
  Homebrew zap cover it. Windows has no equivalent restriction.
  Folder access outside the container relies on the native picker;
  security-scoped bookmarks are not implemented — if a typed path
  is refused by the sandbox, pick the folder instead. (Native-code
  follow-up if this bites in practice.)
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
