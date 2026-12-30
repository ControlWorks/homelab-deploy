"""Preview deterministic host-port mappings without touching existing services."""
from __future__ import annotations
from dataclasses import replace
import socket
from .catalog import HOST_PORTS
from .engine import Settings, DeployError, ensure_owned

def free_port(host: str, value: int, protocol="tcp") -> bool:
    typ=socket.SOCK_STREAM if protocol=="tcp" else socket.SOCK_DGRAM
    try:
        with socket.socket(socket.AF_INET,typ) as s:
            if hasattr(socket,"SO_EXCLUSIVEADDRUSE"):s.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
            s.bind((host,value))
        return True
    except OSError:return False

def resolve_ports(s: Settings, available=free_port) -> Settings:
    s=s.validated()
    # Existing proposals or deployments are immutable; never remap while starting a saved stack.
    if ensure_owned(s, check_settings=False):
        from .engine import load_settings
        existing=load_settings(s.root)
        if replace(existing, ports=()) != replace(s,ports=()):
            raise DeployError("Existing deployment selection differs; open its saved settings.")
        return existing
    if s.ports:
        return s
    keys=[k for k in s.services if k in HOST_PORTS]
    if "adguard" in s.services: keys.append("adguard_admin")
    used=set(); result={}
    for key in keys:
        priority=HOST_PORTS[key]
        hosts=["127.0.0.1"]+([s.lan_ip] if key=="plex" and s.lan_plex else [])
        options=[priority]+list(range(18000,18150))
        for value in options:
            if value not in used and all(available(host,value) for host in hosts):
                used.add(value);result[key]=value;break
        else:raise DeployError(f"No free web port found for {key}.")
    if "adguard" in s.services:
        for host in ["127.0.0.1"]+([s.lan_ip] if s.lan_dns else []):
            if not all(available(host,53,proto) for proto in ("tcp","udp")):
                raise DeployError(f"DNS port 53 unavailable on {host}. Deselect AdGuard for this test; existing DNS services will not be stopped.")
    return replace(s,ports=tuple(sorted(result.items()))).validated()
