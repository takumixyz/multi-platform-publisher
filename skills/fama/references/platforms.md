# Platform fields and limits

Generated from `publisher/platforms.py` (2026-12-13). Limits are character
counts for text fields and item counts for chips; blank = unchecked.

| id | name | upload URL |
|---|---|---|
| `douyin` | Douyin | https://creator.douyin.com/creator-micro/content/upload |
| `xiaohongshu` | Xiaohongshu | https://creator.xiaohongshu.com/publish/publish?source=official |
| `shipinhao` | WeChat Channels | https://channels.weixin.qq.com/platform/post/create |
| `bilibili` | Bilibili | https://member.bilibili.com/platform/upload/video/frame |
| `kuaishou` | Kuaishou | https://cp.kuaishou.com/article/publish/video |
| `weibo` | Weibo | https://studio.weibo.com |
| `zhihu` | Zhihu | https://www.zhihu.com/creator |
| `xigua` | Xigua Video | https://studio.ixigua.com |
| `youtube` | YouTube | https://studio.youtube.com |
| `tiktok` | TikTok | https://www.tiktok.com/tiktokstudio/upload |
| `x` | X | https://x.com/compose/post |
| `instagram` | Instagram | https://www.instagram.com |
| `facebook` | Facebook | https://business.facebook.com |

## Douyin (`douyin`)

| field | type | limit |
|---|---|---|
| `title` | text | 55 |
| `description` | textarea | 1000 |
| `tags` | chips | 5 |
| `cover` | cover |  |
| `collection` | text |  |
| `location` | text |  |
| `declaration` | select |  |
| `declarations.ai_generated` | toggle |  |
| `save_permission` | select |  |
| `chapters` | toggle |  |
| `schedule` | datetime |  |

## Xiaohongshu (`xiaohongshu`)

| field | type | limit |
|---|---|---|
| `title` | text | 20 |
| `description` | textarea | 1000 |
| `tags` | chips | 10 |
| `collection` | text |  |
| `location` | text |  |
| `mentions` | chips |  |
| `declaration` | select |  |
| `declarations.original` | toggle |  |
| `cover` | cover |  |
| `schedule` | datetime |  |

## WeChat Channels (`shipinhao`)

| field | type | limit |
|---|---|---|
| `short_title` | text | 16 |
| `description` | textarea |  |
| `tags` | chips |  |
| `cover` | cover |  |
| `collection` | text |  |
| `location` | text |  |
| `linked_article` | text |  |
| `declaration` | select |  |
| `declarations.original` | toggle |  |
| `schedule` | datetime |  |

## Bilibili (`bilibili`)

| field | type | limit |
|---|---|---|
| `title` | text | 80 |
| `type` | select |  |
| `category` | select |  |
| `tags` | chips | 10 |
| `description` | textarea | 2000 |
| `cover` | cover |  |
| `collection` | text |  |
| `topic` | text |  |
| `source` | text |  |
| `subtitles` | text |  |
| `audience_subtitles` | toggle |  |
| `declaration` | select |  |
| `declarations.ai_generated` | toggle |  |
| `schedule` | datetime |  |

## Kuaishou (`kuaishou`)

| field | type | limit |
|---|---|---|
| `title` | text | 50 |
| `tags` | chips | 4 |
| `cover` | cover |  |
| `collection` | text |  |
| `location` | text |  |
| `declaration` | select |  |
| `declarations.original` | toggle |  |
| `schedule` | datetime |  |

## Weibo (`weibo`)

| field | type | limit |
|---|---|---|
| `title` | text | 30 |
| `description` | textarea | 2000 |
| `tags` | chips |  |
| `cover` | cover |  |
| `super_topic` | text |  |
| `collection` | text |  |
| `location` | text |  |
| `poll_options` | chips | 8 |
| `declaration` | select |  |
| `declarations.original` | toggle |  |
| `schedule` | datetime |  |

## Zhihu (`zhihu`)

| field | type | limit |
|---|---|---|
| `title` | text | 50 |
| `description` | textarea | 300 |
| `tags` | chips |  |
| `cover` | cover |  |
| `domain` | text |  |
| `originality` | select |  |
| `declaration` | select |  |

## Xigua Video (`xigua`)

| field | type | limit |
|---|---|---|
| `title` | text | 30 |
| `description` | textarea |  |
| `category` | select |  |
| `tags` | chips | 5 |
| `cover` | cover |  |
| `collection` | text |  |
| `declarations.original` | toggle |  |
| `sync_douyin` | toggle |  |
| `schedule` | datetime |  |

## YouTube (`youtube`)

| field | type | limit |
|---|---|---|
| `title` | text | 100 |
| `description` | textarea | 5000 |
| `tags` | chips |  |
| `cover` | cover |  |
| `playlist` | text |  |
| `yt_category` | select |  |
| `made_for_kids` | select |  |
| `license` | select |  |
| `subtitles` | text |  |
| `privacy` | select |  |
| `schedule` | datetime |  |

## TikTok (`tiktok`)

| field | type | limit |
|---|---|---|
| `description` | textarea | 2200 |
| `tags` | chips | 5 |
| `cover` | cover |  |
| `playlist` | text |  |
| `allow_comments` | select |  |
| `allow_duet` | select |  |
| `allow_stitch` | select |  |
| `branded_content` | select |  |
| `ai_label` | toggle |  |
| `privacy` | select |  |
| `schedule` | datetime |  |

## X (`x`)

| field | type | limit |
|---|---|---|
| `description` | textarea | 280 |
| `alt_text` | textarea | 1000 |
| `poll_options` | chips | 4 |
| `poll_duration` | select |  |
| `thread` | toggle |  |
| `schedule` | datetime |  |

## Instagram (`instagram`)

| field | type | limit |
|---|---|---|
| `description` | textarea | 2200 |
| `tags` | chips | 5 |
| `cover` | cover |  |
| `collab` | chips | 3 |
| `location` | text |  |
| `mentions` | chips | 20 |
| `ai_label` | toggle |  |

## Facebook (`facebook`)

| field | type | limit |
|---|---|---|
| `title` | text |  |
| `description` | textarea |  |
| `tags` | chips | 5 |
| `cover` | cover |  |
| `playlist` | text |  |
| `subtitles` | text |  |
| `crosspost` | toggle |  |
| `schedule` | datetime |  |

