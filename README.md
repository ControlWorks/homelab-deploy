# HomeLab Deploy v1.0

A Windows 11 home-lab provisioner with a PySide6 desktop app, PowerShell prerequisite helper, Docker Compose generator and a Python CLI. Built for a **new and independent household**, not a migration of an existing server.

> **First release candidate:** the source, dry-run and unit tests have been checked in a Linux build environment. It has not yet been deployed on Windows or against live service APIs. Test on a spare Windows laptop before moving any important data or changing home-network DNS.

## PC requirements

Windows 11 64-bit (x64) is the supported live-deployment target for this release. The following sizing tiers are planning estimates, **not benchmarked performance guarantees**. Docker Desktop's Windows prerequisites establish the minimum; the chosen media workload determines CPU and storage requirements.

| Component | Minimum / small test stack | Recommended / everyday home lab |
|---|---|---|
| Operating system | Supported Windows 11 x64 | Current supported Windows 11 x64 |
| Processor | 64-bit CPU with SLAT and hardware virtualization; modern 4-core CPU recommended for useful testing | Recent 6-core or better Intel Core i5 / AMD Ryzen 5 class CPU |
| Memory | 8 GB total RAM (Docker Desktop minimum; select fewer services) | 16 GB for the core stack; 32 GB for larger workloads or multitasking |
| System storage | SSD with about 50 GB free before deployment | 100 GB+ free SSD space for Windows, images, databases and growth |
| Media storage | Separate free capacity based on actual library and downloads | 1 TB+ additional SSD/HDD capacity as needed, plus separate backup storage |
| Network | Reliable internet for setup; trusted home LAN | Wired Gigabit Ethernet preferred; stable private IP if sharing Plex/DNS |
| Graphics | No dedicated GPU required for this release | GPU optional; hardware transcoding is not configured in v1.0 |

### Required software

- A supported Windows 11 x64 installation with virtualization enabled in BIOS/UEFI.
- WSL 2 version 2.1.5 or newer; use a current supported version.
- Current Docker Desktop, started in Linux-container mode, with Docker Engine **28+** and Compose v2.
- Python 3.11 or 3.12 (3.12 recommended for the source launcher and required for the local packaging script); the eventual portable build will bundle the GUI runtime, not Docker.
- Internet access for installation, image retrieval and optional external account integrations. A particular Debrid subscription is **not** required.
- Administrator access may be needed to install system prerequisites; daily provisioning itself does not intentionally request elevation.

Check hardware/runtime prerequisites using `Prepare-Windows.ps1` with no switches. It reports the system, RAM, drives and available tools without provisioning. Run with selected installation switches only if you want to make that change.

**Plex sizing:** a low-power laptop can work for a small library via direct play. Software transcoding costs substantially more CPU, especially for multiple streams or high-resolution media. Do not assume any laptop can transcode 4K. Dedicated GPU passthrough is not implemented. Configure the laptop to remain awake when it is expected to serve clients; do not rely on an unreliable laptop for household DNS.

