import 'package:flutter_test/flutter_test.dart';
import 'package:multi_platform_publisher/src/demo_data.dart';
import 'package:multi_platform_publisher/src/logic.dart';
import 'package:multi_platform_publisher/src/models.dart';
import 'package:multi_platform_publisher/src/store.dart';

void main() {
  group('metadata parsing', () {
    test('publish.json normalize + platform override resolve', () {
      final meta = parsePublishJson(
        '{"title":"通用标题","tags":["a","#b","a"],'
        '"platforms":{"xiaohongshu":{"title":"小红书标题"}}}',
      );
      expect(meta['tags'], ['a', 'b']);
      expect(resolveForPlatform(meta, 'xiaohongshu')['title'], '小红书标题');
      expect(resolveForPlatform(meta, 'douyin')['title'], '通用标题');
    });

    test('发布素材.md parse with sections', () {
      final meta = parsePublishMd(
        '# 我的标题\n\n标签：x, y\n原创：是\n\n'
        '## 简介\n正文内容\n\n## B站\n分区：科技\n',
      );
      expect(meta['title'], '我的标题');
      expect(meta['description'], '正文内容');
      expect((meta['declarations'] as Map)['original'], true);
      expect(resolveForPlatform(meta, 'bilibili')['category'], '科技');
    });
  });

  group('first run', () {
    test('starts empty, example not loaded', () {
      final store = AppStore();
      expect(store.episodes, isEmpty);
      expect(store.exampleLoaded, isFalse);
      expect(store.episode, isNull);
    });
  });

  group('derive', () {
    test('example ep1 all default platforms ready / 待发布', () {
      final ep = buildDemoEpisodes().first;
      for (final id in [
        'douyin',
        'xiaohongshu',
        'shipinhao',
        'bilibili',
        'youtube',
      ]) {
        final r = derivePlatformResult(id, ep, ep.meta);
        expect(r.statusKey, 'Pending', reason: id);
      }
      final bili = derivePlatformResult('bilibili', ep, ep.meta);
      final sched = bili.steps.firstWhere((s) => s.step.kind == 'schedule');
      expect(sched.status, 'skip');
      expect(sched.note, 'Not scheduled');
    });

    test('example ep2 missing 3x4 cover fails xiaohongshu cover step', () {
      final ep = buildDemoEpisodes()[1];
      final r = derivePlatformResult('xiaohongshu', ep, ep.meta);
      final cover = r.steps.firstWhere((s) => s.step.kind == 'cover');
      expect(cover.status, 'fail');
      expect(cover.note, contains('cover-3x4.jpg'));
      final douyin = derivePlatformResult('douyin', ep, ep.meta);
      final dcover = douyin.steps.firstWhere((s) => s.step.kind == 'cover');
      expect(dcover.status, 'done'); // partial: has 4x3
      expect(dcover.note, contains('missing 3:4'));
    });

    test('over-limit title fails, category skip keeps recommendation', () {
      final ep = buildDemoEpisodes()[1];
      final meta = Map<String, dynamic>.from(ep.meta)
        ..['title'] = '这是一个明显超过小红书二十个字上限的标题啊啊啊';
      final r = derivePlatformResult('xiaohongshu', ep, meta);
      expect(r.steps.firstWhere((s) => s.step.kind == 'title').status, 'fail');
      final bili = derivePlatformResult('bilibili', ep, ep.meta);
      final cat = bili.steps.firstWhere((s) => s.step.kind == 'category');
      expect(cat.status, 'skip');
      expect(cat.note, contains('keeping platform recommendation'));
    });

    test('readiness preview + customized flag', () {
      final ep = buildDemoEpisodes().first;
      final readiness = platformReadiness(ep, ep.meta);
      expect(readiness['xiaohongshu']!.preview, '洱海骑行40公里');
      expect(readiness['xiaohongshu']!.customized, true);
      expect(readiness['douyin']!.ready, true);
    });

    test('parsePublishMd source name', () {
      // metadata.md is primary; the legacy filename is still accepted.
      expect(parsePublishMd('# t\n')['_meta_source'], 'metadata.md');
      expect(parsePublishMd('# t\n', '发布素材.md')['_meta_source'], '发布素材.md');
    });

    test('classifyCover', () {
      expect(classifyCover('cover-4x3.jpg'), '4x3');
      expect(classifyCover('封面-4x3.jpg'), '4x3');
      expect(classifyCover('cover_16x9.png'), '16x9');
      expect(classifyCover('封面.jpg'), 'any');
      expect(classifyCover('正片.mp4'), null);
    });

    test('13 platforms registered with fields', () {
      expect(platforms.length, 13);
      for (final p in platforms) {
        expect(p.fields, isNotEmpty, reason: p.id);
        expect(p.steps, isNotEmpty, reason: p.id);
      }
    });
  });
}
