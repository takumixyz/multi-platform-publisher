import 'package:flutter/cupertino.dart';
import 'package:flutter/material.dart';

import 'fs_bridge.dart';
import 'glass.dart';
import 'l10n.dart';
import 'logic.dart';
import 'models.dart';
import 'sheets.dart' show GlassSheet;
import 'store.dart';
import 'theme.dart';
import 'widgets.dart';

/// Diagnostics mode + Developer mode UI for Settings, plus the pure
/// helpers behind them (report builder, registry dump). Both modes
/// are off by default and persisted by the store; nothing here is
/// built while they are off, so normal UI stays clean.

final _credentialPattern = RegExp(
  r'(password|passwd|cookie|token|secret|authorization|api[_-]?key)\s*[:=]\s*\S+',
  caseSensitive: false,
);

/// Strip anything credential-shaped from a log line before it can
/// reach a shared report. Defense in depth: the app never logs
/// credentials in the first place.
String sanitizeLogLine(String line) =>
    line.replaceAll(_credentialPattern, '[redacted]');

/// Environment/version lines shared by the panel and the report.
/// Allowlist only: no sign-in records, no session data.
List<String> environmentLines(AppStore store, {SnapshotInfo? snapshots}) {
  final ep = store.episode;
  return [
    'version: $appVersion',
    'platform: ${store.fs.platformLabel}',
    'desktop: ${store.fs.isDesktop}',
    'locale: ${store.localeCode}',
    'theme: ${store.themeChoice.name}',
    'glassTransparency: ${store.glassTransparency.toStringAsFixed(2)}',
    'parallel: ${store.parallel}  debugLog: ${store.debugLog}',
    'browser: engine=${store.browserEngine} identity=${store.camoucatIdentity} '
        'pacing=${store.pacing} autoResume=${store.autoResume}',
    'diagnostics: ${store.diagnosticsMode}  '
        'developer: ${store.developerMode}  '
        'slowMotion: ${store.slowMotion}',
    'root: ${store.rootPath.isEmpty ? '(none)' : store.rootPath}',
    'engine: ${store.pythonPath.isEmpty ? '(none)' : store.pythonPath}',
    'exampleLoaded: ${store.exampleLoaded}  '
        'episodes: ${store.episodes.length}',
    'selectedEpisode: ${ep?.id ?? '(none)'}  '
        'selectedPlatform: ${store.selectedPlatformId}',
    'included: ${store.included.join(',')}',
    if (snapshots != null)
      'snapshots: ${snapshots.path} exists=${snapshots.exists} '
          'files=${snapshots.fileCount}',
  ];
}

/// Copyable/exportable diagnostics report: version, OS/platform,
/// settings summary and recent logs. Built from an allowlist —
/// sign-in records and any credential-shaped text never enter it.
String buildDiagnosticsReport(
  AppStore store, {
  SnapshotInfo? snapshots,
  Map<String, ReachResult>? reachability,
  DateTime? now,
}) {
  final b = StringBuffer()
    ..writeln('Fama diagnostics')
    ..writeln('generated: ${(now ?? DateTime.now()).toIso8601String()}')
    ..writeln('excluded: credentials and session data')
    ..writeln()
    ..writeln('[environment]');
  for (final line in environmentLines(store, snapshots: snapshots)) {
    b.writeln(line);
  }
  if (reachability != null && reachability.isNotEmpty) {
    b
      ..writeln()
      ..writeln('[entry-url reachability]');
    for (final p in platforms) {
      final r = reachability[p.id];
      if (r == null) continue;
      b.writeln(
        '${p.id}: ok=${r.ok} status=${r.statusCode} ms=${r.elapsedMs}'
        '${r.timedOut ? ' timeout' : ''} ${p.uploadUrl}',
      );
    }
  }
  b
    ..writeln()
    ..writeln('[recent log]');
  final recent = store.log.length > 100
      ? store.log.sublist(store.log.length - 100)
      : store.log;
  if (recent.isEmpty) {
    b.writeln('(empty)');
  } else {
    for (final line in recent) {
      b.writeln(sanitizeLogLine(line));
    }
  }
  return b.toString();
}

