import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'demo_data.dart';
import 'fs_bridge.dart';
import 'logic.dart';
import 'models.dart';

FsBridge createBridge() => IoBridge();

const _videoExts = {'.mp4', '.mov', '.mkv', '.webm'};

class IoBridge implements FsBridge {
  final _linksCache = <String, Map<String, String>>{};

  @override
  bool get isDesktop => true;

  @override
  String get platformLabel =>
      '${Platform.operatingSystem} ${Platform.operatingSystemVersion}';

  String get _homeDir =>
      Platform.environment['HOME'] ??
      Platform.environment['USERPROFILE'] ??
      '.';

  String get _settingsDir => '$_homeDir/.multi-platform-publisher-flutter';

  // Pre-rename settings directory, read only for one-time migration.
  String get _legacySettingsDir => '$_homeDir/.onefish-flutter';

  /// Copy settings.json from the pre-rename directory when the new
  /// settings file does not exist yet, so preferences survive the rename.
  void _migrateSettings() {
    try {
      if (_settingsFile.existsSync()) return;
      final legacy = File('$_legacySettingsDir/settings.json');
      if (!legacy.existsSync()) return;
      Directory(_settingsDir).createSync(recursive: true);
      legacy.copySync(_settingsFile.path);
    } catch (_) {}
  }

  @override
  Future<List<Episode>> demoEpisodes() async => buildDemoEpisodes();

  Episode _describe(Directory d, Directory root, {bool isRoot = false}) {
    final videos = <File>[];
    final covers = <String, String?>{
      '4x3': null,
      '3x4': null,
      '16x9': null,
      'any': null,
    };
    final coverBytes = <String, Uint8List>{};
    var mtime = d.statSync().modified;
    try {
      for (final e in d.listSync()) {
        if (e is! File) continue;
        final name = e.uri.pathSegments.last;
        if (name.startsWith('.')) continue;
        final dot = name.lastIndexOf('.');
        final ext = dot < 0 ? '' : name.substring(dot).toLowerCase();
        if (_videoExts.contains(ext)) {
          videos.add(e);
        } else {
          final ratio = classifyCover(name);
          if (ratio != null && covers[ratio] == null) {
            covers[ratio] = e.path;
            try {
              coverBytes[ratio] = e.readAsBytesSync();
            } catch (_) {}
          }
        }
        final m = e.statSync().modified;
        if (m.isAfter(mtime)) mtime = m;
      }
    } catch (_) {}
    videos.sort((a, b) => b.lengthSync().compareTo(a.lengthSync()));
    // metadata
    Meta meta;
    final pj = File('${d.path}/publish.json');
    // metadata.md is the primary name; the legacy name is still read.
    File? md;
    for (final name in const ['metadata.md', '发布素材.md']) {
      final f = File('${d.path}/$name');
      if (f.existsSync()) {
        md = f;
        break;
      }
    }
    if (pj.existsSync()) {
      try {
        meta = parsePublishJson(pj.readAsStringSync());
      } catch (e) {
        meta = emptyMeta('publish.json');
        meta['error'] = 'err.publishParse|$e';
      }
    } else if (md != null) {
      final mdName = md.uri.pathSegments.last;
      try {
        meta = parsePublishMd(md.readAsStringSync(), mdName);
      } catch (e) {
        meta = emptyMeta(mdName);
        meta['error'] = 'err.mdRead|$e';
      }
    } else {
      meta = emptyMeta(null);
    }
    final rel = isRoot
        ? '.'
        : d.path.substring(root.path.length).replaceAll(RegExp(r'^[/\\]'), '');
    return Episode(
      id: rel,
      name: isRoot
          ? ((meta['title'] as String).isNotEmpty
                ? meta['title'] as String
                : root.uri.pathSegments.where((s) => s.isNotEmpty).last)
          : d.uri.pathSegments.where((s) => s.isNotEmpty).last,
      path: d.path,
      isRoot: isRoot,
      mtime: mtime,
      videoPath: videos.isEmpty ? null : videos.first.path,
      videoName: videos.isEmpty ? null : videos.first.uri.pathSegments.last,
      videoSize: videos.isEmpty ? 0 : videos.first.lengthSync(),
      covers: covers,
      coverBytes: coverBytes,
      metaSource: meta['_meta_source'] as String?,
      meta: meta,
    );
  }

