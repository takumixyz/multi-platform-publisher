import 'package:flutter/cupertino.dart';
import 'package:flutter/material.dart';

import 'cover_image.dart';
import 'glass.dart';
import 'l10n.dart';
import 'logic.dart';
import 'login_ui.dart';
import 'models.dart';
import 'store.dart';
import 'theme.dart';
import 'widgets.dart';

/// Right column: floating rounded card (panel radius, hairline +
/// shadow) on the base, per the floating-card scheme. Form sections
/// inside are flat insets; the glass save bar floats above content.
class PlatformDetail extends StatefulWidget {
  final AppStore store;
  const PlatformDetail({super.key, required this.store});
  @override
  State<PlatformDetail> createState() => _PlatformDetailState();
}

class _PlatformDetailState extends State<PlatformDetail> {
  AppStore get store => widget.store;
  String? _shownKey;
  double _direction = 0;

  @override
  Widget build(BuildContext context) {
    final mac = context.mac;
    final ep = store.episode;
    if (ep == null) {
      _shownKey = null;
      return _FloatingCard(
        child: FadeSlideSwitcher(
          expand: true,
          begin: const Offset(0, 0.01),
          child: Center(
            key: const ValueKey('empty'),
            child: FadeSlideIn(
              child: Text(
                store.s.t('selectEpisodeToEdit'),
                style: mac.bodySecondary,
              ),
            ),
          ),
        ),
      );
    }
    final p = store.platform;
    final readiness = store.readiness[p.id];
    final draft = store.draftFor(p.id);
    final dirty = store.isDirty(p.id);

    // Group fields by explicit FieldDef.section (S-03 parity with Python & web UI).
    final copyFields = p.fields
        .where((f) => f.effectiveSection == 'copy')
        .toList();
    final coverFields = p.fields
        .where((f) => f.effectiveSection == 'cover')
        .toList();
    final declFields = p.fields
        .where((f) => f.effectiveSection == 'declaration')
        .toList();
    final schedFields = p.fields
        .where((f) => f.effectiveSection == 'schedule')
        .toList();

    // Crossfade + slide on episode/platform change; slide direction
    // follows platform order, episode changes rise gently.
    final shownKey = '${ep.id}|${p.id}';
    if (shownKey != _shownKey) {
      final prevPlatform = _shownKey?.split('|').last;
      final from = platforms.indexWhere((e) => e.id == prevPlatform);
      final to = platforms.indexWhere((e) => e.id == p.id);
      final sameEpisode = _shownKey?.split('|').first == ep.id;
      _direction = (!sameEpisode || from < 0 || from == to)
          ? 0
          : (to > from ? 1 : -1);
      _shownKey = shownKey;
    }
    return _FloatingCard(
      child: Stack(
        children: [
          FadeSlideSwitcher(
            expand: true,
            begin: Offset(0.02 * _direction, _direction == 0 ? 0.01 : 0),
            child: ListView(
              key: ValueKey(shownKey),
              padding: const EdgeInsets.fromLTRB(20, 16, 20, 104),
              children: [
                Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    PlatformAvatar(p, size: 40),
                    const SizedBox(width: 14),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Row(
                            children: [
                              Text(
                                store.s.platformName(p.id),
                                style: mac.title,
                              ),
                            ],
                          ),
                          const SizedBox(height: 3),
                          Text(
                            store.developerMode
                                ? 'id: ${p.id} · ${p.uploadUrl.replaceFirst('https://', '')}'
                                : p.uploadUrl.replaceFirst('https://', ''),
                            style: mac.mono,
                            maxLines: 1,
                            overflow: TextOverflow.ellipsis,
                          ),
                          if (p.urlNoteKey.isNotEmpty) ...[
                            const SizedBox(height: 3),
                            Text(store.s.t(p.urlNoteKey), style: mac.caption),
                          ],
                        ],
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 14),
                Wrap(
                  spacing: 8,
                  runSpacing: 8,
                  children: [
                    _statusPill(
                      context,
                      readiness?.ready == true
                          ? store.s.t('ready')
                          : (readiness == null || readiness.issues.isEmpty
                                ? store.s.t('needsAttention')
                                : store.s.t(
                                    readiness.issues.first.step.labelKey,
                                    readiness.issues.first.step.labelParams,
                                  )),
                      readiness?.ready == true ? mac.greenC : mac.redC,
                    ),
                    _statusPill(
                      context,
                      loginLabel(store, p.id),
                      loginColor(store.loginStatus(p.id), dark: mac.dark),
                    ),
                  ],
                ),
                const SizedBox(height: 14),
                if (readiness?.ready != true) ...[
                  Text(
                    store.s.t('needsAttentionList', {
                      'list': readiness!.issues
                          .map(
                            (i) =>
                                store.s.t(i.step.labelKey, i.step.labelParams),
                          )
                          .join(store.s.t('joiner')),
                    }),
                    style: TextStyle(fontSize: 13, color: mac.orangeText),
                  ),
                  const SizedBox(height: 10),
                ],
                if (copyFields.isNotEmpty)
                  GroupedSection(
                    flat: true,
                    header: store.s.t('copySection'),
                    children: [
                      for (final f in copyFields)
                        _FieldRow(
                          key: ValueKey(
                            '${ep.id}|${p.id}|${f.key}|${store.draftEpoch}',
                          ),
                          store: store,
                          platform: p,
                          field: f,
                          draft: draft,
                        ),
                    ],
                  ),
                if (coverFields.isNotEmpty)
                  GroupedSection(
                    flat: true,
                    header: store.s.t('cover'),
                    children: [
                      for (final f in coverFields)
                        _CoverRow(episode: ep, field: f, s: store.s),
                    ],
                  ),
                if (declFields.isNotEmpty)
                  GroupedSection(
                    flat: true,
                    header: store.s.t('declarations'),
                    children: [
                      for (final f in declFields)
                        _FieldRow(
                          key: ValueKey(
                            '${ep.id}|${p.id}|${f.key}|${store.draftEpoch}',
                          ),
                          store: store,
                          platform: p,
                          field: f,
                          draft: draft,
                        ),
                    ],
                  ),
                if (schedFields.isNotEmpty)
                  GroupedSection(
                    flat: true,
                    header: store.s.t('scheduleSection'),
                    children: [
                      for (final f in schedFields)
                        _FieldRow(
                          key: ValueKey(
                            '${ep.id}|${p.id}|${f.key}|${store.draftEpoch}',
                          ),
                          store: store,
                          platform: p,
                          field: f,
                          draft: draft,
                        ),
                    ],
                  ),
                const SizedBox(height: 18),
                Wrap(
                  spacing: 10,
                  runSpacing: 8,
                  children: [
                    GlassButton(
                      label: store.s.t('uploadPage'),
                      icon: CupertinoIcons.arrow_up_right_square,
                      onTap: () => store.fs.openUrl(p.uploadUrl),
                    ),
                    GlassButton(
                      label: store.s.t('copyTextBtn'),
                      icon: CupertinoIcons.doc_on_clipboard,
                      onTap: () => copyText(
                        context,
                        copyTextFor(store.effectiveMeta(), p.id, store.s),
                        store.s.t('platformCopy', {
                          'name': store.s.platformName(p.id),
                        }),
                        store.s,
                      ),
                    ),
                  ],
                ),
              ],
            ),
          ),
          Positioned(
            left: 16,
            right: 16,
            bottom: 14,
            child: LiquidGlass(
              radius: Radii.panel,
              padding: const EdgeInsets.symmetric(
                horizontal: 10,
                vertical: 8,
              ),
              child: Row(
                children: [
                  GlassButton(
                    capsule: true,
                    label: store.s.t('revert'),
                    onTap: dirty
                        ? () {
                            store.discardDraft(p.id);
                            showToast(context, store.s.t('reverted'));
                          }
                        : null,
                  ),
                  const Spacer(),
                  if (dirty)
                    Padding(
                      padding: const EdgeInsets.only(right: 12),
                      child: Row(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          Container(
                            width: 6,
                            height: 6,
                            decoration: BoxDecoration(
                              shape: BoxShape.circle,
                              color: mac.orangeC,
                            ),
                          ),
                          const SizedBox(width: 6),
                          Text(
                            store.s.t('unsaved'),
                            style: TextStyle(
                              fontSize: 12,
                              color: mac.secondary,
                            ),
                          ),
                        ],
                      ),
                    ),
                  GlassButton(
                    label: store.s.t('save'),
                    prominent: true,
                    onTap: dirty
                        ? () async {
                            try {
                              final note = await store.saveDraft(p.id);
                              if (context.mounted) {
                                showToast(
                                  context,
                                  store.s.localizeError(note),
                                  success: true,
                                );
                              }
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
                            }
                          }
                        : null,
                  ),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }

  /// Neutral status pill: label-color fill, 6 pt colored dot,
  /// label-color text — status color never carries the text.
  Widget _statusPill(BuildContext context, String text, Color dot) {
    final mac = context.mac;
    return AnimatedContainer(
      duration: context.motion(Motion.base),
      curve: Motion.curve,
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
      decoration: BoxDecoration(
        color: mac.label.withValues(alpha: 0.06),
        borderRadius: Radii.capsuleR,
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Container(
            width: 6,
            height: 6,
            decoration: BoxDecoration(shape: BoxShape.circle, color: dot),
          ),
          const SizedBox(width: 6),
          Text(text, style: TextStyle(fontSize: 12, color: mac.label)),
        ],
      ),
    );
  }
}

class _FieldRow extends StatefulWidget {
  final AppStore store;
  final PlatformDef platform;
  final FieldDef field;
  final Map<String, dynamic> draft;
  const _FieldRow({
    super.key,
    required this.store,
    required this.platform,
    required this.field,
    required this.draft,
  });
  @override
  State<_FieldRow> createState() => _FieldRowState();
}

class _FieldRowState extends State<_FieldRow> {
  TextEditingController? _controller;

  @override
  void didUpdateWidget(_FieldRow old) {
    super.didUpdateWidget(old);
    if (old.platform.id != widget.platform.id ||
        old.field.key != widget.field.key) {
      _controller?.dispose();
      _controller = null;
    }
  }

  @override
  void dispose() {
    _controller?.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final mac = context.mac;
    final s = widget.store.s;
    final f = widget.field;
    final value = widget.draft[f.key];
    final isRowControl = f.type == 'select' || f.type == 'toggle';

    Widget control;
    switch (f.type) {
      case 'toggle':
        control = MacSwitch(
          value: value == true,
          onChanged: (v) =>
              widget.store.setDraftValue(widget.platform.id, f.key, v),
        );
        break;
      case 'select':
        control = MacPopup(
          value: '${value ?? ''}',
          options: f.options,
          labelOf: (k) => s.t(k),
          onChanged: (v) =>
              widget.store.setDraftValue(widget.platform.id, f.key, v),
        );
        break;
      case 'chips':
        control = ChipsEditor(
          values: cleanListFor(f.key, value),
          maxItems: f.maxItems,
          s: s,
          onChanged: (v) =>
              widget.store.setDraftValue(widget.platform.id, f.key, v),
        );
        break;
      case 'datetime':
        _controller ??= TextEditingController(text: '${value ?? ''}');
        control = Row(
          children: [
            Expanded(
              child: MacTextField(
                controller: _controller!,
                placeholder: '2026-12-13T20:00:00+08:00',
                onChanged: (v) =>
                    widget.store.setDraftValue(widget.platform.id, f.key, v),
              ),
            ),
            const SizedBox(width: 8),
            GlassButton(
              label: s.t('pickTime'),
              onTap: () async {
                final now = DateTime.now();
                final existing = parseSchedule(value);
                final date = await showDatePicker(
                  context: context,
                  initialDate: (existing != null && existing.isAfter(now))
                      ? existing
                      : now.add(const Duration(days: 1)),
                  firstDate: now,
                  lastDate: now.add(const Duration(days: 365)),
                );
                if (date == null || !context.mounted) return;
                final time = await showTimePicker(
                  context: context,
                  initialTime: existing != null
                      ? TimeOfDay.fromDateTime(existing)
                      : const TimeOfDay(hour: 20, minute: 0),
                );
                if (time == null || !mounted || !context.mounted) return;
                final dt = DateTime(
                  date.year,
                  date.month,
                  date.day,
                  time.hour,
                  time.minute,
                );
                final formatted = dt.toIso8601String();
                _controller?.text = formatted;
                widget.store.setDraftValue(widget.platform.id, f.key, formatted);
              },
            ),
          ],
        );
        break;
      default: // text / textarea
        _controller ??= TextEditingController(text: '${value ?? ''}');
        control = MacTextField(
          controller: _controller!,
          placeholder: s.t(f.labelKey, f.labelParams),
          maxLines: f.type == 'textarea' ? 5 : 1,
          onChanged: (v) =>
              widget.store.setDraftValue(widget.platform.id, f.key, v),
        );
    }

    final textLen = value is String ? value.length : 0;
    final over = f.limit > 0 && textLen > f.limit;

    return Padding(
      padding: const EdgeInsets.fromLTRB(16, 13, 16, 13),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Expanded(
                flex: f.type == 'select' ? 3 : 1,
                child: Text(
                  s.t(f.labelKey, f.labelParams),
                  style: mac.headline,
                ),
              ),
              if (f.limit > 0) ...[
                const SizedBox(width: 8),
                AnimatedDefaultTextStyle(
                  duration: context.motion(Motion.base),
                  curve: Motion.curve,
                  style: TextStyle(
                    fontSize: 11,
                    fontFamily: 'monospace',
                    fontFamilyFallback: mac.mono.fontFamilyFallback,
                    fontFeatures: const [FontFeature.tabularFigures()],
                    color: over ? mac.redText : mac.secondary,
                    fontWeight: over ? FontWeight.w600 : FontWeight.w400,
                  ),
                  child: Text('$textLen / ${f.limit}'),
                ),
              ],
              if (f.type == 'toggle') ...[
                const SizedBox(width: 8),
                control,
              ],
              if (f.type == 'select') ...[
                const SizedBox(width: 8),
                Expanded(
                  flex: 2,
                  child: Align(
                    alignment: Alignment.centerRight,
                    child: control,
                  ),
                ),
              ],
            ],
          ),
          if (!isRowControl) ...[const SizedBox(height: 9), control],
          if (f.helpKey.isNotEmpty || over) ...[
            const SizedBox(height: 7),
            FadeSlideSwitcher(
              alignment: Alignment.centerLeft,
              begin: const Offset(0, 0.3),
              child: Text(
                over ? s.t('overLimit') : s.t(f.helpKey, f.helpParams),
                key: ValueKey(over ? 'over' : f.helpKey),
                style: TextStyle(
                  fontSize: 11,
                  color: over ? mac.redText : mac.secondary,
                ),
              ),
            ),
          ],
        ],
      ),
    );
  }
}

