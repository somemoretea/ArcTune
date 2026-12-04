"""Provision a supported board at confirmed factory settings, without tuning it."""

import fcntl
import grp
import hashlib
import json
import os
import pwd
import subprocess
import sys
from dataclasses import asdict
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from arctune.core import atomic, discover
from arctune.service import Board, ROOT, require

KERNEL = "7.2.6-070206-generic"
SETUP_STATE = Path("/var/lib/arctune-driver")


def hint_path(device):
    return SETUP_STATE / ("step-" + hashlib.sha256(device.encode()).hexdigest())


def next_step(device):
    # Hints only affect labels. The privileged helper validates every reading.
    try:
        phase, boot = hint_path(device).read_text().split()
        current = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
    except (OSError, ValueError):
        return "first"
    if phase == "reference":
        return "shutdown" if current == boot else "verify"
    return "restart" if current == boot else "configured"


def snapshot(board):
    session = (board.node / "session_test").read_text().split()
    require(
        set(session) == {"enrolled=0", "attempted=0", "ready=0", "faulted=0"},
        "Start from an untouched driver session.",
    )
    limits = board.limits()
    limits.validate(limits)
    require(
        limits.offset == 0 and limits.watts == 275,
        "Restore the B70 factory voltage and 275 W limit first.",
    )
    baseline = board.raw()
    require(
        board.raw() == baseline and board.limits() == limits,
        "Factory readings changed.",
    )
    return dict(factory=asdict(limits), baseline=baseline)


def recover(board):
    require(
        board.state and board.state.get("blocked"), "No blocked settings for this card."
    )
    current = snapshot(board)
    require(
        all(board.state.get(k) == v for k, v in current.items()),
        "Factory reference mismatch. Recovery stopped.",
    )
    board.state.update(saved=current["factory"], blocked=False)
    board.save()


def provision(board, boot, authorize):
    require(
        not board.state and not board.path.exists(), "Already configured. See Recovery."
    )
    current = snapshot(board)
    capture = board.path.with_suffix(".reference")
    if not capture.exists():
        atomic(capture, dict(boot=boot, reference=current))
        return "Reference saved. Power off completely, start at factory settings and run setup again."
    previous = json.loads(capture.read_text())
    require(previous["boot"] != boot, "Power off completely before the second check.")
    require(previous["reference"] == current, "Factory readings differ. Setup stopped.")
    authorize()
    require(snapshot(board) == current, "Readings changed during setup.")
    atomic(board.path, dict(**current, saved=current["factory"], blocked=False))
    capture.unlink()
    return "Factory settings verified. Restart to connect the controller. Automatic tuning is off."


def authorize(user):
    def run(*args):
        subprocess.run(args, check=True, stdout=subprocess.DEVNULL)

    try:
        grp.getgrnam("arctune")
    except KeyError:
        run("/usr/sbin/groupadd", "--system", "arctune")
    run("/usr/sbin/usermod", "-aG", "arctune", "--", user)
    run("/usr/bin/systemctl", "daemon-reload")
    run("/usr/bin/systemctl", "enable", "arctune.service", "arctune-sleep.service")


def main():
    require(os.geteuid() == 0 and "PKEXEC_UID" in os.environ, "Use Setup in ArcTune.")
    user = pwd.getpwuid(int(os.environ["PKEXEC_UID"])).pw_name
    require(
        os.uname().release == KERNEL and os.uname().machine == "x86_64",
        "Unsupported kernel.",
    )
    require(
        len(sys.argv) == 3 and sys.argv[2] == "--confirmed-factory",
        "Confirm factory settings first.",
    )
    devices = {p.name: p for p, name in discover() if name == "Arc Pro B70"}
    require(sys.argv[1] in devices, "Supported GPU unavailable.")
    ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (ROOT / "setup.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        board = Board(devices[sys.argv[1]])
        boot = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
        message = provision(board, boot, lambda: authorize(user))
        SETUP_STATE.mkdir(mode=0o755, exist_ok=True)
        hint = hint_path(sys.argv[1])
        hint.write_text(
            ("configured" if board.path.exists() else "reference") + " " + boot
        )
        hint.chmod(0o644)
        print(message)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        sys.exit(str(exc) or "Setup failed. Check the hardware guide.")
