import 'dart:convert';

/// Per-platform sign-in state. Never inferred silently: a record is
/// only written from an engine check (Python/Playwright profile) or
/// the user's own answer in the guided confirm dialog.
/// Records older than [loginExpiry] read back as expired.
enum LoginStatus { unknown, confirmed, notLoggedIn, expired }

const loginExpiry = Duration(days: 7);

class LoginRecord {
  final bool loggedIn;
  final DateTime checkedAt;
  const LoginRecord(this.loggedIn, this.checkedAt);

  LoginStatus statusAt(DateTime now) {
    if (now.difference(checkedAt) > loginExpiry) return LoginStatus.expired;
    return loggedIn ? LoginStatus.confirmed : LoginStatus.notLoggedIn;
  }

  Map<String, dynamic> toJson() => {
    'loggedIn': loggedIn,
    'checkedAt': checkedAt.toIso8601String(),
  };

  static LoginRecord? fromJson(Object? j) {
    if (j is! Map) return null;
    final at = DateTime.tryParse('${j['checkedAt']}');
    if (at == null || j['loggedIn'] is! bool) return null;
    return LoginRecord(j['loggedIn'] as bool, at);
  }
}

Map<String, LoginRecord> decodeLoginRecords(String? raw) {
  if (raw == null || raw.isEmpty) return {};
  try {
    final m = jsonDecode(raw);
    if (m is! Map) return {};
    return {
      for (final e in m.entries)
        if (LoginRecord.fromJson(e.value) != null)
          '${e.key}': LoginRecord.fromJson(e.value)!,
    };
  } catch (_) {
    return {};
  }
}

String encodeLoginRecords(Map<String, LoginRecord> records) =>
    jsonEncode({for (final e in records.entries) e.key: e.value.toJson()});

/// Platforms among [selected] that should trigger a sign-in warning:
/// not signed in, never checked, or check expired.
List<String> loginWarningIds(
  Iterable<String> selected,
  Map<String, LoginRecord> records, {
  DateTime? now,
}) {
  final at = now ?? DateTime.now();
  return [
    for (final id in selected)
      if (records[id]?.statusAt(at) != LoginStatus.confirmed) id,
  ];
}

/// Parse stdout from `python -m publisher check-login ... --json`
/// (or the legacy flat JSON map). Returns null when no recognizable
/// result payload is present or Playwright is unavailable.
Map<String, bool?>? parseCheckLoginOutput(
  String stdout,
  List<String> platformIds,
) {
  for (final line in stdout.trim().split('\n').reversed) {
    final trimmed = line.trim();
    if (trimmed.isEmpty) continue;
    try {
      final decoded = jsonDecode(trimmed);
      if (decoded is! Map) continue;
      final data = decoded['data'];
      if (data is Map && data['results'] is Map) {
        if (data['playwright'] == false) return null;
        final results = data['results'] as Map;
        return {
          for (final id in platformIds)
            id: results[id] is Map && (results[id] as Map)['logged_in'] is bool
                ? (results[id] as Map)['logged_in'] as bool
                : null,
        };
      }
      if (decoded['ok'] == false) return null;
      if (platformIds.any(decoded.containsKey)) {
        return {
          for (final id in platformIds)
            id: decoded[id] is bool ? decoded[id] as bool : null,
        };
      }
    } catch (_) {}
  }
  return null;
}
