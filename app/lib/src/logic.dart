import 'dart:convert';

import 'l10n.dart';
import 'models.dart';

/// Metadata string keys (per-platform feature fields included).
/// 'source' is the repost source; the file provenance lives in
/// '_meta_source' so the two never collide.
const stringMetaKeys = [
  'title',
  'short_title',
  'description',
  'category',
  'type',
  'save_permission',
  'chapters',
  'privacy',
  'collection',
  'location',
  'declaration',
  'linked_article',
  'topic',
  'source',
  'subtitles',
  'super_topic',
  'domain',
  'originality',
  'playlist',
  'yt_category',
  'made_for_kids',
  'license',
  'allow_comments',
  'allow_duet',
  'allow_stitch',
  'branded_content',
  'alt_text',
  'poll_duration',
];
const listMetaKeys = ['tags', 'mentions', 'collab', 'poll_options'];
const boolMetaKeys = [
  'audience_subtitles',
  'sync_douyin',
  'ai_label',
  'crosspost',
  'thread',
];

Meta emptyMeta([String? source]) => {
  for (final k in stringMetaKeys) k: '',
  for (final k in listMetaKeys) k: <String>[],
  for (final k in boolMetaKeys) k: false,
  'schedule': null,
  'declarations': {'ai_generated': false, 'original': false},
  'x_char_limit': 280,
  'platforms': <String, dynamic>{},
  '_meta_source': source,
};

List<String> cleanTags(dynamic raw) {
  if (raw == null) return [];
  final items = raw is List
      ? raw.map((e) => '$e').toList()
      : '$raw'.split(RegExp(r'[,，、\s]+'));
  final out = <String>[];
  for (final it in items) {
    var t = it.trim();
    while (t.startsWith('#')) t = t.substring(1).trim();
    if (t.isNotEmpty && !out.contains(t)) out.add(t);
  }
  return out;
}

/// Clean a list metadata value; mentions/collab strip '@',
/// poll_options splits only on commas/newlines (spaces allowed).
List<String> cleanListFor(String key, dynamic raw) {
  if (key == 'tags') return cleanTags(raw);
  if (raw == null) return [];
  final sep = key == 'poll_options'
      ? RegExp(r'[,，、\n]+')
      : RegExp(r'[,，、\s]+');
  final rawItems = raw is List
      ? raw.map((e) => '$e').toList()
      : '$raw'.split(sep);
  final out = <String>[];
  for (final it in rawItems) {
    var t = it.trim();
    if (key == 'mentions' || key == 'collab') {
      while (t.startsWith('@')) t = t.substring(1).trim();
    }
    if (t.isNotEmpty && !out.contains(t)) out.add(t);
  }
  return out;
}

bool asBool(dynamic raw, [bool dflt = false]) {
  if (raw is bool) return raw;
  if (raw == null) return dflt;
  final s = '$raw'.trim();
  if ({'是', 'true', 'yes', 'y', '1', '有', '声明', '原创'}.contains(s)) return true;
  if ({'否', 'false', 'no', 'n', '0', '无', '不声明', '非原创', ''}.contains(s))
    return false;
  return dflt;
}

const _platformIds = {
  'douyin',
  'xiaohongshu',
  'shipinhao',
  'bilibili',
  'kuaishou',
  'weibo',
  'zhihu',
  'xigua',
  'youtube',
  'tiktok',
  'x',
  'instagram',
  'facebook',
};

