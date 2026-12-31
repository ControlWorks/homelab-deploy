# Windows acceptance checklist

Use a spare Windows 11 computer with no important data or existing services. For initial tests, leave LAN Plex/DNS off and do not change router DNS. Docker Desktop with WSL 2 requires hardware virtualization, supported Windows version and adequate RAM/disk. A modern x64 laptop with SSD and 16 GB RAM is a practical starting point, not a guarantee; capacity scales with media and usage.

- [ ] Inspect the ZIP and source. Install Python 3.12, WSL 2 and current Docker Desktop manually or using the optional helper. Reboot if prompted.
- [ ] Confirm `docker info`, `docker compose version`, and engine version 28+.
- [ ] Double-click launcher. Confirm GUI opens, tabs are usable and window resizes without clipping.
- [ ] Preview Prowlarr and Homepage only. Confirm preview creates no target folders. Deploy and confirm both pages open.
- [ ] Check `docker compose -f compose.json config --quiet` in the deployment folder, and inspect container statuses.
- [ ] Stop and restart. Repeat Deploy using existing settings; confirm no duplicate containers and existing settings persist.
- [ ] Prepare a fresh second project with new ports/services where possible; verify conflicting ports are rejected before any deployment, without stopping the first.
- [ ] On a fresh project (stop/remove previous test containers first), install full core stack plus qBittorrent, not RDTClient. Confirm all web interfaces and app onboarding.
- [ ] Add a legal test indexer, verify Prowlarr search works with no configured downloader; then configure qBittorrent and test an authorized transfer/import.
- [ ] Run Connect Prowlarr twice; verify no duplicate root folders or app links. Test keys are never printed by tool.
- [ ] Test optional Pulsarr, SuggestArr, Uptime Kuma monitors, and optional TV pairing with owner credentials. Avoid automatic unintended requests.
- [ ] Confirm admin web interfaces cannot be reached from another host on the LAN. Test opted-in Plex and AdGuard DNS separately on a trusted LAN only.
- [ ] Make a separate backup. Check SHA-256 hashes, confirmed service restart and recovery on a disposable volume.
- [ ] Test restart Windows and Docker Desktop login startup. Check stopped services stay stopped. Test Update only with an app backup.
- [ ] Run Windows build script; launch the unsigned EXE on a second Windows test machine using the whole distribution directory.
- [ ] Pin reviewed image digests and record app versions before recommending the installer for daily use.

## Additional v1.1 beta cases (pending)

- Test on a fresh isolated Windows 11 x64 host, not your production home lab.
- Scan before and after Docker/WSL installation. Test presets. Occupy a chosen web port with a harmless test process; confirm preview remaps it without stopping the process. Confirm DNS port 53 conflicts stop AdGuard deployment rather than changing the OS.
- Test automatic local keys after onboarding, manual fallback, repeat add-only Arr connections, then test optional qBittorrent with owner-created credentials and authorized content.
- Activate AutoKuma after creating a local Kuma account. Check monitor count, status and that no existing manual monitor is removed; intentionally stop one disposable service. Verify secret file permissions.
- Apply an AdGuard profile after the wizard, repeat it, and verify enabled rules and DNS resolution. Do not change router DNS until a separate confirmed test.
- Verify interrupted initialization and rerun; back up the isolated project, check archive hashes and confirm services restart. Do not share archives: persistent app data may include login secrets. AutoKuma credential files are intentionally excluded from backups; reauthorize after recovery.


## RC1 monitoring acceptance
- [ ] Launch Maintainerr, leave rules off, connect test apps and simulate a non-destructive rule.
- [ ] Launch Beszel Hub, pair a Windows native agent and confirm the actual media-drive reading; test an alert.
- [ ] Launch Speedtest Tracker on mapped port, change initial credentials, run a test, verify schedule and test threshold notification.
- [ ] Confirm the encryption key survives a restart and private backup.
- [ ] Confirm new app links and Kuma monitor definitions; check actual media-drive free space from Verify.
