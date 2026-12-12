import 'dart:js_interop';

import 'demo_data.dart';
import 'fs_bridge.dart';
import 'logic.dart';
import 'models.dart';

FsBridge createBridge() => WebBridge();

@JS('localStorage')
external _Storage get _localStorage;

extension type _Storage(JSObject _) implements JSObject {
  external String? getItem(String key);
  external void setItem(String key, String value);
}

@JS('window.open')
external void _windowOpen(String url, String target);

class WebBridge implements FsBridge {
  final _links = <String, Map<String, String>>{};
  List<Episode>? _demo;

  @override
  bool get isDesktop => false;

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
      return _localStorage.getItem('onefish.$key');
    } catch (_) {
      return null;
    }
  }

  @override
  Future<void> writeSetting(String key, String value) async {
    try {
      _localStorage.setItem('onefish.$key', value);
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
}
