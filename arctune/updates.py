"""Unprivileged GitHub discovery, notifications and downloads."""

import base64
import fcntl
import json
import os
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

from . import VERSION
from .core import atomic
from .releases import REPO, META, SIG, LIMIT, ROOT, filename, number, validate, verify

CONFIG = (
    Path(os.getenv("XDG_CONFIG_HOME", Path.home() / ".config")) / "arctune/updates.json"
)
CACHE = (
    Path(os.getenv("XDG_CACHE_HOME", Path.home() / ".cache")) / "arctune/releases.json"
)
API = f"https://api.github.com/repos/{REPO}/releases/latest"
BASE = f"https://github.com/{REPO}/releases/download"


def read(path):
    try:
        value = json.loads(path.read_text())
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def automatic():
    return read(CONFIG).get("daily", True)


class HTTPS(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if urlsplit(newurl).scheme != "https":
            raise ValueError("Insecure download refused.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(url, limit):
    req = urllib.request.Request(url, headers={"User-Agent": "ArcTune/" + VERSION})
    with urllib.request.build_opener(HTTPS).open(req, timeout=20) as response:
        data = response.read(limit + 1)
        if len(data) > limit:
            raise ValueError("Release file too large.")
        return data


def asset(version, name, limit):
    number(version)
    return fetch(f"{BASE}/v{version}/{name}", limit)


def latest():
    try:
        release = json.loads(fetch(API, 2**20))
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return "No public release available.", None
        raise
    tag = release.get("tag_name", "")
    if release.get("draft") or release.get("prerelease") or not tag.startswith("v"):
        raise ValueError("Expected a stable release.")
    version = tag[1:]
    if number(version) <= number(VERSION):
        return "Up to date.", None
    info = verify(asset(version, META, 65536), asset(version, SIG, 64), version)
    return f"Version {version} available.", info


def check(manual=False):
    CACHE.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with CACHE.with_suffix(".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        old = read(CACHE)
        age = time.time() - old.get("time", 0)
        if not manual and old.get("installed") == VERSION and 0 <= age < 86400:
            return old["message"], old.get("info")
        if not manual and not automatic():
            return "Automatic checks off.", None
        try:
            message, info = latest()
        except Exception as exc:
            message, info = f"Check failed · {exc}", None
        notified = old.get("notified")
        if info and notified != info["version"]:
            if manual:
                notified = info["version"]
            else:
                try:
                    subprocess.run(
                        [
                            "notify-send",
                            "-i",
                            "io.github.arctune.ArcTune",
                            "ArcTune",
                            message,
                        ],
                        check=True,
                        timeout=10,
                    )
                    notified = info["version"]
                except (OSError, subprocess.SubprocessError):
                    pass
        atomic(
            CACHE,
            dict(
                installed=VERSION,
                time=time.time(),
                message=message,
                info=info,
                notified=notified,
            ),
        )
        return message, info


def bundle(version, expected=None):
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        for name, limit in [(META, 65536), (SIG, 64)]:
            (folder / name).write_bytes(asset(version, name, limit))
        info = verify(
            (folder / META).read_bytes(), (folder / SIG).read_bytes(), version
        )
        if expected is not None and info != expected:
            raise ValueError("Release changed. Check again.")
        package = filename(version)
        (folder / package).write_bytes(asset(version, package, LIMIT))
        validate(folder, version)
        return encode(folder, version)


def encode(folder, version):
    return {
        name: base64.b64encode((folder / name).read_bytes()).decode("ascii")
        for name in (META, SIG, filename(version))
    }


def install(info):
    version = info["version"]
    payload = {"version": version, "new": bundle(version, info)}
    if not Path("/var/lib/arctune-updates", VERSION, "complete").exists():
        payload["old"] = bundle(VERSION)
    proc = subprocess.run(
        [
            "/usr/bin/pkexec",
            "/usr/bin/python3",
            "-IB",
            "/usr/lib/arctune/arctune/installer.py",
        ],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
    )
    if proc.returncode in (126, 127):
        raise RuntimeError("Installation cancelled or authorization unavailable.")
    if proc.returncode:
        raise RuntimeError(proc.stderr.strip()[-500:] or "Installation failed.")
    return proc.stdout.strip(), None


if __name__ == "__main__":
    check()
