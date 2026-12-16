import 'dart:async';
import 'dart:ui' as ui;

import 'package:flutter/cupertino.dart'
    show CupertinoLocalizations, DefaultCupertinoLocalizations;
import 'package:flutter/material.dart';

import 'src/glass.dart';
import 'src/home.dart';
import 'src/l10n.dart';
import 'src/store.dart';
import 'src/theme.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  await GlassShader.ensureLoaded();
  final store = AppStore();
  // Load lightweight settings before Frame 1 so theme/locale/onboarding are
  // right immediately; workspace scanning runs asynchronously after first paint
  // so Windows/Linux windows never stall hidden on large or network folders.
  await store.loadSettings();
  runApp(MultiPlatformPublisherApp(store: store));
  unawaited(store.loadInitialEpisodes());
}

Locale _toFlutterLocale(String code) {
  final parts = code.split('-');
  if (parts.length >= 2 && parts[1].length == 4) {
    return Locale.fromSubtags(languageCode: parts[0], scriptCode: parts[1]);
  }
  if (parts.length >= 2 && parts[1].isNotEmpty) {
    return Locale(parts[0], parts[1]);
  }
  return Locale(parts[0]);
}

final List<Locale> _supportedLocales = [
  for (final (code, _) in S.locales) _toFlutterLocale(code),
];

/// Material/Cupertino fallback delegates that accept every supported locale
/// without requiring the external `flutter_localizations` package. Keeping the
/// real resolved [Locale] (including `zh-Hant` script subtags) lets Skia /
/// Impeller select the right CJK glyph variants while ensuring Material/
/// Cupertino dialogs and text-field menus never assert or dereference null.
class _AnyLocaleMaterialLocalizationsDelegate
    extends LocalizationsDelegate<MaterialLocalizations> {
  const _AnyLocaleMaterialLocalizationsDelegate();
  @override
  bool isSupported(Locale locale) => true;
  @override
  Future<MaterialLocalizations> load(Locale locale) =>
      DefaultMaterialLocalizations.load(locale);
  @override
  bool shouldReload(_AnyLocaleMaterialLocalizationsDelegate old) => false;
}

class _AnyLocaleCupertinoLocalizationsDelegate
    extends LocalizationsDelegate<CupertinoLocalizations> {
  const _AnyLocaleCupertinoLocalizationsDelegate();
  @override
  bool isSupported(Locale locale) => true;
  @override
  Future<CupertinoLocalizations> load(Locale locale) =>
      DefaultCupertinoLocalizations.load(locale);
  @override
  bool shouldReload(_AnyLocaleCupertinoLocalizationsDelegate old) => false;
}

const List<LocalizationsDelegate<dynamic>> _localizationsDelegates = [
  _AnyLocaleMaterialLocalizationsDelegate(),
  _AnyLocaleCupertinoLocalizationsDelegate(),
  DefaultWidgetsLocalizations.delegate,
];

class MultiPlatformPublisherApp extends StatefulWidget {
  final AppStore store;
  const MultiPlatformPublisherApp({super.key, required this.store});

  @override
  State<MultiPlatformPublisherApp> createState() =>
      _MultiPlatformPublisherAppState();
}

class _MultiPlatformPublisherAppState extends State<MultiPlatformPublisherApp> {
  late final ThemeData _lightTheme = const Mac(false).themeData();
  late final ThemeData _darkTheme = const Mac(true).themeData();
  AppLifecycleListener? _lifecycle;

  @override
  void initState() {
    super.initState();
    _lifecycle = AppLifecycleListener(
      onExitRequested: () async {
        await widget.store.fs.disposeEngine();
        return ui.AppExitResponse.exit;
      },
    );
  }

  @override
  void dispose() {
    _lifecycle?.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final store = widget.store;
    return AnimatedBuilder(
      animation: store.appShellListenable,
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
            theme: _lightTheme,
            darkTheme: _darkTheme,
            themeMode: store.themeMode,
            // Material surfaces/text crossfade on theme switch; the
            // custom Mac colors ride the veil in the builder below.
            themeAnimationDuration: reduced
                ? Duration.zero
                : Motion.scaled(Motion.slow),
            themeAnimationCurve: Motion.curveInOut,
            locale: _toFlutterLocale(store.localeCode),
            supportedLocales: _supportedLocales,
            localizationsDelegates: _localizationsDelegates,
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

/// Theme/language crossfade. Uses a single controller fading from a gentle
/// translucent veil down to 0 so theme/locale transitions soften without an
/// opaque 1-frame flash. Reduced motion skips the veil entirely.
class _CrossfadeVeil extends StatefulWidget {
  final String signal;
  final Widget child;
  const _CrossfadeVeil({required this.signal, required this.child});
  @override
  State<_CrossfadeVeil> createState() => _CrossfadeVeilState();
}

class _CrossfadeVeilState extends State<_CrossfadeVeil>
    with SingleTickerProviderStateMixin {
  late final AnimationController _controller = AnimationController(
    vsync: this,
    duration: Motion.base,
  );
  double _peakOpacity = 0;

  @override
  void didUpdateWidget(_CrossfadeVeil old) {
    super.didUpdateWidget(old);
    if (old.signal == widget.signal) return;
    if (Motion.reduced(context)) {
      _controller.value = 0;
      return;
    }
    final brightnessChanged =
        old.signal.split('|').first != widget.signal.split('|').first;
    _peakOpacity = brightnessChanged ? 0.35 : 0.20;
    _controller.duration = context.motion(Motion.base);
    _controller.reverse(from: 1.0);
  }

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Stack(
      children: [
        widget.child,
        Positioned.fill(
          child: IgnorePointer(
            child: AnimatedBuilder(
              animation: _controller,
              builder: (context, _) {
                final alpha =
                    Motion.curveInOut.transform(_controller.value) *
                    _peakOpacity;
                if (alpha <= 0.001) return const SizedBox.shrink();
                return ColoredBox(
                  color: context.mac.windowBg.withValues(alpha: alpha),
                );
              },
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
