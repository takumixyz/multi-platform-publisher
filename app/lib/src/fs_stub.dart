import 'dart:convert';

import 'demo_data.dart';
import 'engine_fill.dart';
import 'logic.dart';
import 'fs_bridge.dart';
import 'models.dart';

FsBridge createBridge() => _Stub();

class _Stub implements FsBridge {
  @override
  bool get isDesktop => false;
  @override
  bool get isWindows => false;
  @override
  String get platformLabel => 'unknown';
  @override
  Future<List<Episode>> scan(String root) async => [];
  @override
  Future<List<Episode>> demoEpisodes() async => buildDemoEpisodes();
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
  Future<String?> readSetting(String key) async => null;
  @override
  Future<void> writeSetting(String key, String value) async {}
  @override
  Future<bool> openUrl(String url) async => false;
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
  Future<void> clearSetting(String key) async {}
  @override
  Future<ReachResult> checkUrl(String url, Duration timeout) async =>
      const ReachResult(ok: false, elapsedMs: 0, error: 'unsupported');
  @override
  Future<SnapshotInfo> snapshotInfo() async => const SnapshotInfo(
    path: '~/.multi-platform-publisher/snapshots',
    supported: false,
    exists: false,
  );
  @override
  Future<String> readPublishJson(Episode ep) async {
    final raw = {
      for (final e in ep.meta.entries)
        if (e.key != '_meta_source' && e.key != 'error') e.key: e.value,
    };
    return '${const JsonEncoder.withIndent('  ').convert(raw)}\n';
  }

  @override
  Future<void> writePublishJson(Episode ep, String rawText) async {
    ep.meta = parsePublishJson(rawText);
  }

  @override
  Future<String?> exportTextFile(String fileName, String content) async => null;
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