/// One platform's registry entry as plain text (inspector + tests).
String platformRegistryText(PlatformDef p) {
  final b = StringBuffer()
    ..writeln(
      '${p.id}  group=${p.group}  default=${p.isDefault}  '
      'coverStrict=${p.coverStrict}',
    )
    ..writeln('url: ${p.uploadUrl}')
    ..writeln(
      'limits: title=${p.titleLimit} body=${p.bodyLimit} '
      'covers=${p.covers.join(',')}',
    )
    ..writeln('fields:');
  for (final f in p.fields) {
    b.writeln(
      '  ${f.key} (${f.type}'
      '${f.limit > 0 ? ', limit=${f.limit}' : ''}'
      '${f.maxItems > 0 ? ', maxItems=${f.maxItems}' : ''}'
      '${f.options.isNotEmpty ? ', options=${f.options.length}' : ''}'
      '${f.ratios.isNotEmpty ? ', ratios=${f.ratios.join(',')}' : ''})',
    );
  }
  b.writeln('steps:');
  for (final st in p.steps) {
    b.writeln(
      '  ${st.key} (kind=${st.kind}'
      '${st.limit > 0 ? ', limit=${st.limit}' : ''}'
      '${st.maxItems > 0 ? ', maxItems=${st.maxItems}' : ''}'
      '${st.ratios.isNotEmpty ? ', ratios=${st.ratios.join(',')}' : ''})',
    );
  }
  return b.toString().trimRight();
}

/// The two mode toggles (always visible in Settings) plus, when a
/// mode is on, its section. [onResetOnboarding] is called after the
/// store forgets onboarding so the caller can show the wizard.
class AdvancedSettingsSections extends StatefulWidget {
  final AppStore store;
  final VoidCallback onResetOnboarding;
  const AdvancedSettingsSections({
    super.key,
    required this.store,
    required this.onResetOnboarding,
  });
  @override
  State<AdvancedSettingsSections> createState() =>
      _AdvancedSettingsSectionsState();
}

class _AdvancedSettingsSectionsState extends State<AdvancedSettingsSections> {
  AppStore get store => widget.store;
  S get s => store.s;
  final Map<String, ReachResult> _reach = {};
  bool _checking = false;
  Future<SnapshotInfo>? _snapshots;

  @override
  void initState() {
    super.initState();
    if (store.diagnosticsMode) _refreshSnapshots();
  }

  @override
  void didUpdateWidget(AdvancedSettingsSections old) {
    super.didUpdateWidget(old);
    if (store.diagnosticsMode && _snapshots == null) _refreshSnapshots();
  }

  void _refreshSnapshots() {
    _snapshots = store.fs.snapshotInfo();
  }

  Future<String> _report() async {
    SnapshotInfo? snap;
    try {
      snap = await store.fs.snapshotInfo();
    } catch (_) {}
    return buildDiagnosticsReport(
      store,
      snapshots: snap,
      reachability: _reach.isEmpty ? null : _reach,
    );
  }

  Future<void> _exportReport() async {
    final now = DateTime.now();
    String two(int n) => n.toString().padLeft(2, '0');
    final name =
        'diagnostics-${now.year}${two(now.month)}${two(now.day)}'
        '-${two(now.hour)}${two(now.minute)}${two(now.second)}.txt';
    final where = await store.fs.exportTextFile(name, await _report());
    if (!mounted) return;
    if (where == null) {
      showToast(context, s.t('diag.exportFailed'), error: true);
    } else {
      showToast(context, s.t('diag.exported', {'path': where}), success: true);
    }
  }

  Future<void> _checkUrls() async {
    setState(() {
      _checking = true;
      _reach.clear();
    });
    await store.checkPlatformUrls(
      onResult: (id, r) {
        if (mounted) setState(() => _reach[id] = r);
      },
    );
    if (mounted) setState(() => _checking = false);
  }