Meta normalizeMeta(dynamic raw, String? source) {
  final meta = emptyMeta(source);
  if (raw is! Map) return meta;
  for (final k in stringMetaKeys) {
    if (raw[k] != null) meta[k] = '${raw[k]}'.trim();
  }
  for (final k in listMetaKeys) {
    meta[k] = cleanListFor(k, raw[k]);
  }
  for (final k in boolMetaKeys) {
    if (raw.containsKey(k)) meta[k] = asBool(raw[k]);
  }
  final sched = raw['schedule'];
  meta['schedule'] = (sched == null || '$sched'.trim().isEmpty)
      ? null
      : '$sched'.trim();
  if (raw['x_char_limit'] != null) {
    meta['x_char_limit'] = int.tryParse('${raw['x_char_limit']}') ?? 280;
  }
  final decl = raw['declarations'];
  if (decl is Map) {
    (meta['declarations'] as Map)['ai_generated'] = asBool(
      decl['ai_generated'],
    );
    (meta['declarations'] as Map)['original'] = asBool(decl['original']);
  }
  if (raw.containsKey('original')) {
    (meta['declarations'] as Map)['original'] = asBool(raw['original']);
  }
  if (raw.containsKey('ai_generated')) {
    (meta['declarations'] as Map)['ai_generated'] = asBool(raw['ai_generated']);
  }
  final plats = <String, dynamic>{};
  if (raw['platforms'] is Map) {
    (raw['platforms'] as Map).forEach((k, v) => plats['$k'] = v);
  }
  raw.forEach((k, v) {
    if (_platformIds.contains(k) && v is Map) {
      plats.putIfAbsent('$k', () => {}).addAll(v);
    }
  });
  meta['platforms'] = {
    for (final e in plats.entries)
      if (e.value is Map) e.key: Map<String, dynamic>.from(e.value as Map),
  };
  return meta;
}

Meta parsePublishJson(String text) =>
    normalizeMeta(jsonDecode(text), 'publish.json');

/// Validate raw publish.json text (Developer-mode editor) before it
/// is written anywhere. Returns the decoded object, or an error code:
/// `notObject` when the top level is not a JSON object, otherwise
/// `invalid|<parser message>`.
({Map<String, dynamic>? value, String? error}) validatePublishJsonText(
  String text,
) {
  final Object? decoded;
  try {
    decoded = jsonDecode(text);
  } on FormatException catch (e) {
    return (value: null, error: 'invalid|${e.message}');
  }
  if (decoded is! Map) return (value: null, error: 'notObject');
  return (value: Map<String, dynamic>.from(decoded), error: null);
}

const _keyAliases = {
  '标题': 'title',
  'title': 'title',
  'Title': 'title',
  'Short title': 'short_title',
  'Description': 'description',
  'Tags': 'tags',
  'Topics': 'tags',
  'Schedule': 'schedule',
  'Category': 'category',
  'Type': 'type',
  'Save permission': 'save_permission',
  'Chapters': 'chapters',
  'Privacy': 'privacy',
  'Original': 'original',
  'AI-generated': 'ai_generated',
  '短标题': 'short_title',
  'short title': 'short_title',
  'short_title': 'short_title',
  '简介': 'description',
  '描述': 'description',
  '正文': 'description',
  '说明': 'description',
  '文案': 'description',
  'description': 'description',
  '标签': 'tags',
  '话题': 'tags',
  'tags': 'tags',
  'topics': 'tags',
  '定时': 'schedule',
  '定时发布': 'schedule',
  'schedule': 'schedule',
  '分区': 'category',
  'category': 'category',
  '类型': 'type',
  'type': 'type',
  '保存权限': 'save_permission',
  'save permission': 'save_permission',
  'save_permission': 'save_permission',
  '视频章节': 'chapters',
  '章节': 'chapters',
  'chapters': 'chapters',
  '隐私': 'privacy',
  '隐私设置': 'privacy',
  'privacy': 'privacy',
  '原创': 'original',
  '原创声明': 'original',
  'original': 'original',
  'ai生成': 'ai_generated',
  'AI生成': 'ai_generated',
  'ai-generated': 'ai_generated',
  'ai_generated': 'ai_generated',
};
const _platformSections = {
  '抖音': 'douyin',
  '小红书': 'xiaohongshu',
  '视频号': 'shipinhao',
  'b站': 'bilibili',
  'B站': 'bilibili',
  '哔哩哔哩': 'bilibili',
  '快手': 'kuaishou',
  '微博': 'weibo',
  '知乎': 'zhihu',
  '西瓜': 'xigua',
  '西瓜视频': 'xigua',
  'youtube': 'youtube',
  'YouTube': 'youtube',
  'tiktok': 'tiktok',
  'TikTok': 'tiktok',
  'x': 'x',
  'X': 'x',
  '推特': 'x',
  'instagram': 'instagram',
  'Instagram': 'instagram',
  'ins': 'instagram',
  'facebook': 'facebook',
  'Facebook': 'facebook',
  'Douyin': 'douyin',
  'Xiaohongshu': 'xiaohongshu',
  'WeChat Channels': 'shipinhao',
  'wechat channels': 'shipinhao',
  'Bilibili': 'bilibili',
  'Kuaishou': 'kuaishou',
  'Weibo': 'weibo',
  'Zhihu': 'zhihu',
  'Xigua Video': 'xigua',
  'xigua video': 'xigua',
  'douyin': 'douyin',
  'xiaohongshu': 'xiaohongshu',
  'shipinhao': 'shipinhao',
  'bilibili': 'bilibili',
  'kuaishou': 'kuaishou',
  'weibo': 'weibo',
  'zhihu': 'zhihu',
  'xigua': 'xigua',
};

