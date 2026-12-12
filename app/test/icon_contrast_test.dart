import 'dart:io';
import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:multi_platform_publisher/src/models.dart';
import 'package:multi_platform_publisher/src/theme.dart';
import 'package:multi_platform_publisher/src/widgets.dart';

double _luminance(Color c) {
  double channel(double v) =>
      v <= 0.03928 ? v / 12.92 : math.pow((v + 0.055) / 1.055, 2.4).toDouble();
  return 0.2126 * channel(c.r) + 0.7152 * channel(c.g) + 0.0722 * channel(c.b);
}

double _contrast(Color a, Color b) {
  final la = _luminance(a);
  final lb = _luminance(b);
  return (math.max(la, lb) + 0.05) / (math.min(la, lb) + 0.05);
}

void main() {
  test('every platform glyph clears 3.5:1 on its tile, both themes', () {
    expect(platforms.length, 13);
    for (final p in platforms) {
      for (final dark in [false, true]) {
        final (tile, glyph) = PlatformAvatar.tileAndGlyph(
          p.id,
          dark: dark,
          onAccent: false,
        );
        expect(tile, isNotNull, reason: p.id);
        expect(
          _contrast(glyph, tile!),
          greaterThanOrEqualTo(3.5),
          reason: '${p.id} dark=$dark glyph=$glyph tile=$tile',
        );
      }
    }
  });

  test('tile colors are the audit values; monochrome glyphs invert', () {
    for (final id in ['tiktok', 'x']) {
      final (lightTile, lightGlyph) = PlatformAvatar.tileAndGlyph(
        id,
        dark: false,
        onAccent: false,
      );
      final (darkTile, darkGlyph) = PlatformAvatar.tileAndGlyph(
        id,
        dark: true,
        onAccent: false,
      );
      expect(lightTile, Colors.white);
      expect(lightGlyph, Colors.black);
      expect(darkTile, const Color(0xFF2C2C2E));
      expect(darkGlyph, Colors.white);
    }
    final (douyinTile, douyinGlyph) = PlatformAvatar.tileAndGlyph(
      'douyin',
      dark: true,
      onAccent: false,
    );
    expect(douyinTile, const Color(0xFF17181C));
    expect(douyinGlyph, Colors.white);
  });

  test('on accent selection there is no tile and the glyph is white', () {
    for (final p in platforms) {
      for (final dark in [false, true]) {
        final (tile, glyph) = PlatformAvatar.tileAndGlyph(
          p.id,
          dark: dark,
          onAccent: true,
        );
        expect(tile, isNull, reason: p.id);
        expect(glyph, Colors.white, reason: p.id);
        // White on the system accent is the selection pattern.
        expect(
          _contrast(glyph, Mac(dark).accentC),
          greaterThanOrEqualTo(3.5),
          reason: '${p.id} dark=$dark on accent',
        );
      }
    }
  });

  testWidgets('dimmed splits alpha: glyph 0.45, tile 0.6', (tester) async {
    final p = platforms.firstWhere((e) => e.id == 'tiktok');
    await tester.pumpWidget(
      MaterialApp(
        theme: const Mac(true).themeData(),
        home: Scaffold(body: PlatformAvatar(p, size: 28, dimmed: true)),
      ),
    );
    final box = tester.widget<AnimatedContainer>(
      find.descendant(
        of: find.byType(PlatformAvatar),
        matching: find.byType(AnimatedContainer),
      ),
    );
    final decoration = box.decoration! as BoxDecoration;
    expect(decoration.color!.a, closeTo(0.6, 0.001));
    expect(decoration.color!.r, closeTo(0x2C / 255, 0.001));
  });

  test('xigua asset is the IconPark glyph recoloured to #FE0944', () {
    final svg = File('assets/icons/xigua.svg').readAsStringSync();
    expect(svg, contains('fill="#FE0944"'));
    expect(svg, contains('Xigua Video'));
    final webSvg = File('../web/icons/xigua.svg').readAsStringSync();
    expect(webSvg, svg);
  });
}
