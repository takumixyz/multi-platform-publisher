import 'dart:ui' as ui;

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import 'theme.dart';

/// Loads the Liquid Glass fragment shader once; falls back to plain blur
/// if the platform cannot compile it.
class GlassShader {
  static ui.FragmentProgram? _program;
  static bool _tried = false;

  static Future<void> ensureLoaded() async {
    if (_tried) return;
    _tried = true;
    try {
      _program = await ui.FragmentProgram.fromAsset(
        'shaders/liquid_glass.frag',
      );
    } catch (_) {
      _program = null;
    }
  }

  static bool get available => _program != null;

  static ui.FragmentShader? create() => _program?.fragmentShader();
}

/// Global glass tuning. [transparency] is the user setting
/// (Settings → Appearance, 0.45..1.3, multiplier on glass alpha).
/// [blurScale], [saturation] and [devTransparency] are Developer-mode
/// overrides layered on top; the store passes neutral values
/// (1 / 1.25 / 1) whenever Developer mode is off, so normal rendering
/// is unchanged.
class GlassSettings extends InheritedWidget {
  final double transparency; // multiplier on glass alpha
  final double blurScale; // multiplier on blur sigma
  final double saturation; // backdrop saturation (1 = none)
  final double devTransparency; // extra alpha multiplier (developer)
  const GlassSettings({
    super.key,
    required this.transparency,
    this.blurScale = 1,
    this.saturation = 1.25,
    this.devTransparency = 1,
    required super.child,
  });
  static double of(BuildContext context) =>
      context
          .dependOnInheritedWidgetOfExactType<GlassSettings>()
          ?.transparency ??
      1.0;
  static GlassSettings? maybeOf(BuildContext context) =>
      context.dependOnInheritedWidgetOfExactType<GlassSettings>();
  @override
  bool updateShouldNotify(GlassSettings old) =>
      old.transparency != transparency ||
      old.blurScale != blurScale ||
      old.saturation != saturation ||
      old.devTransparency != devTransparency;
}

enum GlassVariant { regular, clear }

enum GlassShadow { bar, sheet, none }

/// A Liquid Glass surface: backdrop blur + saturation, then the custom
/// refraction/specular shader as an image filter, tinted fill, specular
/// top highlight border and soft shadow. Interactive press glow/scale.
class LiquidGlass extends StatefulWidget {
  final Widget child;
  final double radius;
  final GlassVariant variant;
  final Color? tint;
  final double? tintAlpha;
  final EdgeInsetsGeometry? padding;
  final VoidCallback? onTap;
  final bool interactive;

  /// Shadow weight: floating bars (default), sheets (heavier), or
  /// none for edge-to-edge panes that use a separator instead.
  final GlassShadow shadow;
  const LiquidGlass({
    super.key,
    required this.child,
    this.radius = Radii.panel,
    this.variant = GlassVariant.regular,
    this.tint,
    this.tintAlpha,
    this.padding,
    this.onTap,
    this.interactive = false,
    this.shadow = GlassShadow.bar,
  });

  @override
  State<LiquidGlass> createState() => _LiquidGlassState();
}

class _LiquidGlassState extends State<LiquidGlass> {
  double _press = 0;
  bool _hover = false;
  bool _focused = false;
  ui.FragmentShader? _shader;
  static bool _shaderUnsupported = false;

  @override
  void initState() {
    super.initState();
    if (!_shaderUnsupported && ui.ImageFilter.isShaderFilterSupported) {
      _shader = GlassShader.create();
    } else if (!ui.ImageFilter.isShaderFilterSupported) {
      _shaderUnsupported = true;
    }
  }

  @override
  void dispose() {
    _shader?.dispose();
    _shader = null;
    super.dispose();
  }

