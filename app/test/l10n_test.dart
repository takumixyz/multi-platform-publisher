import 'package:flutter_test/flutter_test.dart';
import 'package:multi_platform_publisher/src/l10n.dart';
import 'package:multi_platform_publisher/src/models.dart';
import 'package:multi_platform_publisher/src/store.dart';

void main() {
  group('localization', () {
    test('default locale is English', () {
      final store = AppStore();
      expect(store.localeCode, 'en');
      expect(store.s.t('appName'), 'Fama');
      expect(store.s.t('fill'), 'Fill');
    });

    test('per-language mythology app names', () {
      expect(const S('en').t('appName'), 'Fama');
      expect(const S('zh').t('appName'), '朱雀');
      expect(const S('zh-Hant').t('appName'), '朱雀');
      expect(const S('ja').t('appName'), '八咫烏');
      expect(const S('ko').t('appName'), '삼족오');
      expect(const S('es').t('appName'), 'Iris');
      for (final (code, _) in S.locales) {
        expect(
          S(code).t('aboutText'),
          startsWith(S(code).t('appName')),
          reason: code,
        );
      }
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
    // Guard against mixed-language residuals creeping back in:
    // English/Spanish UI text must contain no CJK at all (canonical
    // option/category *keys* are Chinese by design and are not shown;
    // only values are checked), and every model option/category value
    // must resolve to a real translation in every locale.
    test('en/es values have no CJK; all option/category values resolve', () {
      final cjk = RegExp(
        r'[\u3400-\u9fff\uf900-\ufaff\u3040-\u30ff\uac00-\ud7af]',
      );
      for (final code in ['en', 'es']) {
        for (final e in S.tables[code]!.entries) {
          expect(
            cjk.hasMatch(e.value),
            isFalse,
            reason: '$code ${e.key} = ${e.value}',
          );
        }
      }
      // No locale may show the raw lookup key for a known value.
      for (final (code, _) in S.locales) {
        final s = S(code);
        for (final p in platforms) {
          expect(s.platformName(p.id), isNot('platform.${p.id}'));
          for (final f in p.fields) {
            expect(
              s.t(f.labelKey),
              isNot(f.labelKey),
              reason: '$code ${p.id} ${f.key} label',
            );
            for (final (value, labelKey) in f.options) {
              expect(
                s.t(labelKey),
                isNot(labelKey),
                reason: '$code ${p.id} ${f.key} option $value',
              );
              if (value.isNotEmpty && labelKey.startsWith('opt.')) {
                expect(
                  s.optionLabel(value),
                  isNot('opt.$value'),
                  reason: '$code optionLabel $value',
                );
              }
              if (value.isNotEmpty && labelKey.startsWith('cat.')) {
                expect(
                  s.categoryLabel(value),
                  isNot('cat.$value'),
                  reason: '$code categoryLabel $value',
                );
              }
            }
          }
          for (final step in p.steps) {
            expect(
              s.t(step.labelKey),
              isNot(step.labelKey),
              reason: '$code ${p.id} step ${step.key}',
            );
          }
        }
      }
      // Unknown (user-written) values pass through, never as opt./cat. keys.
      expect(const S('en').optionLabel('something-custom'), 'something-custom');
      expect(
        const S('en').categoryLabel('something-custom'),
        'something-custom',
      );
    });
  });
}
