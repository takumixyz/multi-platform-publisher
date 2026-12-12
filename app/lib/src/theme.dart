import 'package:flutter/material.dart';

/// Neutral macOS semantic colors, hard-coded so Windows and macOS
/// render identically (docs/macos-design-audit.md §3). No warm tint:
/// content is the quiet neutral layer, glass floats above it, and the
/// system accent is reserved for selection in the key pane plus the
/// one prominent action per bar.
class Mac {
  final bool dark;
  const Mac(this.dark);

  // System accent (light / dark) and status fills (dots, switch, bars).
  static const accent = Color(0xFF007AFF);
  static const accentDark = Color(0xFF0A84FF);
  static const green = Color(0xFF34C759);
  static const greenDark = Color(0xFF30D158);
  static const red = Color(0xFFFF3B30);
  static const redDark = Color(0xFFFF453A);
  static const orange = Color(0xFFFF9500);
  static const orangeDark = Color(0xFFFF9F0A);

  Color get accentC => dark ? accentDark : accent;
  Color get greenC => dark ? greenDark : green;
  Color get redC => dark ? redDark : red;
  Color get orangeC => dark ? orangeDark : orange;
  // Darker variants that stay legible as small text on content.
  Color get greenText =>
      dark ? const Color(0xFF30D158) : const Color(0xFF248A3D);
  Color get redText => dark ? const Color(0xFFFF6961) : const Color(0xFFD70015);
  Color get orangeText =>
      dark ? const Color(0xFFFFB340) : const Color(0xFFB25F00);

  Color get label => dark
      ? Colors.white.withValues(alpha: 0.85)
      : Colors.black.withValues(alpha: 0.85);
  Color get secondary => dark
      ? Colors.white.withValues(alpha: 0.60)
      : Colors.black.withValues(alpha: 0.55);
  // Non-text only (glyphs, disabled marks); never body copy.
  Color get tertiary => dark
      ? Colors.white.withValues(alpha: 0.32)
      : Colors.black.withValues(alpha: 0.28);
  Color get placeholder => dark
      ? Colors.white.withValues(alpha: 0.36)
      : Colors.black.withValues(alpha: 0.32);
  Color get separator => dark
      ? Colors.white.withValues(alpha: 0.12)
      : Colors.black.withValues(alpha: 0.10);
  Color get windowBg =>
      dark ? const Color(0xFF282828) : const Color(0xFFECECEC);
  Color get contentBg =>
      dark ? const Color(0xFF1E1E1E) : const Color(0xFFFFFFFF);
  Color get groupBg => dark ? const Color(0xFF2C2C2E) : const Color(0xFFF5F5F7);
  Color get groupBg2 =>
      dark ? const Color(0xFF3A3A3C) : const Color(0xFFE8E8ED);
  // Detail/inspector pane and the flat inset sections inside it.
  Color get cardBg => contentBg;
  Color get insetBg => groupBg;
  Color get fieldBg => contentBg;
  Color get fieldBorder => dark
      ? Colors.white.withValues(alpha: 0.16)
      : Colors.black.withValues(alpha: 0.14);
  // System fills: rgba(120,120,128) at primary/secondary/tertiary alpha.
  Color get fillPrimary =>
      const Color(0xFF787880).withValues(alpha: dark ? 0.36 : 0.20);
  Color get fillSecondary =>
      const Color(0xFF787880).withValues(alpha: dark ? 0.32 : 0.16);
  Color get fillTertiary =>
      const Color(0xFF787880).withValues(alpha: dark ? 0.24 : 0.12);
  Color get hoverFill => label.withValues(alpha: dark ? 0.07 : 0.05);
  // Control fill inside a glass bar (fills, never glass-on-glass).
  Color get controlFill => label.withValues(alpha: dark ? 0.14 : 0.08);
  Color get selection => accentC;
  // Selection in the non-key pane: neutral, label stays label-colored.
  Color get selectionUnemphasized => dark
      ? Colors.white.withValues(alpha: 0.14)
      : Colors.black.withValues(alpha: 0.10);

