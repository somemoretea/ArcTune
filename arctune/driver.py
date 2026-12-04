"""Fixed, package-owned driver installation tasks. No caller-supplied module paths."""

import fcntl
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from arctune.setup import KERNEL
from arctune.updates import HTTPS

TOOLS = Path(__file__).resolve().parents[1] / "kernel"
HEADERS = Path("/lib/modules") / KERNEL / "build/Module.symvers"
STATE = Path("/var/lib/arctune-driver")
PENDING = Path("/run/arctune-driver-pending")
SOURCE = "https://cdn.kernel.org/pub/linux/kernel/v7.x/linux-7.2.6.tar.xz"
DIGEST = "039aef84f2b0994aeda3f4fcfc3d02ec9d7a9bbb9020ea264c43f446c860f606"
HEADER_URL = "https://kernel.ubuntu.com/mainline/v7.2.6/amd64/"
HEADER_FILES = {
    "linux-headers-7.2.6-070206_7.2.6-070206.202609141300_all.deb": "eb3eee8cba41d71aae8ce8d48e75656eca7928f1c317f20f3d85bf835ee310b5",
    "linux-headers-7.2.6-070206-generic_7.2.6-070206.202609141300_amd64.deb": "c9be23bb68ae4894cb16db97c5537ff6cc7dc5c0b01deca3d49c0e7c9b839623",
}
PACKAGES = "build-essential gcc-15 flex bison bc libelf-dev libssl-dev dwarves patch xz-utils".split()


def progress(message):
    print(message, flush=True)


def run(*args, output=None):
    with tempfile.TemporaryFile() as log:
        proc = subprocess.run(
            args, stdin=subprocess.DEVNULL, stdout=output or log, stderr=log
        )
        if proc.returncode:
            log.seek(max(0, log.tell() - 1600))
            raise RuntimeError(
                log.read().decode(errors="replace").strip() or "Driver setup failed."
            )


def download(path):
    fetch(SOURCE, path, DIGEST, "Linux")


