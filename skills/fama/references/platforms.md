# Platform fields and limits

Generated from publisher/platforms.py (2026-12-15). Limits are character
counts for text fields and item counts for chips; blank = unchecked.
All optional fields default unset/off (keeping platform defaults); AI
disclosures are strictly opt-in.

| id | name | upload URL | title / body cap | covers | media preflight |
|---|---|---|---|---|---|
| douyin | Douyin | https://creator.douyin.com/creator-micro/content/upload | title <= 55 | 4:3, 3:4 (flexible) | <= 8 GB, <= 60 min |
| xiaohongshu | Xiaohongshu | https://creator.xiaohongshu.com/publish/publish?from=menu&target=video | title <= 20 | 3:4 | <= 10 GB, <= 15 min |
| shipinhao | WeChat Channels | https://channels.weixin.qq.com/platform/post/create | title <= 16 | 6:7, 16:9 (flexible) | <= 2 GB, <= 60 min |
| bilibili | Bilibili | https://member.bilibili.com/platform/upload/video/frame | title <= 80 | 16:9, 4:3 | <= 16 GB, <= 600 min, filename <= 80 |
| kuaishou | Kuaishou | https://cp.kuaishou.com/article/publish/video | title <= 2000 | 3:4 (flexible) | <= 8 GB, <= 30 min |
| weibo | Weibo | https://creator.weibo.com | body <= 2000 | 16:9 (flexible) | <= 2 GB |
| zhihu | Zhihu | https://www.zhihu.com/zvideo/upload | title <= 50 | 16:9 (flexible) | <= 20 GB, <= 240 min |
| xigua | Xigua Video | https://studio.ixigua.com | title <= 30 | 16:9 | <= 10 GB |
| youtube | YouTube | https://studio.youtube.com | title <= 100 | 16:9 | <= 256 GB, <= 720 min |
| tiktok | TikTok | https://www.tiktok.com/tiktokstudio/upload | body <= 2200 | 3:4 (flexible) | <= 4 GB, <= 60 min |
| x | X | https://x.com/compose/post | body <= 280 | - | <= 16 GB, <= 240 min, no HEVC/H265 |
| instagram | Instagram | https://www.instagram.com | body <= 2200 | 3:4 (flexible) | <= 4 GB, <= 3 min |
| facebook | Facebook | https://business.facebook.com | title <= 255, body <= 2200 | 3:4 (flexible) | <= 4 GB |

## Douyin (douyin)

| field | type | section | limit |
|---|---|---|---|
| title | text | copy | 55 |
| description | textarea | copy | 1000 |
| tags | chips | copy | 5 |
| cover | cover | cover |  |
| collection | text | copy |  |
| location | text | copy |  |
| collab | chips | copy | 5 |
| mentions | chips | copy |  |
| privacy | select | declaration |  |
| declaration | select | declaration |  |
| declarations.ai_generated | toggle | declaration |  |
| save_permission | select | declaration |  |
| chapters | toggle | declaration |  |
| sync_toutiao | toggle | declaration |  |
| sync_xigua | toggle | declaration |  |
| schedule | datetime | schedule |  |

## Xiaohongshu (xiaohongshu)

| field | type | section | limit |
|---|---|---|---|
| title | text | copy | 20 |
| description | textarea | copy | 1000 |
| tags | chips | copy | 10 |
| collection | text | copy |  |
| location | text | copy |  |
| mentions | chips | copy |  |
| collab | chips | copy |  |
| privacy | select | declaration |  |
| save_permission | select | declaration |  |
| declaration | select | declaration |  |
| declarations.ai_generated | toggle | declaration |  |
| declarations.original | toggle | declaration |  |
| cover | cover | cover |  |
| schedule | datetime | schedule |  |

## WeChat Channels (shipinhao)

