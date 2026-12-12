import 'dart:convert';

import 'package:flutter/material.dart';

import 'fs_bridge.dart';
import 'l10n.dart';
import 'logic.dart';
import 'login_state.dart';
import 'models.dart';
import 'theme.dart' show Motion;

enum ThemeChoice { system, light, dark }

/// App version, kept in sync with pubspec.yaml `version:`.
const appVersion = '1.2.0';

class HistoryEntry {
  final DateTime at;
  final String kind; // fill / links
  final String episodeName;
  final String summary;
  const HistoryEntry(this.at, this.kind, this.episodeName, this.summary);
  Map<String, dynamic> toJson() => {
    'at': at.toIso8601String(),
    'kind': kind,
    'episode': episodeName,
    'summary': summary,
  };
  factory HistoryEntry.fromJson(Map<String, dynamic> j) => HistoryEntry(
    DateTime.tryParse('${j['at']}') ?? DateTime.now(),
    '${j['kind']}',
    '${j['episode']}',
    '${j['summary']}',
  );
}

class AppStore extends ChangeNotifier {
  final FsBridge fs;
  AppStore({FsBridge? fs}) : fs = fs ?? createFsBridge();

  // settings
  String localeCode = 'en'; // default English on first launch
  S get s => S.of(localeCode);
  ThemeChoice themeChoice = ThemeChoice.system;
  double glassTransparency = 1.0; // 0.45..1.3
  bool parallel = true;
  bool debugLog = true;
  String rootPath = '';
  String pythonPath = ''; // Python version folder, optional
  bool onboardingDone = false;
  bool needsOnboarding = false;
  // Diagnostics / Developer modes: off by default, persisted, and
  // gating everything extra — normal UI is unchanged while off.
  bool diagnosticsMode = false;
  bool developerMode = false;
  bool slowMotion = false; // developer only; see effectiveSlowMotion
  double glassBlurScale = 1; // developer glass tuning
  double glassSaturation = 1.25;
  double glassDevTransparency = 1;

  /// Slow motion only bites while Developer mode is on.
  bool get effectiveSlowMotion => developerMode && slowMotion;
  static const slowMotionFactor = 5.0;
  double get effectiveGlassBlurScale => developerMode ? glassBlurScale : 1;
  double get effectiveGlassSaturation => developerMode ? glassSaturation : 1.25;
  double get effectiveGlassDevTransparency =>
      developerMode ? glassDevTransparency : 1;

  void _applyMotionScale() {
    Motion.timeScale = effectiveSlowMotion ? slowMotionFactor : 1;
  }

  /// Timestamped verbose log line (Diagnostics panel + report).
  /// Callers must never log credentials or session data.
  void addLog(String message) {
    final now = DateTime.now();
    String two(int n) => n.toString().padLeft(2, '0');
    log.add('${two(now.hour)}:${two(now.minute)}:${two(now.second)} $message');
    if (log.length > 300) log.removeRange(0, log.length - 300);
  }

  void clearLog() {
    log.clear();
    notifyListeners();
  }

  final Map<String, LoginRecord> loginRecords = {};

  // data
  List<Episode> episodes = [];
  String? selectedEpisodeId;
  String selectedPlatformId = 'douyin';
  final Set<String> included = {
    for (final p in platforms)
      if (p.isDefault) p.id,
  };
  bool loading = true;
  String? loadError;
  // Example episodes loaded on demand from the empty state; never default.
  bool exampleLoaded = false;

  // drafts: platformId -> field values (unsaved edits for current episode)
  final Map<String, Map<String, dynamic>> drafts = {};
  // Bumped when drafts are discarded/saved/episode changes so text
  // field controllers remount with fresh values.
  int draftEpoch = 0;
  List<PlatformResult>? progress;
  bool progressIsLogin = false;
  final List<HistoryEntry> history = [];
  final List<String> log = [];

  Episode? get episode {
    for (final e in episodes) {
      if (e.id == selectedEpisodeId) return e;
    }
    return episodes.isEmpty ? null : episodes.first;
  }