  ui.ImageFilter _filter(
    Size size,
    double dpr,
    bool dark,
    double fillAlpha,
    GlassSettings? glass,
  ) {
    // Regular σ18, clear σ10; as the user's transparency setting
    // thins the fill, blur grows so text on glass keeps a floor.
    // Developer blur scale multiplies the result (1 = unchanged).
    final baseSigma = widget.variant == GlassVariant.clear
        ? 10.0
        : (18 + (0.55 - fillAlpha) * 20).clamp(14.0, 30.0).toDouble();
    final blurSigma = (baseSigma * (glass?.blurScale ?? 1))
        .clamp(0.0, 80.0)
        .toDouble();
    final blur = ui.ImageFilter.blur(
      sigmaX: blurSigma,
      sigmaY: blurSigma,
      tileMode: TileMode.clamp,
    );
    // Mild saturation lift like real glass (saturate ~125% default;
    // Developer mode can move it).
    final s = glass?.saturation ?? 1.25;
    const lumR = 0.2126, lumG = 0.7152, lumB = 0.0722;
    final sat = ColorFilter.matrix(<double>[
      lumR + (1 - lumR) * s,
      lumG - lumG * s,
      lumB - lumB * s,
      0,
      0,
      lumR - lumR * s,
      lumG + (1 - lumG) * s,
      lumB - lumB * s,
      0,
      0,
      lumR - lumR * s,
      lumG - lumG * s,
      lumB + (1 - lumB) * s,
      0,
      0,
      0,
      0,
      0,
      1,
      0,
    ]);
    var filter = ui.ImageFilter.compose(outer: sat, inner: blur);
    final shader = _shader;
    // ImageFilter.shader needs Impeller (Windows/macOS/Linux desktop).
    // On web/CanvasKit it throws — fall back to blur+saturation+sheen.
    if (!_shaderUnsupported &&
        shader != null &&
        size.width > 0 &&
        size.height > 0) {
      final safeDpr = dpr.clamp(1.0, 4.0).toDouble();
      shader.setFloat(0, size.width * safeDpr);
      shader.setFloat(1, size.height * safeDpr);
      shader.setFloat(2, widget.radius * safeDpr);
      shader.setFloat(3, _press);
      shader.setFloat(4, dark ? 1.0 : 0.0);
      shader.setFloat(5, widget.variant == GlassVariant.clear ? 1.0 : 0.0);
      shader.setFloat(6, safeDpr);
      try {
        filter = ui.ImageFilter.compose(
          outer: ui.ImageFilter.shader(shader),
          inner: filter,
        );
      } catch (_) {
        _shaderUnsupported = true;
        _shader?.dispose();
        _shader = null;
      }
    }
    return filter;
  }

