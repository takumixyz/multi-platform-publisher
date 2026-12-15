import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:multi_platform_publisher/src/dev_tools.dart';
import 'package:multi_platform_publisher/src/engine_fill.dart';
import 'package:multi_platform_publisher/src/fs_bridge.dart';
import 'package:multi_platform_publisher/src/glass.dart';
import 'package:multi_platform_publisher/src/l10n.dart';
import 'package:multi_platform_publisher/src/logic.dart';
import 'package:multi_platform_publisher/src/login_state.dart';
import 'package:multi_platform_publisher/src/models.dart';
import 'package:multi_platform_publisher/src/store.dart';
import 'package:multi_platform_publisher/src/theme.dart';

class FakeFs implements FsBridge {
  final Map<String, String> settings = {};
  final List<String> checkedUrls = [];
  String? writtenPublishJson;
  String? exportedName;
  String? exportedContent;
  List<Episode> demo = [];

  @override
  bool get isDesktop => true;
  @override
  bool get isWindows => false;
  @override
  String get platformLabel => 'test-os 1.0';
  @override
  Future<List<Episode>> scan(String root) async => [];
  @override
  Future<List<Episode>> demoEpisodes() async => demo;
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
  Future<bool> openUrl(String url) async => true;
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
  }) async => null;
  @override
  Future<EngineRunSnapshot?> pollEngineRun(String runId) async => null;
  @override
  Future<bool> retryEnginePlatform(
    String runId,
    String platformId,
    String lang,
  ) async => false;
  @override
  Future<String?> viewEnginePlatform(String platformId, String lang) async =>
      null;
  @override
  Future<BrowserStatusSnapshot?> fetchBrowserStatus(
    String engineDir, {
    String rootPath = '',
  }) async => null;
  @override
  Future<BrowserSaveResult?> saveBrowserSettings(
    String engineDir,
    BrowserSettingsData settings, {
    bool includeAutoResume = false,
    bool acceptRisk = false,
    String rootPath = '',
  }) async => null;
  @override
  Future<EngineFillStart?> startBrowserInstall(
    String engineDir, {
    String target = 'camoucat',
    String rootPath = '',
  }) async => null;
  @override
  Future<void> disposeEngine() async {}
  @override
  Future<void> restoreFolderAccess(String path) async {}
  @override
  Future<ReachResult> checkUrl(String url, Duration timeout) async {
    checkedUrls.add(url);
    return const ReachResult(ok: true, statusCode: 200, elapsedMs: 12);
  }

  @override
  Future<SnapshotInfo> snapshotInfo() async => const SnapshotInfo(
    path: '/home/test/.multi-platform-publisher/snapshots',
    supported: true,
    exists: true,
    fileCount: 3,
  );
  @override
  Future<String> readPublishJson(Episode ep) async =>
      jsonEncode({'title': ep.title});
  @override
  Future<void> writePublishJson(Episode ep, String rawText) async {
    writtenPublishJson = rawText;
    ep.meta = parsePublishJson(rawText);
  }

  @override
  Future<String?> exportTextFile(String fileName, String content) async {
    exportedName = fileName;
    exportedContent = content;
    return '/tmp/$fileName';
  }

  @override
  Future<List<DataLocation>> dataLocations({String rootPath = ''}) async => [];
  @override
  Future<RemovalResult> clearCachesAndLogs() async => const RemovalResult();
  @override
  Future<MigrationResult> migrateWorkspace(
    String fromRoot,
    String toRoot,
  ) async => const MigrationResult();
  @override
  Future<RemovalResult> removeAppData({
    required bool keepUserData,
    String rootPath = '',
  }) async => const RemovalResult();
}

Episode testEpisode() => Episode(
  id: 'ep-1',
  name: 'ep-1',
  path: '/videos/ep-1',
  mtime: DateTime(2026, 12, 12),
  meta: parsePublishJson('{"title": "Old title"}'),
);