  // macOS text styles (audit §2): whole-point sizes, system leading.
  TextStyle get body => TextStyle(fontSize: 13, height: 16 / 13, color: label);
  TextStyle get bodySecondary =>
      TextStyle(fontSize: 13, height: 16 / 13, color: secondary);
  TextStyle get callout =>
      TextStyle(fontSize: 12, height: 15 / 12, color: secondary);
  TextStyle get caption =>
      TextStyle(fontSize: 11, height: 14 / 11, color: secondary);
  TextStyle get footnote =>
      TextStyle(fontSize: 10, height: 13 / 10, color: secondary);
  // Body emphasized — field labels, row emphasis. Not Headline-bold.
  TextStyle get headline => TextStyle(
    fontSize: 13,
    height: 16 / 13,
    fontWeight: FontWeight.w600,
    color: label,
  );
  // Title 3 emphasized — detail header.
  TextStyle get title => TextStyle(
    fontSize: 15,
    height: 20 / 15,
    fontWeight: FontWeight.w600,
    color: label,
  );
  // Title 1 — episode title in the middle column.
  TextStyle get largeTitle => TextStyle(
    fontSize: 22,
    height: 26 / 22,
    fontWeight: FontWeight.w400,
    color: label,
  );
  // Subheadline emphasized — section/group headers.
  TextStyle get sectionHeader => TextStyle(
    fontSize: 11,
    height: 14 / 11,
    fontWeight: FontWeight.w600,
    color: secondary,
  );
  TextStyle get mono => TextStyle(
    fontSize: 11,
    height: 14 / 11,
    fontFamily: 'monospace',
    fontFamilyFallback: const ['SF Mono', 'Menlo', 'Consolas'],
    color: secondary,
  );

  ThemeData themeData() {
    final base = dark ? ThemeData.dark() : ThemeData.light();
    return base.copyWith(
      scaffoldBackgroundColor: windowBg,
      focusColor: accentC.withValues(alpha: 0.16),
      hoverColor: hoverFill,
      highlightColor: label.withValues(alpha: 0.08),
      splashColor: Colors.transparent,
      sliderTheme: SliderThemeData(
        activeTrackColor: accentC,
        inactiveTrackColor: fillTertiary,
        thumbColor: Colors.white,
        overlayColor: accentC.withValues(alpha: 0.14),
        trackHeight: 4,
        thumbShape: const RoundSliderThumbShape(enabledThumbRadius: 8),
        overlayShape: const RoundSliderOverlayShape(overlayRadius: 14),
      ),
      scrollbarTheme: ScrollbarThemeData(
        thumbColor: WidgetStatePropertyAll(
          label.withValues(alpha: dark ? 0.28 : 0.22),
        ),
        thickness: const WidgetStatePropertyAll(6),
        radius: const Radius.circular(Radii.scrollbar),
        interactive: true,
      ),
      // Material date/time pickers themed to the same tokens until
      // they are replaced by a glass sheet (audit §8).
      datePickerTheme: DatePickerThemeData(
        backgroundColor: groupBg,
        surfaceTintColor: Colors.transparent,
        shape: RoundedRectangleBorder(borderRadius: Radii.sheetR),
        headerBackgroundColor: groupBg,
        headerForegroundColor: label,
      ),
      timePickerTheme: TimePickerThemeData(
        backgroundColor: groupBg,
        shape: RoundedRectangleBorder(borderRadius: Radii.sheetR),
        hourMinuteColor: fillTertiary,
        dayPeriodColor: fillTertiary,
      ),
      popupMenuTheme: PopupMenuThemeData(
        color: groupBg,
        surfaceTintColor: Colors.transparent,
        shape: RoundedRectangleBorder(borderRadius: Radii.menuR),
      ),
      tooltipTheme: TooltipThemeData(
        decoration: BoxDecoration(
          color: groupBg2,
          borderRadius: Radii.microR,
          border: Border.all(color: separator, width: Radii.hairline),
        ),
        textStyle: TextStyle(fontSize: 11, height: 14 / 11, color: label),
      ),
      dialogTheme: DialogThemeData(
        backgroundColor: groupBg,
        surfaceTintColor: Colors.transparent,
        shape: RoundedRectangleBorder(borderRadius: Radii.sheetR),
      ),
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
          'Segoe UI Variable Text',
          'Segoe UI',
          'PingFang SC',
          'Microsoft YaHei UI',
        ],
      ),
    );
  }
}