  @override
  Future<List<Episode>> scan(String rootPath) async {
    var p = rootPath.trim();
    if (p.startsWith('~/')) {
      final home =
          Platform.environment['HOME'] ??
          Platform.environment['USERPROFILE'] ??
          '';
      p = '$home/${p.substring(2)}';
    }
    final root = Directory(p);
    if (!root.existsSync()) {
      throw 'err.rootMissing|$p';
    }
    final eps = <Episode>[];
    final rootEp = _describe(root, root, isRoot: true);
    if (rootEp.videoName != null || rootEp.metaSource != null) eps.add(rootEp);
    List<FileSystemEntity> entries;
    try {
      entries = root.listSync();
    } catch (e) {
      throw 'err.rootUnreadable|$p';
    }
    for (final e in entries) {
      if (e is Directory &&
          !e.uri.pathSegments.where((s) => s.isNotEmpty).last.startsWith('.')) {
        eps.add(_describe(e, root));
      }
    }
    eps.sort((a, b) => b.mtime.compareTo(a.mtime));
    return eps;
  }

  @override
  Future<String> saveOverride(
    Episode ep,
    String platformId,
    Map<String, dynamic> values,
  ) async {
    // Example episodes have no real folder; keep edits in memory.
    if (ep.path.startsWith('示例数据')) {
      _applyToMeta(ep, platformId, values);
      return 'err.saved';
    }
    final pj = File('${ep.path}/publish.json');
    final created = !pj.existsSync();
    Map<String, dynamic> raw;
    String note;
    if (!created) {
      try {
        final decoded = jsonDecode(pj.readAsStringSync());
        raw = decoded is Map
            ? Map<String, dynamic>.from(decoded)
            : <String, dynamic>{};
      } catch (e) {
        throw 'err.publishParseNoOverwrite';
      }
      note = 'err.saved';
    } else {
      raw = {
        for (final e in ep.meta.entries)
          if (e.key != '_meta_source' && e.key != 'error') e.key: e.value,
      };
      note = 'err.createdPublishJson';
    }
    final plats = raw['platforms'] is Map
        ? Map<String, dynamic>.from(raw['platforms'] as Map)
        : <String, dynamic>{};
    raw['platforms'] = plats;
    final override = plats[platformId] is Map
        ? Map<String, dynamic>.from(plats[platformId] as Map)
        : <String, dynamic>{};
    plats[platformId] = override;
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
    try {
      pj.writeAsStringSync(
        '${const JsonEncoder.withIndent('  ').convert(raw)}\n',
      );
    } catch (e) {
      throw 'err.writeFailed|${pj.path}';
    }
    _applyToMeta(ep, platformId, values);
    return note;
  }

  void _applyToMeta(
    Episode ep,
    String platformId,
    Map<String, dynamic> values,
  ) {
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
  }

  @override
  Future<Map<String, String>> loadLinks(Episode ep) async {
    if (_linksCache.containsKey(ep.path)) return _linksCache[ep.path]!;
    final f = File('${ep.path}/links.json');
    var out = <String, String>{};
    if (f.existsSync()) {
      try {
        final decoded = jsonDecode(f.readAsStringSync());
        if (decoded is Map) {
          decoded.forEach((k, v) {
            if (v is Map && v['url'] != null)
              out['$k'] = '${v['url']}';
            else if (v is String)
              out['$k'] = v;
          });
        }
      } catch (_) {
        return out; // do not cache parse failures
      }
    }
    _linksCache[ep.path] = out;
    return out;
  }

