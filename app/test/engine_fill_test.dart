import 'package:flutter_test/flutter_test.dart';
import 'package:multi_platform_publisher/src/engine_fill.dart';
import 'package:multi_platform_publisher/src/fs_bridge.dart';
import 'package:multi_platform_publisher/src/l10n.dart';
import 'package:multi_platform_publisher/src/logic.dart';
import 'package:multi_platform_publisher/src/models.dart';
import 'package:multi_platform_publisher/src/store.dart';

class FakeEngineFs implements FsBridge {
  final Map<String, String> settings = {};
  final List<String> openedUrls = [];
  final List<(String, String)> retried = [];
  final List<String> viewed = [];
  EngineFillStart? startResult;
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
  }) async => startResult;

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
        'progressHintEngine',
        'viewTab',
        'retry',
        'retrying',
        'engineFallback',
        'uninstall.guideLinux',
      ];
      for (final (code, _) in S.locales) {
        for (final key in keys) {
          expect(S(code).t(key), isNot(key), reason: '$code $key');
        }
      }
    });
  });
}
