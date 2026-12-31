"""Service definitions based on upstream installation documentation."""
from dataclasses import dataclass

@dataclass(frozen=True)
class Service:
    title: str
    image: str
    port: int | None
    description: str
    volumes: tuple[tuple[str, str], ...]
    group: str = "Media"
    setup: bool = False

SERVICES = {
    "plex": Service("Plex", "plexinc/pms-docker:latest", 32400, "Personal media server", (("plex_config", "/config"), ("plex_transcode", "/transcode"))),
    "radarr": Service("Radarr", "lscr.io/linuxserver/radarr:latest", 7878, "Movie library management", (("radarr_config", "/config"),)),
    "sonarr": Service("Sonarr", "lscr.io/linuxserver/sonarr:latest", 8989, "TV library management", (("sonarr_config", "/config"),)),
    "prowlarr": Service("Prowlarr", "lscr.io/linuxserver/prowlarr:latest", 9696, "Indexer management", (("prowlarr_config", "/config"),)),
    "pulsarr": Service("Pulsarr", "lakker/pulsarr:latest", 3003, "Plex watchlist automation", (("pulsarr_data", "/app/data"),)),
    "suggestarr": Service("SuggestArr", "ciuse99/suggestarr:latest", 5000, "Personal recommendations", (("suggestarr_config", "/app/config/config_files"),)),
    "qbittorrent": Service("qBittorrent (optional)", "lscr.io/linuxserver/qbittorrent:latest", 8080, "Independent torrent client; no Debrid account required", (("qbittorrent_config", "/config"),)),
    "rdtclient": Service("RDTClient (optional)", "rogerfar/rdtclient:latest", 6500, "Debrid client; verify this matches your provider/client", (("rdt_db", "/data/db"),)),
    "adguard": Service("AdGuard Home", "adguard/adguardhome:latest", 3000, "DNS filtering; no router changes", (("adguard_conf", "/opt/adguardhome/conf"), ("adguard_work", "/opt/adguardhome/work")), "Network"),
    "uptime": Service("Uptime Kuma", "louislam/uptime-kuma:2", 3001, "Service availability and alerts", (("uptime_data", "/app/data"),), "Infrastructure"),
    "autokuma": Service("AutoKuma", "ghcr.io/bigboot/autokuma:2.0.0", None, "Create Uptime Kuma monitors from generated files; requires Kuma login", (("autokuma_data", "/data"),), "Infrastructure", True),
    "maintainerr": Service("Maintainerr", "ghcr.io/maintainerr/maintainerr:latest", 6246, "Media retention rules; owner must review before enabling deletion", (("maintainerr_data", "/opt/data"),)),
    "beszel": Service("Beszel Hub", "henrygd/beszel:latest", 8090, "Host monitoring; pair a native Windows agent separately", (("beszel_data", "/beszel_data"),), "Infrastructure"),
    "speedtest": Service("Speedtest Tracker", "lscr.io/linuxserver/speedtest-tracker:latest", 8765, "Internet performance history; tests every two hours", (("speedtest_config", "/config"),), "Infrastructure"),
    "homepage": Service("Homepage", "ghcr.io/gethomepage/homepage:latest", 3000, "Local dashboard", (), "Infrastructure"),
    "plextraktsync": Service("PlexTraktSync", "ghcr.io/taxel/plextraktsync:latest", None, "Account login before background sync", (("trakt_config", "/app/config"),), "Media", True),
    "isponsorblocktv": Service("iSponsorBlockTV", "ghcr.io/dmunozv04/isponsorblocktv:latest", None, "Pair your TV before starting", (("sponsor_data", "/app/data"),), "Network", True),
}
PRESETS = {
    "Lightweight media": ("plex","radarr","sonarr","prowlarr","homepage"),
    "Media server": ("plex","radarr","sonarr","prowlarr","pulsarr","suggestarr","maintainerr","qbittorrent","uptime","autokuma","homepage"),
    "Network essentials": ("adguard","uptime","autokuma","beszel","speedtest","homepage","isponsorblocktv"),
    "Complete home lab": ("plex","radarr","sonarr","prowlarr","pulsarr","suggestarr","maintainerr","qbittorrent","adguard","uptime","autokuma","beszel","speedtest","homepage","plextraktsync","isponsorblocktv"),
}
DEFAULTS = PRESETS["Media server"]
HOST_PORTS = {k: s.port for k, s in SERVICES.items() if s.port}
HOST_PORTS["adguard_admin"] = 8081
HOST_PORTS["adguard"] = 3002  # upstream setup port 3000; avoid Homepage conflict
ADMIN_LINKS = {
    **{k: f"http://127.0.0.1:{p}" for k, p in HOST_PORTS.items()},
    "plex": "http://127.0.0.1:32400/web",
    "adguard": "http://127.0.0.1:3002",
}
