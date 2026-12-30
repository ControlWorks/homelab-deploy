"""Optional authenticated, add-only Arr setup. Keys are never printed or persisted by this tool."""
from __future__ import annotations
import copy
import json
import urllib.request
import urllib.error
from pathlib import Path
from .catalog import HOST_PORTS
from .engine import DeployError, docker_ready, load_settings, running_keys

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

def api(service: str, key: str, endpoint: str, payload=None, method=None):
    # Only predefined local web services and paths; never follow redirects or proxies.
    if service not in {"radarr", "sonarr", "prowlarr"} or not endpoint.startswith("/api/"):
        raise DeployError("Invalid API service or endpoint.")
    if not key or any(c in key for c in "\r\n"):
        raise DeployError("Missing or invalid API key.")
    url = f"http://127.0.0.1:{HOST_PORTS[service]}{endpoint}"
    req = urllib.request.Request(url, data=None if payload is None else json.dumps(payload).encode(),
                                 headers={"X-Api-Key": key, "Content-Type": "application/json"},
                                 method=method or ("GET" if payload is None else "POST"))
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    try:
        with opener.open(req, timeout=25) as r:
            data = r.read(4_000_001)
            if len(data) > 4_000_000:
                raise DeployError("Unexpectedly large API response.")
            return json.loads(data) if data else None
    except urllib.error.HTTPError as e:
        raise DeployError(f"{service} returned HTTP {e.code}. Check its UI/credentials; no response body logged.") from None
    except (OSError, ValueError) as e:
        raise DeployError(f"{service}: API unavailable or invalid response. Finish onboarding first.") from None

def root_folder(service: str, key: str, request=api):
    path = {"radarr": "/data/movies", "sonarr": "/data/tv"}[service]
    rows = request(service, key, "/api/v3/rootfolder")
    if not isinstance(rows, list):
        raise DeployError("Unexpected root folder schema.")
    if any(isinstance(r,dict) and r.get("path","").rstrip("/") == path for r in rows):
        return False
    request(service, key, "/api/v3/rootfolder", {"path": path})
    return True

def link_app(service: str, service_key: str, prowlarr_key: str, request=api):
    name = service.capitalize()
    url = f"http://{service}:{HOST_PORTS[service]}"
    existing = request("prowlarr", prowlarr_key, "/api/v1/applications")
    if not isinstance(existing,list):
        raise DeployError("Unexpected Prowlarr applications schema.")
    for entry in existing:
        fields = {f.get("name"): f.get("value") for f in entry.get("fields",[]) if isinstance(f,dict)}
        if entry.get("implementation") == name or entry.get("name") == name:
            if fields.get("baseUrl","").rstrip("/") == url and entry.get("implementation") == name:
                return False
            raise DeployError(f"An existing {name} connection differs. Review it manually; nothing overwritten.")
    schemas = request("prowlarr", prowlarr_key, "/api/v1/applications/schema")
    if not isinstance(schemas,list):
        raise DeployError("Unexpected Prowlarr application setup schema.")
    matches = [r for r in schemas if r.get("implementation") == name]
    if len(matches) != 1:
        raise DeployError(f"Cannot uniquely identify {name} in installed Prowlarr schema.")
    item = copy.deepcopy(matches[0])
    item.pop("id",None)
    item.update(name=name, syncLevel="addOnly")
    field_values = {"baseUrl": url, "prowlarrUrl": "http://prowlarr:9696", "apiKey": service_key}
    seen=set()
    for field in item.get("fields",[]):
        f=field.get("name")
        if f in field_values:
            field["value"]=field_values[f];seen.add(f)
    if seen != set(field_values):
        raise DeployError("Prowlarr schema changed; configure connection in the web UI instead.")
    # Creates only a new app connection; does not overwrite existing app/indexer settings.
    request("prowlarr",prowlarr_key,"/api/v1/applications",item)
    return True

def connect(root: Path, prowlarr_key: str, keys: dict[str,str], log=print):
    s=load_settings(root)
    docker_ready(log)
    active=running_keys(s,log)
    if not keys or not set(keys) <= {"radarr","sonarr"}:
        raise DeployError("Choose Radarr and/or Sonarr.")
    if not {"prowlarr",*keys} <= active:
        raise DeployError("Prowlarr and chosen Arr services must be running in this managed project.")
    # Verify all credentials before the first write; errors can still leave partial add-only changes.
    api("prowlarr",prowlarr_key,"/api/v1/applications")
    for service,key in keys.items():
        api(service,key,"/api/v3/rootfolder")
    for service,key in keys.items():
        log(f"{service} root folder: "+("added" if root_folder(service,key) else "already present"))
        log(f"{service} Prowlarr link: "+("added" if link_app(service,key,prowlarr_key) else "already present"))
    log("Review links in the service UIs. No indexers or download clients were added by this operation.")
