# macOS design audit — Multi-Platform Publisher (Flutter)

Date: 2026-12-12. Scope: research only. Code read, not changed:
`app/lib/src/theme.dart`, `glass.dart`, `widgets.dart`, `home.dart`,
`detail.dart`, `app/shaders/liquid_glass.frag`, `app/assets/icons/*.svg`.
Line references are to those files as read on this date.

How to read the values below:

- **[Apple]** = stated by Apple in the HIG or a WWDC session (source in §13).
- **[Audit]** = a concrete Flutter approximation chosen by this audit.
  Apple does not publish most material opacities, shadow recipes, or control
  heights, and WWDC25 explicitly tells native developers not to hard-code
  control heights [Apple, WWDC25-310]. A Flutter re-implementation has no
  system component to inherit them from, so it must hard-code *something*;
  the [Audit] numbers are that something. Do not cite them as Apple specs.
- All sizes are points (Flutter logical pixels at 1×). Hairline = 0.5 pt.

## 0. Verdict

The app does not look "plastic" because the glass shader is weak. It looks
plastic because **every layer is decorated at once**: a warm tinted ambient
gradient, glass cards floating on it, an opaque card imitating the glass
card's shadow, glass bars containing glass buttons, full-saturation
selection in two columns simultaneously, gradient fills, glow shadows, and
capsule shapes on controls of every size. Native macOS is mostly *quiet*:
neutral content, one functional glass layer, color reserved for one primary
action and for selection in the key pane.

Three structural decisions drive most of the gap:

1. **Glass is used as a card style, not as the functional layer.**
   [Apple] "Don't use Liquid Glass in the content layer" and "use Liquid
   Glass effects sparingly… limit these effects to the most important
   functional elements" (HIG Materials, updated 2025-09-09). Here the
   episode list (content) lives inside a glass panel (`home.dart:238`),
   the middle action bar is glass containing a glass segmented control and
   glass buttons (`home.dart:791`, `widgets.dart:694`), and the detail
   save bar is a glass capsule containing glass buttons (`detail.dart:291`).
   [Apple] WWDC25-219: "always avoid glass on glass… use fills,
   transparency, and vibrancy for the top elements."
2. **The glass has nothing to refract.** It floats over a near-uniform
   three-stop beige gradient (`theme.dart:42-44`, `home.dart:51-57`), so
   blur σ22 + saturation 1.8 + a white sheen gradient + a 0.9 pt white
   border at 0.75 alpha (`glass.dart:111-183`) reads as frosted plastic,
   not as a material over content. Real Liquid Glass is defined by
   lensing of *content beneath it* and by adaptive shadow/tint
   [Apple, WWDC25-219]; over a flat backdrop those cues are absent and the
   remaining cues (sheen, border, shadow) are exactly the ones that read
   as "plastic card."
3. **It mixes two macOS generations.** Floating inset sidebar + floating
   detail card is macOS 26 (Tahoe) [Apple, WWDC25-310]. The user glass-
   transparency slider (`glass.dart:31-49`, `store.dart:43`) imitates the
   macOS 27 setting. In macOS 27 sidebars extend to the window edge again,
   sidebar selection is semibold, and the automatic scroll-edge effect
   resolves to *hard* under free-floating titles [Apple, WWDC26-289;
   HIG Sidebars updated 2026-06-08]. Pick one target. This audit targets
   **macOS 27** (current as of this writing) and notes 26 differences
   where they matter. If the product decision is "identical on Windows and
   macOS" (`theme.dart:3`), accept that the result is a macOS-*styled*
   cross-platform app, not a native-feeling Mac app — several fixes below
   (system accent, menu bar, inactive-window state) only fully land on Mac.

### Plastic-look causes, ranked

| # | Cause | Evidence in code | Fix (§) |
|---|-------|------------------|---------|
| 1 | Glass-on-glass stacks | action bar / save bar / segmented | §1 |
| 2 | Glass over flat tinted gradient; sheen+border+double shadow | `glass.dart:160-199` | §1, §3 |
| 3 | Warm beige palette on every surface; no neutral content layer | `theme.dart:17-44` | §3 |
| 4 | Two full-accent selections visible at once, plus accent shadow | `home.dart:356-374`, `1114` | §5 |
| 5 | Capsules everywhere, incl. small controls and text buttons | `glass.dart:355`, `home.dart:455,484` | §6 |
| 6 | Gradient fills (ambient, glass, switch thumb, progress, asset tile, cover) | 6 `LinearGradient` in audited files | §1, §6, §9 |
| 7 | Glow shadows on switch/check/progress/focus; heavy card shadows | 14 `BoxShadow` in audited files | §6, §10 |
| 8 | Half-point type sizes + semibold/bold overuse | 11.5/12.5/13.5/14.5 pt; 25 of 31 explicit weights are w600/w700 | §2 |
| 9 | Oversized radii (panel 22, sheet 24, row 12) and 0.7 pt hairlines | `theme.dart:113-121` | §10 |
| 10 | Hover-grow / press-shrink / pop easing on desktop controls | scales 1.04–1.12 hover, `easeOutBack` | §9 |
| 11 | Status shown 3× (dot + colored text + pill) in saturated colors | `home.dart:1225-1280`, `detail.dart:137-181` | §9 |
| 12 | Black glyphs on near-black tile (TikTok/X, dark mode) | `widgets.dart:385-389`, contrast 1.09:1 | §11 |

What is already right, keep it: concentric-radius thinking
(`theme.dart:101-135`), reduced-motion plumbing (`theme.dart:176-197`),
keyboard focus rings + Enter/Space on custom controls, hairline-separated
platform rows instead of cards (`home.dart:757-782`), flat inset sections
inside the detail card (`widgets.dart:864-911`), one prominent button per
bar in most places, and the refusal of saturated brand tiles
(`widgets.dart:338-340`). The audit is mostly *subtraction*.

## 1. Materials / Liquid Glass

**[Apple] Rules** (HIG Materials; WWDC25-219; WWDC25-310):

- Liquid Glass is the *functional* layer (toolbars, sidebars, menus,
  popovers, floating controls) above the *content* layer. Content uses
  standard materials. Exception: transient in-content controls (slider,
  toggle) may take on glass *while being manipulated*.
- Use custom glass sparingly; never stack glass on glass — top elements
  use fills/transparency/vibrancy.
- `regular` variant: blurs + adjusts luminosity, for anything with much
  text (alerts, sidebars, popovers). `clear`: only over visually rich
  media, with a 35% dark dimming layer if the media is bright. Never mix
  the two variants in one context.
