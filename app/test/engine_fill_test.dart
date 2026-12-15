import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:multi_platform_publisher/src/engine_fill.dart';
import 'package:multi_platform_publisher/src/fs_bridge.dart';
import 'package:multi_platform_publisher/src/l10n.dart';
import 'package:multi_platform_publisher/src/logic.dart';
import 'package:multi_platform_publisher/src/models.dart';
import 'package:multi_platform_publisher/src/sheets.dart';
import 'package:multi_platform_publisher/src/store.dart';
import 'package:multi_platform_publisher/src/theme.dart';
import 'package:multi_platform_publisher/src/widgets.dart';

class FakeEngineFs implements FsBridge {
  final Map<String, String> settings = {};
  final List<String> openedUrls = [];
  final List<(String, String)> retried = [];
  final List<String> viewed = [];
  EngineFillStart? startResult;
  Map<String, Object?>? lastFillBrowser;
  BrowserStatusSnapshot? browserStatusResult;
  final List<(BrowserSettingsData, bool)> savedBrowserSettings = [];
  final List<Map<String, Object?>> savedBrowserBodies = [];
  BrowserSaveResult? saveBrowserResult;
  EngineFillStart? installStartResult;
  final List<EngineRunSnapshot> pollQueue = [];
  int pollIndex = 0;

  @override
  bool get isDesktop => true;
  @override
  bool get isWindows => false;
  @override
  String get platformLabel => 'test-os 1.0';
  @override
  Future<List<Episode>> scan(String root) async => [];
  @override
  Future<List<Episode>> demoEpisodes() async => [];
  @override
  Future<String> saveOverride(
    Episode ep,
    String platformId,
    Map<String, dynamic> values,
  ) async => 'err.saved';
  @override
  Future<Map<String, String>> loadLinks(Episode ep) async => {};
  @override
  Future<void> saveLinks(Episode ep, Map<String, String> links) async {}
  @override
  Future<String?> readSetting(String key) async => settings[key];
  @override
  Future<void> writeSetting(String key, String value) async {
    settings[key] = value;
  }

  @override
  Future<void> clearSetting(String key) async {
    settings.remove(key);
  }

  @override
  Future<bool> openUrl(String url) async {
    openedUrls.add(url);
    return true;
  }

  @override
  Future<String?> pickFolder([String prompt = '']) async => null;
  @override
  Future<Map<String, bool?>?> checkLoginEngine(
    String engineDir,
    List<String> platformIds,
  ) async => null;

  @override
  Future<EngineFillStart?> startEngineFill({
    required String engineDir,
    required String rootPath,
    required String episodeId,
    required List<String> platformIds,
    required bool parallel,
    required bool debug,
    required String lang,
    Map<String, dynamic>? meta,
    Map<String, Object?>? browser,
  }) async {
    lastFillBrowser = browser;
    return startResult;
  }

  @override
  Future<EngineRunSnapshot?> pollEngineRun(String runId) async {
    if (pollQueue.isEmpty) return null;
    final idx = pollIndex < pollQueue.length ? pollIndex++ : pollQueue.length - 1;
    return pollQueue[idx];
  }

  @override
  Future<bool> retryEnginePlatform(
    String runId,
    String platformId,
    String lang,
  ) async {
    retried.add((runId, platformId));
    return true;
  }

  @override
  Future<String?> viewEnginePlatform(String platformId, String lang) async {
    viewed.add(platformId);
    return 'Switched to $platformId';
  }

  @override
  Future<BrowserStatusSnapshot?> fetchBrowserStatus(
    String engineDir, {
    String rootPath = '',
  }) async => browserStatusResult;

  @override
  Future<BrowserSaveResult?> saveBrowserSettings(
    String engineDir,
    BrowserSettingsData settings, {
    bool includeAutoResume = false,
    bool acceptRisk = false,
    String rootPath = '',
  }) async {
    savedBrowserSettings.add((settings, acceptRisk));
    final body = settings.toPostJson(
      includeAutoResume: includeAutoResume,
      acceptRisk: acceptRisk,
    );
    savedBrowserBodies.add(body);
    if (saveBrowserResult != null) return saveBrowserResult;
    if (body['auto_resume'] == true && body['accept_risk'] != true) {
      return const BrowserSaveResult(ok: false, error: 'risk_not_accepted');
    }
    return BrowserSaveResult(
      ok: true,
      status: BrowserStatusSnapshot(
        settings: settings,
        effectiveEngine: settings.engine,
      ),
    );
  }

