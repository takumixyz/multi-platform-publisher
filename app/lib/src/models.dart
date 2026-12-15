import 'dart:typed_data';
import 'dart:ui' show Color;

typedef Meta = Map<String, dynamic>;

class StepDef {
  final String key, labelKey, kind;
  final List<String> ratios;
  final Map<String, Object?> labelParams;
  final int maxItems;
  final int limit;
  const StepDef(
    this.key,
    this.labelKey, {
    String? kind,
    this.ratios = const [],
    this.labelParams = const {},
    this.maxItems = 0,
    this.limit = 0,
  }) : kind = kind ?? key;
}

class FieldDef {
  final String key, labelKey, type, helpKey, section;
  final int limit, maxItems;
  // (canonical value stored in publish.json, label key)
  final List<(String, String)> options;
  final List<String> ratios;
  final Map<String, Object?> labelParams, helpParams;
  const FieldDef(
    this.key,
    this.labelKey,
    this.type, {
    this.limit = 0,
    this.helpKey = '',
    this.section = '',
    this.options = const [],
    this.ratios = const [],
    this.maxItems = 0,
    this.labelParams = const {},
    this.helpParams = const {},
  });

  /// Canonical UI section (`copy`, `cover`, `declaration`, `schedule`),
  /// matching Python `FieldDef.section` / `public_platforms`.
  String get effectiveSection {
    if (section.isNotEmpty) return section;
    if (type == 'cover') return 'cover';
    if (type == 'datetime') return 'schedule';
    if (type == 'toggle' ||
        key.startsWith('declarations') ||
        const {'declaration', 'privacy', 'save_permission', 'chapters'}
            .contains(key)) {
      return 'declaration';
    }
    return 'copy';
  }
}

/// Avatars are the real brand icons in assets/icons/ (one SVG per platform id)
/// (see PlatformAvatar); there is no letter-avatar fallback.
class PlatformDef {
  final String id, group, uploadUrl, urlNoteKey;
  final Color brand;
  final int titleLimit, bodyLimit;
  final List<String> covers;
  final bool coverStrict, isDefault;
  final List<StepDef> steps;
  const PlatformDef({
    required this.id,
    required this.group,
    required this.uploadUrl,
    this.urlNoteKey = '',
    required this.brand,
    this.titleLimit = 0,
    this.bodyLimit = 0,
    this.covers = const [],
    this.coverStrict = true,
    this.isDefault = false,
    required this.steps,
  });
  List<FieldDef> get fields => platformFields[id] ?? const [];
}

StepDef _s(
  String k,
  String labelKey, {
  List<String> ratios = const [],
  Map<String, Object?> params = const {},
  int maxItems = 0,
  int limit = 0,
}) => StepDef(
  k,
  labelKey,
  ratios: ratios,
  labelParams: params,
  maxItems: maxItems,
  limit: limit,
);

StepDef _coverStep(List<String> r) {
  if (r.length > 1) {
    final key = r.first == '6x7'
        ? 'step.coverShipinhao'
        : (r.first == '16x9' ? 'step.coverBilibili' : 'step.coverDouyin');
    return _s('cover', key, ratios: r);
  }
  return _s(
    'cover',
    'step.coverRatio',
    ratios: r,
    params: {'ratio': r.first.replaceAll('x', ':')},
  );
}

// Generic optional steps: key = metadata key, label reuses field.* keys.
StepDef _opt(
  String kind,
  String key,
  String labelKey, {
  int maxItems = 0,
  int limit = 0,
}) => StepDef(key, labelKey, kind: kind, maxItems: maxItems, limit: limit);
StepDef _ot(String key, String labelKey, {int limit = 0}) =>
    _opt('opt_text', key, labelKey, limit: limit);
StepDef _osel(String key, String labelKey, {int limit = 0}) =>
    _opt('opt_select', key, labelKey, limit: limit);
StepDef _otog(String key, String labelKey) => _opt('opt_toggle', key, labelKey);
StepDef _ochips(String key, String labelKey, [int max = 0]) =>
    _opt('opt_chips', key, labelKey, maxItems: max);
StepDef _rem(String key, String labelKey) => _opt('reminder', key, labelKey);
StepDef _topicsStep([int max = 0]) =>
    StepDef('topics', 'step.topics', maxItems: max);
StepDef _tagsStep([int max = 0]) => StepDef('tags', 'step.tags', maxItems: max);
StepDef _collectionStep() => _ot('collection', 'field.collection');
StepDef _locationStep() => _ot('location', 'field.location');
StepDef _declarationStep() => _osel('declaration', 'field.declaration');