Official requirements: [Docker Desktop for Windows](https://docs.docker.com/desktop/setup/install/windows-install/), [WSL guidance](https://docs.docker.com/desktop/features/wsl/best-practices/), [Plex Media Server requirements](https://support.plex.tv/articles/200375666-plex-media-server-requirements/).

## Quick start — on the target laptop

1. Extract this entire ZIP into a writable folder, for example `C:\HomeLabDeploy`. Do not extract into an existing server's application directory.
2. Install [Python 3.12 x64](https://www.python.org/downloads/windows/) (including the Python launcher), then install and start a current [Docker Desktop](https://docs.docker.com/desktop/setup/install/windows-install/) with Linux containers, WSL 2 and Engine 28+. Accept the appropriate license terms for your own use.
   - **Optional:** from PowerShell in the extracted folder, run ` .\Prepare-Windows.ps1 ` for a read-only prerequisite report. Run ` .\Prepare-Windows.ps1 -InstallDocker ` only if you want WinGet to install Docker. The optional `-EnableWSL` switch may require elevated PowerShell and a Windows restart; do not combine with other switches until WSL is ready. If your local execution policy prevents the script, inspect it and use your organization's approved execution process or install the dependencies manually.
   - Enable virtualization in firmware if WSL 2 requires it. Docker Desktop may require signing out/in or rebooting. Open Docker and verify the engine is running; select **Start Docker Desktop when you sign in** if desired.
3. Double-click **Start-HomeLab.cmd**. It makes a local Python virtual environment and installs the pinned GUI dependency, then launches the application. Internet access is required for dependency and container image downloads.
4. Choose a **new dedicated** deployment folder, separate media location (or the default `media` child folder), and services. For a small laptop, start with Plex, Prowlarr, Radarr, Sonarr and Homepage; add the optional downloader only if you need it. See [first-run guide](docs/FIRST-RUN.md).
5. Click **Preview plan**. The preview makes no files or changes. Check folders, selected services, port bindings, and optional LAN exposure.
6. Click **Deploy**. Wait for the Docker commands to complete, then review **Operations & logs → Status**, and finish the account and app onboarding.
7. Open the Onboarding tab and follow the integration checklist. Add authorized indexers in Prowlarr and select the download client if any. The built-in Connect Prowlarr workflow can add missing Arr root folders and application links using the owner's keys; inspect results in Prowlarr.
8. Test each service locally before attempting LAN access. For AdGuard, follow the network safety checklist before changing a single client. Do not set router DNS until the owner confirms it works and understands the fallback.

## Catalog

| Component | Local access | Purpose |
|---|---|---|
| Plex | http://127.0.0.1:32400/web | Stream a personal, lawful media library |
| Radarr | http://127.0.0.1:7878 | Movie library |
| Sonarr | http://127.0.0.1:8989 | TV library |
| Prowlarr | http://127.0.0.1:9696 | Indexer manager/search |
| Pulsarr | http://127.0.0.1:3003 | Plex watchlist integration |
| SuggestArr | http://127.0.0.1:5000 | Recommendations |
| qBittorrent (optional, free) | http://127.0.0.1:8080 | Independent download client |
| RDTClient (optional) | http://127.0.0.1:6500 | Debrid client candidate; not mandatory |
| AdGuard Home | http://127.0.0.1:3002 initially; :8081 after choosing internal HTTP port 80 | DNS filtering |
| Uptime Kuma | http://127.0.0.1:3001 | Monitoring |
| Homepage | http://127.0.0.1:3000 | Dashboard with generated service links |
| PlexTraktSync (optional) | CLI onboarding required | Watch history |
| iSponsorBlockTV (optional) | CLI pairing required | Sponsor segment skipping |
| Tailscale (native, optional) | Windows tray | Private remote connectivity |

**No Debrid subscription is required.** Prowlarr's search and indexer management work without a download client. If you want transfers and imports, configure an appropriate client such as qBittorrent; select only lawful, authorized sources. No indexer accounts, tracker lists, media, subscriptions, or downloads are bundled.

## Command line

From the extracted directory with Python 3.11+; CLI requires only the standard library.

```powershell
py -3.12 -m homelab.cli catalog

# Read-only; no files created or Docker required.
py -3.12 -m homelab.cli --root "C:\HomeLab\server" plan --media "D:\HomeMedia" --services plex,radarr,sonarr,prowlarr,qbittorrent,homepage

# Same parameters as the plan, with a confirmation prompt.
py -3.12 -m homelab.cli --root "C:\HomeLab\server" deploy --media "D:\HomeMedia" --services plex,radarr,sonarr,prowlarr,qbittorrent,homepage

py -3.12 -m homelab.cli --root "C:\HomeLab\server" status
py -3.12 -m homelab.cli --root "C:\HomeLab\server" links
py -3.12 -m homelab.cli --root "C:\HomeLab\server" connect-arr --apps radarr sonarr
py -3.12 -m homelab.cli --root "C:\HomeLab\server" backup --destination "E:\HomeLabBackups"
py -3.12 -m homelab.cli --root "C:\HomeLab\server" deploy --existing
```

For LAN access, explicitly add `--lan-plex --lan-ip 192.168.1.50` **using this laptop's actual private IP**, before first deploy. Optionally add `--lan-dns` only on a trusted private LAN. Admin UIs stay loopback-only. The application intentionally does not alter the router, firewall or DNS.

Other operations: `start`, `stop`, `update`, `remove` (containers and network only, data retained), `activate plextraktsync`, `activate isponsorblocktv`. The app takes no unattended account actions; certain destructive/disruptive commands ask for confirmation. The `--yes` flag deliberately skips the prompt for automation.

## Architecture and DevOps choices

- Single Compose project name derived from the full target path; no fixed container names.
- Generated `compose.json` uses the Docker Compose model (JSON is a valid YAML subset); no credential/config exports from an existing server.
- Named Docker volumes hold persistent app databases; host media folder is bind-mounted across applications under a common path. Plex has read-only media access.
- Separate profile-gated services for interactive login/pairing; no activation until the owner authorizes setup. 
- Idempotent rerun for the **same** deployment settings. Existing files are preserved; mismatched settings or manual Compose edits are refused. Service selection and LAN settings are immutable from the installer in v1; changing them requires a future migration workflow or a new independent project.
- Local-only admin endpoints by default; no Docker socket mount or privileged containers. Plex and DNS may be deliberately bound to the laptop's private LAN IP.
- Images are pulled from upstream documented registries. Most are floating stable/latest tags; production releases should pin and verify immutable digests following a Windows smoke test.
- No live Docker operations outside Windows or against a remote Docker context. Docker Engine 28+ required for localhost binding isolation.
- Source control CI runs tests on Windows and Linux and builds an unsigned Windows application via PyInstaller. No GitHub account or repository is modified automatically.
- Optional Tailscale installed natively using the prerequisite helper, rather than unsafe automatic joining of a tailnet.
- Ansible/Linux support, automatic scheduled backups, automatic indexer provisioning, health monitor provisioning, cross-machine restore and automatic WAN access are **not** features of this version.

## Build a portable executable or develop

```powershell
.\Build-Installer.ps1
# Copies dependencies into dist\HomeLabDeploy; keep the full folder together.
```

The executable is unsigned and not included in the source release; build it on Windows or run the supplied CI workflow after pushing the source to your own repository. PyInstaller's output is a one-folder portable application, not an MSI. Keep this README, docs and prerequisite helper alongside it.

Test without installing PySide6 or Docker:

```powershell
py -3.12 -m unittest discover -s tests -v
py -3.12 -m compileall -q homelab launch_gui.py
```

See [first-run](docs/FIRST-RUN.md), [operations & backup](docs/OPERATIONS.md), [research & verification](docs/VERIFICATION.md), and [Windows smoke test](docs/WINDOWS-TEST.md).

## License

A software license has not yet been selected. Public repository visibility alone does not grant permission to redistribute or modify the project. Third-party applications retain their respective upstream licenses.
