"""Explicitly approved updates from the fixed Vice Launcher GitHub repository."""
from __future__ import annotations
import hashlib, json, os, re, subprocess, sys, tempfile, urllib.request, urllib.error
from pathlib import Path
from urllib.parse import urlsplit

REPO = "qitsma88-ux/Vice-Launcher"
API = f"https://api.github.com/repos/{REPO}/releases/latest"
MAX_EXE = 150 * 1024 * 1024
VERSION_PATTERN = re.compile(r"v?(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)\Z")
HEX_DIGEST = re.compile(r"[0-9a-f]{64}\Z")
def version_tuple(value):
    match=VERSION_PATTERN.fullmatch(value)
    if not match:raise ValueError("Unsupported version number")
    return tuple(map(int,match.groups()))
def open_url(url):
    if urlsplit(url).scheme!="https":raise RuntimeError("HTTPS required")
    req=urllib.request.Request(url,headers={"User-Agent":"ViceLauncher-Updater","Accept":"application/vnd.github+json"})
    response=urllib.request.urlopen(req,timeout=20)
    if urlsplit(response.geturl()).scheme!="https":
        response.close();raise RuntimeError("Insecure redirect rejected")
    return response
def get_bytes(url,limit):
    with open_url(url) as response:
        data=response.read(limit+1)
    if len(data)>limit:raise RuntimeError("Release data exceeded size limit")
    return data
def allowed_asset(asset,tag,name):
    expected=f"https://github.com/{REPO}/releases/download/{tag}/{name}"
    if asset.get("name")!=name or asset.get("browser_download_url")!=expected:
        raise RuntimeError("Unexpected release asset URL")
    return expected
def parse_release(release,current):
    latest=release.get("tag_name","")
    if release.get("draft") or release.get("prerelease"):raise RuntimeError("No stable release available")
    if version_tuple(latest)<=version_tuple(current):
        return {"current":current,"latest":latest,"available":False}
    assets={a.get("name"):a for a in release.get("assets",[])}
    if "ViceLauncher.exe" not in assets or "SHA256SUMS.txt" not in assets:
        raise RuntimeError("Release is missing the executable or checksum")
    executable=assets["ViceLauncher.exe"]; checksum=assets["SHA256SUMS.txt"]
    size=executable.get("size",0)
    if not isinstance(size,int) or not 1<=size<=MAX_EXE:raise RuntimeError("Unexpected package size")
    return {"current":current,"latest":latest,"available":True,"size":size,
      "exe":allowed_asset(executable,latest,"ViceLauncher.exe"),
      "checksum":allowed_asset(checksum,latest,"SHA256SUMS.txt"),
      "release_url":f"https://github.com/{REPO}/releases/tag/{latest}",
      "notes":str(release.get("body") or "")[:6000],
      "asset_digest":executable.get("digest")}
def check(current):
    try:raw=get_bytes(API,2*1024*1024)
    except urllib.error.HTTPError as exc:
        if exc.code==404:return {"current":current,"latest":None,"available":False,"message":"No published release yet."}
        raise
    return parse_release(json.loads(raw),current)
def checksum_value(raw):
    for line in raw.decode("ascii").splitlines():
        m=re.fullmatch(r"([0-9a-fA-F]{64})\s+\*?ViceLauncher\.exe",line.strip())
        if m:return m[1].lower()
    raise RuntimeError("Missing valid SHA-256 checksum")
