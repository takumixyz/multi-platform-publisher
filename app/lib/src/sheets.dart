import 'package:flutter/cupertino.dart';
import 'package:flutter/material.dart';

import 'detail.dart' show CoverSlot;
import 'glass.dart';
import 'l10n.dart';
import 'logic.dart';
import 'models.dart';
import 'onboarding.dart';
import 'store.dart';
import 'theme.dart';
import 'widgets.dart';

/// Glass sheet container (overlay layer = glass, per HIG).
class GlassSheet extends StatelessWidget {
  final String title;
  final Widget child;
  final double width;
  const GlassSheet({
    super.key,
    required this.title,
    required this.child,
    this.width = 640,
  });
  @override
  Widget build(BuildContext context) {
    final mac = context.mac;
    return Dialog(
      backgroundColor: Colors.transparent,
      elevation: 0,
      child: ConstrainedBox(
        constraints: BoxConstraints(
          maxWidth: width,
          maxHeight: MediaQuery.of(context).size.height * 0.88,
        ),
        child: LiquidGlass(
          radius: Radii.sheet,
          padding: const EdgeInsets.fromLTRB(26, 22, 26, 26),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  Expanded(
                    child: Text(
                      title,
                      style: TextStyle(
                        fontSize: 19,
                        fontWeight: FontWeight.w700,
                        color: mac.label,
                      ),
                    ),
                  ),
                  GestureDetector(
                    onTap: () => Navigator.of(context).pop(),
                    child: Container(
                      width: 28,
                      height: 28,
                      decoration: BoxDecoration(
                        shape: BoxShape.circle,
                        color: mac.fillTertiary,
                      ),
                      child: Icon(
                        CupertinoIcons.xmark,
                        size: 13,
                        color: mac.secondary,
                      ),
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 16),
              Flexible(child: SingleChildScrollView(child: child)),
            ],
          ),
        ),
      ),
    );
  }
}

