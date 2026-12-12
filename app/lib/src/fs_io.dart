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

  String get _settingsDir {
    final home =
        Platform.environment['HOME'] ??
        Platform.environment['USERPROFILE'] ??
        '.';
    return '$home/.onefish-flutter';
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
    if (!File('$dir/onefish/__main__.py').existsSync()) return null;
    for (final exe in ['python3', 'python', 'py']) {
      try {
        final r = await Process.run(exe, [
          '-m',
          'onefish',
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
}
