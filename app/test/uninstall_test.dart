import 'package:flutter_test/flutter_test.dart';
import 'package:multi_platform_publisher/src/engine_fill.dart';
import 'package:multi_platform_publisher/src/fs_bridge.dart';
import 'package:multi_platform_publisher/src/l10n.dart';
import 'package:multi_platform_publisher/src/login_state.dart';
import 'package:multi_platform_publisher/src/models.dart';
import 'package:multi_platform_publisher/src/store.dart';

class FakeFs implements FsBridge {
  final Map<String, String> settings = {};
  final List<bool> removals = [];
  int cacheClears = 0;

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
  Future<List<DataLocation>> dataLocations({String rootPath = ''}) async => [
    const DataLocation(
      '/home/test/.multi-platform-publisher-flutter',
      DataCategory.settings,
      exists: true,
    ),
  ];
  @override
  Future<RemovalResult> clearCachesAndLogs() async {
    cacheClears++;
    return const RemovalResult(removed: ['snapshots']);
  }

  @override
  Future<MigrationResult> migrateWorkspace(
    String fromRoot,
    String toRoot,
  ) async => const MigrationResult();
  @override
  Future<RemovalResult> removeAppData({
    required bool keepUserData,
    String rootPath = '',
  }) async {
    removals.add(keepUserData);
    if (!keepUserData) settings.clear();
    return const RemovalResult(removed: ['data']);
  }
}

void main() {
  group('removal gating', () {
    test('keep user data is the default', () {
      expect(defaultKeepUserData, isTrue);
    });

    test('keeping user data removes caches/logs only', () {
      expect(planRemoval(keepUserData: true), {DataCategory.cachesLogs});
    });

    test('unchecking enables full wipe of every category', () {
      expect(planRemoval(keepUserData: false), DataCategory.values.toSet());
    });

    test('caches/logs are not user data; the rest are', () {
      expect(
        const DataLocation('x', DataCategory.cachesLogs).isUserData,
        isFalse,
      );
      for (final c in DataCategory.values.skip(1)) {
        expect(DataLocation('x', c).isUserData, isTrue, reason: '$c');
      }
    });
  });

  group('store removal', () {
    test('keep-data removal keeps settings, history and sign-in', () async {
      final fs = FakeFs();
      final store = AppStore(fs: fs);
      store.setTheme(ThemeChoice.dark);
      store.loginRecords['douyin'] = LoginRecord(true, DateTime(2026));
      store.history.add(HistoryEntry(DateTime(2026), 'fill', 'ep', 'summary'));
      store.addLog('hello');

      await store.removeAppData(keepUserData: true);

      expect(fs.removals, [true]);
      expect(store.themeChoice, ThemeChoice.dark);
      expect(store.loginRecords, isNotEmpty);
      expect(store.history, isNotEmpty);
      expect(store.log, isEmpty);
      expect(store.persistenceSuspended, isFalse);
      store.setTheme(ThemeChoice.light);
      expect(fs.settings['theme'], 'light');
    });

    test('full wipe resets state and persists nothing after', () async {
      final fs = FakeFs();
      final store = AppStore(fs: fs);
      store.setTheme(ThemeChoice.dark);
      store.rootPath = '/videos';
      store.pythonPath = '/engine';
      store.loginRecords['douyin'] = LoginRecord(true, DateTime(2026));
      store.history.add(HistoryEntry(DateTime(2026), 'fill', 'ep', 'summary'));
      store.setDiagnosticsMode(true);

      await store.removeAppData(keepUserData: false);

      expect(fs.removals, [false]);
      expect(fs.settings, isEmpty);
      expect(store.rootPath, '');
      expect(store.pythonPath, '');
      expect(store.loginRecords, isEmpty);
      expect(store.history, isEmpty);
      expect(store.diagnosticsMode, isFalse);
      expect(store.needsOnboarding, isTrue);
      expect(store.persistenceSuspended, isTrue);

      // Nothing is written back for the rest of the session.
      store.setTheme(ThemeChoice.light);
      store.setLocale('zh');
      store.setDiagnosticsMode(true);
      await Future<void>.delayed(Duration.zero);
      expect(fs.settings, isEmpty);
    });

    test('clear caches/logs touches nothing else', () async {
      final fs = FakeFs();
      final store = AppStore(fs: fs);
      store.setTheme(ThemeChoice.dark);
      store.addLog('hello');
      await store.clearCachesAndLogs();
      expect(fs.cacheClears, 1);
      expect(store.log, isEmpty);
      expect(store.themeChoice, ThemeChoice.dark);
      expect(fs.settings['theme'], 'dark');
    });
  });

  test('uninstall strings exist in every locale', () {
    const keys = [
      'uninstall.section',
      'uninstall.keepData',
      'uninstall.wipeWarning',
      'uninstall.confirmWipe',
      'uninstall.guideWindows',
      'uninstall.guideMacos',
    ];
    for (final (code, _) in S.locales) {
      for (final key in keys) {
        expect(S.tables[code]?[key], isNotNull, reason: '$code $key');
        expect(S.tables[code]![key], isNot(key));
      }
    }
  });
}
