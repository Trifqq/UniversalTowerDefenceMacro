"""Paths, saved-data location, and self-update.

Saved profiles (config.json, macros.json, templates/) live in DATA_DIR, which is outside the
program folder, so replacing the program never touches them.

Update manifest (JSON served from app_info.json's "update_url"):
  {"version": "1.2.0",
   "download_url": "https://example.com/UniversalTowerDefenceMacro.exe",   (or a .zip of source files)
   "sha256": "<hex digest of the download>",
   "notes": "optional text shown to the user"}
"""

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

FROZEN = getattr(sys, "frozen", False)
APP_DIR = Path(sys.executable).resolve().parent if FROZEN else Path(__file__).resolve().parent
RESOURCE_DIR = Path(sys._MEIPASS) if FROZEN and hasattr(sys, "_MEIPASS") else APP_DIR
DATA_DIR = Path(os.environ.get("APPDATA", Path.home())) / "UniversalTowerDefenceMacro"
INFO_FILE = RESOURCE_DIR / "app_info.json"
USER_FILES = ("config.json", "macros.json")


def load_info():
    return json.loads(INFO_FILE.read_text(encoding="utf-8"))


def ensure_data_dir():
    """Create the saved-data folder and copy profiles from the old program folder once."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    (DATA_DIR / "templates").mkdir(exist_ok=True)
    for name in USER_FILES:
        old = APP_DIR / name
        new = DATA_DIR / name
        if old.exists() and not new.exists():
            shutil.copy2(old, new)
    old_templates = APP_DIR / "templates"
    if old_templates.is_dir():
        for item in old_templates.iterdir():
            target = DATA_DIR / "templates" / item.name
            if item.is_file() and not target.exists():
                shutil.copy2(item, target)


def _version_tuple(text):
    return tuple(int(part) for part in str(text).strip().split("."))


GITHUB_PREFIX = "github:"
SETUP_PREFIX = "UniversalTowerDefenceMacro-Setup-"


def _get_json(url, timeout):
    req = urllib.request.Request(url, headers={
        "Accept": "application/vnd.github+json",
        "User-Agent": "UniversalTowerDefenceMacro-Updater",
    })
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _check_github(repo, current_version, timeout):
    """Read the latest GitHub release. The release must contain the installer and SHA256SUMS.txt."""
    release = _get_json(f"https://api.github.com/repos/{repo}/releases/latest", timeout)
    version = release["tag_name"].lstrip("v")
    if _version_tuple(version) <= _version_tuple(current_version):
        return None
    assets = {a["name"]: a["browser_download_url"] for a in release.get("assets", [])}
    setup = next((n for n in assets if n.startswith(SETUP_PREFIX) and n.endswith(".exe")), None)
    if setup is None or "SHA256SUMS.txt" not in assets:
        raise RuntimeError(f"release {release['tag_name']} has no installer or checksum file")
    req = urllib.request.Request(assets["SHA256SUMS.txt"], headers={"User-Agent": "UniversalTowerDefenceMacro-Updater"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        sums = resp.read().decode("utf-8")
    digest = None
    for line in sums.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[-1].lstrip("*") == setup:
            digest = parts[0]
    if digest is None:
        raise RuntimeError(f"no checksum listed for {setup}")
    return {"version": version, "download_url": assets[setup], "sha256": digest,
            "notes": (release.get("body") or "")[:400]}


def check_for_update(current_version, update_url, timeout=10):
    """Return the update manifest if a newer version is available, else None.

    update_url is either "github:owner/repo" (reads the latest GitHub release) or a manifest URL."""
    if not update_url:
        return None
    if update_url.startswith(GITHUB_PREFIX):
        return _check_github(update_url[len(GITHUB_PREFIX):], current_version, timeout)
    with urllib.request.urlopen(update_url, timeout=timeout) as resp:
        manifest = json.loads(resp.read().decode("utf-8"))
    if _version_tuple(manifest["version"]) > _version_tuple(current_version):
        return manifest
    return None


def download(manifest, log=print):
    """Download the update and verify its SHA-256. Returns the local file path."""
    url = manifest["download_url"]
    suffix = Path(url.split("?")[0]).suffix or ".bin"
    dest = Path(tempfile.mkdtemp(prefix="utdm_update_")) / f"update{suffix}"
    log(f"Downloading version {manifest['version']}...")
    with urllib.request.urlopen(url, timeout=60) as resp, open(dest, "wb") as out:
        shutil.copyfileobj(resp, out)
    digest = hashlib.sha256(dest.read_bytes()).hexdigest()
    if digest.lower() != manifest["sha256"].lower():
        dest.unlink(missing_ok=True)
        raise RuntimeError("download failed the checksum; update cancelled")
    return dest


def apply_update(path, log=print):
    """Install the downloaded update. Returns True if the caller should close and let the
    helper relaunch the app (exe case); False if the update was applied in place (source case)."""
    if path.suffix.lower() == ".exe" and path.name.startswith(SETUP_PREFIX):
        return _run_installer(path, log)
    if path.suffix.lower() == ".exe":
        if not FROZEN:
            raise RuntimeError("an .exe update can only be applied to the installed exe")
        return _replace_exe(path, log)
    if path.suffix.lower() == ".zip":
        _apply_source_zip(path, log)
        return False
    raise RuntimeError(f"unsupported update file type: {path.suffix}")


def _run_installer(setup_path, log):
    """Run the verified installer silently. It asks for admin rights (UAC), closes this app,
    replaces the program files, and relaunches the app. Saved macros are not touched."""
    log("Installing the update. Approve the Windows permission prompt if it appears.")
    subprocess.Popen([str(setup_path), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART",
                      "/CLOSEAPPLICATIONS"])
    return True


def _replace_exe(new_exe, log):
    current = Path(sys.executable).resolve()
    helper = Path(tempfile.mkdtemp(prefix="utdm_helper_")) / "update.bat"
    # Wait for this process to exit, swap the exe, relaunch. Program files only; DATA_DIR is untouched.
    helper.write_text(
        "@echo off\r\n"
        ":wait\r\n"
        f'move /Y "{current}" "{current}.old" >nul 2>&1\r\n'
        "if errorlevel 1 (timeout /t 1 /nobreak >nul & goto wait)\r\n"
        f'move /Y "{new_exe}" "{current}" >nul\r\n'
        f'del "{current}.old" >nul 2>&1\r\n'
        f'start "" "{current}"\r\n',
        encoding="ascii",
    )
    subprocess.Popen(["cmd", "/c", str(helper)], creationflags=subprocess.CREATE_NO_WINDOW)
    log("Update downloaded. Restarting to finish the install...")
    return True


def _apply_source_zip(zip_path, log):
    staging = Path(tempfile.mkdtemp(prefix="utdm_src_"))
    with zipfile.ZipFile(zip_path) as zf:
        zf.extractall(staging)
    # Copy program files over the install; never copy the saved-data files.
    for item in staging.rglob("*"):
        if not item.is_file():
            continue
        rel = item.relative_to(staging)
        if rel.name in USER_FILES:
            continue
        target = APP_DIR / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(item, target)
    req = APP_DIR / "requirements.txt"
    if req.exists():
        log("Installing requirements...")
        subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "-r", str(req)], check=True)
    log("Source update applied. Restart the app to use it.")


def relaunch():
    if FROZEN:
        subprocess.Popen([sys.executable])
