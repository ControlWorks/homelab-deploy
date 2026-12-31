"""Testable deployment engine. Shell-free commands; manages only its own project."""
from __future__ import annotations

import hashlib
import base64
import secrets
import ipaddress
import json
import os
import platform
import re
import shutil
import socket
import subprocess
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from .catalog import SERVICES, DEFAULTS, HOST_PORTS, ADMIN_LINKS

MARKER = "homelab.json"
COMPOSE = "compose.json"
SCHEMA = 2
HELPER_IMAGE = "alpine:3.22"
Log = Callable[[str], None]

class DeployError(RuntimeError):
    pass

def canonical(path: str | Path) -> Path:
    return Path(path).expanduser().resolve()

def within(a: Path, b: Path) -> bool:
    return a == b or b in a.parents

def safe_path(value: str | Path) -> Path:
    p = canonical(value)
    # Compose interpolates dollars and a comma can break docker --mount.
    if any(c in str(p) for c in ("$", "\n", "\r", ",", "\x00")):
        raise DeployError("Paths cannot contain dollar signs, commas, or control characters.")
    if p == Path(p.anchor):
        raise DeployError("Choose a dedicated folder, not a drive root.")
    return p

@dataclass(frozen=True)
class Settings:
    root: Path
    media: Path
    services: tuple[str, ...] = DEFAULTS
    tz: str = "America/New_York"
    lan_ip: str = ""
    lan_plex: bool = False
    lan_dns: bool = False
    ports: tuple[tuple[str, int], ...] = ()

    def validated(self) -> Settings:
        root, media = safe_path(self.root), safe_path(self.media)
        if within(root, media) or root == media:
            raise DeployError("Deployment folder must not be inside the media folder.")
        if within(media, root) and media != root / "media":
            raise DeployError("Choose a separate media folder or the deployment's own media subfolder.")
        unknown = set(self.services) - SERVICES.keys()
        if not self.services or unknown or len(set(self.services)) != len(self.services):
            raise DeployError("Choose at least one service; service IDs must be known and unique.")
        if not re.fullmatch(r"[A-Za-z_+-]+(?:/[A-Za-z0-9_+.-]+)*", self.tz):
            raise DeployError("Use an IANA timezone such as America/New_York.")
        if self.lan_plex or self.lan_dns:
            try:
                ip = ipaddress.IPv4Address(self.lan_ip)
                if not any(ip in ipaddress.IPv4Network(net) for net in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")):
                    raise ValueError
            except ValueError:
                raise DeployError("LAN sharing requires this laptop's private IPv4 address (not 127.0.0.1).")
        if self.lan_plex and "plex" not in self.services:
            raise DeployError("Select Plex before enabling LAN Plex.")
        if self.lan_dns and "adguard" not in self.services:
            raise DeployError("Select AdGuard before enabling LAN DNS.")
        if "autokuma" in self.services and "uptime" not in self.services:
            raise DeployError("AutoKuma requires Uptime Kuma.")
        selection = tuple(k for k in SERVICES if k in self.services)
        expected = {k for k in selection if k in HOST_PORTS} | ({"adguard_admin"} if "adguard" in selection else set())
        configured = dict(self.ports)
        if self.ports and (len(configured)!=len(self.ports) or set(configured)!=expected or
                len(set(configured.values()))!=len(configured) or
                any(type(v)!=int or not 1024<=v<=65535 for v in configured.values())):
            raise DeployError("Invalid saved host-port mappings.")
        return Settings(root, media, selection, self.tz, self.lan_ip if self.lan_plex or self.lan_dns else "", self.lan_plex, self.lan_dns, tuple(sorted(configured.items())))

    def host_port(self, key: str) -> int:
        return dict(self.ports).get(key, HOST_PORTS[key])

    def internal_port(self, key: str) -> int:
        # qBittorrent requires matching WebUI mapping for its CSRF checks.
        return self.host_port(key) if key=="qbittorrent" else (80 if key=="speedtest" else SERVICES[key].port)

    def local_url(self,key: str) -> str:
        return f"http://127.0.0.1:{self.host_port(key)}" + ("/web" if key=="plex" else "")

    def internal_url(self,key: str) -> str:
        return f"http://{key}:{self.internal_port(key)}"

    @property
    def project(self) -> str:
        return "homelab_" + hashlib.sha256(os.path.normcase(str(self.root)).encode()).hexdigest()[:12]

    def as_dict(self) -> dict:
        return {"schema": SCHEMA, "project": self.project, "root": str(self.root), "media": str(self.media),
                "services": list(self.services), "tz": self.tz, "lan_ip": self.lan_ip,
                "lan_plex": self.lan_plex, "lan_dns": self.lan_dns, "ports": dict(self.ports)}

def load_settings(root: Path) -> Settings:
    root = safe_path(root)
    try:
        raw = json.loads((root / MARKER).read_text(encoding="utf-8"))
        if raw["schema"] != SCHEMA:
            raise DeployError("This deployment uses another schema. Use the version that created the deployment; this fresh-install release does not migrate active deployments.")
        for key in ("lan_plex", "lan_dns"):
            if not isinstance(raw[key], bool):
                raise DeployError("Invalid deployment marker.")
        result = Settings(Path(raw["root"]), Path(raw["media"]), tuple(raw["services"]), raw["tz"],
                          raw["lan_ip"], raw["lan_plex"], raw["lan_dns"], tuple(raw.get("ports",{}).items())).validated()
        if result.root != root or result.project != raw["project"]:
            raise DeployError("Deployment moved or does not belong to this folder; do not operate on it.")
        return result
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise DeployError(f"No valid managed deployment at {root}.") from exc

def ensure_owned(s: Settings, check_settings: bool = True) -> bool:
    if not s.root.exists():
        return False
    if not s.root.is_dir():
        raise DeployError("Deployment location is not a directory.")
    if (s.root / MARKER).is_file():
        existing = load_settings(s.root)
        if check_settings and existing != s:
            raise DeployError("Existing deployment settings differ. Open the existing deployment or choose a new folder. v1 does not migrate settings.")
        return True
    if any(s.root.iterdir()):
        raise DeployError("Refusing to use a nonempty unmanaged deployment folder.")
    return False

def mount(source: str, target: str, kind: str = "volume", readonly: bool = False) -> dict:
    value = {"type": kind, "source": source, "target": target}
    if readonly:
        value["read_only"] = True
    if kind == "bind":
        value["bind"] = {"create_host_path": False}
    return value

def port(host: str, published: int, target: int, proto: str = "tcp") -> dict:
    return {"host_ip": host, "published": str(published), "target": target, "protocol": proto}

def compose_model(settings: Settings) -> dict:
    s = settings.validated()
    out = {"name": s.project, "services": {}, "volumes": {}}
    for k in s.services:
        app = SERVICES[k]
        svc = {"image": app.image, "restart": "unless-stopped",
               "environment": {"TZ": s.tz}, "volumes": [],
               "logging": {"driver": "json-file", "options": {"max-size": "10m", "max-file": "3"}}}
        if app.port:
            svc["ports"] = [port("127.0.0.1", s.host_port(k), s.internal_port(k))]
        for name, target in app.volumes:
            out["volumes"][name] = {}
            svc["volumes"].append(mount(name, target))
        if k in {"radarr", "sonarr", "prowlarr", "pulsarr", "rdtclient", "qbittorrent"}:
            svc["environment"].update(PUID="1000", PGID="1000")
        if k in {"plex", "radarr", "sonarr"}:
            svc["volumes"].append(mount(s.media.as_posix(), "/data", "bind", k == "plex"))
        if k == "plex" and s.lan_plex:
            svc["ports"].append(port(s.lan_ip, s.host_port(k), 32400))
            svc["environment"]["ADVERTISE_IP"] = f"http://{s.lan_ip}:{s.host_port(k)}/"
        if k == "qbittorrent":
            svc["environment"]["WEBUI_PORT"] = str(s.internal_port(k))
            svc["volumes"].append(mount((s.media / "downloads").as_posix(), "/data/downloads", "bind"))
        if k == "rdtclient":
            svc["volumes"].append(mount((s.media / "downloads").as_posix(), "/data/downloads", "bind"))
        if k == "adguard":
            svc["ports"].append(port("127.0.0.1", s.host_port("adguard_admin"), 80))
            for host in ["127.0.0.1"] + ([s.lan_ip] if s.lan_dns else []):
                for proto in ("tcp", "udp"):
                    svc["ports"].append(port(host, 53, 53, proto))
        if k == "beszel":
            svc["environment"]["APP_URL"] = s.local_url(k)
        if k == "speedtest":
            svc["environment"].update(PUID="1000", PGID="1000", DB_CONNECTION="sqlite",
                APP_URL=s.local_url(k), APP_TIMEZONE=s.tz, SPEEDTEST_SCHEDULE="6 */2 * * *",
                PUBLIC_DASHBOARD="false")
            svc["env_file"] = [(s.root / "private" / "speedtest.env").as_posix()]
        if k == "homepage":
            svc["environment"]["HOMEPAGE_ALLOWED_HOSTS"] = f"localhost:{s.host_port(k)},127.0.0.1:{s.host_port(k)}"
            svc["volumes"].append(mount((s.root / "homepage").as_posix(), "/app/config", "bind"))
        if app.setup:
            svc["profiles"] = [k]
        if k == "autokuma":
            svc["environment"].update({
                "AUTOKUMA__KUMA__URL": "http://uptime:3001",
                "AUTOKUMA__KUMA__USERNAME": "@/run/secrets/kuma_user",
                "AUTOKUMA__KUMA__PASSWORD": "@/run/secrets/kuma_password",
                "AUTOKUMA__STATIC_MONITORS": "/monitors",
                "AUTOKUMA__DOCKER__ENABLED": "false",
                "AUTOKUMA__FILES__ENABLED": "true",
                "AUTOKUMA__ON_DELETE": "keep",
            })
            svc["volumes"].append(mount((s.root / "monitors").as_posix(), "/monitors", "bind", True))
            svc["secrets"]=["kuma_user","kuma_password"]
            out["secrets"]={key:{"file":(s.root/"private"/key).as_posix()} for key in svc["secrets"]}
        if k == "plextraktsync":
            svc["command"] = "watch"
        if not svc["volumes"]:
            del svc["volumes"]
        out["services"][k] = svc
    return out

def dashboard_model(s: Settings) -> list:
    groups = {}
    for key in s.services:
        if key == "homepage" or key not in HOST_PORTS:
            continue
        app = SERVICES[key]
        groups.setdefault(app.group, []).append({app.title: {"href": s.local_url("adguard_admin" if key=="adguard" else key), "description": app.description}})
    return [{name: entries} for name, entries in groups.items()]

def monitor_model(s: Settings) -> dict:
    out={}
    for key in s.services:
        if key in {"autokuma","uptime","plextraktsync","isponsorblocktv"}:continue
        app=SERVICES[key]
        if app.port is None:continue
        monitor={"name":app.title,"interval":60,"max_retries":2}
        if key in {"homepage","plex","pulsarr"}:
            path={"homepage":"/","plex":"/identity","pulsarr":"/health"}[key]
            monitor.update(type="http",url=s.internal_url(key)+path)
        else:
            monitor.update(type="port",hostname=key,port=53 if key=="adguard" else s.internal_port(key))
        out["homelab-"+key]=monitor
    return out

def plan(s: Settings) -> str:
    s = s.validated()
    existing = ensure_owned(s)
    m = compose_model(s)
    lines = ["READ-ONLY PLAN — no installation or files created", f"Project: {s.project}",
             f"Deployment folder: {s.root}", f"Media folder: {s.media}", f"Timezone: {s.tz}",
             f"Mode: {'existing deployment' if existing else 'new isolated deployment'}", ""]
    for k in s.services:
        lines.append(f"{SERVICES[k].title}: {SERVICES[k].image}")
        for mapping in m["services"][k].get("ports", []):
            lines.append(f"  {mapping['host_ip']}:{mapping['published']}/{mapping['protocol']} → {mapping['target']}")
        if SERVICES[k].setup:
            lines.append("  staged only; requires interactive setup before activation")
    if s.ports:
        lines.append("Host ports are allocated and saved; internal service URLs are kept consistent.")
    lines += ["", "No router, system DNS, firewall, or existing service changes.",
              "Docker Desktop must be running in Linux-container mode.",
              "Accounts, credentials, indexers, and download authorization are configured by the owner.",
              "Images use upstream release tags (not immutable digests)."]
    if "speedtest" in s.services:
        lines.append("Speedtest Tracker runs a bandwidth test every two hours; deselect it on metered connections.")
    if "beszel" in s.services:
        lines.append("Beszel needs native Windows agent pairing before host/drive metrics or alarms are available.")
    if "maintainerr" in s.services:
        lines.append("Maintainerr has no preconfigured rules or account links; review retention and backups before enabling deletion.")
    if "pulsarr" in s.services and not {"plex", "radarr", "sonarr"} <= set(s.services):
        lines.append("Note: Pulsarr needs Plex and a configured Radarr/Sonarr for useful operation.")
    return "\n".join(lines)

def atomic_json(path: Path, value) -> None:
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".homelab-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(value, f, indent=2, ensure_ascii=False)
            f.write("\n")
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)

