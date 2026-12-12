import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:multi_platform_publisher/src/sheets.dart';
import 'package:multi_platform_publisher/src/theme.dart';
import 'package:multi_platform_publisher/src/widgets.dart';

Widget _app(Widget child, {bool reduced = false}) {
  return MaterialApp(
    theme: const Mac(false).themeData(),
    home: MediaQuery(
      data: MediaQueryData(disableAnimations: reduced),
      child: Scaffold(body: Center(child: child)),
    ),
  );
}

void main() {
  testWidgets('Motion durations collapse under reduced motion', (tester) async {
    late Duration normal;
    late Duration reduced;
    await tester.pumpWidget(
      _app(
        Builder(
          builder: (context) {
            normal = context.motion(Motion.base);
            return const SizedBox();
          },
        ),
      ),
    );
    await tester.pumpWidget(
      _app(
        Builder(
          builder: (context) {
            reduced = context.motion(Motion.base);
            return const SizedBox();
          },
        ),
        reduced: true,
      ),
    );
    expect(normal, Motion.base);
    expect(reduced, const Duration(milliseconds: 1));
  });

  testWidgets('FadeSlideSwitcher swaps keyed content', (tester) async {
    Widget build(String label) =>
        _app(FadeSlideSwitcher(child: Text(label, key: ValueKey(label))));
    await tester.pumpWidget(build('one'));
    await tester.pumpAndSettle();
    expect(find.text('one'), findsOneWidget);
    await tester.pumpWidget(build('two'));
    await tester.pump(const Duration(milliseconds: 60));
    await tester.pumpAndSettle();
    expect(find.text('two'), findsOneWidget);
    expect(find.text('one'), findsNothing);
  });

  testWidgets('Pressable activates with Tab + Enter', (tester) async {
    var taps = 0;
    await tester.pumpWidget(
      _app(
        Pressable(
          onTap: () => taps++,
          child: const Padding(padding: EdgeInsets.all(12), child: Text('row')),
        ),
      ),
    );
    await tester.sendKeyEvent(LogicalKeyboardKey.tab);
    await tester.pump();
    await tester.sendKeyEvent(LogicalKeyboardKey.enter);
    await tester.pump();
    expect(taps, 1);
  });

  testWidgets('MacSegmented slides selection and arrows move it', (
    tester,
  ) async {
    var index = 0;
    await tester.pumpWidget(
      _app(
        StatefulBuilder(
          builder: (context, setState) => MacSegmented(
            labels: const ['Parallel', 'Serial'],
            index: index,
            onChanged: (i) => setState(() => index = i),
          ),
        ),
      ),
    );
    await tester.tap(find.text('Serial'));
    await tester.pumpAndSettle();
    expect(index, 1);
    await tester.sendKeyEvent(LogicalKeyboardKey.tab);
    await tester.pump();
    await tester.sendKeyEvent(LogicalKeyboardKey.arrowLeft);
    await tester.pumpAndSettle();
    expect(index, 0);
  });

  testWidgets('MacSwitch and MacCheck toggle on tap', (tester) async {
    var on = false;
    var checked = false;
    await tester.pumpWidget(
      _app(
        StatefulBuilder(
          builder: (context, setState) => Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              MacSwitch(value: on, onChanged: (v) => setState(() => on = v)),
              MacCheck(
                value: checked,
                onTap: () => setState(() => checked = !checked),
              ),
            ],
          ),
        ),
      ),
    );
    await tester.tap(find.byType(MacSwitch));
    await tester.tap(find.byType(MacCheck));
    await tester.pumpAndSettle();
    expect(on, isTrue);
    expect(checked, isTrue);
  });

  testWidgets('glass dialog: Esc closes, Enter confirms primary', (
    tester,
  ) async {
    String? result;
    await tester.pumpWidget(
      MaterialApp(
        theme: const Mac(false).themeData(),
        home: Scaffold(
          body: Builder(
            builder: (context) => TextButton(
              onPressed: () async {
                result = await showGlassDialog<String>(
                  context: context,
                  builder: (context) => GlassSheet(
                    title: 'Sheet',
                    onEnter: () => Navigator.of(context).pop('entered'),
                    child: const Text('body'),
                  ),
                );
              },
              child: const Text('open'),
            ),
          ),
        ),
      ),
    );
    await tester.tap(find.text('open'));
    await tester.pumpAndSettle();
    expect(find.text('body'), findsOneWidget);
    await tester.sendKeyEvent(LogicalKeyboardKey.escape);
    await tester.pumpAndSettle();
    expect(find.text('body'), findsNothing);
    expect(result, isNull);

    await tester.tap(find.text('open'));
    await tester.pumpAndSettle();
    await tester.sendKeyEvent(LogicalKeyboardKey.enter);
    await tester.pumpAndSettle();
    expect(find.text('body'), findsNothing);
    expect(result, 'entered');
  });

  testWidgets('toast enters and auto-dismisses', (tester) async {
    await tester.pumpWidget(
      _app(
        Builder(
          builder: (context) => TextButton(
            onPressed: () => showToast(context, 'saved', success: true),
            child: const Text('toast'),
          ),
        ),
      ),
    );
    await tester.tap(find.text('toast'));
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 300));
    expect(find.text('saved'), findsOneWidget);
    await tester.pump(const Duration(seconds: 3));
    await tester.pumpAndSettle();
    expect(find.text('saved'), findsNothing);
  });

  testWidgets('AnimatedProgressBar tweens to value', (tester) async {
    await tester.pumpWidget(
      _app(const SizedBox(width: 200, child: AnimatedProgressBar(value: 0.5))),
    );
    await tester.pumpAndSettle();
    expect(find.byType(AnimatedProgressBar), findsOneWidget);
  });
}
