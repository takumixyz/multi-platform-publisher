import 'demo_data.dart';
import 'fs_bridge.dart';
import 'models.dart';

FsBridge createBridge() => _Stub();

class _Stub implements FsBridge {
  @override
  bool get isDesktop => false;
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
}
