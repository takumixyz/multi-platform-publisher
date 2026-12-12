import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:multi_platform_publisher/src/login_state.dart';
import 'package:multi_platform_publisher/src/store.dart';

void main() {
  group('login state', () {
    final now = DateTime(2026, 12, 12, 12);
    test('confirmed within 7 days, expired after', () {
      final fresh = LoginRecord(true, now.subtract(const Duration(days: 6)));
      final stale = LoginRecord(true, now.subtract(const Duration(days: 8)));
      final out = LoginRecord(false, now.subtract(const Duration(hours: 1)));
      expect(fresh.statusAt(now), LoginStatus.confirmed);
      expect(stale.statusAt(now), LoginStatus.expired);
      expect(out.statusAt(now), LoginStatus.notLoggedIn);
    });

    test('warning ids: unknown, not-logged-in and expired warn', () {
      final records = {
        'douyin': LoginRecord(true, now),
        'bilibili': LoginRecord(false, now),
        'youtube': LoginRecord(true, now.subtract(const Duration(days: 9))),
      };
      expect(
        loginWarningIds(
          ['douyin', 'bilibili', 'youtube', 'x'],
          records,
          now: now,
        ),
        ['bilibili', 'youtube', 'x'],
      );
      expect(loginWarningIds(['douyin'], records, now: now), isEmpty);
    });

    test('records round-trip, garbage decodes empty', () {
      final records = {'douyin': LoginRecord(true, now)};
      final back = decodeLoginRecords(encodeLoginRecords(records));
      expect(back['douyin']!.loggedIn, isTrue);
      expect(decodeLoginRecords('not json'), isEmpty);
      expect(decodeLoginRecords(null), isEmpty);
    });
  });

  group('onboarding gating', () {
    test('fresh store needs onboarding after init defaults', () {
      final store = AppStore();
      // Before init nothing persisted is known; defaults are the
      // original five platforms and English.
      expect(store.localeCode, 'en');
      expect(store.included.length, 5);
      expect(store.onboardingDone, isFalse);
    });

    test('completeOnboarding persists defaults and clears gate', () async {
      final store = AppStore();
      store.needsOnboarding = true;
      await store.completeOnboarding(
        defaultPlatforms: {'douyin', 'youtube'},
        enginePath: ' /tmp/engine ',
      );
      expect(store.needsOnboarding, isFalse);
      expect(store.onboardingDone, isTrue);
      expect(store.included, {'douyin', 'youtube'});
      expect(store.pythonPath, '/tmp/engine');
    });
  });

  test('appVersion matches pubspec version', () {
    final pubspec = File('pubspec.yaml').readAsStringSync();
    final m = RegExp(
      r'^version:\s*([0-9.]+)\+',
      multiLine: true,
    ).firstMatch(pubspec);
    expect(m, isNotNull);
    expect(appVersion, m!.group(1));
  });
}

// (widget arena test appended below in main via separate file)
