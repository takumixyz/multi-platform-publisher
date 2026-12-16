import 'package:flutter/cupertino.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import 'detail.dart';
import 'glass.dart';
import 'logic.dart';
import 'login_state.dart';
import 'login_ui.dart';
import 'onboarding.dart';
import 'models.dart';
import 'sheets.dart';
import 'store.dart';
import 'theme.dart';
import 'workspace.dart';
import 'widgets.dart';

class HomePage extends StatefulWidget {
  final AppStore store;
  const HomePage({super.key, required this.store});
  @override
  State<HomePage> createState() => _HomePageState();
}

class _HomePageState extends State<HomePage> {
  AppStore get store => widget.store;
  bool _sidebarVisible = true;

  @override
  void initState() {
    super.initState();
    if (store.needsOnboarding) {
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (mounted) showOnboarding(context, store, firstRun: true);
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final mac = context.mac;
    return AnimatedBuilder(
      animation: store,
      builder: (context, _) {
        return CallbackShortcuts(
          bindings: {
            // Same shortcut on both platforms: Ctrl+S on Windows,
            // Cmd+S on macOS (meta is the Windows key on Windows,
            // so a single control+meta activator would need both).
            const SingleActivator(LogicalKeyboardKey.keyS, control: true): () =>
                setState(() => _sidebarVisible = !_sidebarVisible),
            const SingleActivator(LogicalKeyboardKey.keyS, meta: true): () =>
                setState(() => _sidebarVisible = !_sidebarVisible),
          },
          child: Focus(
            autofocus: true,
            child: Scaffold(
              body: Stack(
                children: [
                  // Solid neutral window background. No ambient gradient:
                  // glass over a tinted gradient read as frosted plastic.
                  Positioned.fill(
                    child: AnimatedContainer(
                      duration: context.motion(Motion.slow),
                      curve: Motion.curveInOut,
                      color: mac.windowBg,
                    ),
                  ),
                  Column(
                    children: [
                      _Toolbar(
                        store: store,
                        onToggleSidebar: () =>
                            setState(() => _sidebarVisible = !_sidebarVisible),
                      ),
                      Expanded(
                        child: LayoutBuilder(
                          builder: (context, c) {
                            // Crossing the breakpoint crossfades between
                            // the stacked and three-column layouts instead
                            // of snapping while the window resizes.
                            final narrow = c.maxWidth < 1112;
                            return FadeSlideSwitcher(
                              begin: Offset.zero,
                              expand: true,
                              child: narrow
                                  ? ListView(
                                      key: const ValueKey('narrow'),
                                      padding: const EdgeInsets.fromLTRB(
                                        12,
                                        4,
                                        12,
                                        12,
                                      ),
                                      children: [
                                        SizedBox(
                                          height: 320,
                                          child: _Sidebar(store: store),
                                        ),
                                        const SizedBox(height: 16),
                                        // Middle column flat on the base:
                                        // no card, no rounded clip.
                                        SizedBox(
                                          height: 560,
                                          child: _Middle(store: store),
                                        ),
                                        const SizedBox(height: 16),
                                        SizedBox(
                                          height: 720,
                                          child: PlatformDetail(store: store),
                                        ),
                                      ],
                                    )
                                  // Floating-card scheme (Moritz,
                                  // 2026-12-12): left and right columns
                                  // are floating rounded cards (panel
                                  // radius, 12 pt edge margin, hairline
                                  // + shadow) on the base; the middle
                                  // column sits flat directly on the
                                  // base — no card, no border.
                                  : Padding(
                                      key: const ValueKey('wide'),
                                      padding: const EdgeInsets.all(12),
                                      child: Row(
                                        crossAxisAlignment:
                                            CrossAxisAlignment.stretch,
                                        children: [
                                          AnimatedContainer(
                                            duration: context.motion(
                                              Motion.base,
                                            ),
                                            curve: Motion.curveInOut,
                                            width: _sidebarVisible ? 260 : 0,
                                            child: ClipRect(
                                              child: OverflowBox(
                                                minWidth: 260,
                                                maxWidth: 260,
                                                alignment: Alignment.topLeft,
                                                child: _sidebarVisible
                                                    ? _Sidebar(store: store)
                                                    : const SizedBox.shrink(),
                                              ),
                                            ),
                                          ),
                                          if (_sidebarVisible)
                                            const SizedBox(width: 12),
                                          SizedBox(
                                            width: 428,
                                            child: _Middle(store: store),
                                          ),
                                          const SizedBox(width: 12),
                                          Expanded(
                                            child: PlatformDetail(
                                              store: store,
                                            ),
                                          ),
                                        ],
                                      ),
                                    ),
                            );
                          },
                        ),
                      ),
                    ],
                  ),
                  Positioned.fill(
                    child: IgnorePointer(
                      child: AnimatedSwitcher(
                        duration: context.motion(Motion.base),
                        switchInCurve: Motion.curve,
                        switchOutCurve: Motion.curveExit,
                        transitionBuilder: (child, animation) => FadeTransition(
                          opacity: animation,
                          child: ScaleTransition(
                            scale: Tween<double>(
                              begin: 0.85,
                              end: 1,
                            ).animate(animation),
                            child: child,
                          ),
                        ),
                        child: store.loading
                            ? const Center(
                                key: ValueKey('loading'),
                                child: CupertinoActivityIndicator(radius: 16),
                              )
                            : const SizedBox.shrink(key: ValueKey('idle')),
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
  }
}

class _Toolbar extends StatelessWidget {
  final AppStore store;
  final VoidCallback onToggleSidebar;
  const _Toolbar({required this.store, required this.onToggleSidebar});
  @override
  Widget build(BuildContext context) {
    final mac = context.mac;
    return Container(
      height: 52,
      padding: const EdgeInsets.symmetric(horizontal: 16),
      decoration: BoxDecoration(
        border: Border(
          bottom: BorderSide(color: mac.separator, width: Radii.hairline),
        ),
      ),
      child: Row(
        children: [
          _ToolbarIcon(
            icon: CupertinoIcons.sidebar_left,
            label: store.s.t('episodes'),
            onTap: onToggleSidebar,
          ),
          const SizedBox(width: 10),
          const WorkbenchLogo(size: 28),
          const SizedBox(width: 10),
          Text(
            store.s.t('appName'),
            style: TextStyle(
              fontSize: 13,
              fontWeight: FontWeight.w600,
              color: mac.label,
            ),
          ),
          const Spacer(),
          // One glass group of monochrome icon buttons; the items
          // inside are fills, not glass (audit §7).
          LiquidGlass(
            radius: Radii.capsule,
            padding: const EdgeInsets.all(4),
            child: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                _ToolbarIcon(
                  icon: CupertinoIcons.clock,
                  label: store.s.t('history'),
                  onTap: () => showHistory(context, store),
                ),
                _ToolbarIcon(
                  icon: CupertinoIcons.gear_alt,
                  label: store.s.t('settings'),
                  onTap: () => showSettings(context, store),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

/// 28×28 toolbar icon button, 16 pt monochrome glyph, hover fill.
class _ToolbarIcon extends StatelessWidget {
  final IconData icon;
  final String label;
  final VoidCallback onTap;
  const _ToolbarIcon({
    required this.icon,
    required this.label,
    required this.onTap,
  });
  @override
  Widget build(BuildContext context) {
    final mac = context.mac;
    return Tooltip(
      message: label,
      waitDuration: const Duration(milliseconds: 500),
      child: Pressable(
        onTap: onTap,
        borderRadius: Radii.capsuleR,
        semanticLabel: label,
        child: SizedBox(
          width: 28,
          height: 28,
          child: Icon(icon, size: 16, color: mac.label),
        ),
      ),
    );
  }
}

/// Left column: floating rounded card (panel radius, hairline +
/// shadow) on the base, per the floating-card scheme.
class _Sidebar extends StatelessWidget {
  final AppStore store;
  const _Sidebar({required this.store});

  @override
  Widget build(BuildContext context) {
    final mac = context.mac;
    final rootName = store.exampleLoaded
        ? store.s.t('exampleData')
        : store.rootPath.trim().isEmpty
        ? store.s.t('notSelected')
        : store.rootPath
              .split(RegExp(r'[/\\]'))
              .lastWhere((s) => s.isNotEmpty, orElse: () => store.rootPath);
    return LiquidGlass(
      radius: Radii.panel,
      padding: EdgeInsets.zero,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(18, 16, 14, 12),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    Flexible(
                      child: Text(
                        store.s.t('root'),
                        style: mac.sectionHeader,
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                      ),
                    ),
                    const Spacer(),
                    _textBtn(
                      context,
                      store.s.t('refresh'),
                      () => store.reload(),
                    ),
                    const SizedBox(width: 12),
                    _textBtn(
                      context,
                      store.s.t('choose'),
                      () => _chooseRoot(context),
                    ),
                  ],
                ),
                const SizedBox(height: 8),
                Text(
                  rootName,
                  style: TextStyle(
                    fontSize: 13,
                    fontWeight: FontWeight.w600,
                    color: mac.label,
                  ),
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                ),
                const SizedBox(height: 2),
                Text(
                  store.exampleLoaded
                      ? store.s.t('exampleData')
                      : store.rootPath.trim().isEmpty
                      ? store.s.t('noFolderSelected')
                      : store.rootPath,
                  style: mac.mono,
                  maxLines: 2,
                  overflow: TextOverflow.ellipsis,
                ),
                if (store.loadError != null && store.episodes.isNotEmpty) ...[
                  const SizedBox(height: 6),
                  Text(
                    store.loadError!,
                    style: TextStyle(fontSize: 11, color: mac.orangeText),
                  ),
                ],
              ],
            ),
          ),
          Padding(
            padding: const EdgeInsets.fromLTRB(18, 6, 18, 8),
            child: Row(
              children: [Text(store.s.t('episodes'), style: mac.sectionHeader)],
            ),
          ),
          Expanded(
            child: store.episodes.isEmpty
                ? Padding(
                    padding: const EdgeInsets.fromLTRB(18, 4, 18, 10),
                    child: FadeSlideIn(
                      child: Text(
                        store.rootPath.trim().isEmpty && !store.exampleLoaded
                            ? store.s.t('episodesHintEmpty')
                            : store.s.t('noEpisodes'),
                        style: mac.caption,
                      ),
                    ),
                  )
                : ListView.builder(
                    padding: const EdgeInsets.fromLTRB(12, 0, 12, 12),
                    itemCount: store.episodes.length,
                    itemBuilder: (context, i) {
                      final ep = store.episodes[i];
                      final selected = ep.id == store.selectedEpisodeId;
                      return Padding(
                        key: ValueKey(ep.id),
                        padding: const EdgeInsets.only(bottom: 2),
                        child: Pressable(
                          onTap: () => store.selectEpisode(ep.id),
                          borderRadius: Radii.rowR,
                          hoverTint: !selected,
                          semanticLabel: ep.displayTitle,
                          child: AnimatedContainer(
                            duration: context.motion(Motion.base),
                            curve: Motion.curve,
                            padding: const EdgeInsets.fromLTRB(10, 8, 10, 8),
                            decoration: BoxDecoration(
                              // Platform list is the key pane (accent);
                              // episode selection is unemphasized
                              // neutral, no shadow (audit §5).
                              color: selected
                                  ? mac.selectionUnemphasized
                                  : Colors.transparent,
                              borderRadius: Radii.rowR,
                            ),
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Row(
                                  children: [
                                    Container(
                                      width: 6,
                                      height: 6,
                                      decoration: BoxDecoration(
                                        shape: BoxShape.circle,
                                        color: ep.videoName != null
                                            ? mac.greenC
                                            : mac.redC,
                                      ),
                                    ),
                                    const SizedBox(width: 7),
                                    Expanded(
                                      child: AnimatedDefaultTextStyle(
                                        duration: context.motion(Motion.base),
                                        curve: Motion.curve,
                                        style: TextStyle(
                                          fontSize: 13,
                                          height: 16 / 13,
                                          fontWeight: selected
                                              ? FontWeight.w600
                                              : FontWeight.w400,
                                          color: mac.label,
                                        ),
                                        child: Text(
                                          ep.displayTitle,
                                          maxLines: 1,
                                          overflow: TextOverflow.ellipsis,
                                        ),
                                      ),
                                    ),
                                  ],
                                ),
                                const SizedBox(height: 2),
                                Padding(
                                  padding: const EdgeInsets.only(left: 13),
                                  child: Text(
                                    [
                                      if (store.developerMode) 'id: ${ep.id}',
                                      ep.name,
                                      '${ep.mtime.month}/${ep.mtime.day} '
                                          '${ep.mtime.hour.toString().padLeft(2, '0')}:${ep.mtime.minute.toString().padLeft(2, '0')}',
                                      ep.videoName != null
                                          ? store.s.t('hasVideo')
                                          : store.s.t('noVideo'),
                                      if (ep.metaSource != null) ep.metaSource!,
                                      if (ep.meta['schedule'] != null)
                                        store.s.t('scheduledChip'),
                                    ].join(' · '),
                                    maxLines: 1,
                                    overflow: TextOverflow.ellipsis,
                                    style: TextStyle(
                                      fontSize: 11,
                                      height: 14 / 11,
                                      color: mac.secondary,
                                    ),
                                  ),
                                ),
                              ],
                            ),
                          ),
                        ),
                      );
                    },
                  ),
          ),
        ],
      ),
    );
  }

  Widget _textBtn(BuildContext context, String label, VoidCallback onTap) {
    final mac = context.mac;
    return Pressable(
      onTap: onTap,
      borderRadius: Radii.microR,
      semanticLabel: label,
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 6),
        child: Text(
          label,
          style: TextStyle(
            fontSize: 13,
            fontWeight: FontWeight.w400,
            color: mac.accentC,
          ),
        ),
      ),
    );
  }

  Future<void> _chooseRoot(BuildContext context) =>
      chooseWorkspaceFolder(context, store);
}

/// Middle column: sits directly on the base — no card, border or
/// shadow. Flat sections + hairlines; floating glass action bar.
class _Middle extends StatefulWidget {
  final AppStore store;
  const _Middle({required this.store});
  @override
  State<_Middle> createState() => _MiddleState();
}

class _MiddleState extends State<_Middle> {
  AppStore get store => widget.store;
  String? _shownEpisodeId;
  double _direction = 0;

  @override
  Widget build(BuildContext context) {
    final mac = context.mac;
    final ep = store.episode;
    final readiness = store.readiness;
    // Slide direction follows episode order in the sidebar.
    if (ep?.id != _shownEpisodeId) {
      final from = store.episodes.indexWhere((e) => e.id == _shownEpisodeId);
      final to = store.episodes.indexWhere((e) => e.id == ep?.id);
      _direction = (from < 0 || to < 0 || from == to)
          ? 0
          : (to > from ? 1 : -1);
      _shownEpisodeId = ep?.id;
    }
    return Stack(
      children: [
        FadeSlideSwitcher(
          expand: true,
          begin: Offset(0.02 * _direction, _direction == 0 ? 0.01 : 0),
          child: ListView(
            key: ValueKey(ep?.id ?? 'empty'),
            padding: const EdgeInsets.fromLTRB(20, 16, 20, 190),
            children: [
              if (ep == null)
                _emptyState(context)
              else ...[
                Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(ep.displayTitle, style: mac.largeTitle),
                          const SizedBox(height: 4),
                          Text(
                            store.developerMode
                                ? '${ep.path} · id: ${ep.id}'
                                : ep.path,
                            style: mac.mono,
                            maxLines: 1,
                            overflow: TextOverflow.ellipsis,
                          ),
                          if (ep.meta['error'] != null)
                            Text(
                              store.s.localizeError(ep.meta['error']),
                              style: TextStyle(
                                fontSize: 12,
                                color: mac.redText,
                              ),
                            ),
                        ],
                      ),
                    ),
                    const SizedBox(width: 8),
                    ConstrainedBox(
                      constraints: const BoxConstraints(maxWidth: 160),
                      child: GlassButton(
                        label: store.s.t('fileCheck'),
                        onTap: () => _validate(context),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 14),
                _assetCard(context, ep),
                const SizedBox(height: 20),
                Row(
                  children: [
                    Expanded(
                      child: Row(
                        children: [
                          Flexible(
                            child: Text(
                              store.s.t('platforms'),
                              style: mac.title,
                              maxLines: 1,
                              overflow: TextOverflow.ellipsis,
                            ),
                          ),
                          const SizedBox(width: 8),
                          FadeSlideSwitcher(
                            begin: const Offset(0, 0.3),
                            child: Text(
                              store.s.t('selectedCount', {
                                'n': store.included.length,
                              }),
                              key: ValueKey(store.included.length),
                              style: mac.caption,
                              maxLines: 1,
                              overflow: TextOverflow.ellipsis,
                            ),
                          ),
                        ],
                      ),
                    ),
                    const SizedBox(width: 8),
                    Pressable(
                      borderRadius: Radii.microR,
                      onTap: () {
                        store.selectAll(true);
                        final warn = store.loginWarnings;
                        if (warn.isNotEmpty) {
                          showLoginWarning(context, store, warn);
                        }
                      },
                      child: Padding(
                        padding: const EdgeInsets.symmetric(
                          horizontal: 6,
                          vertical: 8,
                        ),
                        child: Text(
                          store.s.t('selectAll'),
                          style: TextStyle(
                            fontSize: 13,
                            fontWeight: FontWeight.w400,
                            color: mac.accentC,
                          ),
                        ),
                      ),
                    ),
                    Text(' · ', style: mac.caption),
                    Pressable(
                      borderRadius: Radii.microR,
                      onTap: () => store.selectAll(false),
                      child: Padding(
                        padding: const EdgeInsets.symmetric(
                          horizontal: 6,
                          vertical: 8,
                        ),
                        child: Text(
                          store.s.t('clear'),
                          style: TextStyle(
                            fontSize: 13,
                            fontWeight: FontWeight.w400,
                            color: mac.accentC,
                          ),
                        ),
                      ),
                    ),
                  ],
                ),
                for (final group in ['cn', 'intl']) ...[
                  Padding(
                    padding: const EdgeInsets.fromLTRB(2, 16, 2, 8),
                    child: Row(
                      children: [
                        Text(
                          store.s.groupName(group),
                          style: mac.sectionHeader,
                        ),
                        const Spacer(),
                        Text(
                          platforms
                              .where((p) => p.group == group)
                              .length
                              .toString()
                              .padLeft(2, '0'),
                          style: mac.mono,
                        ),
                      ],
                    ),
                  ),
                  // Rows directly on the base; hairlines only.
                  Column(
                    children: [
                      for (final (i, p)
                          in platforms
                              .where((p) => p.group == group)
                              .indexed) ...[
                        if (i > 0)
                          Divider(
                            height: Radii.hairline,
                            thickness: Radii.hairline,
                            indent: 50,
                            endIndent: 10,
                            color: mac.separator,
                          ),
                        FadeSlideIn(
                          key: ValueKey(p.id),
                          index: i,
                          offset: const Offset(0, 8),
                          child: _platformRow(context, p, readiness[p.id]),
                        ),
                      ],
                    ],
                  ),
                ],
              ],
            ],
          ),
        ),
        if (ep != null)
          Positioned(
            left: 12,
            right: 12,
            bottom: 12,
            child: LiquidGlass(
              key: const ValueKey('actionbar'),
              radius: Radii.panel,
              padding: const EdgeInsets.fromLTRB(16, 14, 16, 16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                mainAxisSize: MainAxisSize.min,
                children: [
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      Flexible(
                        child: MacSegmented(
                          labels: [store.s.t('parallel'), store.s.t('serial')],
                          index: store.parallel ? 0 : 1,
                          onChanged: (i) => store.setParallel(i == 0),
                        ),
                      ),
                      const SizedBox(width: 12),
                      Row(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          Text(store.s.t('log'), style: mac.body),
                          const SizedBox(width: 8),
                          MacSwitch(
                            value: store.debugLog,
                            onChanged: store.setDebugLog,
                          ),
                        ],
                      ),
                    ],
                  ),
                  const SizedBox(height: 10),
                  Text(
                    ep.meta['schedule'] != null
                        ? store.s.t('scheduledAt', {
                            'time': ep.meta['schedule'],
                          })
                        : store.s.t('noSchedule'),
                    style: mac.caption,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                  ),
                  const SizedBox(height: 12),
                  Row(
                    children: [
                      Expanded(
                        flex: 3,
                        child: GlassButton(
                          label: store.s.t('fill'),
                          prominent: true,
                          onTap: store.included.isEmpty
                              ? null
                              : () async {
                                  final warn = store.loginWarnings;
                                  if (warn.isNotEmpty) {
                                    final go = await showLoginWarning(
                                      context,
                                      store,
                                      warn,
                                      fillGate: true,
                                    );
                                    if (!go || !context.mounted) return;
                                  }
                                  var sheetOpened = false;
                                  await store.runFill(
                                    onStarted: () {
                                      if (context.mounted && !sheetOpened) {
                                        sheetOpened = true;
                                        showProgress(context, store);
                                      }
                                    },
                                  );
                                  if (!sheetOpened && context.mounted) {
                                    showProgress(context, store);
                                  }
                                },
                        ),
                      ),
                      const SizedBox(width: 8),
                      Flexible(
                        flex: 2,
                        child: GlassButton(
                          label: store.s.t('loginStatus'),
                          onTap: () async {
                            if (store.included.isEmpty) {
                              showToast(
                                context,
                                store.s.t('selectPlatformFirst'),
                                error: true,
                              );
                              return;
                            }
                            await runLoginCheck(
                              context,
                              store,
                              store.included.toList(),
                            );
                          },
                        ),
                      ),
                      const SizedBox(width: 8),
                      Flexible(
                        flex: 2,
                        child: GlassButton(
                          label: store.s.t('publishLinks'),
                          onTap: () => showLinks(context, store),
                        ),
                      ),
                    ],
                  ),
                ],
              ),
            ),
          ),
      ],
    );
  }

  Widget _emptyState(BuildContext context) {
    final mac = context.mac;
    final hasRoot = store.rootPath.trim().isNotEmpty;
    // Staggered entrance: title, guidance, then actions.
    return Padding(
      padding: const EdgeInsets.fromLTRB(6, 48, 6, 0),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          FadeSlideIn(
            index: 0,
            offset: const Offset(0, 14),
            child: Text(
              store.s.t(hasRoot ? 'noEpisodesTitle' : 'noRootTitle'),
              style: mac.largeTitle,
            ),
          ),
          const SizedBox(height: 10),
          FadeSlideIn(
            index: 1,
            offset: const Offset(0, 14),
            child: Text(
              store.s.t('folderConvention'),
              style: mac.bodySecondary,
            ),
          ),
          if (!store.fs.isDesktop) ...[
            const SizedBox(height: 6),
            FadeSlideIn(
              index: 2,
              offset: const Offset(0, 14),
              child: Text(store.s.t('webNoFolder'), style: mac.bodySecondary),
            ),
          ],
          const SizedBox(height: 22),
          FadeSlideIn(
            index: 3,
            offset: const Offset(0, 14),
            child: Row(
              children: [
                if (store.fs.isDesktop)
                  GlassButton(
                    label: store.s.t('chooseRoot'),
                    prominent: true,
                    onTap: () => _Sidebar(store: store)._chooseRoot(context),
                  ),
                if (store.fs.isDesktop) const SizedBox(width: 16),
                Pressable(
                  onTap: () => store.loadExample(),
                  borderRadius: Radii.microR,
                  child: Padding(
                    padding: const EdgeInsets.symmetric(
                      horizontal: 10,
                      vertical: 8,
                    ),
                    child: Text(
                      store.s.t('loadExample'),
                      style: TextStyle(
                        fontSize: 13,
                        fontWeight: FontWeight.w400,
                        color: mac.accentC,
                      ),
                    ),
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _assetCard(BuildContext context, Episode ep) {
    final mac = context.mac;
    final tags = cleanTags(ep.meta['tags']);
    final decl = (ep.meta['declarations'] as Map?) ?? const {};
    return Container(
      padding: const EdgeInsets.fromLTRB(2, 2, 2, 18),
      decoration: BoxDecoration(
        border: Border(
          bottom: BorderSide(color: mac.separator, width: Radii.hairline),
        ),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Container(
                width: 38,
                height: 38,
                decoration: BoxDecoration(
                  borderRadius: BorderRadius.circular(Radii.icon(38)),
                  color: mac.fillSecondary,
                ),
                child: Icon(
                  CupertinoIcons.play_rectangle_fill,
                  size: 19,
                  color: mac.secondary,
                ),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      ep.videoName ?? store.s.t('noVideo'),
                      style: mac.headline,
                    ),
                    Text(
                      ep.videoName == null
                          ? store.s.t('noVideoFile')
                          : fmtSize(ep.videoSize),
                      style: mac.caption,
                    ),
                  ],
                ),
              ),
              if (ep.metaSource != null)
                Container(
                  padding: const EdgeInsets.symmetric(
                    horizontal: 9,
                    vertical: 3,
                  ),
                  decoration: BoxDecoration(
                    color: mac.fillTertiary,
                    borderRadius: Radii.capsuleR,
                  ),
                  child: Text(ep.metaSource!, style: mac.mono),
                ),
            ],
          ),
          const SizedBox(height: 14),
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(store.s.t('copySection'), style: mac.caption),
                    const SizedBox(height: 7),
                    Wrap(
                      spacing: 6,
                      runSpacing: 6,
                      children: [
                        for (final (i, t) in tags.indexed)
                          FadeSlideIn(
                            key: ValueKey(t),
                            index: i,
                            offset: const Offset(0, 6),
                            child: Container(
                              padding: const EdgeInsets.symmetric(
                                horizontal: 9,
                                vertical: 3.5,
                              ),
                              decoration: BoxDecoration(
                                color: mac.accentC.withValues(
                                  alpha: mac.dark ? 0.3 : 0.12,
                                ),
                                borderRadius: Radii.capsuleR,
                              ),
                              child: Text(
                                '#$t',
                                style: TextStyle(
                                  fontSize: 12,
                                  fontWeight: FontWeight.w400,
                                  color: mac.label,
                                ),
                              ),
                            ),
                          ),
                        if (tags.isEmpty)
                          Text(store.s.t('noTags'), style: mac.caption),
                      ],
                    ),
                    const SizedBox(height: 9),
                    Text(
                      [
                        if (decl['original'] == true) store.s.t('original'),
                        if (decl['ai_generated'] == true)
                          store.s.t('aiGenerated'),
                        if ('${ep.meta['category'] ?? ''}'.isNotEmpty)
                          store.s.t('categoryPrefix', {
                            'name': store.s.categoryLabel(
                              '${ep.meta['category']}',
                            ),
                          }),
                      ].join(' · '),
                      style: mac.caption,
                    ),
                  ],
                ),
              ),
              const SizedBox(width: 12),
              ConstrainedBox(
                constraints: const BoxConstraints(maxWidth: 235),
                child: CoverStrip(episode: ep, s: store.s),
              ),
            ],
          ),
        ],
      ),
    );
  }

  Widget _platformRow(
    BuildContext context,
    PlatformDef p,
    Readiness? readiness,
  ) {
    final mac = context.mac;
    final selected = store.selectedPlatformId == p.id;
    final included = store.included.contains(p.id);
    final dirty = store.isDirty(p.id);
    // Key pane: full-accent selection, white label, no tile behind
    // the glyph. One trailing status; login state lives in detail.
    return Pressable(
      onTap: () => store.selectPlatform(p.id),
      borderRadius: Radii.rowR,
      hoverTint: !selected,
      focusRingColor: selected ? Colors.white.withValues(alpha: 0.95) : null,
      semanticLabel: store.s.platformName(p.id),
      child: AnimatedContainer(
        duration: context.motion(Motion.base),
        curve: Motion.curve,
        padding: const EdgeInsets.fromLTRB(10, 8, 4, 8),
        decoration: BoxDecoration(
          color: selected ? mac.accentC : Colors.transparent,
          borderRadius: Radii.rowR,
        ),
        child: Row(
          children: [
            PlatformAvatar(
              p,
              size: 28,
              dimmed: !included && !selected,
              onAccent: selected,
            ),
            const SizedBox(width: 12),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      Flexible(
                        child: AnimatedDefaultTextStyle(
                          duration: context.motion(Motion.base),
                          curve: Motion.curve,
                          style: TextStyle(
                            fontSize: 13,
                            height: 16 / 13,
                            fontWeight: selected
                                ? FontWeight.w600
                                : FontWeight.w400,
                            color: selected ? Colors.white : mac.label,
                          ),
                          child: Text(
                            store.s.platformName(p.id),
                            maxLines: 1,
                            overflow: TextOverflow.ellipsis,
                          ),
                        ),
                      ),
                      if (dirty) ...[
                        const SizedBox(width: 6),
                        Container(
                          width: 6,
                          height: 6,
                          decoration: BoxDecoration(
                            shape: BoxShape.circle,
                            color: selected ? Colors.white : mac.orangeC,
                          ),
                        ),
                      ],
                      const SizedBox(width: 8),
                      Flexible(
                        child: Text(
                          [
                            if (store.developerMode) p.id,
                            _coverHint(p),
                            if (_limitHint(p).isNotEmpty) _limitHint(p),
                            if (readiness?.customized == true)
                              store.s.t('customCopy'),
                          ].join(' · '),
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: TextStyle(
                            fontSize: 11,
                            height: 14 / 11,
                            color: selected
                                ? Colors.white.withValues(alpha: 0.85)
                                : mac.secondary,
                          ),
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 1),
                  AnimatedDefaultTextStyle(
                    duration: context.motion(Motion.base),
                    curve: Motion.curve,
                    style: TextStyle(
                      fontSize: 12,
                      height: 15 / 12,
                      color: selected
                          ? Colors.white.withValues(alpha: 0.9)
                          : mac.secondary,
                    ),
                    child: Text(
                      readiness?.preview ?? '',
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                    ),
                  ),
                ],
              ),
            ),
            const SizedBox(width: 8),
            ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 112),
              child: Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  AnimatedContainer(
                    duration: context.motion(Motion.base),
                    curve: Motion.curve,
                    width: 6,
                    height: 6,
                    decoration: BoxDecoration(
                      shape: BoxShape.circle,
                      color: selected
                          ? Colors.white
                          : readiness?.ready == true
                          ? mac.greenC
                          : mac.redC,
                    ),
                  ),
                  const SizedBox(width: 5),
                  Flexible(
                    child: Text(
                      readiness?.ready == true
                          ? store.s.t('ready')
                          : (readiness == null || readiness.issues.isEmpty
                                ? store.s.t('needsAttention')
                                : store.s.t(
                                    readiness.issues.first.step.labelKey,
                                    readiness.issues.first.step.labelParams,
                                  )),
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: TextStyle(
                        fontSize: 12,
                        height: 15 / 12,
                        color: selected ? Colors.white : mac.secondary,
                      ),
                    ),
                  ),
                ],
              ),
            ),
            MacCheck(
              value: included,
              onTap: () {
                final adding = !included;
                store.toggleIncluded(p.id);
                if (adding &&
                    store.loginStatus(p.id) != LoginStatus.confirmed) {
                  showLoginWarning(context, store, [p.id]);
                }
              },
            ),
          ],
        ),
      ),
    );
  }

  String _coverHint(PlatformDef p) => p.covers.isEmpty
      ? store.s.t('noCover')
      : store.s.t('coverHint', {
          'ratios': p.covers.map((r) => r.replaceAll('x', ':')).join('+'),
        });

  String _limitHint(PlatformDef p) => p.titleLimit > 0
      ? store.s.t('titleLimitHint', {'n': p.titleLimit})
      : (p.bodyLimit > 0 ? store.s.t('bodyLimitHint', {'n': p.bodyLimit}) : '');

  void _validate(BuildContext context) {
    final ep = store.episode;
    if (ep == null) return;
    final readiness = store.readiness;
    final problems = <String>[];
    if (ep.videoName == null) problems.add(store.s.t('noVideoFile'));
    for (final ratio in ['4x3', '3x4', '16x9']) {
      if (ep.covers[ratio] == null)
        problems.add(store.s.t('missingCoverFile', {'ratio': ratio}));
    }
    if (ep.metaSource == null) problems.add(store.s.t('noMetadata'));
    if (ep.meta['error'] != null)
      problems.add(store.s.localizeError(ep.meta['error']));
    final notReady = readiness.values.where((r) => !r.ready).length;
    showGlassDialog(
      context: context,
      builder: (context) {
        final mac = context.mac;
        return GlassSheet(
          title: store.s.t('fileCheck'),
          width: 560,
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(ep.path, style: mac.mono),
              const SizedBox(height: 14),
              GroupedSection(
                children: [
                  for (final (i, row) in <Widget>[
                    _checkRow(
                      context,
                      ep.videoName != null,
                      store.s.t('videoFile'),
                      ep.videoName ?? store.s.t('noVideoExt'),
                    ),
                    for (final ratio in [
                      '4x3',
                      '3x4',
                      '16x9',
                      if (ep.covers['6x7'] != null) '6x7',
                    ])
                      _checkRow(
                        context,
                        ep.covers[ratio] != null,
                        store.s.t('coverRatio', {
                          'ratio': ratio.replaceAll('x', ':'),
                        }),
                        ep.covers[ratio] ??
                            store.s.t('missingCoverFile', {'ratio': ratio}),
                      ),
                    _checkRow(
                      context,
                      ep.metaSource != null && ep.meta['error'] == null,
                      store.s.t('metadata'),
                      ep.meta['error'] != null
                          ? store.s.localizeError(ep.meta['error'])
                          : ep.metaSource ?? store.s.t('noMetadata'),
                    ),
                    _checkRow(
                      context,
                      notReady == 0,
                      store.s.t('platformStatus'),
                      notReady == 0
                          ? store.s.t('allReady')
                          : store.s.t('nNeedsAttention', {'n': notReady}),
                    ),
                  ].indexed)
                    FadeSlideIn(
                      index: i,
                      offset: const Offset(0, 6),
                      child: row,
                    ),
                ],
              ),
              if (problems.isEmpty) ...[
                const SizedBox(height: 14),
                Text(
                  store.s.t('checkCrop'),
                  style: TextStyle(
                    fontSize: 13,
                    fontWeight: FontWeight.w400,
                    color: mac.greenText,
                  ),
                ),
              ],
            ],
          ),
        );
      },
    );
  }

  Widget _checkRow(BuildContext context, bool ok, String label, String detail) {
    final mac = context.mac;
    return Padding(
      padding: const EdgeInsets.fromLTRB(16, 11, 16, 11),
      child: Row(
        children: [
          Icon(
            ok
                ? CupertinoIcons.check_mark_circled_solid
                : CupertinoIcons.exclamationmark_circle_fill,
            size: 18,
            color: ok ? mac.greenC : mac.orangeC,
          ),
          const SizedBox(width: 11),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(label, style: mac.body),
                Text(detail, style: mac.caption),
              ],
            ),
          ),
        ],
      ),
    );
  }
}
