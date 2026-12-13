# Episode folder + publish.json schema

## Folder convention

- Workspace root = folder of episode subfolders; loose video/metadata files
  in the root itself count as one episode (id `.`).
- Main video = largest `.mp4/.mov/.mkv/.webm` in the episode folder.
- Covers: `cover-4x3.jpg`, `cover-3x4.jpg`, `cover-16x9.jpg`
  (`.jpeg/.png/.webp` ok; legacy `封面-4x3.jpg` etc. still read;
  bare `cover.jpg` counts for any ratio).
- Metadata: `publish.json` preferred; `metadata.md` (or legacy
  `发布素材.md`) with `标题：…` / `title: …` lines and per-platform
  sections (`## 抖音`, `## YouTube`, …) also works.
- `links.json` is written by Fama (`links` command) after publishing;
  its presence triggers a duplicate-publish warning in `validate`.

## publish.json

```json
{
  "title": "周末去大理：沿洱海骑行 40 公里",
  "short_title": "洱海骑行40公里",
  "description": "从才村码头出发……",
  "tags": ["旅行", "大理", "洱海"],
  "schedule": null,
  "declarations": { "ai_generated": false, "original": true },
  "category": "生活",
  "platforms": {
    "xiaohongshu": { "title": "洱海骑行40公里" },
    "x": { "description": "周末去大理，沿洱海骑了 40 公里。" }
  }
}
```

### Shared keys

| key | type | notes |
|---|---|---|
| `title` | string | per-platform limits in platforms.md |
| `short_title` | string | 视频号 ≤16 |
| `description` | string | body/caption |
| `tags` | string[] | without `#`; deduped |
| `schedule` | ISO-8601 string \| null | e.g. `2026-12-13T20:00:00+08:00`; must be future |
| `declarations.ai_generated` | bool | **optional, user decides; default false** |
| `declarations.original` | bool | original-content declaration |
| `category` / `type` | string | Bilibili/Xigua category; type 自制/转载 |
| `x_char_limit` | int | X body limit, default 280 (Premium higher) |

### Optional per-platform keys

Strings: `collection`, `location`, `declaration`, `linked_article`,
`topic`, `source`, `subtitles`, `super_topic`, `domain`, `originality`,
`playlist`, `yt_category`, `made_for_kids`, `license`, `allow_comments`,
`allow_duet`, `allow_stitch`, `branded_content`, `alt_text`,
`poll_duration`, `save_permission`, `chapters`, `privacy`.
Lists: `mentions`, `collab` (usernames without `@`), `poll_options`.
Bools: `audience_subtitles`, `sync_douyin`, `ai_label`, `crosspost`,
`thread`.

Any of these may appear at top level (shared) or under
`platforms.<platform-id>` (override wins). Unknown keys are ignored.
Which platform uses which field: see platforms.md.

### Declaration values

`declaration` is the shared content-label select used by
抖音/小红书/视频号/B站/快手/微博/知乎 (six label types per 2026-05
regulation; exact option strings come from `fama.py platforms`).
Leave it unset unless the user chooses a label — unset is valid and
never blocks readiness.
