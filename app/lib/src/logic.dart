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
  'alt_text',
  'poll_duration',
  'sub_category',
  'dynamic',
  'channel',
  'bind_question',
  'douyin_title',
  'language',
  'allow_remix',
  'comments_mode',
  'community',
  'video_title',
  'reply_setting',
  'restricted_audience',
];
const listMetaKeys = [
  'tags',
  'mentions',
  'collab',
  'poll_options',
  'content_declarations',
];
const boolMetaKeys = [
  'audience_subtitles',
  'sync_douyin',
  'ai_label',
  'crosspost',
  'thread',
  'allow_comments',
  'allow_duet',
  'allow_stitch',
  'brand_organic',
  'branded_content',
  'sync_toutiao',
  'sync_xigua',
  'allow_danmaku',
  'allow_repost',
  'no_reprint',
  'commercial',
  'altered_content',
  'paid_promotion',
  'age_restricted',
  'premiere',
  'auto_chapters',
  'copyright_check',
  'auto_captions',
  'sensitive_media',
  'trial_reel',
  'hide_likes',
  'turn_off_comments',
  'paid_partnership',
  'share_to_feed',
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
/// poll_options and content_declarations split only on commas/newlines (spaces allowed).
List<String> cleanListFor(String key, dynamic raw) {
  if (key == 'tags') return cleanTags(raw);
  if (raw == null) return [];
  final sep = (key == 'poll_options' || key == 'content_declarations')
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

const _brandOrganicLegacy = {
  '自己的品牌',
  'your brand',
  'your own brand',
  'brand_organic',
};
const _brandPaidLegacy = {
  '付费合作',
  'paid partnership',
  'branded content',
  '品牌内容',
  '品牌内容 / 付费合作',
};

bool asBool(dynamic raw, [bool dflt = false]) {
  if (raw is bool) return raw;
  if (raw == null) return dflt;
  final s = '$raw'.trim().toLowerCase();
  if (const {
    '是',
    'true',
    'yes',
    'y',
    '1',
    '有',
    '声明',
    '原创',
    '允许',
    'allow',
    'on',
    '开启',
  }.contains(s)) {
    return true;
  }
  if (const {
    '否',
    'false',
    'no',
    'n',
    '0',
    '无',
    '不声明',
    '非原创',
    '不允许',
    'disallow',
    'off',
    '关闭',
    '',
  }.contains(s)) {
    return false;
  }
  return dflt;
}

void _applyBrandedContent(
  Map<String, dynamic> target,
  dynamic val, {
  bool hasExplicitOrganic = false,
}) {
  if (val is bool) {
    target['branded_content'] = val;
    return;
  }
  final s = '${val ?? ''}'.trim().toLowerCase();
  if (_brandOrganicLegacy.contains(s)) {
    if (!hasExplicitOrganic) target['brand_organic'] = true;
    target['branded_content'] = false;
  } else if (_brandPaidLegacy.contains(s)) {
    target['branded_content'] = true;
  } else {
    target['branded_content'] = asBool(val);
  }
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
    if (k == 'branded_content' && raw.containsKey(k)) {
      _applyBrandedContent(
        meta,
        raw[k],
        hasExplicitOrganic: raw.containsKey('brand_organic'),
      );
    } else if (raw.containsKey(k)) {
      meta[k] = asBool(raw[k]);
    }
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
  '短标题': 'short_title',
  'Short title': 'short_title',
  'short title': 'short_title',
  'short_title': 'short_title',
  '简介': 'description',
  '描述': 'description',
  '正文': 'description',
  '说明': 'description',
  '文案': 'description',
  'Description': 'description',
  'description': 'description',
  '标签': 'tags',
  '话题': 'tags',
  'Tags': 'tags',
  'Topics': 'tags',
  'tags': 'tags',
  'topics': 'tags',
  '定时': 'schedule',
  '定时发布': 'schedule',
  'Schedule': 'schedule',
  'schedule': 'schedule',
  '分区': 'category',
  'Category': 'category',
  'category': 'category',
  '二级分区': 'sub_category',
  '子分区': 'sub_category',
  'tid': 'sub_category',
  '二级分区 / tid': 'sub_category',
  'sub category': 'sub_category',
  'sub_category': 'sub_category',
  '类型': 'type',
  'Type': 'type',
  'type': 'type',
  '保存权限': 'save_permission',
  'Save permission': 'save_permission',
  'save permission': 'save_permission',
  'save_permission': 'save_permission',
  '视频章节': 'chapters',
  '章节': 'chapters',
  'Chapters': 'chapters',
  'chapters': 'chapters',
  '隐私': 'privacy',
  '隐私设置': 'privacy',
  '公开范围': 'privacy',
  '可见范围': 'privacy',
  '谁可以看': 'privacy',
  'visibility': 'privacy',
  'Privacy': 'privacy',
  'privacy': 'privacy',
  '原创': 'original',
  '原创声明': 'original',
  'Original': 'original',
  'original': 'original',
  'ai生成': 'ai_generated',
  'AI生成': 'ai_generated',
  'AI-generated': 'ai_generated',
  'ai-generated': 'ai_generated',
  'ai_generated': 'ai_generated',
  '合集': 'collection',
  'collection': 'collection',
  '位置': 'location',
  'location': 'location',
  '自主声明': 'declaration',
  '创作声明': 'declaration',
  '内容声明': 'declaration',
  '作者声明': 'declaration',
  '视频标注': 'declaration',
  '内容类型声明': 'declaration',
  'content declaration': 'declaration',
  'declaration': 'declaration',
  '创作声明（多选）': 'content_declarations',
  '自主声明（多选）': 'content_declarations',
  '多选声明': 'content_declarations',
  'content declarations': 'content_declarations',
  'content_declarations': 'content_declarations',
  '关联公众号文章': 'linked_article',
  '扩展链接': 'linked_article',
  'linked article': 'linked_article',
  'linked_article': 'linked_article',
  '话题活动': 'topic',
  'topic': 'topic',
  '转载来源': 'source',
  'source (repost)': 'source',
  'source': 'source',
  '字幕': 'subtitles',
  '字幕文件': 'subtitles',
  'subtitles': 'subtitles',
  '允许观众投稿字幕': 'audience_subtitles',
  'audience subtitles': 'audience_subtitles',
  'audience_subtitles': 'audience_subtitles',
  '超话': 'super_topic',
  'super topic': 'super_topic',
  'super_topic': 'super_topic',
  '领域': 'domain',
  '所属领域': 'domain',
  'domain': 'domain',
  '原创/转载': 'originality',
  'original or repost': 'originality',
  'originality': 'originality',
  '播放列表': 'playlist',
  'playlist': 'playlist',
  '类别': 'yt_category',
  'yt_category': 'yt_category',
  '面向儿童': 'made_for_kids',
  'made for kids': 'made_for_kids',
  'made_for_kids': 'made_for_kids',
  '许可': 'license',
  'license': 'license',
  '允许评论': 'allow_comments',
  'allow comments': 'allow_comments',
  'allow_comments': 'allow_comments',
  '允许合拍': 'allow_duet',
  'allow duet': 'allow_duet',
  'allow_duet': 'allow_duet',
  '允许拼接': 'allow_stitch',
  'allow stitch': 'allow_stitch',
  'allow_stitch': 'allow_stitch',
  '允许弹幕': 'allow_danmaku',
  'allow danmaku': 'allow_danmaku',
  'allow_danmaku': 'allow_danmaku',
  '允许转发': 'allow_repost',
  'allow repost': 'allow_repost',
  'allow_repost': 'allow_repost',
  '宣传自己的品牌': 'brand_organic',
  'your brand': 'brand_organic',
  'brand organic': 'brand_organic',
  'brand_organic': 'brand_organic',
  '商业内容披露': 'branded_content',
  '品牌内容 / 付费合作': 'branded_content',
  'branded content': 'branded_content',
  'branded_content': 'branded_content',
  'ai标签': 'ai_label',
  'ai生成标签': 'ai_label',
  'ai label': 'ai_label',
  'ai-generated label': 'ai_label',
  'ai_label': 'ai_label',
  '图片替代文本': 'alt_text',
  '替代文本': 'alt_text',
  'alt text': 'alt_text',
  'alt_text': 'alt_text',
  '投票选项': 'poll_options',
  'poll options': 'poll_options',
  'poll_options': 'poll_options',
  '投票时长': 'poll_duration',
  'poll duration': 'poll_duration',
  'poll_duration': 'poll_duration',
  '长文拆串': 'thread',
  'post as thread': 'thread',
  'thread': 'thread',
  '合作者': 'collab',
  '合作者邀请': 'collab',
  'collaborators': 'collab',
  'collab': 'collab',
  '@用户': 'mentions',
  '@提及': 'mentions',
  'mentions': 'mentions',
  '同步到抖音': 'sync_douyin',
  'sync to douyin': 'sync_douyin',
  'sync_douyin': 'sync_douyin',
  '同步至今日头条': 'sync_toutiao',
  '同步到头条': 'sync_toutiao',
  'sync to toutiao': 'sync_toutiao',
  'sync_toutiao': 'sync_toutiao',
  '同步至西瓜视频': 'sync_xigua',
  '同步到西瓜': 'sync_xigua',
  'sync to xigua': 'sync_xigua',
  'sync_xigua': 'sync_xigua',
  '跨平台发布': 'crosspost',
  '跨平台发布/交叉发布': 'crosspost',
  '同步分享到 facebook': 'crosspost',
  'crosspost': 'crosspost',
  '粉丝动态': 'dynamic',
  'dynamic': 'dynamic',
  '未经作者授权禁止转载': 'no_reprint',
  '禁止转载': 'no_reprint',
  'no reprint': 'no_reprint',
  'no_reprint': 'no_reprint',
  '商业推广': 'commercial',
  '商业推广声明': 'commercial',
  'commercial': 'commercial',
  '视频频道': 'channel',
  '频道': 'channel',
  'channel': 'channel',
  '绑定问题': 'bind_question',
  'bind question': 'bind_question',
  'bind_question': 'bind_question',
  '同步抖音专属标题': 'douyin_title',
  '抖音版标题': 'douyin_title',
  'douyin title': 'douyin_title',
  'douyin_title': 'douyin_title',
  '视频语言': 'language',
  '语言': 'language',
  'language': 'language',
  '修改或合成的内容': 'altered_content',
  'altered content': 'altered_content',
  'altered_content': 'altered_content',
  'contains_synthetic_media': 'altered_content',
  '包含付费宣传内容': 'paid_promotion',
  '付费宣传': 'paid_promotion',
  'paid promotion': 'paid_promotion',
  'paid_promotion': 'paid_promotion',
  '年龄限制': 'age_restricted',
  '年龄限制 (18+)': 'age_restricted',
  'age restricted': 'age_restricted',
  'age_restricted': 'age_restricted',
  '设为首映': 'premiere',
  '首映': 'premiere',
  'premiere': 'premiere',
  '允许自动生成章节': 'auto_chapters',
  '自动章节': 'auto_chapters',
  'auto chapters': 'auto_chapters',
  'auto_chapters': 'auto_chapters',
  'shorts 混剪权限': 'allow_remix',
  '允许混剪/二创': 'allow_remix',
  '允许混剪': 'allow_remix',
  'allow remix': 'allow_remix',
  'allow_remix': 'allow_remix',
  '评论设置': 'comments_mode',
  'comments mode': 'comments_mode',
  'comments_mode': 'comments_mode',
  '版权预检': 'copyright_check',
  'copyright check': 'copyright_check',
  'copyright_check': 'copyright_check',
  '自动字幕': 'auto_captions',
  'auto captions': 'auto_captions',
  'auto_captions': 'auto_captions',
  '社群': 'community',
  'community': 'community',
  'media studio 标题': 'video_title',
  'video title': 'video_title',
  'video_title': 'video_title',
  '谁可以回复': 'reply_setting',
  '回复权限': 'reply_setting',
  'reply setting': 'reply_setting',
  'reply_setting': 'reply_setting',
  '敏感媒体标记': 'sensitive_media',
  '敏感媒体': 'sensitive_media',
  'sensitive media': 'sensitive_media',
  'sensitive_media': 'sensitive_media',
  '试播 reels': 'trial_reel',
  '试播': 'trial_reel',
  'trial reel': 'trial_reel',
  'trial_reel': 'trial_reel',
  '隐藏点赞和播放数': 'hide_likes',
  '隐藏点赞': 'hide_likes',
  'hide likes': 'hide_likes',
  'hide_likes': 'hide_likes',
  '关闭评论': 'turn_off_comments',
  'turn off comments': 'turn_off_comments',
  'turn_off_comments': 'turn_off_comments',
  '付费合作标签': 'paid_partnership',
  'paid partnership': 'paid_partnership',
  'paid_partnership': 'paid_partnership',
  '同时显示在个人主页网格': 'share_to_feed',
  'share to feed': 'share_to_feed',
  'share_to_feed': 'share_to_feed',
  '受众限制': 'restricted_audience',
  'restricted audience': 'restricted_audience',
  'restricted_audience': 'restricted_audience',
  'x_char_limit': 'x_char_limit',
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
    if (k == 'branded_content' && meta.containsKey(k)) {
      _applyBrandedContent(
        out,
        meta[k],
        hasExplicitOrganic: meta.containsKey('brand_organic'),
      );
    } else {
      out[k] = asBool(out[k]);
    }
  }
  out['declarations'] = Map<String, dynamic>.from(
    (meta['declarations'] as Map?) ?? {},
  );
  final override =
      ((meta['platforms'] as Map?)?[platformId] as Map?) ?? const {};
  override.forEach((key, val) {
    if (listMetaKeys.contains(key)) {
      out['$key'] = cleanListFor('$key', val);
    } else if (key == 'branded_content') {
      _applyBrandedContent(
        out,
        val,
        hasExplicitOrganic: override.containsKey('brand_organic'),
      );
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
  for (final r in ['4x3', '3x4', '16x9', '6x7', 'any']) {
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

final _xUrlRe = RegExp(r'https?://[^\s\u3000]+', caseSensitive: false);
const _xUrlTrailPunct = '.,;:!?)"\'）】》。，！？；：';
const _privatePrivacyValues = {
  '仅自己可见',
  '私密',
  '私享',
  'private',
  'only you',
  'only me',
  'self_only',
};

int _xRuneWeight(int cp) {
  if ((cp >= 0x0000 && cp <= 0x10FF) ||
      (cp >= 0x2000 && cp <= 0x200D) ||
      (cp >= 0x2010 && cp <= 0x201F) ||
      (cp >= 0x2032 && cp <= 0x2037)) {
    return 1;
  }
  return 2;
}

/// X (Twitter) weighted character length:
/// CJK/full-width/Emoji = 2, any http(s) URL with a domain = 23, Latin = 1.
int xWeightedLen(String text) {
  if (text.isEmpty) return 0;
  var total = 0;
  var pos = 0;
  for (final m in _xUrlRe.allMatches(text)) {
    for (final cp in text.substring(pos, m.start).runes) {
      total += _xRuneWeight(cp);
    }
    final url = m.group(0)!;
    var end = url.length;
    while (end > 0 && _xUrlTrailPunct.contains(url[end - 1])) {
      end--;
    }
    final trimmed = url.substring(0, end);
    final trail = url.substring(end);
    final sepIdx = trimmed.indexOf('://');
    final hostPart = sepIdx >= 0 ? trimmed.substring(sepIdx + 3) : '';
    final hostOnly = hostPart.split('/').first;
    if (hostPart.isNotEmpty && hostOnly.contains('.')) {
      total += 23;
      for (final cp in trail.runes) {
        total += _xRuneWeight(cp);
      }
    } else {
      for (final cp in url.runes) {
        total += _xRuneWeight(cp);
      }
    }
    pos = m.end;
  }
  for (final cp in text.substring(pos).runes) {
    total += _xRuneWeight(cp);
  }
  return total;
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
      if (p.id == 'zhihu' && t.length < 5) {
        return ('fail', loc.t('note.zhihuTitleMin', {'n': t.length}));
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
      if (text.length < 6) {
        return ('fail', loc.t('note.shortTitleMin', {'n': text.length}));
      }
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
      final desc = str('description');
      if (desc.isEmpty) return ('skip', loc.t('note.noDescription'));
      if (step.limit > 0 && desc.length > step.limit) {
        return (
          'fail',
          loc.t('note.fieldOver', {
            'label': loc.t(step.labelKey, step.labelParams),
            'n': desc.length,
            'limit': step.limit,
          }),
        );
      }
      return ('done', '');
    case 'body':
      var body = str('description');
      var note = '';
      if (body.isEmpty) {
        body = str('title');
        note = loc.t('note.noBodyUseTitle');
      }
      if (body.isEmpty) return ('fail', loc.t('note.noBody'));
      final int limit;
      final int bodyLen;
      if (p.id == 'x') {
        limit = meta['x_char_limit'] as int? ?? 280;
        bodyLen = xWeightedLen(body);
      } else {
        if (p.bodyLimit > 0 && step.limit > 0) {
          limit = p.bodyLimit < step.limit ? p.bodyLimit : step.limit;
        } else {
          limit = p.bodyLimit > 0 ? p.bodyLimit : step.limit;
        }
        bodyLen = body.length;
      }
      if (limit > 0 && bodyLen > limit) {
        if (p.id == 'x' && asBool(meta['thread'])) {
          return (
            'done',
            loc.t('note.threadSplit', {
              'n': (bodyLen + limit - 1) ~/ limit,
            }),
          );
        }
        return (
          'fail',
          loc.t('note.bodyOver', {'n': bodyLen, 'limit': limit}),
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
      if (p.id == 'youtube' && step.kind == 'tags' && tags.isNotEmpty) {
        final totalChars = tags.join(',').length;
        if (totalChars > 500) {
          return ('fail', loc.t('note.ytTagsOver', {'n': totalChars}));
        }
      }
      if (tags.isNotEmpty) {
        return (
          'done',
          tags
              .map(
                (t) => step.kind == 'topics'
                    ? (p.id == 'weibo' ? '#$t#' : '#$t')
                    : t,
              )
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
      final delta = dt.difference(now);
      if (p.id == 'tiktok') {
        if (delta < const Duration(minutes: 15)) {
          return ('fail', loc.t('note.tiktokScheduleMin'));
        }
        if (delta > const Duration(days: 10)) {
          return ('fail', loc.t('note.tiktokScheduleMax'));
        }
      } else if (p.id == 'instagram' && delta > const Duration(days: 75)) {
        return ('fail', loc.t('note.instagramScheduleMax'));
      }
      return ('done', loc.t('note.scheduleAt', {'time': label}));
    case 'opt_text':
      final v = str(step.key);
      if (v.isEmpty) return ('skip', loc.t('note.keepDefault'));
      if (step.limit > 0 && v.length > step.limit) {
        return (
          'fail',
          loc.t('note.fieldOver', {
            'label': loc.t(step.labelKey, step.labelParams),
            'n': v.length,
            'limit': step.limit,
          }),
        );
      }
      return ('done', v);
    case 'opt_select':
      final v = str(step.key);
      if (v.isEmpty) return ('skip', loc.t('note.keepDefault'));
      if (step.limit > 0 && v.length > step.limit) {
        return (
          'fail',
          loc.t('note.fieldOver', {
            'label': loc.t(step.labelKey, step.labelParams),
            'n': v.length,
            'limit': step.limit,
          }),
        );
      }
      var label = loc.t('ytcat.$v');
      if (label == 'ytcat.$v') label = loc.optionLabel(v);
      if (label == 'opt.$v') label = v;
      return ('done', label);
    case 'opt_toggle':
      if (!asBool(meta[step.key])) {
        return ('skip', loc.t('note.keepDefault'));
      }
      if (p.id == 'tiktok' && step.key == 'branded_content') {
        final priv = str('privacy').toLowerCase();
        if (_privatePrivacyValues.contains(priv)) {
          return ('fail', loc.t('note.tiktokBrandedPrivate'));
        }
      }
      return ('done', loc.t('note.on'));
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
      if (p.id == 'x' && ep.videoName != null) {
        return ('fail', loc.t('note.xPollWithVideo'));
      }
      final max = step.maxItems > 0 ? step.maxItems : items.length;
      final itemLimit = step.limit > 0 ? step.limit : (p.id == 'x' ? 25 : 0);
      final ok =
          items.length >= 2 &&
          items.length <= max &&
          (itemLimit == 0 || items.every((t) => t.length <= itemLimit));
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
      final bodyLen = xWeightedLen(body);
      if (limit > 0 && bodyLen > limit) {
        return (
          'done',
          loc.t('note.threadSplit', {'n': (bodyLen + limit - 1) ~/ limit}),
        );
      }
      return ('done', loc.t('note.on'));
    default:
      return ('skip', loc.t('note.unknownStep', {'kind': step.kind}));
  }
}

/// YouTube chapters: timestamp lines in the description must start
/// at 00:00, number at least 3, ascend with gaps of 10s or more.
/// Accepts optional leading markdown list bullets (-, *, •).
(String, String) _ytChaptersStep(S loc, String description) {
  final lineTs = RegExp(
    r'^\s*[-*•]?\s*(?:(\d+):)?(\d{1,2}):(\d{2})(?=\s|$|[-–—:：])',
  );
  final secs = <int>[];
  for (final line in description.split('\n')) {
    final m = lineTs.firstMatch(line);
    if (m == null) continue;
    final hours = m.group(1) == null ? 0 : int.parse(m.group(1)!);
    final minutes = int.parse(m.group(2)!);
    final seconds = int.parse(m.group(3)!);
    if (minutes >= 60 || seconds >= 60) {
      return ('fail', loc.t('note.chaptersBad'));
    }
    secs.add(hours * 3600 + minutes * 60 + seconds);
  }
  if (secs.isEmpty) {
    return ('skip', loc.t('note.chaptersNone'));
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
    final previewRunes = preview.runes;
    if (previewRunes.length > 80) {
      preview = String.fromCharCodes(previewRunes.take(80));
    }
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
    r'^(?:封面|cover)[-_ ]?(4x3|3x4|16x9|6x7|4:3|3:4|16:9|6:7)?$',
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