/// Single corner-radius system for the whole app — Moritz's
/// floating-card scheme (binding, 2026-12-12): left/right columns are
/// floating rounded cards (panel 22, 12 pt edge margin, hairline +
/// shadow) on the base; the middle column sits flat on the base with
/// no card; the bottom action bar is floating glass; the right form
/// uses flat insets. Concentric rule: a nested element's radius =
/// parent radius − inset between them (see [Radii.nested]).
///
/// Scale (outer → inner):
///   sheet 24 · panel 22 · card 16 · menu 14 · inset 12 · row/field 10
/// Capsule is reserved for glass buttons, segmented controls, chips,
/// switches and toast. Icon containers = size × 0.25 ([Radii.icon]);
/// cover thumbnails = height × 0.14 capped at 12 ([Radii.cover]).
/// Hairlines are 0.5 pt everywhere.
class Radii {
  Radii._();
  static const double hairline = 0.5;
  static const double sheet = 24; // dialogs / settings / onboarding
  static const double panel = 22; // floating side cards + action bar
  static const double card = 16; // grouped sections, asset/progress cards
  static const double menu = 14; // popup menus
  static const double inset = 12; // flat inset sections in right form
  static const double row = 10; // list-row selection
  static const double field = 10; // text fields, chips editor, popup buttons
  static const double micro = 6; // small text-button hover/focus fills
  static const double scrollbar = 3; // scrollbar thumb (6 pt thick)
  static const double capsule = 999;

  /// Concentric inner radius for an element inset by [inset] inside a
  /// parent with radius [outer].
  static double nested(double outer, double inset) =>
      (outer - inset).clamp(0, outer).toDouble();

  /// Radius for square icon containers, 25% of size.
  static double icon(double size) => size * 0.25;

  /// Cover thumbnail radius, proportional to height, capped at 12.
  static double cover(double height) => (height * 0.14).clamp(4, 12).toDouble();

  static BorderRadius get sheetR => BorderRadius.circular(sheet);
  static BorderRadius get panelR => BorderRadius.circular(panel);
  static BorderRadius get cardR => BorderRadius.circular(card);
  static BorderRadius get menuR => BorderRadius.circular(menu);
  static BorderRadius get insetR => BorderRadius.circular(inset);
  static BorderRadius get rowR => BorderRadius.circular(row);
  static BorderRadius get fieldR => BorderRadius.circular(field);
  static BorderRadius get microR => BorderRadius.circular(micro);
  static BorderRadius get capsuleR => BorderRadius.circular(capsule);
}

extension MacContext on BuildContext {
  Mac get mac => Mac(Theme.of(this).brightness == Brightness.dark);
}

/// Single motion system for the whole app. Durations are short and
/// physical: [fast] for press/hover feedback, [base] for selection and
/// content swaps, [slow] for sheets, theme and language crossfades.
/// Only transform/opacity (and solid-color lerps on the content layer)
/// are animated — glass blur sigma is never animated.
///
/// Reduced motion: when the platform asks to disable animations
/// ([MediaQueryData.disableAnimations]), every duration collapses to
/// near-instant via [Motion.duration], so callers never branch.
class Motion {
  Motion._();

  static const Duration fast = Duration(milliseconds: 120);
  static const Duration base = Duration(milliseconds: 220);
  static const Duration slow = Duration(milliseconds: 360);

  /// Sheet/dialog enter (exit uses [base]).
  static const Duration sheet = Duration(milliseconds: 320);

  /// Per-item delay step for staggered entrances (capped by callers).
  static const Duration stagger = Duration(milliseconds: 36);

  /// Default enter/settle curve: quick start, long soft landing.
  static const Curve curve = Curves.easeOutCubic;

  /// Symmetric moves (sliding indicators, panel swaps).
  static const Curve curveInOut = Curves.easeInOutCubic;

  /// Exits accelerate away.
  static const Curve curveExit = Curves.easeInCubic;

  /// Slight overshoot for small pops (check marks, dots).
  static const Curve curvePop = Curves.easeOutBack;

  /// Developer slow-motion factor (1 = normal). Set by the store only
  /// while Developer mode + slow motion are both on; every duration
  /// routed through [duration]/[delay] scales with it.
  static double timeScale = 1;

  static Duration scaled(Duration d) =>
      Duration(microseconds: (d.inMicroseconds * timeScale).round());

  static bool reduced(BuildContext context) =>
      MediaQuery.maybeDisableAnimationsOf(context) ?? false;

  /// [d] scaled by [timeScale], or near-instant under reduced motion.
  /// 1ms (not zero) keeps switchers/tween builders on their normal
  /// completion path. Reduced motion wins over slow motion.
  static Duration duration(BuildContext context, Duration d) =>
      reduced(context) ? const Duration(milliseconds: 1) : scaled(d);

  /// Stagger delay for item [index], capped so long lists stay snappy
  /// and zero under reduced motion.
  static Duration delay(BuildContext context, int index, {int cap = 8}) =>
      reduced(context)
      ? Duration.zero
      : scaled(stagger * index.clamp(0, cap).toInt());
}

extension MotionContext on BuildContext {
  /// Shorthand: `context.motion(Motion.base)`.
  Duration motion(Duration d) => Motion.duration(this, d);
  bool get reducedMotion => Motion.reduced(this);
}
