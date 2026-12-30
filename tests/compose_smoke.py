"""CI-only isolated Linux Docker smoke test. Never run on a populated project."""
import os, subprocess, tempfile, time
from pathlib import Path
from homelab.engine import Settings,materialize
from homelab.ports import resolve_ports
from homelab.health import probe_http

def main():
    if os.getenv("GITHUB_ACTIONS")!="true" or os.name!="posix":
        raise SystemExit("This smoke test runs only in GitHub Actions Linux.")
    if os.getenv("DOCKER_HOST") or os.getenv("DOCKER_CONTEXT"):
        raise SystemExit("Refusing nondefault Docker context.")
    with tempfile.TemporaryDirectory(prefix="homelab-ci-") as tmp:
        root=Path(tmp)/"server"
        s=resolve_ports(Settings(root,root/"media",("radarr","sonarr","prowlarr","homepage","uptime","autokuma","qbittorrent")))
        materialize(s)
        base=["docker","compose","-p",s.project,"-f",str(root/"compose.json")]
        def run(*args):subprocess.run([*base,*args],check=True,timeout=600)
        services=("radarr","sonarr","prowlarr","homepage","uptime","qbittorrent")
        try:
            run("--profile","*","config","--quiet")
            run("up","-d","--pull","always",*services)
            pending=set(services);deadline=time.monotonic()+240
            while pending and time.monotonic()<deadline:
                for key in list(pending):
                    state=probe_http(s.local_url(key))
                    if state.startswith(("HTTP 2","HTTP 3","HTTP 401","HTTP 403")):
                        print(key,state,flush=True);pending.remove(key)
                if pending:time.sleep(5)
            if pending:raise RuntimeError("Not reachable: "+", ".join(sorted(pending)))
            run("ps")
        finally:
            run("--profile","*","down","-v","--remove-orphans")
if __name__=="__main__":main()
