# First-run checklist

These are the required owner steps after installation. Never copy another household's API keys, session tokens, accounts, or media configurations. The installer creates empty persistent volumes.

## 1. Network and local accounts

The web interfaces are local to the target Windows laptop. Use the Connect & monitor tab to open them. Immediately create strong application admin passwords; do not expose these endpoints publicly.

- All containers share one private Compose network; **inside a container**, use the service DNS names below, not 127.0.0.1. On the Windows host, use the saved links in the desktop app or CLI `links`.
- For authentication and setup, follow the upstream UI. Never disable authentication merely to connect other apps.
- The following are service URLs seen from other containers:

| Service | Container URL |
|---|---|
| Plex | http://plex:32400 |
| Radarr | http://radarr:7878 |
| Sonarr | http://sonarr:8989 |
| Prowlarr | http://prowlarr:9696 |
| Pulsarr | http://pulsarr:3003 |
| SuggestArr | http://suggestarr:5000 |
| qBittorrent | http://qbittorrent:8080 (or saved mapped web port) |
| RDTClient | http://rdtclient:6500 |

## 2. Plex and library folders

Open the saved Plex link (default http://127.0.0.1:32400/web) and sign in as the intended Plex server owner. Finish the claim/first-run flow. Set Movies to `/data/movies`, TV to `/data/tv`. Files in the chosen Windows media folder are visible through these paths. If Plex claiming fails under bridge networking, stop here and use the official [Plex Docker claim instructions](https://github.com/plexinc/pms-docker#usage); claim tokens expire quickly. Do not paste a token into the project's tracked Compose file.

For LAN streaming, choose LAN Plex and the target laptop's own private IPv4 before deploying. Keep the laptop on a trusted private network, do not forward ports on the router, and turn off automatic remote access if it attempts UPnP. Verify that only authorized accounts can reach the library. Plex is using bridge mode: DLNA, LAN discovery, direct external access, and GPU transcoding have **not** been enabled or validated. Treat the release as software-transcode/direct-play only. A Plex account's playback and remote limitations may apply.

## 3. Prowlarr with or without Debrid

Prowlarr's built-in provider definitions are available after it starts. Use **Indexers → Add Indexer**, select sources you are entitled to use, enter your own site/API credentials if applicable, and Test/Save. No third-party site account is created or copied by the installer. Indexer availability, permitted use, and categories depend on the provider.

You can run Prowlarr on its own with no download client at all: search and inspect results with the web UI.

For Radarr and Sonarr, finish their initial authentication, then choose **Auto-connect Prowlarr + Arr** in the Connect & monitor tab. This reads API keys privately from the running managed containers. Use the manual key fallback if needed. This optional helper:
- validates the locally managed running services;
- creates missing root folders at `/data/movies` or `/data/tv`;
- adds new app links using the installed Prowlarr schema and Add/Remove-only sync;
- never replaces a conflicting existing link, stores keys in the installer, automatically adds indexers, or logs API responses.
If an endpoint rejects a request, use the UI below. Changes completed before an error remain; the add-only steps can be rerun.

Manual fallback: inside Prowlarr Settings → Apps, add Radarr and/or Sonarr. Enter `http://prowlarr:9696` as the Prowlarr URL, the target's container URL from the table, and that target's API key. Choose Add and Remove Only, Test, Save, then review the synchronized indexers in your Arr app. Only compatible categories are synced. Add missing root folders in each Arr app if necessary. Choose an appropriate quality profile yourself.

### Download client choices

**None:** Prowlarr can search, but it does not download or import content.

**qBittorrent (free and no Debrid account):** select it in Deploy. Open the saved qBittorrent link (default http://127.0.0.1:8080). Obtain its temporary first-run admin password from the container's own log; in the managed project folder open PowerShell and run `docker compose -f compose.json logs qbittorrent`. Do not share this output. Change the admin password in the web UI, set the default save path to `/data/downloads`, and use the Arr Download Clients settings to add `qbittorrent`, the saved qBittorrent web port (default `8080`), with its own username and password. Test the connection or choose **Connect qBittorrent to Arr** in the app after setting the path and password. The helper uses the installed Arr schema, tests the connection before adding it, and never replaces existing clients. If category folders are used, ensure they remain under `/data/downloads`. Radarr and Sonarr see the same path. Incoming torrent-peer port forwarding is not enabled; transfers may be slower or less available. Disable unwanted automatic downloads and test with content you have permission to download.

**RDTClient (optional):** this is one documented Debrid client option; there was not enough evidence to verify that it was the exact software used on the reference server. Confirm it supports your intended provider and select it only if wanted. Create its local admin credentials, use your own provider account and configure download/mapped paths consistently as `/data/downloads`. Follow its vendor documentation for your provider and the supported Arr client protocol. Debrid service subscriptions, API keys and terms are independent of this project.

Other downloader options, including Usenet clients, are not automated by this installer. No downloading is configured by default.

## 4. Pulsarr and SuggestArr

Pulsarr: create a local admin, connect your own Plex account, then add the configured Radarr/Sonarr using their container URLs and API keys. Review watchlist permissions, quality profiles, root folders, and monitoring behavior before enabling automated requests.

SuggestArr: finish its wizard using your own media server and any required metadata API credentials. Use the Arr container URLs if choosing direct integration. Review recommendations and request limits before enabling automatic requests.

## 5. Uptime Kuma and Homepage

Create a Uptime Kuma account. If AutoKuma was selected, use **Create automatic Kuma monitors** to store its local credentials in restricted files and activate it. Open Kuma and confirm generated monitors. If setup fails, add HTTP monitors using the container URLs, not 127.0.0.1, for services running in the same Compose network. Authentication-required applications can return 401/redirects, so choose a documented health endpoint or an appropriate expected status. Configure Discord alerts using your own webhook if you want them. Test an alert intentionally.

Homepage is populated with local service links. Edit the local `homepage/services.yaml` after deployment if desired; it is not overwritten on normal reruns. It does not automatically add widgets or access Docker's management socket. AdGuard's dashboard link targets its admin port after the wizard.

## 6. AdGuard Home

Open the saved AdGuard wizard link (default http://127.0.0.1:3002). During setup, choose internal web interface port 80 and DNS port 53, listening on the container interfaces. Create a strong password. Then open the saved published admin UI (default http://127.0.0.1:8081). Apply an optional filter profile after logging in. The balanced profile adds the AdGuard DNS and HaGeZi Normal lists; the threat-intelligence profile adds HaGeZi TIF. Existing lists are preserved, including disabled lists. Enter the exact trusted public HTTPS YouTube filter URL if desired; it is not included by default.

Initially, test on this computer only:
```powershell
nslookup example.org 127.0.0.1
```
If opted into LAN DNS, test from another device using the laptop's actual private IP, first checking the Windows firewall/private network rules. Docker Desktop DNS (UDP/TCP 53) may encounter Windows port reservation or networking constraints. Do not stop system DNS services or disable firewall protection to make this work.

Only after both DNS and fallback have been tested should the owner consider changing one test client's DNS, then potentially the router's DNS. Write down the old router settings, keep a working fallback, and know how to revert them. Do not use the laptop's DNS server if it sleeps or lacks reliable connectivity. Never expose DNS to WAN. AdGuard DNS filtering does not guarantee blocking YouTube ads.

## 7. Optional Tailscale

Install only on the target laptop:
```powershell
.\Prepare-Windows.ps1 -InstallTailscale
```
Sign in using the owner's account in the Windows system tray. The app does not configure Serve, Funnel, exit nodes or advertise routes. Local-only web UIs are not automatically published to the tailnet; review private access separately, keeping authentication in place.

## 8. Optional PlexTraktSync and iSponsorBlockTV

Select these during deployment, but they remain staged until paired. Run these commands in the deployment folder containing `compose.json`, not the source folder.

PlexTraktSync:
```powershell
docker compose -f compose.json run --rm plextraktsync login
docker compose -f compose.json run --rm plextraktsync trakt-login
```
Follow the prompts and the current [upstream authentication instructions](https://github.com/Taxel/PlexTraktSync). Depending on version, the login command may start the Trakt flow itself; skip redundant authentication when already completed. Confirm the intended Plex server and Trakt account. Test before enabling watch/sync: a synchronization can change ratings or watch history on both accounts. Once satisfied, activate via the app (or `docker compose -f compose.json up -d plextraktsync`).

iSponsorBlockTV:
```powershell
docker compose -f compose.json run --rm isponsorblocktv --setup-cli
```
Follow the upstream pairing prompts and enter the owner's YouTube TV link code. Manual pairing is recommended because Docker Desktop may not support LAN discovery. If the image does not offer this CLI flag, consult the project's current [installation guide](https://github.com/dmunozv04/iSponsorBlockTV). Activate in the app once paired.

Do not share configuration volumes or pairing codes. TV/client compatibility varies; sponsor skipping does not guarantee the removal of ordinary ads.


## Whole-system monitoring and maintenance

- **Maintainerr:** open its local link and complete initial auth and integration setup using the selected apps' container addresses (e.g. `http://radarr:7878`). Review and test rules before enabling any cleanup; confirm the exact scope and backup media. No rules or credentials are shipped. See https://docs.maintainerr.info/.
- **Beszel:** open Hub, create its local administrator and add a system, then use the Windows section of https://beszel.dev/guide/agent-installation to enroll the native agent. Select the generated key/token and use the saved localhost Hub address as the outbound Hub URL. Do not open an inbound firewall port unless required and explicitly approved. A Docker/WSL agent alone does not prove physical Windows disk metrics. In the native service settings set `EXTRA_FILESYSTEMS` to your actual media-drive letters (such as `D:,E:`), following the guide. Verify the drive capacity and free space against Windows Explorer. Configure disk usage warnings (e.g. 85% warning and 95% critical as supported), CPU/RAM alarms and a notification destination, then test delivery.
- **Speedtest Tracker:** open the local dashboard, follow the upstream first-login instructions, immediately rotate initial credentials, configure speed/latency thresholds for your actual internet plan and connect notifications. The installer stages a two-hour test schedule by default; avoid this preset on metered connections. A test consumes bandwidth and measures the whole path, not proof of ISP throttling. See https://docs.speedtest-tracker.dev/getting-started/installation/using-docker-compose and https://docs.speedtest-tracker.dev/getting-started/environment-variables.
- **Central alerts:** configure the same private Discord destination independently in each supported tool; do not put webhook keys into the installer or repository. Test alerts and recovery. Kuma checks app reachability, not every application function. The Verify button also reports actual Windows free space for your selected paths, but is a manual snapshot, not continuous monitoring.
- **Dashboard:** Homepage is populated with selected local app links. Use the installer's Connect & monitor tab and this first-run guide for onboarding. Live widget/API configuration remains manual.