String? _lookupKeyAlias(String name) =>
    _keyAliases[name] ?? _keyAliases[name.toLowerCase()];

String? _lookupPlatformSection(String name) =>
    _platformSections[name] ?? _platformSections[name.toLowerCase()];

Meta parsePublishMd(String text, [String source = 'metadata.md']) {
  final raw = <String, dynamic>{};
  final plats = <String, Map<String, dynamic>>{};
  String? section; // null | description | platform id
  final descLines = <String>[];
  final platDesc = <String, String>{};
  final kv = RegExp(r'^\s*[-*]?\s*([^:：]{1,32})\s*[:：]\s*(.*)$');
  for (final line in text.split('\n')) {
    final s = line.trim();
    if (s.startsWith('##')) {
      final name = s.replaceAll(RegExp(r'^#+'), '').trim();
      final secPid = _lookupPlatformSection(name);
      if (_lookupKeyAlias(name) == 'description') {
        section = 'description';
      } else if (secPid != null) {
        section = secPid;
        plats.putIfAbsent(section, () => {});
      } else {
        section = null;
      }
      continue;
    }
    if (s.startsWith('# ') || s == '#') {
      raw.putIfAbsent('title', () => s.replaceAll(RegExp(r'^#+'), '').trim());
      section = null;
      continue;
    }
    if (section == 'description') {
      descLines.add(line.trimRight());
      continue;
    }
    final m = kv.firstMatch(line);
    if (m != null) {
      final key = _lookupKeyAlias(m.group(1)!.trim());
      final value = m.group(2)!.trim();
      if (key == null) continue;
      final target = section != null ? plats[section]! : raw;
      if (key == 'original' || key == 'ai_generated') {
        (target.putIfAbsent('declarations', () => <String, dynamic>{})
            as Map)[key] = asBool(
          value,
        );
      } else if (key == 'description') {
        if (section != null) {
          platDesc[section] = value;
        } else {
          raw['description'] = value;
        }
      } else {
        target[key] = value;
      }
      continue;
    }
    if (section != null && s.isNotEmpty) {
      platDesc[section] = ('${platDesc[section] ?? ''}\n$s').trim();
    }
  }
  if (descLines.isNotEmpty) {
    final body = descLines.join('\n').trim();
    if (body.isNotEmpty) raw['description'] = body;
  }
  platDesc.forEach((pid, body) {
    if (body.isNotEmpty) plats.putIfAbsent(pid, () => {})['description'] = body;
  });
  raw['platforms'] = plats;
  return normalizeMeta(raw, source);
}

