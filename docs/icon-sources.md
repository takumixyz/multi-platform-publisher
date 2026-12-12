# Platform icon sources and visibility audit

Audited 2026-12-12. Assets live in `app/assets/icons/<id>.svg` and are
mirrored byte-identical in `web/icons/<id>.svg`.

## Sources and licences

| Platform | Asset | Source | Licence |
| --- | --- | --- | --- |
| 抖音 Douyin | `douyin.svg` | Simple Icons "TikTok" glyph (same musical-note mark) | CC0 1.0 |
| 小红书 Xiaohongshu | `xiaohongshu.svg` | Simple Icons "Xiaohongshu" | CC0 1.0 |
| 视频号 Shipinhao | `shipinhao.svg` | Simple Icons "WeChat" glyph (Channels has no separate Simple Icons entry) | CC0 1.0 |
| Bilibili | `bilibili.svg` | Simple Icons "Bilibili" | CC0 1.0 |
| 快手 Kuaishou | `kuaishou.svg` | Simple Icons "Kuaishou" | CC0 1.0 |
| 微博 Weibo | `weibo.svg` | Simple Icons "Sina Weibo" | CC0 1.0 |
| 知乎 Zhihu | `zhihu.svg` | Simple Icons "Zhihu" | CC0 1.0 |
| 西瓜视频 Xigua Video | `xigua.svg` | ByteDance IconPark, Brand category, "xigua" （西瓜视频） | Apache 2.0 |
| YouTube | `youtube.svg` | Simple Icons "YouTube" | CC0 1.0 |
| TikTok | `tiktok.svg` | Simple Icons "TikTok" | CC0 1.0 |
| X | `x.svg` | Simple Icons "X" | CC0 1.0 |
| Instagram | `instagram.svg` | Simple Icons "Instagram" | CC0 1.0 |
| Facebook | `facebook.svg` | Simple Icons "Facebook" | CC0 1.0 |

Simple Icons: https://simpleicons.org — icons released under CC0;
trademarks belong to their respective owners.
IconPark: https://iconpark.oceanengine.com — ByteDance's open-source
icon library, Apache License 2.0
(https://www.apache.org/licenses/LICENSE-2.0). See `NOTICE`.

### Xigua Video

Simple Icons and Wikimedia Commons have no Xigua Video entry. The
previous asset was a hand-drawn approximation. It was replaced with
the official glyph from ByteDance's own IconPark library (Brand
category, author 常留留， tagged 西瓜/视频/字节跳动）, scaled from its
48-unit grid to the 24-unit grid the other assets use and recoloured
to the brand red `#FE0944`. The app tints the glyph at runtime for
dark appearance and accent selection.

## Light/dark visibility audit

Bug found in the field: TikTok and X are pure-black brand marks and
were effectively invisible on the dark background; Douyin has the
same black glyph.

Fix (rendering, in `PlatformAvatar`): every glyph sits on a tile —
white in light appearance, `#2C2C2E` in dark — and the glyph colour
is chosen per appearance. Monochrome marks invert (black on white /
white on `#2C2C2E`); coloured marks keep their hue, darkened a step
on the white tile where needed and lightened on the dark tile.
Douyin keeps its near-black `#17181C` tile with the cyan/red offset
copies behind a white glyph in both appearances. On the accent
selection background there is no tile and the glyph is white.
The Python web UI always renders the glyph on a white rounded tile,
so no variant is needed there.

Measured glyph-on-tile contrast (WCAG relative luminance), all
13 platforms, both appearances — minimum 3.65:1, above the 3.5:1
floor enforced by `app/test/icon_contrast_test.dart`:

| Platform | Light | Dark |
| --- | ---: | ---: |
| Douyin | 17.7:1 | 17.7:1 |
| Xiaohongshu | 3.8:1 | 4.3:1 |
| Shipinhao | 3.8:1 | 5.8:1 |
| Bilibili | 3.7:1 | 4.7:1 |
| Kuaishou | 4.2:1 | 4.9:1 |
| Weibo | 4.6:1 | 4.1:1 |
| Zhihu | 3.7:1 | 3.8:1 |
| Xigua | 3.9:1 | 4.0:1 |
| YouTube | 4.0:1 | 3.9:1 |
| TikTok | 21.0:1 | 13.9:1 |
| X | 21.0:1 | 13.9:1 |
| Instagram | 3.9:1 | 4.0:1 |
| Facebook | 4.8:1 | 4.0:1 |

Contact sheet (all 13 on light and dark, rendered from the shipped
assets with the app's tile/glyph colours):
`~/workspace/one-fish-distributor/icon-audit-sheet.png`.
