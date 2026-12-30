"""CLI companion; identical deployment engine to the desktop UI."""
from __future__ import annotations
import argparse
import getpass
from pathlib import Path
import os
import sys
from datetime import datetime
from . import __version__
from .catalog import SERVICES, DEFAULTS, ADMIN_LINKS
from .ports import resolve_ports
from .engine import Settings, DeployError, plan, deploy, action, backup, load_settings, MARKER

def default_root() -> Path:
    return Path(os.getenv("LOCALAPPDATA", str(Path.home()))) / "HomeLabDeploy" / "server"

def selection(raw: str) -> tuple[str, ...]:
    return tuple(x.strip() for x in raw.split(",") if x.strip())

def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="homelab", description="Isolated HomeLab Deploy • Windows 11",)
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("--root", type=Path, default=default_root(), help="Managed deployment folder (before subcommand)")
    sub = parser.add_subparsers(dest="command", required=True)
    for cmd in ("plan", "deploy"):
        p = sub.add_parser(cmd)
        p.add_argument("--media", type=Path)
        p.add_argument("--services", type=selection, default=DEFAULTS)
        p.add_argument("--tz", default="America/New_York")
        p.add_argument("--lan-ip", default="")
        p.add_argument("--lan-plex", action="store_true")
        p.add_argument("--lan-dns", action="store_true")
        p.add_argument("--existing", action="store_true", help="Use previously saved settings, ignoring new settings flags")
        if cmd == "deploy":
            p.add_argument("--yes", action="store_true", help="Confirm deployment")
    for cmd in ("status", "start", "stop", "remove", "update"):
        p = sub.add_parser(cmd)
        if cmd in ("remove", "update", "stop"):
            p.add_argument("--yes", action="store_true")
    p = sub.add_parser("activate")
    p.add_argument("service", choices=[k for k,v in SERVICES.items() if v.setup])
    p.add_argument("--yes", action="store_true", help="Confirm account/device setup completed")
    p = sub.add_parser("backup")
    p.add_argument("--destination", type=Path, required=True)
    p.add_argument("--yes", action="store_true", help="Confirm temporary service interruption")
    p = sub.add_parser("connect-arr", help="Add local root folders and Prowlarr app links after onboarding")
    p.add_argument("--apps", nargs="+", choices=("radarr","sonarr"), required=True)
    p.add_argument("--manual",action="store_true",help="Prompt for keys rather than discovering them")
    sub.add_parser("preflight")
    sub.add_parser("verify")
    sub.add_parser("connect-qbit")
    sub.add_parser("setup-monitors")
    p=sub.add_parser("adguard-profile")
    from .network import FILTERS
    p.add_argument("--profile",choices=FILTERS,required=True)
    p.add_argument("--custom-url",default="")
    sub.add_parser("catalog")
    sub.add_parser("links")
    args = parser.parse_args(argv)
    def say(msg: str):
        print(msg, flush=True)
    def confirmed(prompt: str) -> bool:
        return getattr(args, "yes", False) or input(prompt + " [y/N] ").lower().strip() == "y"
    try:
        if args.command == "catalog":
            for k,v in SERVICES.items():
                say(f"{k:18} {v.title}: {v.description}")
            say("tailscale: Install native via Prepare-Windows.ps1 -InstallTailscale")
        elif args.command == "links":
            s=load_settings(args.root)
            for k in s.services:
                if k in ADMIN_LINKS:say(f"{SERVICES[k].title}: {s.local_url(k)}")
            if "adguard" in s.services:say("AdGuard admin: "+s.local_url("adguard_admin"))
        elif args.command=="preflight":
            from .preflight import inspect_host,format_preflight
            say(format_preflight(inspect_host(args.root)))
        elif args.command=="verify":
            from .health import verify
            verify(args.root,say)
        elif args.command=="connect-qbit":
            from .integrations import connect_qbit
            if confirmed("Add missing qBittorrent clients after setting the save path to /data/downloads?"):
                connect_qbit(args.root,input("Local username: "),getpass.getpass("Local password: "),say)
        elif args.command=="setup-monitors":
            from .network import configure_kuma
            if confirmed("Store local Kuma credentials in restricted files and start AutoKuma?"):
                configure_kuma(args.root,input("Kuma username: "),getpass.getpass("Kuma password: "),say)
        elif args.command=="adguard-profile":
            from .network import configure_adguard
            if confirmed("Apply additional DNS filters without changing router DNS?"):
                configure_adguard(args.root,input("AdGuard username: "),getpass.getpass("AdGuard password: "),args.profile,args.custom_url,say)
        elif args.command in ("plan", "deploy"):
            s = load_settings(args.root) if args.existing else Settings(
                args.root, args.media or args.root / "media", args.services, args.tz,
                args.lan_ip, args.lan_plex, args.lan_dns)
            s=resolve_ports(s)
            say(plan(s))
            if args.command == "deploy" and confirmed("Create/start selected Docker services?"):
                deploy(s, say)
        elif args.command == "connect-arr":
            from .integrations import connect
            if confirmed("Add missing library folders and Prowlarr app links using local API keys?"):
                pk=getpass.getpass("Prowlarr API key: ") if args.manual else None
                keys={k:(getpass.getpass(k.capitalize()+" API key: ") if args.manual else None) for k in dict.fromkeys(args.apps)}
                connect(args.root,pk,keys,say)
        elif args.command == "backup":
            if confirmed("Temporarily stop this project's services and back up app configuration?"):
                backup(args.root, args.destination, say)
        else:
            if args.command in ("remove", "update", "stop", "activate") and not confirmed(f"Confirm {args.command} on this project?"):
                return 0
            action(args.root, args.command, say, getattr(args, "service", ""))
    except (DeployError, OSError, ValueError, EOFError) as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
