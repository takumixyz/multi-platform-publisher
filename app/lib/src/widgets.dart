import 'dart:async';

import 'package:flutter/cupertino.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_svg/flutter_svg.dart';

import 'models.dart';
import 'theme.dart';
import 'l10n.dart';

/// One-shot entrance: fade + slight slide, staggered by [index].
/// State is keyed by the caller, so selection rebuilds never replay it;
/// only a genuinely new element (new episode/platform/step) animates.
/// Reduced motion renders the child immediately at rest.
class FadeSlideIn extends StatefulWidget {
  final Widget child;
  final int index;
  final Offset offset;
  const FadeSlideIn({
    super.key,
    required this.child,
    this.index = 0,
    this.offset = const Offset(0, 10),
  });
  @override
  State<FadeSlideIn> createState() => _FadeSlideInState();
}

class _FadeSlideInState extends State<FadeSlideIn>
    with SingleTickerProviderStateMixin {
  late final AnimationController _c = AnimationController(
    vsync: this,
    duration: Motion.base,
  );
  Timer? _timer;
  bool _started = false;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    if (_started) return;
    _started = true;
    if (Motion.reduced(context)) {
      _c.value = 1;
      return;
    }
    _c.duration = Motion.scaled(Motion.base);
    final delay = Motion.delay(context, widget.index);
    if (delay == Duration.zero) {
      _c.forward();
    } else {
      _timer = Timer(delay, () {
        if (mounted) _c.forward();
      });
    }
  }

  @override
  void dispose() {
    _timer?.cancel();
    _c.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return AnimatedBuilder(
      animation: _c,
      builder: (context, child) {
        final t = Motion.curve.transform(_c.value);
        return Opacity(
          opacity: t,
          child: Transform.translate(
            offset: widget.offset * (1 - t),
            child: child,
          ),
        );
      },
      child: widget.child,
    );
  }
}

/// Crossfade + slight slide for keyed content swaps (detail panel,
/// middle column, onboarding step, titles). [expand] keeps full-size
/// children (list views) filling the panel during the swap.
class FadeSlideSwitcher extends StatelessWidget {
  final Widget child;
  final Offset begin;
  final bool expand;
  final Alignment alignment;
  const FadeSlideSwitcher({
    super.key,
    required this.child,
    this.begin = const Offset(0.02, 0),
    this.expand = false,
    this.alignment = Alignment.center,
  });
  @override
  Widget build(BuildContext context) {
    return AnimatedSwitcher(
      duration: context.motion(Motion.base),
      // Exit finishes sooner than enter (native sheet/content feel);
      // the outgoing child slides back along the same axis it came
      // from, so direction reads continuous and interruption simply
      // retargets from the current on-screen values.
      reverseDuration: context.motion(Motion.fast),
      switchInCurve: Motion.curve,
      switchOutCurve: Motion.curveExit,
      transitionBuilder: (child, animation) => FadeTransition(
        opacity: animation,
        child: SlideTransition(
          position: Tween<Offset>(
            begin: begin,
            end: Offset.zero,
          ).animate(animation),
          child: child,
        ),
      ),
      layoutBuilder: expand
          ? (current, previous) =>
                Stack(fit: StackFit.expand, children: [...previous, ?current])
          : (current, previous) =>
                Stack(alignment: alignment, children: [...previous, ?current]),
      child: child,
    );
  }
}

/// Hover / press / keyboard-focus wrapper for rows, cards and text
/// buttons: hover tint, press scale, visible focus ring, Enter/Space
/// activation, click cursor. Transform/opacity/border only.
class Pressable extends StatefulWidget {
  final Widget child;
  final VoidCallback? onTap;
  final BorderRadius borderRadius;
  final double pressScale;
  final bool hoverTint;
  final String? semanticLabel;

  /// Focus ring color; pass white on accent-filled selected rows.
  final Color? focusRingColor;
  const Pressable({
    super.key,
    required this.child,
    required this.onTap,
    this.borderRadius = const BorderRadius.all(Radius.circular(Radii.row)),
    this.pressScale = 1.0,
    this.hoverTint = true,
    this.semanticLabel,
    this.focusRingColor,
  });
  @override
  State<Pressable> createState() => _PressableState();
}

class _PressableState extends State<Pressable> {
  bool _hover = false;
  bool _focused = false;
  bool _press = false;

