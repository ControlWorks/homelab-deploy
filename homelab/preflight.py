"""Read-only host inspection and dependency installation with user-approved actions."""
from __future__ import annotations
import json, os, platform, shutil, subprocess
from pathlib import Path
from dataclasses import dataclass, asdict
from .engine import DeployError

@dataclass(frozen=True)
class Preflight:
    os_name: str
    cpu: str
    ram_gib: float | None
    free_gib: float
    disk_path: str
    virtualization: bool | None
    wsl: bool
    docker: bool
    engine: str
    winget: bool
    recommendation: str
    notes: tuple[str, ...]

def inspect_host(folder: Path) -> Preflight:
    path = folder.expanduser().resolve()
    while not path.exists() and path.parent != path:
        path=path.parent
    free=round(shutil.disk_usage(path).free/(1024**3),1)
    ram=None; cpu=platform.processor() or platform.machine(); virt=None
    notes=[]
    windows=platform.system()=="Windows"
    if windows:
        try:
            # Fixed, read-only CIM query; no credentials or arbitrary paths.
            cmd='''$c=Get-CimInstance Win32_ComputerSystem;$p=Get-CimInstance Win32_Processor|Select-Object -First 1;[pscustomobject]@{ram=$c.TotalPhysicalMemory;cpu=$p.Name;virt=($p.VirtualizationFirmwareEnabled -or $c.HypervisorPresent)}|ConvertTo-Json -Compress'''
            result=subprocess.run(["powershell.exe","-NoProfile","-NonInteractive","-Command",cmd],capture_output=True,text=True,encoding="utf-8",errors="replace",timeout=20,check=True)
            data=json.loads(result.stdout)
            ram=round(int(data["ram"])/(1024**3),1);cpu=str(data["cpu"]);virt=bool(data["virt"])
        except (OSError,ValueError,KeyError,subprocess.SubprocessError):notes.append("Hardware inspection incomplete; verify virtualization and RAM manually.")
    else:
        notes.append("Live provisioning supports Windows only; this is a development environment.")
    engine="not running or not checked"
    docker=bool(shutil.which("docker"))
    if docker and windows and not (os.getenv("DOCKER_HOST") or os.getenv("DOCKER_CONTEXT")):
        try:
            ctx=subprocess.run(["docker","context","inspect","--format","{{.Endpoints.docker.Host}}"],capture_output=True,text=True,timeout=10,check=True).stdout.strip().lower()
            if ctx in {"npipe:////./pipe/docker_engine","npipe:////./pipe/dockerdesktoplinuxengine"}:
                engine=subprocess.run(["docker","info","--format","{{.OSType}} {{.ServerVersion}}"],capture_output=True,text=True,timeout=15,check=True).stdout.strip()
            else:notes.append("Docker context is not a local Windows Desktop pipe.")
        except (OSError,subprocess.SubprocessError):pass
    if ram is None: recommendation="Lightweight media"
    elif ram<8: recommendation="Below Docker Desktop minimum"; notes.append("At least 8 GiB RAM is required for Docker Desktop; do not deploy on this host.")
    elif ram<16: recommendation="Lightweight media";notes.append("Use a small stack on this memory tier.")
    elif ram<32: recommendation="Media server"
    else: recommendation="Complete home lab"
    if free<50:notes.append("Less than the suggested 50 GiB free on the selected deployment drive. Docker's virtual disk may be on another drive.")
    if virt is False:notes.append("Virtualization may be disabled; verify BIOS/UEFI and WSL 2.")
    return Preflight(platform.platform(),cpu,ram,free,str(path),virt,bool(shutil.which("wsl.exe")),docker,engine,bool(shutil.which("winget.exe")),recommendation,tuple(notes))

def format_preflight(r: Preflight) -> str:
    return "\n".join([f"OS: {r.os_name}",f"CPU: {r.cpu}",f"RAM: {r.ram_gib if r.ram_gib is not None else 'unknown'} GiB",
                      f"Free storage: {r.free_gib} GiB ({r.disk_path})",
                      f"Virtualization: {'detected' if r.virtualization else 'not verified'}",
                      f"WSL command: {'present' if r.wsl else 'not detected'} (version/feature setup still required)",
                      f"Docker CLI: {'present' if r.docker else 'not detected'}",
                      f"Local Docker: {r.engine}",f"WinGet: {'present' if r.winget else 'not detected'}",
                      f"Recommended preset: {r.recommendation}",*r.notes])

def launch_prerequisite(kind: str):
    """Open a visible native installer/terminal. Never silently accepts licenses or changes DNS."""
    if platform.system()!="Windows":raise DeployError("Prerequisite installation is Windows-only.")
    packages={"docker":"Docker.DockerDesktop","tailscale":"Tailscale.Tailscale"}
    if kind in packages:
        if not shutil.which("winget.exe"):raise DeployError("WinGet is unavailable. Install from the official vendor site.")
        args=["winget.exe","install","--exact","--id",packages[kind],"--source","winget"]
        subprocess.Popen(args,creationflags=subprocess.CREATE_NEW_CONSOLE)
    elif kind=="wsl":
        # Open an elevated Windows Terminal via official executable. The user must approve UAC.
        # No execution-policy changes or automatic restart.
        subprocess.Popen(["powershell.exe","-NoProfile","-Command",
                          "Start-Process wsl.exe -ArgumentList '--install','--no-distribution' -Verb RunAs"],
                         creationflags=subprocess.CREATE_NEW_CONSOLE)
    else:raise DeployError("Unknown prerequisite.")