  @override
  Widget build(BuildContext context) {
    final mac = context.mac;
    final dark = mac.dark;
    final glass = GlassSettings.maybeOf(context);
    final alphaScale = glass?.transparency ?? 1.0;
    final devAlpha = glass?.devTransparency ?? 1.0;
    final baseAlpha =
        (widget.tintAlpha ??
            (widget.variant == GlassVariant.clear ? 0.28 : 0.55)) *
        alphaScale *
        devAlpha;
    // Legibility floor/ceiling whatever the user slider says. The
    // developer multiplier deliberately goes beyond it (that is its
    // point), so its range is wider.
    final fillAlpha = devAlpha == 1
        ? baseAlpha.clamp(0.35, 0.95).toDouble()
        : baseAlpha.clamp(0.02, 0.98).toDouble();
    final fill =
        (widget.tint ?? (dark ? const Color(0xFF2C2C2E) : Colors.white))
            .withValues(alpha: fillAlpha);
    final radius = BorderRadius.circular(widget.radius);

    final dpr = MediaQuery.devicePixelRatioOf(context);
    Widget content = LayoutBuilder(
      builder: (context, constraints) {
        final size = Size(
          constraints.maxWidth.isFinite ? constraints.maxWidth : 300,
          constraints.maxHeight.isFinite ? constraints.maxHeight : 60,
        );
        return ClipRRect(
          borderRadius: radius,
          child: BackdropFilter(
            filter: _filter(size, dpr, dark, fillAlpha, glass),
            child: Container(
              padding: widget.padding,
              decoration: BoxDecoration(
                borderRadius: radius,
                // One 0.5 pt edge; the shader keeps its top specular.
                // No gradient sheen — gradient + border + shadow on
                // one surface is what read as molded plastic.
                color: fill,
                border: Border.all(
                  color: Colors.white.withValues(alpha: dark ? 0.14 : 0.45),
                  width: Radii.hairline,
                ),
              ),
              child: widget.child,
            ),
          ),
        );
      },
    );

    if (widget.shadow != GlassShadow.none) {
      final sheet = widget.shadow == GlassShadow.sheet;
      content = DecoratedBox(
        decoration: BoxDecoration(
          borderRadius: radius,
          boxShadow: [
            BoxShadow(
              color: Colors.black.withValues(
                alpha: sheet ? 0.25 : (dark ? 0.40 : 0.18),
              ),
              blurRadius: sheet ? 40 : 24,
              offset: Offset(0, sheet ? 12 : 8),
            ),
          ],
        ),
        child: content,
      );
    }

    if (widget.interactive || widget.onTap != null) {
      final enabled = widget.onTap != null;
      // Hover sheen + keyboard focus ring ride above the glass as
      // opacity/border only — the backdrop blur itself never animates.
      content = Stack(
        clipBehavior: Clip.none, // keep the glass shadow unclipped
        children: [
          content,
          Positioned.fill(
            child: IgnorePointer(
              child: AnimatedOpacity(
                opacity: enabled && _hover && _press == 0 ? 1 : 0,
                duration: context.motion(Motion.fast),
                curve: Motion.curve,
                child: DecoratedBox(
                  decoration: BoxDecoration(
                    borderRadius: radius,
                    color: Colors.white.withValues(alpha: dark ? 0.07 : 0.16),
                  ),
                ),
              ),
            ),
          ),
          Positioned.fill(
            child: IgnorePointer(
              child: AnimatedContainer(
                duration: context.motion(Motion.fast),
                curve: Motion.curve,
                decoration: BoxDecoration(
                  borderRadius: radius,
                  border: Border.all(
                    color: _focused
                        ? (widget.tint != null
                              ? Colors.white.withValues(alpha: 0.95)
                              : mac.accentC.withValues(alpha: 0.9))
                        : Colors.transparent,
                    width: 2,
                  ),
                ),
              ),
            ),
          ),
        ],
      );
      content = FocusableActionDetector(
        enabled: enabled,
        mouseCursor: enabled ? SystemMouseCursors.click : MouseCursor.defer,
        onShowHoverHighlight: (v) {
          if (_hover != v) setState(() => _hover = v);
        },
        onShowFocusHighlight: (v) {
          if (_focused != v) setState(() => _focused = v);
        },
        shortcuts: const {
          SingleActivator(LogicalKeyboardKey.enter): ActivateIntent(),
          SingleActivator(LogicalKeyboardKey.numpadEnter): ActivateIntent(),
          SingleActivator(LogicalKeyboardKey.space): ActivateIntent(),
        },
        actions: {
          ActivateIntent: CallbackAction<ActivateIntent>(
            onInvoke: (_) {
              widget.onTap?.call();
              return null;
            },
          ),
        },
        child: GestureDetector(
          onTap: widget.onTap,
          onTapDown: enabled ? (_) => setState(() => _press = 1) : null,
          onTapUp: enabled ? (_) => setState(() => _press = 0) : null,
          onTapCancel: enabled ? () => setState(() => _press = 0) : null,
          child: AnimatedScale(
            // Floating glass may settle under press; never hover-grow.
            scale: enabled && _press > 0 ? 0.98 : 1.0,
            duration: context.motion(Motion.fast),
            curve: Motion.curve,
            child: content,
          ),
        ),
      );
    }
    return content;
  }
}

/// Push button as a *fill*, never glass: buttons sit inside glass
/// bars and sheets, and glass-on-glass is what made the old UI read
/// as plastic (audit §1/§6). Medium controls are 28 pt rounded
/// rectangles; the one prominent action is a 36 pt accent capsule.
/// [capsule] forces the capsule shape for secondary buttons inside a
/// capsule bar (concentricity). Press = fill darkens; no hover-grow.
class GlassButton extends StatefulWidget {
  final String label;
  final IconData? icon;
  final VoidCallback? onTap;
  final bool prominent;
  final bool destructive;
  final bool capsule;
  const GlassButton({
    super.key,
    required this.label,
    this.icon,
    this.onTap,
    this.prominent = false,
    this.destructive = false,
    this.capsule = false,
  });