  @override
  Future<void> saveLinks(Episode ep, Map<String, String> links) async {
    _linksCache[ep.path] = Map.of(links);
    if (ep.path.startsWith('示例数据')) return;
    final now = DateTime.now().toIso8601String();
    final data = {
      for (final e in links.entries) e.key: {'url': e.value, 'saved_at': now},
    };
    try {
      File('${ep.path}/links.json').writeAsStringSync(
        '${const JsonEncoder.withIndent('  ').convert(data)}\n',
      );
    } catch (e) {
      _linksCache.remove(ep.path);
      throw 'err.writeFailed|${ep.path}/links.json';
    }
  }

  File get _settingsFile => File('$_settingsDir/settings.json');

  @override
  Future<String?> readSetting(String key) async {
    _migrateSettings();
    try {
      if (!_settingsFile.existsSync()) return null;
      final m = jsonDecode(_settingsFile.readAsStringSync());
      return m is Map ? m[key]?.toString() : null;
    } catch (_) {
      return null;
    }
  }

  @override
  Future<void> writeSetting(String key, String value) async {
    _migrateSettings();
    try {
      Directory(_settingsDir).createSync(recursive: true);
      var m = <String, dynamic>{};
      if (_settingsFile.existsSync()) {
        final decoded = jsonDecode(_settingsFile.readAsStringSync());
        if (decoded is Map) m = Map<String, dynamic>.from(decoded);
      }
      m[key] = value;
      _settingsFile.writeAsStringSync(jsonEncode(m));
    } catch (_) {}
  }

  @override
  Future<bool> openUrl(String url) async {
    try {
      final r = Platform.isMacOS
          ? await Process.run('open', [url])
          : Platform.isWindows
          ? await Process.run('rundll32', ['url.dll,FileProtocolHandler', url])
          : await Process.run('xdg-open', [url]);
      return r.exitCode == 0;
    } catch (_) {
      return false;
    }
  }