void main() {
  tearDown(() => Motion.timeScale = 1);

  group('diagnostics/developer toggles', () {
    test('off by default', () {
      final store = AppStore(fs: FakeFs());
      expect(store.diagnosticsMode, isFalse);
      expect(store.developerMode, isFalse);
      expect(store.slowMotion, isFalse);
      expect(store.effectiveSlowMotion, isFalse);
      expect(Motion.timeScale, 1);
    });

    test('setters persist and init restores them', () async {
      final fs = FakeFs();
      final store = AppStore(fs: fs);
      store.setDiagnosticsMode(true);
      store.setDeveloperMode(true);
      store.setSlowMotion(true);
      store.setGlassBlurScale(1.8);
      store.setGlassSaturation(0.6);
      store.setGlassDevTransparency(0.5);
      expect(fs.settings['diagMode'], 'true');
      expect(fs.settings['devMode'], 'true');
      expect(fs.settings['slowMotion'], 'true');
      expect(fs.settings['glassBlur'], '1.8');
      expect(fs.settings['glassSaturation'], '0.6');
      expect(fs.settings['glassDevTransparency'], '0.5');

      final restored = AppStore(fs: fs);
      await restored.init();
      expect(restored.diagnosticsMode, isTrue);
      expect(restored.developerMode, isTrue);
      expect(restored.slowMotion, isTrue);
      expect(restored.glassBlurScale, 1.8);
      expect(restored.glassSaturation, 0.6);
      expect(restored.glassDevTransparency, 0.5);
      expect(Motion.timeScale, AppStore.slowMotionFactor);
    });

    test('slow motion and glass tuning are gated by developer mode', () {
      final store = AppStore(fs: FakeFs());
      store.setSlowMotion(true);
      store.setGlassBlurScale(2);
      store.setGlassSaturation(0.2);
      store.setGlassDevTransparency(0.3);
      // Developer off: normal UI values, normal speed.
      expect(store.effectiveSlowMotion, isFalse);
      expect(Motion.timeScale, 1);
      expect(store.effectiveGlassBlurScale, 1);
      expect(store.effectiveGlassSaturation, 1.25);
      expect(store.effectiveGlassDevTransparency, 1);
      store.setDeveloperMode(true);
      expect(store.effectiveSlowMotion, isTrue);
      expect(Motion.timeScale, AppStore.slowMotionFactor);
      expect(Motion.scaled(Motion.base), Motion.base * 5);
      expect(store.effectiveGlassBlurScale, 2);
      expect(store.effectiveGlassSaturation, 0.2);
      expect(store.effectiveGlassDevTransparency, 0.3);
      store.setDeveloperMode(false);
      expect(Motion.timeScale, 1);
      expect(Motion.scaled(Motion.base), Motion.base);
    });

    test('reset glass tuning restores neutral values', () {
      final fs = FakeFs();
      final store = AppStore(fs: fs);
      store.setGlassBlurScale(2.4);
      store.resetGlassTuning();
      expect(store.glassBlurScale, 1);
      expect(store.glassSaturation, 1.25);
      expect(store.glassDevTransparency, 1);
      expect(fs.settings['glassBlur'], '1');
    });
  });

  group('raw publish.json', () {
    test('validation rejects malformed and non-object JSON', () {
      expect(validatePublishJsonText('{oops').error, startsWith('invalid|'));
      expect(validatePublishJsonText('[1,2]').error, 'notObject');
      expect(validatePublishJsonText('"text"').error, 'notObject');
      final ok = validatePublishJsonText('{"title": "Hi"}');
      expect(ok.error, isNull);
      expect(ok.value!['title'], 'Hi');
    });

    test('invalid JSON is not saved; valid JSON is', () async {
      final fs = FakeFs();
      final store = AppStore(fs: fs);
      store.episodes = [testEpisode()];
      store.selectedEpisodeId = 'ep-1';
      await expectLater(
        store.saveRawPublishJson('{broken'),
        throwsA(isA<FormatException>()),
      );
      expect(fs.writtenPublishJson, isNull);
      expect(store.episode!.title, 'Old title');
      await store.saveRawPublishJson('{"title": "New title"}');
      expect(fs.writtenPublishJson, '{"title": "New title"}');
      expect(store.episode!.title, 'New title');
    });
  });

  group('diagnostics report', () {
    test('contains version/platform/settings/logs, no credentials', () {
      final store = AppStore(fs: FakeFs());
      store.setDiagnosticsMode(true);
      store.rootPath = '/videos';
      store.loginRecords['douyin'] = LoginRecord(
        true,
        DateTime(2026, 12, 12, 10),
      );
      store.addLog('fill started');
      // Even a credential-shaped log line must be redacted.
      store.log.add('oops password=hunter2 cookie=sessionvalue token=abc');
      final report = buildDiagnosticsReport(
        store,
        snapshots: const SnapshotInfo(
          path: '/home/test/.multi-platform-publisher/snapshots',
          supported: true,
          exists: true,
          fileCount: 3,
        ),
        reachability: {
          'douyin': const ReachResult(ok: true, statusCode: 200, elapsedMs: 12),
        },
        now: DateTime(2026, 12, 12, 12),
      );
      expect(report, contains('version: $appVersion'));
      expect(report, contains('platform: test-os 1.0'));
      expect(report, contains('locale: en'));
      expect(report, contains('diagnostics: true'));
      expect(report, contains('fill started'));
      expect(report, contains('douyin: ok=true status=200'));
      for (final forbidden in [
        'hunter2',
        'sessionvalue',
        'password',
        'cookie',
        'token',
        'secret',
        'checkedAt',
        'loggedIn',
      ]) {
        expect(
          report.toLowerCase(),
          isNot(contains(forbidden)),
          reason: forbidden,
        );
      }
      expect(report, contains('[redacted]'));
    });

    test('reachability probes all 13 entry URLs', () async {
      final fs = FakeFs();
      final store = AppStore(fs: fs);
      final seen = <String>[];
      final results = await store.checkPlatformUrls(
        onResult: (id, _) => seen.add(id),
      );
      expect(results.length, 13);
      expect(seen.toSet(), platforms.map((p) => p.id).toSet());
      expect(fs.checkedUrls.toSet(), platforms.map((p) => p.uploadUrl).toSet());
      expect(results.values.every((r) => r.ok), isTrue);
    });
  });

  group('developer actions', () {
    test('registry text lists fields, limits and steps', () {
      final text = platformRegistryText(platformById['douyin']!);
      expect(text, contains('douyin'));
      expect(text, contains('title=55'));
      expect(text, contains('fields:'));
      expect(text, contains('steps:'));
      expect(text, contains('upload'));
      for (final p in platforms) {
        expect(platformRegistryText(p), contains(p.uploadUrl));
      }
    });

    test('clear local state and reset onboarding', () async {
      final fs = FakeFs();
      final store = AppStore(fs: fs);
      store.history.add(HistoryEntry(DateTime.now(), 'fill', 'ep', 'summary'));
      store.loginRecords['x'] = LoginRecord(true, DateTime.now());
      store.log.add('line');
      fs.settings['history'] = '[]';
      fs.settings['loginStates'] = '{}';
      await store.clearLocalState();
      expect(store.history, isEmpty);
      expect(store.loginRecords, isEmpty);
      expect(store.log, isEmpty);
      expect(fs.settings.containsKey('history'), isFalse);
      expect(fs.settings.containsKey('loginStates'), isFalse);

      store.onboardingDone = true;
      store.needsOnboarding = false;
      await store.resetOnboarding();
      expect(store.onboardingDone, isFalse);
      expect(store.needsOnboarding, isTrue);
      expect(fs.settings['onboardingDone'], 'false');
    });
  });

  group('settings UI gating', () {
    Widget harness(AppStore store) => MaterialApp(
      home: Scaffold(
        body: SingleChildScrollView(
          child: AnimatedBuilder(
            animation: store,
            builder: (context, _) => AdvancedSettingsSections(
              store: store,
              onResetOnboarding: () {},
            ),
          ),
        ),
      ),
    );

    testWidgets('sections hidden while off, shown when on', (tester) async {
      final store = AppStore(fs: FakeFs());
      store.episodes = [testEpisode()];
      store.selectedEpisodeId = 'ep-1';
      await tester.pumpWidget(harness(store));
      // Toggles always visible; everything else gated.
      expect(find.text('Diagnostics mode'), findsOneWidget);
      expect(find.text('Developer mode'), findsOneWidget);
      expect(find.text('Verbose log'), findsNothing);
      expect(find.text('Environment'), findsNothing);
      expect(find.text('publish.json (raw)'), findsNothing);
      expect(find.text('Platform registry'), findsNothing);
      expect(find.byType(Slider), findsNothing);

      store.setDiagnosticsMode(true);
      await tester.pump();
      expect(find.text('Verbose log'), findsOneWidget);
      expect(find.text('Environment'), findsOneWidget);
      expect(find.text('Copy diagnostics report'), findsOneWidget);
      expect(find.text('Platform entry URLs'), findsOneWidget);
      expect(find.text('Sign-in records (raw)'), findsOneWidget);
      expect(find.text('Filler snapshots'), findsOneWidget);
      expect(find.text('publish.json (raw)'), findsNothing);

      store.setDeveloperMode(true);
      await tester.pump();
      expect(find.text('publish.json (raw)'), findsOneWidget);
      expect(find.text('Platform registry'), findsOneWidget);
      expect(find.text('Slow-motion animations'), findsOneWidget);
      expect(find.text('Motion tokens'), findsOneWidget);
      expect(find.text('Glass blur'), findsOneWidget);
      expect(find.text('Glass saturation'), findsOneWidget);
      expect(find.text('Extra glass transparency'), findsOneWidget);
      expect(find.byType(Slider), findsNWidgets(3));
      expect(find.text('Load example'), findsOneWidget);
      expect(find.text('Reset onboarding'), findsOneWidget);
      expect(find.text('Clear local state & history'), findsOneWidget);
    });

    testWidgets('glass settings carry developer values', (tester) async {
      late GlassSettings captured;
      await tester.pumpWidget(
        GlassSettings(
          transparency: 1,
          blurScale: 2,
          saturation: 0.5,
          devTransparency: 0.4,
          child: Builder(
            builder: (context) {
              captured = GlassSettings.maybeOf(context)!;
              return const SizedBox();
            },
          ),
        ),
      );
      expect(captured.blurScale, 2);
      expect(captured.saturation, 0.5);
      expect(captured.devTransparency, 0.4);
    });
  });

  test('new keys exist in all six locales', () {
    const keys = [
      'diag.mode',
      'dev.mode',
      'diag.logPanel',
      'diag.copyReport',
      'diag.reachability',
      'diag.loginRaw',
      'diag.snapshots',
      'dev.rawJson',
      'dev.registry',
      'dev.slowMotion',
      'dev.glassBlur',
      'dev.resetOnboarding',
      'dev.clearState',
    ];
    for (final (code, _) in S.locales) {
      for (final key in keys) {
        expect(S(code).t(key), isNot(key), reason: '$code $key');
      }
    }
  });
}
