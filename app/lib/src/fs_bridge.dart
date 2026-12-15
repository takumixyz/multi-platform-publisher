import 'engine_fill.dart';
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

/// Categories of data the app/engine writes outside episode folders.
/// See docs/uninstall.md for the full inventory. Episode folders
/// (publish.json, links.json, videos, covers) are user content and
/// are never in any removal plan.
enum DataCategory {
  /// Snapshots, diagnostics exports, in-memory log. Always safe.
  cachesLogs,

  /// App settings/preferences (incl. root + engine paths).
  settings,

  /// Sign-in records and the filler browser profile (cookies).
  signIn,

  /// Fill/login/links history.
  history,

  /// Python engine config (~/.multi-platform-publisher/config.json).
  engineConfig,

  /// Pre-rename locations kept only for one-time migration.
  legacy,
}

/// One on-disk (or localStorage) location shown in Settings →
/// Uninstall / Remove data.
class DataLocation {
  final String path;
  final DataCategory category;
  final bool exists;
  const DataLocation(this.path, this.category, {this.exists = false});

  /// User data survives a keep-data removal; caches/logs do not.
  bool get isUserData => category != DataCategory.cachesLogs;
}

/// Outcome of a removal: what was deleted, what failed (path → error).
class RemovalResult {
  final List<String> removed;
  final Map<String, String> failures;
  const RemovalResult({this.removed = const [], this.failures = const {}});
  bool get ok => failures.isEmpty;
}

/// The confirmation dialog's "Keep user data" checkbox starts
/// checked; only unchecking it enables a full wipe.
const defaultKeepUserData = true;

/// Pure gating for removal: keeping user data removes caches/logs
/// only; unchecking removes every category. Nothing here ever
/// includes episode folders.
Set<DataCategory> planRemoval({required bool keepUserData}) => keepUserData
    ? const {DataCategory.cachesLogs}
    : DataCategory.values.toSet();

/// Normalize a workspace path for comparison/storage, identically
/// on Windows and macOS: trim, unify separators on Windows, drop
/// trailing separators (the macOS picker returns "/path/", the
/// Windows picker "C:\path"), keep filesystem roots intact.
String normalizeWorkspacePath(String path, {required bool isWindows}) {
  var p = path.trim();
  if (isWindows) p = p.replaceAll('/', '\\');
  final sep = isWindows ? '\\' : '/';
  while (p.length > 1 && p.endsWith(sep)) {
    // Keep "C:\" and "/" as roots.
    if (isWindows && p.length == 3 && p[1] == ':') break;
    p = p.substring(0, p.length - 1);
  }
  return p;
}

/// The switch-workspace dialog's "Migrate data from the previous
/// folder" checkbox starts checked; only unchecking it makes the
/// switch leave the old folder's data behind.
const defaultMigrateWorkspaceData = true;

/// Outcome of copying a workspace folder's data to a new root.
/// Migration copies, never moves: originals stay untouched, and
/// existing files at the destination are skipped, never
/// overwritten. [skipped] holds destination-relative paths that
/// already existed (or are symlinks); [failures] maps relative
/// paths to their copy errors.
class MigrationResult {
  final int copiedEpisodes;
  final int copiedFiles;
  final List<String> skipped;
  final Map<String, String> failures;
  const MigrationResult({
    this.copiedEpisodes = 0,
    this.copiedFiles = 0,
    this.skipped = const [],
    this.failures = const {},
  });
  bool get ok => failures.isEmpty;
}

/// Every settings key the store persists (web localStorage cleanup
/// enumerates these; desktop keeps them in one settings.json).
const knownSettingKeys = [
  'locale',
  'theme',
  'root',
  'onboardingDone',
  'glass',
  'parallel',
  'debug',
  'diagMode',
  'devMode',
  'slowMotion',
  'glassBlur',
  'glassSaturation',
  'glassDevTransparency',
  'pythonPath',
  'loginStates',
  'defaultPlatforms',
  'history',
  'macosBookmarks',
  'browserEngine',
  'camoucatIdentity',
  'pacing',
  'cdpUrl',
  'autoResume',
];

/// Platform file access. Desktop (Win/mac/Linux): real dart:io scanning.
/// Web: no folder access; example episodes only, edits kept in memory.
abstract class FsBridge {
  bool get isDesktop;

  /// True only on Windows desktop; drives path normalization so
  /// workspace switching behaves identically on Windows/macOS.
  bool get isWindows;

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

  // ---- Desktop Python / Playwright sidecar fill ----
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
  });

  Future<EngineRunSnapshot?> pollEngineRun(String runId);

  Future<bool> retryEnginePlatform(
    String runId,
    String platformId,
    String lang,
  );

  Future<String?> viewEnginePlatform(String platformId, String lang);

  Future<BrowserStatusSnapshot?> fetchBrowserStatus(
    String engineDir, {
    String rootPath = '',
  });

  Future<BrowserSaveResult?> saveBrowserSettings(
    String engineDir,
    BrowserSettingsData settings, {
    bool includeAutoResume = false,
    bool acceptRisk = false,
    String rootPath = '',
  });

  Future<EngineFillStart?> startBrowserInstall(
    String engineDir, {
    String target = 'camoucat',
    String rootPath = '',
  });

  Future<void> disposeEngine();

  /// Re-grant OS access to a previously picked folder (macOS sandbox
  /// security-scoped bookmark resolution; no-op elsewhere).
  Future<void> restoreFolderAccess(String path);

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

  // ---- Uninstall / Remove data (docs/uninstall.md) ----
  /// Every location this build writes outside episode folders.
  /// [rootPath] adds the episodes-root history file when set.
  Future<List<DataLocation>> dataLocations({String rootPath = ''});

  /// Delete caches/logs only (snapshots, diagnostics exports).
  /// Settings, sign-in state and history stay.
  Future<RemovalResult> clearCachesAndLogs();

  /// Delete app data per [planRemoval]: [keepUserData] true removes
  /// caches/logs only; false wipes settings, sign-in records,
  /// history, engine config/profile and legacy dirs. Episode
  /// folders are never touched.
  Future<RemovalResult> removeAppData({
    required bool keepUserData,
    String rootPath = '',
  });

  // ---- Workspace folder switching ----
  /// Copy workspace data from [fromRoot] to [toRoot]: every
  /// episode folder (non-hidden subdirectories, recursively,
  /// including publish.json/links.json/covers/videos), root-level
  /// files (the root-as-episode case), and the tool data directory
  /// `.multi-platform-publisher/` (history). Other hidden entries
  /// and symlinks are skipped. Existing destination files are
  /// skipped and reported, never overwritten; originals are never
  /// moved or deleted. Throws a coded `err.…` string when the
  /// folders are the same or nested inside each other.
  Future<MigrationResult> migrateWorkspace(String fromRoot, String toRoot);
}

FsBridge createFsBridge() => impl.createBridge();
