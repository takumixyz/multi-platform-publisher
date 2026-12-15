import 'dart:async';
import 'dart:convert';
import 'dart:js_interop';
import 'dart:js_interop_unsafe';

import 'demo_data.dart';
import 'engine_fill.dart';
import 'fs_bridge.dart';
import 'logic.dart';
import 'models.dart';

FsBridge createBridge() => WebBridge();

@JS('localStorage')
external _Storage get _localStorage;

extension type _Storage(JSObject _) implements JSObject {
  external String? getItem(String key);
  external void setItem(String key, String value);
  external void removeItem(String key);
}

@JS('window.open')
external void _windowOpen(String url, String target);

@JS('fetch')
external JSPromise<JSObject> _fetch(String url, JSObject init);

@JS('AbortController')
extension type _AbortController._(JSObject _) implements JSObject {
  external factory _AbortController();
  external JSObject get signal;
  external void abort();
}

@JS('document.createElement')
external JSObject _createElement(String tag);

@JS('encodeURIComponent')
external String _encodeURIComponent(String s);

class WebBridge implements FsBridge {
  final _links = <String, Map<String, String>>{};
  List<Episode>? _demo;

  @override
  bool get isDesktop => false;
  @override
  bool get isWindows => false;

  @override
  String get platformLabel => 'web';

  @override
  Future<List<Episode>> scan(String root) async => [];

  @override
  Future<List<Episode>> demoEpisodes() async => _demo ??= buildDemoEpisodes();

  @override
  Future<String> saveOverride(
    Episode ep,
    String platformId,
    Map<String, dynamic> values,
  ) async {
    final plats = ep.meta['platforms'] as Map<String, dynamic>;
    final override = plats.putIfAbsent(
      platformId,
      () => <String, dynamic>{},
    ) as Map<String, dynamic>;
    values.forEach((key, val) {
      if (key == 'cover') return;
      var v = val;
      if (key == 'chapters' && v is bool) v = v ? '智能生成' : '';
      if (key.contains('.')) {
        final parts = key.split('.');
        final sub = override.putIfAbsent(
          parts.first,
          () => <String, dynamic>{},
        ) as Map<String, dynamic>;
        sub[parts.last] = v;
      } else if (listMetaKeys.contains(key)) {
        override[key] = cleanListFor(key, v);
      } else {
        override[key] = v;
      }
    });
    return 'err.saved';
  }

  @override
  Future<Map<String, String>> loadLinks(Episode ep) async =>
      _links[ep.path] ?? {};

  @override
  Future<void> saveLinks(Episode ep, Map<String, String> links) async {
    _links[ep.path] = Map.of(links);
  }

  @override
  Future<String?> readSetting(String key) async {
    try {
      final value = _localStorage.getItem('multi-platform-publisher.$key');
      if (value != null) return value;
      // Pre-rename key: migrate the value once, then drop the old key.
      final legacy = _localStorage.getItem('onefish.$key');
      if (legacy != null) {
        _localStorage.setItem('multi-platform-publisher.$key', legacy);
        _localStorage.removeItem('onefish.$key');
      }
      return legacy;
    } catch (_) {
      return null;
    }
  }

  @override
  Future<void> writeSetting(String key, String value) async {
    try {
      _localStorage.setItem('multi-platform-publisher.$key', value);
      _localStorage.removeItem('onefish.$key');
    } catch (_) {}
  }