- Color on glass is sparing: tint only the primary action / status;
  monochrome symbols otherwise (HIG Color, updated 2025-12-16).
- Small glass flips light/dark with content beneath; large glass
  (sidebars, menus) adapts but does not flip. Shadow opacity adapts:
  stronger over text, weaker over solid light backgrounds. Glass recedes
  when the window loses focus.
- Scroll edge effects (soft progressive blur, or hard opaque backing
  under pinned headers/titles) separate floating glass from scrolling
  content; they are legibility devices, not decoration.

**Current gaps**

- Sidebar = glass panel containing a content list, a header block, and a
  footer action (`home.dart:238-477`). It floats over the ambient
  gradient, not over content, so no lensing, no scroll edge, no adaptivity
  is ever visible.
- Detail column = opaque card deliberately given the *same* radius and
  double shadow as the glass card (`detail.dart:755-792`). Two identical
  floating cards + a flat middle column is a layout no Mac app has: native
  structure is sidebar (glass) │ content │ inspector (edge-to-edge glass
  in 26; WWDC25-310) — the detail/inspector is not a floating card.
- Glass-on-glass: middle action bar (`home.dart:791-883`) contains
  `MacSegmented` (itself `LiquidGlass`, `widgets.dart:694`), `MacSwitch`,
  and three `GlassButton`s. Detail save bar (`detail.dart:291-347`) is a
  glass capsule containing two `GlassButton`s. Toast, sheets, segmented
  track, toolbar gear are all the same `LiquidGlass`.
- `clear` variant misuse: prominent buttons use `GlassVariant.clear` with
  accent tint at 0.82 alpha (`glass.dart:358-360`) over flat backgrounds.
  [Apple] clear is for media backgrounds only; a prominent button is
  *regular* glass tinted with the accent (or, in content, a bordered-
  prominent push button). At 0.82 alpha over beige it is effectively a
  solid fill — WWDC25-219 calls a solid fill on glass out explicitly as
  breaking the material's character.
- Recipe is over-built: σ22 blur + 1.8 saturation + shader lensing
  (16 pt rim band, 7 pt pull, chromatic split 1.25/1.0/0.75) + specular
  band + sheen + darkened rim + hairline (`liquid_glass.frag`) + gradient
  fill + 0.9 pt border + two shadows (black 0.14/0.45, blur 28, y+10;
  black 0.06/0.25, blur 6, y+2). Each cue is plausible alone; stacked,
  they outline every surface like a molded shell. Saturation 1.8 over a
  beige backdrop is what makes the beige look *dyed*.
- No inactive-window state, no Reduce Transparency / Increase Contrast
  response. The app's own transparency slider (0.45–1.3 multiplier,
  clamped alpha 0.08–0.92) can push glass to near-invisible or near-opaque
  with no legibility floor.

**Fix [Audit values]**

- Reassign materials by layer:
  - Sidebar: regular glass, edge-to-edge on the leading side (27) — or
    floating inset with 10 pt margins (26). Content (middle column)
    extends *under* it; in Flutter, fake the background-extension by
    letting the middle column's background color run full-width behind a
    translucent sidebar.
  - Middle column: opaque content background (§3), no card, no shadow.
  - Detail: opaque content background, separated by a 0.5 pt separator;
    or edge-to-edge inspector material (slightly different fill, §3).
    Remove the floating card and its shadow entirely.
  - Glass remains only on: toolbar item groups, the bottom action bar
    (one piece), menus/popovers/sheets, toast. Inside a glass bar,
    controls are *fills*, not glass: button fill = label color at
    0.08 alpha (light) / 0.14 (dark), prominent = accent at 0.85–1.0
    alpha with white label, segmented track = label 0.06/0.10, thumb =
    white (light) / #636366→ use #48484A (dark) with the §10 shadow.
