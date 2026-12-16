import 'package:flutter/cupertino.dart';
import 'package:flutter/material.dart';

import 'glass.dart';
import 'l10n.dart';
import 'login_ui.dart';
import 'models.dart';
import 'sheets.dart' show GlassSheet;
import 'store.dart';
import 'theme.dart';
import 'widgets.dart';

/// First-run setup wizard. Steps: language → root folder →
/// default platforms → filling (optional Python engine) →
/// sign-in check (skippable). Also re-runnable from Settings.
Future<void> showOnboarding(
  BuildContext context,
  AppStore store, {
  bool firstRun = false,
}) {
  return showGlassDialog(
    context: context,
    barrierDismissible: !firstRun,
    barrierColor: Colors.black.withValues(alpha: 0.32),
    builder: (_) => _OnboardingSheet(store: store, firstRun: firstRun),
  );
}

class _OnboardingSheet extends StatefulWidget {
  final AppStore store;
  final bool firstRun;
  const _OnboardingSheet({required this.store, required this.firstRun});
  @override
  State<_OnboardingSheet> createState() => _OnboardingSheetState();
}

class _OnboardingSheetState extends State<_OnboardingSheet> {
  int step = 0;
  int _direction = 1;

  void _goTo(int next) => setState(() {
    _direction = next >= step ? 1 : -1;
    step = next;
  });
  late final Set<String> defaults = {...widget.store.included};
  late final TextEditingController engineCtl = TextEditingController(
    text: widget.store.pythonPath,
  );
  late final TextEditingController rootCtl = TextEditingController(
    text: widget.store.rootPath,
  );
  static const stepCount = 5;

  AppStore get store => widget.store;

  @override
  void dispose() {
    engineCtl.dispose();
    rootCtl.dispose();
    super.dispose();
  }

  Future<void> _finish() async {
    final root = rootCtl.text.trim();
    await store.completeOnboarding(
      defaultPlatforms: defaults,
      enginePath: engineCtl.text,
    );
    if (root.isNotEmpty && root != store.rootPath) {
      await store.setRoot(root);
    }
    if (mounted) Navigator.of(context).pop();
  }