  @override
  Widget build(BuildContext context) {
    final mac = context.mac;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        GroupedSection(
          children: [
            _toggleRow(
              context,
              s.t('diag.mode'),
              s.t('diag.modeSub'),
              store.diagnosticsMode,
              store.setDiagnosticsMode,
            ),
            _toggleRow(
              context,
              s.t('dev.mode'),
              s.t('dev.modeSub'),
              store.developerMode,
              store.setDeveloperMode,
            ),
          ],
        ),
        if (store.diagnosticsMode) _diagnostics(context, mac),
        if (store.developerMode) _developer(context, mac),
      ],
    );
  }

  Widget _toggleRow(
    BuildContext context,
    String label,
    String sub,
    bool value,
    ValueChanged<bool> onChanged,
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
                const SizedBox(height: 2),
                Text(sub, style: mac.caption),
              ],
            ),
          ),
          MacSwitch(value: value, onChanged: onChanged),
        ],
      ),
    );
  }

  Widget _monoBlock(BuildContext context, String text, {double? maxHeight}) {
    final box = Container(
      width: double.infinity,
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: const Color(0xFF1E1E1E),
        borderRadius: Radii.insetR,
      ),
      child: SelectableText(
        text,
        style: context.mac.mono.copyWith(
          height: 1.55,
          color: const Color(0xFFE8E8ED),
        ),
      ),
    );
    if (maxHeight == null) return box;
    return ConstrainedBox(
      constraints: BoxConstraints(maxHeight: maxHeight),
      child: SingleChildScrollView(child: box),
    );
  }

  Widget _diagnostics(BuildContext context, Mac mac) {
    final logText = store.log.isEmpty
        ? s.t('diag.logEmpty')
        : (store.log.length > 100
                  ? store.log.sublist(store.log.length - 100)
                  : store.log)
              .join('\n');
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        GroupedSection(
          header: s.t('diag.mode'),
          children: [
            Padding(
              padding: const EdgeInsets.fromLTRB(16, 13, 16, 13),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(s.t('diag.environment'), style: mac.headline),
                  const SizedBox(height: 8),
                  _monoBlock(context, environmentLines(store).join('\n')),
                  const SizedBox(height: 14),
                  Row(
                    children: [
                      Expanded(
                        child: Text(s.t('diag.logPanel'), style: mac.headline),
                      ),
                      GlassButton(
                        label: s.t('diag.clearLog'),
                        onTap: store.log.isEmpty ? null : store.clearLog,
                      ),
                    ],
                  ),
                  const SizedBox(height: 8),
                  _monoBlock(context, logText, maxHeight: 220),
                  const SizedBox(height: 14),
                  Wrap(
                    spacing: 8,
                    runSpacing: 8,
                    children: [
                      GlassButton(
                        label: s.t('diag.copyReport'),
                        icon: CupertinoIcons.doc_on_clipboard,
                        onTap: () async {
                          final report = await _report();
                          if (context.mounted) {
                            copyText(
                              context,
                              report,
                              s.t('diag.reportName'),
                              s,
                            );
                          }
                        },
                      ),
                      GlassButton(
                        label: s.t('diag.exportReport'),
                        icon: CupertinoIcons.arrow_down_doc,
                        onTap: _exportReport,
                      ),
                    ],
                  ),
                  const SizedBox(height: 6),
                  Text(s.t('diag.reportNote'), style: mac.caption),
                ],
              ),
            ),
          ],
        ),
        GroupedSection(
          header: s.t('diag.reachability'),
          children: [
            Padding(
              padding: const EdgeInsets.fromLTRB(16, 13, 16, 13),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      GlassButton(
                        label: _checking
                            ? s.t('diag.checking')
                            : s.t('diag.checkUrls'),
                        icon: CupertinoIcons.antenna_radiowaves_left_right,
                        onTap: _checking ? null : _checkUrls,
                      ),
                    ],
                  ),
                  const SizedBox(height: 6),
                  Text(s.t('diag.reachNote'), style: mac.caption),
                  if (_reach.isNotEmpty || _checking) ...[
                    const SizedBox(height: 10),
                    for (final p in platforms) _reachRow(context, mac, p),
                  ],
                ],
              ),
            ),
          ],
        ),
        GroupedSection(
          header: s.t('diag.loginRaw'),
          children: [
            Padding(
              padding: const EdgeInsets.fromLTRB(16, 13, 16, 13),
              child: store.loginRecords.isEmpty
                  ? Text(s.t('diag.loginNone'), style: mac.caption)
                  : _monoBlock(context, _loginRawText()),
            ),
          ],
        ),
        GroupedSection(
          header: s.t('diag.snapshots'),
          children: [
            Padding(
              padding: const EdgeInsets.fromLTRB(16, 13, 16, 13),
              child: FutureBuilder<SnapshotInfo>(
                future: _snapshots,
                builder: (context, snap) {
                  final info = snap.data;
                  return Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      SelectableText(
                        info?.path ?? '~/.multi-platform-publisher/snapshots',
                        style: mac.mono,
                      ),
                      const SizedBox(height: 4),
                      Text(
                        info == null
                            ? s.t('diag.checking')
                            : !info.supported
                            ? s.t('diag.snapshotWeb')
                            : !info.exists
                            ? s.t('diag.snapshotMissing')
                            : s.t('diag.snapshotInfo', {
                                'n': info.fileCount,
                                'date': info.latest?.toIso8601String() ?? '—',
                              }),
                        style: mac.caption,
                      ),
                      const SizedBox(height: 10),
                      Wrap(
                        spacing: 8,
                        runSpacing: 8,
                        children: [
                          GlassButton(
                            label: s.t('diag.openFolder'),
                            icon: CupertinoIcons.folder_open,
                            onTap: info != null && info.exists
                                ? () async {
                                    final ok = await store.fs.openUrl(
                                      info.path,
                                    );
                                    if (!ok && context.mounted) {
                                      showToast(
                                        context,
                                        s.t('diag.openFailed'),
                                        error: true,
                                      );
                                    }
                                  }
                                : null,
                          ),
                          GlassButton(
                            label: s.t('refresh'),
                            onTap: () => setState(_refreshSnapshots),
                          ),
                        ],
                      ),
                    ],
                  );
                },
              ),
            ),
          ],
        ),
      ],
    );
  }

  String _loginRawText() {
    final now = DateTime.now();
    return [
      for (final p in platforms)
        if (store.loginRecords[p.id] case final r?)
          '${p.id}: status=${r.statusAt(now).name} '
              'loggedIn=${r.loggedIn} '
              'checkedAt=${r.checkedAt.toIso8601String()} '
              'ageDays=${now.difference(r.checkedAt).inDays}',
    ].join('\n');
  }

  Widget _reachRow(BuildContext context, Mac mac, PlatformDef p) {
    final r = _reach[p.id];
    final String status;
    final Color color;
    if (r == null) {
      status = s.t('diag.checking');
      color = mac.secondary;
    } else if (r.ok && r.statusCode == 0) {
      status = s.t('diag.reachOkOpaque', {'ms': r.elapsedMs});
      color = mac.greenText;
    } else if (r.ok) {
      status = s.t('diag.reachOk', {
        'code': r.statusCode ?? 0,
        'ms': r.elapsedMs,
      });
      color = mac.greenText;
    } else if (r.timedOut) {
      status = s.t('diag.reachTimeout', {'s': 6});
      color = mac.redText;
    } else {
      status = s.t('diag.reachFail', {'error': r.error ?? ''});
      color = mac.redText;
    }
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 4),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          SizedBox(
            width: 110,
            child: Text('${s.platformName(p.id)}\n${p.id}', style: mac.caption),
          ),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(status, style: TextStyle(fontSize: 12, color: color)),
                Text(
                  p.uploadUrl,
                  style: mac.mono,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _developer(BuildContext context, Mac mac) {
    final ep = store.episode;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        GroupedSection(
          header: s.t('dev.mode'),
          children: [
            Padding(
              padding: const EdgeInsets.fromLTRB(16, 13, 16, 13),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(s.t('dev.rawJson'), style: mac.headline),
                  const SizedBox(height: 2),
                  Text(
                    ep == null
                        ? s.t('dev.noEpisode')
                        : s.t('dev.rawJsonSub', {
                            'name': '${ep.displayTitle} (${ep.id})',
                          }),
                    style: mac.caption,
                  ),
                  const SizedBox(height: 4),
                  Text(s.t('dev.rawJsonNote'), style: mac.caption),
                  const SizedBox(height: 10),
                  GlassButton(
                    label: s.t('dev.editJson'),
                    icon: CupertinoIcons.doc_text,
                    onTap: ep == null ? null : () => _showJsonEditor(context),
                  ),
                  const SizedBox(height: 16),
                  Text(s.t('dev.registry'), style: mac.headline),
                  const SizedBox(height: 2),
                  Text(s.t('dev.registrySub'), style: mac.caption),
                  const SizedBox(height: 10),
                  GlassButton(
                    label: s.t('dev.openRegistry'),
                    icon: CupertinoIcons.list_bullet,
                    onTap: () => _showRegistry(context),
                  ),
                ],
              ),
            ),
            _toggleRow(
              context,
              s.t('dev.slowMotion'),
              s.t('dev.slowMotionSub', {
                'n': AppStore.slowMotionFactor.toStringAsFixed(0),
              }),
              store.slowMotion,
              store.setSlowMotion,
            ),
            Padding(
              padding: const EdgeInsets.fromLTRB(16, 13, 16, 13),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(s.t('dev.motionTokens'), style: mac.headline),
                  const SizedBox(height: 8),
                  _monoBlock(
                    context,
                    'fast=${Motion.fast.inMilliseconds}ms '
                    'base=${Motion.base.inMilliseconds}ms '
                    'slow=${Motion.slow.inMilliseconds}ms '
                    'sheet=${Motion.sheet.inMilliseconds}ms '
                    'stagger=${Motion.stagger.inMilliseconds}ms\n'
                    'timeScale=${Motion.timeScale} '
                    'curve=spring(z=1.0,w=7.5) curveInOut=spring(z=1.0,w=6.5) '
                    'curveExit=easeInCubic curvePop=spring(z=0.9,w=8.5)',
                  ),
                ],
              ),
            ),
            Padding(
              padding: const EdgeInsets.fromLTRB(16, 13, 16, 13),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  _glassSlider(
                    context,
                    mac,
                    s.t('dev.glassBlur'),
                    store.glassBlurScale,
                    0,
                    2.5,
                    (v) => store.setGlassBlurScale(v, persist: false),
                    (v) => store.setGlassBlurScale(v),
                  ),
                  _glassSlider(
                    context,
                    mac,
                    s.t('dev.glassSaturation'),
                    store.glassSaturation,
                    0,
                    2,
                    (v) => store.setGlassSaturation(v, persist: false),
                    (v) => store.setGlassSaturation(v),
                  ),
                  _glassSlider(
                    context,
                    mac,
                    s.t('dev.glassTransparencyDev'),
                    store.glassDevTransparency,
                    0.1,
                    1.8,
                    (v) => store.setGlassDevTransparency(v, persist: false),
                    (v) => store.setGlassDevTransparency(v),
                  ),
                  const SizedBox(height: 4),
                  GlassButton(
                    label: s.t('dev.resetGlass'),
                    onTap: store.resetGlassTuning,
                  ),
                ],
              ),
            ),
            Padding(
              padding: const EdgeInsets.fromLTRB(16, 13, 16, 13),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(s.t('dev.internalIds'), style: mac.caption),
                  const SizedBox(height: 12),
                  Wrap(
                    spacing: 8,
                    runSpacing: 8,
                    children: [
                      GlassButton(
                        label: s.t('loadExample'),
                        onTap: () async {
                          await store.loadExample();
                          if (context.mounted) {
                            showToast(
                              context,
                              s.t('exampleData'),
                              success: true,
                            );
                          }
                        },
                      ),
                      GlassButton(
                        label: s.t('dev.resetOnboarding'),
                        onTap: () async {
                          await store.resetOnboarding();
                          widget.onResetOnboarding();
                        },
                      ),
                      GlassButton(
                        label: s.t('dev.clearState'),
                        destructive: true,
                        onTap: () => _confirmClear(context),
                      ),
                    ],
                  ),
                  const SizedBox(height: 6),
                  Text(s.t('dev.clearStateSub'), style: mac.caption),
                ],
              ),
            ),
          ],
        ),
      ],
    );
  }

  Widget _glassSlider(
    BuildContext context,
    Mac mac,
    String label,
    double value,
    double min,
    double max,
    ValueChanged<double> onChanged,
    ValueChanged<double> onChangeEnd,
  ) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          children: [
            Expanded(child: Text(label, style: mac.body)),
            Text(value.toStringAsFixed(2), style: mac.mono),
          ],
        ),
        Slider(
          value: value.clamp(min, max).toDouble(),
          min: min,
          max: max,
          activeColor: mac.accentC,
          onChanged: onChanged,
          onChangeEnd: onChangeEnd,
        ),
      ],
    );
  }

  Future<void> _confirmClear(BuildContext context) async {
    final confirmed = await showGlassDialog<bool>(
      context: context,
      builder: (context) {
        final mac = context.mac;
        return GlassSheet(
          title: s.t('dev.clearConfirm'),
          width: 480,
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(s.t('dev.clearStateSub'), style: mac.bodySecondary),
              const SizedBox(height: 18),
              Row(
                mainAxisAlignment: MainAxisAlignment.end,
                children: [
                  GlassButton(
                    label: s.t('cancel'),
                    onTap: () => Navigator.of(context).pop(false),
                  ),
                  const SizedBox(width: 8),
                  GlassButton(
                    label: s.t('dev.clearState'),
                    destructive: true,
                    onTap: () => Navigator.of(context).pop(true),
                  ),
                ],
              ),
            ],
          ),
        );
      },
    );
    if (confirmed == true) {
      await store.clearLocalState();
      if (context.mounted) {
        showToast(context, s.t('dev.cleared'), success: true);
      }
    }
  }

  Future<void> _showJsonEditor(BuildContext context) async {
    final ep = store.episode;
    if (ep == null) return;
    final raw = await store.fs.readPublishJson(ep);
    if (!context.mounted) return;
    await showGlassDialog<void>(
      context: context,
      builder: (_) => _JsonEditorSheet(store: store, initial: raw),
    );
  }

  Future<void> _showRegistry(BuildContext context) {
    return showGlassDialog<void>(
      context: context,
      builder: (context) {
        final mac = context.mac;
        return GlassSheet(
          title: s.t('dev.registry'),
          width: 820,
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(s.t('dev.registrySub'), style: mac.caption),
              for (final p in platforms) ...[
                const SizedBox(height: 16),
                Text('${s.platformName(p.id)} · ${p.id}', style: mac.headline),
                const SizedBox(height: 6),
                _monoBlock(context, platformRegistryText(p)),
              ],
            ],
          ),
        );
      },
    );
  }
}

