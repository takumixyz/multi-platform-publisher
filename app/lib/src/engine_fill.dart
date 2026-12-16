import 'dart:convert';

import 'models.dart';

const browserEngines = ['camoucat', 'chrome', 'chromium', 'cdp'];
const camoucatIdentities = ['passthrough', 'pinned', 'rotate'];
const pacingProfiles = ['safe', 'normal', 'fast'];

String normalizeBrowserEngine(String? v) =>
    browserEngines.contains(v) ? v! : 'camoucat';

String normalizeCamoucatIdentity(String? v) =>
    camoucatIdentities.contains(v) ? v! : 'passthrough';

String normalizePacing(String? v) =>
    pacingProfiles.contains(v) ? v! : 'safe';

/// Loopback-only CDP URL validator (empty = unset, allowed).
/// Rejects any remote or non-loopback host.
bool isLoopbackCdpUrl(String raw) {
  final s = raw.trim();
  if (s.isEmpty) return true;
  final uri = Uri.tryParse(s);
  if (uri == null || !uri.hasScheme || uri.host.isEmpty) return false;
  final scheme = uri.scheme.toLowerCase();
  if (scheme != 'http' &&
      scheme != 'https' &&
      scheme != 'ws' &&
      scheme != 'wss') {
    return false;
  }
  final host = uri.host.toLowerCase();
  return host == '127.0.0.1' ||
      host == 'localhost' ||
      host == '::1' ||
      host == '[::1]';
}

/// Persisted browser engine & pacing preferences (C1 / C5 / C8).
class BrowserSettingsData {
  final String engine;
  final String identity;
  final String pacing;
  final String cdpUrl;
  final bool autoResume;
  const BrowserSettingsData({
    this.engine = 'camoucat',
    this.identity = 'passthrough',
    this.pacing = 'safe',
    this.cdpUrl = '',
    this.autoResume = false,
  });

  factory BrowserSettingsData.fromJson(Map<String, dynamic> j) =>
      BrowserSettingsData(
        engine: normalizeBrowserEngine(j['engine']?.toString()),
        identity: normalizeCamoucatIdentity(j['identity']?.toString()),
        pacing: normalizePacing(j['pacing']?.toString()),
        cdpUrl: '${j['cdp_url'] ?? ''}'.trim(),
        autoResume: j['auto_resume'] == true,
      );

  /// Body for `POST /api/browser`.
  ///
  /// Omit `auto_resume` unless [includeAutoResume] or [acceptRisk] is true so
  /// unrelated setting updates (`engine`, `identity`, `pacing`, `cdp_url`) keep
  /// the server's `auto_resume_after_verify` value without tripping the C8
  /// `accept_risk` guard once auto-resume has already been enabled.
  Map<String, Object?> toPostJson({
    bool includeAutoResume = false,
    bool acceptRisk = false,
  }) {
    final sendAutoResume = includeAutoResume || acceptRisk;
    return {
      'engine': engine,
      'identity': identity,
      'pacing': pacing,
      'cdp_url': cdpUrl.trim(),
      if (sendAutoResume) 'auto_resume': autoResume,
      if (acceptRisk) 'accept_risk': true,
    };
  }

  /// Per-run `browser` override for `POST /api/fill` (C5 & C8:
  /// run overrides may only disable `auto_resume`, never enable it).
  Map<String, Object?> toFillOverrideJson() => {
    'engine': engine,
    'identity': identity,
    'pacing': pacing,
    'cdp_url': cdpUrl.trim(),
    if (!autoResume) 'auto_resume': false,
  };
}

class CamoucatInfo {
  final bool installed;
  final bool browserFetched;
  final String version;
  final bool pythonOk;
  final String reason;
  const CamoucatInfo({
    this.installed = false,
    this.browserFetched = false,
    this.version = '',
    this.pythonOk = false,
    this.reason = '',
  });

  bool get ready => installed && browserFetched && pythonOk;

  factory CamoucatInfo.fromJson(Map<String, dynamic> j) => CamoucatInfo(
    installed: j['installed'] == true,
    browserFetched: j['browser_fetched'] == true,
    version: '${j['version'] ?? ''}'.trim(),
    pythonOk: j['python_ok'] == true,
    reason: '${j['reason'] ?? ''}'.trim(),
  );
}

class BrowserStatusSnapshot {
  final BrowserSettingsData settings;
  final String effectiveEngine;
  final String fallbackReason;
  final CamoucatInfo camoucat;
  final bool chromeAvailable;
  const BrowserStatusSnapshot({
    required this.settings,
    required this.effectiveEngine,
    this.fallbackReason = '',
    this.camoucat = const CamoucatInfo(),
    this.chromeAvailable = false,
  });