class _CoverRow extends StatelessWidget {
  final Episode episode;
  final FieldDef field;
  final S s;
  const _CoverRow({
    required this.episode,
    required this.field,
    required this.s,
  });

  @override
  Widget build(BuildContext context) {
    final mac = context.mac;
    return Padding(
      padding: const EdgeInsets.fromLTRB(16, 13, 16, 15),
      child: SizedBox(
        width: double.infinity,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(s.t(field.labelKey, field.labelParams), style: mac.headline),
            const SizedBox(height: 11),
            Wrap(
              spacing: 14,
              runSpacing: 12,
              children: [
                for (final ratio in field.ratios)
                  CoverSlot(episode: episode, ratio: ratio, s: s),
              ],
            ),
            if (field.helpKey.isNotEmpty) ...[
              const SizedBox(height: 9),
              Text(s.t(field.helpKey, field.helpParams), style: mac.caption),
            ],
          ],
        ),
      ),
    );
  }
}

class CoverSlot extends StatefulWidget {
  final Episode episode;
  final String ratio;
  final double height;
  final S s;
  const CoverSlot({
    super.key,
    required this.episode,
    required this.ratio,
    this.height = 96,
    this.s = const S('en'),
  });
  @override
  State<CoverSlot> createState() => _CoverSlotState();
}

