import 'package:flutter/cupertino.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_svg/flutter_svg.dart';

import 'glass.dart';
import 'models.dart';
import 'theme.dart';
import 'l10n.dart';

/// Real brand glyph (Simple Icons, CC0) on a quiet neutral container —
/// no saturated plastic tiles. Douyin gets its dark stage with cyan/red
/// offset copies; TikTok/X stay monochrome so the two note glyphs differ.
class PlatformAvatar extends StatelessWidget {
  final PlatformDef platform;
  final double size;
  final bool dimmed;
  final bool onAccent;
  const PlatformAvatar(
    this.platform, {
    super.key,
    this.size = 34,
    this.dimmed = false,
    this.onAccent = false,
  });
  @override
  Widget build(BuildContext context) {
    final mac = context.mac;
    final id = platform.id;
    final asset = 'assets/icons/$id.svg';
    final glyph = size * 0.62;
    Widget icon(Color? tint) => SvgPicture.asset(
      asset,
      width: glyph,
      height: glyph,
      colorFilter: tint == null
          ? null
          : ColorFilter.mode(tint, BlendMode.srcIn),
    );
    final Color bg;
    final Widget child;
    if (id == 'douyin') {
      bg = const Color(0xFF17181C);
      child = Stack(
        alignment: Alignment.center,
        children: [
          Transform.translate(
            offset: const Offset(-1.1, 0.7),
            child: icon(const Color(0xFF25C7D9)),
          ),
          Transform.translate(
            offset: const Offset(1.1, -0.7),
            child: icon(const Color(0xFFD94F63)),
          ),
          icon(Colors.white),
        ],
      );
    } else if (id == 'tiktok' || id == 'x') {
      bg = onAccent
          ? Colors.white.withValues(alpha: 0.94)
          : (mac.dark ? const Color(0xFF2A2825) : const Color(0xFFFCFBF8));
      child = icon(const Color(0xFF23211E));
    } else {
      bg = onAccent
          ? Colors.white.withValues(alpha: 0.94)
          : (mac.dark ? const Color(0xFF2A2825) : const Color(0xFFFCFBF8));
      child = icon(null); // authentic brand color from the SVG itself
    }
    return Opacity(
      opacity: dimmed ? 0.42 : 1,
      child: Container(
        width: size,
        height: size,
        decoration: BoxDecoration(
          color: bg,
          borderRadius: BorderRadius.circular(Radii.icon(size)),
          border: Border.all(
            color: onAccent
                ? Colors.white.withValues(alpha: 0.35)
                : mac.separator,
            width: 0.7,
          ),
        ),
        alignment: Alignment.center,
        child: child,
      ),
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

/// iOS-style green switch (custom-painted thumb with glass highlight).
class MacSwitch extends StatelessWidget {
  final bool value;
  final ValueChanged<bool>? onChanged;
  const MacSwitch({super.key, required this.value, this.onChanged});
  @override
  Widget build(BuildContext context) {
    final mac = context.mac;
    return GestureDetector(
      onTap: onChanged == null ? null : () => onChanged!(!value),
      child: AnimatedContainer(
        duration: const Duration(milliseconds: 220),
        curve: Curves.easeOut,
        width: 46,
        height: 28,
        decoration: BoxDecoration(
          borderRadius: Radii.capsuleR,
          color: value ? Mac.green : mac.fillTertiary,
          boxShadow: value
              ? [
                  BoxShadow(
                    color: Mac.green.withValues(alpha: 0.35),
                    blurRadius: 8,
                    offset: const Offset(0, 2),
                  ),
                ]
              : null,
        ),
        child: AnimatedAlign(
          duration: const Duration(milliseconds: 220),
          curve: Curves.easeOut,
          alignment: value ? Alignment.centerRight : Alignment.centerLeft,
          child: Container(
            width: 24,
            height: 24,
            margin: const EdgeInsets.symmetric(horizontal: 2),
            decoration: BoxDecoration(
              shape: BoxShape.circle,
              gradient: const LinearGradient(
                begin: Alignment.topCenter,
                end: Alignment.bottomCenter,
                colors: [Colors.white, Color(0xFFF0F0F2)],
              ),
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
    );
  }
}

/// Blue circular checkbox like Reminders.
class MacCheck extends StatelessWidget {
  final bool value;
  final VoidCallback? onTap;
  const MacCheck({super.key, required this.value, this.onTap});
  @override
  Widget build(BuildContext context) {
    final mac = context.mac;
    return GestureDetector(
      onTap: onTap,
      behavior: HitTestBehavior.opaque,
      child: Padding(
        padding: const EdgeInsets.all(8),
        child: AnimatedContainer(
          duration: const Duration(milliseconds: 180),
          width: 22,
          height: 22,
          decoration: BoxDecoration(
            shape: BoxShape.circle,
            color: value ? mac.accentC : Colors.transparent,
            border: Border.all(
              color: value ? mac.accentC : mac.tertiary,
              width: 1.6,
            ),
            boxShadow: value
                ? [
                    BoxShadow(
                      color: mac.accentC.withValues(alpha: 0.4),
                      blurRadius: 6,
                      offset: const Offset(0, 2),
                    ),
                  ]
                : null,
          ),
          child: value
              ? const Icon(
                  CupertinoIcons.check_mark,
                  size: 13,
                  color: Colors.white,
                )
              : null,
        ),
      ),
    );
  }
}

/// Segmented control on a glass track.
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
    return LiquidGlass(
      radius: Radii.capsule,
      padding: const EdgeInsets.all(3),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          for (var i = 0; i < labels.length; i++)
            GestureDetector(
              onTap: () => onChanged(i),
              child: AnimatedContainer(
                duration: const Duration(milliseconds: 200),
                curve: Curves.easeOut,
                padding: const EdgeInsets.symmetric(
                  horizontal: 13,
                  vertical: 6,
                ),
                decoration: BoxDecoration(
                  borderRadius: Radii.capsuleR,
                  color: i == index
                      ? (mac.dark ? const Color(0xFF636366) : Colors.white)
                      : Colors.transparent,
                  boxShadow: i == index
                      ? [
                          BoxShadow(
                            color: Colors.black.withValues(alpha: 0.16),
                            blurRadius: 6,
                            offset: const Offset(0, 2),
                          ),
                        ]
                      : null,
                ),
                child: Text(
                  labels[i],
                  style: TextStyle(
                    fontSize: 12.5,
                    fontWeight: i == index ? FontWeight.w600 : FontWeight.w400,
                    color: mac.label,
                  ),
                ),
              ),
            ),
        ],
      ),
    );
  }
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
            padding: const EdgeInsets.fromLTRB(4, 18, 4, 7),
            child: Text(header!, style: mac.sectionHeader),
          ),
        Container(
          decoration: BoxDecoration(
            color: flat ? mac.insetBg : mac.groupBg,
            borderRadius: flat ? Radii.insetR : Radii.cardR,
            border: flat ? null : Border.all(color: mac.separator, width: 0.7),
          ),
          child: ClipRRect(
            borderRadius: flat ? Radii.insetR : Radii.cardR,
            child: Column(
              children: [
                for (var i = 0; i < children.length; i++) ...[
                  if (i > 0)
                    Divider(
                      height: 0.7,
                      thickness: 0.7,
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

class MacTextField extends StatelessWidget {
  final TextEditingController controller;
  final String placeholder;
  final int maxLines;
  final ValueChanged<String>? onChanged;
  const MacTextField({
    super.key,
    required this.controller,
    this.placeholder = '',
    this.maxLines = 1,
    this.onChanged,
  });
  @override
  Widget build(BuildContext context) {
    final mac = context.mac;
    return TextField(
      controller: controller,
      maxLines: maxLines,
      minLines: maxLines > 1 ? 3 : 1,
      onChanged: onChanged,
      style: mac.body,
      cursorColor: mac.accentC,
      decoration: InputDecoration(
        hintText: placeholder,
        hintStyle: TextStyle(fontSize: 13, color: mac.tertiary),
        filled: true,
        fillColor: mac.fieldBg,
        isDense: true,
        contentPadding: const EdgeInsets.symmetric(
          horizontal: 12,
          vertical: 10,
        ),
        border: OutlineInputBorder(
          borderRadius: Radii.fieldR,
          borderSide: BorderSide(color: mac.fieldBorder, width: 0.8),
        ),
        enabledBorder: OutlineInputBorder(
          borderRadius: Radii.fieldR,
          borderSide: BorderSide(color: mac.fieldBorder, width: 0.8),
        ),
        focusedBorder: OutlineInputBorder(
          borderRadius: Radii.fieldR,
          borderSide: BorderSide(color: mac.accentC, width: 1.6),
        ),
      ),
    );
  }
}

/// Popup-button style select (gray capsule + chevron), menu is glass.
class MacPopup extends StatelessWidget {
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
  Widget build(BuildContext context) {
    final mac = context.mac;
    final label = labelOf(
      options.firstWhere((o) => o.$1 == value, orElse: () => (value, value)).$2,
    );
    return PopupMenuButton<String>(
      initialValue: value,
      onSelected: onChanged,
      color: mac.dark ? const Color(0xFF2C2C2E) : Colors.white,
      elevation: 12,
      shape: RoundedRectangleBorder(borderRadius: Radii.menuR),
      itemBuilder: (_) => [
        for (final o in options)
          PopupMenuItem(
            value: o.$1,
            height: 36,
            child: Row(
              children: [
                SizedBox(
                  width: 20,
                  child: o.$1 == value
                      ? Icon(
                          CupertinoIcons.check_mark,
                          size: 14,
                          color: mac.accentC,
                        )
                      : null,
                ),
                Text(labelOf(o.$2), style: mac.body),
              ],
            ),
          ),
      ],
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 13, vertical: 7),
        decoration: BoxDecoration(
          color: mac.fillTertiary,
          borderRadius: Radii.fieldR,
        ),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            Text(label, style: TextStyle(fontSize: 13, color: mac.label)),
            const SizedBox(width: 5),
            Icon(
              CupertinoIcons.chevron_up_chevron_down,
              size: 13,
              color: mac.secondary,
            ),
          ],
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

  void _add(String raw) {
    final t = raw.trim().replaceAll(RegExp(r'^[#@]+'), '').trim();
    if (t.isEmpty) return;
    if (widget.maxItems > 0 && widget.values.length >= widget.maxItems) {
      showToast(context, widget.s.t('maxItems', {'n': widget.maxItems}), error: true);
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
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
        decoration: BoxDecoration(
          color: mac.fieldBg,
          borderRadius: Radii.fieldR,
          border: Border.all(color: mac.fieldBorder, width: 0.8),
        ),
        child: Wrap(
          spacing: 7,
          runSpacing: 7,
          crossAxisAlignment: WrapCrossAlignment.center,
          children: [
            for (final v in widget.values)
              Container(
                padding: const EdgeInsets.symmetric(
                  horizontal: 10,
                  vertical: 4,
                ),
                decoration: BoxDecoration(
                  color: mac.accentC.withValues(alpha: mac.dark ? 0.32 : 0.14),
                  borderRadius: Radii.capsuleR,
                ),
                child: Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Text(
                      v,
                      style: TextStyle(
                        fontSize: 12.5,
                        fontWeight: FontWeight.w500,
                        color: mac.dark ? const Color(0xFFA9C2DE) : mac.accentC,
                      ),
                    ),
                    const SizedBox(width: 5),
                    GestureDetector(
                      onTap: () => widget.onChanged(
                        widget.values.where((e) => e != v).toList(),
                      ),
                      child: Icon(
                        CupertinoIcons.xmark,
                        size: 11,
                        color: mac.dark ? const Color(0xFFA9C2DE) : mac.accentC,
                      ),
                    ),
                  ],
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
                  hintStyle: TextStyle(fontSize: 13, color: mac.tertiary),
                  border: InputBorder.none,
                  isDense: true,
                  contentPadding: EdgeInsets.zero,
                ),
                onSubmitted: _add,
                onChanged: (s) {
                  if (s.endsWith(' ') || s.endsWith(',')) _add(s);
                },
              ),
            ),
          ],
        ),
      ),
    );
  }
}

void showToast(
  BuildContext context,
  String message, {
  bool error = false,
  bool success = false,
}) {
  final overlay = Overlay.of(context);
  late OverlayEntry entry;
  entry = OverlayEntry(
    builder: (context) {
      final mac = context.mac;
      return Positioned(
        right: 22,
        bottom: 22,
        child: TweenAnimationBuilder<double>(
          tween: Tween(begin: 0, end: 1),
          duration: const Duration(milliseconds: 260),
          curve: Curves.easeOut,
          builder: (_, t, child) => Opacity(
            opacity: t,
            child: Transform.translate(
              offset: Offset(0, 14 * (1 - t)),
              child: child,
            ),
          ),
          child: LiquidGlass(
            radius: Radii.capsule,
            padding: const EdgeInsets.symmetric(horizontal: 18, vertical: 12),
            child: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                Icon(
                  error
                      ? CupertinoIcons.exclamationmark_circle_fill
                      : CupertinoIcons.check_mark_circled_solid,
                  size: 17,
                  color: error
                      ? Mac.red
                      : success
                      ? Mac.green
                      : mac.accentC,
                ),
                const SizedBox(width: 9),
                ConstrainedBox(
                  constraints: const BoxConstraints(maxWidth: 420),
                  child: Text(
                    message,
                    style: TextStyle(
                      fontSize: 13,
                      fontWeight: FontWeight.w500,
                      color: mac.label,
                    ),
                  ),
                ),
              ],
            ),
          ),
        ),
      );
    },
  );
  overlay.insert(entry);
  Future.delayed(const Duration(seconds: 3), entry.remove);
}

Future<void> copyText(BuildContext context, String text, String what, [S s = const S('en')]) async {
  if (text.trim().isEmpty) {
    showToast(context, s.t('nothingToCopy'), error: true);
    return;
  }
  await Clipboard.setData(ClipboardData(text: text));
  if (context.mounted) showToast(context, s.t('copied', {'what': what}), success: true);
}
