"""Read and lower board limits exposed by the standard Intel Xe driver."""

from dataclasses import dataclass
import fcntl
import os
from pathlib import Path
import stat
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from arctune.core import ARC_PRO_MODELS, device_identity, discover, read_text
from arctune.service import require

WATT = 1_000_000
ATTRIBUTES = {"sustained": "power1_max", "burst": "power1_cap"}


def positive(path):
    try:
        value = int(path.read_text())
    except (OSError, ValueError):
        return None
    return value if value > 0 else None


def xe_hwmon(device):
    if device_identity(device)["driver"] != "xe":
        return None
    nodes = (device / "hwmon").glob("hwmon*")
    return next((p for p in sorted(nodes) if read_text(p / "name") == "xe"), None)


def board_limits(device):
    hw = xe_hwmon(device)
    if not hw:
        return {}
    attributes = dict(
        ATTRIBUTES,
        rated="power1_rated_max",
        burst_min="power1_cap_min",
        burst_max="power1_cap_max",
    )
    return {
        label: value / WATT
        for label, name in attributes.items()
        if (value := positive(hw / name)) is not None
    }


@dataclass(frozen=True)
class Limit:
    kind: str
    path: Path
    current: int
    minimum: int


def native_limits(device):
    identity = device_identity(device)
    supported = {f"8086:{code[2:]}" for code in ARC_PRO_MODELS}
    if identity["pci_id"] not in supported or any(device.glob("tile*/gt*/arctune")):
        return []
    hw = xe_hwmon(device)
    if not hw:
        return []
    limits = []
    for kind, name in ATTRIBUTES.items():
        path = hw / name
        current = positive(path)
        if current is None:
            continue
        try:
            writable = bool(path.stat().st_mode & stat.S_IWUSR)
        except OSError:
            continue
        minimum = (positive(hw / "power1_cap_min") if kind == "burst" else None) or WATT
        if writable and -(-minimum // WATT) < current // WATT:
            limits.append(Limit(kind, path, current, minimum))
    return limits


def lower(device, kind, expected, watts):
    limit = next((item for item in native_limits(device) if item.kind == kind), None)
    require(
        limit is not None,
        "This card's power limit is unavailable or controlled by ArcTune tuning.",
    )
    require(
        limit.current == expected,
        "The power limit changed. Reopen Tuning and try again.",
    )
    target = watts * WATT
    require(
        limit.minimum <= target < limit.current,
        "Choose a lower limit within the displayed range.",
    )
    limit.path.write_text(str(target))
    actual = positive(limit.path)
    if actual is None or actual > limit.current:
        limit.path.write_text(str(limit.current))
        raise RuntimeError("The driver returned an unexpected limit.")
    if actual >= limit.current:
        raise ValueError("The driver kept the current limit.")
    return actual / WATT


def main():
    require(os.geteuid() == 0 and len(sys.argv) == 5, "Use the ArcTune power control.")
    name, kind, expected, watts = sys.argv[1:]
    devices = {p.name: p for p, _ in discover()}
    require(
        name in devices and kind in ATTRIBUTES,
        "Selected GPU or power limit unavailable.",
    )
    with Path("/run/lock/arctune-native-power.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        print(f"{lower(devices[name], kind, int(expected), int(watts)):g}")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError) as exc:
        sys.exit(str(exc))