  bool get isFallback =>
      effectiveEngine.isNotEmpty && effectiveEngine != settings.engine;
}

class BrowserSaveResult {
  final bool ok;
  final BrowserStatusSnapshot? status;
  final String? error;
  const BrowserSaveResult({this.ok = false, this.status, this.error});
}

class EngineFillStart {
  final String runId;
  final String? error;
  const EngineFillStart({this.runId = '', this.error});
  bool get ok => runId.isNotEmpty;
}

class EngineRunSnapshot {
  final String runId;
  final String status;
  final List<PlatformResult> platforms;
  final List<String> log;
  final String? finishedAt;
  final String effectiveEngine;
  final String fallbackReason;
  final String? error;
  const EngineRunSnapshot({
    required this.runId,
    required this.status,
    required this.platforms,
    required this.log,
    this.finishedAt,
    this.effectiveEngine = '',
    this.fallbackReason = '',
    this.error,
  });
  bool get isRunning => status == 'running';
  bool get isError =>
      status == 'error' || (error != null && error!.trim().isNotEmpty);
}

final _sidecarUrlRe = RegExp(r'https?://127\.0\.0\.1:\d+');

/// Extract the loopback HTTP base URL printed by `python -m publisher serve --port 0`.
String? parseSidecarUrlLine(String line) =>
    _sidecarUrlRe.firstMatch(line)?.group(0);

/// Map the Flutter locale code to the Python engine's two-language API (`zh` / `en`).
String engineLanguageCode(String localeCode) =>
    localeCode.toLowerCase().startsWith('zh') ? 'zh' : 'en';

/// Parse `GET /api/browser` JSON into a typed [BrowserStatusSnapshot].
BrowserStatusSnapshot? parseBrowserStatusJson(String body) {
  final Object? decoded;
  try {
    decoded = jsonDecode(body);
  } catch (_) {
    return null;
  }
  if (decoded is! Map || decoded['ok'] != true) return null;
  final rawSettings = decoded['settings'];
  final settings = rawSettings is Map
      ? BrowserSettingsData.fromJson(Map<String, dynamic>.from(rawSettings))
      : const BrowserSettingsData();
  final rawCamoucat = decoded['camoucat'];
  final camoucat = rawCamoucat is Map
      ? CamoucatInfo.fromJson(Map<String, dynamic>.from(rawCamoucat))
      : const CamoucatInfo();
  return BrowserStatusSnapshot(
    settings: settings,
    effectiveEngine: '${decoded['effective_engine'] ?? ''}'.trim(),
    fallbackReason: '${decoded['fallback_reason'] ?? ''}'.trim(),
    camoucat: camoucat,
    chromeAvailable: decoded['chrome_available'] == true,
  );
}

/// Parse `POST /api/browser` response (updated status or structured error).
BrowserSaveResult? parseBrowserSaveJson(String body) {
  final Object? decoded;
  try {
    decoded = jsonDecode(body);
  } catch (_) {
    return null;
  }
  if (decoded is! Map) return null;
  if (decoded['ok'] == true) {
    return BrowserSaveResult(ok: true, status: parseBrowserStatusJson(body));
  }
  final err =
      decoded['error']?.toString() ?? decoded['message']?.toString() ?? 'error';
  return BrowserSaveResult(ok: false, error: err);
}

StepDef _resolveStepDef(PlatformDef p, String key, String label, String kind) {
  for (final s in p.steps) {
    if (s.key == key) return s;
  }
  return StepDef(key, label.isNotEmpty ? label : key, kind: kind);
}

