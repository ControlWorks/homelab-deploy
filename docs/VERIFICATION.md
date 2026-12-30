# Research and verification

## Scope and decisions before coding

Reviewed a reference Windows stack: Plex, Radarr, Sonarr, Prowlarr, Pulsarr, SuggestArr, RD Torrent Client on port 6500, Uptime Kuma, PlexTraktSync, AdGuard Home, Tailscale and iSponsorBlockTV. Homepage was a proposed addition. The exact RD Torrent Client repository could not be verified; RDTClient is an optional candidate, not a claim that it is the same package. qBittorrent was added as a free independent option. No personal paths, IP addresses, tokens, subscriptions, databases or accounts from the existing lab are imported.

A Docker Compose backend on Windows (WSL 2, Linux containers) replaces the existing native Windows-service procedure for most apps, specifically to make a new installation reproducible. Native Tailscale is a separate optional helper. Docker Desktop licensing and user sign-in requirements still apply.

Upstream sources reviewed (these are deployment reference URLs, not vendored code):
- Docker Desktop/WSL: https://docs.docker.com/desktop/setup/install/windows-install/ and https://docs.docker.com/desktop/features/wsl/
- Plex bridge networking: https://github.com/plexinc/pms-docker/
- Radarr, Sonarr, Prowlarr: https://docs.linuxserver.io/images/docker-radarr/ ; https://docs.linuxserver.io/images/docker-sonarr/ ; https://docs.linuxserver.io/images/docker-prowlarr/
- Prowlarr links and indexers: https://wiki.servarr.com/en/prowlarr/settings ; https://wiki.servarr.com/prowlarr/quick-start-guide
- Pulsarr: https://jamcalli.github.io/Pulsarr/installation/quick-start/
- SuggestArr: https://github.com/giuseppe99barchetta/SuggestArr/blob/main/docs/INSTALLATION.md
- qBittorrent: https://hub.docker.com/r/linuxserver/qbittorrent
- RDTClient: https://github.com/rogerfar/rdt-client/blob/main/README-DOCKER.md
- AdGuard Home: https://github.com/AdguardTeam/AdGuardHome/wiki/Docker
- Uptime Kuma: https://github.com/louislam/uptime-kuma
- Homepage: https://gethomepage.dev/installation/docker/
- PlexTraktSync: https://github.com/Taxel/PlexTraktSync
- iSponsorBlockTV: https://github.com/dmunozv04/iSponsorBlockTV
- Windows Tailscale: https://tailscale.com/docs/install/windows
- WinGet: https://learn.microsoft.com/en-us/windows/package-manager/winget/install

## What's verified

- Python unit tests cover read-only planning, local-only default bindings, distinct ports, explicit LAN bindings, independent Prowlarr and qBittorrent deployments, staged login services, persistence/idempotency, unmanaged folder/Compose modification refusal, safe path handling, deploy/start/remove command selection, backup destination checks, and add-only connection behavior against mocked API responses.
- Python source compilation and command-line plan smoke test.
- ZIP packaging and archive integrity.

## Not yet verified in a real target environment

Docker Desktop and PowerShell were not available in the build environment. PySide6 runtime was not available, so actual GUI rendering, Windows install, Docker Compose schema validation by the Docker CLI, container starts, image availability, hardware-accelerated Plex, LAN access, live API compatibility, Windows startup, backups and recovery remain Windows acceptance tests. Automated tests mock Docker and API commands where applicable; no claims of live deployment or production readiness are made.

Stable tags can change. Review versions and pin digests after acceptance. See WINDOWS-TEST.md before deployment.