def download(info,directory):
    digest=checksum_value(get_bytes(info["checksum"],4096))
    metadata_digest=info.get("asset_digest")
    if metadata_digest and metadata_digest!="sha256:"+digest:
        raise RuntimeError("GitHub asset digest and checksum disagree")
    fd,name=tempfile.mkstemp(prefix=".vice-update-",suffix=".exe",dir=directory)
    path=Path(name)
    try:
        h=hashlib.sha256();total=0
        with os.fdopen(fd,"wb") as file,open_url(info["exe"]) as response:
            while True:
                chunk=response.read(128*1024)
                if not chunk:break
                total+=len(chunk)
                if total>info["size"] or total>MAX_EXE:raise RuntimeError("Unexpected download size")
                h.update(chunk);file.write(chunk)
            file.flush();os.fsync(file.fileno())
        if total!=info["size"] or h.hexdigest()!=digest:raise RuntimeError("Update checksum or size verification failed")
        with path.open("rb") as f:
            if f.read(2)!=b"MZ":raise RuntimeError("Update is not a Windows executable")
        return path,digest
    except Exception:
        path.unlink(missing_ok=True);raise
# Paths are passed via environment, not interpolated into the PowerShell program.
HELPER=r"""
$ErrorActionPreference = 'Stop'
$current = $env:VICE_UPDATE_CURRENT
$stage = $env:VICE_UPDATE_STAGE
$backup = $env:VICE_UPDATE_BACKUP
$log = $env:VICE_UPDATE_LOG
$expected = $env:VICE_UPDATE_DIGEST
function Write-UpdateLog([string]$msg) { Add-Content -LiteralPath $log -Value ((Get-Date -Format o) + ' ' + $msg) }
try {
    if ((Get-FileHash -LiteralPath $stage -Algorithm SHA256).Hash.ToLowerInvariant() -ne $expected) { throw 'Staged file changed' }
    $old = [int]$env:VICE_UPDATE_PID
    Wait-Process -Id $old -Timeout 30 -ErrorAction SilentlyContinue
    $moved = $false
    for ($i=0; $i -lt 60; $i++) {
        try { [IO.File]::Move($current,$backup); $moved=$true; break } catch { Start-Sleep -Milliseconds 500 }
    }
    if (!$moved) { throw 'Could not replace the running executable; existing launcher retained' }
    try {
        [IO.File]::Move($stage,$current)
        $env:PYINSTALLER_RESET_ENVIRONMENT='1'
        $child = Start-Process -FilePath $current -WorkingDirectory ([IO.Path]::GetDirectoryName($current)) -PassThru
        Start-Sleep -Seconds 8
        if ($child.HasExited) { throw 'New launcher exited during startup' }
        Write-UpdateLog 'Update installed. Previous executable retained.'
    } catch {
        if (Test-Path -LiteralPath $current) {
            $failed=$current+'.failed-'+[Guid]::NewGuid().ToString('N')
            [IO.File]::Move($current,$failed)
        }
        [IO.File]::Move($backup,$current)
        Start-Process -FilePath $current -WorkingDirectory ([IO.Path]::GetDirectoryName($current))
        throw
    }
} catch { Write-UpdateLog $_.Exception.Message }
"""
def install(info,home):
    if sys.platform!="win32" or not getattr(sys,"frozen",False):
        raise RuntimeError("Automatic installation requires the standalone Windows EXE. Use GitHub Releases for the source build.")
    current=Path(sys.executable).resolve()
    if current.name.lower()!="vicelauncher.exe":raise RuntimeError("Use the original ViceLauncher.exe filename")
    stage,digest=download(info,current.parent)
    # Windows app installs should be in user-writable folders. Never elevate.
    backup=current.with_name("ViceLauncher-previous-"+hashlib.sha256(os.urandom(16)).hexdigest()[:10]+".exe")
    env=os.environ.copy()
    env.update(VICE_UPDATE_CURRENT=str(current),VICE_UPDATE_STAGE=str(stage),VICE_UPDATE_BACKUP=str(backup),
      VICE_UPDATE_LOG=str(home/"update.log"),VICE_UPDATE_DIGEST=digest,VICE_UPDATE_PID=str(os.getpid()))
    try:
        subprocess.Popen(["powershell.exe","-NoProfile","-NonInteractive","-Command",HELPER],
                         env=env,creationflags=subprocess.CREATE_NO_WINDOW|subprocess.DETACHED_PROCESS,
                         close_fds=True)
    except Exception:
        stage.unlink(missing_ok=True);raise
