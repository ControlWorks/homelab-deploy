# Operations and backups

## Start, stop and updates

Docker Compose `restart: unless-stopped` restarts containers when the Linux engine starts unless deliberately stopped. Docker Desktop itself generally starts after Windows user sign-in if enabled in settings; this is not the same as a Windows unattended service. Set suitable laptop power settings for reliable service and DNS, without disabling necessary hardware protections.

Status lists managed containers and their runtime states. A running container is not necessarily a healthy app. Confirm every expected application through the UI and Uptime Kuma.

Before selecting Update, make a backup. Update pulls the latest upstream tags for currently running services and recreates only those services; nothing is pinned by digest in v1. Review upstream release notes and data compatibility. Rollback is manual, and schema upgrades may require a backup restore.

Stop interrupts the managed project only. Remove containers runs Compose down without deleting volumes; this is not a full data erase. The media directory is never removed by this application.

## Back up

Choose Operations & logs → Back up configuration, then a folder **separate** from deployment and media. Prefer an external drive with sufficient space. The operation temporarily stops the project, archives initialized named volumes (except temporary Plex transcode cache) via a helper container, copies the generated config and dashboard, records SHA-256 hashes, and starts only the services that were running. Media itself, Docker images, native Tailscale state, and Windows settings are not backed up.

A complete backup has `backup-manifest.json`. If the operation fails, a partially created folder may remain; it is not a complete backup. Check whether the managed services restarted. Backups include private account tokens, API keys and personal information stored by individual services. Keep them private and encrypted at rest, and never upload them to GitHub. Backups are not themselves encrypted by HomeLab Deploy. Protect and separately back up media files.

Verify a completed backup's archive hashes in PowerShell:
```powershell
$manifest = Get-Content .\backup-manifest.json | ConvertFrom-Json
$manifest.volumes | ForEach-Object {
    $actual = (Get-FileHash -LiteralPath (Join-Path $PWD ($_.volume + ".tgz")) -Algorithm SHA256).Hash.ToLower()
    if ($actual -ne $_.sha256) { throw "Hash mismatch: $($_.volume)" }
}
```

## Recovery boundaries

There is no one-click restore or migration in v1.0. Restore only from your own trusted backups after validating hashes and reviewing the expected app versions. To minimize risk, do not extract archives over a running or original volume. On a disposable test project, provision a separate empty volume, stop its associated container, mount the backup directory read-only in a temporary helper, and extract the selected archive into the empty volume. Validate ownership, permissions and the application's data format. Only after successful recovery testing should an administrator plan a production restore. Cross-project restore requires careful remapping of project/volume names and handling login tokens. Do not copy a backup to a friend's server.

## Troubleshooting

- **Port conflict:** the app refuses to deploy. Find the conflicting service using `Get-NetTCPConnection -LocalPort <port>` or `Get-NetUDPEndpoint -LocalPort <port>`. Do not kill or uninstall existing services; deselect the conflicting component on a fresh deployment or use a different target laptop.
- **Docker not found:** launch Docker Desktop, confirm WSL 2 and local Linux context, reopen the app so PATH is refreshed.
- **Disk space:** app volumes reside in Docker Desktop's virtual disk; media can be on a separate drive. Check Docker storage and media free space. Never use an unreviewed system-wide prune command.
- **Interrupted initial deployment:** if the project marker exists, load the existing deployment and rerun. If the marker is missing and files exist, the installer refuses unmanaged folders; inspect and use another empty folder instead of deleting by default.
- **Changed settings:** v1 refuses reconfiguration of an existing project. Do not modify its generated compose file; if you want to customize manually, back up and maintain the customized Compose outside this tool.
- **Docker network:** choose trusted private networks only; VPNs, Windows firewall or IP changes may affect published ports. The app does not make firewall exceptions or configure dynamic DNS.

## Release candidate compatibility and secrets

The schema is distinct from v1.0; existing deployments are refused, not migrated.
Use a new folder on a fresh test host. Saved ports and service selection are immutable.
AutoKuma uses restricted project-local files; do not copy them to public storage.
Backup archives omit these two password files, but named volumes may still contain
credentials. Reauthorize AutoKuma after recovery. Review the actual Actions and
clean Windows test results before relying on this candidate.


### Speedtest encryption key
The generated `private/speedtest.env` is unique per deployment and included in private configuration backups. Never share it or commit it. Retain it with the Speedtest database; missing/corrupt keys block operations instead of silently generating replacements. Windows inherits filesystem permissions from the user folder; do not deploy into a publicly writable directory. When restoring, keep the original key with the database and follow the recovery guide.