/// Parse `GET /api/run?id=...` JSON into a typed [EngineRunSnapshot].
EngineRunSnapshot? parseEngineRunJson(String body) {
  final Object? decoded;
  try {
    decoded = jsonDecode(body);
  } catch (_) {
    return null;
  }
  if (decoded is! Map || decoded['ok'] != true) return null;
  final run = decoded['run'];
  if (run is! Map) return null;

  final runId = '${run['id'] ?? ''}';
  final runStatus = '${run['status'] ?? 'error'}';
  final finishedAt = run['finished_at']?.toString();
  final rawLog = run['log'];
  final log = rawLog is List
      ? [for (final line in rawLog) '$line']
      : const <String>[];

  final rawBrowserInfo = run['browser_info'];
  final rawBrowser = run['browser'];
  final effectiveEngine =
      '${run['effective_engine'] ?? (rawBrowserInfo is Map ? rawBrowserInfo['effective_engine'] : null) ?? (rawBrowser is Map ? rawBrowser['effective_engine'] : null) ?? ''}'
          .trim();
  final fallbackReason =
      '${run['fallback_reason'] ?? (rawBrowserInfo is Map ? rawBrowserInfo['fallback_reason'] : null) ?? (rawBrowser is Map ? rawBrowser['fallback_reason'] : null) ?? ''}'
          .trim();

  String? runError = run['error']?.toString();
  final rawResult = run['result'];
  if ((runError == null || runError.trim().isEmpty) && rawResult is Map) {
    final resErr = rawResult['error']?.toString();
    if (resErr != null && resErr.trim().isNotEmpty) {
      runError = resErr.trim();
    } else if (rawResult['ok'] == false) {
      runError = 'install_failed';
    }
  }

  final cards = <PlatformResult>[];
  final rawPlats = run['platforms'];
  if (rawPlats is List) {
    for (final rawCard in rawPlats) {
      if (rawCard is! Map) continue;
      final pid = '${rawCard['id'] ?? ''}';
      final p = platformById[pid];
      if (p == null) continue;
      final sKeyRaw = '${rawCard['status_key'] ?? ''}';
      final mappedStatus = switch (sKeyRaw) {
        'running' => runStatus == 'error' ? 'Failed' : 'Running',
        'pending' => 'Pending',
        'failed' => 'Failed',
        'needs_human' => 'NeedsHuman',
        _ => runStatus == 'running'
            ? 'Running'
            : (runStatus == 'error' ? 'Failed' : 'Pending'),
      };
      ChallengeInfo? challenge;
      final rawChallenge = rawCard['challenge'];
      if (rawChallenge is Map) {
        final kind = '${rawChallenge['kind'] ?? ''}'.trim();
        final detail = '${rawChallenge['detail'] ?? ''}'.trim();
        final snapshot = '${rawChallenge['snapshot'] ?? ''}'.trim();
        final waiting =
            rawChallenge['waiting'] == true || rawCard['waiting'] == true;
        if (kind.isNotEmpty ||
            detail.isNotEmpty ||
            snapshot.isNotEmpty ||
            waiting) {
          challenge = ChallengeInfo(
            kind: kind,
            detail: detail,
            snapshot: snapshot,
            waiting: waiting,
          );
        }
      } else if (rawCard['waiting'] == true) {
        challenge = const ChallengeInfo(kind: '', waiting: true);
      }

      final rawSteps = rawCard['steps'];
      final steps = <StepResult>[];
      if (rawSteps is List) {
        for (final rs in rawSteps) {
          if (rs is! Map) continue;
          final key = '${rs['key'] ?? ''}';
          final kind = '${rs['kind'] ?? key}';
          final label = '${rs['label'] ?? key}';
          final st = '${rs['status'] ?? 'fail'}';
          final note = '${rs['note'] ?? ''}';
          steps.add(StepResult(_resolveStepDef(p, key, label, kind), st, note));
        }
      }
      cards.add(
        PlatformResult(
          p,
          steps,
          opened: mappedStatus != 'Failed',
          engineStatusKey: mappedStatus,
          viaEngine: true,
          challenge: challenge,
        ),
      );
    }
  }

  return EngineRunSnapshot(
    runId: runId,
    status: runStatus,
    platforms: cards,
    log: log,
    finishedAt: finishedAt,
    effectiveEngine: effectiveEngine,
    fallbackReason: fallbackReason,
    error: runError,
  );
}

/// Parse `GET /api/run?id=...` for a `check-login` run once finished.
/// Returns null if the run failed to start Playwright or the payload is invalid.
Map<String, bool?>? parseEngineLoginRunJson(
  String body,
  List<String> platformIds,
) {
  final Object? decoded;
  try {
    decoded = jsonDecode(body);
  } catch (_) {
    return null;
  }
  if (decoded is! Map || decoded['ok'] != true) return null;
  final run = decoded['run'];
  if (run is! Map) return null;
  if (run['status'] == 'error') return null;
  final rawResults = run['login_results'];
  if (rawResults is! Map) return null;
  return {
    for (final id in platformIds)
      id: rawResults[id] is Map && (rawResults[id] as Map)['logged_in'] is bool
          ? (rawResults[id] as Map)['logged_in'] as bool
          : null,
  };
}