final List<PlatformDef> platforms = [
  PlatformDef(
    id: 'douyin',
    group: 'cn',
    uploadUrl: 'https://creator.douyin.com/creator-micro/content/upload',
    brand: const Color(0xFF161823),
    titleLimit: 55,
    covers: ['4x3', '3x4'],
    coverStrict: false,
    isDefault: true,
    steps: [
      _s('upload', 'step.upload'),
      _s('title', 'step.title'),
      _s('description', 'step.description', limit: 1000),
      _topicsStep(5),
      _coverStep(['4x3', '3x4']),
      _collectionStep(),
      _locationStep(),
      _ochips('collab', 'field.collab', 5),
      _ochips('mentions', 'field.mentions'),
      _s('privacy', 'step.privacy'),
      _declarationStep(),
      _s('decl_ai', 'step.declAi'),
      _s('save_permission', 'step.savePermission'),
      _s('chapters', 'step.chapters'),
      _otog('sync_toutiao', 'field.syncToutiao'),
      _otog('sync_xigua', 'field.syncXigua'),
      _s('schedule', 'step.schedule'),
    ],
  ),
  PlatformDef(
    id: 'xiaohongshu',
    group: 'cn',
    uploadUrl:
        'https://creator.xiaohongshu.com/publish/publish?from=menu&target=video',
    brand: const Color(0xFFFF2442),
    titleLimit: 20,
    covers: ['3x4'],
    isDefault: true,
    steps: [
      _s('upload', 'step.upload'),
      _s('title', 'step.title'),
      _s('body', 'step.body', limit: 1000),
      _topicsStep(10),
      _collectionStep(),
      _locationStep(),
      _ochips('mentions', 'field.mentions'),
      _ochips('collab', 'field.collab'),
      _s('privacy', 'step.privacy'),
      _s('save_permission', 'step.savePermission'),
      _declarationStep(),
      _s('decl_ai', 'step.declAi'),
      _s('decl_original', 'step.declOriginal'),
      _s('schedule', 'step.schedule'),
      _coverStep(['3x4']),
    ],
  ),
  PlatformDef(
    id: 'shipinhao',
    group: 'cn',
    uploadUrl: 'https://channels.weixin.qq.com/platform/post/create',
    brand: const Color(0xFF07C160),
    titleLimit: 16,
    covers: ['6x7', '16x9'],
    coverStrict: false,
    isDefault: true,
    steps: [
      _s('upload', 'step.upload'),
      _s('short_title', 'step.shortTitle'),
      _s('description', 'step.description', limit: 1000),
      _s('topics', 'step.topics'),
      _coverStep(['6x7', '16x9']),
      _collectionStep(),
      _locationStep(),
      _ot('linked_article', 'field.linkedArticle'),
      _s('privacy', 'step.privacy'),
      _otog('allow_comments', 'field.allowComments'),
      _otog('allow_danmaku', 'field.allowDanmaku'),
      _s('save_permission', 'step.savePermission'),
      _declarationStep(),
      _s('decl_ai', 'step.declAi'),
      _s('decl_original', 'step.declOriginal'),
      _s('schedule', 'step.schedule'),
    ],
  ),
  PlatformDef(
    id: 'bilibili',
    group: 'cn',
    uploadUrl: 'https://member.bilibili.com/platform/upload/video/frame',
    brand: const Color(0xFF00A1D6),
    titleLimit: 80,
    covers: ['16x9', '4x3'],
    isDefault: true,
    steps: [
      _s('upload', 'step.upload'),
      _s('title', 'step.title'),
      _s('type', 'step.type'),
      _s('category', 'step.category'),
      _ot('sub_category', 'field.subCategory'),
      _tagsStep(10),
      _s('description', 'step.description', limit: 2000),
      _ot('dynamic', 'field.dynamic', limit: 233),
      _coverStep(['16x9', '4x3']),
      _collectionStep(),
      _ot('topic', 'field.topic'),
      _ot('source', 'field.source'),
      _ot('subtitles', 'field.subtitles'),
      _otog('audience_subtitles', 'field.audienceSubtitles'),
      _s('privacy', 'step.privacy'),
      _otog('no_reprint', 'field.noReprint'),
      _otog('commercial', 'field.commercial'),
      _otog('allow_comments', 'field.allowComments'),
      _otog('allow_danmaku', 'field.allowDanmaku'),
      _declarationStep(),
      _ochips('content_declarations', 'field.contentDeclarations', 6),
      _s('decl_ai', 'step.declAi'),
      _s('schedule', 'step.schedule'),
    ],
  ),
  PlatformDef(
    id: 'kuaishou',
    group: 'cn',
    uploadUrl: 'https://cp.kuaishou.com/article/publish/video',
    brand: const Color(0xFFFF4906),
    titleLimit: 2000,
    covers: ['3x4'],
    coverStrict: false,
    steps: [
      _s('upload', 'step.upload'),
      _s('title', 'step.title'),
      _s('description', 'step.description', limit: 2000),
      _topicsStep(4),
      _coverStep(['3x4']),
      _ot('domain', 'field.domain'),
      _collectionStep(),
      _locationStep(),
      _ochips('collab', 'field.collab'),
      _s('privacy', 'step.privacy'),
      _otog('allow_comments', 'field.allowComments'),
      _s('save_permission', 'step.savePermission'),
      _declarationStep(),
      _s('decl_ai', 'step.declAi'),
      _s('decl_original', 'step.declOriginal'),
      _s('schedule', 'step.schedule'),
    ],
  ),
  PlatformDef(
    id: 'weibo',
    group: 'cn',
    uploadUrl: 'https://creator.weibo.com',
    brand: const Color(0xFFE6162D),
    bodyLimit: 2000,
    covers: ['16x9'],
    coverStrict: false,
    steps: [
      _s('upload', 'step.upload'),
      _ot('title', 'field.title', limit: 30),
      _s('body', 'step.body'),
      _s('topics', 'step.topics'),
      _coverStep(['16x9']),
      _ot('channel', 'field.channel'),
      _ot('super_topic', 'field.superTopic'),
      _collectionStep(),
      _locationStep(),
      _opt('poll', 'poll_options', 'field.pollOptions', maxItems: 8),
      _s('privacy', 'step.privacy'),
      _otog('allow_comments', 'field.allowComments'),
      _otog('allow_repost', 'field.allowRepost'),
      _declarationStep(),
      _s('decl_ai', 'step.declAi'),
      _s('decl_original', 'step.declOriginal'),
      _s('schedule', 'step.schedule'),
    ],
  ),
  PlatformDef(
    id: 'zhihu',
    group: 'cn',
    uploadUrl: 'https://www.zhihu.com/zvideo/upload',
    brand: const Color(0xFF0066FF),
    titleLimit: 50,
    covers: ['16x9'],
    coverStrict: false,
    steps: [
      _s('upload', 'step.upload'),
      _s('title', 'step.title'),
      _s('description', 'step.description', limit: 300),
      _s('topics', 'step.topics'),
      _coverStep(['16x9']),
      _ot('domain', 'field.domain'),
      _ot('bind_question', 'field.bindQuestion'),
      _ot('source', 'field.source'),
      _osel('originality', 'field.originality'),
      _s('privacy', 'step.privacy'),
      _otog('commercial', 'field.commercial'),
      _otog('allow_comments', 'field.allowComments'),
      _s('save_permission', 'step.savePermission'),
      _declarationStep(),
      _s('decl_ai', 'step.declAi'),
    ],
  ),
  PlatformDef(
    id: 'xigua',
    group: 'cn',
    uploadUrl: 'https://studio.ixigua.com',
    urlNoteKey: 'urlNote.xigua',
    brand: const Color(0xFFFE0944),
    titleLimit: 30,
    covers: ['16x9'],
    steps: [
      _s('upload', 'step.upload'),
      _s('title', 'step.title'),
      _s('description', 'step.description'),
      _s('category', 'step.category'),
      _tagsStep(5),
      _coverStep(['16x9']),
      _collectionStep(),
      _ot('douyin_title', 'field.douyinTitle', limit: 30),
      _s('privacy', 'step.privacy'),
      _ochips('content_declarations', 'field.contentDeclarations', 3),
      _s('decl_ai', 'step.declAi'),
      _s('decl_original', 'step.declOriginal'),
      _otog('sync_douyin', 'field.syncDouyin'),
      _otog('sync_toutiao', 'field.syncToutiao'),
      _otog('commercial', 'field.commercial'),
      _s('schedule', 'step.schedule'),
    ],
  ),
  PlatformDef(
    id: 'youtube',
    group: 'intl',
    uploadUrl: 'https://studio.youtube.com',
    urlNoteKey: 'urlNote.youtube',
    brand: const Color(0xFFFF0000),
    titleLimit: 100,
    covers: ['16x9'],
    isDefault: true,
    steps: [
      _s('upload', 'step.upload'),
      _s('title', 'step.title'),
      _s('description', 'step.description', limit: 5000),
      _s('tags', 'step.tags'),
      _s('cover', 'step.thumbnail', ratios: ['16x9']),
      _ot('playlist', 'field.playlist'),
      _osel('yt_category', 'field.ytCategory'),
      _ot('language', 'field.language'),
      _osel('made_for_kids', 'field.madeForKids'),
      _otog('age_restricted', 'field.ageRestricted'),
      _otog('altered_content', 'field.alteredContent'),
      _otog('paid_promotion', 'field.paidPromotion'),
      _otog('auto_chapters', 'field.autoChapters'),
      _osel('allow_remix', 'field.allowRemix'),
      _osel('comments_mode', 'field.commentsMode'),
      _osel('license', 'field.license'),
      _ot('subtitles', 'field.subtitles'),
      _opt('yt_chapters', 'yt_chapters', 'step.ytChapters'),
      _rem('end_screen', 'step.endScreen'),
      _s('privacy', 'step.visibility'),
      _otog('premiere', 'field.premiere'),
      _s('schedule', 'step.schedule'),
    ],
  ),
  PlatformDef(
    id: 'tiktok',
    group: 'intl',
    uploadUrl: 'https://www.tiktok.com/tiktokstudio/upload',
    brand: const Color(0xFF010101),
    bodyLimit: 2200,
    covers: ['3x4'],
    coverStrict: false,
    steps: [
      _s('upload', 'step.upload'),
      _s('body', 'step.body'),
      _topicsStep(5),
      _coverStep(['3x4']),
      _ot('playlist', 'field.playlist'),
      _locationStep(),
      _otog('allow_comments', 'field.allowComments'),
      _otog('allow_duet', 'field.allowDuet'),
      _otog('allow_stitch', 'field.allowStitch'),
      _otog('brand_organic', 'field.brandOrganic'),
      _otog('branded_content', 'field.brandedContent'),
      _otog('ai_label', 'field.aiLabel'),
      _otog('copyright_check', 'field.copyrightCheck'),
      _otog('auto_captions', 'field.autoCaptions'),
      _s('privacy', 'step.privacy'),
      _s('schedule', 'step.schedule'),
    ],
  ),
  PlatformDef(
    id: 'x',
    group: 'intl',
    uploadUrl: 'https://x.com/compose/post',
    urlNoteKey: 'urlNote.x',
    brand: const Color(0xFF000000),
    bodyLimit: 280,
    steps: [
      _s('upload', 'step.upload'),
      _s('body', 'step.body'),
      _ot('alt_text', 'field.altText', limit: 1000),
      _opt('poll', 'poll_options', 'field.pollOptions', maxItems: 4, limit: 25),
      _osel('poll_duration', 'field.pollDuration'),
      _ot('community', 'field.community'),
      _ot('video_title', 'field.videoTitle'),
      _ot('subtitles', 'field.subtitles'),
      _osel('reply_setting', 'field.replySetting'),
      _otog('sensitive_media', 'field.sensitiveMedia'),
      _opt('thread', 'thread', 'field.thread'),
      _s('schedule', 'step.schedule'),
    ],
  ),
  PlatformDef(
    id: 'instagram',
    group: 'intl',
    uploadUrl: 'https://www.instagram.com',
    urlNoteKey: 'urlNote.instagram',
    brand: const Color(0xFFC13584),
    bodyLimit: 2200,
    covers: ['3x4'],
    coverStrict: false,
    steps: [
      _s('upload', 'step.upload'),
      _s('body', 'step.body'),
      _topicsStep(5),
      _coverStep(['3x4']),
      _ochips('collab', 'field.collab', 5),
      _locationStep(),
      _ochips('mentions', 'field.mentions', 20),
      _ot('alt_text', 'field.altText', limit: 1000),
      _otog('trial_reel', 'field.trialReel'),
      _otog('hide_likes', 'field.hideLikes'),
      _otog('turn_off_comments', 'field.turnOffComments'),
      _otog('paid_partnership', 'field.paidPartnership'),
      _otog('crosspost', 'field.crosspost'),
      _osel('allow_remix', 'field.allowRemix'),
      _otog('share_to_feed', 'field.shareToFeed'),
      _otog('ai_label', 'field.aiLabel'),
      _rem('product_tags', 'step.productTags'),
      _s('schedule', 'step.schedule'),
    ],
  ),
  PlatformDef(
    id: 'facebook',
    group: 'intl',
    uploadUrl: 'https://business.facebook.com',
    urlNoteKey: 'urlNote.facebook',
    brand: const Color(0xFF1877F2),
    titleLimit: 255,
    bodyLimit: 2200,
    covers: ['3x4'],
    coverStrict: false,
    steps: [
      _s('upload', 'step.upload'),
      _s('title', 'step.title'),
      _s('body', 'step.body'),
      _ochips('tags', 'field.tags', 5),
      _coverStep(['3x4']),
      _ot('playlist', 'field.playlist'),
      _ot('subtitles', 'field.subtitles'),
      _ochips('collab', 'field.collab'),
      _osel('restricted_audience', 'field.restrictedAudience'),
      _otog('branded_content', 'field.brandedContent'),
      _otog('ai_label', 'field.aiLabel'),
      _otog('auto_captions', 'field.autoCaptions'),
      _osel('allow_remix', 'field.allowRemix'),
      _otog('crosspost', 'field.crosspost'),
      _s('schedule', 'step.schedule'),
    ],
  ),
];

