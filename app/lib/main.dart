import 'package:flutter/material.dart';

import 'src/glass.dart';
import 'src/home.dart';
import 'src/store.dart';
import 'src/theme.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  await GlassShader.ensureLoaded();
  final store = AppStore();
  await store.init();
  runApp(MultiPlatformPublisherApp(store: store));
}

class MultiPlatformPublisherApp extends StatelessWidget {
  final AppStore store;
  const MultiPlatformPublisherApp({super.key, required this.store});

  @override
  Widget build(BuildContext context) {
    return AnimatedBuilder(
      animation: store,
      builder: (context, _) {
        final reduced = View.of(context)
            .platformDispatcher
            .accessibilityFeatures
            .disableAnimations;
        return GlassSettings(
          transparency: store.glassTransparency,
          blurScale: store.effectiveGlassBlurScale,
          saturation: store.effectiveGlassSaturation,
          devTransparency: store.effectiveGlassDevTransparency,
          child: MaterialApp(
            title: store.s.t('appName'),
            debugShowCheckedModeBanner: false,
            theme: const Mac(false).themeData(),
            darkTheme: const Mac(true).themeData(),
            themeMode: store.themeMode,
            // Material surfaces/text crossfade on theme switch; the
            // custom Mac colors ride the veil in the builder below.
            themeAnimationDuration: reduced
                ? Duration.zero
                : Motion.scaled(Motion.slow),
            themeAnimationCurve: Motion.curveInOut,
            locale: Locale(store.localeCode.split('-').first),
            // One scroll feel on Windows and macOS: restrained
            // clamping physics (no rubber-band gimmick with a mouse
            // wheel), overlay scrollbar that fades when idle.
            scrollBehavior: const _MacScrollBehavior(),
            builder: (context, child) => _CrossfadeVeil(
              // Brightness is read from the resolved theme so a system
              // appearance change crossfades too, not just the setting.
              signal: '${Theme.of(context).brightness}|${store.localeCode}',
              child: child ?? const SizedBox.shrink(),
            ),
            home: HomePage(store: store),
          ),
        );
      },
    );
  }
}

/// Theme/language crossfade. Custom colors flip instantly with the new
/// theme/locale, so a veil in the new window color starts opaque and
/// fades out over [Motion.slow], reading as a crossfade of the whole
/// surface (dialogs included — the veil wraps the navigator).
/// Reduced motion skips the veil entirely.
class _CrossfadeVeil extends StatefulWidget {
  final String signal;
  final Widget child;
  const _CrossfadeVeil({required this.signal, required this.child});
  @override
  State<_CrossfadeVeil> createState() => _CrossfadeVeilState();
}

class _CrossfadeVeilState extends State<_CrossfadeVeil> {
  double _opacity = 0;
  bool _instant = true;

  @override
  void didUpdateWidget(_CrossfadeVeil old) {
    super.didUpdateWidget(old);
    if (old.signal == widget.signal) return;
    if (Motion.reduced(context)) return;
    // Snap in this frame, then fade out on the next so the new
    // colors are revealed gradually instead of popping. A theme
    // change veils fully; a language-only change is a partial fade.
    _instant = true;
    _opacity = old.signal.split('|').first != widget.signal.split('|').first
        ? 1
        : 0.55;
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!mounted) return;
      setState(() {
        _instant = false;
        _opacity = 0;
      });
    });
  }

  @override
  Widget build(BuildContext context) {
    return Stack(
      children: [
        widget.child,
        Positioned.fill(
          child: IgnorePointer(
            child: AnimatedOpacity(
              opacity: _opacity,
              duration: _instant ? Duration.zero : context.motion(Motion.slow),
              curve: Motion.curveInOut,
              child: ColoredBox(color: context.mac.windowBg),
            ),
          ),
        ),
      ],
    );
  }
}

/// Identical scrolling on Windows and macOS: clamping physics with
/// momentum from trackpad/wheel, no overscroll bounce, and an
/// overlay scrollbar (theme hides it at rest; it fades in while
/// scrolling or hovering the edge).
class _MacScrollBehavior extends MaterialScrollBehavior {
  const _MacScrollBehavior();

  @override
  ScrollPhysics getScrollPhysics(BuildContext context) =>
      const ClampingScrollPhysics();

  @override
  Widget buildScrollbar(
    BuildContext context,
    Widget child,
    ScrollableDetails details,
  ) {
    return Scrollbar(controller: details.controller, child: child);
  }
}
