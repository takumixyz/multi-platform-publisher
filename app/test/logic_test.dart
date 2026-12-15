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

  group('S-01..S-03 Dart/Python drift fixes', () {
    test('S-01: parsePublishMd recognizes all extended canonical aliases', () {
      final meta = parsePublishMd('''
# 扩展测试标题

合集：测试合集
位置：上海
自主声明：内容为个人观点
播放列表：精选合集
商业内容披露：付费合作
合作者：@alice, bob
@用户：@carol
投票选项：选项A, 选项B
投票时长：1天
长文拆串：是
同步到抖音：是
跨平台发布：是
图片替代文本：alt desc
超话：科技超话
领域：科技
话题活动：春季打卡
转载来源：https://example.com
字幕：zh.srt
允许观众投稿字幕：是
x_char_limit: 500
''');
      expect(meta['collection'], '测试合集');
      expect(meta['location'], '上海');
      expect(meta['declaration'], '内容为个人观点');
      expect(meta['playlist'], '精选合集');
      expect(meta['branded_content'], isTrue);
      expect(meta['collab'], ['alice', 'bob']);
      expect(meta['mentions'], ['carol']);
      expect(meta['poll_options'], ['选项A', '选项B']);
      expect(meta['poll_duration'], '1天');
      expect(meta['thread'], isTrue);
      expect(meta['sync_douyin'], isTrue);
      expect(meta['crosspost'], isTrue);
      expect(meta['alt_text'], 'alt desc');
      expect(meta['super_topic'], '科技超话');
      expect(meta['domain'], '科技');
      expect(meta['topic'], '春季打卡');
      expect(meta['source'], 'https://example.com');
      expect(meta['subtitles'], 'zh.srt');
      expect(meta['audience_subtitles'], isTrue);
      expect(meta['x_char_limit'], 500);
    });

    test('S-02: StepDef.limit enforced in deriveStep for description/body/opt_text', () {
      final ep = buildDemoEpisodes().first;
      final longDesc = parsePublishJson(
        '{"title":"t","description":"${'a' * 1001}"}',
      );
      final dy = derivePlatformResult('douyin', ep, longDesc);
      expect(
        dy.steps.firstWhere((s) => s.step.kind == 'description').status,
        'fail',
      );
      final xhs = derivePlatformResult('xiaohongshu', ep, longDesc);
      expect(
        xhs.steps.firstWhere((s) => s.step.kind == 'body').status,
        'fail',
      );
      final longWeiboTitle = parsePublishJson(
        '{"title":"${'标' * 31}","description":"ok"}',
      );
      final wb = derivePlatformResult('weibo', ep, longWeiboTitle);
      expect(
        wb.steps.firstWhere((s) => s.step.key == 'title').status,
        'fail',
      );
      final longAlt = parsePublishJson(
        '{"description":"ok","alt_text":"${'x' * 1001}"}',
      );
      final xRes = derivePlatformResult('x', ep, longAlt);
      expect(
        xRes.steps.firstWhere((s) => s.step.key == 'alt_text').status,
        'fail',
      );
    });

    test('S-02: YouTube chapters accept markdown bullet lines (- 00:00 ...)', () {
      final ep = buildDemoEpisodes().first;
      final meta = parsePublishJson(
        '{"title":"t","description":"- 00:00 Intro\\n- 00:30 Main\\n- 01:10 Outro"}',
      );
      final yt = derivePlatformResult('youtube', ep, meta);
      final ch = yt.steps.firstWhere((s) => s.step.kind == 'yt_chapters');
      expect(ch.status, 'done');
      expect(ch.note, contains('3'));
    });

    test('S-03: FieldDef.section groups declaration/privacy/save_permission explicitly', () {
      final dyFields = platformById['douyin']!.fields;
      expect(
        dyFields.firstWhere((f) => f.key == 'save_permission').effectiveSection,
        'declaration',
      );
      expect(
        dyFields.firstWhere((f) => f.key == 'declaration').effectiveSection,
        'declaration',
      );
      expect(
        dyFields.firstWhere((f) => f.key == 'title').effectiveSection,
        'copy',
      );
      expect(
        dyFields.firstWhere((f) => f.key == 'cover').effectiveSection,
        'cover',
      );
      expect(
        dyFields.firstWhere((f) => f.key == 'schedule').effectiveSection,
        'schedule',
      );
      final ytPrivacy = platformById['youtube']!.fields.firstWhere(
        (f) => f.key == 'privacy',
      );
      expect(ytPrivacy.effectiveSection, 'declaration');
    });

    test('P1 parity: X weighted len, 6x7 cover, TikTok conflict, Zhihu/Shipinhao min lengths', () {
      // X weighted length: CJK=2, URL=23, Latin=1
      expect(xWeightedLen('hello'), 5);
      expect(xWeightedLen('你好'), 4);
      expect(xWeightedLen('Check https://example.com/a/very/long/path/here!'), 6 + 23 + 1);

      expect(classifyCover('cover-6x7.jpg'), '6x7');
      expect(classifyCover('封面-6:7.png'), '6x7');

      final ep = buildDemoEpisodes().first;
      // TikTok branded_content conflicts with private visibility
      final ttConflict = parsePublishJson(
        '{"description":"hi","branded_content":true,"privacy":"仅自己可见"}',
      );
      expect(
        derivePlatformResult('tiktok', ep, ttConflict)
            .steps
            .firstWhere((s) => s.step.key == 'branded_content')
            .status,
        'fail',
      );
      // Zhihu title < 5 chars fails
      final zhShort = parsePublishJson('{"title":"四字标题"}');
      expect(
        derivePlatformResult('zhihu', ep, zhShort)
            .steps
            .firstWhere((s) => s.step.kind == 'title')
            .status,
        'fail',
      );
      // Shipinhao short_title < 6 chars fails
      final spShort = parsePublishJson('{"short_title":"五个字标题"}');
      expect(
        derivePlatformResult('shipinhao', ep, spShort)
            .steps
            .firstWhere((s) => s.step.kind == 'short_title')
            .status,
        'fail',
      );
      // Legacy branded_content string coerces cleanly
      final legacyOrganic = parsePublishJson('{"branded_content":"自己的品牌"}');
      expect(legacyOrganic['brand_organic'], isTrue);
      expect(legacyOrganic['branded_content'], isFalse);
    });
  });
}
