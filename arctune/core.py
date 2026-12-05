"""Shared settings, trial state and telemetry. No installation side effects."""

import itertools
import json
import os
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path


def atomic(path, value):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False, mode="w") as out:
        json.dump(value, out, indent=2, allow_nan=False)
        out.flush()
        os.fsync(out.fileno())
    os.replace(out.name, path)
    fd = os.open(path.parent, os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


@dataclass(frozen=True)
class Settings:
    offset: int = 0
    watts: int = 250
    low: int = 800
    high: int = 2600
    boot: bool = False
    wake: bool = False

    def validate(self, factory, advanced=False):
        if any(
            type(v) is not int for v in (self.offset, self.watts, self.low, self.high)
        ):
            raise ValueError("Use whole numbers")
        if type(self.boot) is not bool or type(self.wake) is not bool:
            raise ValueError("Invalid restore option")
        if not (-100 if advanced else -50) <= self.offset <= 0:
            raise ValueError("Offset outside the selected range")
        if not 100 <= self.watts <= factory.watts:
            raise ValueError("Power outside the board range")
        if not 400 <= self.low <= self.high <= factory.high:
            raise ValueError("Check clock limits")
        if self.offset < -50 and self.watts > 230:
            raise ValueError("Reduce the power limit to 230 W or less")
        return self


def curve(baseline, offset):
    if type(offset) is not int or not -100 <= offset <= 0:
        raise ValueError("Invalid voltage offset")
    if (
        len(baseline) != 86
        or sorted(baseline) != list(baseline)
        or any(type(v) is not int or not 400 <= v <= 1200 for v in baseline)
    ):
        raise ValueError("Invalid baseline")
    return [max(baseline[0], v + offset) for v in baseline]


def number(path, scale=1):
    try:
        return int(path.read_text()) / scale
    except (OSError, ValueError):
        return None


ARC_PRO_MODELS = {
    "0xe212": "Arc Pro B50",
    "0xe211": "Arc Pro B60",
    "0xe222": "Arc Pro B65",
    "0xe223": "Arc Pro B70",
}
SENSOR_NAMES = {
    "power": "Board power",
    "package_power": "Package power",
    "core": "GPU temperature",
    "memory": "Memory temperature",
    "clock": "Clock",
    "fan": "Fan speed",
    "cap": "Board power limit",
}


def read_text(path):
    try:
        return path.read_text().strip()
    except (OSError, UnicodeError):
        return ""


def device_identity(device):
    def pci(field):
        value = read_text(device / field).lower()
        if (
            len(value) == 6
            and value.startswith("0x")
            and all(c in "0123456789abcdef" for c in value[2:])
        ):
            return value[2:]
        return None

    def pair(vendor, product):
        first, second = pci(vendor), pci(product)
        return f"{first}:{second}" if first and second else None

    try:
        driver = (device / "driver").readlink().name
    except OSError:
        driver = None
    gpu = pair("vendor", "device")
    subsystem = pair("subsystem_vendor", "subsystem_device")
    brands = {"1849": "ASRock", "8086": "Intel", "172f": "Sparkle", "1ef7": "Gunnir"}
    board_models = {
        ("8086:e223", "1849:6025"): "Arc Pro B70 Creator 32GB",
        ("8086:e223", "8086:1701"): "Arc Pro B70 reference board",
    }
    return {
        "pci_id": gpu,
        "subsystem_id": subsystem,
        "board_brand": brands.get(subsystem.split(":")[0]) if subsystem else None,
        "board_model": board_models.get((gpu, subsystem)),
        "driver": driver,
    }


def discover(root=Path("/sys/class/drm")):
    devices = {}
    cards = sorted(
        (path for path in root.glob("card[0-9]*") if path.name[4:].isdigit()),
        key=lambda path: int(path.name[4:]),
    )
    for card in cards:
        device = (card / "device").resolve()
        if read_text(device / "vendor").lower() == "0x8086":
            code = read_text(device / "device").lower()
            devices.setdefault(device, ARC_PRO_MODELS.get(code, "Intel GPU"))
    return list(devices.items())


def undetected_arc_pro(visible, root=Path("/sys/bus/pci/devices")):
    """Report known PCI devices that have no DRM card in the app."""
    visible = {path.resolve() for path in visible}
    found = []
    for device in sorted(root.iterdir()) if root.is_dir() else ():
        if (
            device.resolve() in visible
            or read_text(device / "vendor").lower() != "0x8086"
        ):
            continue
        model = ARC_PRO_MODELS.get(read_text(device / "device").lower())
        if model:
            found.append({"model": model, **device_identity(device)})
    return found


class Sensors:
    def __init__(self, device):
        self.device = device
        self.previous = {}
        self.sources = {}

    def sample(self):
        self.sources = {}
        data = dict.fromkeys(SENSOR_NAMES)
        now = time.monotonic()
        # A component hwmon instance can sit beside the GPU's own instance.
        nodes = {
            p: read_text(p / "name")
            for p in sorted((self.device / "hwmon").glob("hwmon*"))
        }
        driver = next((name for name in ("xe", "i915") if name in nodes.values()), None)
        hw = next((path for path, name in nodes.items() if name == driver), None)

        if hw is not None:
            self.read_power(data, hw, "power", 1, "card", now)
            if driver == "xe":
                self.read_power(data, hw, "package_power", 2, "pkg", now)
            self.read_temperatures(data, hw, driver)
            self.first(data, "fan", (hw / f"fan{i}_input" for i in range(1, 4)))
            # PL2 burst and PL1 sustained limits use different files. Keep the
            # existing PL2 readout when present and report which limit was read.
            self.first(data, "cap", (hw / "power1_cap", hw / "power1_max"), 1e6)
        else:
            self.previous.clear()

        clocks = sorted(self.device.glob("tile[0-9]*/gt[0-9]*/freq0/act_freq"))
        self.first(
            data,
            "clock",
            [
                *clocks,
                self.device / "gt/gt0/rps_act_freq_mhz",
                *self.device.glob("drm/card[0-9]*/gt_act_freq_mhz"),
            ],
        )
        return data

    def first(self, data, key, paths, scale=1):
        for path in paths:
            value = number(path, scale)
            if value is not None:
                data[key] = value
                self.sources[key] = path.name
                return

    def read_power(self, data, hw, key, channel, label, now):
        path = hw / f"energy{channel}_input"
        # An unlabeled node on these drivers uses the documented channel.
        energy = (
            number(path, 1e6)
            if read_text(hw / f"energy{channel}_label").lower() in ("", label)
            else None
        )
        previous = self.previous.pop(key, None)
        if energy is not None:
            self.sources[key] = path.name
            self.previous[key] = (path, now, energy)
            if previous:
                old_path, then, old = previous
                if old_path == path and 0 < now - then < 6 and energy >= old:
                    data[key] = (energy - old) / (now - then)
        if data[key] is None and read_text(hw / f"power{channel}_label").lower() in (
            "",
            label,
        ):
            self.first(
                data,
                key,
                (hw / f"power{channel}_{kind}" for kind in ("average", "input")),
                1e6,
            )

    def read_temperatures(self, data, hw, driver):
        core = []
        memory = []
        for path in sorted(hw.glob("temp*_input")):
            label = read_text(
                path.with_name(path.name.replace("_input", "_label"))
            ).lower()
            if not label:
                if driver == "xe":
                    label = {"temp2_input": "pkg", "temp3_input": "vram"}.get(
                        path.name, ""
                    )
                elif path.name == "temp1_input":
                    label = "pkg"
            if label in ("pkg", "package", "gpu"):
                core.append(path)
            elif label.startswith("vram"):
                value = number(path, 1000)
                if value is not None:
                    memory.append((value, path.name))
        self.first(data, "core", core, 1000)
        if memory:
            data["memory"], self.sources["memory"] = max(memory)


class Recording:
    def __init__(self):
        self.samples = []
        self.start = time.monotonic()

    def summary(self):
        data = self.samples
        seconds = data[-1][0] - data[0][0] if len(data) > 1 else 0
        result = {"seconds": round(seconds, 2), "samples": len(data)}
        for key in ("power", "clock", "core", "memory", "fan"):
            values = [row[key] for _, row in data if row.get(key) is not None]
            if values:
                result[key] = {
                    "mean": round(sum(values) / len(values), 2),
                    "peak": round(max(values), 2),
                }
        joules = covered = 0
        for (a, x), (b, y) in itertools.pairwise(data):
            if (
                0 < b - a < 5
                and x.get("power") is not None
                and y.get("power") is not None
            ):
                joules += (x["power"] + y["power"]) * (b - a) / 2
                covered += b - a
        result.update(
            energy_wh=round(joules / 3600, 4) if covered else None,
            measured_seconds=round(covered, 2),
        )
        return result


class LiveStats:
    """Running measurements since the last reset, with no retained sample buffer."""

    def __init__(self):
        self.measurements = {}
        self.previous = None
        self.joules = 0.0
        self.covered = 0.0

    def add(self, now, sample):
        for key in ("power", "clock", "core", "memory", "fan"):
            value = sample.get(key)
            if value is None:
                continue
            count, total, low, high = self.measurements.get(key, (0, 0, value, value))
            self.measurements[key] = (
                count + 1,
                total + value,
                min(low, value),
                max(high, value),
            )
        if self.previous is not None and sample.get("power") is not None:
            elapsed = now - self.previous
            if 0 < elapsed < 5:
                # Sensors.sample() reports interval-average power.
                self.joules += elapsed * sample["power"]
                self.covered += elapsed
        self.previous = now

    def values(self, key):
        if key not in self.measurements:
            return (None, None, None)
        count, total, low, high = self.measurements[key]
        return low, total / count, high

    @property
    def energy_wh(self):
        return self.joules / 3600 if self.covered else None


def combined_sample(samples):
    """Report combined board power only when every board contributed."""
    powers = [sample.get("power") for sample in samples]
    result = {"power": sum(powers) if powers and None not in powers else None}
    for key in ("core", "memory"):
        result[key] = max(
            (sample[key] for sample in samples if sample.get(key) is not None),
            default=None,
        )
    return result


def session_efficiency(session):
    """Count tokens per measured Wh when the recording covers the timed interval."""
    stats = session["summary"]
    count = session.get("generated_tokens")
    energy = stats.get("energy_wh")
    if (
        type(count) is int
        and count > 0
        and energy
        and energy > 0
        and stats.get("measured_seconds", 0) >= stats["seconds"] - 0.02
    ):
        return count / energy
    return None
