import 'package:flutter/cupertino.dart';

import 'glass.dart';
import 'login_state.dart';
import 'models.dart';
import 'sheets.dart' show GlassSheet;
import 'store.dart';
import 'theme.dart';
import 'widgets.dart';

Color loginColor(LoginStatus s, {bool dark = false}) {
  final mac = Mac(dark);
  return switch (s) {
    LoginStatus.confirmed => mac.greenC,
    LoginStatus.notLoggedIn => mac.redC,
    _ => mac.orangeC,
  };
}

String loginLabel(AppStore store, String platformId) =>
    store.s.t(switch (store.loginStatus(platformId)) {
      LoginStatus.confirmed => 'login.confirmed',
      LoginStatus.notLoggedIn => 'login.notLoggedIn',
      LoginStatus.expired => 'login.expired',
      LoginStatus.unknown => 'login.unknown',
    });

/// Warning shown when a platform is selected (or Fill is pressed)
/// while its sign-in is not confirmed. Names the platform(s) and
/// offers the check flow. Returns true when the user chose to
/// continue anyway (Fill path); false otherwise.
Future<bool> showLoginWarning(
  BuildContext context,
  AppStore store,
  List<String> ids, {
  bool fillGate = false,
}) async {
  if (ids.isEmpty) return true;
  final names = ids.map(store.s.platformName).join(store.s.t('joiner'));
  final allNotLoggedIn = ids.every(
    (id) => store.loginStatus(id) == LoginStatus.notLoggedIn,
  );
  final message = fillGate
      ? store.s.t('login.fillWarn', {'names': names})
      : ids.length == 1
      ? store.s.t(allNotLoggedIn ? 'login.warnOne' : 'login.unknownOne', {
          'name': names,
        })
      : store.s.t(allNotLoggedIn ? 'login.warnMany' : 'login.unknownMany', {
          'names': names,
        });
  final choice = await showGlassDialog<String>(
    context: context,
    builder: (context) {
      final mac = context.mac;
      return GlassSheet(
        title: store.s.t('loginStatus'),
        width: 520,
        // Enter = the prominent action (check sign-in).
        onEnter: () => Navigator.of(context).pop('check'),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                FadeSlideIn(
                  offset: const Offset(0, 6),
                  child: Icon(
                    CupertinoIcons.exclamationmark_circle_fill,
                    size: 20,
                    color: mac.orangeC,
                  ),
                ),
                const SizedBox(width: 10),
                Expanded(child: Text(message, style: mac.body)),
              ],
            ),
            const SizedBox(height: 14),
            for (final (i, id) in ids.indexed)
              FadeSlideIn(
                key: ValueKey(id),
                index: i,
                offset: const Offset(0, 6),
                child: Padding(
                  padding: const EdgeInsets.only(bottom: 8),
                  child: Row(
                    children: [
                      PlatformAvatar(platformById[id]!, size: 28),
                      const SizedBox(width: 10),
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
            const SizedBox(height: 10),
            Row(
              mainAxisAlignment: MainAxisAlignment.end,
              children: [
                GlassButton(
                  label: store.s.t(
                    fillGate ? 'login.continueAnyway' : 'login.later',
                  ),
                  onTap: () => Navigator.of(context).pop('continue'),
                ),
                const SizedBox(width: 10),
                GlassButton(
                  label: store.s.t('login.check'),
                  prominent: true,
                  onTap: () => Navigator.of(context).pop('check'),
                ),
              ],
            ),
          ],
        ),
      );
    },
  );
  if (choice == 'check' && context.mounted) {
    await runLoginCheck(context, store, ids);
    return false;
  }
  return choice == 'continue';
}

/// Check sign-in for [ids]: Python engine first when configured;
/// anything undecided falls back to the guided flow — open the
/// upload page, then the user confirms. Never fakes a result.
Future<void> runLoginCheck(
  BuildContext context,
  AppStore store,
  List<String> ids,
) async {
  if (ids.isEmpty) return;
  var pending = ids;
  if (store.pythonPath.trim().isNotEmpty) {
    final startWipe = store.wipeEpoch;
    showToast(context, store.s.t('login.checking'));
    pending = await store.checkLoginWithEngine(ids);
    if (!context.mounted || store.wipeEpoch != startWipe) return;
    if (pending.isEmpty) {
      final bad = ids
          .where((id) => store.loginStatus(id) != LoginStatus.confirmed)
          .toList();
      if (bad.isEmpty) {
        showToast(context, store.s.t('login.allConfirmed'), success: true);
      } else {
        await showLoginWarning(context, store, bad);
      }
      return;
    }
    if (pending.length < ids.length) {
      // Engine decided some; guide the rest.
    } else {
      showToast(context, store.s.t('login.engineFailed'), error: true);
    }
  }
  for (final id in pending) {
    if (!context.mounted) return;
    final p = platformById[id]!;
    await store.fs.openUrl(p.uploadUrl);
    if (!context.mounted) return;
    final answer = await showGlassDialog<bool?>(
      context: context,
      builder: (context) {
        final mac = context.mac;
        return GlassSheet(
          title: store.s.t('login.check'),
          width: 520,
          // Enter = Yes, I am signed in (the prominent action).
          onEnter: () => Navigator.of(context).pop(true),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  PlatformAvatar(p, size: 28),
                  const SizedBox(width: 12),
                  Expanded(
                    child: Text(
                      store.s.t('login.confirmBody', {
                        'name': store.s.platformName(id),
                      }),
                      style: mac.body,
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 18),
              Row(
                mainAxisAlignment: MainAxisAlignment.end,
                children: [
                  GlassButton(
                    label: store.s.t('login.later'),
                    onTap: () => Navigator.of(context).pop(null),
                  ),
                  const SizedBox(width: 10),
                  GlassButton(
                    label: store.s.t('login.no'),
                    onTap: () => Navigator.of(context).pop(false),
                  ),
                  const SizedBox(width: 10),
                  GlassButton(
                    label: store.s.t('login.yes'),
                    prominent: true,
                    onTap: () => Navigator.of(context).pop(true),
                  ),
                ],
              ),
            ],
          ),
        );
      },
    );
    if (answer != null) store.setLoginState(id, answer);
  }
}