- Simplify the glass recipe: blur σ18 (regular) / σ10 (clear, media
  only); saturation 1.25, not 1.8; fill white 0.55 alpha light /
  #2C2C2E 0.55 dark (regular, large surfaces 0.72); border 0.5 pt,
  white 0.45 light / white 0.14 dark — and only on the top edge if the
  shader keeps its hairline, not both; delete the gradient sheen (keep
  the shader's specular, halved: top band 0.10 light / 0.06 dark);
  one shadow: black 0.18 light / 0.40 dark, blur 24, y+8 for floating
  bars; black 0.12/0.32, blur 16, y+4 for menus. Sidebar (edge-to-edge)
  gets no shadow, only a trailing 0.5 pt separator.
- Shader: rim band 16→10 pt, pull 7→4 pt (press +1.5, not +3),
  chromatic split 1.25/0.75→1.12/0.88. Lensing should be *noticed at the
  edge*, not seen as distortion. Remove the diagonal sheen term.
- Prominent button: regular variant, accent tint alpha 0.92, no clear.
  Reserve `clear` for controls over cover art/video, with the [Apple]
  35% dimming layer when the art is bright.
- Transparency slider: keep (it matches the 27 system setting in spirit)
  but clamp effective fill alpha to 0.35–0.95 and increase blur as alpha
  drops (σ = 18 + (0.55 − alpha) × 20, clamp 14–30) so legibility has a
  floor. Honor platform Reduce Transparency by forcing alpha ≥ 0.92 and
  Increase Contrast by adding a 1 pt label-color border at 0.55 alpha
  [Apple behavior, WWDC25-219].
- Inactive window: desaturate selection to gray (§5), glass fill alpha
  +0.10, label colors at 0.75× alpha. Flutter desktop can observe window
  focus via the platform channel / `window_manager`-style events; even a
  simple focus listener on the root is enough.

## 2. Typography

**[Apple] macOS text styles** (HIG Typography, emphasized weights added
2025-12-16). Default 13 pt, minimum 10 pt; macOS has no Dynamic Type;
SF Pro is the system font; avoid Ultralight/Thin/Light.

| Style | Weight | Size/leading (pt) | Emphasized |
|-------|--------|-------------------|------------|
| Large Title | Regular | 26/32 | Bold |
| Title 1 | Regular | 22/26 | Bold |
| Title 2 | Regular | 17/22 | Bold |
| Title 3 | Regular | 15/20 | Semibold |
| Headline | Bold | 13/16 | Heavy |
| Body | Regular | 13/16 | Semibold |
| Callout | Regular | 12/15 | Semibold |
| Subheadline | Regular | 11/14 | Semibold |
| Footnote | Regular | 10/13 | Semibold |
| Caption 1 | Regular | 10/13 | Medium |
| Caption 2 | Medium | 10/13 | Semibold |

**Current gaps**

- Half sizes everywhere: 11.5 (×10), 12.5 (×9), 13.5 (×3), 14.5 (×1) in the
  audited files. None of these is a macOS text style; together they make
  hierarchy feel "designed" rather than system.
- Weight inflation: `headline` is 13 w600 (system: Bold), `title` 17 w700,
  `largeTitle` 22 w700 (that is Title 1 *emphasized*, misnamed), section
  header 12.5 w600 secondary, toolbar app name 14.5 w700, platform name
  13.5 w600, episode title 13.5 w500/w600, buttons 13.5 w600. When
  everything is semibold, nothing is emphasized — and w600/w700 at small
  sizes on a tinted background is a large part of the "plastic label"
  feel.
- Leading: body 13 × 1.35 = 17.6 pt (system 16); caption 11.5 × 1.35.
  Rows feel airy in the wrong places while controls are cramped.
- Font selection: `themeData()` sets only `fontFamilyFallback`
  (`theme.dart:93-99`); the primary family is whatever Material defaults
  to per platform. On Windows that is not Segoe UI Variable; the fallback
  list starting with `-apple-system` does not select SF Pro in Flutter.
  Verify on both OSes and set the family explicitly per platform.
- Mono at 11.5 for paths/URLs/counts; counts and limits should be
  tabular figures in the text font, paths in SF Mono at 11.

**Fix [Audit mapping to Apple styles]**

| Role in app | Now | Use |
|-------------|-----|-----|
| Episode title (middle header) | 22 w700 | Title 1, 22 Regular (Bold only if it is *the* window title) |
| Platform name (detail header) | 17 w700 | Title 3, 15 Semibold |
| Section header (sidebar/group) | 12.5 w600 secondary | Subheadline emphasized: 11 Semibold, secondary; sentence case, not uppercase |
| Row primary (episode/platform) | 13.5 w500–600 | Body 13 Regular; selected sidebar row 13 Semibold [Apple 27] |
| Row secondary / preview | 11.5–12.5 | Callout 12 Regular secondary (preview), Subheadline 11 secondary (meta) |
| Field label | 13 w600 | Headline 13 Bold is too strong for every field; use Body emphasized 13 Semibold |
| Help / limits / counts | 11.5 | Footnote 10 secondary; counts tabular |
| Button label | 13.5 w600 | Body 13 Regular (medium/large controls: 13 Semibold for prominent only) |
| Toolbar title | 14.5 w700 app name | 13 Semibold, *content* title, not app name (§7) |
| Mono (path/URL) | 11.5 | 11 SF Mono / Consolas, secondary, middle-truncated |

Set leading explicitly: 13/16, 12/15, 11/14, 10/13 (height factors
1.231 / 1.25 / 1.273 / 1.30). Tracking: leave 0 in Flutter (system
tracking at 13 pt is −0.08 pt, negligible); do not add letter-spacing to
section headers. Families: macOS — system default (SF Pro via
`.SF NS Text`/`-apple-system` as Flutter allows, verify); Windows —
`Segoe UI Variable Text`, fallback `Segoe UI`; CJK fallback `PingFang SC`
(mac) / `Microsoft YaHei UI` (Win) *after* the Latin family.

## 3. Color and vibrancy

**[Apple]** (HIG Color; Materials): use semantic/dynamic colors; don't
hard-code system values in native apps (they shift per release/context);
supply light/dark/increased-contrast variants; on materials use *vibrant*
label/fill/separator colors so contrast survives translucency; color on
Liquid Glass sparingly, monochrome symbols by default; accent color is
the user's system choice and replaces the app accent except for
fixed-color sidebar icons (HIG Sidebars/Color). Don't rely on color alone
for status.

**Current gaps**

- A bespoke warm palette: window #F1EEE8, content #F6F4F0, group #FCFBF8,
  inset #F0ECE3, fills #E7E2D8, labels #23211E on warm alphas
  (`theme.dart:17-44`). Every surface is beige-tinted, so (a) content
  never reads as the neutral layer glass floats over, (b) brand glyphs and
  status colors sit on a colored ground and clash by hue, (c) dark mode
  (#171716/#22201E warm grays) looks brown next to native neutral dark.
  This single choice does more for the "plastic/cream" impression than
  any shadow.
- Accent #2A548C / #406FA3 (desaturated steel) used at full strength for
  two selections, chips, links, focus, progress, checkbox. Desaturated +
  full-area = dull slab; native selection is a brighter system accent
  used in *one* pane at a time (§5).
- Secondary label (warm #443F37 at 0.60 alpha) composites to ≈3.3:1 on
  the light content background — below 4.5:1 for 11.5–13 pt text.
  Tertiary (0.30 alpha) ≈1.7:1, yet it is used for placeholders and
  hints. Dark secondary ≈5.7:1 is fine; dark tertiary ≈2.4:1 is not
  text-safe. Status colors on light group bg: green #3E9B63 ≈3.3:1,
  orange #C47A26 ≈3.3:1, red #C94A42 ≈4.5:1 — green/orange fail as
  11–12 pt text.
- No vibrancy: labels on glass are fixed warm colors; on accent they are
  hand-set white at 0.85/0.90/0.95 in at least six places. Separator
  black 0.12 / white 0.18 at 0.7 pt is heavier than native hairlines,
  especially in dark mode.
- Semantic colors are missing entirely: no unemphasized (inactive)
  selection, no placeholder vs tertiary distinction, no increased-
  contrast variants.

**Fix [Audit token set — neutral, semantic]**

Keep a *hint* of warmth only in the logo/brand moments, not in surfaces.

| Token | Light | Dark |
|-------|-------|------|
| window/base bg | #ECECEC | #282828 |
| content bg | #FFFFFF | #1E1E1E |
| grouped/inset bg | #F5F5F7 | #2C2C2E |
| field bg | #FFFFFF | #1E1E1E |
| field border | black 0.14 | white 0.16 |
| label | black 0.85 | white 0.85 |
| secondary label | black 0.55 | white 0.60 |
| tertiary label (non-text only) | black 0.28 | white 0.32 |
| placeholder | black 0.32 | white 0.36 |
| separator (0.5 pt) | black 0.10 | white 0.12 |
| fill primary / secondary / tertiary | rgba(120,120,128, .20/.16/.12) | rgba(120,120,128, .36/.32/.24) |
| hover fill | label 0.05 | label 0.07 |
| selection (key pane) | accent (below) | accent |
| selection (unemphasized) | black 0.10, label stays label | white 0.14, label stays label |
| accent | #007AFF | #0A84FF |
| green / red / orange (fills & dots) | #34C759 / #FF3B30 / #FF9500 | #30D158 / #FF453A / #FF9F0A |
| green / red / orange (small text on content) | #248A3D / #D70015 / #B25F00 | #30D158 / #FF6961 / #FFB340 |

Notes: white on #007AFF is 4.0:1 — that is the system selection pattern
(semibold 13 pt); do not "fix" it by darkening the accent, fix it by
using full-accent selection in only one pane (§5). If brand steel must
stay, use it only for the prominent button and logo, and use system blue
for selection/focus/links; a steel selection + blue links (or vice versa)
is worse than either alone. On glass, labels = label/secondary tokens
above (they are already alpha-based, i.e. vibrancy-like); never warm-tint
them. Ambient gradient: delete. If a backdrop is needed behind the
sidebar glass, it is the content bg extending under it, full stop.

## 4. Sidebars and split view

**[Apple]** (HIG Sidebars, updated 2026-06-08; Split views; WWDC25-310;
WWDC26-289): sidebar floats in the glass layer (26: inset pane; 27:
edge-to-edge, content still flows behind); extend content beneath it;
≤2 hierarchy levels; succinct group labels; familiar symbols; icons use
the accent color by default, fixed colors sparingly and meaningfully;
let people hide it (toolbar button + View menu); row height/text/glyph
follow the user's sidebar icon-size setting (small/medium/large);
don't put critical actions at the bottom; persistently highlight the
selection in each pane that leads to detail.

**Current gaps**

- The "sidebar" is a fixed 282 pt glass card containing a root-folder
  header block, the episode list, and a History footer
  (`home.dart:238-477`). It cannot be hidden or resized; below 1080 pt
  the whole window becomes a stacked list with fixed 320/560/720 pt
  panes (`home.dart:72-99`) instead of collapsing the sidebar.
- Episode rows are two-line cards with status chips (§5), not source-list
  rows. Root name at 15 w700 + mono path + Refresh/Choose text buttons
  make the sidebar header heavier than the content it navigates.
- History at the bottom is exactly the critical-action-at-bottom pattern
  HIG warns against.
- Middle column fixed at 428 pt; detail flexes. No pane resizing, no
  minimums tied to content.

**Fix [Audit]**

- Width 240 pt default, resizable 200–320, hideable (toolbar toggle +
  View ▸ Show/Hide Sidebar, ⌃⌘S); auto-collapse under 980 pt window
  width instead of stacking. Middle column min 380, detail min 420.
- Sidebar structure: section header "Episodes" (11 Semibold secondary,
  16 pt leading inset, 6 pt below), rows §5, root folder as a single
  sidebar row (folder symbol + name, secondary path as tooltip), Refresh/
  Choose as icon buttons in the toolbar over the sidebar or a context
  menu on the root row. History moves to the toolbar More menu / menu bar.
- Background: regular glass (§1) over extended content bg; trailing
  separator 0.5 pt. No card margin/shadow in the 27 target; if shipping
  the 26 look, 10 pt inset, radius 16, shadow §1 — and then the detail
  column must *not* also be a floating card.

## 5. Lists, rows, selection

**[Apple]** (HIG Lists and tables; Color; WWDC26-289): prefer text rows,
succinct text, middle truncation for filenames/paths; navigation lists
persistently highlight selection; selection uses
`selectedContentBackgroundColor` in the key view and
`unemphasizedSelectedContentBackgroundColor` otherwise; 27 sidebar
selection adds semibold text.

**Current gaps**

- Episode row: padding 12×10, title up to 2 lines at 13.5, meta line,
  chip row → ≈78–96 pt tall, 4 pt gap between rows, radius 12
  (panel−10), selected = full accent + accent shadow blur 10
  (`home.dart:325-443`). That is a card list, and the shadow makes the
  selected card look lifted/plastic.
- Platform row: 36 pt avatar + padding 11 vertical → ≈58 pt, containing
  name + hints + custom-copy flag + dirty dot + preview + ready dot/text
  + login dot/text + circular checkbox (`home.dart:1095-1295`). Too much
  status per row (§9); row text truncates while status columns don't.
- Both rows use full-accent selection simultaneously. In a split view
  only the key/focused pane shows accent selection; the other shows
  unemphasized gray. Two saturated slabs is the loudest non-native signal
  in the window.
- Hover = accent tint (0.06 light / 0.10 dark) + press scale 0.99
  (`widgets.dart:169-244`). Native list hover (where it exists) is a
  neutral fill; rows do not scale.
- Hairlines 0.7 pt; grouped-section divider indent 16 (should align with
  text, §10); platform divider indent 58 happens to align with text
  (10 + 36 + 12) — keep that logic, fix the weight.

**Fix [Audit]**

- Episode (sidebar) row: height 44 pt single-line title (13 Regular,
  selected Semibold) + 11 pt secondary meta on the same baseline row
  right-aligned, or 52 pt if two lines are truly needed; horizontal
  inset 10, row radius 8, inter-row gap 2. Status chips leave the row:
  one 6 pt dot (green/red) or nothing; details belong in the middle
  column. Selected: accent fill, white label, *no shadow*; unemphasized
  (when platform list is key): fill black 0.10 / white 0.14, label
  normal. Hover: label 0.05 fill, no scale, 90 ms fade.
- Platform row: height 52 pt (28 pt avatar, §11), padding 10 horizontal /
  8 vertical, radius 8. Name 13 Regular (Semibold when selected),
  preview 12 secondary one line. Trailing: one status text (12, §3 text
  colors) + checkbox (§6). Login state moves to the detail header /
  tooltip; dirty = 6 pt orange dot before the name or a "•" after it,
  not a third column.
- Selection emphasis follows focus: clicking a pane makes it key
  (accent), the other drops to unemphasized. Default key pane = platform
  list (it drives the detail). Animate selection fill 140 ms easeOut;
  do not animate row scale or text color separately (single
  `AnimatedContainer` color + text style swap is enough).
- Separators 0.5 pt, indent = text leading edge (episode 10, platform
  50 with 28 pt avatar: 10+28+12), end indent 10. No separator adjacent
  to the selected row (native behavior: selection covers it).

## 6. Controls

**[Apple]** (HIG Buttons updated 2025-12-16; Toggles; Segmented controls;
Pop-up buttons; WWDC25-310): one (at most two) prominent buttons per view,
style—not size—distinguishes the preferred choice; always a press state;
macOS control sizes mini→extra-large, mini/small/medium are rounded
rectangles, large/extra-large are capsules; controls got slightly taller
in 26 — don't hard-code heights natively; switch only in list rows,
checkbox is a small rounded square, prefer switch for emphasized
settings, mini switch inside grouped forms; segmented = closely related
choices, equal widths, text *or* symbols; pop-up button = flat mutually
exclusive options with a useful default.

**Current gaps**

- Every `GlassButton` is a capsule ≈38–40 pt tall (padding 18×10,
  13.5 w600) whether it is the primary action or "Copy text"
  (`glass.dart:322-391`). Capsule-everywhere is an iOS/touch signal; on
  Mac, medium controls are rounded rectangles. `FittedBox(scaleDown)`
  shrinks labels instead of truncating/wrapping — text size becomes
  inconsistent between buttons.
- Glass buttons inside glass bars (§1); disabled = whole-button opacity
  0.45 including the glass, so disabled prominent buttons still look
  saturated.
- `MacSwitch` 46×28 with gradient thumb, green glow shadow, hover scale
  1.04 (`widgets.dart:441-556`) — iOS proportions and behavior. It is
  also used in the action bar next to a "Log" label, not in a list row.
- `MacCheck` is a 22 pt circle with accent glow and hover scale 1.12
  (`widgets.dart:558-680`) — Reminders-style, not a Mac checkbox.
- `MacSegmented`: glass track + white/#636366 thumb + shadow, segment
  padding 13×6, 12.5 pt labels, press scale 0.94 (`widgets.dart:682-859`).
  Inside the glass action bar this is glass-on-glass-on-glass.
- `MacPopup`: Material `PopupMenuButton`, elevation 12, opaque fill,
  radius 14, item height 36, accent checkmark (`widgets.dart:1013-1156`).
  The menu is the least Mac-like surface in the app: no glass, no
  vibrancy, Material shadow and ripple geometry.
- Text fields: radius 10, padding 12×10 (≈38 pt tall), 1 pt border,
  focus = accent border + accent glow blur 10 (`widgets.dart:913-1011`,
  same for chips editor). Native fields are ~28 pt (regular) with a
  focus ring, not a glow.
- Slider (theme): track 5, thumb radius 10 (20 pt), overlay 18 — touch
  sized. Scrollbar thumb 6 pt is fine.

**Fix [Audit control metrics]**

| Control | Size | Radius | Notes |
|---------|------|--------|-------|
| Push button, medium (default in content/bars) | h 28, pad 12 horiz | 8 | fill label 0.08/0.14; label 13 Regular |
| Push button, large (primary in action bar / sheet) | h 36, pad 16 | capsule | prominent = accent fill, white 13 Semibold |
| Icon button (toolbar) | 28×28, glyph 16 | 8 (grouped: capsule group) | monochrome, hover fill label 0.06 |
| Text button (Refresh/Choose/Select all) | h 24, pad 6 | 6 hover fill | accent label 13 Regular, no capsule hover |
| Switch | 38×22, thumb 18 | capsule | on = green §3 (or accent), off = fill tertiary; no gradient, no glow, no hover scale; press = thumb widens to 22 |
| Checkbox | 16×16 | 4 | on = accent fill + white check 11; off = field bg + border label 0.25, 1 pt; hit area 28×28 |
| Segmented | h 28, pad 2, segment pad 12 | 8 track / 6 thumb* | track fill label 0.06/0.10, thumb white/#48484A, shadow §10; label 13, selected Semibold |
| Pop-up button | h 28, pad 10/6 | 8 | fill label 0.08/0.14, chevron 11 secondary; menu §8 |
| Text field (single line) | h 28, pad 8 horiz | 8 | §3 field tokens; focus ring 2 pt accent 0.55 alpha *outside* border, no glow |
| Text area / chips editor | min h 64 | 8 | same field tokens; chips: fill accent 0.14/0.28, label 12, radius capsule, h 22 |
| Slider | track 4, thumb 16 | capsule | active accent, inactive fill tertiary; thumb white, shadow §10 |
| Progress bar | h 4 | capsule | flat accent fill, track fill tertiary; no gradient, no glow |

\* If the segmented control sits in a capsule glass bar, use capsule
track/thumb for concentricity [Apple, WWDC25-310 borderShape]; in content,
rounded-rect. Press feedback for all: fill darkens by 0.06 alpha (or
label 0.10 overlay), 90 ms; scale only on glass floating controls,
0.98, and never hover-grow. Disabled: label/fill at 0.35 alpha, glass
itself unchanged.

## 7. Toolbars

**[Apple]** (HIG Toolbars, updated 2025-12-16; WWDC25-310): toolbar items
grouped logically, max ~3 groups, leading = navigation/sidebar toggle +
title, center = common actions, trailing = inspector/search/More/primary;
one prominent action, trailing; prefer symbols without borders,
monochrome; don't mix text and symbol buttons in one group; reduce custom
backgrounds/tints; title is the *content*, under 15 characters, never the
app name; every toolbar command also exists in the menu bar; non-
interactive items (titles, status) do not sit on glass.

**Current gaps**: `_Toolbar` (`home.dart:168-222`) is 58 pt tall, shows
the app logo (34 pt) + app name (14.5 w700) on the leading side and one
glass-capsule gear button trailing. That is a web-app header, not a Mac
toolbar: logo + app name, no sidebar toggle, no search, no grouping, no
scroll-edge treatment, and the gear is a lone glass capsule while the
title sits on the ambient gradient.

**Fix [Audit]**: height 52 pt integrated with the title bar area (traffic
lights remain the window's). Leading: sidebar toggle icon button (28×28)
+ content title (episode name or "Episodes", 13 Semibold, no logo).
Center/over-middle-column: File check, Select all/Clear as text buttons
or a More menu. Trailing: History, Login status, Settings gear — one
glass group of icon buttons (capsule container, radius = h/2, items
28×28, glyph 16 monochrome), separated from any prominent action.
Primary action (Fill/Publish) stays in the bottom action bar, not the
toolbar — one prominent per view. Under the toolbar, scrolling content
gets a hard scroll-edge: content bg at 0.85 alpha + 0.5 pt separator
appearing after scroll offset > 0, 140 ms fade (27 behavior under
free-floating titles). Tooltips on every icon button (500 ms delay),
with shortcut shown.

## 8. Menus

**[Apple]** (HIG The menu bar; Context menus; WWDC25-310; WWDC26-289):
macOS menu bar is essential and lists *all* commands, standard menus in
standard order, unavailable items dimmed not hidden, standard shortcuts;
context menus: relevant, few items, ≤~3 groups, hide unavailable items,
always also available in the main interface, familiar icons; menus got
icon columns in 26, minimal by default in 27.

**Current gaps**: no `PlatformMenuBar` anywhere in `app/lib`, no context
menus (`onSecondaryTap` absent), the only menu is the Material pop-up
(§6), and date/time entry uses Material `showDatePicker`/`showTimePicker`
(`detail.dart:488-497`) — on macOS these are the single most foreign
surfaces possible. Commands like Save (⌘S), Refresh (⌘R), Settings (⌘,),
Show/Hide Sidebar exist only as on-screen buttons, if at all.

**Fix [Audit]**: add `PlatformMenuBar` (macOS) with App / File / Edit /
View / Window / Help; File: Choose Root… (⌘O), Refresh (⌘R), Save Draft
(⌘S), Revert; Edit: standard; View: Show/Hide Sidebar (⌃⌘S), History;
App: Settings… (⌘,). On Windows, the same commands in a hamburger/More
menu or none — but shortcuts must work on both. Context menus on episode
rows (Open Folder, Refresh, Copy Path), platform rows (Select/Deselect,
Copy Copy, Open Upload Page, Check Login), cover slots (Reveal, Copy
Path): ≤6 items, separators between groups, destructive last in red.
Menu surface (pop-up + context): regular glass (§1 recipe, fill alpha
0.78 light / 0.72 dark for legibility), radius 12, padding 5, item
height 26, label 13, checkmark column 20, hover/selected item = accent
fill radius 7 with white label, shadow black 0.22 blur 24 y+8, open
animation 140 ms fade + scale 0.98→1 anchored at the button (menus
materialize from their source [Apple, WWDC25-219]), no Material
elevation/ripple. Replace Material date/time pickers with a glass sheet
containing a date field + time field (or stepper), or at minimum theme
the Material picker to §3 tokens and radius 12 — the former is preferred.

## 9. Feedback, motion, status

**[Apple]** (HIG Feedback; Color; WWDC25-219): match feedback weight to
significance; status integrated near the item it describes; alerts only
for critical/actionable; confirm significant completion, otherwise
silence; never color alone; glass illuminates on interaction and
materializes rather than fades; Reduce Motion disables elastic effects.

**Current gaps**

- Motion system (`theme.dart:151-197`): 120/220/360 ms with easeOutCubic,
  stagger 36 ms × up to 8, fade+slide-10 entrances on rows/chips/cards,
  360 ms theme veil, dialog scale 0.965 + rise, toast rise+scale,
  hover-grow on glass (1.012), switch (1.04), check (1.12), chip (1.05),
  cover (1.04), press-shrink to 0.88–0.99, `easeOutBack` pops. Desktop
  Mac UI is mostly *instant* with short fades; this much choreography,
  especially scale on hover, reads as a mobile/web template.
- Status duplication: platform row shows ready dot + ready text + login
  dot + login text + dirty dot + custom-copy flag; detail header repeats
  it as 4–5 saturated pills (`detail.dart:137-181`), including a full
  accent "Selected" pill. Color is doing the work text should do, and
  green/red text fails contrast on light (§3).
- Toast: glass capsule bottom-right, 2.8 s, icon + text
  (`widgets.dart:1354-1524`). Acceptable as transient confirmation, but
  it confirms routine actions (copy, save, switch folder) that native
  apps confirm inline or not at all.
- Loading: centered spinner, no label, over the whole window
  (`home.dart:151-159`).
- Progress bar: gradient + colored glow (`widgets.dart:293-336`).

**Fix [Audit]**

- Durations: hover/press 90 ms; selection/segmented/popup 140 ms;
  content crossfade 180 ms; sheet/dialog 240 ms enter (fade + scale
  0.98→1, no slide), 160 ms exit; theme change 200 ms crossfade, no
  veil. Curves: `easeOutCubic` enter, `easeInOutCubic` moves,
  `easeInCubic` exit; delete `easeOutBack` from controls (keep, at most,
  for a completion checkmark). No stagger on list rows; entrance
  animation only for genuinely new content (new episode), fade only.
  No hover scale anywhere; press scale 0.98 on floating glass only.
  Reduced motion: all of the above → 1 ms (already plumbed, keep).
- Status: one trailing status text per platform row (§5); detail header
  keeps at most two pills (readiness, login) as *neutral* fill
  (label 0.06) with a 6 pt colored dot + label-color text; "Selected"
  pill deleted (the checkbox already says it); unsaved = orange dot +
  "Unsaved" text in the save bar only. Dots 6 pt, colors §3 fills;
  text always label/secondary, never green/red/orange at 11–12 pt.
- Toast → inline status where possible (save bar "Saved 14:02", copy
  button checkmark swap for 1.2 s); keep toast only for errors and
  completion of long operations, top-center under the toolbar, regular
  glass radius 12 (not capsule), 13 pt label, auto-dismiss 4 s, error
  variant with a recovery action button.
- Loading: spinner 14 pt + 12 pt secondary label ("Loading episodes…")
  in the affected pane only; determinate progress (flat, §6) whenever a
  fraction is known.

## 10. Geometry: radii, shadows, hairlines, spacing

**[Apple]**: concentricity — nested radius = outer radius − inset
(WWDC25-310, WWDC26-289 corner APIs); capsule = radius h/2, for large
controls and floating bars; mini/small/medium controls are rounded
rectangles. Split-view divider: prefer thin, 1 pt (HIG Split views).

**Current**: radius scale sheet 24 / panel 22 / card 16 / menu 14 /
inset 12 / row 10 / field 10 (`theme.dart:113-121`) is uniformly ~1.5×
native-feeling values, and because panels float with 12 pt window
padding + 16 pt gutters, the window reads as three rounded trays.
Shadows: glass double shadow (§1), detail card same, selected row accent
shadow, control glows. Hairlines 0.7 pt. Grouped section: card radius 16
+ 0.7 border + divider indent 16 (`widgets.dart:884-905`); flat inset
sections are darker trays inside the detail card.

**Fix [Audit scale]**

| Element | Radius | Shadow / border |
|---------|--------|-----------------|
| Sheet/dialog | 16 | black 0.25 blur 40 y+12; border 0.5 separator |
| Floating glass bar | capsule if h ≤ 52, else 20 | §1 |
| Menu/popover | 12 | §8 |
| Grouped section (content) | 12 | no shadow; border 0.5 separator *or* fill difference, not both |
| Inset section in detail | 10 | fill grouped bg, no border |
| List row selection | 8 | none |
| Field / pop-up / segmented track | 8 | §6 |
| Button medium / large | 8 / capsule | none (fill only) |
| Platform avatar tile | 22% of size (28→6, 36→8, 46→10) | border 0.5, §11 |
| Cover thumbnail | 8 | border 0.5 separator; missing = 1 pt red 0.55 |
| Focus ring | element radius + 2 | 2 pt accent 0.55, offset 2, no glow |

Spacing: window padding 0 (panes edge-to-edge, §4); content insets
20 pt (middle/detail), sidebar row inset 10; section spacing 20 above
header, 6 header→group, 16 group→next header; field row padding
12 vertical / 16 horizontal inside grouped sections, divider indent 16
(text edge). Hairlines 0.5 pt everywhere; at 1× (non-Retina/Windows
100%) render 1 px with separator alpha × 0.7 to avoid a heavy line.

## 11. Platform icons — TikTok/X black-on-dark, and the tile system

**Diagnosis.** `PlatformAvatar` (`widgets.dart:341-420`): tile 34 pt
default (36 in platform rows, 46 detail, 26–30 elsewhere), glyph 62% of
tile, radius 25% of size, border 0.7 separator. For TikTok and X the
glyph is hard-coded #23211E in *both* appearances; the tile is #FCFBF8
light but #2A2825 dark. Dark-mode contrast glyph-on-tile = **1.09:1** —
the glyph is effectively invisible; only the tile outline shows. On the
accent-selected row the tile flips to white 0.94, which works
(≈15:1) but looks like a white sticker. `dimmed` (not included) applies
0.42 opacity to the whole tile, making dark TikTok/X fully vanish and
washing out every other glyph. The other brand glyphs keep their SVG
fill on the dark tile: Facebook #0866FF ≈3.1:1, YouTube #FF0000 ≈3.7:1,
Instagram #FF0069 ≈3.8:1, Bilibili #00A1D6 ≈5.0:1 — visible, but the
reds/blues are muddy. Douyin is the exception done right: white glyph
with cyan/red offsets on a #17181C stage in both appearances
(≈17.7:1) — which also proves the fix: monochrome glyphs must invert
with appearance, exactly as system symbols on glass flip light/dark
[Apple, WWDC25-219; HIG Color] and as app icons ship dark variants.

**Recommendation [Audit] — adaptive tile, one rule for all 13 platforms:**

| Case | Tile | Glyph |
|------|------|-------|
| Light appearance | #FFFFFF | brand color; monochrome (TikTok/X) #000000 |
| Dark appearance | #2C2C2E | brand color; monochrome #FFFFFF |
| Douyin (both) | #17181C | white + #25C7D9/#FE2C55 offsets ±1 pt (keep) |
| On accent selection | *no tile* — glyph directly on accent | white (monochrome and brand alike, via `srcIn` tint) |
| Dimmed / not included | tile unchanged | glyph alpha 0.45; tile alpha 0.6 — never whole-tile 0.42 |

- Border 0.5 pt: black 0.08 light / white 0.12 dark (on-accent: none).
  No shadow. Radius 22% of size. Glyph 58% of tile (36→21, 28→16,
  46→27). Sizes: platform row 28, detail header 40, sheets/login 28.
- If full-accent selection is retained in the platform list, the
  no-tile white glyph is the macOS sidebar pattern (symbol on selection)
  and removes the sticker. If selection becomes unemphasized/tinted
  (§5), keep the normal tile — no special case at all. Either way,
  delete the white-tile branch.
- Brand glyphs in dark mode: keep brand hue but lift lightness until
  contrast on #2C2C2E ≥ 3.5:1 (graphical-object floor): e.g. Facebook
  #0866FF→#2D88FF, YouTube #FF0000→#FF3B30, Instagram #FF0069→#FF375F,
  Weibo #E6162D→#FF453A, Xiaohongshu #FF2442→#FF4D5E, Kuaishou
  #FF4906→#FF6A2B. Verify each in code review with a contrast check;
  light mode keeps the authentic SVG fills.
- Implementation shape: `PlatformAvatar` resolves `(tile, glyphTint)`
  from `(id, dark, onAccent)` in one table; monochrome ids
  `{tiktok, x}` tint = dark ? white : black. Add a widget test asserting
  glyph/tile contrast ≥ 3.5:1 for every platform × appearance ×
  onAccent, so this cannot regress silently.

## 12. Priority order

**P0 — kills the plastic look (tokens + layering, no layout change):**
1. Neutral palette (§3), delete ambient gradient.
2. Glass-on-glass removal: fills inside bars; prominent = regular tinted
   glass; simplify glass recipe + shader (§1).
3. Selection: one accent pane, unemphasized other, no selected shadow (§5).
4. TikTok/X adaptive glyph + tile table (§11) — also a correctness bug.
5. Type scale mapping, kill half sizes and w700 (§2).
6. Radii/shadow/hairline scale (§10); delete glow shadows and gradients
   in progress/switch/asset tile.

**P1 — native structure:** edge-to-edge sidebar + hide/resize (§4),
detail as inspector not card, toolbar rebuild (§7), menu bar + context
menus + menu surface (§8), control metrics (§6), status de-duplication
and motion diet (§9).

**P2 — fidelity:** inactive-window state, Reduce Transparency/Increase
Contrast, scroll-edge effects, background extension under sidebar,
Material date/time picker replacement, per-platform font verification,
contrast test suite (§11).

Acceptance check for each step: screenshot light + dark + inactive
window at 100% and 200% scaling; no surface may have gradient + border +
shadow simultaneously; exactly one accent-filled element per pane;
secondary text ≥ 4.5:1 on its actual background; TikTok/X glyphs visible
at 28 pt in dark mode without squinting.

## 13. Sources

Accessed 2026-12-12. HIG pages list their own change dates; WWDC sessions
are June 2025 (WWDC25, macOS 26 Tahoe) and June 2026 (WWDC26, macOS 27).

Apple HIG (developer.apple.com/design/human-interface-guidelines/…):

- Materials — Liquid Glass updated 2025-09-09 (added 2025-06-09):
  https://developer.apple.com/design/human-interface-guidelines/materials
- Color — Liquid Glass guidance updated 2025-12-16:
  https://developer.apple.com/design/human-interface-guidelines/color
- Typography — emphasized weights added 2025-12-16; macOS table §2:
  https://developer.apple.com/design/human-interface-guidelines/typography
- Sidebars — icon-color guidance updated 2026-06-08:
  https://developer.apple.com/design/human-interface-guidelines/sidebars
- Lists and tables — last change 2023-06-21:
  https://developer.apple.com/design/human-interface-guidelines/lists-and-tables
- Toolbars — Liquid Glass updated 2025-12-16:
  https://developer.apple.com/design/human-interface-guidelines/toolbars
- Buttons — Liquid Glass updated 2025-12-16:
  https://developer.apple.com/design/human-interface-guidelines/buttons
- Toggles — macOS switch guidance 2024-03-29:
  https://developer.apple.com/design/human-interface-guidelines/toggles
- Segmented controls:
  https://developer.apple.com/design/human-interface-guidelines/segmented-controls
- Pop-up buttons:
  https://developer.apple.com/design/human-interface-guidelines/pop-up-buttons
- The menu bar:
  https://developer.apple.com/design/human-interface-guidelines/the-menu-bar
- Context menus — unavailable-item guidance 2023-12-05:
  https://developer.apple.com/design/human-interface-guidelines/context-menus
- Feedback:
  https://developer.apple.com/design/human-interface-guidelines/feedback
- Split views:
  https://developer.apple.com/design/human-interface-guidelines/split-views

WWDC sessions (Apple Developer videos):

- WWDC25-219 Meet Liquid Glass — lensing, adaptivity, glass-on-glass,
  regular vs clear, tinting, accessibility modifiers:
  https://developer.apple.com/videos/play/wwdc2025/219/
- WWDC25-310 Build an AppKit app with the new design — floating sidebar,
  toolbar grouping, scroll edge, control sizes/shapes, tint prominence,
  menu icons, glass containers:
  https://developer.apple.com/videos/play/wwdc2025/310/
- WWDC26-289 Modernize your AppKit app — macOS 27: edge-to-edge sidebars,
  semibold sidebar selection, hard scroll edge under titles, glass
  bounce, concentricity APIs:
  https://developer.apple.com/videos/play/wwdc2026/289

Caveat: Apple publishes rules and the type table, not material recipes.
Every opacity/radius/shadow/duration in §§1, 3, 5–10 marked [Audit] is
this audit's Flutter approximation of the system appearance, to be
tuned against screenshots of native macOS 27 apps (Finder, Mail,
System Settings) during implementation — not quoted from Apple.

## 14. Addendum (2026-12-12, parallel review): sample code + status

### Apple sample code / developer docs consulted

- **Landmarks: Building an app with Liquid Glass** (Apple sample project,
  referenced from the Liquid Glass technology overview, accessed
  2026-12-12): https://developer.apple.com/documentation/technologyoverviews/liquid-glass
  Takeaways for this app: edge-to-edge content with background extension
  under sidebar/inspector; glass applied to *custom functional elements
  only*, via one container so shapes morph instead of stacking; adaptive
  window-size behavior. This is the structural model behind §1/§4 fixes —
  the sidebar/inspector are glass over extended content, never cards
  containing content.
- **Applying Liquid Glass to custom views** (SwiftUI docs, accessed
  2026-12-12): https://developer.apple.com/documentation/swiftui/applying-liquid-glass-to-custom-views
  `glassEffect()` defaults to `regular` in a capsule; alternate shapes
  take explicit corner radii (example: 16 pt rect); tint + `interactive()`
  is how a prominent/action element is expressed — i.e. one tinted
  interactive element, not tinted surfaces everywhere. `GlassEffectContainer`
  spacing controls how neighboring glass shapes blend/morph — the native
  equivalent of "one glass bar containing fill controls" (§1): in Flutter,
  one `LiquidGlass` container per bar, children are fills.
- **WWDC25-323 Build a SwiftUI app with the new design** (June 2025):
  https://developer.apple.com/videos/play/wwdc2025/323/
  Structural components (split view, toolbar) adopt glass automatically;
  toolbar items sit on a floating glass surface adapting to content
  beneath; dialogs morph out of their presenting button; toggles/
  segmented/sliders become glass *during interaction* only. Flutter
  translation: toolbar = one glass group (§7), dialogs anchored-scale
  from source (§8/§9), switch/segmented resting state is a flat fill.

### Implementation status vs. this audit (theme.dart as read 2026-12-12)

Already adopted in `app/lib/src/theme.dart` (matches §2/§3/§10):
neutral semantic palette (window #ECECEC/#282828, content #FFFFFF/#1E1E1E,
grouped #F5F5F7/#2C2C2E, accent #007AFF/#0A84FF, label/secondary/
tertiary/placeholder/separator alphas, unemphasized selection
black 0.10 / white 0.14), whole-point type scale with system leading
(13/16, 12/15, 11/14, 10/13, Title 1 22 Regular, Title 3 15 Semibold),
radius scale (sheet 16 / panel 20 / card·menu 12 / inset 10 / row·field 8,
hairline 0.5, icon 22%, cover cap 8), slider track 4, scrollbar 6 pt.

Still diverging, in priority order:

1. **Motion tokens** (`theme.dart` Motion): fast/base/slow/sheet =
   120/220/360/320 ms + 36 ms stagger + `easeOutBack` pop. §9 spec:
   hover/press 90, selection 140, crossfade 180, sheet 240 in / 160 out,
   no row stagger, no pop on controls. Retune tokens; keep reduced-motion
   collapse and developer timeScale plumbing.
2. **Screenshot evidence** (`ui-preview-flutter12-main.png`, pre-fix):
   two full-accent selections at once (episode + Douyin row), status
   pills ×4 in detail header, capsule buttons of every rank in the
   bottom bar, glass segmented + switch inside the glass bar, app name
   in toolbar, floating detail card. Each maps to §5/§9/§6/§1/§7/§1
   respectively; re-shoot light + dark after fixes and diff against §12
   acceptance checks.
3. **Font family**: only `fontFamilyFallback` is set; primary family is
   platform-default Material. §2: set explicitly per platform and verify
   SF Pro (mac) / Segoe UI Variable Text (Windows) actually render.