class _CoverSlotState extends State<CoverSlot> {
  bool _hover = false;

  @override
  Widget build(BuildContext context) {
    final mac = context.mac;
    final episode = widget.episode;
    final ratio = widget.ratio;
    final height = widget.height;
    final s = widget.s;
    final parts = ratio.split('x');
    final aspect = int.parse(parts[0]) / int.parse(parts[1]);
    final width = height * aspect;
    final dpr = MediaQuery.devicePixelRatioOf(context).clamp(1.0, 3.0);
    final path = episode.covers[ratio];
    final cacheW = width >= height
        ? (width * dpr).round().clamp(32, 1024)
        : null;
    final cacheH = height > width
        ? (height * dpr).round().clamp(32, 1024)
        : null;
    final provider = coverImageProvider(
      episode,
      ratio,
      cacheWidth: cacheW,
      cacheHeight: cacheH,
    );
    final color = episode.coverColors[ratio];
    final missing = path == null;
    final missingLabel = s.t('missingCoverFile', {'ratio': ratio});
    return Column(
      children: [
        MouseRegion(
          onEnter: (_) => setState(() => _hover = true),
          onExit: (_) => setState(() => _hover = false),
          child: AnimatedContainer(
            duration: context.motion(Motion.base),
            curve: Motion.curve,
            width: width,
            height: height,
            clipBehavior: Clip.antiAlias,
            decoration: BoxDecoration(
              borderRadius: BorderRadius.circular(Radii.cover(height)),
              color: missing ? mac.groupBg2 : (color ?? mac.fillTertiary),
              border: Border.all(
                color: missing
                    ? mac.redC.withValues(alpha: 0.55)
                    : _hover
                    ? mac.label.withValues(alpha: 0.25)
                    : mac.separator,
                width: missing ? 1 : Radii.hairline,
              ),
              image: provider != null
                  ? DecorationImage(
                      image: provider,
                      fit: BoxFit.cover,
                      onError: (_, _) {},
                    )
                  : null,
            ),
            alignment: Alignment.center,
            child: missing
                ? Tooltip(
                    message: missingLabel,
                    child: Padding(
                      padding: const EdgeInsets.all(4),
                      child: Column(
                        mainAxisSize: MainAxisSize.min,
                        mainAxisAlignment: MainAxisAlignment.center,
                        children: [
                          Icon(
                            CupertinoIcons.photo,
                            size: height > 70 ? 20 : 14,
                            color: mac.redC.withValues(alpha: 0.8),
                          ),
                          if (height > 64) ...[
                            const SizedBox(height: 4),
                            Flexible(
                              child: Text(
                                missingLabel,
                                maxLines: 2,
                                overflow: TextOverflow.ellipsis,
                                textAlign: TextAlign.center,
                                style: TextStyle(
                                  fontSize: 10,
                                  height: 1.2,
                                  fontWeight: FontWeight.w400,
                                  color: mac.redText,
                                ),
                              ),
                            ),
                          ],
                        ],
                      ),
                    ),
                  )
                : (provider == null && color != null
                      ? Padding(
                          padding: EdgeInsets.all(height > 70 ? 10 : 6),
                          child: Align(
                            alignment: Alignment.bottomLeft,
                            child: Text(
                              episode.displayTitle,
                              maxLines: 3,
                              overflow: TextOverflow.ellipsis,
                              style: TextStyle(
                                color: Colors.white,
                                fontSize: height > 70 ? 13 : 10,
                                height: 1.25,
                                fontWeight: FontWeight.w600,
                              ),
                            ),
                          ),
                        )
                      : null),
          ),
        ),
        const SizedBox(height: 6),
        Text(
          ratio.replaceAll('x', ':'),
          style: TextStyle(
            fontSize: 11,
            fontFamily: 'monospace',
            fontFamilyFallback: mac.mono.fontFamilyFallback,
            color: mac.secondary,
          ),
        ),
      ],
    );
  }
}

/// Floating card: panel radius, hairline border, soft shadow,
/// content clipped to the same radius so corners never mismatch.
class _FloatingCard extends StatelessWidget {
  final Widget child;
  const _FloatingCard({required this.child});

  @override
  Widget build(BuildContext context) {
    final mac = context.mac;
    return AnimatedContainer(
      duration: context.motion(Motion.slow),
      curve: Motion.curveInOut,
      decoration: BoxDecoration(
        color: mac.contentBg,
        borderRadius: Radii.panelR,
        border: Border.all(color: mac.separator, width: Radii.hairline),
        boxShadow: [
          BoxShadow(
            color: Colors.black.withValues(alpha: mac.dark ? 0.35 : 0.10),
            blurRadius: 24,
            offset: const Offset(0, 8),
          ),
        ],
      ),
      child: ClipRRect(borderRadius: Radii.panelR, child: child),
    );
  }
}
