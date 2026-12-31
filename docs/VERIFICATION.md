# v1.1 beta verification

- Local Python unittest: 38 passed. Includes previous v1.0 tests plus preset validation, conflicting ports, immutable settings, interrupted setup, schema migration refusal, staged monitors, secret API key discovery, add-only clients/filters and read-only scans.
- Local syntax compilation: passed.
- GitHub Actions: check the actual run in the Actions tab. Unit jobs on Windows and Linux, disposable Linux Docker startup and web reachability, Windows offscreen GUI launch and unsigned executable packaging are configured. A green smoke test is not an authenticated application connection test.
- Windows Docker Desktop real clean host: not yet tested. No production readiness assertion.
- Live Plex / Arr / qBittorrent / AdGuard / AutoKuma / Pulsarr / SuggestArr API and account integration tests: still pending. Upstream API changes can cause add-only workflows to stop; read logs and use UI fallback.
- Exact personal YouTube blocklist URL was not available. The optional custom field accepts an owner-provided public HTTPS URL, and DNS filtering cannot guarantee video ad blocking.

## Upstream documentation

- [Docker Desktop Windows](https://docs.docker.com/desktop/setup/install/windows-install/)
- [Prowlarr](https://wiki.servarr.com/prowlarr)
- [AutoKuma](https://autokuma.bigboot.dev/)
- [AdGuard Home known filters](https://adguardteam.github.io/HostlistsRegistry/)
- [HaGeZi](https://github.com/hagezi/dns-blocklists)
- [iSponsorBlockTV](https://github.com/dmunozv04/iSponsorBlockTV)


## v1.0 RC1 gate
The 43 local unit tests (including five new monitoring/security tests) and compilation are the local checks. Actual Windows native agent, speedtest notifications and Maintainerr rule behavior remain untested. The RC1 workflow must pass its isolated Linux smoke and Windows packaging checks before final release. Clean Windows host validation is still required; do not represent the RC as a stable or tested production installer.
