import 'dart:convert';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:multi_platform_publisher/src/demo_data.dart';
import 'package:multi_platform_publisher/src/fs_io.dart';
import 'package:multi_platform_publisher/src/logic.dart';
import 'package:multi_platform_publisher/src/models.dart';
import 'package:multi_platform_publisher/src/store.dart';

void main() {
  group('copy text', () {
    test('exact composition with override', () {
      final meta = parsePublishJson(
        '{"title":"通用","short_title":"短","description":"简介",'
        '"tags":["旅行","大理"],'
        '"platforms":{"xiaohongshu":{"title":"小红书题","tags":["洱海"]}}}',
      );
      expect(
        copyTextFor(meta, 'douyin'),
        'Title：通用\nShort title：短\nDescription：简介\nTopics：#旅行 #大理',
      );
      expect(
        copyTextFor(meta, 'xiaohongshu'),
        'Title：小红书题\nShort title：短\nDescription：简介\nTopics：#洱海',
      );
      expect(copyTextFor(emptyMeta(), 'douyin'), '');
    });
  });

  group('upload urls', () {
    test('13 platforms, https, match README entrances', () {
      const expected = {
        'douyin': 'https://creator.douyin.com/creator-micro/content/upload',
        'xiaohongshu':
            'https://creator.xiaohongshu.com/publish/publish?from=menu&target=video',
        'shipinhao': 'https://channels.weixin.qq.com/platform/post/create',
        'bilibili': 'https://member.bilibili.com/platform/upload/video/frame',
        'kuaishou': 'https://cp.kuaishou.com/article/publish/video',
        'weibo': 'https://creator.weibo.com',
        'zhihu': 'https://www.zhihu.com/zvideo/upload',
        'xigua': 'https://studio.ixigua.com',
        'youtube': 'https://studio.youtube.com',
        'tiktok': 'https://www.tiktok.com/tiktokstudio/upload',
        'x': 'https://x.com/compose/post',
        'instagram': 'https://www.instagram.com',
        'facebook': 'https://business.facebook.com',
      };
      expect(platforms.length, 13);
      for (final p in platforms) {
        expect(p.uploadUrl, expected[p.id], reason: p.id);
        expect(p.uploadUrl.startsWith('https://'), isTrue);
      }
    });
  });

  group('readiness reasons', () {
    test('missing video / over limit / expired schedule named', () {
      final ep = buildDemoEpisodes().first;
      final noVideo = Episode(
        id: ep.id,
        name: ep.name,
        path: ep.path,
        mtime: ep.mtime,
        covers: ep.covers,
        meta: ep.meta,
      );
      expect(
        platformReadiness(noVideo, ep.meta)['douyin']!.issues.first.note,
        'No video file',
      );
      final meta = Map<String, dynamic>.from(ep.meta)
        ..['schedule'] = '2020-01-01T20:00:00+08:00';
      final r = derivePlatformResult('douyin', ep, meta);
      final sched = r.steps.firstWhere((s) => s.step.kind == 'schedule');
      expect(sched.status, 'fail');
      expect(sched.note, contains('has passed'));
      final bad = Map<String, dynamic>.from(ep.meta)..['schedule'] = '明天';
      expect(
        derivePlatformResult(
          'douyin',
          ep,
          bad,
        ).steps.firstWhere((s) => s.step.kind == 'schedule').note,
        contains('Invalid schedule format'),
      );
    });
  });

  group('store drafts', () {
    test('unsaved draft drives readiness + effective meta', () {
      final store = AppStore();
      final ep = buildDemoEpisodes().first;
      store.episodes = [ep];
      store.selectedEpisodeId = ep.id;
      expect(store.readiness['xiaohongshu']!.ready, isTrue);
      store.setDraftValue('xiaohongshu', 'title', '这是一个明显超过小红书二十个字上限的标题啊啊啊');
      expect(store.isDirty('xiaohongshu'), isTrue);
      expect(store.readiness['xiaohongshu']!.ready, isFalse);
      expect(
        copyTextFor(store.effectiveMeta(), 'xiaohongshu'),
        contains('超过小红书'),
      );
      final epoch = store.draftEpoch;
      store.discardDraft('xiaohongshu');
      expect(store.draftEpoch, greaterThan(epoch));
      expect(store.readiness['xiaohongshu']!.ready, isTrue);
    });

    test('select all / clear / toggle', () {
      final store = AppStore();
      store.selectAll(true);
      expect(store.included.length, 13);
      store.selectAll(false);
      expect(store.included, isEmpty);
      store.toggleIncluded('douyin');
      expect(store.included, {'douyin'});
      store.toggleIncluded('douyin');
      expect(store.included, isEmpty);
    });
  });

  group('desktop fs round-trip (real temp folder)', () {
    late Directory tmp;
    late IoBridge fs;
    setUp(() async {
      tmp = await Directory.systemTemp.createTemp(
        'multi_platform_publisher_audit_',
      );
      fs = IoBridge();
      final ep1 = Directory('${tmp.path}/第01期-测试')..createSync();
      File('${ep1.path}/正片.mp4').writeAsBytesSync([0, 1, 2, 3]);
      File('${ep1.path}/封面-4x3.jpg').writeAsBytesSync([255, 216, 255]);
      File('${ep1.path}/封面-3x4.jpg').writeAsBytesSync([255, 216, 255]);
      File('${ep1.path}/publish.json').writeAsStringSync(
        jsonEncode({
          'title': '原标题',
          'tags': ['a'],
        }),
      );
      final ep2 = Directory('${tmp.path}/第02期-md')..createSync();
      File('${ep2.path}/v.mov').writeAsBytesSync([0]);
      File('${ep2.path}/发布素材.md').writeAsStringSync('# MD标题\n\n标签：x\n');
    });
    tearDown(() => tmp.deleteSync(recursive: true));

    test('scan finds episodes, covers, both metadata formats', () async {
      final eps = await fs.scan(tmp.path);
      expect(eps.length, 2);
      final e1 = eps.firstWhere((e) => e.name.contains('第01期'));
      expect(e1.videoName, '正片.mp4');
      expect(e1.covers['4x3'], isNotNull);
      expect(e1.covers['16x9'], isNull);
      expect(e1.coverBytes['4x3'], isNotEmpty);
      expect(e1.title, '原标题');
      final e2 = eps.firstWhere((e) => e.name.contains('第02期'));
      expect(e2.title, 'MD标题');
      expect(e2.metaSource, '发布素材.md');
    });

    test('override save round-trips through publish.json', () async {
      final eps = await fs.scan(tmp.path);
      final e1 = eps.firstWhere((e) => e.name.contains('第01期'));
      await fs.saveOverride(e1, 'bilibili', {
        'title': 'B站标题',
        'category': '科技',
        'tags': ['x', '#y'],
        'declarations.ai_generated': true,
        'schedule': '2027-01-01T20:00:00+08:00',
      });
      final raw =
          jsonDecode(File('${e1.path}/publish.json').readAsStringSync()) as Map;
      expect(raw['title'], '原标题'); // generic fields untouched
      final ov = (raw['platforms'] as Map)['bilibili'] as Map;
      expect(ov['title'], 'B站标题');
      expect(ov['tags'], ['x', 'y']);
      expect((ov['declarations'] as Map)['ai_generated'], true);
      // rescan sees it
      final again = await fs.scan(tmp.path);
      final e1b = again.firstWhere((e) => e.name.contains('第01期'));
      expect(resolveForPlatform(e1b.meta, 'bilibili')['title'], 'B站标题');
    });

    test('links round-trip', () async {
      final eps = await fs.scan(tmp.path);
      final e1 = eps.first;
      await fs.saveLinks(e1, {'douyin': 'https://example.com/v/1'});
      final onDisk =
          jsonDecode(File('${e1.path}/links.json').readAsStringSync()) as Map;
      expect((onDisk['douyin'] as Map)['url'], 'https://example.com/v/1');
      final fresh = IoBridge();
      expect(await fresh.loadLinks(e1), {'douyin': 'https://example.com/v/1'});
    });

    test(
      'bad publish.json: scan surfaces error, save refuses overwrite',
      () async {
        final eps = await fs.scan(tmp.path);
        final e1 = eps.firstWhere((e) => e.name.contains('第01期'));
        File('${e1.path}/publish.json').writeAsStringSync('{broken');
        final eps2 = await fs.scan(tmp.path);
        final bad = eps2.firstWhere((e) => e.name.contains('第01期'));
        expect(bad.meta['error'], contains('err.publishParse'));
        await expectLater(
          fs.saveOverride(bad, 'douyin', {'title': 'x'}),
          throwsA(contains('err.publishParseNoOverwrite')),
        );
        expect(File('${e1.path}/publish.json').readAsStringSync(), '{broken');
      },
    );

    test('nonexistent root throws plain error', () async {
      await expectLater(
        fs.scan('${tmp.path}/不存在'),
        throwsA(contains('err.rootMissing')),
      );
    });

    test('settings persist round-trip', () async {
      await fs.writeSetting('audit_probe', 'v1');
      expect(await IoBridge().readSetting('audit_probe'), 'v1');
    });
  });
}