Future<void> showSettings(BuildContext context, AppStore store) {
  return showDialog(
    context: context,
    barrierColor: Colors.black.withValues(alpha: 0.28),
    builder: (_) => AnimatedBuilder(
      animation: store,
      builder: (context, _) {
        final mac = context.mac;
        return GlassSheet(
          title: store.s.t('settings'),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(store.s.t('appearance'), style: mac.headline),
              const SizedBox(height: 4),
              const SizedBox(height: 10),
              Row(
                children: [
                  _ThemeCard(
                    label: store.s.t('followSystem'),
                    sub: '',
                    mode: ThemeChoice.system,
                    selected: store.themeChoice == ThemeChoice.system,
                    onTap: () => store.setTheme(ThemeChoice.system),
                  ),
                  const SizedBox(width: 12),
                  _ThemeCard(
                    label: store.s.t('light'),
                    sub: '',
                    mode: ThemeChoice.light,
                    selected: store.themeChoice == ThemeChoice.light,
                    onTap: () => store.setTheme(ThemeChoice.light),
                  ),
                  const SizedBox(width: 12),
                  _ThemeCard(
                    label: store.s.t('dark'),
                    sub: '',
                    mode: ThemeChoice.dark,
                    selected: store.themeChoice == ThemeChoice.dark,
                    onTap: () => store.setTheme(ThemeChoice.dark),
                  ),
                ],
              ),
              const SizedBox(height: 16),
              GroupedSection(
                children: [
                  Padding(
                    padding: const EdgeInsets.fromLTRB(16, 13, 16, 13),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Row(
                          children: [
                            Expanded(
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Text(
                                    store.s.t('glassTransparency'),
                                    style: mac.body,
                                  ),
                                  const SizedBox(height: 2),
                                  Text(
                                    _glassLabel(
                                      store.s,
                                      store.glassTransparency,
                                    ),
                                    style: mac.caption,
                                  ),
                                ],
                              ),
                            ),
                          ],
                        ),
                        Slider(
                          value: store.glassTransparency,
                          min: 0.45,
                          max: 1.3,
                          activeColor: mac.accentC,
                          onChanged: store.setGlass,
                        ),
                      ],
                    ),
                  ),
                ],
              ),
              GroupedSection(
                header: store.s.t('language'),
                children: [
                  for (final (code, name) in S.locales)
                    GestureDetector(
                      onTap: () => store.setLocale(code),
                      behavior: HitTestBehavior.opaque,
                      child: Padding(
                        padding: const EdgeInsets.fromLTRB(16, 11, 16, 11),
                        child: Row(
                          children: [
                            Expanded(child: Text(name, style: mac.body)),
                            if (store.localeCode == code)
                              Icon(
                                CupertinoIcons.check_mark,
                                size: 16,
                                color: mac.accentC,
                              ),
                          ],
                        ),
                      ),
                    ),
                ],
              ),
              GroupedSection(
                header: store.s.t('fill'),
                children: [
                  _settingRow(
                    context,
                    store.s.t('fillMode'),
                    null,
                    MacSegmented(
                      labels: [store.s.t('parallel'), store.s.t('serial')],
                      index: store.parallel ? 0 : 1,
                      onChanged: (i) => store.setParallel(i == 0),
                    ),
                  ),
                  _settingRow(
                    context,
                    store.s.t('log'),
                    null,
                    MacSwitch(
                      value: store.debugLog,
                      onChanged: store.setDebugLog,
                    ),
                  ),
                ],
              ),
              GroupedSection(
                header: store.s.t('setup.stepFill'),
                children: [
                  Padding(
                    padding: const EdgeInsets.fromLTRB(16, 13, 16, 13),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(store.s.t('setup.enginePath'), style: mac.body),
                        const SizedBox(height: 8),
                        MacTextField(
                          controller: TextEditingController(
                            text: store.pythonPath,
                          ),
                          placeholder: store.s.t('setup.enginePathHint'),
                          onChanged: store.setPythonPath,
                        ),
                        const SizedBox(height: 12),
                        GlassButton(
                          label: store.s.t('setup.runAgain'),
                          onTap: () => showOnboarding(context, store),
                        ),
                      ],
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 20),
              Row(
                children: [
                  const WorkbenchLogo(size: 40),
                  const SizedBox(width: 12),
                  Text(store.s.t('about'), style: mac.headline),
                ],
              ),
              const SizedBox(height: 6),
              Text(
                '${store.s.t('aboutText')}\n${store.s.t('versionLabel', {'v': appVersion})}',
                style: mac.caption,
              ),
            ],
          ),
        );
      },
    ),
  );
}

String _glassLabel(S s, double v) => s.t(
  v < 0.8 ? 'glassMoreClear' : (v > 1.1 ? 'glassMoreOpaque' : 'glassStandard'),
);

Widget _settingRow(
  BuildContext context,
  String label,
  String? sub,
  Widget control,
) {
  final mac = context.mac;
  return Padding(
    padding: const EdgeInsets.fromLTRB(16, 12, 16, 12),
    child: Row(
      children: [
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(label, style: mac.body),
              if (sub != null) ...[
                const SizedBox(height: 2),
                Text(sub, style: mac.caption),
              ],
            ],
          ),
        ),
        control,
      ],
    ),
  );
}