  PlatformDef get platform => platformById[selectedPlatformId]!;

  Map<String, Readiness> get readiness {
    final ep = episode;
    if (ep == null) return const {};
    return platformReadiness(ep, effectiveMeta(), loc: s);
  }

  /// Episode meta with unsaved drafts merged as platform overrides,
  /// so readiness / fill / copy reflect what is on screen.
  Meta effectiveMeta() {
    final ep = episode!;
    if (drafts.isEmpty) return ep.meta;
    final meta = Map<String, dynamic>.from(ep.meta);
    final plats = <String, dynamic>{
      for (final e in ((ep.meta['platforms'] as Map?) ?? const {}).entries)
        '${e.key}': e.value is Map
            ? Map<String, dynamic>.from(e.value as Map)
            : e.value,
    };
    drafts.forEach((pid, values) {
      final override = plats[pid] is Map
          ? Map<String, dynamic>.from(plats[pid] as Map)
          : <String, dynamic>{};
      values.forEach((key, val) {
        if (key == 'cover') return;
        var v = val;
        if (key == 'chapters' && v is bool) v = v ? '智能生成' : '';
        if (key.contains('.')) {
          final parts = key.split('.');
          final sub = override[parts.first] is Map
              ? Map<String, dynamic>.from(override[parts.first] as Map)
              : <String, dynamic>{};
          sub[parts.last] = v;
          override[parts.first] = sub;
        } else if (listMetaKeys.contains(key)) {
          override[key] = cleanListFor(key, v);
        } else {
          override[key] = v;
        }
      });
      plats[pid] = override;
    });
    meta['platforms'] = plats;
    return meta;
  }

  ThemeMode get themeMode => switch (themeChoice) {
    ThemeChoice.system => ThemeMode.system,
    ThemeChoice.light => ThemeMode.light,
    ThemeChoice.dark => ThemeMode.dark,
  };

  Future<void> init() async {
    final savedLocale = await fs.readSetting('locale');
    final savedTheme = await fs.readSetting('theme');
    final savedRoot = await fs.readSetting('root');
    final savedOnboarding = await fs.readSetting('onboardingDone');
    // First launch = no settings at all. Existing users (any saved
    // setting) skip the setup wizard.
    final hadSettings = [
      savedLocale,
      savedTheme,
      savedRoot,
    ].any((v) => v != null && v.isNotEmpty);
    onboardingDone = savedOnboarding == 'true' || hadSettings;
    needsOnboarding = !onboardingDone;
    if (hadSettings && savedOnboarding != 'true') {
      fs.writeSetting('onboardingDone', 'true');
    }
    localeCode = S.of(savedLocale).code;
    themeChoice = switch (savedTheme) {
      'light' => ThemeChoice.light,
      'dark' => ThemeChoice.dark,
      _ => ThemeChoice.system,
    };
    glassTransparency =
        double.tryParse(await fs.readSetting('glass') ?? '') ?? 1.0;
    parallel = (await fs.readSetting('parallel')) != 'false';
    debugLog = (await fs.readSetting('debug')) != 'false';
    diagnosticsMode = (await fs.readSetting('diagMode')) == 'true';
    developerMode = (await fs.readSetting('devMode')) == 'true';
    slowMotion = (await fs.readSetting('slowMotion')) == 'true';
    glassBlurScale =
        double.tryParse(await fs.readSetting('glassBlur') ?? '') ?? 1;
    glassSaturation =
        double.tryParse(await fs.readSetting('glassSaturation') ?? '') ?? 1.25;
    glassDevTransparency =
        double.tryParse(await fs.readSetting('glassDevTransparency') ?? '') ??
        1;
    _applyMotionScale();
    if (diagnosticsMode) {
      addLog(
        'init version=$appVersion platform=${fs.platformLabel} '
        'locale=$localeCode desktop=${fs.isDesktop}',
      );
    }
    rootPath = savedRoot ?? '';
    pythonPath = await fs.readSetting('pythonPath') ?? '';
    loginRecords.addAll(
      decodeLoginRecords(await fs.readSetting('loginStates')),
    );
    final savedDefaults = await fs.readSetting('defaultPlatforms');
    if (savedDefaults != null && savedDefaults.isNotEmpty) {
      final ids = savedDefaults
          .split(',')
          .where((id) => platformById.containsKey(id));
      included
        ..clear()
        ..addAll(ids);
    }
    final hist = await fs.readSetting('history');
    if (hist != null) {
      try {
        for (final h in jsonDecode(hist) as List) {
          history.add(
            HistoryEntry.fromJson(Map<String, dynamic>.from(h as Map)),
          );
        }
      } catch (_) {}
    }
    await reload();
    // Screenshot hook: ?example=1 loads the example episodes.
    if (Uri.base.queryParameters['example'] == '1') {
      onboardingDone = true;
      needsOnboarding = false;
      await loadExample();
    }
  }

