import 'package:flutter/cupertino.dart';
import 'package:flutter/material.dart';

import 'fs_bridge.dart';
import 'glass.dart';
import 'sheets.dart' show GlassSheet;
import 'store.dart';
import 'theme.dart';
import 'widgets.dart';

/// Workspace (root) folder switching. Settings shows the current
/// folder with a Change button; picking a different folder asks
/// whether to migrate the previous folder's data — the checkbox
/// starts checked ([defaultMigrateWorkspaceData]) and the user can
/// uncheck it to switch only. Migration copies (episode folders +
/// history), never moves or overwrites; see
/// [FsBridge.migrateWorkspace]. Cancelling the dialog changes
/// nothing.

/// Settings → Workspace folder section.
class WorkspaceSettingsSection extends StatelessWidget {
  final AppStore store;
  const WorkspaceSettingsSection({super.key, required this.store});

  @override
  Widget build(BuildContext context) {
    final mac = context.mac;
    final s = store.s;
    final root = store.rootPath.trim();
    return GroupedSection(
      header: s.t('workspace.title'),
      children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(16, 13, 16, 13),
          child: Row(
            children: [
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(s.t('workspace.current'), style: mac.body),
                    const SizedBox(height: 2),
                    Text(
                      root.isEmpty ? s.t('workspace.none') : root,
                      style: mac.caption,
                      maxLines: 2,
                      overflow: TextOverflow.ellipsis,
                    ),
                  ],
                ),
              ),
              const SizedBox(width: 12),
              GlassButton(
                label: s.t('workspace.change'),
                onTap: store.workspaceSwitching
                    ? null
                    : () => chooseWorkspaceFolder(context, store),
              ),
            ],
          ),
        ),
      ],
    );
  }
}

/// Pick a new workspace folder (folder picker on desktop, path
/// entry otherwise), then confirm the switch. Shared by Settings
/// and the sidebar root row.
Future<void> chooseWorkspaceFolder(
  BuildContext context,
  AppStore store,
) async {
  if (store.workspaceSwitching) return;
  String? picked;
  if (store.fs.isDesktop) {
    picked = await store.fs.pickFolder(store.s.t('chooseRoot'));
    if (picked == null || picked.isEmpty) return;
  } else {
    if (!context.mounted) return;
    picked = await _enterPath(context, store);
    if (picked == null || picked.isEmpty) return;
  }
  if (!context.mounted) return;
  await confirmWorkspaceSwitch(context, store, picked);
}

Future<String?> _enterPath(BuildContext context, AppStore store) {
  return showGlassDialog<String>(
    context: context,
    builder: (_) => _EnterPathSheet(store: store),
  );
}

class _EnterPathSheet extends StatefulWidget {
  final AppStore store;
  const _EnterPathSheet({required this.store});
  @override
  State<_EnterPathSheet> createState() => _EnterPathSheetState();
}

class _EnterPathSheetState extends State<_EnterPathSheet> {
  late final TextEditingController _controller = TextEditingController(
    text: widget.store.rootPath,
  );

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  void _confirm() => Navigator.of(context).pop(_controller.text.trim());

  @override
  Widget build(BuildContext context) {
    final mac = context.mac;
    final store = widget.store;
    return GlassSheet(
      title: store.s.t('chooseRoot'),
      width: 560,
      onEnter: _confirm,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            store.fs.isDesktop
                ? store.s.t('enterPath')
                : store.s.t('webNoFolder'),
            style: mac.caption,
          ),
          const SizedBox(height: 14),
          MacTextField(
            controller: _controller,
            placeholder: store.s.t('pathPlaceholder'),
            onSubmitted: (_) => _confirm(),
          ),
          const SizedBox(height: 16),
          Row(
            mainAxisAlignment: MainAxisAlignment.end,
            children: [
              GlassButton(
                label: store.s.t('cancel'),
                onTap: () => Navigator.of(context).pop(),
              ),
              const SizedBox(width: 8),
              GlassButton(
                label: store.s.t('ok'),
                prominent: true,
                onTap: _confirm,
              ),
            ],
          ),
        ],
      ),
    );
  }
}

