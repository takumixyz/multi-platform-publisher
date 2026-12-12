import 'dart:typed_data';
import 'dart:ui' show Color;

typedef Meta = Map<String, dynamic>;

class StepDef {
  final String key, labelKey, kind;
  final List<String> ratios;
  final Map<String, Object?> labelParams;
  const StepDef(
    this.key,
    this.labelKey, {
    String? kind,
    this.ratios = const [],
    this.labelParams = const {},
  }) : kind = kind ?? key;
}

class FieldDef {
  final String key, labelKey, type, helpKey;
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
    this.options = const [],
    this.ratios = const [],
    this.maxItems = 0,
    this.labelParams = const {},
    this.helpParams = const {},
  });
}

class PlatformDef {
  final String id, group, uploadUrl, urlNoteKey, letter;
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
    required this.letter,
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
  String labelKey, [
  List<String> r = const [],
  Map<String, Object?> params = const {},
]) => StepDef(k, labelKey, ratios: r, labelParams: params);

StepDef _coverStep(List<String> r) => r.length > 1
    ? _s('cover', 'step.coverDouyin', r)
    : _s(
        'cover',
        'step.coverRatio',
        r,
        {'ratio': r.first.replaceAll('x', ':')},
      );

final List<PlatformDef> platforms = [
  PlatformDef(
    id: 'douyin',
    group: 'cn',
    uploadUrl: 'https://creator.douyin.com/creator-micro/content/upload',
    letter: '抖',
    brand: const Color(0xFF161823),
    titleLimit: 55,
    covers: ['4x3', '3x4'],
    isDefault: true,
    steps: [
      _s('upload', 'step.upload'),
      _s('title', 'step.title'),
      _s('description', 'step.description'),
      _s('topics', 'step.topics'),
      _coverStep(['4x3', '3x4']),
      _s('decl_ai', 'step.declAi'),
      _s('save_permission', 'step.savePermission'),
      _s('schedule', 'step.schedule'),
      _s('chapters', 'step.chapters'),
    ],
  ),
  PlatformDef(
    id: 'xiaohongshu',
    group: 'cn',
    uploadUrl:
        'https://creator.xiaohongshu.com/publish/publish?source=official',
    letter: '红',
    brand: const Color(0xFFFF2442),
    titleLimit: 20,
    covers: ['3x4'],
    isDefault: true,
    steps: [
      _s('upload', 'step.upload'),
      _s('title', 'step.title'),
      _s('body', 'step.body'),
      _s('topics', 'step.topics'),
      _s('decl_original', 'step.declOriginal'),
      _s('schedule', 'step.schedule'),
      _coverStep(['3x4']),
    ],
  ),
  PlatformDef(
    id: 'shipinhao',
    group: 'cn',
    uploadUrl: 'https://channels.weixin.qq.com/platform/post/create',
    letter: '视',
    brand: const Color(0xFF07C160),
    titleLimit: 16,
    covers: ['3x4'],
    coverStrict: false,
    isDefault: true,
    steps: [
      _s('upload', 'step.upload'),
      _s('short_title', 'step.shortTitle'),
      _s('description', 'step.description'),
      _s('topics', 'step.topics'),
      _coverStep(['3x4']),
      _s('decl_original', 'step.declOriginal'),
      _s('schedule', 'step.schedule'),
    ],
  ),
  PlatformDef(
    id: 'bilibili',
    group: 'cn',
    uploadUrl: 'https://member.bilibili.com/platform/upload/video/frame',
    letter: 'B',
    brand: const Color(0xFF00A1D6),
    titleLimit: 80,
    covers: ['4x3'],
    isDefault: true,
    steps: [
      _s('upload', 'step.upload'),
      _s('title', 'step.title'),
      _s('type', 'step.type'),
      _s('category', 'step.category'),
      _s('tags', 'step.tags'),
      _s('description', 'step.description'),
      _coverStep(['4x3']),
      _s('decl_ai', 'step.declAi'),
      _s('schedule', 'step.schedule'),
    ],
  ),
  PlatformDef(
    id: 'kuaishou',
    group: 'cn',
    uploadUrl: 'https://cp.kuaishou.com/article/publish/video',
    letter: '快',
    brand: const Color(0xFFFF4906),
    titleLimit: 50,
    covers: ['3x4'],
    coverStrict: false,
    steps: [
      _s('upload', 'step.upload'),
      _s('title', 'step.title'),
      _s('topics', 'step.topics'),
      _coverStep(['3x4']),
      _s('decl_original', 'step.declOriginal'),
      _s('schedule', 'step.schedule'),
    ],
  ),
  PlatformDef(
    id: 'weibo',
    group: 'cn',
    uploadUrl: 'https://studio.weibo.com',
    urlNoteKey: 'urlNote.weibo',
    letter: '微',
    brand: const Color(0xFFE6162D),
    bodyLimit: 2000,
    covers: ['16x9'],
    coverStrict: false,
    steps: [
      _s('upload', 'step.upload'),
      _s('body', 'step.body'),
      _s('topics', 'step.topics'),
      _coverStep(['16x9']),
      _s('schedule', 'step.schedule'),
    ],
  ),
  PlatformDef(
    id: 'zhihu',
    group: 'cn',
    uploadUrl: 'https://www.zhihu.com/creator',
    urlNoteKey: 'urlNote.zhihu',
    letter: '知',
    brand: const Color(0xFF0066FF),
    titleLimit: 50,
    covers: ['16x9'],
    coverStrict: false,
    steps: [
      _s('upload', 'step.upload'),
      _s('title', 'step.title'),
      _s('description', 'step.description'),
      _s('topics', 'step.topics'),
      _coverStep(['16x9']),
    ],
  ),
  PlatformDef(
    id: 'xigua',
    group: 'cn',
    uploadUrl: 'https://studio.ixigua.com',
    urlNoteKey: 'urlNote.xigua',
    letter: '西',
    brand: const Color(0xFFFE2C55),
    titleLimit: 30,
    covers: ['16x9'],
    steps: [
      _s('upload', 'step.upload'),
      _s('title', 'step.title'),
      _s('description', 'step.description'),
      _s('category', 'step.category'),
      _s('tags', 'step.tags'),
      _coverStep(['16x9']),
      _s('schedule', 'step.schedule'),
    ],
  ),
  PlatformDef(
    id: 'youtube',
    group: 'intl',
    uploadUrl: 'https://studio.youtube.com',
    urlNoteKey: 'urlNote.youtube',
    letter: 'Y',
    brand: const Color(0xFFFF0000),
    titleLimit: 100,
    covers: ['16x9'],
    isDefault: true,
    steps: [
      _s('upload', 'step.upload'),
      _s('title', 'step.title'),
      _s('description', 'step.description'),
      _s('tags', 'step.tags'),
      _s('cover', 'step.thumbnail', ['16x9']),
      _s('privacy', 'step.privacy'),
      _s('schedule', 'step.schedule'),
    ],
  ),
  PlatformDef(
    id: 'tiktok',
    group: 'intl',
    uploadUrl: 'https://www.tiktok.com/tiktokstudio/upload',
    letter: 'T',
    brand: const Color(0xFF010101),
    bodyLimit: 2200,
    covers: ['3x4'],
    coverStrict: false,
    steps: [
      _s('upload', 'step.upload'),
      _s('body', 'step.body'),
      _s('topics', 'step.topics'),
      _coverStep(['3x4']),
      _s('privacy', 'step.privacy'),
      _s('schedule', 'step.schedule'),
    ],
  ),
  PlatformDef(
    id: 'x',
    group: 'intl',
    uploadUrl: 'https://x.com/compose/post',
    letter: 'X',
    brand: const Color(0xFF000000),
    bodyLimit: 280,
    steps: [_s('upload', 'step.upload'), _s('body', 'step.body'), _s('schedule', 'step.schedule')],
  ),
  PlatformDef(
    id: 'instagram',
    group: 'intl',
    uploadUrl: 'https://www.instagram.com',
    urlNoteKey: 'urlNote.instagram',
    letter: 'I',
    brand: const Color(0xFFC13584),
    bodyLimit: 2200,
    covers: ['3x4'],
    coverStrict: false,
    steps: [
      _s('upload', 'step.upload'),
      _s('body', 'step.body'),
      _s('topics', 'step.topics'),
      _coverStep(['3x4']),
    ],
  ),
  PlatformDef(
    id: 'facebook',
    group: 'intl',
    uploadUrl: 'https://business.facebook.com',
    urlNoteKey: 'urlNote.facebook',
    letter: 'f',
    brand: const Color(0xFF1877F2),
    covers: ['3x4'],
    coverStrict: false,
    steps: [
      _s('upload', 'step.upload'),
      _s('title', 'step.title'),
      _s('body', 'step.body'),
      _coverStep(['3x4']),
      _s('schedule', 'step.schedule'),
    ],
  ),
];