  @override
  Future<EngineFillStart?> startBrowserInstall(
    String engineDir, {
    String target = 'camoucat',
    String rootPath = '',
  }) async => installStartResult;

  @override
  Future<void> disposeEngine() async {}
  @override
  Future<void> restoreFolderAccess(String path) async {}
  @override
  Future<ReachResult> checkUrl(String url, Duration timeout) async =>
      const ReachResult(ok: true, statusCode: 200, elapsedMs: 1);
  @override
  Future<SnapshotInfo> snapshotInfo() async => const SnapshotInfo(
    path: '/home/test/.multi-platform-publisher/snapshots',
    supported: true,
    exists: false,
  );
  @override
  Future<String> readPublishJson(Episode ep) async => '{}';
  @override
  Future<void> writePublishJson(Episode ep, String rawText) async {}
  @override
  Future<String?> exportTextFile(String fileName, String content) async =>
      fileName;
  @override
  Future<List<DataLocation>> dataLocations({String rootPath = ''}) async => [];
  @override
  Future<RemovalResult> clearCachesAndLogs() async => const RemovalResult();
  @override
  Future<RemovalResult> removeAppData({
    required bool keepUserData,
    String rootPath = '',
  }) async => const RemovalResult();
  @override
  Future<MigrationResult> migrateWorkspace(
    String fromRoot,
    String toRoot,
  ) async => const MigrationResult();
}

Episode _ep({String path = '/videos/ep-1'}) => Episode(
  id: 'ep-1',
  name: 'ep-1',
  path: path,
  mtime: DateTime(2026, 12, 14),
  videoPath: '/videos/ep-1/video.mp4',
  videoName: 'video.mp4',
  meta: parsePublishJson('{"title": "Test Title"}'),
);