  Future<void> completeOnboarding({
    required Set<String> defaultPlatforms,
    required String enginePath,
  }) async {
    onboardingDone = true;
    needsOnboarding = false;
    included
      ..clear()
      ..addAll(defaultPlatforms);
    pythonPath = enginePath.trim();
    await fs.writeSetting('onboardingDone', 'true');
    await fs.writeSetting('defaultPlatforms', defaultPlatforms.join(','));
    await fs.writeSetting('pythonPath', pythonPath);
    notifyListeners();
  }

  void setPythonPath(String path) {
    pythonPath = path.trim();
    fs.writeSetting('pythonPath', pythonPath);
    notifyListeners();
  }

  // ---- sign-in state ----
  LoginStatus loginStatus(String platformId, {DateTime? now}) =>
      loginRecords[platformId]?.statusAt(now ?? DateTime.now()) ??
      LoginStatus.unknown;

  /// Selected platforms that are not confirmed signed in.
  List<String> get loginWarnings => loginWarningIds(included, loginRecords);

  void setLoginState(String platformId, bool loggedIn) {
    loginRecords[platformId] = LoginRecord(loggedIn, DateTime.now());
    fs.writeSetting('loginStates', encodeLoginRecords(loginRecords));
    notifyListeners();
  }

  /// Engine check for [ids]. Returns ids the engine could not decide
  /// (or all of them when no engine is configured/available), so the
  /// caller can fall back to the guided confirm dialog.
  Future<List<String>> checkLoginWithEngine(List<String> ids) async {
    if (ids.isEmpty) return const [];
    final result = await fs.checkLoginEngine(pythonPath, ids);
    if (result == null) return ids;
    final undecided = <String>[];
    for (final id in ids) {
      final verdict = result[id];
      if (verdict == null) {
        undecided.add(id);
      } else {
        loginRecords[id] = LoginRecord(verdict, DateTime.now());
      }
    }
    if (undecided.length < ids.length) {
      fs.writeSetting('loginStates', encodeLoginRecords(loginRecords));
      notifyListeners();
    }
    return undecided;
  }

  Future<void> reload() async {
    loading = true;
    notifyListeners();
    try {
      if (fs.isDesktop && rootPath.trim().isNotEmpty) {
        episodes = await fs.scan(rootPath);
        loadError = episodes.isEmpty ? s.t('noEpisodesTitle') : null;
      } else if (exampleLoaded) {
        episodes = await fs.demoEpisodes();
        loadError = null;
      } else {
        episodes = [];
        loadError = null;
      }
    } catch (e) {
      loadError = s.localizeError('err.scanFailed|$e');
      episodes = [];
    }
    if (episodes.every((e) => e.id != selectedEpisodeId)) {
      selectedEpisodeId = episodes.isEmpty ? null : episodes.first.id;
    }
    if (diagnosticsMode) {
      addLog(
        'reload root=${rootPath.isEmpty ? '(none)' : rootPath} '
        'example=$exampleLoaded episodes=${episodes.length} '
        'selected=${selectedEpisodeId ?? '(none)'}'
        '${loadError == null ? '' : ' error=$loadError'}',
      );
    }
    drafts.clear();
    draftEpoch++;
    loading = false;
    notifyListeners();
  }