  @override
  Future<String?> pickFolder([String prompt = 'Choose root folder']) async {
    // No pub deps: use OS-native dialogs via shell tools.
    try {
      if (Platform.isMacOS) {
        final r = await Process.run('osascript', [
          '-e',
          'POSIX path of (choose folder with prompt "${prompt.replaceAll('"', '')}")',
        ]);
        final out = '${r.stdout}'.trim();
        return out.isEmpty ? null : out;
      }
      if (Platform.isWindows) {
        final r = await Process.run('powershell', [
          '-NoProfile',
          '-Command',
          "Add-Type -AssemblyName System.Windows.Forms; \$d=New-Object System.Windows.Forms.FolderBrowserDialog; \$d.Description='${prompt.replaceAll("'", '')}'; if(\$d.ShowDialog() -eq 'OK'){ \$d.SelectedPath }",
        ]);
        final out = '${r.stdout}'.trim();
        return out.isEmpty ? null : out;
      }
      final r = await Process.run('zenity', [
        '--file-selection',
        '--directory',
        '--title=$prompt',
      ]);
      final out = '${r.stdout}'.trim();
      return out.isEmpty ? null : out;
    } catch (_) {
      return null;
    }
  }

  @override
  Future<Map<String, bool?>?> checkLoginEngine(
    String engineDir,
    List<String> platformIds,
  ) async {
    final dir = engineDir.trim();
    if (dir.isEmpty || platformIds.isEmpty) return null;
    if (!File('$dir/publisher/__main__.py').existsSync()) return null;
    for (final exe in ['python3', 'python', 'py']) {
      try {
        final r = await Process.run(exe, [
          '-m',
          'publisher',
          'check-login',
          ...platformIds,
        ], workingDirectory: dir).timeout(const Duration(seconds: 180));
        // Last JSON object line on stdout wins (logs may precede it).
        for (final line in '${r.stdout}'.trim().split('\n').reversed) {
          try {
            final decoded = jsonDecode(line.trim());
            if (decoded is Map) {
              return {
                for (final id in platformIds)
                  id: decoded[id] is bool ? decoded[id] as bool : null,
              };
            }
          } catch (_) {}
        }
        return null;
      } catch (_) {
        continue; // try next interpreter name
      }
    }
    return null;
  }

  @override
  Future<void> clearSetting(String key) async {
    _migrateSettings();
    try {
      if (!_settingsFile.existsSync()) return;
      final decoded = jsonDecode(_settingsFile.readAsStringSync());
      if (decoded is! Map) return;
      final m = Map<String, dynamic>.from(decoded)..remove(key);
      _settingsFile.writeAsStringSync(jsonEncode(m));
    } catch (_) {}
  }

  // ---- Diagnostics / Developer mode ----

  @override
  Future<ReachResult> checkUrl(String url, Duration timeout) async {
    final sw = Stopwatch()..start();
    final client = HttpClient()..connectionTimeout = timeout;
    try {
      final req = await client.getUrl(Uri.parse(url)).timeout(timeout);
      // Plain probe: no credentials or cookies are attached, and
      // redirects are not followed — a 3xx already proves the host
      // answered.
      req.followRedirects = false;
      req.headers.set(HttpHeaders.userAgentHeader, 'MultiPlatformPublisher');
      final resp = await req.close().timeout(timeout);
      final status = resp.statusCode;
      // Headers are enough; drop the body unread.
      unawaited(resp.listen((_) {}, onError: (_) {}).cancel());
      return ReachResult(
        ok: true,
        statusCode: status,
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
      return ReachResult(
        ok: false,
        elapsedMs: sw.elapsedMilliseconds,
        error: '$e',
      );
    } finally {
      client.close(force: true);
    }
  }

  String get _snapshotDir => '$_homeDir/.multi-platform-publisher/snapshots';

  @override
  Future<SnapshotInfo> snapshotInfo() async {
    final dir = Directory(_snapshotDir);
    if (!dir.existsSync()) {
      return SnapshotInfo(path: _snapshotDir, supported: true, exists: false);
    }
    var count = 0;
    DateTime? latest;
    try {
      for (final e in dir.listSync(recursive: true)) {
        if (e is! File) continue;
        count++;
        final m = e.statSync().modified;
        if (latest == null || m.isAfter(latest)) latest = m;
      }
    } catch (_) {}
    return SnapshotInfo(
      path: _snapshotDir,
      supported: true,
      exists: true,
      fileCount: count,
      latest: latest,
    );
  }

  bool _isExample(Episode ep) => ep.path.startsWith('示例数据');

  String _serializedMeta(Episode ep) {
    final raw = {
      for (final e in ep.meta.entries)
        if (e.key != '_meta_source' && e.key != 'error') e.key: e.value,
    };
    return '${const JsonEncoder.withIndent('  ').convert(raw)}\n';
  }

  @override
  Future<String> readPublishJson(Episode ep) async {
    if (!_isExample(ep)) {
      final pj = File('${ep.path}/publish.json');
      if (pj.existsSync()) {
        try {
          return pj.readAsStringSync();
        } catch (_) {}
      }
    }
    return _serializedMeta(ep);
  }

  @override
  Future<void> writePublishJson(Episode ep, String rawText) async {
    // Caller validated the JSON; refresh in-memory metadata either way.
    final meta = parsePublishJson(rawText);
    if (!_isExample(ep)) {
      final pj = File('${ep.path}/publish.json');
      try {
        pj.writeAsStringSync(rawText.endsWith('\n') ? rawText : '$rawText\n');
      } catch (e) {
        throw 'err.writeFailed|${pj.path}';
      }
    }
    ep.meta = meta;
  }

  @override
  Future<String?> exportTextFile(String fileName, String content) async {
    try {
      final dir = Directory('$_settingsDir/diagnostics')
        ..createSync(recursive: true);
      final f = File('${dir.path}/$fileName');
      f.writeAsStringSync(content);
      return f.path;
    } catch (_) {
      return null;
    }
  }
}
