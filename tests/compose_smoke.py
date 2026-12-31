"""CI-only isolated Linux Docker smoke test. Never run on a populated project."""
import os, subprocess, tempfile, time
from pathlib import Path
from homelab.engine import Settings,materialize
from homelab.ports import resolve_ports
from homelab.health import probe_http
from homelab.integrations import discover_key,api,root_folder,link_app

def main():
    if os.getenv("GITHUB_ACTIONS")!="true" or os.name!="posix":
        raise SystemExit("This smoke test runs only in GitHub Actions Linux.")
    if os.getenv("DOCKER_HOST") or os.getenv("DOCKER_CONTEXT"):
        raise SystemExit("Refusing nondefault Docker context.")
    with tempfile.TemporaryDirectory(prefix="homelab-ci-") as tmp:
        root=Path(tmp)/"server"
        s=resolve_ports(Settings(root,root/"media",("radarr","sonarr","prowlarr","homepage","uptime","autokuma","qbittorrent","maintainerr","beszel","speedtest")))
        materialize(s)
        # LinuxServer containers write as UID/GID 1000. This isolated Linux test
        # explicitly assigns ownership of its disposable media mount only.
        subprocess.run(["sudo","chown","-Rh","1000:1000","--",str(s.media)],check=True,timeout=30)
        base=["docker","compose","-p",s.project,"-f",str(root/"compose.json")]
        def run(*args):subprocess.run([*base,*args],check=True,timeout=600)
        services=("radarr","sonarr","prowlarr","homepage","uptime","qbittorrent","maintainerr","beszel","speedtest")
        try:
            run("--profile","*","config","--quiet")
            run("up","-d","--pull","always",*services)
            pending=set(services);deadline=time.monotonic()+360
            while pending and time.monotonic()<deadline:
                for key in list(pending):
                    state=probe_http(s.local_url(key))
                    if state.startswith(("HTTP 2","HTTP 3","HTTP 401","HTTP 403")):
                        print(key,state,flush=True);pending.remove(key)
                if pending:time.sleep(5)
            if pending:raise RuntimeError("Not reachable: "+", ".join(sorted(pending)))
            run("ps")
            start=time.monotonic()
            keys={k:discover_key(s,k,lambda _:None) for k in ("radarr","sonarr","prowlarr")}
            request=lambda svc,key,path,payload=None:api(svc,key,path,payload,host_port=s.host_port(svc))
            for app in ("radarr","sonarr"):
                assert root_folder(app,keys[app],request), f"{app}: root folder was not created"
                assert not root_folder(app,keys[app],request), f"{app}: root folder was duplicated"
                assert link_app(app,keys[app],keys["prowlarr"],request), f"{app}: link was not created"
                assert not link_app(app,keys[app],keys["prowlarr"],request), f"{app}: link was duplicated"
            print(f"Live Arr root folder and Prowlarr link checks passed in {time.monotonic()-start:.1f}s.",flush=True)
        finally:
            try:
                run("--profile","*","down","-v","--remove-orphans")
            finally:
                # GitHub's disposable Linux runner may have root-owned bind-mount logs.
                # This is restricted to the randomly created temporary CI tree.
                subprocess.run(["sudo","chown","-Rh",f"{os.getuid()}:{os.getgid()}","--",tmp],check=True,timeout=30)
if __name__=="__main__":main()