  Future<void> loadExample() async {
    exampleLoaded = true;
    rootPath = '';
    selectedEpisodeId = null;
    await reload();
  }

  void selectEpisode(String id) {
    selectedEpisodeId = id;
    drafts.clear();
    draftEpoch++;
    progress = null;
    notifyListeners();
  }

  void selectPlatform(String id) {
    selectedPlatformId = id;
    notifyListeners();
  }

  void toggleIncluded(String id) {
    included.contains(id) ? included.remove(id) : included.add(id);
    notifyListeners();
  }

  void selectAll(bool all) {
    included
      ..clear()
      ..addAll(all ? platforms.map((p) => p.id) : const <String>[]);
    notifyListeners();
  }

  // ---- drafts / detail form values ----
  Map<String, dynamic> draftFor(String platformId) {
    return drafts.putIfAbsent(platformId, () {
      final ep = episode!;
      final resolved = resolveForPlatform(ep.meta, platformId);
      final values = <String, dynamic>{};
      for (final f in platformById[platformId]!.fields) {
        values[f.key] = fieldValueFromMeta(f, resolved);
      }
      return values;
    });
  }

  bool isDirty(String platformId) {
    final draft = drafts[platformId];
    if (draft == null || episode == null) return false;
    final resolved = resolveForPlatform(episode!.meta, platformId);
    for (final f in platformById[platformId]!.fields) {
      if (f.type == 'cover') continue;
      final orig = fieldValueFromMeta(f, resolved);
      if (!_deepEq(orig, draft[f.key])) return true;
    }
    return false;
  }

  bool _deepEq(dynamic a, dynamic b) {
    if (a is List && b is List) {
      return a.length == b.length &&
          List.generate(a.length, (i) => a[i] == b[i]).every((e) => e);
    }
    return a == b;
  }

  void setDraftValue(String platformId, String key, dynamic value) {
    draftFor(platformId)[key] = value;
    notifyListeners();
  }

  void discardDraft(String platformId) {
    drafts.remove(platformId);
    draftEpoch++;
    notifyListeners();
  }

  Future<String> saveDraft(String platformId) async {
    final ep = episode!;
    final draft = draftFor(platformId);
    final note = await fs.saveOverride(ep, platformId, draft);
    drafts.remove(platformId);
    draftEpoch++;
    notifyListeners();
    return note;
  }

  // ---- fill ----
  /// Real fill: check readiness per platform, open the upload page for
  /// platforms that are ready, report failures for the rest. Copy is
  /// copied from the progress card / detail; publish is never clicked.
  Future<List<PlatformResult>> runFill() async {
    final ep = episode!;
    final meta = effectiveMeta();
    final targets = platforms.where((p) => included.contains(p.id)).toList();
    // Diagnostics keeps history across runs; normal mode starts fresh.
    if (diagnosticsMode) {
      addLog(
        'fill episode=${ep.id} parallel=$parallel '
        'platforms=${targets.map((p) => p.id).join(',')}',
      );
    } else {
      log.clear();
    }
    Future<PlatformResult> one(PlatformDef p) async {
      final derived = derivePlatformResult(p.id, ep, meta, loc: s);
      if (derived.criticalFail) return derived;
      final opened = await fs.openUrl(p.uploadUrl);
      return derived.withOpened(opened);
    }

    final List<PlatformResult> results;
    if (parallel) {
      results = await Future.wait(targets.map(one));
    } else {
      results = [for (final p in targets) await one(p)];
    }
    for (final derived in results) {
      final p = derived.platform;
      if (derived.criticalFail) {
        log.add(s.t('log.notOpened', {'name': s.platformName(p.id)}));
      } else {
        log.add(
          s.t(derived.opened == true ? 'log.opened' : 'log.openFailed', {
            'name': s.platformName(p.id),
          }),
        );
      }
      if (diagnosticsMode) {
        addLog(
          '[${p.id}] url=${p.uploadUrl} opened=${derived.opened} '
          'criticalFail=${derived.criticalFail}',
        );
      }
      for (final st in derived.steps) {
        final mark = switch (st.status) {
          'done' => '✓',
          'skip' => '–',
          _ => '✗',
        };
        log.add(
          '[${s.platformName(p.id)}] $mark '
          '${s.t(st.step.labelKey, st.step.labelParams)}'
          '${st.note.isEmpty ? '' : ' · ${st.note}'}',
        );
      }
    }
    progress = results;
    progressIsLogin = false;
    _addHistory(
      HistoryEntry(
        DateTime.now(),
        'fill',
        ep.displayTitle,
        results
            .map(
              (r) =>
                  '${s.platformName(r.platform.id)}: ${s.t('status${r.statusKey}')}',
            )
            .join(s.t('joiner')),
      ),
    );
    notifyListeners();
    return results;
  }

