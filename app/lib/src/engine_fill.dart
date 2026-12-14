import 'dart:convert';

import 'models.dart';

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
  const EngineRunSnapshot({
    required this.runId,
    required this.status,
    required this.platforms,
    required this.log,
    this.finishedAt,
  });
  bool get isRunning => status == 'running';
}

final _sidecarUrlRe = RegExp(r'https?://127\.0\.0\.1:\d+');

/// Extract the loopback HTTP base URL printed by `python -m publisher serve --port 0`.
String? parseSidecarUrlLine(String line) =>
    _sidecarUrlRe.firstMatch(line)?.group(0);

/// Map the Flutter locale code to the Python engine's two-language API (`zh` / `en`).
String engineLanguageCode(String localeCode) =>
    localeCode.toLowerCase().startsWith('zh') ? 'zh' : 'en';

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
        'running' => 'Running',
        'pending' => 'Pending',
        'failed' => 'Failed',
        _ => runStatus == 'running' ? 'Running' : 'Pending',
      };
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