/// Confirm switching to [next]. With no previous folder (or the
/// same folder) there is nothing to migrate, so the switch happens
/// directly; otherwise the migrate dialog decides. Returns true
/// when the switch happened.
Future<bool> confirmWorkspaceSwitch(
  BuildContext context,
  AppStore store,
  String next,
) async {
  if (store.workspaceSwitching) return false;
  final s = store.s;
  final prev = normalizeWorkspacePath(
    store.rootPath,
    isWindows: store.fs.isWindows,
  );
  final target = normalizeWorkspacePath(next, isWindows: store.fs.isWindows);
  if (target.isEmpty || target == prev) return false;

  var migrate = false;
  if (prev.isNotEmpty && store.fs.isDesktop) {
    final choice = await showGlassDialog<bool>(
      context: context,
      builder: (_) => _SwitchWorkspaceSheet(store: store, from: prev, to: target),
    );
    if (choice == null) return false; // cancelled: no change
    migrate = choice;
  }
  if (!context.mounted || store.workspaceSwitching) return false;
  try {
    final result = await store.switchRoot(target, migrate: migrate);
    if (!context.mounted) return true;
    if (result == null) {
      showToast(context, s.t('switched'), success: true);
    } else {
      final parts = <String>[
        s.t('workspace.switchedMigrated', {
          'episodes': result.copiedEpisodes,
          'files': result.copiedFiles,
        }),
        if (result.skipped.isNotEmpty)
          s.t('workspace.migrateSkipped', {'n': result.skipped.length}),
        if (result.failures.isNotEmpty)
          s.t('workspace.migrateFailed', {'n': result.failures.length}),
      ];
      showToast(
        context,
        parts.join(' '),
        success: result.ok,
        error: !result.ok,
      );
    }
    return true;
  } catch (e) {
    if (context.mounted) {
      showToast(context, s.localizeError(e), error: true);
    }
    return false;
  }
}

/// Switch confirmation. Returns the migrate choice, or null when
/// cancelled. The checkbox starts checked
/// ([defaultMigrateWorkspaceData]); unchecking switches only and
/// leaves the previous folder untouched.
class _SwitchWorkspaceSheet extends StatefulWidget {
  final AppStore store;
  final String from;
  final String to;
  const _SwitchWorkspaceSheet({
    required this.store,
    required this.from,
    required this.to,
  });
  @override
  State<_SwitchWorkspaceSheet> createState() => _SwitchWorkspaceSheetState();
}

class _SwitchWorkspaceSheetState extends State<_SwitchWorkspaceSheet> {
  bool _migrate = defaultMigrateWorkspaceData;
  bool _submitting = false;

  void _finish(bool? result) {
    if (_submitting) return;
    _submitting = true;
    Navigator.of(context).pop(result);
  }

  @override
  Widget build(BuildContext context) {
    final mac = context.mac;
    final s = widget.store.s;
    return GlassSheet(
      title: s.t('workspace.switchTitle'),
      width: 520,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            s.t('workspace.switchIntro', {'to': widget.to}),
            style: mac.bodySecondary,
          ),
          const SizedBox(height: 16),
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              MacCheck(
                value: _migrate,
                onTap: () => setState(() => _migrate = !_migrate),
              ),
              const SizedBox(width: 4),
              Expanded(
                child: GestureDetector(
                  onTap: () => setState(() => _migrate = !_migrate),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(s.t('workspace.migrate'), style: mac.body),
                      const SizedBox(height: 2),
                      AnimatedSwitcher(
                        duration: context.motion(Motion.base),
                        switchInCurve: Motion.curve,
                        switchOutCurve: Motion.curveExit,
                        child: Text(
                          _migrate
                              ? s.t('workspace.migrateSub', {
                                  'from': widget.from,
                                })
                              : s.t('workspace.noMigrateSub'),
                          key: ValueKey(_migrate),
                          style: mac.caption,
                        ),
                      ),
                    ],
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 18),
          Row(
            mainAxisAlignment: MainAxisAlignment.end,
            children: [
              GlassButton(
                label: s.t('cancel'),
                onTap: () => _finish(null),
              ),
              const SizedBox(width: 8),
              GlassButton(
                label: s.t('workspace.switchConfirm'),
                prominent: true,
                onTap: () => _finish(_migrate),
              ),
            ],
          ),
        ],
      ),
    );
  }
}