Meta resolveForPlatform(Meta meta, String platformId) {
  final out = <String, dynamic>{
    for (final e in meta.entries)
      if (e.key != 'platforms' && e.key != '_meta_source') e.key: e.value,
  };
  // Fill defaults / clean types even for un-normalized meta.
  for (final k in stringMetaKeys) {
    out[k] = out[k] == null ? '' : '${out[k]}'.trim();
  }
  for (final k in listMetaKeys) {
    out[k] = cleanListFor(k, out[k]);
  }
  for (final k in boolMetaKeys) {
    out[k] = asBool(out[k]);
  }
  out['declarations'] = Map<String, dynamic>.from(
    (meta['declarations'] as Map?) ?? {},
  );
  final override =
      ((meta['platforms'] as Map?)?[platformId] as Map?) ?? const {};
  override.forEach((key, val) {
    if (listMetaKeys.contains(key)) {
      out['$key'] = cleanListFor('$key', val);
    } else if (boolMetaKeys.contains(key)) {
      out['$key'] = asBool(val);
    } else if (key == 'declarations' && val is Map) {
      val.forEach((dk, dv) => (out['declarations'] as Map)['$dk'] = asBool(dv));
    } else if (key == 'original' || key == 'ai_generated') {
      (out['declarations'] as Map)[key] = asBool(val);
    } else if (key == 'schedule') {
      out['schedule'] = (val == null || '$val'.trim().isEmpty)
          ? null
          : '$val'.trim();
    } else if (key == 'x_char_limit') {
      out['x_char_limit'] = int.tryParse('$val') ?? 280;
    } else {
      out['$key'] = val == null ? '' : '$val'.trim();
    }
  });
  out['platform'] = platformId;
  return out;
}

DateTime? parseSchedule(dynamic raw) {
  if (raw == null) return null;
  var s = '$raw'.trim();
  if (s.isEmpty) return null;
  if (!s.contains('T')) s = s.replaceFirst(' ', 'T');
  return DateTime.tryParse(s);
}

String fmtSize(num n) {
  var v = n.toDouble();
  for (final unit in ['B', 'KB', 'MB', 'GB']) {
    if (v < 1024 || unit == 'GB') {
      return unit == 'B'
          ? '${v.toStringAsFixed(0)} B'
          : '${v.toStringAsFixed(1)} $unit';
    }
    v /= 1024;
  }
  return '$n B';
}

String _base(String? p) => (p ?? '').split(RegExp(r'[/\\]')).last;

(String, String) _coverStep(S loc, PlatformDef p, StepDef step, Episode ep) {
  String pretty(String r) => r.replaceAll('x', ':');
  final want = step.ratios;
  final have = want.where((r) => ep.covers[r] != null).toList();
  final missing = want.where((r) => ep.covers[r] == null).toList();
  if (missing.isEmpty) {
    final names = want.map((r) => _base(ep.covers[r])).join(loc.t('joiner'));
    if (p.id == 'youtube')
      return ('done', loc.t('note.coverSubmitted', {'names': names}));
    if (want.length > 1) {
      return (
        'done',
        loc.t('note.coverUploadedCheck', {
          'ratios': want.map(pretty).join(loc.t('joiner')),
        }),
      );
    }
    return ('done', loc.t('note.coverUploaded'));
  }
  if (have.isNotEmpty) {
    return (
      'done',
      loc.t('note.coverPartial', {
        'have': have.map(pretty).join(loc.t('joiner')),
        'missing': missing.map(pretty).join(loc.t('joiner')),
      }),
    );
  }
  String? fallback;
  for (final r in ['4x3', '3x4', '16x9', 'any']) {
    if (ep.covers[r] != null) {
      fallback = r;
      break;
    }
  }
  if (fallback != null && !p.coverStrict) {
    return (
      'done',
      loc.t('note.coverFallback', {
        'ratio': pretty(want.first),
        'name': _base(ep.covers[fallback]),
      }),
    );
  }
  final names = missing.map((r) => 'cover-$r.jpg').join(' / ');
  return ('fail', loc.t('note.coverMissing', {'names': names}));
}

