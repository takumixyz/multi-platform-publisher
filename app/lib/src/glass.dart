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

/// Global glass transparency (macOS 27 user setting), 0.45..1.3.
/// Driven from Settings → Appearance and persisted by the store.
class GlassSettings extends InheritedWidget {
  final double transparency; // multiplier on glass alpha
  const GlassSettings({
    super.key,
    required this.transparency,
    required super.child,
  });
  static double of(BuildContext context) =>
      context
          .dependOnInheritedWidgetOfExactType<GlassSettings>()
          ?.transparency ??
      1.0;
  @override
  bool updateShouldNotify(GlassSettings old) =>
      old.transparency != transparency;
}

enum GlassVariant { regular, clear }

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
  });

  @override
  State<LiquidGlass> createState() => _LiquidGlassState();
}

class _LiquidGlassState extends State<LiquidGlass> {
  double _press = 0;
  ui.FragmentShader? _shader;
  static bool _shaderUnsupported = false;

  @override
  void initState() {
    super.initState();
    _shader = GlassShader.create();
  }

  ui.ImageFilter _filter(Size size, bool dark, double alphaScale) {
    final blurSigma = widget.variant == GlassVariant.clear ? 10.0 : 22.0;
    final blur = ui.ImageFilter.blur(
      sigmaX: blurSigma,
      sigmaY: blurSigma,
      tileMode: TileMode.clamp,
    );
    // Saturation boost like real glass (saturate ~180%).
    const s = 1.8;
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
      shader.setFloat(0, size.width);
      shader.setFloat(1, size.height);
      shader.setFloat(2, widget.radius);
      shader.setFloat(3, _press);
      shader.setFloat(4, dark ? 1.0 : 0.0);
      shader.setFloat(5, widget.variant == GlassVariant.clear ? 1.0 : 0.0);
      try {
        filter = ui.ImageFilter.compose(
          outer: ui.ImageFilter.shader(shader),
          inner: filter,
        );
      } catch (_) {
        _shaderUnsupported = true;
      }
    }
    return filter;
  }

  @override
  Widget build(BuildContext context) {
    final mac = context.mac;
    final dark = mac.dark;
    final alphaScale = GlassSettings.of(context);
    final baseAlpha =
        (widget.tintAlpha ??
            (widget.variant == GlassVariant.clear ? 0.28 : 0.58)) *
        alphaScale;
    final fill =
        (widget.tint ?? (dark ? const Color(0xFF2C2C2E) : Colors.white))
            .withValues(alpha: baseAlpha.clamp(0.08, 0.92));
    final radius = BorderRadius.circular(widget.radius);

    Widget content = LayoutBuilder(
      builder: (context, constraints) {
        final size = Size(
          constraints.maxWidth.isFinite ? constraints.maxWidth : 300,
          constraints.maxHeight.isFinite ? constraints.maxHeight : 60,
        );
        return ClipRRect(
          borderRadius: radius,
          child: BackdropFilter(
            filter: _filter(size, dark, alphaScale),
            child: Container(
              padding: widget.padding,
              decoration: BoxDecoration(
                borderRadius: radius,
                border: Border.all(
                  color: dark
                      ? Colors.white.withValues(alpha: 0.22)
                      : Colors.white.withValues(alpha: 0.75),
                  width: 0.9,
                ),
                // Fill + specular sheen in one gradient: bright top edge
                // fading to the tinted fill, slight darkening at the rim.
                gradient: LinearGradient(
                  begin: Alignment.topCenter,
                  end: Alignment.bottomCenter,
                  colors: [
                    Color.alphaBlend(
                      Colors.white.withValues(alpha: dark ? 0.14 : 0.35),
                      fill,
                    ),
                    fill,
                    Color.alphaBlend(
                      Colors.black.withValues(alpha: dark ? 0.16 : 0.05),
                      fill,
                    ),
                  ],
                  stops: const [0, 0.45, 1],
                ),
              ),
              child: widget.child,
            ),
          ),
        );
      },
    );

    content = DecoratedBox(
      decoration: BoxDecoration(
        borderRadius: radius,
        boxShadow: [
          BoxShadow(
            color: Colors.black.withValues(alpha: dark ? 0.45 : 0.14),
            blurRadius: 28,
            offset: const Offset(0, 10),
          ),
          BoxShadow(
            color: Colors.black.withValues(alpha: dark ? 0.25 : 0.06),
            blurRadius: 6,
            offset: const Offset(0, 2),
          ),
        ],
      ),
      child: content,
    );

    if (widget.interactive || widget.onTap != null) {
      content = GestureDetector(
        onTap: widget.onTap,
        onTapDown: (_) => setState(() => _press = 1),
        onTapUp: (_) => setState(() => _press = 0),
        onTapCancel: () => setState(() => _press = 0),
        child: AnimatedScale(
          scale: _press > 0 ? 0.985 : 1.0,
          duration: const Duration(milliseconds: 140),
          curve: Curves.easeOut,
          child: content,
        ),
      );
    }
    return content;
  }
}

/// Glass capsule button. [prominent] = the one primary action
/// (glassProminent, accent-tinted); otherwise clear/regular glass.
class GlassButton extends StatelessWidget {
  final String label;
  final IconData? icon;
  final VoidCallback? onTap;
  final bool prominent;
  final bool destructive;
  const GlassButton({
    super.key,
    required this.label,
    this.icon,
    this.onTap,
    this.prominent = false,
    this.destructive = false,
  });

  @override
  Widget build(BuildContext context) {
    final mac = context.mac;
    final enabled = onTap != null;
    final fg = prominent
        ? Colors.white
        : destructive
        ? Mac.red
        : mac.label;
    return Opacity(
      opacity: enabled ? 1 : 0.45,
      child: FocusableActionDetector(
        enabled: enabled,
        shortcuts: const {
          SingleActivator(LogicalKeyboardKey.enter): ActivateIntent(),
          SingleActivator(LogicalKeyboardKey.space): ActivateIntent(),
        },
        actions: {
          ActivateIntent: CallbackAction<ActivateIntent>(
            onInvoke: (_) {
              onTap?.call();
              return null;
            },
          ),
        },
        child: Semantics(
          button: true,
          enabled: enabled,
          label: label,
          child: LiquidGlass(
            radius: Radii.capsule,
            interactive: true,
            onTap: onTap,
            tint: prominent ? mac.accentC : null,
            tintAlpha: prominent ? 0.82 : null,
            variant: prominent ? GlassVariant.clear : GlassVariant.regular,
            padding: const EdgeInsets.symmetric(horizontal: 18, vertical: 10),
            child: Row(
              mainAxisSize: MainAxisSize.min,
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                if (icon != null) ...[
                  Icon(icon, size: 15, color: fg),
                  const SizedBox(width: 6),
                ],
                Flexible(
                  child: FittedBox(
                    fit: BoxFit.scaleDown,
                    child: Text(
                      label,
                      maxLines: 1,
                      style: TextStyle(
                        fontSize: 13.5,
                        fontWeight: FontWeight.w600,
                        color: fg,
                      ),
                    ),
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