def materialize(s: Settings) -> None:
    s = s.validated()
    existing = ensure_owned(s)
    if existing:
        state=json.loads((s.root/MARKER).read_text(encoding="utf-8"))
        if state.get("phase")=="ready":
            verify_compose(s)
            return
        if state.get("phase")!="initializing":
            raise DeployError("Unknown initialization state. Inspect the deployment folder.")
    else:
        s.root.mkdir(parents=True,exist_ok=True)
        if any(s.root.iterdir()):
            raise DeployError("Deployment folder is no longer empty.")
        atomic_json(s.root/MARKER,{**s.as_dict(),"phase":"initializing"})
    for sub in ("movies","tv","downloads"):
        (s.media/sub).mkdir(parents=True,exist_ok=True)
    def write_if_missing(path,value):
        if not path.exists():atomic_json(path,value)
    if "homepage" in s.services:
        folder=s.root/"homepage";folder.mkdir(exist_ok=True)
        write_if_missing(folder/"services.yaml",dashboard_model(s))
        write_if_missing(folder/"settings.yaml",{"title":"HomeLab","theme":"dark","color":"slate"})
        for name in ("bookmarks.yaml","widgets.yaml"):write_if_missing(folder/name,[])
    if "speedtest" in s.services:
        private=s.root/"private";private.mkdir(exist_ok=True,mode=0o700)
        keyfile=private/"speedtest.env"
        if not keyfile.exists():
            fd=os.open(keyfile,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
            with os.fdopen(fd,"w",encoding="utf-8") as f:
                f.write("APP_KEY=base64:"+base64.b64encode(secrets.token_bytes(32)).decode("ascii")+"\n")
        verify_speedtest_key(s)
    if "autokuma" in s.services:
        folder=s.root/"monitors";folder.mkdir(exist_ok=True)
        for key,value in monitor_model(s).items():write_if_missing(folder/(key+".json"),value)
        private=s.root/"private";private.mkdir(exist_ok=True,mode=0o700)
        for key in ("kuma_user","kuma_password"):
            path=private/key
            if not path.exists():
                fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600);os.close(fd)
    write_if_missing(s.root/COMPOSE,compose_model(s))
    verify_compose(s)
    atomic_json(s.root/MARKER,{**s.as_dict(),"phase":"ready"})