  /// Sign-in: open selected platforms' upload pages to sign in there.
  /// Returns how many opened. Login state is not detected or faked.
  Future<int> openLoginPages() async {
    final ep = episode;
    final targets = platforms.where((p) => included.contains(p.id)).toList();
    if (targets.isEmpty) return 0;
    if (diagnosticsMode) {
      addLog('login-pages platforms=${targets.map((p) => p.id).join(',')}');
    } else {
      log.clear();
    }
    Future<bool> one(PlatformDef p) async {
      final opened = await fs.openUrl(p.uploadUrl);
      log.add(
        s.t(opened ? 'log.opened' : 'log.openFailed', {
          'name': s.platformName(p.id),
        }),
      );
      return opened;
    }

    final List<bool> opened;
    if (parallel) {
      opened = await Future.wait(targets.map(one));
    } else {
      opened = [for (final p in targets) await one(p)];
    }
    final count = opened.where((o) => o).length;
    if (ep != null) {
      _addHistory(
        HistoryEntry(
          DateTime.now(),
          'login',
          ep.displayTitle,
          s.t('history.openPages', {
            'names': targets
                .map((p) => s.platformName(p.id))
                .join(s.t('joiner')),
          }),
        ),
      );
    }
    notifyListeners();
    return count;
  }

  void closeProgress() {
    progress = null;
    notifyListeners();
  }

  void _addHistory(HistoryEntry e) {
    history.insert(0, e);
    if (history.length > 50) history.removeRange(50, history.length);
    fs.writeSetting(
      'history',
      jsonEncode(history.map((h) => h.toJson()).toList()),
    );
  }

  void recordLinks(Episode ep, int count) {
    _addHistory(
      HistoryEntry(
        DateTime.now(),
        'links',
        ep.displayTitle,
        s.t('history.nLinks', {'n': count}),
      ),
    );
    notifyListeners();
  }

  // ---- settings setters (persisted) ----
  void setLocale(String code) {
    localeCode = S.of(code).code;
    fs.writeSetting('locale', localeCode);
    notifyListeners();
  }

  void setTheme(ThemeChoice c) {
    themeChoice = c;
    fs.writeSetting('theme', c.name);
    notifyListeners();
  }

  void setGlass(double v) {
    glassTransparency = v;
    fs.writeSetting('glass', '$v');
    notifyListeners();
  }

  void setParallel(bool v) {
    parallel = v;
    fs.writeSetting('parallel', '$v');
    notifyListeners();
  }

  void setDebugLog(bool v) {
    debugLog = v;
    fs.writeSetting('debug', '$v');
    notifyListeners();
  }

  void setDiagnosticsMode(bool v) {
    diagnosticsMode = v;
    fs.writeSetting('diagMode', '$v');
    if (v) {
      addLog(
        'diagnostics on version=$appVersion platform=${fs.platformLabel} '
        'locale=$localeCode theme=${themeChoice.name} '
        'episodes=${episodes.length}',
      );
    }
    notifyListeners();
  }

  void setDeveloperMode(bool v) {
    developerMode = v;
    fs.writeSetting('devMode', '$v');
    _applyMotionScale();
    if (diagnosticsMode) addLog('developer mode ${v ? 'on' : 'off'}');
    notifyListeners();
  }

  void setSlowMotion(bool v) {
    slowMotion = v;
    fs.writeSetting('slowMotion', '$v');
    _applyMotionScale();
    notifyListeners();
  }