final Map<String, PlatformDef> platformById = {
  for (final p in platforms) p.id: p,
};
const criticalKinds = {'upload', 'title', 'short_title', 'body'};

FieldDef _t(String k, String labelKey, [int lim = 0, String helpKey = '']) =>
    FieldDef(
      k,
      labelKey,
      'text',
      limit: lim,
      helpKey: helpKey.isNotEmpty
          ? helpKey
          : (lim > 0 ? 'help.limitChars' : ''),
      helpParams: {'n': lim},
    );
FieldDef _ta(String k, String labelKey, [int lim = 0, String helpKey = '']) =>
    FieldDef(
      k,
      labelKey,
      'textarea',
      limit: lim,
      helpKey: helpKey.isNotEmpty
          ? helpKey
          : (lim > 0 ? 'help.limitChars' : ''),
      helpParams: {'n': lim},
    );
FieldDef _chips(String k, String labelKey, [int max = 0, String helpKey = '']) =>
    FieldDef(
      k,
      labelKey,
      'chips',
      maxItems: max,
      helpKey: helpKey,
      helpParams: {'n': max},
    );
FieldDef _sel(
  String k,
  String labelKey,
  List<(String, String)> o, [
  String helpKey = '',
]) => FieldDef(k, labelKey, 'select', options: o, helpKey: helpKey);
FieldDef _tog(String k, String labelKey, [String helpKey = '']) =>
    FieldDef(k, labelKey, 'toggle', helpKey: helpKey);
