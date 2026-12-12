import 'package:flutter/cupertino.dart';
import 'package:flutter/material.dart';

import 'glass.dart';
import 'l10n.dart';
import 'logic.dart';
import 'login_ui.dart';
import 'models.dart';
import 'store.dart';
import 'theme.dart';
import 'widgets.dart';

/// Right column: ONE floating rounded card on the base, identical
/// radius/margin/shadow to the left card. Form sections inside are
/// flat inset-grouped (no nested cards); glass save bar floats
/// within the card bounds.
class PlatformDetail extends StatelessWidget {
  final AppStore store;
  const PlatformDetail({super.key, required this.store});

  @override
  Widget build(BuildContext context) {
    final mac = context.mac;
    final ep = store.episode;
    if (ep == null) {
      return _FloatingCard(
        child: Center(
          child: Text(
            store.s.t('selectEpisodeToEdit'),
            style: mac.bodySecondary,
          ),
        ),
      );
    }
    final p = store.platform;
    final readiness = store.readiness[p.id];
    final draft = store.draftFor(p.id);
    final dirty = store.isDirty(p.id);
    final included = store.included.contains(p.id);

    // Group fields into sections like macOS Settings.
    final copyFields = p.fields
        .where((f) => ['text', 'textarea', 'chips', 'select'].contains(f.type))
        .toList();
    final coverFields = p.fields.where((f) => f.type == 'cover').toList();
    final declFields = p.fields
        .where(
          (f) =>
              f.type == 'toggle' ||
              f.key == 'save_permission' ||
              f.key == 'privacy',
        )
        .where((f) => !copyFields.contains(f))
        .toList();
    final schedFields = p.fields.where((f) => f.type == 'datetime').toList();

    return _FloatingCard(
      child: Stack(
        children: [
          ListView(
            padding: const EdgeInsets.fromLTRB(22, 20, 22, 104),
            children: [
              Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  PlatformAvatar(p, size: 46),
                  const SizedBox(width: 14),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Row(
                          children: [
                            Text(store.s.platformName(p.id), style: mac.title),
                            const SizedBox(width: 9),
                            _pill(
                              context,
                              store.s.groupName(p.group),
                              mac.secondary,
                            ),
                          ],
                        ),
                        const SizedBox(height: 3),
                        Text(
                          p.uploadUrl.replaceFirst('https://', ''),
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
                    included
                        ? store.s.t('selected')
                        : store.s.t('notSelectedPill'),
                    included ? Colors.white : mac.secondary,
                    included ? mac.accentC : mac.fillTertiary,
                  ),
                  _statusPill(
                    context,
                    readiness?.ready == true
                        ? '● ${store.s.t('ready')}'
                        : '● ${readiness == null || readiness.issues.isEmpty ? store.s.t('needsAttention') : store.s.t(readiness.issues.first.step.labelKey, readiness.issues.first.step.labelParams)}',
                    readiness?.ready == true ? Mac.green : Mac.red,
                    (readiness?.ready == true ? Mac.green : Mac.red).withValues(
                      alpha: 0.12,
                    ),
                  ),
                  _statusPill(
                    context,
                    '● ${loginLabel(store, p.id)}',
                    loginColor(store.loginStatus(p.id)),
                    loginColor(store.loginStatus(p.id)).withValues(alpha: 0.12),
                  ),
                  _statusPill(
                    context,
                    readiness?.customized == true
                        ? store.s.t('customCopy')
                        : store.s.t('sharedCopy'),
                    mac.secondary,
                    mac.fillTertiary,
                  ),
                  if (dirty)
                    _statusPill(
                      context,
                      store.s.t('unsaved'),
                      Mac.orange,
                      Mac.orange.withValues(alpha: 0.14),
                    ),
                ],
              ),
              const SizedBox(height: 14),
              if (readiness?.ready != true) ...[
                Text(
                  store.s.t('needsAttentionList', {
                    'list': readiness!.issues
                        .map(
                          (i) => store.s.t(i.step.labelKey, i.step.labelParams),
                        )
                        .join(store.s.t('joiner')),
                  }),
                  style: TextStyle(
                    fontSize: 13,
                    fontWeight: FontWeight.w600,
                    color: mac.dark
                        ? const Color(0xFFD9A566)
                        : const Color(0xFF8A5A24),
                  ),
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
              Row(
                children: [
                  GlassButton(
                    label: store.s.t('uploadPage'),
                    icon: CupertinoIcons.arrow_up_right_square,
                    onTap: () => store.fs.openUrl(p.uploadUrl),
                  ),
                  const SizedBox(width: 10),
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
          Positioned(
            left: 16,
            right: 16,
            bottom: 14,
            child: LiquidGlass(
              radius: Radii.capsule,
              padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
              child: Row(
                children: [
                  GlassButton(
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
                      child: Text(
                        store.s.t('unsaved'),
                        style: TextStyle(
                          fontSize: 12.5,
                          fontWeight: FontWeight.w600,
                          color: Mac.orange,
                        ),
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

  Widget _pill(BuildContext context, String text, Color color) {
    final mac = context.mac;
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 3),
      decoration: BoxDecoration(
        color: mac.fillTertiary,
        borderRadius: Radii.capsuleR,
      ),
      child: Text(text, style: TextStyle(fontSize: 11.5, color: color)),
    );
  }

  Widget _statusPill(BuildContext context, String text, Color fg, Color bg) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
      decoration: BoxDecoration(color: bg, borderRadius: Radii.capsuleR),
      child: Text(
        text,
        style: TextStyle(
          fontSize: 12.5,
          fontWeight: FontWeight.w600,
          color: fg,
        ),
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
                if (time == null) return;
                final dt = DateTime(
                  date.year,
                  date.month,
                  date.day,
                  time.hour,
                  time.minute,
                );
                final s = dt.toIso8601String();
                _controller!.text = s;
                widget.store.setDraftValue(widget.platform.id, f.key, s);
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
                child: Text(
                  s.t(f.labelKey, f.labelParams),
                  style: mac.headline,
                ),
              ),
              if (f.limit > 0)
                Text(
                  '$textLen / ${f.limit}',
                  style: TextStyle(
                    fontSize: 11.5,
                    fontFamily: 'monospace',
                    color: over ? Mac.red : mac.tertiary,
                    fontWeight: over ? FontWeight.w700 : FontWeight.w400,
                  ),
                ),
              if (isRowControl) control,
            ],
          ),
          if (!isRowControl) ...[const SizedBox(height: 9), control],
          if (f.helpKey.isNotEmpty || over) ...[
            const SizedBox(height: 7),
            Text(
              over ? s.t('overLimit') : s.t(f.helpKey, f.helpParams),
              style: TextStyle(
                fontSize: 11.5,
                color: over ? Mac.red : mac.secondary,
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

class CoverSlot extends StatelessWidget {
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
  Widget build(BuildContext context) {
    final mac = context.mac;
    final parts = ratio.split('x');
    final aspect = int.parse(parts[0]) / int.parse(parts[1]);
    final path = episode.covers[ratio];
    final bytes = episode.coverBytes[ratio];
    final color = episode.coverColors[ratio];
    final missing = path == null;
    return Column(
      children: [
        Container(
          width: height * aspect,
          height: height,
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(Radii.cover(height)),
            color: missing ? mac.groupBg2 : (color ?? mac.fillTertiary),
            border: Border.all(
              color: missing ? Mac.red.withValues(alpha: 0.55) : mac.separator,
              width: missing ? 1.2 : 0.7,
            ),
            gradient: (!missing && bytes == null && color != null)
                ? LinearGradient(
                    begin: Alignment.topLeft,
                    end: Alignment.bottomRight,
                    colors: [
                      Color.lerp(color, Colors.white, 0.10)!,
                      color,
                      Color.lerp(color, Colors.black, 0.28)!,
                    ],
                  )
                : null,
            image: bytes != null
                ? DecorationImage(image: MemoryImage(bytes), fit: BoxFit.cover)
                : null,
          ),
          alignment: Alignment.center,
          child: missing
              ? Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Icon(
                      CupertinoIcons.photo,
                      size: 22,
                      color: Mac.red.withValues(alpha: 0.8),
                    ),
                    const SizedBox(height: 5),
                    Text(
                      s.t('missingCoverFile', {'ratio': ratio}),
                      style: const TextStyle(
                        fontSize: 11,
                        fontWeight: FontWeight.w600,
                        color: Mac.red,
                      ),
                    ),
                  ],
                )
              : (bytes == null && color != null
                    ? Padding(
                        padding: EdgeInsets.all(height > 70 ? 10 : 6),
                        child: Align(
                          alignment: Alignment.bottomLeft,
                          child: Text(
                            episode.displayTitle,
                            maxLines: 3,
                            overflow: TextOverflow.ellipsis,
                            style: TextStyle(
                              color: const Color(0xFFF5F1E8),
                              fontSize: height > 70 ? 13 : 8.5,
                              height: 1.25,
                              fontWeight: FontWeight.w700,
                              letterSpacing: 0.2,
                            ),
                          ),
                        ),
                      )
                    : null),
        ),
        const SizedBox(height: 6),
        Text(
          ratio.replaceAll('x', ':'),
          style: TextStyle(
            fontSize: 11.5,
            fontFamily: 'monospace',
            color: mac.secondary,
          ),
        ),
      ],
    );
  }
}

/// Floating rounded card on the base — same radius (Radii.panel),
/// hairline and shadow as the left glass card.
class _FloatingCard extends StatelessWidget {
  final Widget child;
  const _FloatingCard({required this.child});

  @override
  Widget build(BuildContext context) {
    final mac = context.mac;
    return DecoratedBox(
      decoration: BoxDecoration(
        borderRadius: Radii.panelR,
        boxShadow: [
          BoxShadow(
            color: Colors.black.withValues(alpha: mac.dark ? 0.45 : 0.14),
            blurRadius: 28,
            offset: const Offset(0, 10),
          ),
          BoxShadow(
            color: Colors.black.withValues(alpha: mac.dark ? 0.25 : 0.06),
            blurRadius: 6,
            offset: const Offset(0, 2),
          ),
        ],
      ),
      child: Container(
        decoration: BoxDecoration(
          color: mac.cardBg,
          borderRadius: Radii.panelR,
          border: Border.all(color: mac.separator, width: 0.7),
        ),
        child: ClipRRect(borderRadius: Radii.panelR, child: child),
      ),
    );
  }
}
