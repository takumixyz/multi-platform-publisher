import 'models.dart';
import 'fs_stub.dart'
    if (dart.library.io) 'fs_io.dart'
    if (dart.library.js_interop) 'fs_web.dart'
    as impl;

/// Result of one entry-URL reachability probe (Diagnostics mode).
/// [ok] means the host answered at all — any HTTP status counts,
/// including redirects and 403/404; it says nothing about sign-in.
/// [statusCode] is null on transport failure, 0 for an opaque
/// (no-cors) web response whose status cannot be read.
class ReachResult {
  final bool ok;
  final int? statusCode;
  final int elapsedMs;
  final bool timedOut;
  final String? error;
  const ReachResult({
    required this.ok,
    this.statusCode,
    required this.elapsedMs,
    this.timedOut = false,
    this.error,
  });
}

/// Filler snapshot folder state (Diagnostics mode).
class SnapshotInfo {
  final String path;
  final bool supported; // false on web (no local folders)
  final bool exists;
  final int fileCount;
  final DateTime? latest;
  const SnapshotInfo({
    required this.path,
    required this.supported,
    required this.exists,
    this.fileCount = 0,
    this.latest,
  });
}

/// Platform file access. Desktop (Win/mac/Linux): real dart:io scanning.
/// Web: no folder access; example episodes only, edits kept in memory.
abstract class FsBridge {
  bool get isDesktop;

  /// Short OS/platform label for diagnostics, e.g. `macos 26.1`,
  /// `windows …`, `web`. Never includes user or host names.
  String get platformLabel;

  Future<List<Episode>> scan(String root);
  Future<List<Episode>> demoEpisodes();
  Future<String> saveOverride(
    Episode ep,
    String platformId,
    Map<String, dynamic> values,
  );
  Future<Map<String, String>> loadLinks(Episode ep);
  Future<void> saveLinks(Episode ep, Map<String, String> links);
  Future<String?> readSetting(String key);
  Future<void> writeSetting(String key, String value);
  Future<void> clearSetting(String key);
  Future<bool> openUrl(String url);
  Future<String?> pickFolder([String prompt = 'Choose root folder']);

  /// Engine sign-in check via the Python version in [engineDir]
  /// (`python -m publisher check-login <ids...>`). Returns
  /// platformId -> loggedIn (null = could not tell), or null when
  /// the engine is unavailable. Desktop only.
  Future<Map<String, bool?>?> checkLoginEngine(
    String engineDir,
    List<String> platformIds,
  );

  // ---- Diagnostics / Developer mode ----
  /// Probe [url] with a plain GET (no credentials, no cookies),
  /// giving up after [timeout].
  Future<ReachResult> checkUrl(String url, Duration timeout);

  /// State of `~/.multi-platform-publisher/snapshots` (where the
  /// Python filler drops page snapshots on failed steps).
  Future<SnapshotInfo> snapshotInfo();

  /// Raw publish.json text for [ep]: the file itself when present,
  /// otherwise the in-memory metadata serialized (example episodes,
  /// metadata.md episodes, web).
  Future<String> readPublishJson(Episode ep);

  /// Write validated raw publish.json text for [ep] and refresh its
  /// in-memory metadata. Example/web episodes stay in memory.
  /// Throws a coded `err.…` string on write failure.
  Future<void> writePublishJson(Episode ep, String rawText);

  /// Save a text report (diagnostics export). Returns where it went
  /// (a path on desktop, the file name for a web download), or null
  /// when it could not be saved.
  Future<String?> exportTextFile(String fileName, String content);
}

FsBridge createFsBridge() => impl.createBridge();