class _ThemeCard extends StatelessWidget {
  final String label, sub;
  final ThemeChoice mode;
  final bool selected;
  final VoidCallback onTap;
  const _ThemeCard({
    required this.label,
    required this.sub,
    required this.mode,
    required this.selected,
    required this.onTap,
  });
  @override
  Widget build(BuildContext context) {
    final mac = context.mac;
    return Expanded(
      child: GestureDetector(
        onTap: onTap,
        child: Container(
          padding: const EdgeInsets.all(10),
          decoration: BoxDecoration(
            color: mac.groupBg,
            borderRadius: Radii.cardR,
            border: Border.all(
              color: selected ? mac.accentC : mac.separator,
              width: selected ? 2 : 0.8,
            ),
          ),
          child: Column(
            children: [
              ClipRRect(
                borderRadius: BorderRadius.circular(
                  Radii.nested(Radii.card, 10),
                ),
                child: SizedBox(
                  height: 64,
                  child: Row(
                    children: [
                      if (mode != ThemeChoice.dark)
                        Expanded(child: _miniWindow(false)),
                      if (mode != ThemeChoice.light)
                        Expanded(child: _miniWindow(true)),
                    ],
                  ),
                ),
              ),
              const SizedBox(height: 9),
              Text(
                label,
                style: TextStyle(
                  fontSize: 13,
                  fontWeight: FontWeight.w600,
                  color: mac.label,
                ),
              ),
              const SizedBox(height: 2),
              Text(
                sub,
                style: mac.caption,
                textAlign: TextAlign.center,
                maxLines: 1,
              ),
            ],
          ),
        ),
      ),
    );
  }

  Widget _miniWindow(bool dark) {
    return Container(
      color: dark ? const Color(0xFF171716) : const Color(0xFFF6F4F0),
      padding: const EdgeInsets.all(7),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Container(
            height: 13,
            decoration: BoxDecoration(
              color: (dark ? Colors.white : Colors.white).withValues(
                alpha: dark ? 0.22 : 0.75,
              ),
              borderRadius: Radii.capsuleR,
              border: Border.all(
                color: Colors.white.withValues(alpha: 0.5),
                width: 0.6,
              ),
            ),
          ),
          const SizedBox(height: 7),
          Container(
            height: 7,
            width: 70,
            decoration: BoxDecoration(
              color: (dark ? Colors.white : Colors.black).withValues(
                alpha: 0.35,
              ),
              borderRadius: Radii.capsuleR,
            ),
          ),
          const SizedBox(height: 5),
          Container(
            height: 7,
            width: 48,
            decoration: BoxDecoration(
              color: (dark ? Colors.white : Colors.black).withValues(
                alpha: 0.2,
              ),
              borderRadius: Radii.capsuleR,
            ),
          ),
        ],
      ),
    );
  }
}