| field | type | section | limit |
|---|---|---|---|
| short_title | text | copy | 16 |
| description | textarea | copy | 1000 |
| tags | chips | copy |  |
| cover | cover | cover |  |
| collection | text | copy |  |
| location | text | copy |  |
| linked_article | text | copy |  |
| privacy | select | declaration |  |
| allow_comments | toggle | declaration |  |
| allow_danmaku | toggle | declaration |  |
| save_permission | select | declaration |  |
| declaration | select | declaration |  |
| declarations.ai_generated | toggle | declaration |  |
| declarations.original | toggle | declaration |  |
| schedule | datetime | schedule |  |

## Bilibili (bilibili)

| field | type | section | limit |
|---|---|---|---|
| title | text | copy | 80 |
| type | select | copy |  |
| category | select | copy |  |
| sub_category | text | copy |  |
| tags | chips | copy | 10 |
| description | textarea | copy | 2000 |
| dynamic | textarea | copy | 233 |
| cover | cover | cover |  |
| collection | text | copy |  |
| topic | text | copy |  |
| source | text | copy |  |
| subtitles | text | copy |  |
| audience_subtitles | toggle | declaration |  |
| privacy | select | declaration |  |
| no_reprint | toggle | declaration |  |
| commercial | toggle | declaration |  |
| allow_comments | toggle | declaration |  |
| allow_danmaku | toggle | declaration |  |
| declaration | select | declaration |  |
| content_declarations | chips | declaration | 6 |
| declarations.ai_generated | toggle | declaration |  |
| schedule | datetime | schedule |  |

## Kuaishou (kuaishou)

| field | type | section | limit |
|---|---|---|---|
| title | text | copy | 2000 |
| description | textarea | copy | 2000 |
| tags | chips | copy | 4 |
| cover | cover | cover |  |
| domain | text | copy |  |
| collection | text | copy |  |
| location | text | copy |  |
| collab | chips | copy |  |
| privacy | select | declaration |  |
| allow_comments | toggle | declaration |  |
| save_permission | select | declaration |  |
| declaration | select | declaration |  |
| declarations.ai_generated | toggle | declaration |  |
| declarations.original | toggle | declaration |  |
| schedule | datetime | schedule |  |

## Weibo (weibo)

| field | type | section | limit |
|---|---|---|---|
| title | text | copy | 30 |
| description | textarea | copy | 2000 |
| tags | chips | copy |  |
| cover | cover | cover |  |
| channel | text | copy |  |
| super_topic | text | copy |  |
| collection | text | copy |  |
| location | text | copy |  |
| poll_options | chips | copy | 8 |
| privacy | select | declaration |  |
| allow_comments | toggle | declaration |  |
| allow_repost | toggle | declaration |  |
| declaration | select | declaration |  |
| declarations.ai_generated | toggle | declaration |  |
| declarations.original | toggle | declaration |  |
| schedule | datetime | schedule |  |

## Zhihu (zhihu)

| field | type | section | limit |
|---|---|---|---|
| title | text | copy | 50 |
| description | textarea | copy | 300 |
| tags | chips | copy |  |
| cover | cover | cover |  |
| domain | text | copy |  |
| bind_question | text | copy |  |
| source | text | copy |  |
| originality | select | declaration |  |
| privacy | select | declaration |  |
| commercial | toggle | declaration |  |
| allow_comments | toggle | declaration |  |
| save_permission | select | declaration |  |
| declaration | select | declaration |  |
| declarations.ai_generated | toggle | declaration |  |

## Xigua Video (xigua)

> Note: Merged into Douyin Creator Center; open, then tap “Publish video”

| field | type | section | limit |
|---|---|---|---|
| title | text | copy | 30 |
| description | textarea | copy |  |
| category | select | copy |  |
| tags | chips | copy | 5 |
| cover | cover | cover |  |
| collection | text | copy |  |
| douyin_title | text | copy | 30 |
| privacy | select | declaration |  |
| content_declarations | chips | declaration | 3 |
| declarations.ai_generated | toggle | declaration |  |
| declarations.original | toggle | declaration |  |
| sync_douyin | toggle | declaration |  |
| sync_toutiao | toggle | declaration |  |
| commercial | toggle | declaration |  |
| schedule | datetime | schedule |  |

