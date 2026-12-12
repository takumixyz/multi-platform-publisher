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
  return showDialog(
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
              Text(
                titles[step],
                style: TextStyle(
                  fontSize: 16,
                  fontWeight: FontWeight.w700,
                  color: mac.label,
                ),
              ),
              const SizedBox(height: 12),
              ConstrainedBox(
                constraints: const BoxConstraints(minHeight: 300),
                child: switch (step) {
                  0 => _languageStep(mac),
                  1 => _rootStep(mac),
                  2 => _platformsStep(mac),
                  3 => _fillStep(mac),
                  _ => _loginStep(mac),
                },
              ),
              const SizedBox(height: 16),
              Row(
                children: [
                  for (var i = 0; i < stepCount; i++)
                    Container(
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
                      onTap: () => setState(() => step--),
                    ),
                    const SizedBox(width: 10),
                  ],
                  if (step < stepCount - 1) ...[
                    GlassButton(label: store.s.t('setup.skip'), onTap: _finish),
                    const SizedBox(width: 10),
                    GlassButton(
                      label: store.s.t('setup.next'),
                      prominent: true,
                      onTap: () => setState(() => step++),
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
                GestureDetector(
                  onTap: () => setState(() {
                    defaults.contains(p.id)
                        ? defaults.remove(p.id)
                        : defaults.add(p.id);
                  }),
                  child: Container(
                    width: 176,
                    padding: const EdgeInsets.fromLTRB(12, 10, 8, 10),
                    decoration: BoxDecoration(
                      color: mac.groupBg,
                      borderRadius: Radii.cardR,
                      border: Border.all(
                        color: defaults.contains(p.id)
                            ? mac.accentC
                            : mac.separator,
                        width: defaults.contains(p.id) ? 1.6 : 0.8,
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
        MacTextField(
          controller: engineCtl,
          placeholder: store.s.t('setup.enginePathHint'),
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
            for (final id in ids)
              Padding(
                padding: const EdgeInsets.fromLTRB(16, 10, 16, 10),
                child: Row(
                  children: [
                    PlatformAvatar(platformById[id]!, size: 28),
                    const SizedBox(width: 11),
                    Expanded(
                      child: Text(store.s.platformName(id), style: mac.body),
                    ),
                    Container(
                      width: 7,
                      height: 7,
                      decoration: BoxDecoration(
                        shape: BoxShape.circle,
                        color: loginColor(store.loginStatus(id)),
                      ),
                    ),
                    const SizedBox(width: 6),
                    Text(loginLabel(store, id), style: mac.caption),
                  ],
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
