import 'dart:async';
import 'dart:collection';
import 'dart:convert';
import 'dart:io';
import 'dart:isolate';

import 'package:flutter/services.dart';

import 'demo_data.dart';
import 'engine_fill.dart';
import 'fs_bridge.dart';
import 'logic.dart';
import 'login_state.dart';
import 'models.dart';

FsBridge createBridge() => IoBridge();

const _videoExts = {'.mp4', '.mov', '.mkv', '.webm'};
const _bookmarkChannel = MethodChannel(
  'com.takumixyz.multiPlatformPublisher/bookmarks',
);

/// Lazily reads cover bytes from disk only when indexed (for legacy/test
/// callers), so [IoBridge.scan] keeps zero cover image bytes in RAM.
class LazyCoverBytesMap extends MapBase<String, Uint8List> {
  final Map<String, String?> _covers;
  LazyCoverBytesMap(this._covers);

  @override
  Uint8List? operator [](Object? key) {
    if (key is! String) return null;
    final path = _covers[key];
    if (path == null || path.isEmpty) return null;
    try {
      return File(path).readAsBytesSync();
    } catch (_) {
      return null;
    }
  }

  @override
  Iterable<String> get keys => [
    for (final e in _covers.entries)
      if (e.value != null && e.value!.isNotEmpty) e.key,
  ];

  @override
  void operator []=(String key, Uint8List value) =>
      throw UnsupportedError('Read-only lazy cover map');

  @override
  void clear() => throw UnsupportedError('Read-only lazy cover map');

  @override
  Uint8List? remove(Object? key) =>
      throw UnsupportedError('Read-only lazy cover map');
}

Episode _describeDir(Directory d, Directory root, {bool isRoot = false}) {
  final videos = <(File, int)>[];
  final covers = <String, String?>{
    '4x3': null,
    '3x4': null,
    '16x9': null,
    '6x7': null,
    'any': null,
  };
  var mtime = d.statSync().modified;
  try {
    for (final e in d.listSync()) {
      if (e is! File) continue;
      final name = e.uri.pathSegments.last;
      if (name.startsWith('.')) continue;
      final FileStat st;
      try {
        st = e.statSync();
      } catch (_) {
        continue;
      }
      final dot = name.lastIndexOf('.');
      final ext = dot < 0 ? '' : name.substring(dot).toLowerCase();
      if (_videoExts.contains(ext)) {
        videos.add((e, st.size));
      } else {
        final ratio = classifyCover(name);
        if (ratio != null && covers[ratio] == null) {
          covers[ratio] = e.path;
        }
      }
      if (st.modified.isAfter(mtime)) mtime = st.modified;
    }
  } catch (_) {}
  videos.sort((a, b) => b.$2.compareTo(a.$2));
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
              : root.uri.pathSegments.lastWhere(
                  (s) => s.isNotEmpty,
                  orElse: () => root.path,
                ))
        : d.uri.pathSegments.lastWhere(
            (s) => s.isNotEmpty,
            orElse: () => d.path,
          ),
    path: d.path,
    isRoot: isRoot,
    mtime: mtime,
    videoPath: videos.isEmpty ? null : videos.first.$1.path,
    videoName: videos.isEmpty ? null : videos.first.$1.uri.pathSegments.last,
    videoSize: videos.isEmpty ? 0 : videos.first.$2,
    covers: covers,
    coverBytes: LazyCoverBytesMap(covers),
    metaSource: meta['_meta_source'] as String?,
    meta: meta,
  );
}

List<Episode> _scanRootIsolate(String expandedPath) {
  final root = Directory(expandedPath);
  if (!root.existsSync()) {
    throw 'err.rootMissing|$expandedPath';
  }
  final eps = <Episode>[];
  final rootEp = _describeDir(root, root, isRoot: true);
  if (rootEp.videoName != null || rootEp.metaSource != null) eps.add(rootEp);
  List<FileSystemEntity> entries;
  try {
    entries = root.listSync();
  } catch (e) {
    throw 'err.rootUnreadable|$expandedPath';
  }
  for (final e in entries) {
    if (e is Directory &&
        !e.uri.pathSegments
            .lastWhere((s) => s.isNotEmpty, orElse: () => '')
            .startsWith('.')) {
      eps.add(_describeDir(e, root));
    }
  }
  eps.sort((a, b) => b.mtime.compareTo(a.mtime));
  return eps;
}

Future<List<Episode>> _runScanIsolate(String expandedPath) =>
    Isolate.run(() => _scanRootIsolate(expandedPath));

class IoBridge implements FsBridge {
  final _linksCache = <String, Map<String, String>>{};
  Map<String, dynamic>? _settingsCache;
  Future<void> _settingsWriteChain = Future<void>.value();
  Process? _engineProc;
  Process? _engineBootProc;
  Completer<String?>? _engineBootCompleter;
  String? _engineBaseUrl;
  String? _engineDir;
  Future<String?>? _engineStarting;
  HttpClient? _engineHttp;
  bool? _enginePlaywrightOk;
  int _engineGen = 0;

  @override
  bool get isDesktop => true;
  @override
  bool get isWindows => Platform.isWindows;

