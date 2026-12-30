"""Optional authenticated, add-only Arr setup. Keys are never printed or persisted by this tool."""
from __future__ import annotations
import copy
import xml.etree.ElementTree as ET
import json
import urllib.request
import urllib.error
from pathlib import Path
from .catalog import HOST_PORTS
from .engine import DeployError, docker_ready, load_settings, running_keys, compose

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

def api(service: str, key: str, endpoint: str, payload=None, method=None, host_port=None):
    # Only predefined local web services and paths; never follow redirects or proxies.
    if service not in {"radarr", "sonarr", "prowlarr"} or not endpoint.startswith("/api/"):
        raise DeployError("Invalid API service or endpoint.")
    if not key or any(c in key for c in "\r\n"):
        raise DeployError("Missing or invalid API key.")
    url = f"http://127.0.0.1:{host_port or HOST_PORTS[service]}{endpoint}"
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

def connect(root: Path, prowlarr_key: str | None, keys: dict[str,str | None], log=print):
    s=load_settings(root)
    docker_ready(log)
    active=running_keys(s,log)
    if not keys or not set(keys) <= {"radarr","sonarr"}:
        raise DeployError("Choose Radarr and/or Sonarr.")
    if not {"prowlarr",*keys} <= active:
        raise DeployError("Prowlarr and chosen Arr services must be running in this managed project.")
    request = lambda service,key,path,payload=None: api(service,key,path,payload,host_port=s.host_port(service))
    prowlarr_key = prowlarr_key or discover_key(s,"prowlarr",log)
    keys = {service:key or discover_key(s,service,log) for service,key in keys.items()}
    # Verify all credentials before the first write; errors can still leave partial add-only changes.
    request("prowlarr",prowlarr_key,"/api/v1/applications")
    for service,key in keys.items():
        request(service,key,"/api/v3/rootfolder")
    for service,key in keys.items():
        log(f"{service} root folder: "+("added" if root_folder(service,key,request) else "already present"))
        log(f"{service} Prowlarr link: "+("added" if link_app(service,key,prowlarr_key,request) else "already present"))
    log("Review links in the service UIs. No indexers or download clients were added by this operation.")

def discover_key(s, service, log=print):
    if service not in {"radarr","sonarr","prowlarr"}:
        raise DeployError("Unsupported service for key discovery.")
    raw=compose(s,["exec","-T",service,"cat","/config/config.xml"],log,capture=True,secret=True)
    try:
        if len(raw)>1_000_000: raise ValueError()
        key=ET.fromstring(raw).findtext("ApiKey")
        if not key or len(key)>256 or any(c.isspace() for c in key):raise ValueError()
    except (ET.ParseError,ValueError):
        raise DeployError(f"{service}: API key not found; finish onboarding or use manual key entry.") from None
    return key

def add_download_client(service,key,port,username,password,request=api):
    endpoint="/api/v3/downloadclient"
    rows=request(service,key,endpoint)
    if not isinstance(rows,list):raise DeployError("Unexpected download-client schema.")
    for row in rows:
        if row.get("implementation")=="QBittorrent" or row.get("name")=="qBittorrent":
            fields={f.get("name"):f.get("value") for f in row.get("fields",[])}
            if fields.get("host")=="qbittorrent" and str(fields.get("port"))==str(port):
                return False
            raise DeployError(f"{service}: existing qBittorrent client differs; review manually.")
    candidates=[r for r in request(service,key,endpoint+"/schema") if r.get("implementation")=="QBittorrent"]
    if len(candidates)!=1:raise DeployError("qBittorrent schema unavailable; use service UI.")
    item=copy.deepcopy(candidates[0]);item.pop("id",None)
    item.update(name="qBittorrent",enable=True)
    values={"host":"qbittorrent","port":port,"username":username,"password":password,"useSsl":False,
            "movieCategory" if service=="radarr" else "tvCategory":service}
    seen=set()
    for field in item.get("fields",[]):
        if field.get("name") in values:
            name=field["name"];field["value"]=values[name];seen.add(name)
    if not {"host","port","username","password"} <= seen:
        raise DeployError("Download-client schema changed; configure in UI.")
    request(service,key,endpoint+"/test",item)
    request(service,key,endpoint,item)
    return True

def connect_qbit(root,username,password,log=print):
    # The owner must already have configured qBittorrent's /data/downloads save path.
    if not username or not password or any(c in username+password for c in "\r\n"):
        raise DeployError("Enter the local qBittorrent username and password.")
    s=load_settings(root);docker_ready(log);active=running_keys(s,log)
    apps=sorted(active & {"radarr","sonarr"})
    if "qbittorrent" not in active or not apps:
        raise DeployError("Start qBittorrent and at least one Arr application first.")
    request=lambda service,key,path,payload=None:api(service,key,path,payload,host_port=s.host_port(service))
    keys={app:discover_key(s,app,log) for app in apps}
    for app,key in keys.items():request(app,key,"/api/v3/downloadclient")
    for app,key in keys.items():
        added=add_download_client(app,key,s.internal_port("qbittorrent"),username,password,request)
        log(f"{app} qBittorrent: "+("tested and added" if added else "already present; review credentials in UI"))
    log("No downloads or indexers were requested. Verify the save path and categories in both apps.")