  void setGlassBlurScale(double v) {
    glassBlurScale = v;
    fs.writeSetting('glassBlur', '$v');
    notifyListeners();
  }

  void setGlassSaturation(double v) {
    glassSaturation = v;
    fs.writeSetting('glassSaturation', '$v');
    notifyListeners();
  }

  void setGlassDevTransparency(double v) {
    glassDevTransparency = v;
    fs.writeSetting('glassDevTransparency', '$v');
    notifyListeners();
  }

  void resetGlassTuning() {
    glassBlurScale = 1;
    glassSaturation = 1.25;
    glassDevTransparency = 1;
    fs.writeSetting('glassBlur', '1');
    fs.writeSetting('glassSaturation', '1.25');
    fs.writeSetting('glassDevTransparency', '1');
    notifyListeners();
  }

  /// Developer: forget that onboarding ran (the wizard itself is
  /// shown by the caller; closing it leaves first-run pending).
  Future<void> resetOnboarding() async {
    onboardingDone = false;
    needsOnboarding = true;
    await fs.writeSetting('onboardingDone', 'false');
    if (diagnosticsMode) addLog('onboarding reset');
    notifyListeners();
  }

  /// Developer: clear history, sign-in records, drafts and the log.
  /// Settings (including these modes) and episode files stay.
  Future<void> clearLocalState() async {
    history.clear();
    loginRecords.clear();
    drafts.clear();
    draftEpoch++;
    progress = null;
    log.clear();
    await fs.clearSetting('history');
    await fs.clearSetting('loginStates');
    notifyListeners();
  }

  /// Diagnostics: probe every platform entry URL (13), reporting
  /// each result as it lands via [onResult].
  Future<Map<String, ReachResult>> checkPlatformUrls({
    Duration timeout = const Duration(seconds: 6),
    void Function(String platformId, ReachResult result)? onResult,
  }) async {
    final results = <String, ReachResult>{};
    await Future.wait([
      for (final p in platforms)
        fs.checkUrl(p.uploadUrl, timeout).then((r) {
          results[p.id] = r;
          onResult?.call(p.id, r);
          if (diagnosticsMode) {
            addLog(
              'reach ${p.id} ok=${r.ok} status=${r.statusCode} '
              'ms=${r.elapsedMs}${r.timedOut ? ' timeout' : ''}',
            );
          }
        }),
    ]);
    if (diagnosticsMode) notifyListeners();
    return results;
  }

  /// Developer: save raw publish.json for the selected episode.
  /// Invalid JSON throws [FormatException] and writes nothing.
  Future<void> saveRawPublishJson(String rawText) async {
    final ep = episode;
    if (ep == null) throw StateError('no episode selected');
    final check = validatePublishJsonText(rawText);
    if (check.error != null) {
      throw FormatException(check.error!);
    }
    await fs.writePublishJson(ep, rawText);
    drafts.clear();
    draftEpoch++;
    if (diagnosticsMode) addLog('publish.json saved episode=${ep.id}');
    notifyListeners();
  }

  Future<void> setRoot(String path) async {
    if (path.trim().isNotEmpty) exampleLoaded = false;
    rootPath = path;
    await fs.writeSetting('root', path);
    await reload();
  }
}

/// Extract a form field's current value from resolved metadata.
dynamic fieldValueFromMeta(FieldDef f, Meta resolved) {
  switch (f.type) {
    case 'chips':
      return cleanListFor(f.key, resolved[f.key]);
    case 'toggle':
      if (f.key == 'chapters') {
        return '${resolved['chapters'] ?? ''}'.trim().isNotEmpty;
      }
      if (f.key.startsWith('declarations.')) {
        final decl = (resolved['declarations'] as Map?) ?? const {};
        return asBool(decl[f.key.split('.').last]);
      }
      return asBool(resolved[f.key]);
    case 'datetime':
      return resolved['schedule']?.toString() ?? '';
    case 'cover':
      return null;
    default:
      return '${resolved[f.key] ?? ''}';
  }
}
