# ADR-019: Kiosk lockdown: dedicated user and compositor session, Chromium managed policy, forbidden flags, embed sandbox, physical inputs
Date: 2026-12-10 · Status: Proposed (pending Gate 1; USBGuard pending acceptance) · Deciders: solution-architect, security-reviewer, devops-engineer
Threat model: DF-01 (browser part), DF-02, DF-07 (Chromium traffic), AC-03, AC-11 · Controls: SEC-26, SEC-27, SEC-39

## Context
The kiosk is a full browser on a wall screen in a room with kids and guests. Ways out include a USB keyboard (labwc keybinds, Alt+F4, Ctrl+Alt+F2 VT switch), long-press context menus, file chooser dialogs, `chrome://` pages and DevTools. On Pi OS the first user has passwordless sudo, so an escape could become root, and with it `.env`, the DB and every child photo (DF-02). A browser that can navigate anywhere is also the delivery path for DNS rebinding (DF-01). Chromium's background traffic (Safe Browsing, metrics, translate, component updater) breaks "zero outbound" (DF-07).

## Options considered
1. **Chromium `--kiosk` in the desktop user's session.** What most tutorials do; the escape gives the first user, who has sudo.
2. **A dedicated, unprivileged kiosk user in its own minimal compositor session + Chromium enterprise policy + SPA-level hardening.** Uses supported Chromium policy files; no custom browser build.
3. **A custom WebView shell (e.g. Cog/WPE).** Smaller surface, but REQ §3 fixes Chromium, and media embeds are less tested.

## Decision
Option 2.

**Session (SEC-26)**
- kiosk.service runs labwc + Chromium as `fc-kiosk` (ADR-018): not in `sudo`, not the Pi OS first user, no access to the data dir or env files.
- labwc config for that user has **all keybinds removed** (no terminal, launcher, window switching or close) and no root menu.
- VT switching is disabled (`logind` `NAutoVTs=0`, `ReserveVT=0`, no getty on tty2+; compositor `DontVTSwitch` equivalent).
- Auto-login is to the kiosk session only.

**Chromium managed policy** `/etc/chromium/policies/managed/fc.json` (root-owned, 0644), applied by `install.sh`:
`URLBlocklist ["*"]`, `URLAllowlist ["http://127.0.0.1:8000/*"]` (plus approved embed origins only, per ADR-011), `DeveloperToolsAvailability=2`, `AudioCaptureAllowed=false`, `VideoCaptureAllowed=false`, `DownloadRestrictions=3`, `PrintingEnabled=false`, `BrowserSignin=0`, `SyncDisabled=true`, `PasswordManagerEnabled=false`, `TranslateEnabled=false`, `MetricsReportingEnabled=false`, `SafeBrowsingProtectionLevel=0` (no outbound; acceptable because the URL allow-list applies), `ExtensionInstallBlocklist ["*"]`, `IncognitoModeAvailability=1`, `AllowFileSelectionDialogs=false`. Component updates and background networking are disabled by policy where available.

**Flags.** Required: `--kiosk --noerrdialogs --disable-pinch --overscroll-history-navigation=0 --autoplay-policy=no-user-gesture-required`, with a private `--user-data-dir` under `fc-kiosk`'s home. **Forbidden** (a CI check greps `scripts/kiosk.sh` and the unit file): `--remote-debugging-port`, `--no-sandbox`, `--disable-web-security`, `--allow-running-insecure-content`, and a `--user-data-dir` in a shared location.

**SPA hardening (frontend-engineer, ADR-013).** The SPA disables the context menu, long-press text selection and drag; it never opens new windows; external links do not exist in kiosk views.

**Embeds (SEC-27; Gate-P8/P9, only if C3/C4/C5 are approved).** `<iframe sandbox="allow-scripts allow-same-origin allow-presentation">` with no `allow-top-navigation*`, `allow-popups` or `allow-forms`; `allow="autoplay; encrypted-media; fullscreen"` only; `referrerpolicy="no-referrer"`. `postMessage` handlers check `event.origin` against an exact list and validate the message schema. CSP `frame-src` lists exact hosts, and the Chromium URL allow-list is widened only for those hosts. YouTube uses `youtube-nocookie.com`; no Google or Spotify account is ever signed into the kiosk profile.

**Physical inputs (SEC-39; "Should")**
- P1 (HAL, ADR-012): button debounce; at most 5 events per second accepted per button; long-press semantics per A-15; no button combination grants admin or changes security settings.
- Gate-P11, if the human accepts it: USBGuard (or a udev rule) allowing only the known mic, speaker, touchscreen and mass-storage classes, which blocks new HID keyboards. Recommended alongside an enclosure that covers the SD card and spare USB ports.

## Consequences
- A USB keyboard gets, at worst, a browser restricted to the app's own origin, running as a user with no privileges and no data.
- Approved embeds need three coordinated changes (CSP, URL allow-list, iframe sandbox). Each integration's ADR amendment lists them.
- Safe Browsing is off; acceptable because the browser cannot reach arbitrary URLs.
- Debugging the kiosk on a device requires temporarily editing the policy as root; document this in the runbook (devops), never by adding a forbidden flag.

## Verification
US-008 ACs: Chromium runs as a non-sudo user; the policy file is present; `kiosk.sh` contains no forbidden flag; navigating to any non-allow-listed URL is blocked; a USB keyboard cannot open a terminal, switch VT or close the browser (manual on-device check at end of P1, THREAT-MODEL §11).
