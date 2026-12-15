import 'package:flutter_test/flutter_test.dart';
import 'package:multi_platform_publisher/src/demo_data.dart';
import 'package:multi_platform_publisher/src/l10n.dart';
import 'package:multi_platform_publisher/src/logic.dart';
import 'package:multi_platform_publisher/src/models.dart';
import 'package:multi_platform_publisher/src/store.dart';

FieldDef fieldOf(String pid, String key) =>
    platformById[pid]!.fields.firstWhere((f) => f.key == key);

StepResult stepOf(String pid, Meta meta, String key) {
  final ep = buildDemoEpisodes().first;
  return derivePlatformResult(
    pid,
    ep,
    meta,
  ).steps.firstWhere((s) => s.step.key == key);
}

void main() {
  group('platform fields', () {
    test('AI disclosure unset is optional and never blocks', () {
      final meta = emptyMeta()
        ..['title'] = 'Title'
        ..['description'] = 'Body';
      for (final pid in platformById.keys) {
        final result = derivePlatformResult(
          pid,
          buildDemoEpisodes().first,
          meta,
        );
        for (final s in result.steps) {
          if (['decl_ai', 'declaration', 'ai_label'].contains(s.step.key)) {
            expect(s.status, 'skip', reason: '$pid ${s.step.key}');
          }
        }
      }
    });

    test('every platform has its new fields', () {
      const expected = <String, List<String>>{
        'douyin': ['collection', 'location', 'declaration'],
        'xiaohongshu': ['collection', 'location', 'mentions', 'declaration'],
        'shipinhao': [
          'collection',
          'location',
          'linked_article',
          'declaration',
        ],
        'bilibili': [
          'collection',
          'topic',
          'source',
          'subtitles',
          'audience_subtitles',
          'declaration',
        ],
        'kuaishou': ['collection', 'location', 'declaration'],
        'weibo': [
          'title',
          'super_topic',
          'collection',
          'location',
          'poll_options',
          'declaration',
          'declarations.original',
        ],
        'zhihu': ['domain', 'originality', 'declaration'],
        'xigua': ['collection', 'declarations.original', 'sync_douyin'],
        'youtube': [
          'playlist',
          'yt_category',
          'made_for_kids',
          'license',
          'subtitles',
        ],
        'tiktok': [
          'playlist',
          'allow_comments',
          'allow_duet',
          'allow_stitch',
          'branded_content',
          'ai_label',
        ],
        'x': ['alt_text', 'poll_options', 'poll_duration', 'thread'],
        'instagram': ['collab', 'location', 'mentions', 'ai_label'],
        'facebook': ['tags', 'playlist', 'subtitles', 'crosspost'],
      };
      for (final e in expected.entries) {
        final keys = platformById[e.key]!.fields.map((f) => f.key).toSet();
        expect(keys, containsAll(e.value), reason: e.key);
      }
    });

    test('limits and maxItems', () {
      expect(fieldOf('douyin', 'description').limit, 1000);
      expect(fieldOf('douyin', 'tags').maxItems, 5);
      expect(fieldOf('xiaohongshu', 'description').limit, 1000);
      expect(fieldOf('xiaohongshu', 'tags').maxItems, 10);
      expect(fieldOf('bilibili', 'description').limit, 2000);
      expect(fieldOf('kuaishou', 'tags').maxItems, 4);
      expect(fieldOf('weibo', 'title').limit, 30);
      expect(fieldOf('weibo', 'poll_options').maxItems, 8);
      expect(fieldOf('zhihu', 'description').limit, 300);
      expect(fieldOf('xigua', 'tags').maxItems, 5);
      expect(fieldOf('youtube', 'description').limit, 5000);
      expect(fieldOf('tiktok', 'tags').maxItems, 5);
      expect(fieldOf('x', 'alt_text').limit, 1000);
      expect(fieldOf('x', 'poll_options').maxItems, 4);
      expect(fieldOf('instagram', 'tags').maxItems, 5);
      expect(fieldOf('instagram', 'collab').maxItems, 5);
      expect(fieldOf('instagram', 'mentions').maxItems, 20);
      expect(fieldOf('facebook', 'tags').maxItems, 5);
    });

    test('select options', () {
      final decl = fieldOf('douyin', 'declaration').options;
      expect(decl.map((o) => o.$1), [
        '',
        '含有虚构演绎内容',
        '含有AI生成内容',
        '含有营销信息',
        '内容为转载',
        '内容为个人观点',
        '无需标注',
      ]);
      final yt = fieldOf('youtube', 'yt_category').options;
      expect(yt.length, 16); // keep-default + 15 categories
      expect(yt[1], ('Film & Animation', 'ytcat.Film & Animation'));
      expect(
        fieldOf('youtube', 'license').options.map((o) => o.$1),
        containsAll(['标准 YouTube 许可', 'Creative Commons (CC BY)']),
      );
      expect(fieldOf('zhihu', 'originality').options.map((o) => o.$1), [
        '',
        '原创',
        '转载',
      ]);
      expect(fieldOf('x', 'poll_duration').options.map((o) => o.$1), [
        '',
        '5分钟',
        '1小时',
        '6小时',
        '1天',
        '3天',
        '7天',
      ]);
    });

    test('every field/step/option label key exists in English table', () {
      final en = S.tables['en']!;
      for (final p in platforms) {
        for (final f in p.fields) {
          expect(en, contains(f.labelKey), reason: '${p.id} ${f.key}');
          if (f.helpKey.isNotEmpty) {
            expect(en, contains(f.helpKey), reason: '${p.id} ${f.key} help');
          }
          for (final o in f.options) {
            expect(en, contains(o.$2), reason: '${p.id} ${f.key} ${o.$1}');
          }
        }
        for (final s in p.steps) {
          expect(en, contains(s.labelKey), reason: '${p.id} step ${s.key}');
        }
      }
    });
  });

  group('metadata', () {
    test('emptyMeta defaults for new keys', () {
      final meta = emptyMeta('publish.json');
      for (final k in stringMetaKeys) {
        expect(meta[k], '', reason: k);
      }
      for (final k in listMetaKeys) {
        expect(meta[k], isEmpty, reason: k);
      }
      for (final k in boolMetaKeys) {
        expect(meta[k], isFalse, reason: k);
      }
      expect(meta['_meta_source'], 'publish.json');
    });

    test('normalize + resolve round-trip preserves new keys', () {
      final meta = parsePublishJson(
        '{"title":"t","collection":"合集A","location":"大理",'
        '"declaration":"含有AI生成内容","source":"原作者",'
        '"mentions":["@alice","bob"],"collab":["@carol"],'
        '"poll_options":["是","否"],"ai_label":true,"thread":"是",'
        '"platforms":{"x":{"poll_options":["a","b","c"],'
        '"thread":false,"alt_text":"alt"},'
        '"instagram":{"mentions":["@dave"]}}}',
      );
      expect(meta['source'], '原作者');
      expect(meta['_meta_source'], 'publish.json');
      expect(meta['mentions'], ['alice', 'bob']);
      expect(meta['collab'], ['carol']);
      expect(meta['ai_label'], isTrue);
      expect(meta['thread'], isTrue);

      final x = resolveForPlatform(meta, 'x');
      expect(x['poll_options'], ['a', 'b', 'c']);
      expect(x['thread'], isFalse);
      expect(x['alt_text'], 'alt');
      expect(x['collection'], '合集A');

      final ig = resolveForPlatform(meta, 'instagram');
      expect(ig['mentions'], ['dave']);
      expect(ig['ai_label'], isTrue);
      expect(ig['poll_options'], ['是', '否']);
    });

    test('fieldValueFromMeta reads chips by field key, not tags', () {
      final resolved = resolveForPlatform(
        parsePublishJson(
          '{"tags":["t1"],"mentions":["@m1"],"collab":["c1"],'
          '"poll_options":["p1","p2"],"ai_label":true}',
        ),
        'instagram',
      );
      expect(fieldValueFromMeta(fieldOf('instagram', 'mentions'), resolved), [
        'm1',
      ]);
      expect(fieldValueFromMeta(fieldOf('instagram', 'collab'), resolved), [
        'c1',
      ]);
      expect(fieldValueFromMeta(fieldOf('instagram', 'tags'), resolved), [
        't1',
      ]);
      expect(
        fieldValueFromMeta(fieldOf('instagram', 'ai_label'), resolved),
        isTrue,
      );
    });

    test('copy text includes collection/location/playlist/mentions/poll', () {
      final meta = parsePublishJson(
        '{"title":"t","collection":"合集A","location":"大理",'
        '"playlist":"列表B","mentions":["alice"],'
        '"poll_options":["是","否"]}',
      );
      final text = copyTextFor(meta, 'xiaohongshu');
      expect(text, contains('合集A'));
      expect(text, contains('大理'));
      expect(text, contains('列表B'));
      expect(text, contains('@alice'));
      expect(text, contains('是 / 否'));
    });
  });

  group('generic derive', () {
    test('opt_text / opt_select / opt_toggle set and unset', () {
      final set = parsePublishJson(
        '{"title":"t","collection":"合集A","declaration":"内容为个人观点",'
        '"ai_label":true}',
      );
      expect(stepOf('douyin', set, 'collection').status, 'done');
      expect(stepOf('douyin', set, 'collection').note, '合集A');
      expect(stepOf('douyin', set, 'declaration').status, 'done');
      expect(stepOf('douyin', set, 'declaration').note, 'Personal opinion');
      expect(stepOf('tiktok', set, 'ai_label').status, 'done');
      expect(stepOf('tiktok', set, 'ai_label').note, 'On');

      final unset = parsePublishJson('{"title":"t"}');
      expect(stepOf('douyin', unset, 'collection').status, 'skip');
      expect(stepOf('douyin', unset, 'declaration').status, 'skip');
      expect(stepOf('tiktok', unset, 'ai_label').status, 'skip');
      expect(
        stepOf('douyin', unset, 'collection').note,
        contains('keeping platform default'),
      );
    });

    test('opt_select falls back to raw value for unknown option', () {
      final meta = parsePublishJson('{"title":"t","declaration":"自定义声明"}');
      expect(stepOf('douyin', meta, 'declaration').note, '自定义声明');
    });

    test('opt_chips done / empty skip / over max fail', () {
      final ok = parsePublishJson('{"title":"t","collab":["a","b"]}');
      final done = stepOf('instagram', ok, 'collab');
      expect(done.status, 'done');
      expect(done.note, contains('@a'));

      final empty = parsePublishJson('{"title":"t"}');
      expect(stepOf('instagram', empty, 'collab').status, 'skip');

      final over = parsePublishJson(
        '{"title":"t","collab":["a","b","c","d","e","f"]}',
      );
      final fail = stepOf('instagram', over, 'collab');
      expect(fail.status, 'fail');
      expect(fail.note, contains('6'));
      expect(fail.note, contains('5'));
    });

    test('topics over platform max fail', () {
      final meta = parsePublishJson(
        '{"title":"t","tags":["a","b","c","d","e","f"]}',
      );
      expect(stepOf('douyin', meta, 'topics').status, 'fail');
      expect(stepOf('xiaohongshu', meta, 'topics').status, 'done');
    });

    test('reminder steps always skip as manual', () {
      final meta = parsePublishJson('{"title":"t"}');
      final ig = stepOf('instagram', meta, 'product_tags');
      expect(ig.status, 'skip');
      expect(ig.note, contains('manually'));
      expect(stepOf('youtube', meta, 'end_screen').status, 'skip');
    });
  });

  group('poll', () {
    test('x poll valid / too few / too many / option too long / video conflict', () {
      Meta withPoll(List<String> opts) => parsePublishJson(
        '{"title":"t","description":"q?",'
        '"poll_options":[${opts.map((o) => '"$o"').join(',')}]}',
      );
      final base = buildDemoEpisodes().first;
      final textOnly = Episode(
        id: base.id,
        name: base.name,
        path: base.path,
        mtime: base.mtime,
        covers: base.covers,
        meta: base.meta,
      );
      StepResult xPoll(Episode ep, List<String> opts) => derivePlatformResult(
        'x',
        ep,
        withPoll(opts),
      ).steps.firstWhere((s) => s.step.key == 'poll_options');

      expect(xPoll(textOnly, ['a', 'b']).status, 'done');
      expect(xPoll(base, ['a', 'b']).status, 'fail'); // X forbids poll + video
      expect(xPoll(textOnly, ['a']).status, 'fail');
      expect(xPoll(textOnly, ['a', 'b', 'c', 'd', 'e']).status, 'fail');
      expect(xPoll(textOnly, ['a' * 26, 'b']).status, 'fail');
      expect(xPoll(textOnly, []).status, 'skip');
    });

    test('weibo poll allows 8, long options ok', () {
      final meta = parsePublishJson(
        '{"title":"t","description":"q?",'
        '"poll_options":["${'选' * 30}","b","c","d","e","f","g","h"]}',
      );
      final r = stepOf('weibo', meta, 'poll_options');
      expect(r.status, 'done');
      expect(r.note, contains('8'));
    });
  });

  group('thread', () {
    test('thread on: over-limit body splits instead of failing', () {
      final body = 'x' * 600;
      final meta = parsePublishJson('{"description":"$body","thread":true}');
      final bodyStep = stepOf('x', meta, 'body');
      expect(bodyStep.status, 'done');
      expect(bodyStep.note, contains('3'));
      final thread = stepOf('x', meta, 'thread');
      expect(thread.status, 'done');
      expect(thread.note, contains('3'));
    });

    test('thread off: over-limit body fails, thread step skips', () {
      final meta = parsePublishJson('{"description":"${'x' * 600}"}');
      expect(stepOf('x', meta, 'body').status, 'fail');
      expect(stepOf('x', meta, 'thread').status, 'skip');
    });

    test('thread on with short body is just on', () {
      final meta = parsePublishJson('{"description":"hi","thread":true}');
      final thread = stepOf('x', meta, 'thread');
      expect(thread.status, 'done');
      expect(thread.note, 'On');
    });
  });

  group('youtube chapters', () {
    Meta withDesc(String desc) =>
        parsePublishJson('{"title":"t","description":${_jsonStr(desc)}}');

    test('valid chapters done', () {
      final meta = withDesc('Intro\n00:00 开始\n00:30 中段\n01:00:00 结尾');
      final r = stepOf('youtube', meta, 'yt_chapters');
      expect(r.status, 'done');
      expect(r.note, contains('3'));
    });

    test('invalid chapters fail', () {
      // first not 00:00
      expect(
        stepOf(
          'youtube',
          withDesc('00:10 a\n00:40 b\n01:10 c'),
          'yt_chapters',
        ).status,
        'fail',
      );
      // fewer than 3
      expect(
        stepOf('youtube', withDesc('00:00 a\n00:30 b'), 'yt_chapters').status,
        'fail',
      );
      // gap under 10s
      expect(
        stepOf(
          'youtube',
          withDesc('00:00 a\n00:05 b\n00:30 c'),
          'yt_chapters',
        ).status,
        'fail',
      );
      // not ascending
      expect(
        stepOf(
          'youtube',
          withDesc('00:00 a\n01:00 b\n00:30 c'),
          'yt_chapters',
        ).status,
        'fail',
      );
    });

    test('no timestamps skip', () {
      final r = stepOf('youtube', withDesc('plain description'), 'yt_chapters');
      expect(r.status, 'skip');
      expect(r.note, contains('No chapter'));
    });
  });

  group('i18n new keys', () {
    test('all locales carry the new keys with real text', () {
      const keys = [
        'field.collection',
        'field.declaration',
        'field.pollOptions',
        'field.thread',
        'step.ytChapters',
        'step.endScreen',
        'step.productTags',
        'help.declaration',
        'help.poll',
        'note.manualStep',
        'note.on',
        'note.overItems',
        'note.chaptersOk',
        'note.pollBad',
        'note.threadSplit',
        'opt.含有AI生成内容',
        'opt.付费合作',
        'ytcat.Gaming',
      ];
      for (final (code, _) in S.locales) {
        for (final k in keys) {
          expect(S.tables[code], contains(k), reason: '$code $k');
          expect(S(code).t(k), isNot(k), reason: '$code $k');
        }
      }
    });
  });
}

String _jsonStr(String s) =>
    '"${s.replaceAll('\\', '\\\\').replaceAll('"', '\\"').replaceAll('\n', '\\n')}"';