  @override
  Widget build(BuildContext context) {
    final mac = context.mac;
    final enabled = widget.onTap != null;
    Widget content = Stack(
      clipBehavior: Clip.none,
      children: [
        widget.child,
        if (widget.hoverTint)
          Positioned.fill(
            child: IgnorePointer(
              child: AnimatedOpacity(
                // Press highlight lands on pointer-down at press
                // speed; hover tint is the slower, quieter state.
                opacity: enabled && (_press || _hover) ? 1 : 0,
                duration: context.motion(_press ? Motion.press : Motion.fast),
                curve: Motion.curve,
                child: DecoratedBox(
                  decoration: BoxDecoration(
                    borderRadius: widget.borderRadius,
                    color: _press ? mac.pressFill : mac.hoverFill,
                  ),
                ),
              ),
            ),
          ),
        Positioned.fill(
          child: IgnorePointer(
            child: AnimatedContainer(
              duration: context.motion(Motion.press),
              curve: Motion.curve,
              decoration: BoxDecoration(
                borderRadius: widget.borderRadius,
                border: Border.all(
                  color: _focused
                      ? (widget.focusRingColor ??
                            mac.accentC.withValues(alpha: 0.55))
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
        onTapDown: enabled ? (_) => setState(() => _press = true) : null,
        onTapUp: enabled ? (_) => setState(() => _press = false) : null,
        onTapCancel: enabled ? () => setState(() => _press = false) : null,
        behavior: HitTestBehavior.opaque,
        child: AnimatedScale(
          scale: enabled && _press ? widget.pressScale : 1.0,
          duration: context.motion(Motion.press),
          curve: Motion.curve,
          child: content,
        ),
      ),
    );
    if (widget.semanticLabel != null) {
      content = Semantics(
        button: true,
        enabled: enabled,
        label: widget.semanticLabel,
        child: content,
      );
    }
    return content;
  }
}

/// Glass dialog route: fade + slight rise + settle scale on enter,
/// reversed on exit. Barrier fades with the route. Esc/Enter handling
/// lives in GlassSheet; [barrierDismissible] false also blocks Esc
/// there (first-run onboarding).
Future<T?> showGlassDialog<T>({
  required BuildContext context,
  required WidgetBuilder builder,
  bool barrierDismissible = true,
  Color? barrierColor,
}) {
  // PageRouteBuilder (not showGeneralDialog) so exit can run faster
  // than enter — native sheets dismiss quicker than they present.
  return Navigator.of(context).push<T>(
    PageRouteBuilder<T>(
      opaque: false,
      barrierDismissible: barrierDismissible,
      barrierLabel: MaterialLocalizations.of(context).modalBarrierDismissLabel,
      barrierColor: barrierColor ?? Colors.black.withValues(alpha: 0.28),
      transitionDuration: context.motion(Motion.sheet),
      reverseTransitionDuration: context.motion(Motion.sheetExit),
      pageBuilder: (context, animation, secondaryAnimation) => builder(context),
      transitionsBuilder: (context, animation, secondaryAnimation, child) {
        final enter = CurvedAnimation(
          parent: animation,
          curve: Motion.curve,
          reverseCurve: Motion.curveExit,
        );
        return FadeTransition(
          opacity: enter,
          child: SlideTransition(
            position: Tween<Offset>(
              begin: const Offset(0, 0.022),
              end: Offset.zero,
            ).animate(enter),
            child: ScaleTransition(
              scale: Tween<double>(begin: 0.982, end: 1).animate(enter),
              child: child,
            ),
          ),
        );
      },
    ),
  );
}

/// Determinate progress bar that tweens between values (fill results).
class AnimatedProgressBar extends StatelessWidget {
  final double value; // 0..1
  final Color? color;
  const AnimatedProgressBar({super.key, required this.value, this.color});
  @override
  Widget build(BuildContext context) {
    final mac = context.mac;
    final c = color ?? mac.accentC;
    return LayoutBuilder(
      builder: (context, constraints) {
        return Container(
          height: 4,
          decoration: BoxDecoration(
            color: mac.fillTertiary,
            borderRadius: Radii.capsuleR,
          ),
          alignment: Alignment.centerLeft,
          child: TweenAnimationBuilder<double>(
            tween: Tween(begin: 0, end: value.clamp(0.0, 1.0).toDouble()),
            duration: context.motion(Motion.slow),
            curve: Motion.curve,
            builder: (context, t, _) => Container(
              width: constraints.maxWidth * t,
              height: 4,
              decoration: BoxDecoration(color: c, borderRadius: Radii.capsuleR),
            ),
          ),
        );
      },
    );
  }
}

/// Adaptive platform-icon tile (audit §11): one rule for all 13.
/// Light: white tile, brand glyph (monochrome TikTok/X in black).
/// Dark: #2C2C2E tile, lightness-lifted brand glyph (monochrome in
/// white) so every glyph clears 3.5:1 on its tile — the old fixed
/// #23211E glyph on a dark tile was 1.09:1, i.e. invisible.
/// On accent selection there is no tile at all: a white glyph sits
/// directly on the accent, like a sidebar symbol on selection.
/// Dimmed splits alpha: glyph 0.45, tile 0.6 (never whole-tile).
/// Douyin keeps its dark stage with cyan/red offsets in both themes.
class PlatformAvatar extends StatelessWidget {
  final PlatformDef platform;
  final double size;
  final bool dimmed;
  final bool onAccent;
  const PlatformAvatar(
    this.platform, {
    super.key,
    this.size = 28,
    this.dimmed = false,
    this.onAccent = false,
  });

  /// (tile, glyph) for [id] in one appearance. [tile] is null on
  /// accent selection (no tile). Exposed for the contrast test.
  static (Color?, Color) tileAndGlyph(
    String id, {
    required bool dark,
    required bool onAccent,
  }) {
    if (onAccent) return (null, Colors.white);
    if (id == 'douyin') return (const Color(0xFF17181C), Colors.white);
    final glyph = dark ? _glyphDark[id]! : _glyphLight[id]!;
    return (dark ? const Color(0xFF2C2C2E) : Colors.white, glyph);
  }

  // Authentic SVG brand fills; shipinhao/bilibili/kuaishou are
  // darkened a step so they also clear 3.5:1 on the white tile.
  static const _glyphLight = <String, Color>{
    'douyin': Colors.white,
    'xiaohongshu': Color(0xFFFF2442),
    'shipinhao': Color(0xFF059669),
    'bilibili': Color(0xFF0090C0),
    'kuaishou': Color(0xFFE63E00),
    'weibo': Color(0xFFE6162D),
    'zhihu': Color(0xFF0084FF),
    'xigua': Color(0xFFFE0944),
    'youtube': Color(0xFFFF0000),
    'tiktok': Colors.black,
    'x': Colors.black,
    'instagram': Color(0xFFFF0069),
    'facebook': Color(0xFF0866FF),
  };

  // Same hues, lightness lifted to >= 3.5:1 on #2C2C2E.
  static const _glyphDark = <String, Color>{
    'douyin': Colors.white,
    'xiaohongshu': Color(0xFFFF4D5E),
    'shipinhao': Color(0xFF07C160),
    'bilibili': Color(0xFF00A1D6),
    'kuaishou': Color(0xFFFF6A2B),
    'weibo': Color(0xFFFF453A),
    'zhihu': Color(0xFF0A84FF),
    'xigua': Color(0xFFFF375F),
    'youtube': Color(0xFFFF3B30),
    'tiktok': Colors.white,
    'x': Colors.white,
    'instagram': Color(0xFFFF375F),
    'facebook': Color(0xFF2D88FF),
  };

  @override
  Widget build(BuildContext context) {
    final mac = context.mac;
    final id = platform.id;
    final asset = 'assets/icons/$id.svg';
    final glyphSize = size * 0.58;
    final (tile, glyphColor) = tileAndGlyph(
      id,
      dark: mac.dark,
      onAccent: onAccent,
    );
    Widget icon(Color tint) => SvgPicture.asset(
      asset,
      width: glyphSize,
      height: glyphSize,
      colorFilter: ColorFilter.mode(
        dimmed ? tint.withValues(alpha: 0.45) : tint,
        BlendMode.srcIn,
      ),
    );
    final Widget child;
    if (id == 'douyin' && !onAccent) {
      child = Stack(
        alignment: Alignment.center,
        children: [
          Transform.translate(
            offset: const Offset(-1, 1),
            child: icon(const Color(0xFF25C7D9)),
          ),
          Transform.translate(
            offset: const Offset(1, -1),
            child: icon(const Color(0xFFFE2C55)),
          ),
          icon(Colors.white),
        ],
      );
    } else {
      child = icon(glyphColor);
    }
    return AnimatedContainer(
      duration: context.motion(Motion.base),
      curve: Motion.curve,
      width: size,
      height: size,
      decoration: BoxDecoration(
        color: tile == null
            ? Colors.transparent
            : dimmed
            ? tile.withValues(alpha: 0.6)
            : tile,
        borderRadius: BorderRadius.circular(Radii.icon(size)),
        border: tile == null
            ? null
            : Border.all(
                color: mac.dark
                    ? Colors.white.withValues(alpha: 0.12)
                    : Colors.black.withValues(alpha: 0.08),
                width: Radii.hairline,
              ),
      ),
      alignment: Alignment.center,
      child: child,
    );
  }
}

/// Workbench logo (assets/logo.svg): liquid-glass stacked cards, play mark.
class WorkbenchLogo extends StatelessWidget {
  final double size;
  const WorkbenchLogo({super.key, this.size = 32});
  @override
  Widget build(BuildContext context) {
    return ClipRRect(
      borderRadius: BorderRadius.circular(Radii.icon(size)),
      child: SizedBox(
        width: size,
        height: size,
        child: SvgPicture.asset('assets/logo.svg', fit: BoxFit.cover),
      ),
    );
  }
}

/// macOS switch, 38×22 with an 18 pt flat thumb (audit §6).
/// Thumb slides and stretches under press; Enter/Space toggles when
/// focused, with a visible focus ring.
class MacSwitch extends StatefulWidget {
  final bool value;
  final ValueChanged<bool>? onChanged;
  const MacSwitch({super.key, required this.value, this.onChanged});
  @override
  State<MacSwitch> createState() => _MacSwitchState();
}

class _MacSwitchState extends State<MacSwitch> {
  bool _hover = false;
  bool _focused = false;
  bool _press = false;

  @override
  Widget build(BuildContext context) {
    final mac = context.mac;
    final enabled = widget.onChanged != null;
    void toggle() => widget.onChanged?.call(!widget.value);
    return FocusableActionDetector(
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
            toggle();
            return null;
          },
        ),
      },
      child: Semantics(
        toggled: widget.value,
        enabled: enabled,
        child: GestureDetector(
          onTap: enabled ? toggle : null,
          onTapDown: enabled ? (_) => setState(() => _press = true) : null,
          onTapUp: enabled ? (_) => setState(() => _press = false) : null,
          onTapCancel: enabled ? () => setState(() => _press = false) : null,
          child: AnimatedContainer(
            duration: context.motion(Motion.base),
            curve: Motion.curve,
            width: 38,
            height: 22,
            decoration: BoxDecoration(
              borderRadius: Radii.capsuleR,
              color: widget.value ? mac.greenC : mac.fillTertiary,
              border: Border.all(
                color: _focused
                    ? mac.accentC.withValues(alpha: 0.55)
                    : Colors.transparent,
                width: 2,
              ),
            ),
            child: AnimatedAlign(
              duration: context.motion(Motion.base),
              curve: Motion.curveInOut,
              alignment: widget.value
                  ? Alignment.centerRight
                  : Alignment.centerLeft,
              child: AnimatedContainer(
                duration: context.motion(Motion.fast),
                curve: Motion.curve,
                // Press widens the thumb; it never scales the switch.
                width: _press ? 22 : 18,
                height: 18,
                margin: const EdgeInsets.symmetric(horizontal: 2),
                decoration: BoxDecoration(
                  borderRadius: Radii.capsuleR,
                  color: Colors.white,
                  boxShadow: [
                    BoxShadow(
                      color: Colors.black.withValues(alpha: 0.22),
                      blurRadius: 4,
                      offset: const Offset(0, 1.5),
                    ),
                  ],
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}

/// Mac checkbox: 16×16 rounded square (audit §6). Check pops in with a slight
/// overshoot; hover/press scale; Enter/Space toggles when focused.
class MacCheck extends StatefulWidget {
  final bool value;
  final VoidCallback? onTap;
  const MacCheck({super.key, required this.value, this.onTap});
  @override
  State<MacCheck> createState() => _MacCheckState();
}

class _MacCheckState extends State<MacCheck> {
  bool _hover = false;
  bool _focused = false;
  bool _press = false;

  @override
  Widget build(BuildContext context) {
    final mac = context.mac;
    final enabled = widget.onTap != null;
    return FocusableActionDetector(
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
      child: Semantics(
        checked: widget.value,
        enabled: enabled,
        child: GestureDetector(
          onTap: widget.onTap,
          onTapDown: enabled ? (_) => setState(() => _press = true) : null,
          onTapUp: enabled ? (_) => setState(() => _press = false) : null,
          onTapCancel: enabled ? () => setState(() => _press = false) : null,
          behavior: HitTestBehavior.opaque,
          child: Padding(
            padding: const EdgeInsets.all(6), // 28 pt hit area
            child: AnimatedContainer(
              duration: context.motion(Motion.base),
              curve: Motion.curve,
              width: 16,
              height: 16,
              decoration: BoxDecoration(
                borderRadius: BorderRadius.circular(Radii.icon(16)),
                color: widget.value
                    ? mac.accentC
                    : _press
                    ? mac.fillSecondary
                    : mac.fieldBg,
                border: Border.all(
                  color: _focused
                      ? mac.accentC.withValues(alpha: 0.55)
                      : widget.value
                      ? mac.accentC
                      : mac.label.withValues(alpha: 0.25),
                  width: _focused ? 2 : 1,
                ),
              ),
              child: AnimatedSwitcher(
                duration: context.motion(Motion.base),
                switchInCurve: Motion.curvePop,
                switchOutCurve: Motion.curveExit,
                transitionBuilder: (child, animation) => ScaleTransition(
                  scale: animation,
                  child: FadeTransition(opacity: animation, child: child),
                ),
                child: widget.value
                    ? const Icon(
                        CupertinoIcons.check_mark,
                        key: ValueKey('on'),
                        size: 11,
                        color: Colors.white,
                      )
                    : const SizedBox(
                        key: ValueKey('off'),
                        width: 11,
                        height: 11,
                      ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}

/// Segmented control: fill track, never glass (it sits inside the
/// glass action bar). The selection thumb slides
/// between equal-width segments; segments are focusable (Enter/Space
/// selects, Left/Right moves the selection).
class MacSegmented extends StatelessWidget {
  final List<String> labels;
  final int index;
  final ValueChanged<int> onChanged;
  const MacSegmented({
    super.key,
    required this.labels,
    required this.index,
    required this.onChanged,
  });
  @override
  Widget build(BuildContext context) {
    final mac = context.mac;
    final n = labels.length;
    return Container(
      constraints: const BoxConstraints(minHeight: 28),
      padding: const EdgeInsets.all(2),
      decoration: BoxDecoration(
        color: mac.label.withValues(alpha: mac.dark ? 0.10 : 0.06),
        borderRadius: Radii.capsuleR,
      ),
      child: IntrinsicWidth(
        child: Stack(
          children: [
            Positioned.fill(
              child: AnimatedAlign(
                duration: context.motion(Motion.base),
                curve: Motion.curveInOut,
                alignment: Alignment(n <= 1 ? 0 : -1 + 2 * index / (n - 1), 0),
                child: FractionallySizedBox(
                  widthFactor: 1 / n,
                  heightFactor: 1,
                  child: DecoratedBox(
                    decoration: BoxDecoration(
                      borderRadius: Radii.capsuleR,
                      color: mac.dark ? const Color(0xFF48484A) : Colors.white,
                      boxShadow: [
                        BoxShadow(
                          color: Colors.black.withValues(alpha: 0.12),
                          blurRadius: 4,
                          offset: const Offset(0, 1),
                        ),
                      ],
                    ),
                  ),
                ),
              ),
            ),
            Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                for (var i = 0; i < n; i++)
                  Expanded(
                    child: _Segment(
                      label: labels[i],
                      selected: i == index,
                      onTap: () => onChanged(i),
                      onArrow: (delta) {
                        final next = (index + delta).clamp(0, n - 1).toInt();
                        if (next != index) onChanged(next);
                      },
                    ),
                  ),
              ],
            ),
          ],
        ),
      ),
    );
  }
}

class _Segment extends StatefulWidget {
  final String label;
  final bool selected;
  final VoidCallback onTap;
  final ValueChanged<int> onArrow;
  const _Segment({
    required this.label,
    required this.selected,
    required this.onTap,
    required this.onArrow,
  });
  @override
  State<_Segment> createState() => _SegmentState();
}

class _SegmentState extends State<_Segment> {
  bool _hover = false;
  bool _focused = false;
  bool _press = false;

  @override
  Widget build(BuildContext context) {
    final mac = context.mac;
    return FocusableActionDetector(
      mouseCursor: SystemMouseCursors.click,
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
        SingleActivator(LogicalKeyboardKey.arrowLeft): _ArrowIntent(-1),
        SingleActivator(LogicalKeyboardKey.arrowRight): _ArrowIntent(1),
      },
      actions: {
        ActivateIntent: CallbackAction<ActivateIntent>(
          onInvoke: (_) {
            widget.onTap();
            return null;
          },
        ),
        _ArrowIntent: CallbackAction<_ArrowIntent>(
          onInvoke: (intent) {
            widget.onArrow(intent.delta);
            return null;
          },
        ),
      },
      child: Semantics(
        button: true,
        selected: widget.selected,
        label: widget.label,
        child: GestureDetector(
          onTap: widget.onTap,
          onTapDown: (_) => setState(() => _press = true),
          onTapUp: (_) => setState(() => _press = false),
          onTapCancel: () => setState(() => _press = false),
          behavior: HitTestBehavior.opaque,
          child: AnimatedContainer(
            duration: context.motion(Motion.fast),
            curve: Motion.curve,
            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 3),
            decoration: BoxDecoration(
              borderRadius: Radii.capsuleR,
              color: _press
                  ? mac.label.withValues(alpha: 0.10)
                  : _hover && !widget.selected
                  ? mac.label.withValues(alpha: 0.06)
                  : Colors.transparent,
              border: Border.all(
                color: _focused
                    ? mac.accentC.withValues(alpha: 0.55)
                    : Colors.transparent,
                width: 2,
              ),
            ),
            child: AnimatedDefaultTextStyle(
              duration: context.motion(Motion.base),
              curve: Motion.curve,
              style: TextStyle(
                fontSize: 13,
                fontWeight: widget.selected ? FontWeight.w600 : FontWeight.w400,
                color: mac.label,
              ),
              child: Text(
                widget.label,
                textAlign: TextAlign.center,
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
              ),
            ),
          ),
        ),
      ),
    );
  }
}

class _ArrowIntent extends Intent {
  final int delta;
  const _ArrowIntent(this.delta);
}

/// Corner radius for a full-bleed pressable row inside a
/// [GroupedSection]: the first/last row follows the section's card
/// corners (concentric, flush), middle rows stay square so hover and
/// focus fills meet the hairline separators cleanly. A lone row
/// takes the full card radius. [flat] sections use the inset radius.
BorderRadius groupedRowRadius(int index, int count, {bool flat = false}) {
  final r = Radius.circular(flat ? Radii.inset : Radii.card);
  if (count <= 1) return BorderRadius.all(r);
  if (index == 0) return BorderRadius.vertical(top: r);
  if (index == count - 1) return BorderRadius.vertical(bottom: r);
  return BorderRadius.zero;
}

/// Inset grouped section (content layer: standard material, solid).
class GroupedSection extends StatelessWidget {
  final String? header;
  final List<Widget> children;

  /// Flat inset style for sections inside a floating card: subtle fill,
  /// no border, smaller radius — must not read as a nested card.
  final bool flat;
  const GroupedSection({
    super.key,
    this.header,
    required this.children,
    this.flat = false,
  });
  @override
  Widget build(BuildContext context) {
    final mac = context.mac;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        if (header != null)
          Padding(
            padding: const EdgeInsets.fromLTRB(4, 20, 4, 6),
            child: Text(header!, style: mac.sectionHeader),
          ),
        AnimatedContainer(
          duration: context.motion(Motion.slow),
          curve: Motion.curve,
          decoration: BoxDecoration(
            color: flat ? mac.insetBg : mac.groupBg,
            borderRadius: flat ? Radii.insetR : Radii.cardR,
            border: flat
                ? null
                : Border.all(color: mac.separator, width: Radii.hairline),
          ),
          child: ClipRRect(
            borderRadius: flat ? Radii.insetR : Radii.cardR,
            child: Column(
              children: [
                for (var i = 0; i < children.length; i++) ...[
                  if (i > 0)
                    Divider(
                      height: Radii.hairline,
                      thickness: Radii.hairline,
                      indent: 16,
                      color: mac.separator,
                    ),
                  children[i],
                ],
              ],
            ),
          ),
        ),
      ],
    );
  }
}

class MacTextField extends StatefulWidget {
  final TextEditingController controller;
  final String placeholder;
  final int maxLines;
  final ValueChanged<String>? onChanged;
  final ValueChanged<String>? onSubmitted;
  const MacTextField({
    super.key,
    required this.controller,
    this.placeholder = '',
    this.maxLines = 1,
    this.onChanged,
    this.onSubmitted,
  });
  @override
  State<MacTextField> createState() => _MacTextFieldState();
}

class _MacTextFieldState extends State<MacTextField> {
  final _focus = FocusNode();
  bool _focused = false;
  bool _hover = false;

  @override
  void initState() {
    super.initState();
    _focus.addListener(() {
      if (mounted && _focused != _focus.hasFocus) {
        setState(() => _focused = _focus.hasFocus);
      }
    });
  }

  @override
  void dispose() {
    _focus.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final mac = context.mac;
    // Focus ring (2 pt accent at 0.55, outside the border, no glow)
    // animates around the field; nothing shifts layout.
    return MouseRegion(
      onEnter: (_) => setState(() => _hover = true),
      onExit: (_) => setState(() => _hover = false),
      child: AnimatedContainer(
        duration: context.motion(Motion.base),
        curve: Motion.curve,
        decoration: BoxDecoration(
          color: mac.fieldBg,
          borderRadius: Radii.fieldR,
          border: Border.all(
            color: _focused
                ? mac.accentC
                : _hover
                ? Color.lerp(mac.fieldBorder, mac.accentC, 0.35)!
                : mac.fieldBorder,
            width: 1.0, // constant: focus shows via color + glow, no shift
          ),
          boxShadow: _focused
              ? [
                  BoxShadow(
                    color: mac.accentC.withValues(alpha: 0.55),
                    blurRadius: 0,
                    spreadRadius: 2,
                  ),
                ]
              : null,
        ),
        child: TextField(
          controller: widget.controller,
          focusNode: _focus,
          maxLines: widget.maxLines,
          minLines: widget.maxLines > 1 ? 3 : 1,
          onChanged: widget.onChanged,
          onSubmitted: widget.onSubmitted,
          style: mac.body,
          cursorColor: mac.accentC,
          decoration: InputDecoration(
            hintText: widget.placeholder,
            hintStyle: TextStyle(fontSize: 13, color: mac.placeholder),
            isDense: true,
            contentPadding: const EdgeInsets.symmetric(
              horizontal: 8,
              vertical: 7,
            ),
            border: InputBorder.none,
            enabledBorder: InputBorder.none,
            focusedBorder: InputBorder.none,
          ),
        ),
      ),
    );
  }
}

/// Popup-button style select (gray capsule + chevron), menu is glass.
/// Hover/press feedback on the button, chevron flips while open, the
/// selected value crossfades when it changes.
class MacPopup extends StatefulWidget {
  final String value;
  final List<(String, String)> options;
  final ValueChanged<String> onChanged;
  final String Function(String labelKey) labelOf;
  const MacPopup({
    super.key,
    required this.value,
    required this.options,
    required this.onChanged,
    required this.labelOf,
  });
  @override
  State<MacPopup> createState() => _MacPopupState();
}

class _MacPopupState extends State<MacPopup> {
  bool _hover = false;
  bool _open = false;
  bool _press = false;

  @override
  Widget build(BuildContext context) {
    final mac = context.mac;
    final label = widget.labelOf(
      widget.options
          .firstWhere(
            (o) => o.$1 == widget.value,
            orElse: () => (widget.value, widget.value),
          )
          .$2,
    );
    return PopupMenuButton<String>(
      initialValue: widget.value,
      onOpened: () => setState(() => _open = true),
      onCanceled: () => setState(() => _open = false),
      onSelected: (v) {
        setState(() => _open = false);
        widget.onChanged(v);
      },
      color: mac.dark
          ? const Color(0xFF2C2C2E).withValues(alpha: 0.92)
          : Colors.white.withValues(alpha: 0.92),
      elevation: 8,
      shadowColor: Colors.black.withValues(alpha: 0.22),
      shape: RoundedRectangleBorder(borderRadius: Radii.menuR),
      itemBuilder: (_) => [
        for (final o in widget.options)
          PopupMenuItem(
            value: o.$1,
            height: 26,
            child: Row(
              children: [
                SizedBox(
                  width: 20,
                  child: o.$1 == widget.value
                      ? Icon(
                          CupertinoIcons.check_mark,
                          size: 14,
                          color: mac.accentC,
                        )
                      : null,
                ),
                Flexible(
                  child: Text(
                    widget.labelOf(o.$2),
                    style: mac.body,
                    overflow: TextOverflow.ellipsis,
                  ),
                ),
              ],
            ),
          ),
      ],
      child: MouseRegion(
        cursor: SystemMouseCursors.click,
        onEnter: (_) => setState(() => _hover = true),
        onExit: (_) => setState(() {
          _hover = false;
          _press = false;
        }),
        child: Listener(
          onPointerDown: (_) => setState(() => _press = true),
          onPointerUp: (_) => setState(() => _press = false),
          child: AnimatedContainer(
            duration: context.motion(Motion.fast),
            curve: Motion.curve,
            padding: const EdgeInsets.fromLTRB(10, 5, 6, 5),
            decoration: BoxDecoration(
              color: _press || _open
                  ? mac.label.withValues(alpha: mac.dark ? 0.20 : 0.14)
                  : _hover
                  ? mac.label.withValues(alpha: mac.dark ? 0.17 : 0.11)
                  : mac.controlFill,
              borderRadius: Radii.fieldR,
              border: Border.all(
                color: _open
                    ? mac.accentC.withValues(alpha: 0.55)
                    : Colors.transparent,
                width: 2,
              ),
            ),
            child: LayoutBuilder(
              builder: (context, constraints) {
                final switcher = AnimatedSwitcher(
                  duration: context.motion(Motion.base),
                  switchInCurve: Motion.curve,
                  switchOutCurve: Motion.curveExit,
                  transitionBuilder: (child, animation) => FadeTransition(
                    opacity: animation,
                    child: SlideTransition(
                      position: Tween<Offset>(
                        begin: const Offset(0, 0.25),
                        end: Offset.zero,
                      ).animate(animation),
                      child: child,
                    ),
                  ),
                  child: Text(
                    label,
                    key: ValueKey(label),
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: TextStyle(fontSize: 13, color: mac.label),
                  ),
                );
                return Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    if (constraints.maxWidth.isFinite)
                      Flexible(child: switcher)
                    else
                      switcher,
                    const SizedBox(width: 5),
                    AnimatedRotation(
                      turns: _open ? 0.5 : 0,
                      duration: context.motion(Motion.base),
                      curve: Motion.curveInOut,
                      child: Icon(
                        CupertinoIcons.chevron_up_chevron_down,
                        size: 11,
                        color: mac.secondary,
                      ),
                    ),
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

/// Token chips editor (Mail-token style).
class ChipsEditor extends StatefulWidget {
  final List<String> values;
  final int maxItems;
  final ValueChanged<List<String>> onChanged;
  final S s;
  const ChipsEditor({
    super.key,
    required this.values,
    this.maxItems = 0,
    required this.onChanged,
    this.s = const S('en'),
  });
  @override
  State<ChipsEditor> createState() => _ChipsEditorState();
}

class _ChipsEditorState extends State<ChipsEditor> {
  final _controller = TextEditingController();
  final _focus = FocusNode();
  bool _focused = false;

  @override
  void initState() {
    super.initState();
    _focus.addListener(() {
      if (mounted && _focused != _focus.hasFocus) {
        setState(() => _focused = _focus.hasFocus);
      }
    });
  }

  void _add(String raw) {
    final t = raw.trim().replaceAll(RegExp(r'^[#@]+'), '').trim();
    if (t.isEmpty) return;
    if (widget.maxItems > 0 && widget.values.length >= widget.maxItems) {
      showToast(
        context,
        widget.s.t('maxItems', {'n': widget.maxItems}),
        error: true,
      );
      return;
    }
    if (!widget.values.contains(t)) {
      widget.onChanged([...widget.values, t]);
    }
    _controller.clear();
  }

  @override
  void dispose() {
    _controller.dispose();
    _focus.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final mac = context.mac;
    return GestureDetector(
      onTap: () => _focus.requestFocus(),
      child: AnimatedContainer(
        duration: context.motion(Motion.base),
        curve: Motion.curve,
        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
        decoration: BoxDecoration(
          color: mac.fieldBg,
          borderRadius: Radii.fieldR,
          border: Border.all(
            color: _focused ? mac.accentC : mac.fieldBorder,
            width: 1.0,
          ),
          boxShadow: _focused
              ? [
                  BoxShadow(
                    color: mac.accentC.withValues(alpha: 0.55),
                    blurRadius: 0,
                    spreadRadius: 2,
                  ),
                ]
              : null,
        ),
        // Height eases as chips wrap/unwrapping rows come and go.
        child: AnimatedSize(
          duration: context.motion(Motion.base),
          curve: Motion.curveInOut,
          alignment: Alignment.topLeft,
          child: Wrap(
            spacing: 7,
            runSpacing: 7,
            crossAxisAlignment: WrapCrossAlignment.center,
            children: [
              for (final v in widget.values)
                FadeSlideIn(
                  key: ValueKey(v),
                  offset: const Offset(0, 6),
                  child: _Chip(
                    label: v,
                    onRemove: () => widget.onChanged(
                      widget.values.where((e) => e != v).toList(),
                    ),
                  ),
                ),
              SizedBox(
                width: 130,
                child: TextField(
                  controller: _controller,
                  focusNode: _focus,
                  style: mac.body,
                  cursorColor: mac.accentC,
                  decoration: InputDecoration(
                    hintText: widget.s.t('add'),
                    hintStyle: TextStyle(fontSize: 13, color: mac.placeholder),
                    border: InputBorder.none,
                    isDense: true,
                    contentPadding: EdgeInsets.zero,
                  ),
                  onSubmitted: _add,
                  onChanged: (s) {
                    final composing = _controller.value.composing;
                    if (composing.isValid && !composing.isCollapsed) return;
                    if (s.endsWith(' ') || s.endsWith(',')) _add(s);
                  },
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _Chip extends StatefulWidget {
  final String label;
  final VoidCallback onRemove;
  const _Chip({required this.label, required this.onRemove});
  @override
  State<_Chip> createState() => _ChipState();
}

class _ChipState extends State<_Chip> {
  bool _hover = false;
  bool _press = false;

  @override
  Widget build(BuildContext context) {
    final mac = context.mac;
    final fg = mac.label;
    return MouseRegion(
      onEnter: (_) => setState(() => _hover = true),
      onExit: (_) => setState(() {
        _hover = false;
        _press = false;
      }),
      child: AnimatedContainer(
        duration: context.motion(Motion.fast),
        curve: Motion.curve,
        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
        decoration: BoxDecoration(
          color: mac.accentC.withValues(
            alpha:
                (mac.dark ? 0.28 : 0.14) +
                (_press
                    ? 0.10
                    : _hover
                    ? 0.06
                    : 0),
          ),
          borderRadius: Radii.capsuleR,
        ),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            Text(
              widget.label,
              style: TextStyle(
                fontSize: 12,
                fontWeight: FontWeight.w400,
                color: fg,
              ),
            ),
            const SizedBox(width: 5),
            GestureDetector(
              onTap: widget.onRemove,
              onTapDown: (_) => setState(() => _press = true),
              onTapUp: (_) => setState(() => _press = false),
              onTapCancel: () => setState(() => _press = false),
              behavior: HitTestBehavior.opaque,
              child: AnimatedRotation(
                turns: _hover ? 0.25 : 0,
                duration: context.motion(Motion.base),
                curve: Motion.curveInOut,
                child: Icon(CupertinoIcons.xmark, size: 11, color: fg),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

/// Glass toast: rises + fades in, eases back out (tap dismisses
/// early). A new toast replaces the current one instead of stacking
/// on the same spot. Reduced motion: near-instant in/out.
void showToast(
  BuildContext context,
  String message, {
  bool error = false,
  bool success = false,
}) {
  final overlay = Overlay.of(context);
  _ToastState.dismissCurrent();
  final key = GlobalKey<_ToastState>();
  late OverlayEntry entry;
  var removed = false;
  void remove() {
    if (removed) return;
    removed = true;
    entry.remove();
  }

  entry = OverlayEntry(
    builder: (context) => Positioned(
      right: 12,
      bottom: 12,
      child: _Toast(
        key: key,
        message: message,
        error: error,
        success: success,
        onGone: remove,
      ),
    ),
  );
  overlay.insert(entry);
}

class _Toast extends StatefulWidget {
  final String message;
  final bool error;
  final bool success;
  final VoidCallback onGone;
  const _Toast({
    super.key,
    required this.message,
    required this.error,
    required this.success,
    required this.onGone,
  });
  @override
  State<_Toast> createState() => _ToastState();
}

class _ToastState extends State<_Toast> with SingleTickerProviderStateMixin {
  static _ToastState? _current;
  late final AnimationController _c = AnimationController(
    vsync: this,
    duration: Motion.scaled(Motion.base),
    reverseDuration: Motion.scaled(Motion.fast),
  );
  Timer? _timer;
  bool _leaving = false;

  static void dismissCurrent() => _current?._leave();

  @override
  void initState() {
    super.initState();
    _current = this;
  }

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    if (_c.status == AnimationStatus.dismissed && !_leaving) {
      if (Motion.reduced(context)) {
        _c.value = 1;
      } else {
        _c.forward();
      }
      _timer ??= Timer(const Duration(milliseconds: 2800), _leave);
    }
  }

  Future<void> _leave() async {
    if (_leaving) return;
    _leaving = true;
    _timer?.cancel();
    if (identical(_current, this)) _current = null;
    if (mounted && !Motion.reduced(context)) {
      await _c.reverse();
    }
    widget.onGone();
  }

  @override
  void dispose() {
    _timer?.cancel();
    if (identical(_current, this)) _current = null;
    _c.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final mac = context.mac;
    return AnimatedBuilder(
      animation: _c,
      builder: (context, child) {
        final t = Motion.curve.transform(_c.value);
        return Opacity(
          opacity: t,
          child: Transform.translate(
            offset: Offset(0, 10 * (1 - t)),
            child: Transform.scale(scale: 0.975 + 0.025 * t, child: child),
          ),
        );
      },
      child: GestureDetector(
        onTap: _leave,
        // Avoid wrapping BackdropFilter inside an animating Opacity layer;
        // use an elevated high-opacity translucent capsule instead.
        child: Container(
          padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
          decoration: BoxDecoration(
            borderRadius: Radii.capsuleR,
            color: (mac.dark ? const Color(0xFF2C2C2E) : Colors.white)
                .withValues(alpha: 0.94),
            border: Border.all(
              color: Colors.white.withValues(alpha: mac.dark ? 0.16 : 0.55),
              width: Radii.hairline,
            ),
            boxShadow: [
              BoxShadow(
                color: Colors.black.withValues(alpha: mac.dark ? 0.42 : 0.18),
                blurRadius: 24,
                offset: const Offset(0, 8),
              ),
            ],
          ),
          child: Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              Icon(
                widget.error
                    ? CupertinoIcons.exclamationmark_circle_fill
                    : CupertinoIcons.check_mark_circled_solid,
                size: 17,
                color: widget.error
                    ? mac.redC
                    : widget.success
                    ? mac.greenC
                    : mac.accentC,
              ),
              const SizedBox(width: 9),
              ConstrainedBox(
                constraints: const BoxConstraints(maxWidth: 420),
                child: Text(
                  widget.message,
                  style: TextStyle(
                    fontSize: 13,
                    fontWeight: FontWeight.w400,
                    color: mac.label,
                  ),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

Future<void> copyText(
  BuildContext context,
  String text,
  String what, [
  S s = const S('en'),
]) async {
  if (text.trim().isEmpty) {
    showToast(context, s.t('nothingToCopy'), error: true);
    return;
  }
  await Clipboard.setData(ClipboardData(text: text));
  if (context.mounted)
    showToast(context, s.t('copied', {'what': what}), success: true);
}
