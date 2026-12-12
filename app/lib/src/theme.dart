import 'package:flutter/material.dart';

/// Hard-coded macOS system colors so Windows and macOS render identically.
class Mac {
  final bool dark;
  const Mac(this.dark);

  static const accent = Color(0xFF2A548C); // desaturated steel blue
  static const accentDark = Color(0xFF406FA3);
  static const green = Color(0xFF3E9B63);
  static const red = Color(0xFFC94A42);
  static const orange = Color(0xFFC47A26);

  Color get accentC => dark ? accentDark : accent;
  Color get label => dark ? const Color(0xFFF2EFE9) : const Color(0xFF23211E);
  Color get secondary =>
      dark ? const Color(0x99E8E2D6) : const Color(0x99443F37);
  Color get tertiary =>
      dark ? const Color(0x4DE8E2D6) : const Color(0x4D443F37);
  Color get separator =>
      dark ? const Color(0x2EFFFFFF) : const Color(0x1F000000);
  Color get windowBg =>
      dark ? const Color(0xFF171716) : const Color(0xFFF1EEE8);
  Color get contentBg =>
      dark ? const Color(0xFF171716) : const Color(0xFFF6F4F0);
  Color get groupBg => dark ? const Color(0xFF211F1D) : const Color(0xFFFCFBF8);
  Color get groupBg2 =>
      dark ? const Color(0xFF2A2825) : const Color(0xFFECE8E0);
  // Floating side cards (left/right columns) and the flat inset
  // sections inside the right card.
  Color get cardBg => dark ? const Color(0xFF22201E) : const Color(0xFFFCFBF8);
  Color get insetBg => dark ? const Color(0xFF1B1A18) : const Color(0xFFF0ECE3);
  Color get fieldBg => dark ? const Color(0xFF1B1A19) : const Color(0xFFFCFBF8);
  Color get fieldBorder =>
      dark ? const Color(0xFF3D3A36) : const Color(0xFFD8D2C7);
  Color get fillTertiary =>
      dark ? const Color(0xFF2E2C29) : const Color(0xFFE7E2D8);
  Color get selection => accentC;
  // Ambient backdrop that glass refracts (subtle, content-derived feel).
  List<Color> get ambient => dark
      ? const [Color(0xFF1C1A17), Color(0xFF171716), Color(0xFF1A1D1A)]
      : const [Color(0xFFE9E3D7), Color(0xFFF6F4F0), Color(0xFFE2E6DE)];

  TextStyle get body => TextStyle(fontSize: 13, height: 1.35, color: label);
  TextStyle get bodySecondary =>
      TextStyle(fontSize: 13, height: 1.35, color: secondary);
  TextStyle get caption =>
      TextStyle(fontSize: 11.5, height: 1.35, color: secondary);
  TextStyle get headline =>
      TextStyle(fontSize: 13, fontWeight: FontWeight.w600, color: label);
  TextStyle get title =>
      TextStyle(fontSize: 17, fontWeight: FontWeight.w700, color: label);
  TextStyle get largeTitle => TextStyle(
    fontSize: 22,
    height: 1.2,
    fontWeight: FontWeight.w700,
    color: label,
  );
  TextStyle get sectionHeader =>
      TextStyle(fontSize: 12.5, fontWeight: FontWeight.w600, color: secondary);
  TextStyle get mono => TextStyle(
    fontSize: 11.5,
    fontFamily: 'monospace',
    fontFamilyFallback: const ['SF Mono', 'Menlo', 'Consolas'],
    color: secondary,
  );

  ThemeData themeData() {
    final base = dark ? ThemeData.dark() : ThemeData.light();
    return base.copyWith(
      scaffoldBackgroundColor: windowBg,
      colorScheme: base.colorScheme.copyWith(
        primary: accentC,
        surface: groupBg,
        onSurface: label,
      ),
      textTheme: base.textTheme.apply(
        bodyColor: label,
        displayColor: label,
        fontFamilyFallback: const [
          '-apple-system',
          'SF Pro Text',
          'PingFang SC',
          'Microsoft YaHei UI',
          'Segoe UI',
        ],
      ),
    );
  }
}

/// Single corner-radius system for the whole app. Concentric rule:
/// a nested element's radius = parent radius − inset between them
/// (see [Radii.nested]), so curves stay parallel at every level.
///
/// Scale (outer → inner):
///   sheet 24 · panel 22 · card 16 · menu 14 · inset 12 · row 10 · field 10
/// Capsule is reserved for glass buttons, segmented controls, switches,
/// chips/tags and toasts. Icon containers and cover thumbnails scale
/// with their size via [Radii.icon] / [Radii.cover].
class Radii {
  Radii._();
  static const double sheet = 24; // dialogs / settings / progress sheets
  static const double panel = 22; // floating bars, glass panels
  static const double card = 16; // grouped sections, asset/progress cards
  static const double menu = 14; // popup menus
  static const double inset = 12; // nested panels inside a sheet (log box)
  static const double row = 10; // list-row selection (= card − 6 inset)
  static const double field = 10; // text fields, chips editor, popup buttons
  static const double capsule = 999;

  /// Concentric inner radius for an element inset by [inset] inside a
  /// parent with radius [outer].
  static double nested(double outer, double inset) =>
      (outer - inset).clamp(0, outer).toDouble();

  /// Squircle-ish radius for square icon containers, ~25% of size.
  static double icon(double size) => size * 0.25;

  /// Cover thumbnail radius, proportional to height, capped below card.
  static double cover(double height) => (height * 0.14).clamp(4, 12).toDouble();

  static BorderRadius get sheetR => BorderRadius.circular(sheet);
  static BorderRadius get panelR => BorderRadius.circular(panel);
  static BorderRadius get cardR => BorderRadius.circular(card);
  static BorderRadius get menuR => BorderRadius.circular(menu);
  static BorderRadius get insetR => BorderRadius.circular(inset);
  static BorderRadius get rowR => BorderRadius.circular(row);
  static BorderRadius get fieldR => BorderRadius.circular(field);
  static BorderRadius get capsuleR => BorderRadius.circular(capsule);
}

extension MacContext on BuildContext {
  Mac get mac => Mac(Theme.of(this).brightness == Brightness.dark);
}
