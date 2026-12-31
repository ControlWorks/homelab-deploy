# HomeLab Deploy v1.0 Release Candidate 1

A Windows-first, repeatable home-lab deployment tool. Build a private media, DNS and monitoring stack from a guided desktop application or CLI. **Release candidate for fresh installations only — not a migration tool.** This is an independent project; neither Docker Desktop nor the bundled upstream apps are redistributed here.

## PC requirements

| | Minimum | Recommended |
|---|---|---|
| OS | Supported Windows 11 x64, WSL 2, virtualization enabled | Current Windows 11 |
| CPU | 64-bit CPU with SLAT, 4 cores suggested | 6–8 cores |
| RAM | 8 GB (small preset only) | 16 GB media / 32 GB full stack |
| Disk | 50 GB free for Docker/apps; separate space for media | SSD, 100 GB+ free plus 4 TB or more for larger libraries (optional) |
| Network | Internet for initial downloads | Ethernet and a stable private LAN IP for LAN services |
| Docker | Latest Docker Desktop, Linux containers, Engine 28+ | Local Desktop context, no remote contexts |

Docker Desktop has its own license and requirements. A GPU is not necessary for direct play, and GPU transcoding is not configured. Windows restart, first-time container pulls and account authorization can significantly affect setup time.

## Quick start

1. Extract the full source ZIP. For the source launcher, install Python 3.11 or 3.12 x64 and run `Start-HomeLab.cmd`. This creates a local virtual environment. For a packaged build, extract the entire unsigned Windows artifact folder and launch `HomeLabDeploy.exe`. The artifact comes from GitHub Actions, if packaging succeeds.
2. Open **Check PC**, scan the hardware and install WSL 2/Docker Desktop if needed. Follow vendor prompts; restart if needed. Open Docker Desktop and switch to Linux containers.
3. **Select & deploy**: choose a preset or customize services, select a fresh deployment folder and separate media folder. Optional Plex LAN / DNS LAN access requires the laptop's private IPv4 address. Preview port mappings and confirm deployment.
4. **Connect & monitor**: complete the apps' first-run accounts, auto-connect Arr and optionally qBittorrent, set up Kuma monitors and AdGuard filters. See [first-run checklist](docs/FIRST-RUN.md).
5. **Operations & logs**: verify reachability, back up state, start/stop/update the managed project.

### What's new

- Maintainerr: unconfigured media retention; no automatic deletion rules shipped.
- Beszel: local hub, native Windows agent setup guide; physical host and extra filesystem monitoring require pairing.
- Speedtest Tracker: SQLite, private random application key, loopback-only dashboard, two-hour test schedule; custom thresholds and alerts require onboarding.
- Read-only storage checks on the selected deployment and media paths during verification.
- Four presets: Lightweight media, Media server, Network essentials, Complete home lab.
- Read-only hardware/WSL/Docker readiness check and explicit prerequisite installation buttons.
- Auto-select alternate web ports if occupied; preserve existing managed mappings. DNS TCP/UDP 53 must be available; never stops an existing resolver.
- Automatic local API-key discovery for Radarr, Sonarr and Prowlarr with masked manual fallback; add-only library folders and Prowlarr links.
- Optional qBittorrent integration after creating its local credentials and defining the download path. Prowlarr can search without any download client; no Debrid dependency.
- AutoKuma prepares HTTP/TCP reachability monitors for selected services, activated only after you create the local Kuma account. No Docker socket mount.
- Optional balanced or threat-intelligence AdGuard profile. Supply your exact custom HTTPS blocklist URL if desired. No guaranteed YouTube ad blocking. iSponsorBlockTV is an optional, manually paired TV tool.
- Recover initial configuration generation after interruption; preserve volumes/media on removal; reject modified Compose files and existing unmanaged folders.

### Service selection

| Service | Purpose | Default host port |
|---|---|---|
| Plex | Personal media | 32400 |
| Radarr / Sonarr | Movie / TV library management | 7878 / 8989 |
| Prowlarr | Indexer manager | 9696 |
| Pulsarr / SuggestArr | Watchlists / recommendations | 3003 / 5000 |
| qBittorrent / RDTClient | Optional independent downloaders | 8080 / 6500 |
| Maintainerr | Library maintenance | 6246 |
| Beszel Hub | Host monitoring (native agent required) | 8090 |
| Speedtest Tracker | Internet performance history | 8765 |
| Homepage | Dashboard | 3000 |
| Uptime Kuma / AutoKuma | Monitoring | 3001 / none |
| AdGuard Home | DNS filtering | 3002 wizard, 8081 admin, 53 DNS |
| PlexTraktSync / iSponsorBlockTV | Optional authorized sync / TV pairing | none |

All web admin endpoints are loopback-only; the app uses saved actual port mappings. Only explicit Plex and DNS LAN opt-ins bind to another private address. Tailscale is a separate native install. The app does not change the router, Windows firewall, or system DNS; do not expose administration ports to the internet.

## CLI

```powershell
python -m homelab.cli preflight
python -m homelab.cli --root "$env:LOCALAPPDATA\HomeLabDeploy\release-candidate" plan
python -m homelab.cli --root "$env:LOCALAPPDATA\HomeLabDeploy\release-candidate" deploy
python -m homelab.cli --root "$env:LOCALAPPDATA\HomeLabDeploy\release-candidate" connect-arr --apps radarr sonarr
python -m homelab.cli --root "$env:LOCALAPPDATA\HomeLabDeploy\release-candidate" verify
```

Use `--existing` to rerun saved deployments. Add `--manual` to connect-arr for manual key entry. See `python -m homelab.cli --help`.

## Tests and release status

Local: 43 Python unit tests passed; syntax compilation passed for RC1. Prior beta tests are separate from this release candidate. GitHub Actions workflow runs Windows/Linux unit tests, isolated Linux Compose startup/reachability, offscreen Windows GUI smoke tests, and Windows executable packaging. See the repository's **Actions** page for actual results and unsigned artifact. These are not substitutes for testing Docker Desktop/WSL 2 on a real fresh Windows host.

**Pending:** RC1 CI results, live startup of the three new containers, native agent enrollment and real disk readings, speedtest dashboard and notification configuration, Maintainerr safe rule simulation, end-to-end Windows installation, permissions, localhost bindings, real application API/schema compatibility, AutoKuma authorization and monitor creation, account flows, DNS resolution, media playback and authorized download/import. New upstream mutable image tags can change behavior. Do not run against a deployment created by an older build; keep the original version or use a fresh folder. See [verification](docs/VERIFICATION.md) and [Windows checklist](docs/WINDOWS-TEST.md).

Use only content and indexers you are authorized to access. Accounts, subscriptions, download authorization, Plex/Pulsarr/SuggestArr/Trakt onboarding, and TV pairing are the owner's responsibility. Do not commit your generated deployment folder, credentials, logs, or backups.