/// Port of Python derive_step: data-driven, never unconditional success.
(String, String) deriveStep(
  PlatformDef p,
  StepDef step,
  Episode ep,
  Meta meta, {
  DateTime? now,
  S loc = const S('en'),
}) {
  now ??= DateTime.now();
  final decl = (meta['declarations'] as Map?) ?? const {};
  String str(String k) => '${meta[k] ?? ''}'.trim();
  switch (step.kind) {
    case 'upload':
      if (ep.videoName == null) {
        return ('fail', loc.t('note.noVideo'));
      }
      return ('done', '${ep.videoName}（${fmtSize(ep.videoSize)}）');
    case 'title':
      final t = str('title');
      if (t.isEmpty) {
        return ('fail', loc.t('note.noTitle'));
      }
      if (p.titleLimit > 0 && t.length > p.titleLimit) {
        return (
          'fail',
          loc.t('note.titleOver', {'n': t.length, 'limit': p.titleLimit}),
        );
      }
      return ('done', '');
    case 'short_title':
      final short = str('short_title');
      final text = short.isNotEmpty ? short : str('title');
      if (text.isEmpty) return ('fail', loc.t('note.noTitle'));
      if (p.titleLimit > 0 && text.length > p.titleLimit) {
        return (
          'fail',
          loc.t('note.shortTitleOver', {
            'n': text.length,
            'limit': p.titleLimit,
          }),
        );
      }
      return ('done', short.isNotEmpty ? '' : loc.t('note.useTitleAsShort'));
    case 'description':
      return str('description').isNotEmpty
          ? ('done', '')
          : ('skip', loc.t('note.noDescription'));
    case 'body':
      var body = str('description');
      var note = '';
      if (body.isEmpty) {
        body = str('title');
        note = loc.t('note.noBodyUseTitle');
      }
      if (body.isEmpty) return ('fail', loc.t('note.noBody'));
      final limit = p.id == 'x'
          ? (meta['x_char_limit'] as int? ?? 280)
          : p.bodyLimit;
      if (limit > 0 && body.length > limit) {
        if (p.id == 'x' && asBool(meta['thread'])) {
          return (
            'done',
            loc.t('note.threadSplit', {
              'n': (body.length + limit - 1) ~/ limit,
            }),
          );
        }
        return (
          'fail',
          loc.t('note.bodyOver', {'n': body.length, 'limit': limit}),
        );
      }
      return ('done', note);
    case 'tags':
    case 'topics':
      final tags = cleanTags(meta['tags']);
      if (step.maxItems > 0 && tags.length > step.maxItems) {
        return (
          'fail',
          loc.t('note.overItems', {'n': tags.length, 'max': step.maxItems}),
        );
      }
      if (tags.isNotEmpty) {
        return (
          'done',
          tags
              .map((t) => step.kind == 'topics' ? '#$t' : t)
              .join(loc.t('joiner')),
        );
      }
      return (
        'skip',
        loc.t(step.kind == 'topics' ? 'note.noTopics' : 'note.noTags'),
      );
    case 'cover':
      return _coverStep(loc, p, step, ep);
    case 'type':
      return str('type').isNotEmpty
          ? ('done', loc.optionLabel(str('type')))
          : ('skip', loc.t('note.keepDefault'));
    case 'category':
      return str('category').isNotEmpty
          ? ('done', loc.categoryLabel(str('category')))
          : ('skip', loc.t('note.keepRecommended'));
    case 'decl_ai':
      if (asBool(decl['ai_generated']))
        return ('done', loc.t('note.aiLabeled'));
      // AI disclosure is optional: unset never blocks readiness.
      return ('skip', loc.t('note.keepDefault'));
    case 'decl_original':
      return asBool(decl['original'])
          ? ('done', loc.t('note.originalDeclared'))
          : ('skip', loc.t('note.notDeclaredKeep'));
    case 'save_permission':
      return str('save_permission').isNotEmpty
          ? ('done', loc.optionLabel(str('save_permission')))
          : ('skip', loc.t('note.keepDefault'));
    case 'chapters':
      return str('chapters').isNotEmpty
          ? ('done', loc.optionLabel(str('chapters')))
          : ('skip', loc.t('note.keepDefault'));
    case 'privacy':
      return str('privacy').isNotEmpty
          ? ('done', loc.optionLabel(str('privacy')))
          : ('skip', loc.t('note.keepDefault'));
    case 'schedule':
      final raw = meta['schedule'];
      if (raw == null || '$raw'.trim().isEmpty)
        return ('skip', loc.t('note.noSchedule'));
      final dt = parseSchedule(raw);
      if (dt == null) {
        return ('fail', loc.t('note.scheduleBad', {'raw': raw}));
      }
      String two(int n) => n.toString().padLeft(2, '0');
      final label =
          '${dt.year}-${two(dt.month)}-${two(dt.day)} ${two(dt.hour)}:${two(dt.minute)}';
      if (!dt.isAfter(now))
        return ('fail', loc.t('note.scheduleExpired', {'time': label}));
      return ('done', loc.t('note.scheduleAt', {'time': label}));
    case 'opt_text':
      final v = str(step.key);
      return v.isNotEmpty ? ('done', v) : ('skip', loc.t('note.keepDefault'));
    case 'opt_select':
      final v = str(step.key);
      if (v.isEmpty) return ('skip', loc.t('note.keepDefault'));
      var label = loc.t('ytcat.$v');
      if (label == 'ytcat.$v') label = loc.optionLabel(v);
      if (label == 'opt.$v') label = v;
      return ('done', label);
    case 'opt_toggle':
      return asBool(meta[step.key])
          ? ('done', loc.t('note.on'))
          : ('skip', loc.t('note.keepDefault'));
    case 'opt_chips':
      final items = cleanListFor(step.key, meta[step.key]);
      if (items.isEmpty) return ('skip', loc.t('note.keepDefault'));
      if (step.maxItems > 0 && items.length > step.maxItems) {
        return (
          'fail',
          loc.t('note.overItems', {'n': items.length, 'max': step.maxItems}),
        );
      }
      final at = step.key == 'mentions' || step.key == 'collab';
      return ('done', items.map((t) => at ? '@$t' : t).join(loc.t('joiner')));
    case 'reminder':
      return ('skip', loc.t('note.manualStep'));
    case 'yt_chapters':
      return _ytChaptersStep(loc, str('description'));
    case 'poll':
      final items = cleanListFor('poll_options', meta['poll_options']);
      if (items.isEmpty) return ('skip', loc.t('note.keepDefault'));
      final max = step.maxItems > 0 ? step.maxItems : items.length;
      final ok =
          items.length >= 2 &&
          items.length <= max &&
          (p.id != 'x' || items.every((t) => t.length <= 25));
      return ok
          ? ('done', loc.t('note.pollOk', {'n': items.length}))
          : ('fail', loc.t('note.pollBad', {'n': items.length, 'max': max}));
    case 'thread':
      if (!asBool(meta['thread'])) {
        return ('skip', loc.t('note.keepDefault'));
      }
      var body = str('description');
      if (body.isEmpty) body = str('title');
      final limit = meta['x_char_limit'] as int? ?? p.bodyLimit;
      if (limit > 0 && body.length > limit) {
        return (
          'done',
          loc.t('note.threadSplit', {'n': (body.length + limit - 1) ~/ limit}),
        );
      }
      return ('done', loc.t('note.on'));
    default:
      return ('skip', loc.t('note.unknownStep', {'kind': step.kind}));
  }
}

