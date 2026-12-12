import 'dart:ui' show Color;

import 'logic.dart';
import 'models.dart';

/// Example episodes, loaded only from the empty-state link.
List<Episode> buildDemoEpisodes() {
  final ep1Meta = parsePublishJson('''
{
  "category": "生活", "chapters": "智能生成",
  "declarations": {"ai_generated": false, "original": true},
  "description": "从才村码头出发，沿生态廊道骑到喜洲。路线、租车价格和停靠点都在视频里，末尾附花费清单。",
  "platforms": {
    "x": {"description": "周末去大理，沿洱海骑了 40 公里。路线和花费都在视频里。"},
    "xiaohongshu": {"title": "洱海骑行40公里"}
  },
  "privacy": "公开", "save_permission": "允许保存", "schedule": null,
  "short_title": "洱海骑行40公里",
  "tags": ["旅行", "大理", "洱海", "骑行"],
  "title": "周末去大理：沿洱海骑行 40 公里", "type": "自制"
}''');
  final ep2Meta = parsePublishMd('''
# 巷子里的手工面馆，一碗面做了三十年

短标题：手工面馆探店
标签：美食, 探店, 面馆
定时：2027-12-13T20:00:00+00:00
原创：是
AI生成：否

## 简介
藏在老城区巷子里的面馆，面条现擀现切。点了招牌牛肉面和凉拌耳丝，人均 25 元。
''');
  return [
    Episode(
      id: '第01期-洱海骑行',
      name: '第01期-洱海骑行',
      path: '示例数据/第01期-洱海骑行',
      mtime: DateTime(2026, 12, 11, 17, 14),
      videoName: '正片.mp4',
      videoSize: 311418,
      covers: const {
        '4x3': '封面-4x3.jpg',
        '3x4': '封面-3x4.jpg',
        '16x9': '封面-16x9.jpg',
        'any': null,
      },
      coverColors: const {
        '4x3': Color(0xFF33475B),
        '3x4': Color(0xFF49685A),
        '16x9': Color(0xFF5B4A68),
      },
      metaSource: 'publish.json',
      meta: ep1Meta,
    ),
    Episode(
      id: '第02期-手工面馆',
      name: '第02期-手工面馆',
      path: '示例数据/第02期-手工面馆',
      mtime: DateTime(2026, 12, 11, 17, 14),
      videoName: '正片.mp4',
      videoSize: 311418,
      covers: const {
        '4x3': '封面-4x3.jpg',
        '3x4': null,
        '16x9': '封面-16x9.jpg',
        'any': null,
      },
      coverColors: const {'4x3': Color(0xFFA85F38), '16x9': Color(0xFF3B4048)},
      metaSource: 'metadata.md',
      meta: ep2Meta,
    ),
  ];
}