def verify_speedtest_key(s: Settings) -> None:
    if "speedtest" not in s.services:return
    try:
        raw=(s.root/"private"/"speedtest.env").read_text(encoding="utf-8").strip()
        if not raw.startswith("APP_KEY=base64:") or len(base64.b64decode(raw.removeprefix("APP_KEY=base64:"),validate=True))!=32:
            raise ValueError
    except (OSError, ValueError) as exc:
        raise DeployError("Speedtest encryption key is missing or invalid. Restore the original private key; do not regenerate it for an existing deployment.") from exc

def verify_compose(s: Settings) -> None:
    verify_speedtest_key(s)
    try:
        actual = json.loads((s.root / COMPOSE).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise DeployError("Managed compose file is missing or invalid.") from e
    if actual != compose_model(s):
        raise DeployError("Compose file differs from generated configuration. Refusing to run changed infrastructure.")

def run(args: list[str], log: Log = print, cwd: Path | None = None, timeout: int = 1800,
        capture: bool = False, secret: bool = False) -> str:
    # No shell interpolation; commands exclude credentials. Do not dump environment values.
    log("$ " + " ".join(str(a) for a in args))
    try:
        proc = subprocess.run(args, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              encoding="utf-8", errors="replace", timeout=timeout, shell=False)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise DeployError(f"Command unavailable or timed out: {args[0]}") from e
    if not secret and (not capture or proc.returncode):
        for line in proc.stdout.splitlines():
            log(line)
    if proc.returncode:
        raise DeployError(f"{args[0]} exited with code {proc.returncode}; check the log.")
    return proc.stdout.strip()

def docker_ready(log: Log) -> None:
    if platform.system() != "Windows":
        raise DeployError("Live provisioning is supported on Windows only in this release. Plans and tests can run elsewhere.")
    if not shutil.which("docker"):
        raise DeployError("Docker CLI not found. Install/start Docker Desktop, then reopen this app.")
    if os.getenv("DOCKER_HOST") or os.getenv("DOCKER_CONTEXT"):
        raise DeployError("Unset DOCKER_HOST/DOCKER_CONTEXT before deployment to avoid remote-target ambiguity.")
    # Reject remote contexts before reading or modifying the engine.
    endpoint = run(["docker", "context", "inspect", "--format", "{{.Endpoints.docker.Host}}"], log, timeout=30, capture=True)
    if endpoint.lower() not in {"npipe:////./pipe/docker_engine", "npipe:////./pipe/dockerdesktoplinuxengine"}:
        raise DeployError("Select a local Windows Docker Desktop context. Remote or custom contexts unsupported.")
    value = run(["docker", "info", "--format", "{{.OSType}}"], log, timeout=30, capture=True)
    if value != "linux":
        raise DeployError("Switch Docker Desktop to Linux containers.")
    version = run(["docker", "version", "--format", "{{.Server.Version}}"], log, timeout=30, capture=True)
    match = re.match(r"(\d+)", version)
    if not match or int(match.group(1)) < 28:
        raise DeployError("Use current Docker Desktop with Engine 28 or newer for localhost port isolation.")
    run(["docker", "compose", "version"], log, timeout=30)

def compose(s: Settings, args: list[str], log: Log = print, *, all_profiles: bool = False, capture: bool = False, secret: bool = False) -> str:
    verify_compose(s)
    prefix = ["docker", "compose", "--project-name", s.project, "--file", str(s.root / COMPOSE)]
    if all_profiles:
        prefix += ["--profile", "*"]
    return run(prefix + args, log, cwd=s.root, capture=capture, secret=secret)

def running_keys(s: Settings, log: Log) -> set[str]:
    result = compose(s, ["ps", "--status", "running", "--services"], log, all_profiles=True, capture=True)
    return set(result.splitlines()) & set(s.services)

def check_ports(s: Settings, existing: bool, log: Log) -> None:
    # A previously managed running service owns its established bindings. Docker itself catches races.
    running = running_keys(s, log) if existing else set()
    conflicts = []
    for k, svc in compose_model(s)["services"].items():
        if k in running:
            continue
        for p in svc.get("ports", []):
            family, typ = socket.AF_INET, socket.SOCK_STREAM if p["protocol"] == "tcp" else socket.SOCK_DGRAM
            with socket.socket(family, typ) as sock:
                try:
                    if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                        sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
                    sock.bind((p["host_ip"], int(p["published"])))
                except OSError:
                    conflicts.append(f"{k}: {p['host_ip']}:{p['published']}/{p['protocol']}")
    if conflicts:
        raise DeployError("Port unavailable or LAN IP not assigned: " + ", ".join(conflicts) + ". Existing services are not stopped.")

def deploy(s: Settings, log: Log = print) -> None:
    s = s.validated()
    existing = ensure_owned(s)
    docker_ready(log)
    ready = existing and json.loads((s.root/MARKER).read_text(encoding="utf-8")).get("phase")=="ready"
    check_ports(s, ready, log)
    if not existing or not ready:
        # Refuse even an orphaned Docker project with the same generated name.
        projects = run(["docker", "ps", "-aq", "--filter", f"label=com.docker.compose.project={s.project}"], log, capture=True)
        volumes = run(["docker", "volume", "ls", "-q", "--filter", f"label=com.docker.compose.project={s.project}"], log, capture=True)
        networks = run(["docker", "network", "ls", "-q", "--filter", f"label=com.docker.compose.project={s.project}"], log, capture=True)
        if projects or volumes or networks:
            raise DeployError("Existing Docker resources with this project name; choose a new deployment folder.")
    materialize(s)
    compose(s, ["config", "--quiet"], log, all_profiles=True)
    base = [k for k in s.services if not SERVICES[k].setup]
    if base:
        compose(s, ["up", "-d", "--pull", "missing", *base], log)
    log("Deployment commands finished. Run Status and complete onboarding; running is not proof of readiness.")

def action(root: Path, verb: str, log: Log = print, service: str = "") -> None:
    s = load_settings(root)
    docker_ready(log)
    if verb == "status":
        compose(s, ["ps", "-a"], log, all_profiles=True)
    elif verb == "start":
        base = [k for k in s.services if not SERVICES[k].setup]
        if base:
            check_ports(s, True, log)
            compose(s, ["up", "-d", "--pull", "missing", *base], log)
        # Restart already-created setup services; never activate ones that have not been paired.
        created = set(compose(s, ["ps", "-a", "--services"], log, all_profiles=True, capture=True).splitlines())
        staged = [k for k in s.services if SERVICES[k].setup and k in created]
        if staged:
            compose(s, ["start", *staged], log, all_profiles=True)
    elif verb == "stop":
        compose(s, ["stop"], log, all_profiles=True)
    elif verb == "remove":
        compose(s, ["down"], log, all_profiles=True)
        log("Containers and project network removed. Named volumes, media and settings preserved.")
    elif verb == "activate":
        if service not in s.services or not SERVICES[service].setup:
            raise DeployError("Select a staged service in this deployment.")
        if service=="autokuma":
            for key in ("kuma_user","kuma_password"):
                if not (s.root/"private"/key).read_bytes().strip():raise DeployError("Finish AutoKuma authorization first.")
        compose(s, ["up", "-d", "--pull", "missing", service], log)
    elif verb == "update":
        active = running_keys(s, log)
        if not active:
            raise DeployError("Start the services you want to update first.")
        keys = [k for k in s.services if k in active]
        compose(s, ["pull", *keys], log, all_profiles=True)
        compose(s, ["up", "-d", "--pull", "never", *keys], log, all_profiles=True)
        log("Updated running services only. Verify health and app versions.")
    else:
        raise DeployError("Unknown operation.")

def backup(root: Path, dest: Path, log: Log = print) -> Path:
    s = load_settings(root)
    dest = safe_path(dest)
    if within(dest, s.root) or within(dest, s.media) or within(s.root, dest) or within(s.media, dest):
        raise DeployError("Backup destination must be separate from deployment and media folders.")
    docker_ready(log)
    verify_compose(s)
    dest.mkdir(parents=True, exist_ok=True)
    folder = dest / (s.project + "_" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ"))
    folder.mkdir()
    active = running_keys(s, log)
    volumes = compose_model(s)["volumes"]
    saved = []
    # Pull backup helper before stopping services.
    run(["docker", "pull", HELPER_IMAGE], log)
    try:
        compose(s, ["stop"], log, all_profiles=True)
        shutil.copy2(s.root / MARKER, folder / MARKER)
        shutil.copy2(s.root / COMPOSE, folder / COMPOSE)
        if (s.root / "homepage").is_dir():
            shutil.copytree(s.root / "homepage", folder / "homepage")
        if "speedtest" in s.services:
            (folder/"private").mkdir(mode=0o700)
            shutil.copy2(s.root/"private"/"speedtest.env",folder/"private"/"speedtest.env")
        if (s.root/"monitors").is_dir():
            shutil.copytree(s.root/"monitors",folder/"monitors")
        for volume in volumes:
            target = f"{s.project}_{volume}"
            found = run(["docker", "volume", "ls", "-q", "--filter", f"label=com.docker.compose.project={s.project}",
                         "--filter", f"label=com.docker.compose.volume={volume}"], log, capture=True)
            if target not in found.splitlines():
                log(f"Skip {volume}: no initialized volume.")
                continue
            if volume == "plex_transcode":
                log("Skip temporary Plex transcode cache.")
                continue
            run(["docker", "run", "--rm", "--network", "none",
                 "--mount", f"type=volume,source={target},target=/source,readonly",
                 "--mount", f"type=bind,source={folder},target=/backup",
                 HELPER_IMAGE, "tar", "-czf", f"/backup/{volume}.tgz", "-C", "/source", "."], log)
            archive = folder / f"{volume}.tgz"
            with archive.open("rb") as f:
                digest = hashlib.file_digest(f, "sha256").hexdigest()
            saved.append({"volume": volume, "sha256": digest, "bytes": archive.stat().st_size})
        atomic_json(folder / "backup-manifest.json", {"schema": 1, "project": s.project, "volumes": saved})
        log(f"Backup saved to {folder}. Contains credentials: keep private. Media not included.")
    finally:
        if active:
            compose(s, ["start", *sorted(active)], log, all_profiles=True)
    return folder
