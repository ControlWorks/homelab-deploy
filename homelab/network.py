"""Opt-in network profiles and monitor setup; local credentials never logged."""
import base64
import csv
import ipaddress
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import urllib.error
import urllib.request
from urllib.parse import urlsplit
from .engine import DeployError, load_settings, docker_ready, running_keys, action
from .integrations import NoRedirect

FILTERS = {
    "Balanced": (
        ("AdGuard DNS filter","https://adguardteam.github.io/AdGuardSDNSFilter/Filters/filter.txt"),
        ("HaGeZi Multi NORMAL","https://raw.githubusercontent.com/hagezi/dns-blocklists/main/adblock/multi.txt"),
    ),
    "Privacy + threat intelligence": (
        ("AdGuard DNS filter","https://adguardteam.github.io/AdGuardSDNSFilter/Filters/filter.txt"),
        ("HaGeZi Multi NORMAL","https://raw.githubusercontent.com/hagezi/dns-blocklists/main/adblock/multi.txt"),
        ("HaGeZi Threat Intelligence","https://raw.githubusercontent.com/hagezi/dns-blocklists/main/adblock/tif.txt"),
    ),
    "Keep existing lists": (),
}

def custom_url(raw):
    url=raw.strip()
    try:
        u=urlsplit(url)
        if u.scheme!="https" or not u.hostname or u.username or u.password or u.port not in (None,443) or u.fragment:
            raise ValueError()
        if "." not in u.hostname or u.hostname.endswith((".local",".localhost",".internal",".home",".lan")):
            raise ValueError()
        try: ipaddress.ip_address(u.hostname)
        except ValueError:pass
        else:raise ValueError()
    except ValueError:
        raise DeployError("Enter a public HTTPS blocklist URL (not an IP, local address or credentials).") from None
    return url

def adguard_request(s,user,password,path,payload=None):
    if not user or not password or ":" in user or any(c in user+password for c in "\r\n"):
        raise DeployError("Invalid AdGuard credentials.")
    auth=base64.b64encode((user+":"+password).encode()).decode()
    req=urllib.request.Request(s.local_url("adguard_admin")+"/control/filtering/"+path,
        data=None if payload is None else json.dumps(payload).encode(),
        headers={"Authorization":"Basic "+auth,"Content-Type":"application/json"})
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect()).open(req,timeout=180) as r:
            data=r.read(1_000_001)
            if len(data)>1_000_000:raise ValueError()
            return json.loads(data) if data.strip().startswith((b"{",b"[")) else None
    except (urllib.error.URLError,OSError,ValueError):
        raise DeployError("AdGuard request failed; verify wizard, credentials and filter URL in its UI.") from None

def apply_filters(request,profile,extra="",log=print):
    if profile not in FILTERS:raise DeployError("Unknown filter profile.")
    wanted=list(FILTERS[profile])
    if extra:wanted.append(("User-supplied optional filter",custom_url(extra)))
    status=request("status")
    if not isinstance(status,dict) or not isinstance(status.get("filters"),list):
        raise DeployError("Unexpected AdGuard filter status.")
    existing={f.get("url"):f for f in status["filters"] if isinstance(f,dict)}
    for name,url in wanted:
        if url in existing:
            log(name+": already present; "+("enabled" if existing[url].get("enabled") else "disabled — review in UI"))
            continue
        request("add_url",{"name":name,"url":url,"whitelist":False})
        log(name+": added")
    status=request("status")
    rows={f.get("url"):f for f in status["filters"]}
    for name,url in wanted:
        row=rows.get(url,{})
        log(f"{name}: enabled={bool(row.get('enabled'))}, rules={row.get('rules_count','unknown')}")
    log("No existing filters removed and no router/DNS settings changed. Test DNS separately; YouTube playback may be affected.")

def configure_adguard(root,user,password,profile,extra="",log=print):
    s=load_settings(root);docker_ready(log)
    if "adguard" not in running_keys(s,log):raise DeployError("Start managed AdGuard first.")
    apply_filters(lambda path,payload=None:adguard_request(s,user,password,path,payload),profile,extra,log)

def configure_kuma(root,user,password,log=print):
    if not user or not password or any(c in user+password for c in "\r\n\x00") or user!=user.strip() or password!=password.strip():
        raise DeployError("Enter valid Kuma credentials without surrounding whitespace or line breaks.")
    s=load_settings(root);docker_ready(log)
    if "autokuma" not in s.services or "uptime" not in running_keys(s,log):
        raise DeployError("Select AutoKuma and start Uptime Kuma first.")
    folder=s.root/"private"
    if not folder.is_dir() or folder.is_symlink():raise DeployError("Private credential directory missing; redeploy.")
    for p in (folder/"kuma_user",folder/"kuma_password"):
        if p.is_symlink():raise DeployError("Unsafe credentials path.")
    # Restrict these two dedicated files, never the user's general filesystem or system ACLs.
    if platform.system()=="Windows":
        try:
            result=subprocess.run(["whoami.exe","/user","/fo","csv","/nh"],capture_output=True,text=True,check=True,timeout=15)
            sid=next(csv.reader(result.stdout.splitlines()))[-1].strip()
            if not re.fullmatch(r"S-1-[0-9-]+",sid):raise ValueError()
            for p in (folder,folder/"kuma_user",folder/"kuma_password"):
                grant=f"*{sid}:" + ("(OI)(CI)F" if p==folder else "F")
                # Reset followed by removing inheritance removes previously inherited ACLs.
                for flags in (["/reset"],["/inheritance:r","/grant:r",grant]):
                    subprocess.run(["icacls.exe",str(p),*flags],capture_output=True,check=True,timeout=30)
        except (OSError,ValueError,StopIteration,subprocess.SubprocessError):
            raise DeployError("Could not protect Kuma credential files; no new credentials written.") from None
    else:
        os.chmod(folder,0o700)
        for p in (folder/"kuma_user",folder/"kuma_password"):os.chmod(p,0o600)
    (folder/"kuma_user").write_text(user,encoding="utf-8")
    (folder/"kuma_password").write_text(password,encoding="utf-8")
    action(s.root,"activate",log,"autokuma")
    log("AutoKuma started. Open Uptime Kuma and confirm the expected monitors and statuses; connection is not yet verified.")