  @override
  State<GlassButton> createState() => _GlassButtonState();
}

class _GlassButtonState extends State<GlassButton> {
  bool _hover = false;
  bool _press = false;
  bool _focused = false;

  @override
  Widget build(BuildContext context) {
    final mac = context.mac;
    final enabled = widget.onTap != null;
    final prominent = widget.prominent;
    // All glass buttons share the capsule radius (unified system);
    // prominence is color/weight only, never a different corner.
    final radius = Radii.capsuleR;
    final fg = !enabled
        ? mac.label.withValues(alpha: 0.35)
        : prominent
        ? Colors.white
        : widget.destructive
        ? mac.redText
        : mac.label;
    final Color fill;
    if (prominent) {
      fill = mac.accentC.withValues(
        alpha: !enabled
            ? 0.35
            : _press
            ? 0.82
            : _hover
            ? 0.96
            : 0.92,
      );
    } else {
      final base = mac.controlFill;
      fill = !enabled
          ? base.withValues(alpha: base.a * 0.5)
          : _press
          ? mac.label.withValues(alpha: mac.dark ? 0.20 : 0.14)
          : _hover
          ? mac.label.withValues(alpha: mac.dark ? 0.17 : 0.11)
          : base;
    }
    return Semantics(
      button: true,
      enabled: enabled,
      label: widget.label,
      child: FocusableActionDetector(
        enabled: enabled,
        mouseCursor: enabled ? SystemMouseCursors.click : MouseCursor.defer,
        onShowHoverHighlight: (v) {
          if (_hover != v) setState(() => _hover = v);
        },
        onShowFocusHighlight: (v) {
          if (_focused != v) setState(() => _focused = v);
        },
        shortcuts: const {
          SingleActivator(LogicalKeyboardKey.enter): ActivateIntent(),
          SingleActivator(LogicalKeyboardKey.numpadEnter): ActivateIntent(),
          SingleActivator(LogicalKeyboardKey.space): ActivateIntent(),
        },
        actions: {
          ActivateIntent: CallbackAction<ActivateIntent>(
            onInvoke: (_) {
              widget.onTap?.call();
              return null;
            },
          ),
        },
        child: GestureDetector(
          onTap: widget.onTap,
          onTapDown: enabled ? (_) => setState(() => _press = true) : null,
          onTapUp: enabled ? (_) => setState(() => _press = false) : null,
          onTapCancel: enabled ? () => setState(() => _press = false) : null,
          behavior: HitTestBehavior.opaque,
          child: AnimatedContainer(
            duration: context.motion(Motion.fast),
            curve: Motion.curve,
            constraints: const BoxConstraints(minHeight: 34),
            padding: EdgeInsets.symmetric(
              horizontal: prominent ? 16 : 12,
              vertical: 7,
            ),
            decoration: BoxDecoration(
              color: fill,
              borderRadius: radius,
              border: Border.all(
                color: _focused
                    ? mac.accentC.withValues(alpha: 0.55)
                    : Colors.transparent,
                width: 2,
              ),
            ),
            child: LayoutBuilder(
              builder: (context, constraints) {
                final labelText = Text(
                  widget.label,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: TextStyle(
                    fontSize: 13,
                    height: 16 / 13,
                    fontWeight: prominent ? FontWeight.w600 : FontWeight.w400,
                    color: fg,
                  ),
                );
                return Row(
                  mainAxisSize: MainAxisSize.min,
                  mainAxisAlignment: MainAxisAlignment.center,
                  children: [
                    if (widget.icon != null) ...[
                      Icon(widget.icon, size: 15, color: fg),
                      const SizedBox(width: 6),
                    ],
                    if (constraints.maxWidth.isFinite)
                      Flexible(child: labelText)
                    else
                      labelText,
                  ],
                );
              },
            ),
          ),
        ),
      ),
    );
  }
}