  @override
  Future<bool> openUrl(String url) async {
    try {
      _windowOpen(url, '_blank');
      return true;
    } catch (_) {
      return false;
    }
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
  Future<void> clearSetting(String key) async {
    try {
      _localStorage.removeItem('multi-platform-publisher.$key');
      _localStorage.removeItem('onefish.$key');
    } catch (_) {}
  }

  // ---- Diagnostics / Developer mode ----

  @override
  Future<ReachResult> checkUrl(String url, Duration timeout) async {
    final sw = Stopwatch()..start();
    final controller = _AbortController();
    final timer = Timer(timeout, () => controller.abort());
    try {
      // no-cors: the response is opaque (status unreadable, reported
      // as 0), but a resolved fetch still proves the host answered.
      // No credentials are sent.
      final init =
          <String, Object?>{
                'method': 'GET',
                'mode': 'no-cors',
                'credentials': 'omit',
                'signal': controller.signal,
              }.jsify()
              as JSObject;
      final resp = await _fetch(url, init).toDart.timeout(timeout);
      final status = resp.getProperty<JSNumber?>('status'.toJS);
      return ReachResult(
        ok: true,
        statusCode: status?.toDartInt ?? 0,
        elapsedMs: sw.elapsedMilliseconds,
      );
    } on TimeoutException {
      return ReachResult(
        ok: false,
        elapsedMs: sw.elapsedMilliseconds,
        timedOut: true,
        error: 'timeout',
      );
    } catch (e) {
      final aborted = sw.elapsed >= timeout;
      return ReachResult(
        ok: false,
        elapsedMs: sw.elapsedMilliseconds,
        timedOut: aborted,
        error: aborted ? 'timeout' : '$e',
      );
    } finally {
      timer.cancel();
    }
  }

  @override
  Future<SnapshotInfo> snapshotInfo() async => const SnapshotInfo(
    path: '~/.multi-platform-publisher/snapshots',
    supported: false,
    exists: false,
  );

  String _serializedMeta(Episode ep) {
    final raw = {
      for (final e in ep.meta.entries)
        if (e.key != '_meta_source' && e.key != 'error') e.key: e.value,
    };
    return '${const JsonEncoder.withIndent('  ').convert(raw)}\n';
  }

  @override
  Future<String> readPublishJson(Episode ep) async => _serializedMeta(ep);

  @override
  Future<void> writePublishJson(Episode ep, String rawText) async {
    ep.meta = parsePublishJson(rawText);
  }

  // ---- Uninstall / Remove data (docs/uninstall.md) ----
  // Web data is localStorage only; caches/logs live in memory.

  @override
  Future<List<DataLocation>> dataLocations({String rootPath = ''}) async => [
    for (final key in knownSettingKeys)
      DataLocation(
        'localStorage: multi-platform-publisher.$key',
        key == 'loginStates'
            ? DataCategory.signIn
            : key == 'history'
            ? DataCategory.history
            : DataCategory.settings,
        exists:
            _localStorage.getItem('multi-platform-publisher.$key') != null ||
            _localStorage.getItem('onefish.$key') != null,
      ),
  ];

  @override
  Future<RemovalResult> clearCachesAndLogs() async => const RemovalResult();

  @override
  Future<RemovalResult> removeAppData({
    required bool keepUserData,
    String rootPath = '',
  }) async {
    if (keepUserData) return clearCachesAndLogs();
    final removed = <String>[];
    for (final key in knownSettingKeys) {
      for (final prefix in ['multi-platform-publisher', 'onefish']) {
        try {
          if (_localStorage.getItem('$prefix.$key') != null) {
            removed.add('localStorage: $prefix.$key');
          }
          _localStorage.removeItem('$prefix.$key');
        } catch (_) {}
      }
    }
    _links.clear();
    return RemovalResult(removed: removed);
  }

  @override
  Future<String?> exportTextFile(String fileName, String content) async {
    try {
      final a = _createElement('a');
      a.setProperty(
        'href'.toJS,
        'data:text/plain;charset=utf-8,${_encodeURIComponent(content)}'.toJS,
      );
      a.setProperty('download'.toJS, fileName.toJS);
      a.callMethod('click'.toJS);
      return fileName;
    } catch (_) {
      return null;
    }
  }

  @override
  Future<MigrationResult> migrateWorkspace(
    String fromRoot,
    String toRoot,
  ) async => const MigrationResult();
}