final Map<String, PlatformDef> platformById = {
  for (final p in platforms) p.id: p,
};
const criticalKinds = {'upload', 'title', 'short_title', 'body'};

FieldDef _t(
  String k,
  String labelKey, [
  int lim = 0,
  String helpKey = '',
  String section = 'copy',
]) => FieldDef(
  k,
  labelKey,
  'text',
  limit: lim,
  helpKey: helpKey.isNotEmpty
      ? helpKey
      : (lim > 0 ? 'help.limitChars' : ''),
  section: section,
  helpParams: {'n': lim},
);
FieldDef _ta(
  String k,
  String labelKey, [
  int lim = 0,
  String helpKey = '',
  String section = 'copy',
]) => FieldDef(
  k,
  labelKey,
  'textarea',
  limit: lim,
  helpKey: helpKey.isNotEmpty
      ? helpKey
      : (lim > 0 ? 'help.limitChars' : ''),
  section: section,
  helpParams: {'n': lim},
);
FieldDef _chips(
  String k,
  String labelKey, [
  int max = 0,
  String helpKey = '',
  String section = 'copy',
]) => FieldDef(
  k,
  labelKey,
  'chips',
  maxItems: max,
  helpKey: helpKey,
  section: section,
  helpParams: {'n': max},
);
FieldDef _sel(
  String k,
  String labelKey,
  List<(String, String)> o, [
  String helpKey = '',
  String section = 'copy',
]) => FieldDef(
  k,
  labelKey,
  'select',
  options: o,
  helpKey: helpKey,
  section: section,
);
FieldDef _tog(
  String k,
  String labelKey, [
  String helpKey = '',
  String section = 'declaration',
]) => FieldDef(k, labelKey, 'toggle', helpKey: helpKey, section: section);
FieldDef _cover(List<String> r, [String helpKey = '']) {
  final labelKey = r.length > 1
      ? (r.first == '6x7'
            ? 'field.coverShipinhao'
            : (r.first == '16x9' ? 'field.coverBilibili' : 'field.coverDouyin'))
      : 'field.coverRatio';
  return FieldDef(
    'cover',
    labelKey,
    'cover',
    ratios: r,
    helpKey: helpKey,
    section: 'cover',
    labelParams: {'ratio': r.first.replaceAll('x', ':')},
  );
}

