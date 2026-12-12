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
  runApp(OneFishApp(store: store));
}

class OneFishApp extends StatelessWidget {
  final AppStore store;
  const OneFishApp({super.key, required this.store});

  @override
  Widget build(BuildContext context) {
    return AnimatedBuilder(
      animation: store,
      builder: (context, _) {
        return GlassSettings(
          transparency: store.glassTransparency,
          child: MaterialApp(
            title: store.s.t('appName'),
            debugShowCheckedModeBanner: false,
            theme: const Mac(false).themeData(),
            darkTheme: const Mac(true).themeData(),
            themeMode: store.themeMode,
            locale: Locale(store.localeCode.split('-').first),
            home: HomePage(store: store),
          ),
        );
      },
    );
  }
}