  @override
  String get platformLabel =>
      '${Platform.operatingSystem} ${Platform.operatingSystemVersion}';

  String get _homeDir => Platform.isWindows
      ? (Platform.environment['USERPROFILE'] ??
            Platform.environment['HOME'] ??
            '.')
      : (Platform.environment['HOME'] ??
            Platform.environment['USERPROFILE'] ??
            '.');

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

  @override
  Future<List<Episode>> scan(String rootPath) =>
      _runScanIsolate(_expandHome(rootPath));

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

  Map<String, dynamic> _ensureSettingsLoaded() {
    final cached = _settingsCache;
    if (cached != null) return cached;
    _migrateSettings();
    var loaded = <String, dynamic>{};
    try {
      if (_settingsFile.existsSync()) {
        final decoded = jsonDecode(_settingsFile.readAsStringSync());
        if (decoded is Map) loaded = Map<String, dynamic>.from(decoded);
      }
    } catch (_) {
      // Recover from corrupt settings.json instead of permanently blocking saves.
      loaded = <String, dynamic>{};
    }
    _settingsCache = loaded;
    return loaded;
  }

  Future<void> _flushSettingsSnapshot(Map<String, dynamic> snapshot) {
    final encoded = jsonEncode(snapshot);
    final next = _settingsWriteChain.then((_) async {
      File? tmp;
      try {
        final dir = Directory(_settingsDir);
        if (!await dir.exists()) {
          await dir.create(recursive: true);
        }
        tmp = File(
          '${_settingsFile.path}.${DateTime.now().microsecondsSinceEpoch}.tmp',
        );
        await tmp.writeAsString(encoded, flush: true);
        await tmp.rename(_settingsFile.path);
      } catch (_) {
        try {
          if (tmp != null && await tmp.exists()) await tmp.delete();
        } catch (_) {}
        try {
          await _settingsFile.writeAsString(encoded, flush: true);
        } catch (_) {}
      }
    });
    _settingsWriteChain = next.catchError((_) {});
    return next;
  }

  @override
  Future<String?> readSetting(String key) async {
    return _ensureSettingsLoaded()[key]?.toString();
  }

  @override
  Future<void> writeSetting(String key, String value) async {
    final m = _ensureSettingsLoaded();
    m[key] = value;
    await _flushSettingsSnapshot(Map<String, dynamic>.from(m));
  }

  @override
  Future<bool> openUrl(String url) async {
    try {
      final r = Platform.isMacOS
          ? await Process.run('open', [url])
          : Platform.isWindows
          ? await Process.run(
              'powershell',
              [
                '-NoProfile',
                '-WindowStyle',
                'Hidden',
                '-Command',
                r'Start-Process -FilePath $env:FAMA_OPEN_URL',
              ],
              environment: {'FAMA_OPEN_URL': url},
            )
          : await Process.run('xdg-open', [url]);
      return r.exitCode == 0;
    } catch (_) {
      return false;
    }
  }

