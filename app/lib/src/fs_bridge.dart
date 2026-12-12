import 'models.dart';
import 'fs_stub.dart'
    if (dart.library.io) 'fs_io.dart'
    if (dart.library.js_interop) 'fs_web.dart'
    as impl;

/// Platform file access. Desktop (Win/mac/Linux): real dart:io scanning.
/// Web: no folder access; example episodes only, edits kept in memory.
abstract class FsBridge {
  bool get isDesktop;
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
  Future<bool> openUrl(String url);
  Future<String?> pickFolder([String prompt = 'Choose root folder']);

  /// Engine sign-in check via the Python version in [engineDir]
  /// (`python -m onefish check-login <ids...>`). Returns
  /// platformId -> loggedIn (null = could not tell), or null when
  /// the engine is unavailable. Desktop only.
  Future<Map<String, bool?>?> checkLoginEngine(
    String engineDir,
    List<String> platformIds,
  );
}

FsBridge createFsBridge() => impl.createBridge();
