import 'package:flutter_test/flutter_test.dart';
import 'package:onefish_publisher/src/l10n.dart';
import 'package:onefish_publisher/src/models.dart';
import 'package:onefish_publisher/src/store.dart';

void main() {
  group('localization', () {
    test('default locale is English', () {
      final store = AppStore();
      expect(store.localeCode, 'en');
      expect(store.s.t('appName'), 'Multi-Platform Publisher');
      expect(store.s.t('fill'), 'Fill');
    });

    test('unknown locale falls back to English', () {
      expect(S.of(null).code, 'en');
      expect(S.of('fr').code, 'en');
      expect(S.of('zh-Hant').code, 'zh-Hant');
    });

    test('missing key falls back to English then key', () {
      expect(const S('ja').t('no.such.key'), 'no.such.key');
      // Every table has the same keys as English.
      final en = S.tables['en']!.keys.toSet();
      for (final e in S.tables.entries) {
        expect(e.value.keys.toSet(), en, reason: e.key);
      }
    });

    test('params substitute', () {
      expect(const S('en').t('selectedCount', {'n': 5}), '5 / 13 selected');
      expect(const S('zh').t('selectedCount', {'n': 5}), '已选 5 / 13');
    });

    test('platform names per locale', () {
      expect(const S('en').platformName('douyin'), 'Douyin');
      expect(const S('zh').platformName('douyin'), '抖音');
      expect(const S('ja').platformName('bilibili'), 'bilibili');
      expect(const S('ko').platformName('xiaohongshu'), '샤오홍슈');
      for (final p in platforms) {
        for (final (code, _) in S.locales) {
          expect(S(code).platformName(p.id), isNotEmpty);
        }
      }
    });

    test('switching locale applies immediately and persists choice', () {
      final store = AppStore();
      store.setLocale('ja');
      expect(store.localeCode, 'ja');
      expect(store.s.t('settings'), '設定');
      store.setLocale('xx');
      expect(store.localeCode, 'en');
    });

    test('coded errors localize, raw pass through', () {
      expect(
        const S('en').localizeError('err.rootMissing|/tmp/x'),
        'Root folder does not exist: /tmp/x',
      );
      expect(const S('zh').localizeError('err.saved'), '已保存');
      expect(const S('en').localizeError('boom'), 'boom');
    });
  });
}