/// YouTube chapters: timestamp lines in the description must start
/// at 00:00, number at least 3, ascend with gaps of 10s or more.
(String, String) _ytChaptersStep(S loc, String description) {
  final anyTs = RegExp(r'\d{1,2}:\d{2}(?::\d{2})?');
  if (!anyTs.hasMatch(description)) {
    return ('skip', loc.t('note.chaptersNone'));
  }
  final lineTs = RegExp(r'^\s*(\d{1,2}):(\d{2})(?::(\d{2}))?(?=\s|$)');
  final secs = <int>[];
  for (final line in description.split('\n')) {
    final m = lineTs.firstMatch(line);
    if (m == null) continue;
    final a = int.parse(m.group(1)!);
    final b = int.parse(m.group(2)!);
    final c = m.group(3) == null ? null : int.parse(m.group(3)!);
    if (b >= 60 || (c != null && c >= 60)) {
      return ('fail', loc.t('note.chaptersBad'));
    }
    secs.add(c == null ? a * 60 + b : a * 3600 + b * 60 + c);
  }
  var ok = secs.length >= 3 && secs.first == 0;
  for (var i = 1; ok && i < secs.length; i++) {
    if (secs[i] - secs[i - 1] < 10) ok = false;
  }
  return ok
      ? ('done', loc.t('note.chaptersOk', {'n': secs.length}))
      : ('fail', loc.t('note.chaptersBad'));
}