  @override
  Widget build(BuildContext context) {
    return AnimatedBuilder(
      animation: store,
      builder: (context, _) {
        final mac = context.mac;
        final titles = [
          store.s.t('setup.stepLanguage'),
          store.s.t('setup.stepRoot'),
          store.s.t('setup.stepPlatforms'),
          store.s.t('setup.stepFill'),
          store.s.t('setup.stepLogin'),
        ];
        return GlassSheet(
          title: store.s.t('setup.title'),
          width: 640,
          escDismissible: !widget.firstRun,
          // Enter advances (or finishes on the last step).
          onEnter: () => step < stepCount - 1 ? _goTo(step + 1) : _finish(),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  const WorkbenchLogo(size: 36),
                  const SizedBox(width: 12),
                  Expanded(
                    child: Text(
                      store.s.t('setup.welcome'),
                      style: mac.bodySecondary,
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 18),
              FadeSlideSwitcher(
                alignment: Alignment.centerLeft,
                begin: Offset(0.04 * _direction, 0),
                child: Text(
                  titles[step],
                  key: ValueKey(step),
                  style: mac.title,
                ),
              ),
              const SizedBox(height: 12),
              ConstrainedBox(
                constraints: const BoxConstraints(minHeight: 300),
                child: FadeSlideSwitcher(
                  alignment: Alignment.topLeft,
                  begin: Offset(0.045 * _direction, 0),
                  child: KeyedSubtree(
                    key: ValueKey(step),
                    child: switch (step) {
                      0 => _languageStep(mac),
                      1 => _rootStep(mac),
                      2 => _platformsStep(mac),
                      3 => _fillStep(mac),
                      _ => _loginStep(mac),
                    },
                  ),
                ),
              ),
              const SizedBox(height: 16),
              Row(
                children: [
                  for (var i = 0; i < stepCount; i++)
                    AnimatedContainer(
                      duration: context.motion(Motion.base),
                      curve: Motion.curveInOut,
                      width: i == step ? 18 : 7,
                      height: 7,
                      margin: const EdgeInsets.only(right: 6),
                      decoration: BoxDecoration(
                        color: i == step ? mac.accentC : mac.fillTertiary,
                        borderRadius: Radii.capsuleR,
                      ),
                    ),
                  const Spacer(),
                  if (step > 0) ...[
                    GlassButton(
                      label: store.s.t('setup.back'),
                      onTap: () => _goTo(step - 1),
                    ),
                    const SizedBox(width: 10),
                  ],
                  if (step < stepCount - 1) ...[
                    GlassButton(label: store.s.t('setup.skip'), onTap: _finish),
                    const SizedBox(width: 10),
                    GlassButton(
                      label: store.s.t('setup.next'),
                      prominent: true,
                      onTap: () => _goTo(step + 1),
                    ),
                  ] else ...[
                    GlassButton(label: store.s.t('setup.skip'), onTap: _finish),
                    const SizedBox(width: 10),
                    GlassButton(
                      label: store.s.t('setup.finish'),
                      prominent: true,
                      onTap: _finish,
                    ),
                  ],
                ],
              ),
            ],
          ),
        );
      },
    );
  }

  Widget _languageStep(Mac mac) {
    return GroupedSection(
      children: [
        for (final (i, (code, name)) in S.locales.indexed)
          Pressable(
            onTap: () => store.setLocale(code),
            borderRadius: groupedRowRadius(i, S.locales.length),
            semanticLabel: name,
            child: Padding(
              padding: const EdgeInsets.fromLTRB(16, 11, 16, 11),
              child: Row(
                children: [
                  Expanded(
                    child: AnimatedDefaultTextStyle(
                      duration: context.motion(Motion.base),
                      curve: Motion.curve,
                      style: mac.body.copyWith(
                        fontWeight: store.localeCode == code
                            ? FontWeight.w600
                            : FontWeight.w400,
                      ),
                      child: Text(name),
                    ),
                  ),
                  AnimatedSwitcher(
                    duration: context.motion(Motion.base),
                    switchInCurve: Motion.curvePop,
                    switchOutCurve: Motion.curveExit,
                    transitionBuilder: (child, animation) => ScaleTransition(
                      scale: animation,
                      child: FadeTransition(opacity: animation, child: child),
                    ),
                    child: store.localeCode == code
                        ? Icon(
                            CupertinoIcons.check_mark,
                            key: const ValueKey('on'),
                            size: 16,
                            color: mac.accentC,
                          )
                        : const SizedBox(
                            key: ValueKey('off'),
                            width: 16,
                            height: 16,
                          ),
                  ),
                ],
              ),
            ),
          ),
      ],
    );
  }

  Widget _rootStep(Mac mac) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(store.s.t('setup.rootHint'), style: mac.bodySecondary),
        const SizedBox(height: 6),
        Text(store.s.t('folderConvention'), style: mac.caption),
        const SizedBox(height: 16),
        if (store.fs.isDesktop)
          Row(
            children: [
              GlassButton(
                label: store.s.t('chooseRoot'),
                prominent: true,
                onTap: () async {
                  final picked = await store.fs.pickFolder(
                    store.s.t('chooseRoot'),
                  );
                  if (picked != null && picked.isNotEmpty) {
                    setState(() => rootCtl.text = picked);
                  }
                },
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Text(
                  rootCtl.text.isEmpty
                      ? store.s.t('noFolderSelected')
                      : rootCtl.text,
                  style: mac.mono,
                  maxLines: 2,
                  overflow: TextOverflow.ellipsis,
                ),
              ),
            ],
          )
        else ...[
          Text(store.s.t('webNoFolder'), style: mac.bodySecondary),
          const SizedBox(height: 12),
          MacTextField(
            controller: rootCtl,
            placeholder: store.s.t('pathPlaceholder'),
          ),
        ],
      ],
    );
  }

  Widget _platformsStep(Mac mac) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(store.s.t('setup.platformsHint'), style: mac.bodySecondary),
        const SizedBox(height: 12),
        for (final group in ['cn', 'intl']) ...[
          Text(store.s.groupName(group), style: mac.sectionHeader),
          const SizedBox(height: 8),
          Wrap(
            spacing: 10,
            runSpacing: 10,
            children: [
              for (final p in platforms.where((p) => p.group == group))
                Pressable(
                  onTap: () => setState(() {
                    defaults.contains(p.id)
                        ? defaults.remove(p.id)
                        : defaults.add(p.id);
                  }),
                  borderRadius: Radii.cardR,

                  hoverTint: !defaults.contains(p.id),
                  semanticLabel: store.s.platformName(p.id),
                  child: AnimatedContainer(
                    duration: context.motion(Motion.base),
                    curve: Motion.curve,
                    width: 176,
                    padding: const EdgeInsets.fromLTRB(12, 10, 8, 10),
                    decoration: BoxDecoration(
                      color: defaults.contains(p.id)
                          ? Color.alphaBlend(
                              mac.accentC.withValues(alpha: 0.08),
                              mac.groupBg,
                            )
                          : mac.groupBg,
                      borderRadius: Radii.cardR,
                      border: Border.all(
                        color: defaults.contains(p.id)
                            ? mac.accentC
                            : mac.separator,
                        width: defaults.contains(p.id) ? 2 : Radii.hairline,
                      ),
                    ),
                    child: Row(
                      children: [
                        PlatformAvatar(p, size: 28),
                        const SizedBox(width: 9),
                        Expanded(
                          child: Text(
                            store.s.platformName(p.id),
                            style: mac.body,
                            maxLines: 1,
                            overflow: TextOverflow.ellipsis,
                          ),
                        ),
                        MacCheck(
                          value: defaults.contains(p.id),
                          onTap: () => setState(() {
                            defaults.contains(p.id)
                                ? defaults.remove(p.id)
                                : defaults.add(p.id);
                          }),
                        ),
                      ],
                    ),
                  ),
                ),
            ],
          ),
          const SizedBox(height: 16),
        ],
      ],
    );
  }

  Widget _fillStep(Mac mac) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(store.s.t('setup.fillHint'), style: mac.bodySecondary),
        const SizedBox(height: 16),
        Text(store.s.t('setup.fillEngine'), style: mac.bodySecondary),
        const SizedBox(height: 12),
        Text(store.s.t('setup.enginePath'), style: mac.headline),
        const SizedBox(height: 8),
        Row(
          children: [
            Expanded(
              child: MacTextField(
                controller: engineCtl,
                placeholder: store.s.t('setup.enginePathHint'),
              ),
            ),
            if (store.fs.isDesktop) ...[
              const SizedBox(width: 8),
              GlassButton(
                label: store.s.t('choose'),
                onTap: () async {
                  final picked = await store.fs.pickFolder(
                    store.s.t('setup.enginePath'),
                  );
                  if (picked != null && picked.trim().isNotEmpty && mounted) {
                    setState(() => engineCtl.text = picked.trim());
                  }
                },
              ),
            ],
          ],
        ),
      ],
    );
  }

  Widget _loginStep(Mac mac) {
    final ids = platforms
        .where((p) => defaults.contains(p.id))
        .map((p) => p.id)
        .toList();
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(store.s.t('setup.loginHint'), style: mac.bodySecondary),
        const SizedBox(height: 14),
        GroupedSection(
          children: [
            for (final (i, id) in ids.indexed)
              FadeSlideIn(
                key: ValueKey(id),
                index: i,
                offset: const Offset(0, 6),
                child: Padding(
                  padding: const EdgeInsets.fromLTRB(16, 10, 16, 10),
                  child: Row(
                    children: [
                      PlatformAvatar(platformById[id]!, size: 28),
                      const SizedBox(width: 11),
                      Expanded(
                        child: Text(store.s.platformName(id), style: mac.body),
                      ),
                      AnimatedContainer(
                        duration: context.motion(Motion.base),
                        curve: Motion.curve,
                        width: 7,
                        height: 7,
                        decoration: BoxDecoration(
                          shape: BoxShape.circle,
                          color: loginColor(
                            store.loginStatus(id),
                            dark: mac.dark,
                          ),
                        ),
                      ),
                      const SizedBox(width: 6),
                      Text(loginLabel(store, id), style: mac.caption),
                    ],
                  ),
                ),
              ),
          ],
        ),
        const SizedBox(height: 14),
        GlassButton(
          label: store.s.t('login.check'),
          prominent: true,
          onTap: ids.isEmpty
              ? null
              : () async {
                  // Engine path may have just been typed in step 4.
                  store.setPythonPath(engineCtl.text);
                  await runLoginCheck(context, store, ids);
                  if (mounted) setState(() {});
                },
        ),
      ],
    );
  }
}
