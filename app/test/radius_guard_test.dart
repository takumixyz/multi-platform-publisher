import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:flutter/material.dart' show BorderRadius, Radius;
import 'package:multi_platform_publisher/src/theme.dart';
import 'package:multi_platform_publisher/src/widgets.dart'
    show groupedRowRadius;

/// Unified radius system guard (Moritz, 2026-12-12): one radius
/// scale everywhere, no exceptions. Stray numeric radius literals
/// outside the token definitions in theme.dart fail this test.
/// See docs/radius-system.md for the token table and scheme.
///
/// Documented allowlist (not violations):
/// - Token definitions and formulas in theme.dart (`Radii.icon` =
///   size × 0.25, `Radii.cover` = h × 0.14 capped at 12,
///   `Radii.nested` = outer − inset for concentric corners).
/// - `BorderRadius.zero` (square corners, e.g. middle column flat
///   on the base, full-bleed sheets).
/// - Parameterized radii (`BorderRadius.circular(widget.radius)`,
///   `BorderRadius.circular(Radii.nested(...))`) — the value comes
///   from a token at the call site.
/// - `CupertinoActivityIndicator(radius:)` — spinner size, not a
///   corner radius.
void main() {
  test('radius tokens match the floating-card scheme', () {
    expect(Radii.sheet, 24);
    expect(Radii.panel, 22);
    expect(Radii.card, 16);
    expect(Radii.menu, 14);
    expect(Radii.inset, 12);
    expect(Radii.row, 10);
    expect(Radii.field, 10);
    expect(Radii.icon(40), 10); // size × 0.25
    expect(Radii.cover(100), 12); // h × 0.14 capped at 12
    expect(Radii.cover(50), closeTo(7, 0.001));
    // Concentric nesting: inner = outer − inset.
    expect(Radii.nested(Radii.panel, 12), Radii.row);
    expect(Radii.nested(Radii.field, 2), 8);
    expect(Radii.nested(Radii.card, 10), Radii.micro);
  });

  test('grouped rows follow section corners, middle rows square', () {
    const card = Radius.circular(Radii.card);
    expect(groupedRowRadius(0, 6), BorderRadius.vertical(top: card));
    expect(groupedRowRadius(5, 6), BorderRadius.vertical(bottom: card));
    expect(groupedRowRadius(2, 6), BorderRadius.zero);
    expect(groupedRowRadius(0, 1), BorderRadius.all(card));
    expect(
      groupedRowRadius(0, 3, flat: true),
      BorderRadius.vertical(top: Radius.circular(Radii.inset)),
    );
  });

  test('no stray radius literals outside theme tokens', () {
    // Whole-file scan so multi-line calls cannot hide a literal:
    //   BorderRadius.circular(
    //     8,
    //   )
    final patterns = <String, RegExp>{
      'BorderRadius.circular(<number>)': RegExp(
        r'BorderRadius\.circular\(\s*[0-9]',
      ),
      'Radius.circular(<number>)': RegExp(r'Radius\.circular\(\s*[0-9]'),
      'Radius.elliptical(<number>)': RegExp(r'Radius\.elliptical\(\s*[0-9]'),
      'borderRadius: <number>': RegExp(r'\bborderRadius:\s*[0-9]'),
      'cornerRadius: <number>': RegExp(r'\bcornerRadius:\s*[0-9]'),
      'radius: <number>': RegExp(r'\bradius:\s*[0-9]'),
    };
    final offenders = <String>[];
    for (final entity in Directory('lib').listSync(recursive: true)) {
      if (entity is! File || !entity.path.endsWith('.dart')) continue;
      final source = entity.readAsStringSync();
      for (final entry in patterns.entries) {
        for (final match in entry.value.allMatches(source)) {
          // Allowlist: spinner size, not a corner radius.
          final lineStart = source.lastIndexOf('\n', match.start) + 1;
          var lineEnd = source.indexOf('\n', match.start);
          if (lineEnd < 0) lineEnd = source.length;
          final line = source.substring(lineStart, lineEnd);
          if (line.contains('CupertinoActivityIndicator')) continue;
          final lineNo =
              '\n'.allMatches(source.substring(0, match.start)).length + 1;
          offenders.add('${entity.path}:$lineNo [${entry.key}] ${line.trim()}');
        }
      }
    }
    expect(
      offenders,
      isEmpty,
      reason:
          'Use Radii tokens instead (docs/radius-system.md):\n'
          '${offenders.join('\n')}',
    );
  });
}