PlatformResult derivePlatformResult(
  String platformId,
  Episode ep,
  Meta meta, {
  DateTime? now,
  S loc = const S('en'),
}) {
  final p = platformById[platformId]!;
  final resolved = resolveForPlatform(meta, platformId);
  return PlatformResult(p, [
    for (final s in p.steps)
      () {
        final (status, note) = deriveStep(
          p,
          s,
          ep,
          resolved,
          now: now,
          loc: loc,
        );
        return StepResult(s, status, note);
      }(),
  ]);
}

Map<String, Readiness> platformReadiness(
  Episode ep,
  Meta meta, {
  DateTime? now,
  S loc = const S('en'),
}) {
  final out = <String, Readiness>{};
  for (final p in platforms) {
    final resolved = resolveForPlatform(meta, p.id);
    final issues = <StepResult>[];
    for (final s in p.steps) {
      final (status, note) = deriveStep(p, s, ep, resolved, now: now, loc: loc);
      if (status == 'fail') issues.add(StepResult(s, status, note));
    }
    var preview = p.id == 'shipinhao'
        ? '${resolved['short_title'] ?? ''}'.trim()
        : '';
    if (preview.isEmpty) preview = '${resolved['title'] ?? ''}'.trim();
    if (preview.isEmpty) preview = '${resolved['description'] ?? ''}'.trim();
    if (preview.length > 80) preview = preview.substring(0, 80);
    final customized =
        ((meta['platforms'] as Map?)?[p.id] as Map?)?.isNotEmpty ?? false;
    out[p.id] = Readiness(issues.isEmpty, issues, preview, customized);
  }
  return out;
}

String? classifyCover(String filename) {
  final dot = filename.lastIndexOf('.');
  if (dot < 0) return null;
  final ext = filename.substring(dot).toLowerCase();
  if (!{'.jpg', '.jpeg', '.png', '.webp'}.contains(ext)) return null;
  final stem = filename.substring(0, dot).trim();
  final m = RegExp(
    r'^(?:封面|cover)[-_ ]?(4x3|3x4|16x9|4:3|3:4|16:9)?$',
    caseSensitive: false,
  ).firstMatch(stem);
  if (m == null) return null;
  final ratio = m.group(1);
  if (ratio == null) return 'any';
  return ratio.replaceAll(':', 'x').toLowerCase();
}

/// Plain copy text for pasting into a platform upload form.
String copyTextFor(Meta meta, String platformId, [S loc = const S('en')]) {
  final resolved = resolveForPlatform(meta, platformId);
  final lines = <String>[
    if ('${resolved['title'] ?? ''}'.trim().isNotEmpty)
      '${loc.t('copy.title')}：${resolved['title']}',
    if ('${resolved['short_title'] ?? ''}'.trim().isNotEmpty)
      '${loc.t('copy.shortTitle')}：${resolved['short_title']}',
    if ('${resolved['description'] ?? ''}'.trim().isNotEmpty)
      '${loc.t('copy.body')}：${resolved['description']}',
    if (cleanTags(resolved['tags']).isNotEmpty)
      '${loc.t('copy.topics')}：${cleanTags(resolved['tags']).map((t) => '#$t').join(' ')}',
    for (final k in ['collection', 'location', 'playlist'])
      if ('${resolved[k] ?? ''}'.trim().isNotEmpty)
        '${loc.t('field.$k')}：${resolved[k]}',
    if (cleanListFor('mentions', resolved['mentions']).isNotEmpty)
      '${loc.t('field.mentions')}：${cleanListFor('mentions', resolved['mentions']).map((t) => '@$t').join(' ')}',
    if (cleanListFor('collab', resolved['collab']).isNotEmpty)
      '${loc.t('field.collab')}：${cleanListFor('collab', resolved['collab']).map((t) => '@$t').join(' ')}',
    if (cleanTags(resolved['poll_options']).isNotEmpty)
      '${loc.t('field.pollOptions')}：${cleanTags(resolved['poll_options']).join(' / ')}',
  ];
  return lines.join('\n');
}