/// Raw publish.json viewer/editor. JSON is validated before save;
/// an invalid document shows the parser error and writes nothing.
class _JsonEditorSheet extends StatefulWidget {
  final AppStore store;
  final String initial;
  const _JsonEditorSheet({required this.store, required this.initial});
  @override
  State<_JsonEditorSheet> createState() => _JsonEditorSheetState();
}

class _JsonEditorSheetState extends State<_JsonEditorSheet> {
  late final TextEditingController _controller = TextEditingController(
    text: widget.initial,
  );
  String? _error;
  bool _saving = false;

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  Future<void> _save() async {
    final store = widget.store;
    final s = store.s;
    final check = validatePublishJsonText(_controller.text);
    if (check.error != null) {
      setState(() {
        _error = check.error == 'notObject'
            ? s.t('dev.jsonNotObject')
            : s.t('dev.jsonInvalid', {
                'error': check.error!.substring('invalid|'.length),
              });
      });
      return;
    }
    setState(() {
      _error = null;
      _saving = true;
    });
    try {
      await store.saveRawPublishJson(_controller.text);
    } catch (e) {
      if (mounted) {
        setState(() {
          _saving = false;
          _error = s.t('saveFailed', {'error': s.localizeError(e)});
        });
      }
      return;
    }
    if (!mounted) return;
    Navigator.of(context).pop();
    showToast(context, s.t('dev.jsonSaved'), success: true);
  }

