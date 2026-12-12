import 'package:flutter/cupertino.dart';
import 'package:flutter/material.dart';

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
import 'widgets.dart';

class HomePage extends StatefulWidget {
  final AppStore store;
  const HomePage({super.key, required this.store});
  @override
  State<HomePage> createState() => _HomePageState();
}

class _HomePageState extends State<HomePage> {
  AppStore get store => widget.store;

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
        return Scaffold(
          body: Stack(
            children: [
              // Ambient backdrop the glass refracts.
              Positioned.fill(
                child: DecoratedBox(
                  decoration: BoxDecoration(
                    gradient: LinearGradient(
                      begin: Alignment.topLeft,
                      end: Alignment.bottomRight,
                      colors: mac.ambient,
                      stops: const [0, 0.55, 1],
                    ),
                  ),
                ),
              ),
              Column(
                children: [
                  _Toolbar(store: store),
                  Expanded(
                    child: LayoutBuilder(
                      builder: (context, c) {
                        if (c.maxWidth < 1080) {
                          return ListView(
                            padding: const EdgeInsets.fromLTRB(12, 4, 12, 12),
                            children: [
                              SizedBox(
                                height: 320,
                                child: _Sidebar(store: store),
                              ),
                              const SizedBox(height: 16),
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
                          );
                        }
                        // Base: middle column sits directly on it;
                        // left/right are identical floating rounded cards.
                        return Padding(
                          padding: const EdgeInsets.fromLTRB(12, 4, 12, 12),
                          child: Row(
                            crossAxisAlignment: CrossAxisAlignment.stretch,
                            children: [
                              SizedBox(
                                width: 282,
                                child: _Sidebar(store: store),
                              ),
                              const SizedBox(width: 16),
                              SizedBox(
                                width: 428,
                                child: _Middle(store: store),
                              ),
                              const SizedBox(width: 16),
                              Expanded(child: PlatformDetail(store: store)),
                            ],
                          ),
                        );
                      },
                    ),
                  ),
                ],
              ),
              if (store.loading)
                const Center(child: CupertinoActivityIndicator(radius: 16)),
            ],
          ),
        );
      },
    );
  }
}

class _Toolbar extends StatelessWidget {
  final AppStore store;
  const _Toolbar({required this.store});
  @override
  Widget build(BuildContext context) {
    final mac = context.mac;
    return Container(
      height: 58,
      padding: const EdgeInsets.symmetric(horizontal: 16),
      child: Row(
        children: [
          const WorkbenchLogo(size: 34),
          const SizedBox(width: 11),
          Column(
            mainAxisAlignment: MainAxisAlignment.center,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                store.s.t('appName'),
                style: TextStyle(
                  fontSize: 14.5,
                  fontWeight: FontWeight.w700,
                  color: mac.label,
                ),
              ),
            ],
          ),
          const Spacer(),
          Row(
            children: [
              LiquidGlass(
                radius: Radii.capsule,
                interactive: true,
                onTap: () => showSettings(context, store),
                padding: const EdgeInsets.all(8),
                child: Icon(
                  CupertinoIcons.gear_alt,
                  size: 18,
                  color: mac.label,
                ),
              ),
            ],
          ),
        ],
      ),
    );
  }
}

