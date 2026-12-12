import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:multi_platform_publisher/src/theme.dart';
import 'package:multi_platform_publisher/src/widgets.dart';

void main() {
  testWidgets('MacCheck tap wins over parent row tap', (tester) async {
    var rowTaps = 0;
    var checkTaps = 0;
    await tester.pumpWidget(
      MaterialApp(
        theme: const Mac(false).themeData(),
        home: Scaffold(
          body: GestureDetector(
            behavior: HitTestBehavior.opaque,
            onTap: () => rowTaps++,
            child: Row(
              children: [
                const Expanded(child: Text('Kuaishou')),
                MacCheck(value: false, onTap: () => checkTaps++),
              ],
            ),
          ),
        ),
      ),
    );
    await tester.tap(find.byType(MacCheck));
    await tester.pump();
    expect(checkTaps, 1);
    expect(rowTaps, 0);
  });
}
