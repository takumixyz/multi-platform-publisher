# Radius defects — visual audit 2026-12-12

Source: `acceptance-20261212/*.png` (1440×900). Enlarged corner crops:
`~/workspace/one-fish-distributor/radius-corners-sheet.png` (cells 1–12).
Reference scheme (Moritz): left/right columns are floating rounded cards
(12px edge margin, radius 22, hairline + shadow) on the base; middle column
flat on the base; bottom floating glass action bar; right form flat insets.
Unified tokens: sheet 24 / panel 22 / card 16 / menu 14 / inset 12 /
row·field 10 / capsule only for glass buttons, segmented, chips, switches,
toast; icon = size×0.25; cover = h×0.14 cap 12; nested = outer − inset.

## Defects

1. **No floating cards at all (cell 1, 5).** Left pane and right pane run
   edge-to-edge with square corners meeting the window/toolbar; the agreed
   12px-margin, radius-22 floating cards are absent. This is the headline
   regression.
2. **Right form is a card inside a flat pane (cell 5).** The form group has
   its own ~12px radius and inset while the pane behind it is square, so two
   competing corner languages stack; under the scheme the right column is
   the card (22) and the form inside is flat insets.
3. **Middle column bottom bar floats, top doesn't (cell 6).** The action bar
   is a radius-~20 floating card over a flat column — correct in isolation,
   but its radius matches neither panel 22 nor card 16, and it overlaps list
   rows whose selection radius (~8) is unrelated.
4. **Right bottom bar is a capsule slab (cell 7).** Revert/Save bar spans the
   pane width with near-capsule ends, crossing the form card's bottom corners;
   corner curves intersect instead of nesting concentrically.
5. **Button radius split in one bar (cell 6).** Fill is a full capsule while
   Sign-in / Published links beside it are ~8px rounded rectangles at the
   same height — same-role controls, two radii.
6. **Segmented control vs its container (cell 6).** Parallel/Serial track
   radius ~8 with inner thumb ~6, sitting in a ~20-radius bar with ~14px
   inset: nested should be outer−inset (≈6) for the track's own corner
   relationship to the bar; visually the track corners are too tight against
   the bar's curve.
7. **Selection rows tighter than fields (cells 2, 3, 5).** Episode and
   platform selection highlights read ~8px; text fields read ~8–10px but
   taller/narrower proportions make them look rounder; row and field share
   the row·field token (10) yet don't match visually.
8. **Checkbox radius vs row radius (cell 11).** Checked boxes are ~4px
   squarish while unchecked boxes look rounder (~5–6px) — same control,
   state-dependent corner. Icon tiles (~28px) read ~7px, not size×0.25=7
   consistently: Douyin tile inside the blue row has no tile, neighbours do,
   so tile corners appear/disappear by selection state.
9. **Cover thumbnails (cell 4).** 4:3 / 3:4 / 16:9 covers share one absolute
   radius (~8) despite different heights; token is h×0.14 cap 12, so the
   tall 3:4 should be rounder than 16:9. Topic chips beside them are full
   capsules — fine per token, but chip height vs cover corner scale clashes.
10. **Settings dialog vs inner cards (cell 8).** Dialog sheet radius ~16,
    not sheet 24; appearance cards inside are ~12 with ~10px inset —
    nested should be 24−inset; preview thumbnails inside appearance cards
    are square-cornered rectangles inside rounded cards (non-concentric,
    corners poke toward the card curve).
11. **Grouped lists (cells 9, 10).** Language group radius ~12 in both
    Settings and Onboarding — consistent with each other, but inset from
    dialog edge (~24px) makes concentric value 24−24=0; either dialog
    padding or group radius breaks the nesting rule. Row separators run
    full width into the curve at top/bottom rows.
12. **Onboarding buttons (cell 10).** Next is a capsule, Skip is ~8px
    rounded rect, same row/height — same split as defect 5. Progress dots:
    active dot is a capsule bar, inactive are circles (acceptable, noted).
13. **Toolbar capsule (cell 12).** Top-right history/settings capsule floats
    on a square toolbar strip; its radius (full capsule) vs window corner
    (square in screenshot) and vs bottom bars (~20) gives three bar radii
    in one window.
14. **Status pills vs chips (main, right header).** Ready / Sign-in unknown
    pills are capsules; topic chips are capsules; but "publish.json" and
    "File check" tags in the middle column are ~8px rects — three tag-like
    elements, two radii, no role distinction visible to the user.

## Consistent already

- Language grouped list radius matches between Settings and Onboarding.
- Switch (Log) capsule and slider thumb circle are standard.
- Light and dark use identical geometry (no theme-specific radius drift).
