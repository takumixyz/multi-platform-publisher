import 'package:flutter/cupertino.dart';
import 'package:flutter/material.dart';

import 'fs_bridge.dart';
import 'glass.dart';
import 'l10n.dart';
import 'sheets.dart' show GlassSheet;
import 'store.dart';
import 'theme.dart';
import 'widgets.dart';

/// Settings → Uninstall / Remove data. Always visible (not gated by
/// Diagnostics/Developer modes). Inventory and rules live in
/// docs/uninstall.md; gating is [planRemoval] with
/// [defaultKeepUserData] — the keep-data checkbox starts checked
/// and only unchecking it enables a full wipe. Episode folders are
/// never touched.
class UninstallSettingsSection extends StatefulWidget {
  final AppStore store;
  const UninstallSettingsSection({super.key, required this.store});
  @override
  State<UninstallSettingsSection> createState() =>
      _UninstallSettingsSectionState();
}

class _UninstallSettingsSectionState extends State<UninstallSettingsSection> {
  AppStore get store => widget.store;
  S get s => store.s;
  Future<List<DataLocation>>? _locations;
  String _lastRoot = '';
  bool _busy = false;

  @override
  void initState() {
    super.initState();
    _refresh();
  }

  @override
  void didUpdateWidget(UninstallSettingsSection oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.store != widget.store || _lastRoot != store.rootPath) {
      _refresh();
    }
  }

  void _refresh() {
    _lastRoot = store.rootPath;
    _locations = store.fs.dataLocations(rootPath: store.rootPath);
  }

  void _report(RemovalResult result, String okKey) {
    if (!mounted) return;
    if (result.ok) {
      showToast(context, s.t(okKey), success: true);
    } else {
      showToast(
        context,
        s.t('uninstall.failed', {'paths': result.failures.keys.join(', ')}),
        error: true,
      );
    }
    setState(_refresh);
  }

  Future<void> _clearCaches() async {
    setState(() => _busy = true);
    final result = await store.clearCachesAndLogs();
    if (mounted) setState(() => _busy = false);
    _report(result, 'uninstall.clearedCaches');
  }

  Future<void> _confirmDelete() async {
    final keep = await showGlassDialog<bool>(
      context: context,
      builder: (_) => _DeleteDataSheet(store: store),
    );
    if (keep == null || !mounted) return;
    setState(() => _busy = true);
    final result = await store.removeAppData(keepUserData: keep);
    if (mounted) setState(() => _busy = false);
    _report(result, keep ? 'uninstall.doneKeep' : 'uninstall.doneWipe');
  }

  @override
  Widget build(BuildContext context) {
    final mac = context.mac;
    return GroupedSection(
      header: s.t('uninstall.section'),
      children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(16, 13, 16, 13),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(s.t('uninstall.intro'), style: mac.caption),
              const SizedBox(height: 12),
              Text(s.t('uninstall.locations'), style: mac.headline),
              const SizedBox(height: 8),
              FutureBuilder<List<DataLocation>>(
                future: _locations,
                builder: (context, snap) {
                  final locations = snap.data ?? const <DataLocation>[];
                  return Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      for (final loc in locations)
                        Padding(
                          padding: const EdgeInsets.symmetric(vertical: 2),
                          child: Row(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Expanded(
                                child: SelectableText(
                                  loc.path,
                                  style: mac.mono,
                                ),
                              ),
                              const SizedBox(width: 8),
                              Text(
                                s.t(
                                  loc.exists
                                      ? 'uninstall.exists'
                                      : 'uninstall.missing',
                                ),
                                style: mac.caption,
                              ),
                            ],
                          ),
                        ),
                    ],
                  );
                },
              ),
              const SizedBox(height: 14),
              Text(s.t('uninstall.clearCaches'), style: mac.body),
              const SizedBox(height: 2),
              Text(s.t('uninstall.clearCachesSub'), style: mac.caption),
              const SizedBox(height: 10),
              GlassButton(
                label: s.t('uninstall.clearCaches'),
                icon: CupertinoIcons.trash,
                onTap: _busy ? null : _clearCaches,
              ),
              const SizedBox(height: 16),
              Text(s.t('uninstall.deleteData'), style: mac.body),
              const SizedBox(height: 2),
              Text(s.t('uninstall.deleteDataSub'), style: mac.caption),
              const SizedBox(height: 10),
              GlassButton(
                label: s.t('uninstall.deleteData'),
                icon: CupertinoIcons.exclamationmark_triangle,
                destructive: true,
                onTap: _busy ? null : _confirmDelete,
              ),
              const SizedBox(height: 16),
              Text(s.t('uninstall.guideTitle'), style: mac.headline),
              const SizedBox(height: 6),
              Text(s.t('uninstall.guideWindows'), style: mac.caption),
              const SizedBox(height: 4),
              Text(s.t('uninstall.guideMacos'), style: mac.caption),
              const SizedBox(height: 4),
              Text(s.t('uninstall.guideLinux'), style: mac.caption),
            ],
          ),
        ),
      ],
    );
  }
}

/// Confirmation for Delete app data. Returns the keep-user-data
/// choice, or null when cancelled. The checkbox starts checked
/// ([defaultKeepUserData]); unchecking switches the body to the
/// full-wipe warning and the confirm button to destructive.
class _DeleteDataSheet extends StatefulWidget {
  final AppStore store;
  const _DeleteDataSheet({required this.store});
  @override
  State<_DeleteDataSheet> createState() => _DeleteDataSheetState();
}

class _DeleteDataSheetState extends State<_DeleteDataSheet> {
  bool _keepUserData = defaultKeepUserData;

  @override
  Widget build(BuildContext context) {
    final mac = context.mac;
    final s = widget.store.s;
    return GlassSheet(
      title: s.t('uninstall.confirmTitle'),
      width: 520,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(s.t('uninstall.intro'), style: mac.bodySecondary),
          const SizedBox(height: 16),
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              MacCheck(
                value: _keepUserData,
                onTap: () => setState(() => _keepUserData = !_keepUserData),
              ),
              const SizedBox(width: 4),
              Expanded(
                child: GestureDetector(
                  onTap: () => setState(() => _keepUserData = !_keepUserData),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(s.t('uninstall.keepData'), style: mac.body),
                      const SizedBox(height: 2),
                      Text(
                        _keepUserData
                            ? s.t('uninstall.keepDataSub')
                            : s.t('uninstall.wipeWarning'),
                        style: _keepUserData
                            ? mac.caption
                            : TextStyle(fontSize: 12, color: mac.redText),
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
                onTap: () => Navigator.of(context).pop(),
              ),
              const SizedBox(width: 8),
              GlassButton(
                label: s.t(
                  _keepUserData
                      ? 'uninstall.confirmKeep'
                      : 'uninstall.confirmWipe',
                ),
                destructive: !_keepUserData,
                prominent: _keepUserData,
                onTap: () => Navigator.of(context).pop(_keepUserData),
              ),
            ],
          ),
        ],
      ),
    );
  }
}