FieldDef _cover(List<String> r, [String helpKey = '']) => FieldDef(
  'cover',
  r.length > 1 ? 'field.coverDouyin' : 'field.coverRatio',
  'cover',
  ratios: r,
  helpKey: helpKey,
  labelParams: {'ratio': r.first.replaceAll('x', ':')},
);
FieldDef _thumb() => const FieldDef(
  'cover',
  'field.thumbnail',
  'cover',
  ratios: ['16x9'],
  labelParams: {'ratio': '16:9'},
);
FieldDef _sched() => const FieldDef(
  'schedule',
  'field.schedule',
  'datetime',
  helpKey: 'help.scheduleEmpty',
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

final Map<String, List<FieldDef>> platformFields = {
  'bilibili': [
    _t('title', 'field.title', 80),
    _sel('type', 'field.type', [
      ('', 'opt.keepDefault'),
      ('自制', 'opt.自制'),
      ('转载', 'opt.转载'),
    ], 'help.maybeNoType'),
    _sel('category', 'field.category', [
      ('', 'opt.keepBili'),
      for (final c in _biliCats) (c, 'cat.$c'),
    ] , 'help.keepRecommended'),
    _chips('tags', 'field.tags', 10, 'help.maxTagsEnter'),
    _ta('description', 'field.description'),
    _cover(['4x3']),
    _tog('declarations.ai_generated', 'field.declAi', 'help.aiDecl'),
    _sched(),
  ],
  'douyin': [
    _t('title', 'field.title', 55),
    _ta('description', 'field.description'),
    _chips('tags', 'field.topics', 0, 'help.topicsIntoDesc'),
    _cover(['4x3', '3x4'], 'help.coverBoth'),
    _tog('declarations.ai_generated', 'field.declAiDouyin', 'help.aiDecl'),
    _sel('save_permission', 'field.savePermission', [
      ('', 'opt.keepDefault'),
      ('允许保存', 'opt.允许保存'),
      ('不允许保存', 'opt.不允许保存'),
    ]),
    _tog('chapters', 'field.chapters'),
    _sched(),
  ],
  'xiaohongshu': [
    _t('title', 'field.title', 20),
    _ta('description', 'field.body'),
    _chips('tags', 'field.topics', 0, 'help.topicsIntoBody'),
    _tog('declarations.original', 'field.declOriginal'),
    _cover(['3x4']),
    _sched(),
  ],
  'shipinhao': [
    _t('short_title', 'field.shortTitle', 16, 'help.shortTitleRange'),
    _ta('description', 'field.description'),
    _chips('tags', 'field.topics', 0, 'help.topicsIntoDesc'),
    _cover(['3x4']),
    _tog('declarations.original', 'field.declOriginal'),
    _sched(),
  ],
  'kuaishou': [
    _t('title', 'field.titleDesc', 50),
    _chips('tags', 'field.topics', 0, 'help.topicsIntoKuaishou'),
    _cover(['3x4']),
    _tog('declarations.original', 'field.declOriginal'),
    _sched(),
  ],
  'weibo': [
    _ta('description', 'field.body', 2000),
    _chips('tags', 'field.topics', 0, 'help.topicsWeibo'),
    _cover(['16x9']),
    _sched(),
  ],
  'zhihu': [
    _t('title', 'field.title', 50),
    _ta('description', 'field.description'),
    _chips('tags', 'field.topics'),
    _cover(['16x9']),
  ],
  'xigua': [
    _t('title', 'field.title', 30),
    _ta('description', 'field.description'),
    _sel('category', 'field.category', [
      ('', 'opt.keepRecommended'),
      for (final c in _xiguaCats) (c, 'cat.$c'),
    ]),
    _chips('tags', 'field.tags', 0, 'help.enterToAdd'),
    _cover(['16x9']),
    _sched(),
  ],
  'youtube': [
    _t('title', 'field.title', 100),
    _ta('description', 'field.caption'),
    _chips('tags', 'field.tags', 0, 'help.enterToAdd'),
    _thumb(),
    _sel('privacy', 'field.privacy', [
      ('', 'opt.keepDefault'),
      ('公开', 'opt.公开'),
      ('不公开', 'opt.不公开'),
      ('私享', 'opt.私享'),
    ]),
    _sched(),
  ],
  'tiktok': [
    _ta('description', 'field.caption', 2200),
    _chips('tags', 'field.topics', 0, 'help.topicsIntoTiktok'),
    _cover(['3x4']),
    _sel('privacy', 'field.privacy', [
      ('', 'opt.keepDefault'),
      ('公开', 'opt.公开'),
      ('好友可见', 'opt.好友可见'),
      ('仅自己可见', 'opt.仅自己可见'),
    ]),
    _sched(),
  ],
  'x': [
    _ta('description', 'field.body', 280, 'help.xLimit'),
    _sched(),
  ],
  'instagram': [
    _ta('description', 'field.captionDesc', 2200),
    _chips('tags', 'field.topics', 0, 'help.topicsIntoCaption'),
    _cover(['3x4']),
  ],
  'facebook': [
    _t('title', 'field.title'),
    _ta('description', 'field.caption'),
    _cover(['3x4']),
    _sched(),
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

class PlatformResult {
  final PlatformDef platform;
  final List<StepResult> steps;
  final bool? opened; // upload page opened; null = not attempted yet
  const PlatformResult(this.platform, this.steps, {this.opened});
  bool get criticalFail => steps.any(
    (s) => s.status == 'fail' && criticalKinds.contains(s.step.kind),
  );
  // Status key; localize with S.t('status$statusKey').
  String get statusKey =>
      criticalFail || opened == false
          ? 'Failed'
          : (opened == true ? 'Opened' : 'Pending');
  PlatformResult withOpened(bool value) =>
      PlatformResult(platform, steps, opened: value);
}

class Readiness {
  final bool ready;
  final List<StepResult> issues;
  final String preview;
  final bool customized;
  const Readiness(this.ready, this.issues, this.preview, this.customized);
}
