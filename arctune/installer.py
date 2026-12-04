"""Administrator boundary. Only signed ArcTune upgrades enter dpkg."""

import base64
import fcntl
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from arctune import VERSION
from arctune.releases import META, SIG, LIMIT, filename, number, validate

STORE = Path("/var/lib/arctune-updates")


def unpack(folder, version, files):
    folder.mkdir(mode=0o700)
    for name in (META, SIG, filename(version)):
        (folder / name).write_bytes(base64.b64decode(files[name], validate=True))
    return validate(folder, version)


def retain(folder, version):
    target = STORE / version
    if target.exists():
        validate(target, version)
        if (target / META).read_bytes() != (folder / META).read_bytes():
            raise ValueError("Version already exists with different release metadata.")
        return
    with tempfile.TemporaryDirectory(dir=STORE) as tmp:
        copy = Path(tmp) / "bundle"
        shutil.copytree(folder, copy)
        copy.chmod(0o755)
        (copy / "complete").touch()
        copy.rename(target)


def installed(version):
    status = subprocess.check_output(
        ["/usr/bin/dpkg-query", "-W", "-f=${Status} ${Version}", "arctune"], text=True
    )
    if status != "install ok installed " + version:
        raise RuntimeError("Installed package changed or is incomplete.")


def apply(folder, version):
    subprocess.run(
        ["/usr/bin/dpkg", "--install", folder / filename(version)],
        check=True,
        stdout=subprocess.DEVNULL,
    )
    installed(version)
    if (
        subprocess.check_output(
            ["/usr/bin/arctune", "--version"], text=True, timeout=20
        ).strip()
        != version
    ):
        raise RuntimeError("ArcTune startup check failed.")


def upgrade(payload):
    version = payload["version"]
    if number(version) <= number(VERSION):
        raise ValueError("Only newer releases can be installed.")
    installed(VERSION)
    with tempfile.TemporaryDirectory(dir=STORE) as tmp:
        new = Path(tmp) / "new"
        info = unpack(new, version, payload["new"])
        old = STORE / VERSION
        if not old.exists():
            source = Path(tmp) / "old"
            unpack(source, VERSION, payload["old"])
            retain(source, VERSION)
        previous = validate(old, VERSION)
        retain(new, version)
        try:
            apply(new, version)
        except Exception as failure:
            try:
                apply(old, VERSION)
            except Exception as rollback:
                raise RuntimeError(
                    f"Upgrade and recovery failed. Recovery package: {old / filename(VERSION)} ({rollback})"
                ) from failure
            raise RuntimeError(
                f"Update failed. Restored {VERSION}. {failure}"
            ) from failure
        message = f"Installed {version}. Reopen ArcTune."
        if previous["controller"] != info["controller"]:
            message += " Restart the PC to load the new controller."
        if previous["driver"] != info["driver"]:
            message += " Driver changes are separate. See release notes."
        return message


def main():
    if os.geteuid() != 0:
        raise PermissionError("Administrator authorization required.")
    os.environ.clear()
    os.environ.update(
        PATH="/usr/sbin:/usr/bin:/sbin:/bin",
        HOME="/root",
        LANG="C.UTF-8",
        DEBIAN_FRONTEND="noninteractive",
    )
    os.chdir("/")
    os.umask(0o022)
    STORE.mkdir(mode=0o755, exist_ok=True)
    with (STORE / "install.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        raw = sys.stdin.buffer.read(3 * LIMIT + 1)
        if len(raw) > 3 * LIMIT:
            raise ValueError("Update too large.")
        print(upgrade(json.loads(raw)))


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        sys.exit(str(error))