def fetch(url, path, expected, title):
    digest = hashlib.sha256()
    with (
        urllib.request.build_opener(HTTPS).open(url, timeout=45) as response,
        path.open("xb") as dest,
    ):
        total = int(response.headers.get("Content-Length") or 0)
        last = -1
        while chunk := response.read(1024 * 1024):
            if dest.tell() + len(chunk) > 200 * 1024**2:
                raise ValueError("Unexpected source archive size.")
            digest.update(chunk)
            dest.write(chunk)
            percent = min(100, 100 * dest.tell() // total) if total else 0
            if percent != last:
                progress(
                    f"Downloading {title} · {percent}%"
                    if total
                    else f"Downloading {title}…"
                )
                last = percent
    if digest.hexdigest() != expected:
        path.unlink()
        raise ValueError(f"{title} verification failed.")
    path.chmod(0o644)


def prerequisites():
    run(TOOLS / "stage-xe.sh", "--check")
    if not Path("/run/systemd/system").is_dir():
        raise ValueError("Driver setup requires systemd.")
    available = (
        int(
            next(
                line.split()[1]
                for line in Path("/proc/meminfo").read_text().splitlines()
                if line.startswith("MemAvailable:")
            )
        )
        * 1024
    )
    if available < 8 * 1024**3:
        raise ValueError("Free 8 GiB of memory for the temporary build and compiler.")
    if shutil.disk_usage("/var/cache").free < 1024**3:
        raise ValueError(
            "Free 1 GiB in /var/cache for downloads and the finished module."
        )
    boot = Path("/boot") / ("initrd.img-" + KERNEL)
    if shutil.disk_usage(boot.parent).free < boot.stat().st_size + 64 * 1024**2:
        raise ValueError("Insufficient space for a second boot image.")


def dependencies(folder):
    missing = []
    for package in PACKAGES:
        result = subprocess.run(
            ["dpkg-query", "-W", "-f=${db:Status-Status}", package],
            capture_output=True,
            text=True,
        )
        if result.stdout != "installed":
            missing.append(package)
    headers = HEADERS
    if not headers.is_file():
        for name, digest in HEADER_FILES.items():
            package = folder / name
            fetch(HEADER_URL + name, package, digest, "kernel headers")
            missing.append(str(package))
    if missing:
        progress("Installing build tools…")
        run("apt-get", "update", "-q")
        run(
            "apt-get",
            "install",
            "-y",
            "--no-remove",
            "--no-upgrade",
            "--no-install-recommends",
            *missing,
        )
    if not headers.is_file():
        raise ValueError("Matching kernel headers are incomplete.")


def build(source, module):
    # Kernel builds execute freshly compiled host tools. Use a private,
    # size-limited workspace that disappears when the transient unit exits.
    with module.open("xb") as output:
        run(
            "systemd-run",
            "--quiet",
            "--wait",
            "--collect",
            "--pipe",
            "--property=DynamicUser=yes",
            "--property=PrivateNetwork=yes",
            "--property=ProtectHome=yes",
            "--property=NoNewPrivileges=yes",
            "--property=TemporaryFileSystem=/work:rw,exec,nosuid,nodev,mode=1777,size=6G",
            "--property=RuntimeMaxSec=45min",
            "/bin/bash",
            "-ec",
            'cd /work; cp /usr/bin/true check; ./check; "$1" "$2" build >&2; cat build/xe.ko',
            "arctune",
            TOOLS / "build-xe.sh",
            source,
            output=output,
        )
    if not module.stat().st_size:
        raise ValueError("Build produced no module.")


def install():
    progress("Checking compatibility…")
    prerequisites()
    with tempfile.TemporaryDirectory(dir="/var/cache", prefix="arctune-source-") as tmp:
        root = Path(tmp)
        root.chmod(0o711)
        source = root / "linux.tar.xz"
        module = root / "xe.ko"
        download(source)
        dependencies(root)
        progress("Building the Xe driver · This can take several minutes")
        build(source, module)
        progress("Backing up and verifying the boot image…")
        run(TOOLS / "stage-xe.sh", "--stage", module)


def perform(action):
    if PENDING.exists():
        raise ValueError("Power off and start again before another driver change.")
    if action == "install":
        install()
        (STATE / "managed").touch(mode=0o644)
    elif action == "restore" and (STATE / "managed").is_file():
        progress("Restoring the original boot image…")
        run(TOOLS / "stage-xe.sh", "--restore")
        (STATE / "managed").unlink()
    else:
        raise ValueError("No matching driver operation.")
    PENDING.write_text(action)
    progress("Power off completely, then start your PC again.")


def request(action, report):
    if action not in ("install", "restore"):
        raise ValueError("Unknown driver operation.")
    command = [
        "/usr/bin/pkexec",
        "/usr/bin/python3",
        "-IB",
        "/usr/lib/arctune/arctune/driver.py",
        action,
    ]
    with (
        tempfile.TemporaryFile() as errors,
        subprocess.Popen(
            command, stdout=subprocess.PIPE, stderr=errors, text=True
        ) as process,
    ):
        last = ""
        for line in process.stdout:
            last = line.strip()
            report(last)
        code = process.wait()
        if code in (126, 127):
            return "Setup cancelled or authorization unavailable."
        if code:
            errors.seek(0)
            raise RuntimeError(
                errors.read().decode(errors="replace").strip()[-1600:]
                or "Driver setup failed."
            )
        return last


def main():
    if os.geteuid() != 0 or len(sys.argv) != 2:
        raise ValueError("Use Hardware in ArcTune.")
    os.environ.clear()
    os.environ.update(
        PATH="/usr/sbin:/usr/bin:/sbin:/bin",
        HOME="/root",
        LANG="C.UTF-8",
        DEBIAN_FRONTEND="noninteractive",
    )
    os.chdir("/")
    os.umask(0o022)
    STATE.mkdir(mode=0o755, exist_ok=True)
    with (STATE / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        perform(sys.argv[1])


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        sys.exit(str(exc) or "Driver setup failed.")