/// Progress overlay (covers middle+right in web v5; here a glass sheet
/// with grouped result cards — content inside stays solid).
Future<void> showProgress(BuildContext context, AppStore store) {
  return showDialog(
    context: context,
    barrierColor: Colors.black.withValues(alpha: 0.28),
    builder: (_) => AnimatedBuilder(
      animation: store,
      builder: (context, _) {
        final mac = context.mac;
        final results = store.progress ?? const <PlatformResult>[];
        return GlassSheet(
          title: store.s.t('fillTitle', {
            'title': store.episode?.displayTitle ?? '',
          }),
          width: 980,
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(store.s.t('progressHint'), style: mac.caption),
              const SizedBox(height: 14),
              Wrap(
                spacing: 14,
                runSpacing: 14,
                children: [
                  for (final r in results)
                    SizedBox(
                      width: 292,
                      child: _ProgressCard(store: store, result: r),
                    ),
                ],
              ),
              if (store.debugLog && store.log.isNotEmpty) ...[
                const SizedBox(height: 18),
                Row(
                  children: [
                    Text(store.s.t('log'), style: mac.headline),
                    const Spacer(),
                    GlassButton(
                      label: store.s.t('copyLog'),
                      icon: CupertinoIcons.doc_on_clipboard,
                      onTap: () => copyText(
                        context,
                        store.log.join('\n'),
                        store.s.t('logName'),
                        store.s,
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 10),
                Container(
                  width: double.infinity,
                  padding: const EdgeInsets.all(14),
                  decoration: BoxDecoration(
                    color: const Color(0xFF1B1A18),
                    borderRadius: Radii.insetR,
                  ),
                  child: SelectableText(
                    store.log.join('\n'),
                    style: const TextStyle(
                      fontSize: 11.5,
                      height: 1.55,
                      fontFamily: 'monospace',
                      color: Color(0xFFE3DED2),
                    ),
                  ),
                ),
              ],
            ],
          ),
        );
      },
    ),
  ).then((_) => store.closeProgress());
}

class _ProgressCard extends StatelessWidget {
  final AppStore store;
  final PlatformResult result;
  const _ProgressCard({required this.store, required this.result});
  @override
  Widget build(BuildContext context) {
    final mac = context.mac;
    final p = result.platform;
    final failed = result.statusKey == 'Failed';
    return Container(
      decoration: BoxDecoration(
        color: mac.groupBg,
        borderRadius: Radii.cardR,
        border: Border.all(color: mac.separator, width: 0.7),
      ),
      child: ClipRRect(
        borderRadius: Radii.cardR,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Container(
              height: 4,
              decoration: BoxDecoration(
                color: failed ? Mac.red : Mac.green,
                borderRadius: const BorderRadius.vertical(
                  top: Radius.circular(Radii.card),
                ),
              ),
            ),
            Padding(
              padding: const EdgeInsets.fromLTRB(15, 13, 15, 15),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      PlatformAvatar(p, size: 30),
                      const SizedBox(width: 10),
                      Text(store.s.platformName(p.id), style: mac.headline),
                      const SizedBox(width: 9),
                      Container(
                        padding: const EdgeInsets.symmetric(
                          horizontal: 9,
                          vertical: 3,
                        ),
                        decoration: BoxDecoration(
                          color: (failed ? Mac.red : Mac.green).withValues(
                            alpha: 0.13,
                          ),
                          borderRadius: Radii.capsuleR,
                        ),
                        child: Text(
                          store.s.t('status${result.statusKey}'),
                          style: TextStyle(
                            fontSize: 11.5,
                            fontWeight: FontWeight.w700,
                            color: failed ? Mac.red : Mac.green,
                          ),
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 12),
                  for (final s in result.steps)
                    Padding(
                      padding: const EdgeInsets.only(bottom: 8),
                      child: Row(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          _stepMark(s.status),
                          const SizedBox(width: 9),
                          Expanded(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text(
                                  store.s.t(
                                        s.step.labelKey,
                                        s.step.labelParams,
                                      ) +
                                      (s.status == 'skip'
                                          ? ' · ${store.s.t('skipped')}'
                                          : ''),
                                  style: TextStyle(
                                    fontSize: 12.5,
                                    color: s.status == 'skip'
                                        ? mac.secondary
                                        : mac.label,
                                  ),
                                ),
                                if (s.note.isNotEmpty)
                                  Text(s.note, style: mac.caption),
                              ],
                            ),
                          ),
                        ],
                      ),
                    ),
                  const SizedBox(height: 6),
                  Row(
                    children: [
                      GlassButton(
                        label: store.s.t('uploadPage'),
                        icon: CupertinoIcons.arrow_up_right_square,
                        onTap: () => store.fs.openUrl(p.uploadUrl),
                      ),
                      const SizedBox(width: 8),
                      GlassButton(
                        label: store.s.t('copyTextBtn'),
                        icon: CupertinoIcons.doc_on_clipboard,
                        onTap: () {
                          final ep = store.episode;
                          if (ep != null) {
                            copyText(
                              context,
                              copyTextFor(store.effectiveMeta(), p.id, store.s),
                              store.s.t('platformCopy', {
                                'name': store.s.platformName(p.id),
                              }),
                              store.s,
                            );
                          }
                        },
                      ),
                    ],
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _stepMark(String status) {
    final (icon, color) = switch (status) {
      'done' => (CupertinoIcons.check_mark, Mac.green),
      'fail' => (CupertinoIcons.xmark, Mac.red),
      _ => (CupertinoIcons.minus, const Color(0xFF8E8E93)),
    };
    return Container(
      width: 19,
      height: 19,
      decoration: BoxDecoration(
        shape: BoxShape.circle,
        color: color.withValues(alpha: 0.14),
      ),
      child: Icon(icon, size: 11, color: color),
    );
  }
}

Future<void> showLinks(BuildContext context, AppStore store) async {
  final ep = store.episode;
  if (ep == null) return;
  final existing = await store.fs.loadLinks(ep);
  if (!context.mounted) return;
  final controllers = {
    for (final p in platforms)
      p.id: TextEditingController(text: existing[p.id] ?? ''),
  };
  await showDialog(
    context: context,
    barrierColor: Colors.black.withValues(alpha: 0.28),
    builder: (context) {
      final mac = context.mac;
      return GlassSheet(
        title: store.s.t('publishLinks'),
        width: 720,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(store.s.t('savedToLinks'), style: mac.caption),
            GroupedSection(
              children: [
                for (final p in platforms)
                  Padding(
                    padding: const EdgeInsets.fromLTRB(16, 10, 16, 10),
                    child: Row(
                      children: [
                        PlatformAvatar(p, size: 28),
                        const SizedBox(width: 11),
                        SizedBox(
                          width: 86,
                          child: Text(
                            store.s.platformName(p.id),
                            style: mac.body,
                          ),
                        ),
                        Expanded(
                          child: MacTextField(
                            controller: controllers[p.id]!,
                            placeholder: store.s.t('platformLink', {
                              'name': store.s.platformName(p.id),
                            }),
                          ),
                        ),
                      ],
                    ),
                  ),
              ],
            ),
            const SizedBox(height: 18),
            Row(
              mainAxisAlignment: MainAxisAlignment.end,
              children: [
                GlassButton(
                  label: store.s.t('save'),
                  prominent: true,
                  onTap: () async {
                    final links = <String, String>{
                      for (final e in controllers.entries)
                        if (e.value.text.trim().isNotEmpty)
                          e.key: e.value.text.trim(),
                    };
                    try {
                      await store.fs.saveLinks(ep, links);
                    } catch (e) {
                      if (context.mounted) {
                        showToast(
                          context,
                          store.s.t('saveFailed', {
                            'error': store.s.localizeError(e),
                          }),
                          error: true,
                        );
                      }
                      return;
                    }
                    store.recordLinks(ep, links.length);
                    if (context.mounted) {
                      Navigator.of(context).pop();
                      showToast(context, store.s.t('saved'), success: true);
                    }
                  },
                ),
              ],
            ),
          ],
        ),
      );
    },
  );
}

Future<void> showHistory(BuildContext context, AppStore store) {
  return showDialog(
    context: context,
    barrierColor: Colors.black.withValues(alpha: 0.28),
    builder: (context) {
      final mac = context.mac;
      String two(int n) => n.toString().padLeft(2, '0');
      return GlassSheet(
        title: store.s.t('history'),
        width: 640,
        child: store.history.isEmpty
            ? Text(store.s.t('noRecords'), style: mac.bodySecondary)
            : GroupedSection(
                children: [
                  for (final h in store.history.take(30))
                    Padding(
                      padding: const EdgeInsets.fromLTRB(16, 11, 16, 11),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            '${h.at.year}-${two(h.at.month)}-${two(h.at.day)} ${two(h.at.hour)}:${two(h.at.minute)} · ${store.s.t(switch (h.kind) {
                              'links' => 'kindLinks',
                              'login' => 'kindLogin',
                              _ => 'kindFill',
                            })} · ${h.episodeName}',
                            style: mac.body,
                          ),
                          const SizedBox(height: 2),
                          Text(h.summary, style: mac.caption),
                        ],
                      ),
                    ),
                ],
              ),
      );
    },
  );
}

/// Cover strip used in the middle column asset summary.
class CoverStrip extends StatelessWidget {
  final Episode episode;
  final S s;
  const CoverStrip({super.key, required this.episode, this.s = const S('en')});
  @override
  Widget build(BuildContext context) {
    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        for (final ratio in const ['4x3', '3x4', '16x9']) ...[
          CoverSlot(episode: episode, ratio: ratio, height: 54, s: s),
          const SizedBox(width: 10),
        ],
      ],
    );
  }
}
