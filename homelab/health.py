"""Read-only service reachability checks; not a replacement for authenticated tests."""
import socket
import shutil
import urllib.request
import urllib.error
from .engine import load_settings,docker_ready,running_keys
from .catalog import SERVICES,HOST_PORTS
from .integrations import NoRedirect

def probe_http(url):
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect()).open(url,timeout=5) as r:
            return f"HTTP {r.status}"
    except urllib.error.HTTPError as e:return f"HTTP {e.code} (reachable; check app)"
    except OSError:return "not responding"

def verify(root,log=print):
    s=load_settings(root);docker_ready(log);active=running_keys(s,log)
    for folder in (s.root,s.media):
        try:
            usage=shutil.disk_usage(folder)
            pct=(usage.used/usage.total*100) if usage.total else 0
            log(f"Host storage {folder}: {usage.free/1024**3:.1f} GiB free; {pct:.1f}% used"+(" — LOW SPACE" if pct>=85 else ""))
        except OSError:log(f"Cannot inspect host storage {folder}")
    for key in s.services:
        if key not in active:
            log(f"{SERVICES[key].title}: "+("staged/stopped" if SERVICES[key].setup else "stopped"));continue
        if key not in HOST_PORTS:
            log(f"{SERVICES[key].title}: running; authorization/function not verified");continue
        url=s.local_url("adguard_admin" if key=="adguard" else key)
        suffix={"plex":"/identity","pulsarr":"/health"}.get(key,"")
        if key=="plex":url=url.removesuffix("/web")
        log(f"{SERVICES[key].title}: running; {probe_http(url+suffix)}")
        if key=="adguard":
            try:
                with socket.create_connection(("127.0.0.1",53),timeout=4):log("AdGuard TCP 53 reachable; verify DNS resolution via nslookup.")
            except OSError:log("AdGuard TCP 53 unavailable. Do not change DNS settings.")
    log("This checks reachability, not authenticated integrations, stream playback, indexer results, or downloads.")