FieldDef _thumb() => const FieldDef(
  'cover',
  'field.thumbnail',
  'cover',
  ratios: ['16x9'],
  section: 'cover',
  labelParams: {'ratio': '16:9'},
);
FieldDef _sched([String helpKey = 'help.scheduleEmpty']) => FieldDef(
  'schedule',
  'field.schedule',
  'datetime',
  helpKey: helpKey,
  section: 'schedule',
);

const _biliCats = [
  '科技',
  '知识',
  '生活',
  '游戏',
  '影视',
  '动画',
  '音乐',
  '美食',
  '运动',
  '汽车',
  '时尚',
  '资讯',
  '舞蹈',
  '娱乐',
  '动物圈',
  '鬼畜',
];
const _xiguaCats = [
  '科技',
  '生活',
  '游戏',
  '影视',
  '音乐',
  '美食',
  '三农',
  '体育',
  '汽车',
  '时尚',
  '资讯',
  '搞笑',
  '动漫',
];

const _declarationValues = [
  '含有虚构演绎内容',
  '含有AI生成内容',
  '含有营销信息',
  '内容为转载',
  '内容为个人观点',
  '无需标注',
];
const _weiboDeclarationValues = [
  '含有虚构演绎内容',
  '内容由AI生成',
  '含有营销信息',
  '内容为转载',
  '内容为个人观点',
  '无需标注',
];
const _savePermOptions = <(String, String)>[
  ('', 'opt.keepDefault'),
  ('允许保存', 'opt.允许保存'),
  ('不允许保存', 'opt.不允许保存'),
];
FieldDef _decl() => _sel(
  'declaration',
  'field.declaration',
  [
    ('', 'opt.keepDefault'),
    for (final v in _declarationValues) (v, 'opt.$v'),
  ],
  'help.declaration',
  'declaration',
);
FieldDef _collection() => _t('collection', 'field.collection');
FieldDef _location() => _t('location', 'field.location');
FieldDef _playlist() => _t('playlist', 'field.playlist');
FieldDef _subtitles([String helpKey = 'help.subtitles']) =>
    _t('subtitles', 'field.subtitles', 0, helpKey);