  @override
  Widget build(BuildContext context) {
    final mac = context.mac;
    final s = widget.store.s;
    final ep = widget.store.episode;
    return GlassSheet(
      title: s.t('dev.rawJson'),
      width: 760,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            ep == null
                ? s.t('dev.noEpisode')
                : s.t('dev.rawJsonSub', {
                    'name': '${ep.displayTitle} (${ep.id})',
                  }),
            style: mac.caption,
          ),
          const SizedBox(height: 4),
          Text(s.t('dev.rawJsonNote'), style: mac.caption),
          const SizedBox(height: 12),
          MacTextField(
            controller: _controller,
            maxLines: 24,
            onChanged: (_) {
              if (_error != null) setState(() => _error = null);
            },
          ),
          if (_error != null) ...[
            const SizedBox(height: 10),
            Text(_error!, style: TextStyle(fontSize: 12, color: mac.redText)),
          ],
          const SizedBox(height: 16),
          Row(
            mainAxisAlignment: MainAxisAlignment.end,
            children: [
              GlassButton(
                label: s.t('cancel'),
                onTap: () => Navigator.of(context).pop(),
              ),
              const SizedBox(width: 8),
              GlassButton(
                label: s.t('save'),
                prominent: true,
                onTap: _saving ? null : _save,
              ),
            ],
          ),
        ],
      ),
    );
  }
}