/// Left column: floating rounded glass card on the base.
/// Radius/margin/shadow identical to the right card (Radii.panel).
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
              .where((s) => s.isNotEmpty)
              .last;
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
                    fontSize: 15,
                    fontWeight: FontWeight.w700,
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
                    style: const TextStyle(fontSize: 11.5, color: Mac.orange),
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
                    child: Text(
                      store.rootPath.trim().isEmpty && !store.exampleLoaded
                          ? store.s.t('episodesHintEmpty')
                          : store.s.t('noEpisodes'),
                      style: mac.caption,
                    ),
                  )
                : ListView.builder(
                    padding: const EdgeInsets.fromLTRB(10, 0, 10, 10),
                    itemCount: store.episodes.length,
                    itemBuilder: (context, i) {
                      final ep = store.episodes[i];
                      final selected = ep.id == store.selectedEpisodeId;
                      return GestureDetector(
                        onTap: () => store.selectEpisode(ep.id),
                        child: AnimatedContainer(
                          duration: const Duration(milliseconds: 180),
                          margin: const EdgeInsets.only(bottom: 4),
                          padding: const EdgeInsets.fromLTRB(12, 10, 12, 10),
                          decoration: BoxDecoration(
                            color: selected ? mac.accentC : Colors.transparent,
                            // Concentric with the floating card: panel − 10 inset.
                            borderRadius: BorderRadius.circular(
                              Radii.nested(Radii.panel, 10),
                            ),
                            boxShadow: selected
                                ? [
                                    BoxShadow(
                                      color: mac.accentC.withValues(
                                        alpha: 0.35,
                                      ),
                                      blurRadius: 10,
                                      offset: const Offset(0, 4),
                                    ),
                                  ]
                                : null,
                          ),
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(
                                ep.displayTitle,
                                style: TextStyle(
                                  fontSize: 13.5,
                                  fontWeight: selected
                                      ? FontWeight.w600
                                      : FontWeight.w500,
                                  color: selected ? Colors.white : mac.label,
                                ),
                                maxLines: 2,
                                overflow: TextOverflow.ellipsis,
                              ),
                              const SizedBox(height: 3),
                              Text(
                                '${ep.name} · ${ep.mtime.month}/${ep.mtime.day} '
                                '${ep.mtime.hour.toString().padLeft(2, '0')}:${ep.mtime.minute.toString().padLeft(2, '0')}',
                                style: TextStyle(
                                  fontSize: 11.5,
                                  color: selected
                                      ? Colors.white.withValues(alpha: 0.85)
                                      : mac.secondary,
                                ),
                              ),
                              const SizedBox(height: 7),
                              Wrap(
                                spacing: 6,
                                children: [
                                  _chip(
                                    context,
                                    ep.videoName != null
                                        ? store.s.t('hasVideo')
                                        : store.s.t('noVideo'),
                                    selected,
                                    ep.videoName != null ? Mac.green : Mac.red,
                                  ),
                                  if (ep.metaSource != null)
                                    _chip(
                                      context,
                                      ep.metaSource!,
                                      selected,
                                      null,
                                    ),
                                  if (ep.meta['schedule'] != null)
                                    _chip(
                                      context,
                                      store.s.t('scheduledChip'),
                                      selected,
                                      null,
                                    ),
                                ],
                              ),
                            ],
                          ),
                        ),
                      );
                    },
                  ),
          ),
          Padding(
            padding: const EdgeInsets.fromLTRB(18, 10, 18, 16),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                GestureDetector(
                  onTap: () => showHistory(context, store),
                  child: Text(
                    store.s.t('history'),
                    style: TextStyle(
                      fontSize: 13,
                      fontWeight: FontWeight.w600,
                      color: mac.accentC,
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

  Widget _textBtn(BuildContext context, String label, VoidCallback onTap) {
    final mac = context.mac;
    return GestureDetector(
      onTap: onTap,
      behavior: HitTestBehavior.opaque,
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 6),
        child: Text(
          label,
          style: TextStyle(
            fontSize: 12.5,
            fontWeight: FontWeight.w600,
            color: mac.accentC,
          ),
        ),
      ),
    );
  }

  Widget _chip(BuildContext context, String label, bool selected, Color? dot) {
    final mac = context.mac;
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2.5),
      decoration: BoxDecoration(
        color: selected
            ? Colors.white.withValues(alpha: 0.22)
            : mac.fillTertiary,
        borderRadius: Radii.capsuleR,
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          if (dot != null && !selected) ...[
            Container(
              width: 6,
              height: 6,
              decoration: BoxDecoration(shape: BoxShape.circle, color: dot),
            ),
            const SizedBox(width: 5),
          ],
          Text(
            label,
            style: TextStyle(
              fontSize: 11,
              color: selected ? Colors.white : mac.secondary,
            ),
          ),
        ],
      ),
    );
  }

  Future<void> _chooseRoot(BuildContext context) async {
    if (store.fs.isDesktop) {
      final picked = await store.fs.pickFolder(store.s.t('chooseRoot'));
      if (picked != null && picked.isNotEmpty) {
        await store.setRoot(picked);
        if (context.mounted)
          showToast(context, store.s.t('switched'), success: true);
        return;
      }
    }
    if (!context.mounted) return;
    final controller = TextEditingController(text: store.rootPath);
    await showDialog(
      context: context,
      barrierColor: Colors.black.withValues(alpha: 0.28),
      builder: (context) {
        final mac = context.mac;
        return GlassSheet(
          title: store.s.t('chooseRoot'),
          width: 560,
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
                controller: controller,
                placeholder: store.s.t('pathPlaceholder'),
              ),
              const SizedBox(height: 16),
              Row(
                mainAxisAlignment: MainAxisAlignment.end,
                children: [
                  GlassButton(
                    label: store.s.t('ok'),
                    prominent: true,
                    onTap: () async {
                      await store.setRoot(controller.text.trim());
                      if (context.mounted) Navigator.of(context).pop();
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
}

/// Middle column: sits directly on the base — no card, border or
/// shadow. Flat sections + hairlines; floating glass action bar.
class _Middle extends StatelessWidget {
  final AppStore store;
  const _Middle({required this.store});

  @override
  Widget build(BuildContext context) {
    final mac = context.mac;
    final ep = store.episode;
    final readiness = store.readiness;
    return Stack(
      children: [
        ListView(
          padding: const EdgeInsets.fromLTRB(6, 14, 6, 190),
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
                          ep.path,
                          style: mac.mono,
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                        ),
                        if (ep.meta['error'] != null)
                          Text(
                            store.s.localizeError(ep.meta['error']),
                            style: const TextStyle(
                              fontSize: 12,
                              color: Mac.red,
                            ),
                          ),
                      ],
                    ),
                  ),
                  GlassButton(
                    label: store.s.t('fileCheck'),
                    onTap: () => _validate(context),
                  ),
                ],
              ),
              const SizedBox(height: 14),
              _assetCard(context, ep),
              const SizedBox(height: 20),
              Row(
                children: [
                  Text(
                    store.s.t('platforms'),
                    style: TextStyle(
                      fontSize: 15,
                      fontWeight: FontWeight.w700,
                      color: mac.label,
                    ),
                  ),
                  const SizedBox(width: 10),
                  Text(
                    store.s.t('selectedCount', {'n': store.included.length}),
                    style: mac.caption,
                  ),
                  const Spacer(),
                  GestureDetector(
                    onTap: () {
                      store.selectAll(true);
                      final warn = store.loginWarnings;
                      if (warn.isNotEmpty) {
                        showLoginWarning(context, store, warn);
                      }
                    },
                    behavior: HitTestBehavior.opaque,
                    child: Padding(
                      padding: const EdgeInsets.symmetric(
                        horizontal: 8,
                        vertical: 8,
                      ),
                      child: Text(
                        store.s.t('selectAll'),
                        style: TextStyle(
                          fontSize: 12.5,
                          fontWeight: FontWeight.w600,
                          color: mac.accentC,
                        ),
                      ),
                    ),
                  ),
                  Text('  ·  ', style: mac.caption),
                  GestureDetector(
                    onTap: () => store.selectAll(false),
                    behavior: HitTestBehavior.opaque,
                    child: Padding(
                      padding: const EdgeInsets.symmetric(
                        horizontal: 8,
                        vertical: 8,
                      ),
                      child: Text(
                        store.s.t('clear'),
                        style: TextStyle(
                          fontSize: 12.5,
                          fontWeight: FontWeight.w600,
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
                      Text(store.s.groupName(group), style: mac.sectionHeader),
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
                          height: 0.7,
                          thickness: 0.7,
                          indent: 58,
                          endIndent: 10,
                          color: mac.separator,
                        ),
                      _platformRow(context, p, readiness[p.id]),
                    ],
                  ],
                ),
              ],
            ],
          ],
        ),
        if (ep != null)
          Positioned(
            left: 0,
            right: 0,
            bottom: 2,
            child: LiquidGlass(
              radius: Radii.panel,
              padding: const EdgeInsets.fromLTRB(16, 14, 16, 16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                mainAxisSize: MainAxisSize.min,
                children: [
                  Row(
                    children: [
                      MacSegmented(
                        labels: [store.s.t('parallel'), store.s.t('serial')],
                        index: store.parallel ? 0 : 1,
                        onChanged: (i) => store.setParallel(i == 0),
                      ),
                      const Spacer(),
                      Text(store.s.t('log'), style: mac.body),
                      const SizedBox(width: 8),
                      MacSwitch(
                        value: store.debugLog,
                        onChanged: store.setDebugLog,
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
                  ),
                  const SizedBox(height: 12),
                  Row(
                    children: [
                      Expanded(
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
                                  await store.runFill();
                                  if (context.mounted) {
                                    showProgress(context, store);
                                  }
                                },
                        ),
                      ),
                      const SizedBox(width: 10),
                      GlassButton(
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
                      const SizedBox(width: 10),
                      GlassButton(
                        label: store.s.t('publishLinks'),
                        onTap: () => showLinks(context, store),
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
    return Padding(
      padding: const EdgeInsets.fromLTRB(6, 48, 6, 0),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            store.s.t(hasRoot ? 'noEpisodesTitle' : 'noRootTitle'),
            style: mac.largeTitle,
          ),
          const SizedBox(height: 10),
          Text(store.s.t('folderConvention'), style: mac.bodySecondary),
          if (!store.fs.isDesktop) ...[
            const SizedBox(height: 6),
            Text(store.s.t('webNoFolder'), style: mac.bodySecondary),
          ],
          const SizedBox(height: 22),
          Row(
            children: [
              if (store.fs.isDesktop)
                GlassButton(
                  label: store.s.t('chooseRoot'),
                  prominent: true,
                  onTap: () => _Sidebar(store: store)._chooseRoot(context),
                ),
              if (store.fs.isDesktop) const SizedBox(width: 16),
              GestureDetector(
                onTap: () => store.loadExample(),
                child: Text(
                  store.s.t('loadExample'),
                  style: TextStyle(
                    fontSize: 13,
                    fontWeight: FontWeight.w600,
                    color: mac.accentC,
                  ),
                ),
              ),
            ],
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
        border: Border(bottom: BorderSide(color: mac.separator, width: 0.7)),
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
                  gradient: const LinearGradient(
                    begin: Alignment.topCenter,
                    end: Alignment.bottomCenter,
                    colors: [Color(0xFF4A443C), Color(0xFF2C2925)],
                  ),
                ),
                child: const Icon(
                  CupertinoIcons.play_rectangle_fill,
                  size: 19,
                  color: Colors.white,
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
                        for (final t in tags)
                          Container(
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
                                fontWeight: FontWeight.w500,
                                color: mac.dark
                                    ? const Color(0xFFA9C2DE)
                                    : mac.accentC,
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
              CoverStrip(episode: ep, s: store.s),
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
    return GestureDetector(
      onTap: () => store.selectPlatform(p.id),
      behavior: HitTestBehavior.opaque,
      child: AnimatedContainer(
        duration: const Duration(milliseconds: 180),
        padding: const EdgeInsets.fromLTRB(10, 11, 8, 11),
        decoration: BoxDecoration(
          color: selected ? mac.accentC : Colors.transparent,
          borderRadius: Radii.rowR,
        ),
        child: Row(
          children: [
            PlatformAvatar(
              p,
              size: 36,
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
                      Text(
                        store.s.platformName(p.id),
                        style: TextStyle(
                          fontSize: 13.5,
                          fontWeight: FontWeight.w600,
                          color: selected ? Colors.white : mac.label,
                        ),
                      ),
                      const SizedBox(width: 8),
                      Flexible(
                        child: Text(
                          '${_coverHint(p)}${_limitHint(p).isEmpty ? '' : ' · ${_limitHint(p)}'}',
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: TextStyle(
                            fontSize: 11.5,
                            color: selected
                                ? Colors.white.withValues(alpha: 0.85)
                                : mac.secondary,
                          ),
                        ),
                      ),
                      if (readiness?.customized == true) ...[
                        const SizedBox(width: 7),
                        Text(
                          store.s.t('customCopy'),
                          style: TextStyle(
                            fontSize: 11.5,
                            fontWeight: FontWeight.w600,
                            color: selected ? Colors.white : mac.accentC,
                          ),
                        ),
                      ],
                      if (dirty) ...[
                        const SizedBox(width: 7),
                        Container(
                          width: 7,
                          height: 7,
                          decoration: const BoxDecoration(
                            shape: BoxShape.circle,
                            color: Mac.orange,
                          ),
                        ),
                      ],
                    ],
                  ),
                  const SizedBox(height: 2),
                  Text(
                    readiness?.preview ?? '',
                    style: TextStyle(
                      fontSize: 12.5,
                      color: selected
                          ? Colors.white.withValues(alpha: 0.9)
                          : mac.secondary,
                    ),
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                  ),
                ],
              ),
            ),
            const SizedBox(width: 8),
            Column(
              crossAxisAlignment: CrossAxisAlignment.end,
              mainAxisSize: MainAxisSize.min,
              children: [
                Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Container(
                      width: 7,
                      height: 7,
                      decoration: BoxDecoration(
                        shape: BoxShape.circle,
                        color: readiness?.ready == true ? Mac.green : Mac.red,
                      ),
                    ),
                    const SizedBox(width: 5),
                    Text(
                      readiness?.ready == true
                          ? store.s.t('ready')
                          : (readiness == null || readiness.issues.isEmpty
                                ? store.s.t('needsAttention')
                                : store.s.t(
                                    readiness.issues.first.step.labelKey,
                                    readiness.issues.first.step.labelParams,
                                  )),
                      style: TextStyle(
                        fontSize: 12,
                        fontWeight: FontWeight.w600,
                        color: selected
                            ? Colors.white
                            : readiness?.ready == true
                            ? Mac.green
                            : Mac.red,
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 3),
                Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Container(
                      width: 6,
                      height: 6,
                      decoration: BoxDecoration(
                        shape: BoxShape.circle,
                        color: loginColor(store.loginStatus(p.id)),
                      ),
                    ),
                    const SizedBox(width: 5),
                    Text(
                      loginLabel(store, p.id),
                      style: TextStyle(
                        fontSize: 11,
                        color: selected
                            ? Colors.white.withValues(alpha: 0.9)
                            : mac.secondary,
                      ),
                    ),
                  ],
                ),
              ],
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
    showDialog(
      context: context,
      barrierColor: Colors.black.withValues(alpha: 0.28),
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
                  _checkRow(
                    context,
                    ep.videoName != null,
                    store.s.t('videoFile'),
                    ep.videoName ?? store.s.t('noVideoExt'),
                  ),
                  for (final ratio in ['4x3', '3x4', '16x9'])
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
                ],
              ),
              if (problems.isEmpty) ...[
                const SizedBox(height: 14),
                Text(
                  store.s.t('checkCrop'),
                  style: TextStyle(
                    fontSize: 13,
                    fontWeight: FontWeight.w600,
                    color: Mac.green,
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
            color: ok ? Mac.green : Mac.orange,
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