FieldDef _allow(String k, String labelKey) => _sel(
  k,
  labelKey,
  [('', 'opt.keepDefault'), ('允许', 'opt.允许'), ('不允许', 'opt.不允许')],
  '',
  'declaration',
);

const _ytCategories = [
  'Film & Animation',
  'Autos & Vehicles',
  'Music',
  'Pets & Animals',
  'Sports',
  'Travel & Events',
  'Gaming',
  'People & Blogs',
  'Comedy',
  'Entertainment',
  'News & Politics',
  'Howto & Style',
  'Education',
  'Science & Technology',
  'Nonprofits & Activism',
];

final Map<String, List<FieldDef>> platformFields = {
  'bilibili': [
    _t('title', 'field.title', 80),
    _sel(
      'type',
      'field.type',
      [
        ('', 'opt.keepDefault'),
        ('自制', 'opt.自制'),
        ('转载', 'opt.转载'),
      ],
      'help.maybeNoType',
      'copy',
    ),
    _sel(
      'category',
      'field.category',
      [
        ('', 'opt.keepBili'),
        for (final c in _biliCats) (c, 'cat.$c'),
      ],
      'help.keepRecommended',
      'copy',
    ),
    _t('sub_category', 'field.subCategory', 0, 'help.subCategory'),
    _chips('tags', 'field.tags', 10, 'help.maxTagsEnter'),
    _ta('description', 'field.description', 2000),
    _ta('dynamic', 'field.dynamic', 233, 'help.dynamic'),
    _cover(['16x9', '4x3'], 'help.coverBilibili'),
    _collection(),
    _t('topic', 'field.topic', 0, 'help.topicBili'),
    _t('source', 'field.source', 0, 'help.sourceRepost'),
    _subtitles(),
    _tog('audience_subtitles', 'field.audienceSubtitles'),
    _sel(
      'privacy',
      'field.privacy',
      [
        ('', 'opt.keepDefault'),
        ('公开', 'opt.公开'),
        ('粉丝可见', 'opt.粉丝可见'),
        ('仅自己可见', 'opt.仅自己可见'),
      ],
      '',
      'declaration',
    ),
    _tog('no_reprint', 'field.noReprint'),
    _tog('commercial', 'field.commercial', 'help.commercial'),
    _tog('allow_comments', 'field.allowComments'),
    _tog('allow_danmaku', 'field.allowDanmaku'),
    _decl(),
    _chips(
      'content_declarations',
      'field.contentDeclarations',
      6,
      'help.contentDeclarations',
      'declaration',
    ),
    _tog('declarations.ai_generated', 'field.declAi', 'help.aiDecl'),
    _sched('help.scheduleBilibili'),
  ],
  'douyin': [
    _t('title', 'field.title', 55, 'help.douyinTitleRange'),
    _ta('description', 'field.description', 1000),
    _chips('tags', 'field.topics', 5, 'help.topicsIntoDesc'),
    _cover(['4x3', '3x4'], 'help.coverBoth'),
    _collection(),
    _location(),
    _chips('collab', 'field.collab', 5, 'help.collab'),
    _chips('mentions', 'field.mentions'),
    _sel(
      'privacy',
      'field.privacy',
      [
        ('', 'opt.keepDefault'),
        ('公开', 'opt.公开'),
        ('好友可见', 'opt.好友可见'),
        ('仅自己可见', 'opt.仅自己可见'),
        ('部分可见', 'opt.部分可见'),
      ],
      '',
      'declaration',
    ),
    _decl(),
    _tog('declarations.ai_generated', 'field.declAiDouyin', 'help.aiDecl'),
    _sel(
      'save_permission',
      'field.savePermission',
      _savePermOptions,
      '',
      'declaration',
    ),
    _tog('chapters', 'field.chapters'),
    _tog('sync_toutiao', 'field.syncToutiao'),
    _tog('sync_xigua', 'field.syncXigua'),
    _sched('help.scheduleDouyin'),
  ],
  'xiaohongshu': [
    _t('title', 'field.title', 20),
    _ta('description', 'field.body', 1000),
    _chips('tags', 'field.topics', 10, 'help.topicsIntoBody'),
    _collection(),
    _location(),
    _chips('mentions', 'field.mentions'),
    _chips('collab', 'field.collab', 0, 'help.collab'),
    _sel(
      'privacy',
      'field.privacy',
      [
        ('', 'opt.keepDefault'),
        ('公开', 'opt.公开'),
        ('互关好友可见', 'opt.互关好友可见'),
        ('仅自己可见', 'opt.仅自己可见'),
      ],
      '',
      'declaration',
    ),
    _sel(
      'save_permission',
      'field.savePermission',
      _savePermOptions,
      '',
      'declaration',
    ),
    _decl(),
    _tog('declarations.ai_generated', 'field.declAiDouyin', 'help.aiDecl'),
    _tog('declarations.original', 'field.declOriginal'),
    _cover(['3x4']),
    _sched('help.scheduleXhs'),
  ],
  'shipinhao': [
    _t('short_title', 'field.shortTitle', 16, 'help.shortTitleRange'),
    _ta('description', 'field.description', 1000),
    _chips('tags', 'field.topics', 0, 'help.topicsIntoDesc'),
    _cover(['6x7', '16x9'], 'help.coverShipinhao'),
    _collection(),
    _location(),
    _t('linked_article', 'field.linkedArticle', 0, 'help.linkedArticle'),
    _sel(
      'privacy',
      'field.privacy',
      [
        ('', 'opt.keepDefault'),
        ('公开', 'opt.公开'),
        ('部分好友可见', 'opt.部分好友可见'),
        ('仅自己可见', 'opt.仅自己可见'),
      ],
      '',
      'declaration',
    ),
    _tog('allow_comments', 'field.allowComments'),
    _tog('allow_danmaku', 'field.allowDanmaku'),
    _sel(
      'save_permission',
      'field.savePermission',
      _savePermOptions,
      '',
      'declaration',
    ),
    _decl(),
    _tog('declarations.ai_generated', 'field.declAiDouyin', 'help.aiDecl'),
    _tog('declarations.original', 'field.declOriginal'),
    _sched(),
  ],
  'kuaishou': [
    _t('title', 'field.titleDesc', 2000, 'help.kuaishouDesc'),
    _ta('description', 'field.description', 2000),
    _chips('tags', 'field.topics', 4, 'help.topicsIntoKuaishou'),
    _cover(['3x4']),
    _t('domain', 'field.domain'),
    _collection(),
    _location(),
    _chips('collab', 'field.collab', 0, 'help.collab'),
    _sel(
      'privacy',
      'field.privacy',
      [
        ('', 'opt.keepDefault'),
        ('公开', 'opt.公开'),
        ('好友可见', 'opt.好友可见'),
        ('仅自己可见', 'opt.仅自己可见'),
      ],
      '',
      'declaration',
    ),
    _tog('allow_comments', 'field.allowComments'),
    _sel(
      'save_permission',
      'field.savePermission',
      _savePermOptions,
      '',
      'declaration',
    ),
    _decl(),
    _tog('declarations.ai_generated', 'field.declAiDouyin', 'help.aiDecl'),
    _tog('declarations.original', 'field.declOriginal'),
    _sched('help.scheduleKuaishou'),
  ],
  'weibo': [
    _t('title', 'field.title', 30),
    _ta('description', 'field.body', 2000),
    _chips('tags', 'field.topics', 0, 'help.topicsWeibo'),
    _cover(['16x9']),
    _t('channel', 'field.channel', 0, 'help.channel'),
    _t('super_topic', 'field.superTopic'),
    _collection(),
    _location(),
    _chips('poll_options', 'field.pollOptions', 8, 'help.poll'),
    _sel(
      'privacy',
      'field.privacy',
      [
        ('', 'opt.keepDefault'),
        ('公开', 'opt.公开'),
        ('仅粉丝可见', 'opt.仅粉丝可见'),
        ('好友圈', 'opt.好友圈'),
        ('仅自己可见', 'opt.仅自己可见'),
      ],
      '',
      'declaration',
    ),
    _tog('allow_comments', 'field.allowComments'),
    _tog('allow_repost', 'field.allowRepost'),
    _sel(
      'declaration',
      'field.declaration',
      [
        ('', 'opt.keepDefault'),
        for (final v in _weiboDeclarationValues) (v, 'opt.$v'),
      ],
      'help.declaration',
      'declaration',
    ),
    _tog('declarations.ai_generated', 'field.declAiWeibo', 'help.aiDecl'),
    _tog('declarations.original', 'field.declOriginal'),
    _sched('help.scheduleWeibo'),
  ],
  'zhihu': [
    _t('title', 'field.title', 50, 'help.zhihuTitleRange'),
    _ta('description', 'field.description', 300),
    _chips('tags', 'field.topics'),
    _cover(['16x9']),
    _t('domain', 'field.domain'),
    _t('bind_question', 'field.bindQuestion', 0, 'help.bindQuestion'),
    _t('source', 'field.source', 0, 'help.sourceRepost'),
    _sel(
      'originality',
      'field.originality',
      [
        ('', 'opt.keepDefault'),
        ('原创', 'opt.原创'),
        ('转载', 'opt.转载'),
      ],
      '',
      'declaration',
    ),
    _sel(
      'privacy',
      'field.privacy',
      [
        ('', 'opt.keepDefault'),
        ('公开', 'opt.公开'),
        ('仅关注者可见', 'opt.仅关注者可见'),
        ('仅自己可见', 'opt.仅自己可见'),
      ],
      '',
      'declaration',
    ),
    _tog('commercial', 'field.commercial', 'help.commercial'),
    _tog('allow_comments', 'field.allowComments'),
    _sel(
      'save_permission',
      'field.savePermission',
      _savePermOptions,
      '',
      'declaration',
    ),
    _decl(),
    _tog('declarations.ai_generated', 'field.declAiDouyin', 'help.aiDecl'),
  ],
  'xigua': [
    _t('title', 'field.title', 30),
    _ta('description', 'field.description'),
    _sel(
      'category',
      'field.category',
      [
        ('', 'opt.keepRecommended'),
        for (final c in _xiguaCats) (c, 'cat.$c'),
      ],
      '',
      'copy',
    ),
    _chips('tags', 'field.tags', 5, 'help.enterToAdd'),
    _cover(['16x9']),
    _collection(),
    _t('douyin_title', 'field.douyinTitle', 30, 'help.douyinSyncTitle'),
    _sel(
      'privacy',
      'field.privacy',
      [
        ('', 'opt.keepDefault'),
        ('公开', 'opt.公开'),
        ('仅自己可见', 'opt.仅自己可见'),
      ],
      '',
      'declaration',
    ),
    _chips(
      'content_declarations',
      'field.contentDeclarations',
      3,
      'help.contentDeclarations',
      'declaration',
    ),
    _tog('declarations.ai_generated', 'field.declAiDouyin', 'help.aiDecl'),
    _tog('declarations.original', 'field.declOriginal'),
    _tog('sync_douyin', 'field.syncDouyin'),
    _tog('sync_toutiao', 'field.syncToutiao'),
    _tog('commercial', 'field.commercial'),
    _sched('help.scheduleXigua'),
  ],
  'youtube': [
    _t('title', 'field.title', 100),
    _ta('description', 'field.caption', 5000),
    _chips('tags', 'field.tags', 0, 'help.ytTagsLimit'),
    _thumb(),
    _playlist(),
    _sel(
      'yt_category',
      'field.ytCategory',
      [
        ('', 'opt.keepDefault'),
        for (final c in _ytCategories) (c, 'ytcat.$c'),
      ],
      '',
      'copy',
    ),
    _t('language', 'field.language'),
    _subtitles('help.subtitlesYt'),
    _sel(
      'made_for_kids',
      'field.madeForKids',
      [
        ('', 'opt.keepDefault'),
        ('是', 'opt.是'),
        ('否', 'opt.否'),
      ],
      '',
      'declaration',
    ),
    _tog('age_restricted', 'field.ageRestricted', 'help.ageRestricted'),
    _tog('altered_content', 'field.alteredContent', 'help.alteredContent'),
    _tog('paid_promotion', 'field.paidPromotion', 'help.paidPromotion'),
    _tog('auto_chapters', 'field.autoChapters'),
    _sel(
      'allow_remix',
      'field.allowRemix',
      [
        ('', 'opt.keepDefault'),
        ('允许视频和音频混剪', 'opt.允许视频和音频混剪'),
        ('仅允许音频混剪', 'opt.仅允许音频混剪'),
        ('不允许混剪', 'opt.不允许混剪'),
      ],
      '',
      'declaration',
    ),
    _sel(
      'comments_mode',
      'field.commentsMode',
      [
        ('', 'opt.keepDefault'),
        ('开启', 'opt.开启'),
        ('暂停', 'opt.暂停'),
        ('关闭', 'opt.关闭'),
      ],
      '',
      'declaration',
    ),
    _sel(
      'license',
      'field.license',
      [
        ('', 'opt.keepDefault'),
        ('标准 YouTube 许可', 'opt.标准 YouTube 许可'),
        ('Creative Commons (CC BY)', 'opt.Creative Commons (CC BY)'),
      ],
      '',
      'declaration',
    ),
    _sel(
      'privacy',
      'field.visibility',
      [
        ('', 'opt.keepDefault'),
        ('公开', 'opt.公开'),
        ('不公开', 'opt.不公开'),
        ('私享', 'opt.私享'),
      ],
      '',
      'declaration',
    ),
    _tog('premiere', 'field.premiere'),
    _sched(),
  ],
  'tiktok': [
    _ta('description', 'field.caption', 2200),
    _chips('tags', 'field.topics', 5, 'help.topicsIntoTiktok'),
    _cover(['3x4']),
    _playlist(),
    _location(),
    _tog('allow_comments', 'field.allowComments'),
    _tog('allow_duet', 'field.allowDuet'),
    _tog('allow_stitch', 'field.allowStitch'),
    _tog('brand_organic', 'field.brandOrganic', 'help.brandOrganic'),
    _tog('branded_content', 'field.brandedContent', 'help.brandedNoPrivate'),
    _tog('ai_label', 'field.aiLabel', 'help.aiDecl'),
    _tog('copyright_check', 'field.copyrightCheck', 'help.copyrightCheck'),
    _tog('auto_captions', 'field.autoCaptions'),
    _sel(
      'privacy',
      'field.privacy',
      [
        ('', 'opt.keepDefault'),
        ('公开', 'opt.公开'),
        ('好友可见', 'opt.好友可见'),
        ('仅自己可见', 'opt.仅自己可见'),
      ],
      '',
      'declaration',
    ),
    _sched('help.scheduleTiktok'),
  ],
  'x': [
    _ta('description', 'field.body', 280, 'help.xLimit'),
    _ta('alt_text', 'field.altText', 1000, 'help.altText'),
    _chips('poll_options', 'field.pollOptions', 4, 'help.poll'),
    _sel(
      'poll_duration',
      'field.pollDuration',
      [
        ('', 'opt.keepDefault'),
        ('5分钟', 'opt.5分钟'),
        ('1小时', 'opt.1小时'),
        ('6小时', 'opt.6小时'),
        ('1天', 'opt.1天'),
        ('3天', 'opt.3天'),
        ('7天', 'opt.7天'),
      ],
      '',
      'copy',
    ),
    _t('community', 'field.community'),
    _t('video_title', 'field.videoTitle', 0, 'help.videoTitleX'),
    _subtitles('help.subtitlesX'),
    _sel(
      'reply_setting',
      'field.replySetting',
      [
        ('', 'opt.keepDefault'),
        ('所有人', 'opt.所有人'),
        ('认证账号', 'opt.认证账号'),
        ('你关注的账号', 'opt.你关注的账号'),
        ('提及的账号', 'opt.提及的账号'),
      ],
      '',
      'declaration',
    ),
    _tog('sensitive_media', 'field.sensitiveMedia', 'help.sensitiveMedia'),
    _tog('thread', 'field.thread', 'help.thread'),
    _sched(),
  ],
  'instagram': [
    _ta('description', 'field.captionDesc', 2200),
    _chips('tags', 'field.topics', 5, 'help.topicsIntoCaption'),
    _cover(['3x4']),
    _chips('collab', 'field.collab', 5, 'help.collab'),
    _location(),
    _chips('mentions', 'field.mentions', 20),
    _ta('alt_text', 'field.altText', 1000),
    _tog('trial_reel', 'field.trialReel', 'help.trialReel'),
    _tog('hide_likes', 'field.hideLikes'),
    _tog('turn_off_comments', 'field.turnOffComments'),
    _tog('paid_partnership', 'field.paidPartnership'),
    _tog('crosspost', 'field.crosspost'),
    _allow('allow_remix', 'field.allowRemix'),
    _tog('share_to_feed', 'field.shareToFeed'),
    _tog('ai_label', 'field.aiLabel', 'help.aiDecl'),
    _sched('help.scheduleInstagram'),
  ],
  'facebook': [
    _t('title', 'field.title', 255),
    _ta('description', 'field.caption', 2200),
    _chips('tags', 'field.tags', 5, 'help.enterToAdd'),
    _cover(['3x4']),
    _playlist(),
    _subtitles(),
    _chips('collab', 'field.collab', 0, 'help.collab'),
    _sel(
      'restricted_audience',
      'field.restrictedAudience',
      [
        ('', 'opt.keepDefault'),
        ('公开', 'opt.公开'),
        ('年龄/地区受限', 'opt.年龄/地区受限'),
      ],
      '',
      'declaration',
    ),
    _tog('branded_content', 'field.brandedContent'),
    _tog('ai_label', 'field.aiLabel', 'help.aiDecl'),
    _tog('auto_captions', 'field.autoCaptions'),
    _allow('allow_remix', 'field.allowRemix'),
    _tog('crosspost', 'field.crosspost'),
    _sched('help.scheduleFacebook'),
  ],
};