void main() {
  group('engine_fill parsers', () {
    test('parseSidecarUrlLine extracts loopback port url', () {
      expect(
        parseSidecarUrlLine('http://127.0.0.1:54321\r'),
        'http://127.0.0.1:54321',
      );
      expect(parseSidecarUrlLine('Ctrl+C to quit'), isNull);
    });

    test('parseEngineRunJson maps steps, statuses and logs', () {
      const payload = '''{
        "ok": true,
        "run": {
          "id": "run-abc",
          "status": "done",
          "finished_at": "2026-12-14T12:00:00+08:00",
          "log": ["[12:00:00] Done"],
          "platforms": [
            {
              "id": "bilibili",
              "status_key": "pending",
              "steps": [
                {"key": "upload", "kind": "upload", "label": "Upload", "status": "done", "note": "video.mp4"},
                {"key": "title", "kind": "title", "label": "Title", "status": "done", "note": ""}
              ]
            },
            {
              "id": "x",
              "status_key": "failed",
              "steps": [
                {"key": "env", "kind": "env", "label": "Environment", "status": "fail", "note": "missing"}
              ]
            }
          ]
        }
      }''';
      final snap = parseEngineRunJson(payload);
      expect(snap, isNotNull);
      expect(snap!.runId, 'run-abc');
      expect(snap.isRunning, isFalse);
      expect(snap.log, ['[12:00:00] Done']);
      expect(snap.platforms.length, 2);
      expect(snap.platforms[0].viaEngine, isTrue);
      expect(snap.platforms[0].statusKey, 'Pending');
      expect(snap.platforms[0].steps[0].step.labelKey, 'step.upload');
      expect(snap.platforms[1].statusKey, 'Failed');
      expect(snap.platforms[1].steps[0].step.labelKey, 'Environment');
    });

    test('parseEngineLoginRunJson handles valid and error runs', () {
      expect(
        parseEngineLoginRunJson(
          '{"ok":true,"run":{"status":"error","login_results":{}}}',
          ['bilibili'],
        ),
        isNull,
      );
      expect(
        parseEngineLoginRunJson(
          '{"ok":true,"run":{"status":"done","login_results":{"bilibili":{"logged_in":true},"x":{"logged_in":null}}}}',
          ['bilibili', 'x'],
        ),
        {'bilibili': true, 'x': null},
      );
    });
  });

  group('AppStore sidecar fill + fallback', () {
    test('uses sidecar when engine path and Playwright are ready', () async {
      final fs = FakeEngineFs();
      fs.startResult = const EngineFillStart(runId: 'r1');
      final bili = platformById['bilibili']!;
      fs.pollQueue.addAll([
        EngineRunSnapshot(
          runId: 'r1',
          status: 'done',
          platforms: [
            PlatformResult(
              bili,
              [StepResult(bili.steps[1], 'done', 'Test Title')],
              opened: true,
              engineStatusKey: 'Pending',
              viaEngine: true,
            ),
          ],
          log: const ['[12:00:00] filled'],
        ),
      ]);
      final store = AppStore(fs: fs)
        ..rootPath = '/videos'
        ..pythonPath = '/repo'
        ..episodes = [_ep()]
        ..selectedEpisodeId = 'ep-1'
        ..included.clear()
        ..included.add('bilibili');

      var startedCalled = false;
      final res = await store.runFill(onStarted: () => startedCalled = true);
      expect(startedCalled, isTrue);
      expect(store.fillUsedEngine, isTrue);
      expect(store.activeEngineRunId, 'r1');
      expect(fs.openedUrls, isEmpty);
      expect(res.single.viaEngine, isTrue);
      expect(res.single.statusKey, 'Pending');

      final msg = await store.viewEnginePlatform('bilibili');
      expect(msg, 'Switched to bilibili');
      expect(fs.viewed, ['bilibili']);

      final retryOk = await store.retryEnginePlatform('bilibili');
      expect(retryOk, isTrue);
      expect(fs.retried, [('r1', 'bilibili')]);
    });

    test('falls back to browser-open + copy-text when Playwright is missing', () async {
      final fs = FakeEngineFs();
      fs.startResult = const EngineFillStart(error: 'Playwright missing');
      final store = AppStore(fs: fs)
        ..rootPath = '/videos'
        ..pythonPath = '/repo'
        ..episodes = [_ep()]
        ..selectedEpisodeId = 'ep-1'
        ..included.clear()
        ..included.add('x');

      var startedCalled = false;
      final res = await store.runFill(onStarted: () => startedCalled = true);
      expect(startedCalled, isFalse);
      expect(store.fillUsedEngine, isFalse);
      expect(fs.openedUrls, [platformById['x']!.uploadUrl]);
      expect(res.single.viaEngine, isFalse);
      expect(store.log.first, contains('Playwright missing'));
    });

    test('new engine/linux keys exist in all six locales', () {
      const keys = [
        'statusRunning',
        'statusNeedsHuman',
        'progressHintEngine',
        'viewTab',
        'viewTabAction',
        'retry',
        'retryAfterVerify',
        'retrying',
        'engineFallback',
        'uninstall.guideLinux',
        'browser.section',
        'browser.rotateWarning',
        'browser.installNow',
        'browser.autoResume',
        'browser.autoResumeRiskBody',
        'browser.autoResumeConfirm',
        'browser.waitingAutoResume',
        'browser.fallbackBanner',
        'challenge.captcha_slider',
        'challenge.browser_unsupported',
      ];
      for (final (code, _) in S.locales) {
        for (final key in keys) {
          expect(S(code).t(key), isNot(key), reason: '$code $key');
        }
      }
    });
  });

  group('browser settings, Camoucat install, C8 & needs_human', () {
    test('BrowserSettingsData defaults, serialization & loopback validation', () {
      const def = BrowserSettingsData();
      expect(def.engine, 'camoucat');
      expect(def.identity, 'passthrough');
      expect(def.pacing, 'safe');
      expect(def.cdpUrl, '');
      expect(def.autoResume, isFalse);
      expect(def.toPostJson().containsKey('auto_resume'), isFalse);
      expect(def.toPostJson().containsKey('accept_risk'), isFalse);
      expect(def.toPostJson(includeAutoResume: true)['auto_resume'], isFalse);
      expect(def.toPostJson(acceptRisk: true)['accept_risk'], isTrue);
      // C8: unrelated updates omit auto_resume even when autoResume is true,
      // while explicit enable sends both auto_resume: true and accept_risk: true.
      const enabled = BrowserSettingsData(autoResume: true);
      expect(enabled.toPostJson().containsKey('auto_resume'), isFalse);
      final enableBody = enabled.toPostJson(
        includeAutoResume: true,
        acceptRisk: true,
      );
      expect(enableBody['auto_resume'], isTrue);
      expect(enableBody['accept_risk'], isTrue);
      // C8: fill override passes auto_resume: false when off, never enables it.
      expect(def.toFillOverrideJson()['auto_resume'], isFalse);
      expect(enabled.toFillOverrideJson().containsKey('auto_resume'), isFalse);

      expect(isLoopbackCdpUrl(''), isTrue);
      expect(isLoopbackCdpUrl('http://127.0.0.1:9222'), isTrue);
      expect(isLoopbackCdpUrl('http://localhost:9222'), isTrue);
      expect(isLoopbackCdpUrl('ws://[::1]:9222/devtools'), isTrue);
      expect(isLoopbackCdpUrl('http://192.168.1.5:9222'), isFalse);
      expect(isLoopbackCdpUrl('https://example.com:9222'), isFalse);
    });

    test('parseBrowserStatusJson & parseBrowserSaveJson parse C7/C8 fields', () {
      const payload = '''{
        "ok": true,
        "settings": {
          "engine": "camoucat",
          "identity": "pinned",
          "pacing": "safe",
          "cdp_url": "",
          "auto_resume": false
        },
        "effective_engine": "chrome",
        "fallback_reason": "not_installed",
        "camoucat": {
          "installed": false,
          "browser_fetched": false,
          "version": "",
          "python_ok": true,
          "reason": "not_installed"
        },
        "chrome_available": true
      }''';
      final snap = parseBrowserStatusJson(payload);
      expect(snap, isNotNull);
      expect(snap!.settings.engine, 'camoucat');
      expect(snap.settings.identity, 'pinned');
      expect(snap.effectiveEngine, 'chrome');
      expect(snap.fallbackReason, 'not_installed');
      expect(snap.isFallback, isTrue);
      expect(snap.camoucat.pythonOk, isTrue);
      expect(snap.camoucat.ready, isFalse);
      expect(snap.chromeAvailable, isTrue);

      final errSave = parseBrowserSaveJson(
        '{"ok": false, "error": "risk_not_accepted"}',
      );
      expect(errSave, isNotNull);
      expect(errSave!.ok, isFalse);
      expect(errSave.error, 'risk_not_accepted');
    });

    test('parseEngineRunJson parses needs_human challenge & waiting state', () {
      const payload = '''{
        "ok": true,
        "run": {
          "id": "run-h1",
          "status": "done",
          "effective_engine": "chrome",
          "fallback_reason": "not_installed",
          "log": ["[12:00:00] challenge hit"],
          "platforms": [
            {
              "id": "douyin",
              "status_key": "needs_human",
              "challenge": {
                "kind": "captcha_slider",
                "detail": "Complete slider verification in the open tab",
                "snapshot": "douyin_challenge.png",
                "waiting": true
              },
              "steps": [
                {"key": "upload", "kind": "upload", "label": "Upload", "status": "done", "note": "video.mp4"},
                {"key": "title", "kind": "title", "label": "Title", "status": "skip", "note": "stopped"}
              ]
            }
          ]
        }
      }''';
      final snap = parseEngineRunJson(payload);
      expect(snap, isNotNull);
      expect(snap!.effectiveEngine, 'chrome');
      expect(snap.fallbackReason, 'not_installed');
      expect(snap.platforms.single.statusKey, 'NeedsHuman');
      expect(snap.platforms.single.challenge, isNotNull);
      expect(snap.platforms.single.challenge!.kind, 'captcha_slider');
      expect(snap.platforms.single.challenge!.waiting, isTrue);
      expect(snap.platforms.single.challenge!.snapshot, 'douyin_challenge.png');
    });

    test('AppStore persists browser settings, guards C8, and installs Camoucat', () async {
      final fs = FakeEngineFs();
      fs.installStartResult = const EngineFillStart(runId: 'inst-1');
      fs.pollQueue.add(
        const EngineRunSnapshot(
          runId: 'inst-1',
          status: 'done',
          platforms: [],
          log: ['pip install -U camoucat', 'camoucat fetch done'],
        ),
      );
      fs.browserStatusResult = const BrowserStatusSnapshot(
        settings: BrowserSettingsData(),
        effectiveEngine: 'camoucat',
        camoucat: CamoucatInfo(
          installed: true,
          browserFetched: true,
          version: '0.5.0',
          pythonOk: true,
        ),
        chromeAvailable: true,
      );

      final store = AppStore(fs: fs)..pythonPath = '/repo';
      await store.setBrowserEngine('chrome');
      await store.setCamoucatIdentity('pinned');
      await store.setPacing('normal');
      expect(fs.settings['browserEngine'], 'chrome');
      expect(fs.settings['camoucatIdentity'], 'pinned');
      expect(fs.settings['pacing'], 'normal');

      // Non-loopback CDP rejected, valid loopback accepted & resets validity
      final badCdp = await store.setCdpUrl('http://10.0.0.5:9222');
      expect(badCdp?.ok, isFalse);
      expect(store.cdpUrlValid, isFalse);
      final goodCdp = await store.setCdpUrl('http://127.0.0.1:9222');
      expect(goodCdp?.ok, isTrue);
      expect(store.cdpUrlValid, isTrue);
      expect(fs.settings['cdpUrl'], 'http://127.0.0.1:9222');

      // C8: enabling without acceptRisk fails and stays false
      final rejected = await store.setAutoResume(true);
      expect(rejected?.ok, isFalse);
      expect(rejected?.error, 'risk_not_accepted');
      expect(store.autoResume, isFalse);

      // C8: enabling with acceptRisk succeeds and sends accept_risk: true
      final accepted = await store.setAutoResume(true, acceptRisk: true);
      expect(accepted?.ok, isTrue);
      expect(store.autoResume, isTrue);
      expect(fs.savedBrowserSettings.last.$2, isTrue);
      expect(fs.savedBrowserBodies.last['auto_resume'], isTrue);
      expect(fs.savedBrowserBodies.last['accept_risk'], isTrue);

      // Subsequent unrelated setting change succeeds without tripping C8 guard
      final afterEnable = await store.setPacing('fast');
      expect(afterEnable?.ok, isTrue);
      expect(store.autoResume, isTrue);
      expect(fs.savedBrowserBodies.last.containsKey('auto_resume'), isFalse);
      expect(fs.savedBrowserBodies.last['pacing'], 'fast');

      // Disabling autoResume sends auto_resume: false without requiring accept_risk
      final disabled = await store.setAutoResume(false);
      expect(disabled?.ok, isTrue);
      expect(store.autoResume, isFalse);
      expect(fs.savedBrowserBodies.last['auto_resume'], isFalse);
      expect(fs.savedBrowserBodies.last.containsKey('accept_risk'), isFalse);

      // Install Camoucat streams log and refreshes browserStatus
      final ok = await store.installCamoucat();
      expect(ok, isTrue);
      expect(store.browserInstalling, isFalse);
      expect(store.browserInstallLog, contains('camoucat fetch done'));
      expect(store.browserStatus?.camoucat.ready, isTrue);
    });

    testWidgets('BrowserSettingsSection shows rotate warning, fallback banner & C8 AlertDialog', (tester) async {
      final fs = FakeEngineFs();
      final store = AppStore(fs: fs)
        ..pythonPath = '/repo'
        ..browserStatus = const BrowserStatusSnapshot(
          settings: BrowserSettingsData(engine: 'camoucat'),
          effectiveEngine: 'chrome',
          fallbackReason: 'not_installed',
          camoucat: CamoucatInfo(pythonOk: true, reason: 'not_installed'),
          chromeAvailable: true,
        );

      await tester.pumpWidget(
        MaterialApp(
          theme: const Mac(false).themeData(),
          home: Scaffold(
            body: SingleChildScrollView(
              child: AnimatedBuilder(
                animation: store,
                builder: (context, _) => BrowserSettingsSection(store: store),
              ),
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();

      // Fallback banner & install button visible
      expect(find.textContaining('Using Google Chrome instead of Camoucat'), findsOneWidget);
      expect(find.text('Install Camoucat now'), findsAtLeastNWidgets(1));
      // Rotate warning hidden while passthrough
      expect(find.textContaining('one-device-per-account'), findsNothing);

      await store.setCamoucatIdentity('rotate');
      await tester.pumpAndSettle();
      expect(find.textContaining('one-device-per-account'), findsOneWidget);

      // Toggling Auto-resume ON opens AlertDialog; Cancel leaves it OFF
      await tester.ensureVisible(find.byType(MacSwitch));
      await tester.tap(find.byType(MacSwitch));
      await tester.pumpAndSettle();
      expect(find.byType(AlertDialog), findsOneWidget);
      expect(find.text('I understand, enable'), findsOneWidget);
      await tester.tap(find.text('Cancel'));
      await tester.pumpAndSettle();
      expect(store.autoResume, isFalse);

      // Confirming enables autoResume with acceptRisk: true
      await tester.ensureVisible(find.byType(MacSwitch));
      await tester.tap(find.byType(MacSwitch));
      await tester.pumpAndSettle();
      await tester.tap(find.text('I understand, enable'));
      await tester.pumpAndSettle();
      expect(store.autoResume, isTrue);
      expect(fs.savedBrowserSettings.last.$2, isTrue);
    });

    testWidgets('FillProgressCard renders needs_human state, waiting text & actions', (tester) async {
      final fs = FakeEngineFs();
      fs.pollQueue.add(
        const EngineRunSnapshot(
          runId: 'r-human',
          status: 'done',
          platforms: [],
          log: [],
        ),
      );
      final store = AppStore(fs: fs)
        ..episodes = [_ep()]
        ..selectedEpisodeId = 'ep-1'
        ..activeEngineRunId = 'r-human';
      final dy = platformById['douyin']!;
      final result = PlatformResult(
        dy,
        [StepResult(dy.steps.first, 'done', 'video.mp4')],
        opened: true,
        engineStatusKey: 'NeedsHuman',
        viaEngine: true,
        challenge: const ChallengeInfo(
          kind: 'captcha_slider',
          detail: 'Please finish the slider in Chrome',
          waiting: true,
        ),
      );

      await tester.pumpWidget(
        MaterialApp(
          theme: const Mac(false).themeData(),
          home: Scaffold(
            body: Center(
              child: SizedBox(
                width: 320,
                child: FillProgressCard(store: store, result: result),
              ),
            ),
          ),
        ),
      );
      await tester.pump();

      expect(find.text('Needs human'), findsOneWidget);
      expect(find.text('Slider verification'), findsOneWidget);
      expect(find.text('Please finish the slider in Chrome'), findsOneWidget);
      expect(
        find.text('Waiting for you to finish verification (will continue automatically)'),
        findsOneWidget,
      );
      expect(find.text('View tab'), findsOneWidget);
      expect(find.text('Retry after verifying'), findsOneWidget);

      await tester.tap(find.text('View tab'));
      await tester.pump();
      expect(fs.viewed, ['douyin']);

      await tester.tap(find.text('Retry after verifying'));
      await tester.pump();
      expect(fs.retried, [('r-human', 'douyin')]);

      // Drain toast dismiss timer cleanly before widget tree tears down.
      store.closeProgress();
      await tester.pump(const Duration(seconds: 4));
      await tester.pump(const Duration(milliseconds: 300));
    });
  });
}
