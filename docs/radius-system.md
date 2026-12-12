# Radius system

One unified corner-radius scale for the whole app (Moritz, 2026-12-12:
保持圆角统一）. Same-role elements use the same radius everywhere —
main window, settings, onboarding, dialogs, diagnostics, developer
mode. Tokens live in `app/lib/src/theme.dart` (`Radii`); stray numeric
radius literals anywhere else fail `app/test/radius_guard_test.dart`.

## Floating-card scheme

- **Left column** (episodes) and **right column** (detail form) are
  floating rounded cards on the window base: 12 px edge margin,
  radius `panel` (22), hairline border + shadow.
- **Middle column** (platforms) sits flat directly on the base — no
  rounded floating card, square corners (`BorderRadius.zero`).
- **Bottom action bar** is a floating glass capsule/panel.
- **Right form** sections are flat insets inside the card, radius
  `inset` (12), not nested floating cards.

## Token table

| Token | Value | Used for |
|---|---|---|
| `Radii.sheet` | 24 | Dialogs, settings, onboarding sheets |
| `Radii.panel` | 22 | Floating side cards, bottom action bar |
| `Radii.card` | 16 | Grouped sections, asset/progress cards |
| `Radii.menu` | 14 | Popup menus |
| `Radii.inset` | 12 | Flat inset sections in the right form |
| `Radii.row` | 10 | List-row selection highlight |
| `Radii.field` | 10 | Text fields, chips editor, popup buttons |
| `Radii.micro` | 6 | Small text-button hover/focus fills |
| `Radii.scrollbar` | 3 | Scrollbar thumb (6 pt thick) |
| `Radii.capsule` | 999 | Glass buttons, segmented controls, chips, switches, toast — capsule shapes only |
| `Radii.hairline` | 0.5 | Hairline border width (not a corner radius) |

Each token has a `BorderRadius` getter (`sheetR`, `panelR`, `cardR`,
`menuR`, `insetR`, `rowR`, `fieldR`, `microR`, `capsuleR`).

## Formulas (documented exceptions)

- **Icon containers**: `Radii.icon(size)` = size × 0.25.
- **Cover thumbnails**: `Radii.cover(height)` = height × 0.14,
  clamped to 4–12.
- **Concentric nesting**: an element inset by `d` inside a parent
  with radius `R` uses `Radii.nested(R, d)` = `R − d` (clamped to
  0–R), so inner and outer corners stay parallel. Examples in code:
  `nested(panel, 12) = row` (selection inside a floating card),
  `nested(field, 2) = 8` (segmented-control thumb),
  `nested(card, 10) = micro`.

## Guard

`app/test/radius_guard_test.dart` fails on numeric literals in
`BorderRadius.circular(...)`, `Radius.circular/elliptical(...)`,
`borderRadius:`, `cornerRadius:`, and `radius:` anywhere under
`app/lib/`, scanning whole files so multi-line calls cannot hide a
literal. Allowlist: token definitions/formulas in `theme.dart`,
`BorderRadius.zero`, parameterized radii fed from tokens at the call
site, and `CupertinoActivityIndicator(radius:)` (spinner size).

## Inventory (2026-12-12)

`Radii.*` references in `app/lib/`: capsuleR 16, hairline 15, cardR 8,
icon 5, fieldR 5, rowR 4, nested 4, microR 4, insetR 4, panel 3,
menuR 3, capsule 3, panelR 2, field 2, cover 2, card 2, sheetR 1,
sheet 1, scrollbar 1, row 1. Non-token `BorderRadius` uses are all
allowlisted: two `BorderRadius.zero`, four
`BorderRadius.circular(Radii.nested(...))`, one
`BorderRadius.vertical(top: Radius.circular(Radii.card))`, one
parameterized `BorderRadius.circular(widget.radius)` in `glass.dart`.

Guard result at inventory time: **zero violations**.

Known divergence outside the guard's scope: the Python web UI
(`web/style.css`) still carries its own literal radii (20/18/9/8 px
etc. alongside the matching 22/12/10). Aligning it to this table is
separate work; the guard covers the Flutter app only.
