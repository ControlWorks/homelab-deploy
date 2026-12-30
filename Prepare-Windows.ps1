# Run only on the TARGET Windows 11 laptop. No changes unless switches are explicitly selected.
[CmdletBinding(SupportsShouldProcess=$true)]
param(
    [switch]$EnableWSL,
    [switch]$InstallDocker,
    [switch]$InstallTailscale
)
$ErrorActionPreference = 'Stop'
if ($env:OS -ne 'Windows_NT') { throw 'Windows only.' }
function Invoke-Checked {
    param([string]$Exe, [string[]]$ArgsList)
    & $Exe @ArgsList
    if ($LASTEXITCODE -ne 0 -and $LASTEXITCODE -ne 3010) { throw "$Exe failed (exit $LASTEXITCODE)." }
    if ($LASTEXITCODE -eq 3010) { Write-Warning 'Restart required before continuing.' }
}
Write-Host "HomeLab Deploy: Windows prerequisite check"
Get-CimInstance Win32_OperatingSystem | Select-Object Caption,Version,OSArchitecture
$machine = Get-CimInstance Win32_ComputerSystem
Write-Host ('RAM: {0:N1} GB' -f ($machine.TotalPhysicalMemory / 1GB))
Get-PSDrive -PSProvider FileSystem | Select-Object Name,Used,Free
foreach ($name in @('wsl.exe','winget.exe','docker.exe','tailscale.exe','py.exe')) {
    $found = Get-Command $name -ErrorAction SilentlyContinue
    if ($found) { Write-Host "$name : found" } else { Write-Host "$name : not on PATH" }
}
if ($EnableWSL -and $PSCmdlet.ShouldProcess('Windows features','Enable WSL 2')) {
    Write-Host 'This may need administrator access and a restart. Rerun after restarting.'
    Invoke-Checked -Exe 'wsl.exe' -ArgsList @('--install','--no-distribution')
}
if (($InstallDocker -or $InstallTailscale) -and -not (Get-Command winget.exe -ErrorAction SilentlyContinue)) {
    throw 'WinGet unavailable. Install App Installer from Microsoft or use upstream installers.'
}
if ($InstallDocker -and $PSCmdlet.ShouldProcess('Docker Desktop','Install using WinGet')) {
    if (Get-Command docker.exe -ErrorAction SilentlyContinue) {
        Write-Host 'Docker CLI exists; skipping package installation. Verify Docker Desktop.'
    } else {
        Invoke-Checked -Exe 'winget.exe' -ArgsList @('install','--exact','--id','Docker.DockerDesktop','--source','winget')
    }
    Write-Host 'Launch Docker Desktop, choose Linux containers, accept applicable terms and wait until engine is ready.'
}
if ($InstallTailscale -and $PSCmdlet.ShouldProcess('Tailscale','Install using WinGet')) {
    if (Get-Command tailscale.exe -ErrorAction SilentlyContinue) {
        Write-Host 'Tailscale CLI exists; skipping package installation.'
    } else {
        Invoke-Checked -Exe 'winget.exe' -ArgsList @('install','--exact','--id','Tailscale.Tailscale','--source','winget')
    }
    Write-Host 'Sign into your own Tailscale account using its system tray icon. No existing tailnet is joined automatically.'
}
Write-Host 'No router, firewall, startup, DNS, or application settings were changed by this script.'
