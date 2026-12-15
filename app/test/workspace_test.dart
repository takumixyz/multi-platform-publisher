import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:multi_platform_publisher/src/engine_fill.dart';
import 'package:multi_platform_publisher/src/fs_bridge.dart';
import 'package:multi_platform_publisher/src/fs_io.dart';
import 'package:multi_platform_publisher/src/l10n.dart';
import 'package:multi_platform_publisher/src/models.dart';
import 'package:multi_platform_publisher/src/store.dart';
import 'package:multi_platform_publisher/src/workspace.dart';

class FakeFs implements FsBridge {
  final Map<String, String> settings = {};
  final List<(String, String)> migrations = [];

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
  ) async {
    migrations.add((fromRoot, toRoot));
    return const MigrationResult(copiedEpisodes: 2, copiedFiles: 5);
  }
}

void main() {
  group('switch gating', () {
    test('migrate checkbox defaults to checked', () {
      expect(defaultMigrateWorkspaceData, isTrue);
    });

    test('checked: migrates, then switches and persists', () async {
      final fs = FakeFs();
      final store = AppStore(fs: fs)..rootPath = '/old';
      final result = await store.switchRoot('/new', migrate: true);
      expect(fs.migrations, [('/old', '/new')]);
      expect(result?.copiedFiles, 5);
      expect(store.rootPath, '/new');
      expect(fs.settings['root'], '/new');
    });

    test('unchecked: switch only, old folder untouched', () async {
      final fs = FakeFs();
      final store = AppStore(fs: fs)..rootPath = '/old';
      final result = await store.switchRoot('/new', migrate: false);
      expect(fs.migrations, isEmpty);
      expect(result, isNull);
      expect(store.rootPath, '/new');
    });

    test('no previous folder: nothing to migrate', () async {
      final fs = FakeFs();
      final store = AppStore(fs: fs);
      final result = await store.switchRoot('/new', migrate: true);
      expect(fs.migrations, isEmpty);
      expect(result, isNull);
      expect(store.rootPath, '/new');
    });

    test('path normalization is identical in effect on Win/mac', () {
      // macOS picker returns a trailing slash; Windows does not.
      expect(
        normalizeWorkspacePath('/Users/you/videos/', isWindows: false),
        '/Users/you/videos',
      );
      expect(
        normalizeWorkspacePath(r'C:\Users\you\videos', isWindows: true),
        r'C:\Users\you\videos',
      );
      expect(
        normalizeWorkspacePath('C:/Users/you/videos/', isWindows: true),
        r'C:\Users\you\videos',
      );
      // Filesystem roots stay intact on both.
      expect(normalizeWorkspacePath('/', isWindows: false), '/');
      expect(normalizeWorkspacePath(r'C:\', isWindows: true), r'C:\');
    });

    test('workspace keys exist in all six locales', () {
      const keys = [
        'workspace.title',
        'workspace.current',
        'workspace.change',
        'workspace.none',
        'workspace.switchTitle',
        'workspace.switchIntro',
        'workspace.migrate',
        'workspace.migrateSub',
        'workspace.noMigrateSub',
        'workspace.switchConfirm',
        'workspace.switchedMigrated',
        'workspace.migrateSkipped',
        'workspace.migrateFailed',
        'err.workspaceSame',
        'err.workspaceNested',
      ];
      for (final (code, _) in S.locales) {
        for (final k in keys) {
          expect(S.tables[code]?[k], isNotNull, reason: '$code $k');
        }
      }
    });
  });

  group('migration copy (IoBridge, temp dirs)', () {
    late Directory tmp;
    late Directory from;
    late Directory to;

    setUp(() {
      tmp = Directory.systemTemp.createTempSync('workspace-test-');
      from = Directory('${tmp.path}/old')..createSync();
      to = Directory('${tmp.path}/new')..createSync();
      // Two episodes, tool history, a root-level file, a hidden dir.
      File('${from.path}/ep1/publish.json')
        ..parent.createSync(recursive: true)
        ..writeAsStringSync('{"title":"one"}');
      File('${from.path}/ep1/links.json').writeAsStringSync('{}');
      File('${from.path}/ep2/cover-4x3.jpg')
        ..parent.createSync(recursive: true)
        ..writeAsStringSync('jpeg');
      File('${from.path}/.multi-platform-publisher/history.json')
        ..parent.createSync(recursive: true)
        ..writeAsStringSync('[]');
      File('${from.path}/metadata.md').writeAsStringSync('# root');
      File('${from.path}/.git/config')
        ..parent.createSync(recursive: true)
        ..writeAsStringSync('git');
    });

    tearDown(() => tmp.deleteSync(recursive: true));

    test('copies episodes + history, skips conflicts, keeps originals',
        () async {
      // Pre-existing destination file must survive untouched.
      File('${to.path}/ep1/publish.json')
        ..parent.createSync(recursive: true)
        ..writeAsStringSync('{"title":"existing"}');

      final result = await IoBridge().migrateWorkspace(from.path, to.path);

      expect(result.ok, isTrue);
      expect(result.copiedEpisodes, 2);
      expect(result.copiedFiles, 4); // links, cover, history, metadata
      expect(result.skipped, ['ep1${Platform.pathSeparator}publish.json']);
      expect(
        File('${to.path}/ep1/publish.json').readAsStringSync(),
        '{"title":"existing"}',
      );
      expect(File('${to.path}/ep1/links.json').existsSync(), isTrue);
      expect(File('${to.path}/ep2/cover-4x3.jpg').existsSync(), isTrue);
      expect(
        File('${to.path}/.multi-platform-publisher/history.json')
            .existsSync(),
        isTrue,
      );
      expect(File('${to.path}/metadata.md').existsSync(), isTrue);
      expect(Directory('${to.path}/.git').existsSync(), isFalse);
      // Originals untouched (copy, never move).
      expect(File('${from.path}/ep1/publish.json').existsSync(), isTrue);
      expect(
        File('${from.path}/.multi-platform-publisher/history.json')
            .existsSync(),
        isTrue,
      );
    });

    test('same or nested folders are rejected', () async {
      await expectLater(
        IoBridge().migrateWorkspace(from.path, from.path),
        throwsA('err.workspaceSame'),
      );
      await expectLater(
        IoBridge().migrateWorkspace(from.path, '${from.path}/sub'),
        throwsA('err.workspaceNested'),
      );
    });
  });

  group('switch dialog', () {
    Widget harness(AppStore store) => MaterialApp(
      home: Scaffold(
        body: Builder(
          builder: (context) => TextButton(
            onPressed: () =>
                confirmWorkspaceSwitch(context, store, '/new-folder'),
            child: const Text('go'),
          ),
        ),
      ),
    );

    testWidgets('checkbox starts checked; cancel changes nothing',
        (tester) async {
      final fs = FakeFs();
      final store = AppStore(fs: fs)..rootPath = '/old-folder';
      await tester.pumpWidget(harness(store));
      await tester.tap(find.text('go'));
      await tester.pumpAndSettle();

      expect(find.text('Switch workspace folder'), findsOneWidget);
      expect(find.text('Migrate data from the previous folder'), findsOneWidget);
      // Checked-state explanation is showing by default.
      expect(find.textContaining('Copies episode folders'), findsOneWidget);

      await tester.tap(find.text('Cancel'));
      await tester.pumpAndSettle();
      expect(store.rootPath, '/old-folder');
      expect(fs.migrations, isEmpty);
      expect(fs.settings.containsKey('root'), isFalse);
    });

    testWidgets('unchecking switches only', (tester) async {
      final fs = FakeFs();
      final store = AppStore(fs: fs)..rootPath = '/old-folder';
      await tester.pumpWidget(harness(store));
      await tester.tap(find.text('go'));
      await tester.pumpAndSettle();

      await tester.tap(find.text('Migrate data from the previous folder'));
      await tester.pumpAndSettle();
      expect(find.textContaining('Only the folder setting'), findsOneWidget);

      await tester.tap(find.text('Switch'));
      await tester.pumpAndSettle();
      expect(store.rootPath, '/new-folder');
      expect(fs.migrations, isEmpty);
    });

    testWidgets('confirming checked migrates then switches', (tester) async {
      final fs = FakeFs();
      final store = AppStore(fs: fs)..rootPath = '/old-folder';
      await tester.pumpWidget(harness(store));
      await tester.tap(find.text('go'));
      await tester.pumpAndSettle();

      await tester.tap(find.text('Switch'));
      await tester.pumpAndSettle();
      expect(fs.migrations, [('/old-folder', '/new-folder')]);
      expect(store.rootPath, '/new-folder');
    });
  });
}