class Episode {
  final String id, name, path;
  final bool isRoot;
  final DateTime mtime;
  final String? videoPath, videoName;
  final int videoSize;
  final Map<String, String?> covers; // ratio -> file path
  final Map<String, Uint8List> coverBytes;
  final Map<String, Color> coverColors; // example episodes only
  final String? metaSource;
  Meta meta;
  Episode({
    required this.id,
    required this.name,
    required this.path,
    this.isRoot = false,
    required this.mtime,
    this.videoPath,
    this.videoName,
    this.videoSize = 0,
    this.covers = const {},
    this.coverBytes = const {},
    this.coverColors = const {},
    this.metaSource,
    required this.meta,
  });
  String get title => (meta['title'] as String? ?? '').trim();
  String get displayTitle => title.isNotEmpty ? title : name;
}

class StepResult {
  final StepDef step;
  final String status; // done/skip/fail
  final String note;
  const StepResult(this.step, this.status, this.note);
}

class ChallengeInfo {
  final String kind;
  final String detail;
  final String snapshot;
  final bool waiting;
  const ChallengeInfo({
    required this.kind,
    this.detail = '',
    this.snapshot = '',
    this.waiting = false,
  });
}

class PlatformResult {
  final PlatformDef platform;
  final List<StepResult> steps;
  final bool? opened; // upload page opened; null = not attempted yet
  final String? engineStatusKey;
  final bool viaEngine;
  final ChallengeInfo? challenge;
  const PlatformResult(
    this.platform,
    this.steps, {
    this.opened,
    this.engineStatusKey,
    this.viaEngine = false,
    this.challenge,
  });
  bool get criticalFail => steps.any(
    (s) => s.status == 'fail' && criticalKinds.contains(s.step.kind),
  );
  // Status key; localize with S.t('status$statusKey').
  String get statusKey =>
      engineStatusKey ??
      (criticalFail || opened == false
          ? 'Failed'
          : (opened == true ? 'Opened' : 'Pending'));
  PlatformResult withOpened(bool value) => PlatformResult(
    platform,
    steps,
    opened: value,
    engineStatusKey: engineStatusKey,
    viaEngine: viaEngine,
    challenge: challenge,
  );
}

class Readiness {
  final bool ready;
  final List<StepResult> issues;
  final String preview;
  final bool customized;
  const Readiness(this.ready, this.issues, this.preview, this.customized);
}
