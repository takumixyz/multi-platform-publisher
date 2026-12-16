import 'dart:async';
import 'dart:convert';

import 'package:flutter/material.dart';

import 'engine_fill.dart';
import 'fs_bridge.dart';
import 'l10n.dart';
import 'logic.dart';
import 'login_state.dart';
import 'models.dart';
import 'theme.dart' show Motion;

enum ThemeChoice { system, light, dark }

/// App version; base numeric X.Y.Z stays in sync with pubspec.yaml `version:`.
const appVersion = '0.1.3';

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
  String browserEngine = 'camoucat';
  String camoucatIdentity = 'passthrough';
  String pacing = 'safe';
  String cdpUrl = '';
  bool autoResume = false;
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

  /// After a full wipe nothing is persisted again this session:
  /// settings changes stay in memory until the next launch.
  bool persistenceSuspended = false;

  Future<void> _persist(String key, String value) async {
    if (persistenceSuspended) return;
    await fs.writeSetting(key, value);
  }

  Future<void> _clearPersisted(String key) async {
    if (persistenceSuspended) return;
    await fs.clearSetting(key);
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
  String? activeEngineRunId;
  bool fillRunning = false;
  bool fillUsedEngine = false;
  int _fillPollEpoch = 0;
  int _wipeEpoch = 0;
  int get wipeEpoch => _wipeEpoch;
  int _browserStatusSeq = 0;
  int _browserSyncSeq = 0;
  int _loginCheckSeq = 0;
  bool workspaceSwitching = false;
  BrowserStatusSnapshot? browserStatus;
  bool browserStatusLoading = false;
  bool browserInstalling = false;
  String? browserInstallError;
  final List<String> browserInstallLog = [];
  int _installPollEpoch = 0;
  String activeEffectiveEngine = '';
  String activeFallbackReason = '';
  final List<HistoryEntry> history = [];
  final List<String> log = [];

  BrowserSettingsData get browserSettings => BrowserSettingsData(
    engine: browserEngine,
    identity: camoucatIdentity,
    pacing: pacing,
    cdpUrl: cdpUrl,
    autoResume: autoResume,
  );

  bool get cdpUrlValid => isLoopbackCdpUrl(cdpUrl);

  Episode? get episode {
    for (final e in episodes) {
      if (e.id == selectedEpisodeId) return e;
    }
    return episodes.isEmpty ? null : episodes.first;
  }

  PlatformDef get platform => platformById[selectedPlatformId]!;

  final ValueNotifier<int> _appShellVersion = ValueNotifier<int>(0);
  Listenable get appShellListenable => _appShellVersion;
  void _notifyAppShell() => _appShellVersion.value++;

  int _draftVersion = 0;
  Episode? _cachedMetaEp;
  Meta? _cachedMetaSrc;
  int _cachedMetaDraftVer = -1;
  Meta? _cachedEffectiveMeta;

  Episode? _cachedReadyEp;
  Meta? _cachedReadyMeta;
  String _cachedReadyLocale = '';
  int _cachedReadyDraftVer = -1;
  DateTime? _cachedReadyAt;
  Map<String, Readiness>? _cachedReadiness;

  bool _disposed = false;
  bool get isDisposed => _disposed;

  @override
  void dispose() {
    _disposed = true;
    _appShellVersion.dispose();
    super.dispose();
  }

  Map<String, Readiness> get readiness {
    final ep = episode;
    if (ep == null) return const {};
    final now = DateTime.now();
    final cached = _cachedReadiness;
    if (cached != null &&
        identical(_cachedReadyEp, ep) &&
        identical(_cachedReadyMeta, ep.meta) &&
        _cachedReadyLocale == localeCode &&
        _cachedReadyDraftVer == _draftVersion &&
        _cachedReadyAt != null &&
        now.difference(_cachedReadyAt!) < const Duration(seconds: 5)) {
      return cached;
    }
    final computed = platformReadiness(ep, effectiveMeta(), now: now, loc: s);
    _cachedReadyEp = ep;
    _cachedReadyMeta = ep.meta;
    _cachedReadyLocale = localeCode;
    _cachedReadyDraftVer = _draftVersion;
    _cachedReadyAt = now;
    _cachedReadiness = computed;
    return computed;
  }

  /// Episode meta with unsaved drafts merged as platform overrides,
  /// so readiness / fill / copy reflect what is on screen.
  Meta effectiveMeta() {
    final ep = episode!;
    if (drafts.isEmpty) return ep.meta;
    final cached = _cachedEffectiveMeta;
    if (cached != null &&
        identical(_cachedMetaEp, ep) &&
        identical(_cachedMetaSrc, ep.meta) &&
        _cachedMetaDraftVer == _draftVersion) {
      return cached;
    }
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
    _cachedMetaEp = ep;
    _cachedMetaSrc = ep.meta;
    _cachedMetaDraftVer = _draftVersion;
    _cachedEffectiveMeta = meta;
    return meta;
  }

  ThemeMode get themeMode => switch (themeChoice) {
    ThemeChoice.system => ThemeMode.system,
    ThemeChoice.light => ThemeMode.light,
    ThemeChoice.dark => ThemeMode.dark,
  };

  /// Fast settings bootstrap (safe to await before first frame).
  Future<void> loadSettings() async {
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
    final isExampleQuery = Uri.base.queryParameters['example'] == '1';
    onboardingDone = savedOnboarding == 'true' || hadSettings || isExampleQuery;
    needsOnboarding = !onboardingDone;
    if (hadSettings && savedOnboarding != 'true') {
      _persist('onboardingDone', 'true');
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
    browserEngine = normalizeBrowserEngine(
      await fs.readSetting('browserEngine'),
    );
    camoucatIdentity = normalizeCamoucatIdentity(
      await fs.readSetting('camoucatIdentity'),
    );
    pacing = normalizePacing(await fs.readSetting('pacing'));
    final savedCdp = (await fs.readSetting('cdpUrl') ?? '').trim();
    cdpUrl = isLoopbackCdpUrl(savedCdp) ? savedCdp : '';
    autoResume = (await fs.readSetting('autoResume')) == 'true';
    loginRecords
      ..clear()
      ..addAll(decodeLoginRecords(await fs.readSetting('loginStates')));
    final savedDefaults = await fs.readSetting('defaultPlatforms');
    if (savedDefaults != null && savedDefaults.isNotEmpty) {
      final ids = savedDefaults
          .split(',')
          .where((id) => platformById.containsKey(id));
      included
        ..clear()
        ..addAll(ids);
    }
    history.clear();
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
    _notifyAppShell();
    notifyListeners();
  }

  /// Restore folder bookmarks and scan workspace after first frame is painted.
  Future<void> loadInitialEpisodes() async {
    if (rootPath.trim().isNotEmpty) {
      await fs.restoreFolderAccess(rootPath);
    }
    if (pythonPath.trim().isNotEmpty) {
      await fs.restoreFolderAccess(pythonPath);
    }
    // Screenshot hook: ?example=1 loads the example episodes.
    if (Uri.base.queryParameters['example'] == '1') {
      onboardingDone = true;
      needsOnboarding = false;
      await loadExample();
    } else {
      await reload();
    }
  }

  Future<void> init() async {
    await loadSettings();
    await loadInitialEpisodes();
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
    await _persist('onboardingDone', 'true');
    await _persist('defaultPlatforms', defaultPlatforms.join(','));
    await _persist('pythonPath', pythonPath);
    notifyListeners();
  }

  void setPythonPath(String path) {
    final next = path.trim();
    if (next == pythonPath) return;
    pythonPath = next;
    _browserStatusSeq++;
    _browserSyncSeq++;
    _loginCheckSeq++;
    browserStatus = null;
    browserStatusLoading = false;
    unawaited(fs.disposeEngine());
    _persist('pythonPath', pythonPath);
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
    _persist('loginStates', encodeLoginRecords(loginRecords));
    notifyListeners();
  }

  /// Engine check for [ids]. Returns ids the engine could not decide
  /// (or all of them when no engine is configured/available), so the
  /// caller can fall back to the guided confirm dialog.
  Future<List<String>> checkLoginWithEngine(List<String> ids) async {
    if (ids.isEmpty) return const [];
    final seq = ++_loginCheckSeq;
    final wipe = _wipeEpoch;
    final result = await fs.checkLoginEngine(pythonPath, ids);
    if (seq != _loginCheckSeq || wipe != _wipeEpoch) return const [];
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
      _persist('loginStates', encodeLoginRecords(loginRecords));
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
    _draftVersion++;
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
    _draftVersion++;
    _fillPollEpoch++;
    fillRunning = false;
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
    _draftVersion++;
    notifyListeners();
  }

  void discardDraft(String platformId) {
    drafts.remove(platformId);
    draftEpoch++;
    _draftVersion++;
    notifyListeners();
  }

  Future<String> saveDraft(String platformId) async {
    final ep = episode!;
    final draft = draftFor(platformId);
    final note = await fs.saveOverride(ep, platformId, draft);
    drafts.remove(platformId);
    draftEpoch++;
    _draftVersion++;
    notifyListeners();
    return note;
  }

  List<PlatformResult> _failStuckCards(
    List<PlatformResult> cards,
    String reason,
  ) {
    return [
      for (final r in cards)
        if (r.statusKey == 'Running')
          PlatformResult(
            r.platform,
            r.steps.isNotEmpty
                ? r.steps
                : [
                    StepResult(
                      const StepDef('engine', 'statusFailed', kind: 'env'),
                      'fail',
                      reason,
                    ),
                  ],
            opened: false,
            engineStatusKey: 'Failed',
            viaEngine: r.viaEngine,
            challenge: r.challenge,
          )
        else
          r,
    ];
  }

  bool _fillStarting = false;

  // ---- fill ----
  /// Real fill: when the Python engine path is configured (desktop + real
  /// folder) and Playwright is installed, launch the resident Playwright sidecar
  /// and stream per-step results into [progress]. Falls back cleanly to opening
  /// upload pages + copy-text when Python/Playwright is unavailable or on
  /// example data. Publish is never clicked.
  Future<List<PlatformResult>> runFill({VoidCallback? onStarted}) async {
    if (fillRunning || _fillStarting) return progress ?? const [];
    final ep = episode;
    if (ep == null) return const [];
    _fillStarting = true;
    final startEpoch = _fillPollEpoch;
    final startWipe = _wipeEpoch;
    final startSelectedId = selectedEpisodeId;
    final startEpId = ep.id;
    bool aborted() =>
        startEpoch != _fillPollEpoch ||
        startWipe != _wipeEpoch ||
        selectedEpisodeId != startSelectedId ||
        episode?.id != startEpId;
    try {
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
      activeEngineRunId = null;
      fillRunning = false;
      fillUsedEngine = false;
      activeEffectiveEngine = '';
      activeFallbackReason = '';

      final canUseEngine =
          fs.isDesktop &&
          pythonPath.trim().isNotEmpty &&
          rootPath.trim().isNotEmpty &&
          !ep.path.startsWith('示例数据') &&
          targets.isNotEmpty;
      if (canUseEngine) {
        final start = await fs.startEngineFill(
          engineDir: pythonPath.trim(),
          rootPath: rootPath,
          episodeId: ep.id,
          platformIds: [for (final p in targets) p.id],
          parallel: parallel,
          debug: debugLog,
          lang: engineLanguageCode(localeCode),
          meta: meta,
          browser: browserSettings.toFillOverrideJson(),
        );
        if (aborted()) return const [];
        if (start != null && start.ok) {
          activeEngineRunId = start.runId;
          fillRunning = true;
          fillUsedEngine = true;
          progressIsLogin = false;
          progress = [
            for (final p in targets)
              PlatformResult(
                p,
                const [],
                opened: true,
                engineStatusKey: 'Running',
                viaEngine: true,
              ),
          ];
          notifyListeners();
          onStarted?.call();
          _fillStarting = false;
          return await _pollEngineRun(start.runId, ep);
        }
        final reason = (start?.error ?? '').trim().isNotEmpty
            ? start!.error!.trim()
            : 'engine unreachable';
        log.add(s.t('engineFallback', {'reason': reason}));
        if (diagnosticsMode) {
          addLog('engine fallback: $reason');
        }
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
      if (aborted()) return const [];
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
    } finally {
      _fillStarting = false;
    }
  }

  Future<List<PlatformResult>> _pollEngineRun(
    String runId,
    Episode ep, {
    bool recordHistory = true,
  }) async {
    final epoch = ++_fillPollEpoch;
    final preRunLog = List<String>.from(log);
    var consecutiveNulls = 0;
    for (var i = 0; i < 3000; i++) {
      if (progress == null || epoch != _fillPollEpoch) {
        return progress ?? const [];
      }
      final snap = await fs.pollEngineRun(runId);
      if (progress == null || epoch != _fillPollEpoch) {
        return progress ?? const [];
      }
      if (snap == null) {
        consecutiveNulls++;
        if (consecutiveNulls >= 5) {
          fillRunning = false;
          const reason = 'engine_disconnected';
          log.add('Engine sidecar disconnected while polling fill status.');
          if (progress != null) {
            progress = _failStuckCards(progress!, reason);
          }
          notifyListeners();
          return progress ?? const [];
        }
        await Future<void>.delayed(const Duration(milliseconds: 600));
        continue;
      }
      consecutiveNulls = 0;
      log
        ..clear()
        ..addAll(preRunLog)
        ..addAll(snap.log);
      if (log.length > 300) {
        log.removeRange(0, log.length - 300);
      }
      if (snap.effectiveEngine.isNotEmpty) {
        activeEffectiveEngine = snap.effectiveEngine;
        activeFallbackReason = snap.fallbackReason;
      }
      if (snap.platforms.isNotEmpty) {
        progress = snap.platforms;
      }
      if (!snap.isRunning) {
        fillRunning = false;
        if (snap.isError) {
          final errMsg = (snap.error ?? '').trim().isNotEmpty
              ? snap.error!.trim()
              : 'engine_error';
          if (log.isEmpty || !log.last.contains(errMsg)) {
            log.add(errMsg);
          }
          if (progress != null) {
            progress = _failStuckCards(progress!, errMsg);
          }
        }
        final finalResults = progress ?? snap.platforms;
        if (recordHistory && finalResults.isNotEmpty) {
          _addHistory(
            HistoryEntry(
              DateTime.now(),
              'fill',
              ep.displayTitle,
              finalResults
                  .map(
                    (r) =>
                        '${s.platformName(r.platform.id)}: ${s.t('status${r.statusKey}')}',
                  )
                  .join(s.t('joiner')),
            ),
          );
        }
        notifyListeners();
        return finalResults;
      }
      notifyListeners();
      await Future<void>.delayed(const Duration(milliseconds: 600));
    }
    fillRunning = false;
    if (progress != null) {
      progress = _failStuckCards(progress!, 'timeout');
    }
    notifyListeners();
    return progress ?? const [];
  }

  /// Retry one platform inside the active Python engine fill run.
  Future<bool> retryEnginePlatform(String platformId) async {
    final runId = activeEngineRunId;
    final ep = episode;
    if (runId == null || runId.isEmpty || ep == null) return false;
    final ok = await fs.retryEnginePlatform(
      runId,
      platformId,
      engineLanguageCode(localeCode),
    );
    if (!ok) return false;
    // If the user closed the progress sheet or switched runs while the retry
    // POST was in flight, do not leave fillRunning stuck true.
    final cur = progress;
    if (activeEngineRunId != runId || cur == null) {
      fillRunning = false;
      notifyListeners();
      return false;
    }
    fillRunning = true;
    progress = [
      for (final r in cur)
        if (r.platform.id == platformId)
          PlatformResult(
            r.platform,
            const [],
            opened: true,
            engineStatusKey: 'Running',
            viaEngine: true,
          )
        else
          r,
    ];
    notifyListeners();
    unawaited(
      _pollEngineRun(runId, ep, recordHistory: false).catchError((_) {
        fillRunning = false;
        if (progress != null) {
          progress = _failStuckCards(progress!, 'engine_disconnected');
        }
        notifyListeners();
        return progress ?? const <PlatformResult>[];
      }),
    );
    return true;
  }

  /// Bring an opened platform tab in the Python/Playwright browser to front.
  Future<String?> viewEnginePlatform(String platformId) =>
      fs.viewEnginePlatform(platformId, engineLanguageCode(localeCode));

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
    _fillPollEpoch++;
    fillRunning = false;
    progress = null;
    notifyListeners();
  }

  void _addHistory(HistoryEntry e) {
    history.insert(0, e);
    if (history.length > 50) history.removeRange(50, history.length);
    _persist('history', jsonEncode(history.map((h) => h.toJson()).toList()));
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
    _persist('locale', localeCode);
    _notifyAppShell();
    notifyListeners();
  }

  void setTheme(ThemeChoice c) {
    themeChoice = c;
    _persist('theme', c.name);
    _notifyAppShell();
    notifyListeners();
  }

  void setGlass(double v, {bool persist = true}) {
    glassTransparency = v;
    if (persist) _persist('glass', '$v');
    _notifyAppShell();
    notifyListeners();
  }

  void setParallel(bool v) {
    parallel = v;
    _persist('parallel', '$v');
    notifyListeners();
  }

  void setDebugLog(bool v) {
    debugLog = v;
    _persist('debug', '$v');
    notifyListeners();
  }

  // ---- browser engine & anti-fingerprint settings (C1 / C7 / C8) ----
  Future<BrowserStatusSnapshot?> refreshBrowserStatus() async {
    final seq = ++_browserStatusSeq;
    final wipe = _wipeEpoch;
    final dir = pythonPath.trim();
    if (!fs.isDesktop || dir.isEmpty) {
      browserStatus = null;
      browserStatusLoading = false;
      notifyListeners();
      return null;
    }
    browserStatusLoading = true;
    notifyListeners();
    try {
      final snap = await fs.fetchBrowserStatus(dir, rootPath: rootPath);
      if (seq != _browserStatusSeq || wipe != _wipeEpoch) return null;
      browserStatus = snap;
      if (snap != null && snap.effectiveEngine.isNotEmpty) {
        activeEffectiveEngine = snap.effectiveEngine;
        activeFallbackReason = snap.fallbackReason;
      }
      return snap;
    } finally {
      if (seq == _browserStatusSeq && wipe == _wipeEpoch) {
        browserStatusLoading = false;
        notifyListeners();
      }
    }
  }

  Future<BrowserSaveResult?> _syncBrowserSettings({
    bool includeAutoResume = false,
    bool acceptRisk = false,
  }) async {
    final seq = ++_browserSyncSeq;
    final wipe = _wipeEpoch;
    final dir = pythonPath.trim();
    if (!fs.isDesktop || dir.isEmpty) return null;
    if (browserEngine == 'cdp' && !isLoopbackCdpUrl(cdpUrl)) {
      return const BrowserSaveResult(ok: false, error: 'cdp_not_loopback');
    }
    final res = await fs.saveBrowserSettings(
      dir,
      browserSettings,
      includeAutoResume: includeAutoResume,
      acceptRisk: acceptRisk,
      rootPath: rootPath,
    );
    if (seq != _browserSyncSeq || wipe != _wipeEpoch) return null;
    if (res != null && res.ok && res.status != null) {
      browserStatus = res.status;
      if (res.status!.effectiveEngine.isNotEmpty) {
        activeEffectiveEngine = res.status!.effectiveEngine;
        activeFallbackReason = res.status!.fallbackReason;
      }
      notifyListeners();
    }
    return res;
  }

  Future<BrowserSaveResult?> setBrowserEngine(String v) async {
    browserEngine = normalizeBrowserEngine(v);
    if (browserEngine != 'cdp' && !isLoopbackCdpUrl(cdpUrl)) {
      cdpUrl = '';
    }
    _persist('browserEngine', browserEngine);
    notifyListeners();
    return _syncBrowserSettings();
  }

  Future<BrowserSaveResult?> setCamoucatIdentity(String v) async {
    camoucatIdentity = normalizeCamoucatIdentity(v);
    _persist('camoucatIdentity', camoucatIdentity);
    notifyListeners();
    return _syncBrowserSettings();
  }

  Future<BrowserSaveResult?> setPacing(String v) async {
    pacing = normalizePacing(v);
    _persist('pacing', pacing);
    notifyListeners();
    return _syncBrowserSettings();
  }

  Future<BrowserSaveResult?> setCdpUrl(String v) async {
    final trimmed = v.trim();
    cdpUrl = trimmed;
    if (!isLoopbackCdpUrl(trimmed)) {
      _browserSyncSeq++;
      notifyListeners();
      return const BrowserSaveResult(ok: false, error: 'cdp_not_loopback');
    }
    _persist('cdpUrl', cdpUrl);
    notifyListeners();
    return _syncBrowserSettings();
  }

  /// C8: enabling auto-resume requires explicit risk acceptance (`acceptRisk: true`).
  Future<BrowserSaveResult?> setAutoResume(
    bool v, {
    bool acceptRisk = false,
  }) async {
    if (v && !acceptRisk) {
      return const BrowserSaveResult(ok: false, error: 'risk_not_accepted');
    }
    final wipe = _wipeEpoch;
    final prev = autoResume;
    autoResume = v;
    notifyListeners();
    final res = await _syncBrowserSettings(
      includeAutoResume: true,
      acceptRisk: v && acceptRisk,
    );
    if (wipe != _wipeEpoch) return null;
    if (res != null && !res.ok) {
      autoResume = prev;
      notifyListeners();
      return res;
    }
    _persist('autoResume', '$autoResume');
    return res;
  }

  /// One-click Camoucat installer (C7): ensures sidecar is running, starts
  /// `POST /api/browser/install`, streams logs from `GET /api/run?id=...`,
  /// and refreshes `GET /api/browser` upon completion.
  Future<bool> installCamoucat() async {
    if (browserInstalling) return false;
    final dir = pythonPath.trim();
    if (!fs.isDesktop || dir.isEmpty) {
      browserInstallError = 'engine_not_configured';
      notifyListeners();
      return false;
    }
    final epoch = ++_installPollEpoch;
    browserInstalling = true;
    browserInstallError = null;
    browserInstallLog.clear();
    notifyListeners();
    try {
      final start = await fs.startBrowserInstall(
        dir,
        target: 'camoucat',
        rootPath: rootPath,
      );
      if (epoch != _installPollEpoch) return false;
      if (start == null || !start.ok) {
        browserInstallError = (start?.error ?? '').trim().isNotEmpty
            ? start!.error!.trim()
            : 'engine unreachable';
        browserInstalling = false;
        notifyListeners();
        return false;
      }
      var consecutiveNulls = 0;
      for (var i = 0; i < 1500; i++) {
        if (epoch != _installPollEpoch) return false;
        final snap = await fs.pollEngineRun(start.runId);
        if (epoch != _installPollEpoch) return false;
        if (snap == null) {
          consecutiveNulls++;
          if (consecutiveNulls >= 5) {
            browserInstalling = false;
            browserInstallError = 'engine_disconnected';
            notifyListeners();
            return false;
          }
          await Future<void>.delayed(const Duration(milliseconds: 600));
          continue;
        }
        consecutiveNulls = 0;
        browserInstallLog
          ..clear()
          ..addAll(snap.log);
        if (browserInstallLog.length > 300) {
          browserInstallLog.removeRange(0, browserInstallLog.length - 300);
        }
        if (!snap.isRunning) {
          browserInstalling = false;
          if (snap.isError) {
            browserInstallError = snap.error ?? 'install_failed';
          }
          notifyListeners();
          await refreshBrowserStatus();
          return !snap.isError;
        }
        notifyListeners();
        await Future<void>.delayed(const Duration(milliseconds: 600));
      }
      browserInstalling = false;
      browserInstallError = 'timeout';
      notifyListeners();
      await refreshBrowserStatus();
      return false;
    } catch (e) {
      browserInstalling = false;
      browserInstallError = '$e';
      notifyListeners();
      return false;
    }
  }

  void setDiagnosticsMode(bool v) {
    diagnosticsMode = v;
    _persist('diagMode', '$v');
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
    _persist('devMode', '$v');
    _applyMotionScale();
    if (diagnosticsMode) addLog('developer mode ${v ? 'on' : 'off'}');
    _notifyAppShell();
    notifyListeners();
  }

  void setSlowMotion(bool v) {
    slowMotion = v;
    _persist('slowMotion', '$v');
    _applyMotionScale();
    _notifyAppShell();
    notifyListeners();
  }

  void setGlassBlurScale(double v, {bool persist = true}) {
    glassBlurScale = v;
    if (persist) _persist('glassBlur', '$v');
    _notifyAppShell();
    notifyListeners();
  }

  void setGlassSaturation(double v, {bool persist = true}) {
    glassSaturation = v;
    if (persist) _persist('glassSaturation', '$v');
    _notifyAppShell();
    notifyListeners();
  }

  void setGlassDevTransparency(double v, {bool persist = true}) {
    glassDevTransparency = v;
    if (persist) _persist('glassDevTransparency', '$v');
    _notifyAppShell();
    notifyListeners();
  }

  void resetGlassTuning() {
    glassBlurScale = 1;
    glassSaturation = 1.25;
    glassDevTransparency = 1;
    _persist('glassBlur', '1');
    _persist('glassSaturation', '1.25');
    _persist('glassDevTransparency', '1');
    _notifyAppShell();
    notifyListeners();
  }

  /// Developer: forget that onboarding ran (the wizard itself is
  /// shown by the caller; closing it leaves first-run pending).
  Future<void> resetOnboarding() async {
    onboardingDone = false;
    needsOnboarding = true;
    await _persist('onboardingDone', 'false');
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
    _draftVersion++;
    _fillPollEpoch++;
    _loginCheckSeq++;
    fillRunning = false;
    progress = null;
    log.clear();
    await _clearPersisted('history');
    await _clearPersisted('loginStates');
    notifyListeners();
  }

  /// Settings → Uninstall: clear caches/logs only (snapshots,
  /// diagnostics exports, in-memory log). User data stays.
  Future<RemovalResult> clearCachesAndLogs() async {
    final result = await fs.clearCachesAndLogs();
    log.clear();
    notifyListeners();
    return result;
  }

  /// Settings → Uninstall: remove app data. [keepUserData] is the
  /// confirmation checkbox (checked by default — see
  /// [defaultKeepUserData]): true removes caches/logs only; false
  /// wipes settings, sign-in records, history, engine config and
  /// browser profile, resets in-memory state to first-run, and
  /// suspends persistence so nothing is written back this session.
  /// Episode folders are never touched.
  Future<RemovalResult> removeAppData({required bool keepUserData}) async {
    final result = await fs.removeAppData(
      keepUserData: keepUserData,
      rootPath: rootPath,
    );
    log.clear();
    if (!keepUserData) {
      _wipeEpoch++;
      _fillPollEpoch++;
      _installPollEpoch++;
      _browserStatusSeq++;
      _browserSyncSeq++;
      _loginCheckSeq++;
      activeEngineRunId = null;
      fillRunning = false;
      fillUsedEngine = false;
      browserStatus = null;
      browserStatusLoading = false;
      browserInstalling = false;
      browserInstallError = null;
      browserInstallLog.clear();
      activeEffectiveEngine = '';
      activeFallbackReason = '';
      persistenceSuspended = true;
      history.clear();
      loginRecords.clear();
      drafts.clear();
      draftEpoch++;
      _draftVersion++;
      progress = null;
      episodes = [];
      selectedEpisodeId = null;
      exampleLoaded = false;
      loadError = null;
      rootPath = '';
      pythonPath = '';
      browserEngine = 'camoucat';
      camoucatIdentity = 'passthrough';
      pacing = 'safe';
      cdpUrl = '';
      autoResume = false;
      themeChoice = ThemeChoice.system;
      glassTransparency = 1.0;
      parallel = true;
      debugLog = true;
      diagnosticsMode = false;
      developerMode = false;
      slowMotion = false;
      glassBlurScale = 1;
      glassSaturation = 1.25;
      glassDevTransparency = 1;
      _applyMotionScale();
      included
        ..clear()
        ..addAll([
          for (final p in platforms)
            if (p.isDefault) p.id,
        ]);
      onboardingDone = false;
      needsOnboarding = true;
      // Locale stays for this session only; it is not persisted.
      _notifyAppShell();
    }
    notifyListeners();
    return result;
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
    _draftVersion++;
    if (diagnosticsMode) addLog('publish.json saved episode=${ep.id}');
    notifyListeners();
  }

  Future<void> setRoot(String path) async {
    if (path.trim().isNotEmpty) exampleLoaded = false;
    rootPath = path;
    await _persist('root', path);
    await reload();
  }

  /// Switch the workspace (root) folder. When [migrate] is true
  /// and a previous folder is set, its data is copied to the new
  /// folder first (see [FsBridge.migrateWorkspace]: copies only,
  /// conflicts skipped, originals untouched); the returned result
  /// reports counts/skips for the toast. Unchecked, the switch
  /// only repoints the root and the old folder is left as-is.
  /// Migration runs before the switch, so a migration failure
  /// (same/nested folder, unreadable source) leaves the current
  /// root unchanged. Returns null when nothing was migrated.
  Future<MigrationResult?> switchRoot(
    String path, {
    required bool migrate,
  }) async {
    if (workspaceSwitching) return null;
    workspaceSwitching = true;
    notifyListeners();
    try {
      final next = normalizeWorkspacePath(path, isWindows: fs.isWindows);
      final prev = normalizeWorkspacePath(rootPath, isWindows: fs.isWindows);
      MigrationResult? result;
      if (migrate &&
          fs.isDesktop &&
          prev.isNotEmpty &&
          next.isNotEmpty &&
          next != prev) {
        result = await fs.migrateWorkspace(prev, next);
        if (diagnosticsMode) {
          addLog(
            'workspace migrate $prev -> $next '
            'episodes=${result.copiedEpisodes} '
            'files=${result.copiedFiles} '
            'skipped=${result.skipped.length} '
            'failures=${result.failures.length}',
          );
        }
      }
      await setRoot(next);
      return result;
    } finally {
      workspaceSwitching = false;
      notifyListeners();
    }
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