  @override
  Future<String?> pickFolder([String prompt = 'Choose root folder']) async {
    // No pub deps: use OS-native dialogs / MethodChannel on macOS sandbox.
    try {
      if (Platform.isMacOS) {
        try {
          final res = await _bookmarkChannel.invokeMapMethod<String, dynamic>(
            'pickFolderWithBookmark',
            {'prompt': prompt},
          );
          if (res == null) return null;
          final picked = '${res['path'] ?? ''}'.trim();
          final bookmark = '${res['bookmark'] ?? ''}'.trim();
          if (picked.isNotEmpty && bookmark.isNotEmpty) {
            await _saveMacosBookmark(picked, bookmark);
          }
          return picked.isEmpty ? null : picked;
        } on MissingPluginException {
          // Headless tests / non-runner embeds: fall back to osascript below.
        } catch (_) {
          return null;
        }
        final r = await Process.run('osascript', [
          '-e',
          'POSIX path of (choose folder with prompt "${prompt.replaceAll('\\', '').replaceAll('"', '')}")',
        ]);
        final out = '${r.stdout}'.trim();
        return out.isEmpty ? null : out;
      }
      if (Platform.isWindows) {
        final r = await Process.run(
          'powershell',
          [
            '-NoProfile',
            '-WindowStyle',
            'Hidden',
            '-STA',
            '-Command',
            r'[Console]::OutputEncoding=(New-Object System.Text.UTF8Encoding $false); '
                r'Add-Type -AssemblyName System.Windows.Forms; '
                r'$d=New-Object System.Windows.Forms.FolderBrowserDialog; '
                r'$d.Description=$env:FAMA_PICK_PROMPT; '
                r'if($d.ShowDialog() -eq "OK"){ [Console]::Out.Write($d.SelectedPath) }',
          ],
          environment: {'FAMA_PICK_PROMPT': prompt},
          stdoutEncoding: utf8,
        );
        final out = '${r.stdout}'.trim();
        return out.isEmpty ? null : out;
      }
      try {
        final r = await Process.run('zenity', [
          '--file-selection',
          '--directory',
          '--title=$prompt',
        ], stdoutEncoding: utf8);
        final out = '${r.stdout}'.trim();
        if (out.isNotEmpty || r.exitCode == 1) return out.isEmpty ? null : out;
      } catch (_) {
        // zenity not installed; try KDE kdialog below.
      }
      final r = await Process.run('kdialog', [
        '--getexistingdirectory',
        _homeDir,
        '--title',
        prompt,
      ], stdoutEncoding: utf8);
      final out = '${r.stdout}'.trim();
      return out.isEmpty ? null : out;
    } catch (_) {
      return null;
    }
  }

  Future<Map<String, String>> _loadMacosBookmarks() async {
    final raw = await readSetting('macosBookmarks');
    if (raw == null || raw.isEmpty) return {};
    try {
      final decoded = jsonDecode(raw);
      if (decoded is! Map) return {};
      return {
        for (final e in decoded.entries)
          if (e.value is String && (e.value as String).isNotEmpty)
            '${e.key}': e.value as String,
      };
    } catch (_) {
      return {};
    }
  }

  Future<void> _saveMacosBookmark(String path, String bookmark) async {
    final norm = normalizeWorkspacePath(path, isWindows: false);
    if (norm.isEmpty || bookmark.isEmpty) return;
    final map = await _loadMacosBookmarks();
    map[norm] = bookmark;
    await writeSetting('macosBookmarks', jsonEncode(map));
  }

  @override
  Future<void> restoreFolderAccess(String path) async {
    final expanded = _expandHome(path);
    if (!Platform.isMacOS || expanded.isEmpty) return;
    try {
      final map = await _loadMacosBookmarks();
      final norm = normalizeWorkspacePath(expanded, isWindows: false);
      final bookmark = map[norm] ?? map[expanded] ?? map[path.trim()];
      if (bookmark == null || bookmark.isEmpty) return;
      final res = await _bookmarkChannel.invokeMapMethod<String, dynamic>(
        'resolveBookmark',
        {'bookmark': bookmark},
      );
      if (res != null &&
          res['stale'] == true &&
          res['bookmark'] is String &&
          (res['bookmark'] as String).isNotEmpty) {
        await _saveMacosBookmark(norm, res['bookmark'] as String);
      }
    } on MissingPluginException {
      // Ignore when native runner channel is not registered (unit tests).
    } catch (_) {}
  }

  List<String> _pythonCandidates([String engineDir = '']) {
    final venvCandidates = <String>[];
    if (engineDir.isNotEmpty) {
      final sep = Platform.pathSeparator;
      final paths = Platform.isWindows
          ? [
              '$engineDir$sep.venv${sep}Scripts${sep}python.exe',
              '$engineDir$sep.venv${sep}Scripts${sep}python3.exe',
            ]
          : [
              '$engineDir/.venv/bin/python3',
              '$engineDir/.venv/bin/python',
            ];
      for (final p in paths) {
        if (File(p).existsSync()) venvCandidates.add(p);
      }
    }
    if (Platform.isWindows) {
      return [...venvCandidates, 'py', 'python', 'python3'];
    }
    if (Platform.isMacOS) {
      // Finder-launched GUI apps inherit a minimal PATH (/usr/bin:/bin); probe
      // standard Homebrew, python.org, pyenv and Conda locations before falling
      // back to PATH names.
      final explicit = <String>[
        '/opt/homebrew/bin/python3',
        '/usr/local/bin/python3',
        '/Library/Frameworks/Python.framework/Versions/Current/bin/python3',
        '$_homeDir/.pyenv/shims/python3',
        '$_homeDir/miniforge3/bin/python3',
        '$_homeDir/miniconda3/bin/python3',
        '$_homeDir/anaconda3/bin/python3',
      ];
      return [
        ...venvCandidates,
        for (final p in explicit)
          if (File(p).existsSync()) p,
        'python3',
        'python',
      ];
    }
    return [...venvCandidates, 'python3', 'python'];
  }

  Map<String, String> get _pythonEnv {
    final env = <String, String>{
      'PYTHONUTF8': '1',
      'PYTHONIOENCODING': 'utf-8',
    };
    if (Platform.isMacOS) {
      final currentPath = Platform.environment['PATH'] ?? '/usr/bin:/bin';
      final extras = <String>[
        '/opt/homebrew/bin',
        '/usr/local/bin',
        '/Library/Frameworks/Python.framework/Versions/Current/bin',
        '$_homeDir/.pyenv/shims',
      ];
      final existing = currentPath.split(':').toSet();
      final merged = [
        for (final p in extras)
          if (!existing.contains(p)) p,
        currentPath,
      ].join(':');
      env['PATH'] = merged;
    }
    return env;
  }

  HttpClient _getEngineHttp() {
    return _engineHttp ??= HttpClient()
      ..idleTimeout = const Duration(seconds: 30);
  }

  Future<void> _killProcessTree(Process proc) async {
    if (Platform.isWindows) {
      try {
        await Process.run('taskkill', ['/F', '/T', '/PID', '${proc.pid}']);
        return;
      } catch (_) {}
    }
    try {
      proc.kill(ProcessSignal.sigterm);
    } catch (_) {}
    try {
      await proc.exitCode.timeout(const Duration(seconds: 1));
    } catch (_) {
      try {
        proc.kill(ProcessSignal.sigkill);
      } catch (_) {}
    }
  }

  Future<String?> _ensureEngine(String engineDir, {String rootPath = ''}) async {
    final targetDir = _expandHome(engineDir);
    while (true) {
      final pending = _engineStarting;
      if (pending != null) {
        final existing = await pending;
        if (existing != null && _engineDir == targetDir) return existing;
        if (_engineStarting != null) continue;
      }
      if (_engineProc != null &&
          _engineBaseUrl != null &&
          _engineDir == targetDir) {
        return _engineBaseUrl;
      }
      final f = _startOrReuseEngine(targetDir, rootPath: rootPath);
      _engineStarting = f;
      try {
        return await f;
      } finally {
        if (identical(_engineStarting, f)) _engineStarting = null;
      }
    }
  }

  Future<String?> _startOrReuseEngine(
    String engineDir, {
    String rootPath = '',
  }) async {
    final gen = _engineGen;
    final dir = _expandHome(engineDir);
    if (dir.isEmpty || !File('$dir/publisher/__main__.py').existsSync()) {
      return null;
    }
    if (_engineProc != null && _engineBaseUrl != null && _engineDir == dir) {
      return _engineBaseUrl;
    }
    if (_engineProc != null && _engineDir != dir) {
      await _disposeRunningEngine();
    }
    if (gen != _engineGen) return null;
    final expandedRoot = _expandHome(rootPath);
    for (final exe in _pythonCandidates(dir)) {
      if (gen != _engineGen) return null;
      Process? proc;
      try {
        proc = await Process.start(
          exe,
          [
            '-m',
            'publisher',
            'serve',
            '--port',
            '0',
            '--no-open',
            '--parent-stdin',
            if (expandedRoot.isNotEmpty) ...['--root', expandedRoot],
          ],
          workingDirectory: dir,
          environment: _pythonEnv,
        );
      } catch (_) {
        continue;
      }
      if (gen != _engineGen) {
        await _killProcessTree(proc);
        return null;
      }
      final urlCompleter = Completer<String?>();
      _engineBootProc = proc;
      _engineBootCompleter = urlCompleter;
      proc.stdout
          .transform(const Utf8Decoder(allowMalformed: true))
          .transform(const LineSplitter())
          .listen(
            (line) {
              if (!urlCompleter.isCompleted) {
                final u = parseSidecarUrlLine(line);
                if (u != null) urlCompleter.complete(u);
              }
            },
            onDone: () {
              if (!urlCompleter.isCompleted) urlCompleter.complete(null);
            },
            onError: (_) {
              if (!urlCompleter.isCompleted) urlCompleter.complete(null);
            },
          );
      unawaited(proc.stderr.drain<void>().catchError((_) {}));
      String? url;
      try {
        url = await urlCompleter.future.timeout(
          const Duration(seconds: 12),
          onTimeout: () => null,
        );
      } finally {
        if (identical(_engineBootProc, proc)) _engineBootProc = null;
        if (identical(_engineBootCompleter, urlCompleter)) {
          _engineBootCompleter = null;
        }
      }
      if (gen != _engineGen) {
        await _killProcessTree(proc);
        return null;
      }
      if (url != null) {
        final started = proc;
        _engineProc = started;
        _engineBaseUrl = url;
        _engineDir = dir;
        _enginePlaywrightOk = null;
        unawaited(
          started.exitCode.then((_) {
            if (_engineProc == started) {
              _engineProc = null;
              _engineBaseUrl = null;
              _engineDir = null;
              _enginePlaywrightOk = null;
            }
          }),
        );
        return url;
      }
      await _killProcessTree(proc);
    }
    return null;
  }

  Future<({int status, String body})?> _engineGet(
    String baseUrl,
    String path, {
    Duration timeout = const Duration(seconds: 10),
  }) async {
    final client = _getEngineHttp()..connectionTimeout = timeout;
    try {
      final req = await client
          .getUrl(Uri.parse('$baseUrl$path'))
          .timeout(timeout);
      final resp = await req.close().timeout(timeout);
      final body = await utf8.decoder.bind(resp).join().timeout(timeout);
      return (status: resp.statusCode, body: body);
    } catch (_) {
      return null;
    }
  }

  Future<({int status, String body})?> _enginePost(
    String baseUrl,
    String path,
    Map<String, Object?> payload, {
    Duration timeout = const Duration(seconds: 15),
  }) async {
    final client = _getEngineHttp()..connectionTimeout = timeout;
    try {
      final req = await client
          .postUrl(Uri.parse('$baseUrl$path'))
          .timeout(timeout);
      req.headers.contentType = ContentType.json;
      req.add(utf8.encode(jsonEncode(payload)));
      final resp = await req.close().timeout(timeout);
      final body = await utf8.decoder.bind(resp).join().timeout(timeout);
      return (status: resp.statusCode, body: body);
    } catch (_) {
      return null;
    }
  }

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
    final baseUrl = await _ensureEngine(engineDir, rootPath: rootPath);
    if (baseUrl == null) return null;
    // Cache positive Playwright availability per running sidecar so repeated
    // fills don't incur a full GET /api/state workspace rescan every time.
    // Never cache a negative result so installing Playwright/Camoucat works
    // immediately without restarting the sidecar.
    if (_enginePlaywrightOk != true) {
      final stateResp = await _engineGet(baseUrl, '/api/state?lang=$lang');
      if (stateResp == null) return null;
      try {
        final st = jsonDecode(stateResp.body);
        if (st is Map && st['playwright'] is Map) {
          final pw = st['playwright'] as Map;
          if (pw['available'] == true) {
            _enginePlaywrightOk = true;
          } else {
            return EngineFillStart(
              error: pw['message']?.toString() ?? 'Playwright unavailable',
            );
          }
        }
      } catch (_) {}
    }
    final fillResp = await _enginePost(baseUrl, '/api/fill', {
      'root': _expandHome(rootPath),
      'episode_id': episodeId,
      'platforms': platformIds,
      'parallel': parallel,
      'debug': debug,
      'lang': lang,
      'meta': ?meta,
      'browser': ?browser,
    });
    if (fillResp == null) return null;
    try {
      final decoded = jsonDecode(fillResp.body);
      if (decoded is Map && decoded['ok'] == true && decoded['run_id'] is String) {
        return EngineFillStart(runId: decoded['run_id'] as String);
      }
      if (decoded is Map && decoded['message'] is String) {
        return EngineFillStart(error: decoded['message'] as String);
      }
    } catch (_) {}
    return null;
  }

  @override
  Future<EngineRunSnapshot?> pollEngineRun(String runId) async {
    final baseUrl = _engineBaseUrl;
    if (baseUrl == null || runId.isEmpty) return null;
    final resp = await _engineGet(
      baseUrl,
      '/api/run?id=${Uri.encodeQueryComponent(runId)}',
    );
    if (resp == null || resp.status != 200) return null;
    return parseEngineRunJson(resp.body);
  }

  @override
  Future<bool> retryEnginePlatform(
    String runId,
    String platformId,
    String lang,
  ) async {
    final baseUrl = _engineBaseUrl;
    if (baseUrl == null || runId.isEmpty) return false;
    final resp = await _enginePost(baseUrl, '/api/retry', {
      'run_id': runId,
      'platform': platformId,
      'lang': lang,
    });
    if (resp == null || resp.status != 200) return false;
    try {
      final decoded = jsonDecode(resp.body);
      return decoded is Map && decoded['ok'] == true;
    } catch (_) {
      return false;
    }
  }

  @override
  Future<String?> viewEnginePlatform(String platformId, String lang) async {
    final baseUrl = _engineBaseUrl;
    if (baseUrl == null) return null;
    final resp = await _enginePost(baseUrl, '/api/view', {
      'platform': platformId,
      'lang': lang,
    });
    if (resp == null) return null;
    try {
      final decoded = jsonDecode(resp.body);
      return decoded is Map ? decoded['message']?.toString() : null;
    } catch (_) {
      return null;
    }
  }

  @override
  Future<BrowserStatusSnapshot?> fetchBrowserStatus(
    String engineDir, {
    String rootPath = '',
  }) async {
    final baseUrl = await _ensureEngine(engineDir, rootPath: rootPath);
    if (baseUrl == null) return null;
    final resp = await _engineGet(baseUrl, '/api/browser');
    if (resp == null || resp.status != 200) return null;
    return parseBrowserStatusJson(resp.body);
  }

  @override
  Future<BrowserSaveResult?> saveBrowserSettings(
    String engineDir,
    BrowserSettingsData settings, {
    bool includeAutoResume = false,
    bool acceptRisk = false,
    String rootPath = '',
  }) async {
    final baseUrl = await _ensureEngine(engineDir, rootPath: rootPath);
    if (baseUrl == null) return null;
    final resp = await _enginePost(
      baseUrl,
      '/api/browser',
      settings.toPostJson(
        includeAutoResume: includeAutoResume,
        acceptRisk: acceptRisk,
      ),
    );
    if (resp == null) return null;
    return parseBrowserSaveJson(resp.body);
  }

  @override
  Future<EngineFillStart?> startBrowserInstall(
    String engineDir, {
    String target = 'camoucat',
    String rootPath = '',
  }) async {
    final baseUrl = await _ensureEngine(engineDir, rootPath: rootPath);
    if (baseUrl == null) return null;
    _enginePlaywrightOk = null;
    final resp = await _enginePost(baseUrl, '/api/browser/install', {
      'target': target,
    });
    if (resp == null) return null;
    try {
      final decoded = jsonDecode(resp.body);
      if (decoded is Map &&
          decoded['ok'] == true &&
          decoded['run_id'] is String) {
        return EngineFillStart(runId: decoded['run_id'] as String);
      }
      if (decoded is Map) {
        final msg =
            decoded['message']?.toString() ?? decoded['error']?.toString();
        if (msg != null && msg.isNotEmpty) {
          return EngineFillStart(error: msg);
        }
      }
    } catch (_) {}
    return null;
  }

  Future<void> _disposeRunningEngine() async {
    final proc = _engineProc;
    final baseUrl = _engineBaseUrl;
    _engineProc = null;
    _engineBaseUrl = null;
    _engineDir = null;
    _enginePlaywrightOk = null;
    if (baseUrl != null) {
      await _enginePost(
        baseUrl,
        '/api/shutdown',
        const {},
        timeout: const Duration(milliseconds: 1500),
      );
    }
    if (proc != null) {
      try {
        await proc.stdin.close();
      } catch (_) {}
      // Give the Python sidecar time to cleanly close Playwright & browsers
      // before force-killing the process tree.
      var exited = false;
      try {
        await proc.exitCode.timeout(const Duration(seconds: 4));
        exited = true;
      } catch (_) {}
      if (!exited) {
        await _killProcessTree(proc);
      }
    }
    _engineHttp?.close(force: true);
    _engineHttp = null;
  }

  @override
  Future<void> disposeEngine() async {
    _engineGen++;
    final bootCompleter = _engineBootCompleter;
    _engineBootCompleter = null;
    if (bootCompleter != null && !bootCompleter.isCompleted) {
      bootCompleter.complete(null);
    }
    final bootProc = _engineBootProc;
    _engineBootProc = null;
    if (bootProc != null) {
      await _killProcessTree(bootProc);
    }
    final pending = _engineStarting;
    if (pending != null) {
      try {
        await pending.timeout(const Duration(seconds: 2));
      } catch (_) {}
    }
    await _disposeRunningEngine();
  }

  @override
  Future<Map<String, bool?>?> checkLoginEngine(
    String engineDir,
    List<String> platformIds,
  ) async {
    final dir = _expandHome(engineDir);
    if (dir.isEmpty || platformIds.isEmpty) return null;
    if (!File('$dir/publisher/__main__.py').existsSync()) return null;
    // Reuse the active sidecar when running so Playwright browser-profile
    // sessions do not collide across two browser processes.
    final baseUrl = _engineBaseUrl;
    if (_engineProc != null && baseUrl != null && _engineDir == dir) {
      final start = await _enginePost(baseUrl, '/api/check-login', {
        'platforms': platformIds,
        'lang': 'en',
      });
      if (start != null && start.status == 200) {
        String? runId;
        try {
          final decoded = jsonDecode(start.body);
          if (decoded is Map && decoded['ok'] == true) {
            runId = decoded['run_id']?.toString();
          }
        } catch (_) {}
        if (runId != null && runId.isNotEmpty) {
          var nullPolls = 0;
          for (var i = 0; i < 300; i++) {
            await Future<void>.delayed(const Duration(milliseconds: 600));
            final poll = await _engineGet(
              baseUrl,
              '/api/run?id=${Uri.encodeQueryComponent(runId)}',
            );
            if (poll == null) {
              nullPolls++;
              if (nullPolls >= 5) break;
              continue;
            }
            nullPolls = 0;
            try {
              final raw = jsonDecode(poll.body);
              final status = raw is Map && raw['run'] is Map
                  ? (raw['run'] as Map)['status']
                  : null;
              if (status == 'running') continue;
              return parseEngineLoginRunJson(poll.body, platformIds);
            } catch (_) {
              break;
            }
          }
          return null;
        }
      }
    }
    for (final exe in _pythonCandidates(dir)) {
      Process? proc;
      try {
        proc = await Process.start(
          exe,
          [
            '-m',
            'publisher',
            'check-login',
            '--platforms',
            platformIds.join(','),
            '--json',
          ],
          workingDirectory: dir,
          environment: _pythonEnv,
        );
        final outFuture = proc.stdout
            .transform(const Utf8Decoder(allowMalformed: true))
            .join();
        final errDrain = proc.stderr.drain<void>().catchError((_) {});
        try {
          await proc.exitCode.timeout(const Duration(seconds: 180));
        } on TimeoutException {
          unawaited(outFuture.catchError((_) => ''));
          await _killProcessTree(proc);
          return null;
        }
        await errDrain;
        final stdoutText = await outFuture.timeout(
          const Duration(seconds: 2),
          onTimeout: () => '',
        );
        final parsed = parseCheckLoginOutput(stdoutText, platformIds);
        if (parsed != null) return parsed;
        // No JSON from this interpreter (e.g. the Windows python3
        // Store stub): fall through to the next name.
      } catch (_) {
        if (proc != null) await _killProcessTree(proc);
        continue; // try next interpreter name
      }
    }
    return null;
  }

  @override
  Future<void> clearSetting(String key) async {
    final m = _ensureSettingsLoaded();
    if (!m.containsKey(key) && !_settingsFile.existsSync()) return;
    m.remove(key);
    await _flushSettingsSnapshot(Map<String, dynamic>.from(m));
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
    if (!await dir.exists()) {
      return SnapshotInfo(path: _snapshotDir, supported: true, exists: false);
    }
    var count = 0;
    DateTime? latest;
    try {
      await for (final e in dir.list(recursive: true)) {
        if (e is! File) continue;
        count++;
        final m = (await e.stat()).modified;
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

  // ---- Uninstall / Remove data (docs/uninstall.md) ----
  // Note: on sandboxed macOS, $_homeDir is the app container, so
  // these paths are the container copies; the Python engine's real
  // ~/.multi-platform-publisher is removed by the macOS uninstall
  // script / Homebrew zap, not from inside the sandbox.

  String get _engineHome => '$_homeDir/.multi-platform-publisher';
  String get _legacyEngineHome => '$_homeDir/.onefish';
  String get _diagnosticsDir => '$_settingsDir/diagnostics';

  @override
  Future<List<DataLocation>> dataLocations({String rootPath = ''}) async {
    final expandedRoot = _expandHome(rootPath);
    Future<DataLocation> loc(String path, DataCategory c) async => DataLocation(
      path,
      c,
      exists: (await FileSystemEntity.type(path)) != FileSystemEntityType.notFound,
    );
    return Future.wait([
      loc(_settingsDir, DataCategory.settings),
      loc(_diagnosticsDir, DataCategory.cachesLogs),
      loc(_snapshotDir, DataCategory.cachesLogs),
      loc('$_engineHome/config.json', DataCategory.engineConfig),
      loc('$_engineHome/browser-profile', DataCategory.signIn),
      loc('$_engineHome/browser-profile-camoucat', DataCategory.signIn),
      loc('$_engineHome/camoucat', DataCategory.engineConfig),
      loc(_legacySettingsDir, DataCategory.legacy),
      loc(_legacyEngineHome, DataCategory.legacy),
      if (expandedRoot.isNotEmpty) ...[
        loc(
          '$expandedRoot/.multi-platform-publisher/history.json',
          DataCategory.history,
        ),
        loc('$expandedRoot/.onefish/history.json', DataCategory.legacy),
      ],
    ]);
  }

  Future<RemovalResult> _deletePaths(List<String> paths) async {
    final removed = <String>[];
    final failures = <String, String>{};
    for (final path in paths) {
      try {
        final type = await FileSystemEntity.type(path);
        if (type == FileSystemEntityType.notFound) continue;
        if (type == FileSystemEntityType.directory) {
          await Directory(path).delete(recursive: true);
        } else {
          await File(path).delete();
        }
        removed.add(path);
      } catch (e) {
        failures[path] = '$e';
      }
    }
    return RemovalResult(removed: removed, failures: failures);
  }

  @override
  Future<RemovalResult> clearCachesAndLogs() =>
      _deletePaths([_snapshotDir, _diagnosticsDir]);

  @override
  Future<RemovalResult> removeAppData({
    required bool keepUserData,
    String rootPath = '',
  }) async {
    if (keepUserData) return clearCachesAndLogs();
    await disposeEngine();
    await _settingsWriteChain;
    _settingsCache = null;
    if (Platform.isMacOS) {
      try {
        await _bookmarkChannel.invokeMethod<void>('stopAccessing');
      } catch (_) {}
    }
    final expandedRoot = _expandHome(rootPath);
    // Full wipe. Only exact known app paths under the home dir, plus
    // the two history files under the episodes root — episode
    // folders themselves are never touched. Nothing is recreated:
    // deletion runs last and no settings write follows it.
    final result = await _deletePaths([
      _settingsDir,
      _legacySettingsDir,
      _engineHome,
      _legacyEngineHome,
      if (expandedRoot.isNotEmpty) ...[
        '$expandedRoot/.multi-platform-publisher/history.json',
        '$expandedRoot/.onefish/history.json',
      ],
    ]);
    _linksCache.clear();
    // Drop the now-empty history dot-dirs under the root, if empty.
    if (expandedRoot.isNotEmpty) {
      for (final name in ['.multi-platform-publisher', '.onefish']) {
        try {
          final d = Directory('$expandedRoot/$name');
          if (await d.exists() && await d.list().isEmpty) await d.delete();
        } catch (_) {}
      }
    }
    return result;
  }

  // ---- Workspace folder switching ----

  String _expandHome(String path) {
    var p = path.trim();
    if (p.startsWith('~/') || p.startsWith('~\\')) {
      p = '$_homeDir/${p.substring(2)}';
    }
    return p;
  }

  bool _isRootPath(String p) {
    if (!Platform.isWindows) return p == '/';
    if (p.length == 3 && p[1] == ':' && (p[2] == '\\' || p[2] == '/')) {
      return true;
    }
    if (p.startsWith(r'\\')) {
      final parts = p
          .substring(2)
          .split(r'\')
          .where((s) => s.isNotEmpty)
          .toList();
      return parts.length <= 2;
    }
    return false;
  }

  /// Canonical form preserving filesystem casing: absolute, symlinks resolved
  /// on the longest existing ancestor, trailing separator stripped except on
  /// filesystem roots (`/` and Windows `X:\`).
  Future<String> _canonicalAsync(String path) async {
    final sep = Platform.pathSeparator;
    var p = Directory(
      _expandHome(path).replaceAll('/', sep),
    ).absolute.path;
    while (p.length > 1 &&
        (p.endsWith('/') || p.endsWith('\\')) &&
        !_isRootPath(p)) {
      p = p.substring(0, p.length - 1);
    }
    // Resolve symlinks on the longest existing ancestor, then re-append the
    // remainder without ever turning a Windows drive root ("D:\") into a
    // drive-relative CWD path ("D:").
    final rest = <String>[];
    var cur = p;
    while (true) {
      try {
        cur = await Directory(cur).resolveSymbolicLinks();
        break;
      } catch (_) {
        if (_isRootPath(cur)) break;
        final i = cur.lastIndexOf(sep);
        if (i <= 0) break;
        final segment = cur.substring(i + 1);
        if (segment.isNotEmpty) rest.insert(0, segment);
        if (Platform.isWindows && i == 2 && cur[1] == ':') {
          cur = cur.substring(0, 3);
        } else {
          cur = cur.substring(0, i);
        }
      }
    }
    if (rest.isNotEmpty) {
      final base = cur.endsWith(sep) ? cur.substring(0, cur.length - 1) : cur;
      p = [base, ...rest].join(sep);
    } else {
      p = cur;
    }
    while (p.length > 1 &&
        (p.endsWith('/') || p.endsWith('\\')) &&
        !_isRootPath(p)) {
      p = p.substring(0, p.length - 1);
    }
    return p;
  }

  @override
  Future<MigrationResult> migrateWorkspace(
    String fromRoot,
    String toRoot,
  ) async {
    final from = await _canonicalAsync(fromRoot);
    final to = await _canonicalAsync(toRoot);
    final sep = Platform.pathSeparator;
    final fold = (Platform.isWindows || Platform.isMacOS)
        ? (String x) => x.toLowerCase()
        : (String x) => x;
    final fromFold = fold(from);
    final toFold = fold(to);
    final fromPrefix = fromFold.endsWith(sep) ? fromFold : '$fromFold$sep';
    final toPrefix = toFold.endsWith(sep) ? toFold : '$toFold$sep';
    if (fromFold == toFold) throw 'err.workspaceSame';
    if (toFold.startsWith(fromPrefix) || fromFold.startsWith(toPrefix)) {
      throw 'err.workspaceNested';
    }
    final src = Directory(from);
    if (!await src.exists()) throw 'err.rootMissing|$from';
    final dst = Directory(to);
    try {
      await dst.create(recursive: true);
    } catch (e) {
      throw 'err.writeFailed|$to';
    }

    var copiedEpisodes = 0;
    var copiedFiles = 0;
    final skipped = <String>[];
    final failures = <String, String>{};
    final dstBase = to.endsWith(sep) ? to.substring(0, to.length - 1) : to;

    Future<void> copyFile(File file, String rel) async {
      final target = File('$dstBase$sep$rel');
      if (await target.exists() || await Link(target.path).exists()) {
        skipped.add(rel);
        return;
      }
      try {
        await target.parent.create(recursive: true);
        await file.copy(target.path);
        // Verify: a truncated copy must not pass as migrated.
        if (await target.length() != await file.length()) {
          failures[rel] = 'size mismatch after copy';
          try {
            await target.delete();
          } catch (_) {}
          return;
        }
        copiedFiles++;
      } catch (e) {
        failures[rel] = '$e';
      }
    }

    Future<void> copyDir(Directory dir, String rel) async {
      List<FileSystemEntity> entries;
      try {
        entries = await dir.list(followLinks: false).toList();
      } catch (e) {
        failures[rel] = '$e';
        return;
      }
      entries.sort((a, b) => a.path.compareTo(b.path));
      for (final e in entries) {
        final name = e.uri.pathSegments.lastWhere(
          (s) => s.isNotEmpty,
          orElse: () => '',
        );
        if (name.isEmpty) continue;
        final childRel = '$rel$sep$name';
        if (e is Link) {
          skipped.add(childRel);
        } else if (e is Directory) {
          await copyDir(e, childRel);
        } else if (e is File) {
          await copyFile(e, childRel);
        }
      }
    }

    final entries = await src.list(followLinks: false).toList();
    entries.sort((a, b) => a.path.compareTo(b.path));
    for (final e in entries) {
      final name = e.uri.pathSegments.lastWhere(
        (s) => s.isNotEmpty,
        orElse: () => '',
      );
      if (name.isEmpty) continue;
      if (e is Link) {
        skipped.add(name);
      } else if (e is Directory) {
        // Episode folders plus the tool data directory; other
        // hidden entries (.git, .DS_Store dirs, legacy .onefish)
        // stay behind.
        if (name.startsWith('.') && name != '.multi-platform-publisher') {
          continue;
        }
        final before = copiedFiles;
        await copyDir(e, name);
        if (!name.startsWith('.') && copiedFiles > before) {
          copiedEpisodes++;
        }
      } else if (e is File) {
        // Root-level files: the root-as-episode case (video,
        // covers, publish.json, links.json, metadata.md).
        await copyFile(e, name);
      }
    }
    return MigrationResult(
      copiedEpisodes: copiedEpisodes,
      copiedFiles: copiedFiles,
      skipped: skipped,
      failures: failures,
    );
  }
}