## YouTube (youtube)

> Note: Create → Upload video

| field | type | section | limit |
|---|---|---|---|
| title | text | copy | 100 |
| description | textarea | copy | 5000 |
| tags | chips | copy |  |
| cover | cover | cover |  |
| playlist | text | copy |  |
| yt_category | select | copy |  |
| language | text | copy |  |
| subtitles | text | copy |  |
| made_for_kids | select | declaration |  |
| age_restricted | toggle | declaration |  |
| altered_content | toggle | declaration |  |
| paid_promotion | toggle | declaration |  |
| auto_chapters | toggle | declaration |  |
| allow_remix | select | declaration |  |
| comments_mode | select | declaration |  |
| license | select | declaration |  |
| privacy | select | declaration |  |
| premiere | toggle | declaration |  |
| schedule | datetime | schedule |  |

## TikTok (tiktok)

| field | type | section | limit |
|---|---|---|---|
| description | textarea | copy | 2200 |
| tags | chips | copy | 5 |
| cover | cover | cover |  |
| playlist | text | copy |  |
| location | text | copy |  |
| allow_comments | toggle | declaration |  |
| allow_duet | toggle | declaration |  |
| allow_stitch | toggle | declaration |  |
| brand_organic | toggle | declaration |  |
| branded_content | toggle | declaration |  |
| ai_label | toggle | declaration |  |
| copyright_check | toggle | declaration |  |
| auto_captions | toggle | declaration |  |
| privacy | select | declaration |  |
| schedule | datetime | schedule |  |

## X (x)

> Note: Use studio.x.com for long videos and custom thumbnails

| field | type | section | limit |
|---|---|---|---|
| description | textarea | copy | 280 |
| alt_text | textarea | copy | 1000 |
| poll_options | chips | copy | 4 |
| poll_duration | select | copy |  |
| community | text | copy |  |
| video_title | text | copy |  |
| subtitles | text | copy |  |
| reply_setting | select | declaration |  |
| sensitive_media | toggle | declaration |  |
| thread | toggle | declaration |  |
| schedule | datetime | schedule |  |

## Instagram (instagram)

> Note: Create → Post/Reel (use business.facebook.com for desktop scheduling)

| field | type | section | limit |
|---|---|---|---|
| description | textarea | copy | 2200 |
| tags | chips | copy | 5 |
| cover | cover | cover |  |
| collab | chips | copy | 5 |
| location | text | copy |  |
| mentions | chips | copy | 20 |
| alt_text | textarea | copy | 1000 |
| trial_reel | toggle | declaration |  |
| hide_likes | toggle | declaration |  |
| turn_off_comments | toggle | declaration |  |
| paid_partnership | toggle | declaration |  |
| crosspost | toggle | declaration |  |
| allow_remix | select | declaration |  |
| share_to_feed | toggle | declaration |  |
| ai_label | toggle | declaration |  |
| schedule | datetime | schedule |  |

## Facebook (facebook)

> Note: Content → Create Reel/post (videos unified as Reels; supports Save as Draft)

| field | type | section | limit |
|---|---|---|---|
| title | text | copy | 255 |
| description | textarea | copy | 2200 |
| tags | chips | copy | 5 |
| cover | cover | cover |  |
| playlist | text | copy |  |
| subtitles | text | copy |  |
| collab | chips | copy |  |
| restricted_audience | select | declaration |  |
| branded_content | toggle | declaration |  |
| ai_label | toggle | declaration |  |
| auto_captions | toggle | declaration |  |
| allow_remix | select | declaration |  |
| crosspost | toggle | declaration |  |
| schedule | datetime | schedule |  |
