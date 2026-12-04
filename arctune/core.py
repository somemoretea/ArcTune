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


def discover(root=Path("/sys/class/drm")):
    devices = []
    for card in sorted(root.glob("card[0-9]*")):
        if not card.name[4:].isdigit():
            continue
        device = (card / "device").resolve()
        try:
            if (device / "vendor").read_text().strip() != "0x8086":
                continue
            code = (device / "device").read_text().strip()
            name = "Arc Pro B70" if code == "0xe223" else "Intel GPU"
            devices.append((device, name))
        except OSError:
            continue
    return devices


class Sensors:
    def __init__(self, device):
        self.device = device
        self.previous = None

    def sample(self):
        hw = next((self.device / "hwmon").glob("hwmon*"), None)
        if hw is None:
            return {}
        now = time.monotonic()
        energy = number(hw / "energy1_input", 1e6)
        power = None
        if energy is not None and self.previous:
            t, e = self.previous
            if 0 < now - t < 6 and energy >= e:
                power = (energy - e) / (now - t)
        self.previous = (now, energy) if energy is not None else None
        temps = {}
        for label in hw.glob("temp*_label"):
            try:
                val = number(
                    label.with_name(label.name.replace("_label", "_input")), 1000
                )
                if val is not None:
                    temps[label.read_text().strip()] = val
            except OSError:
                pass
        freq = self.device / "tile0/gt0/freq0"
        return {
            "power": power,
            "core": temps.get("pkg"),
            "memory": max(
                (v for k, v in temps.items() if k.startswith("vram")), default=None
            ),
            "clock": number(freq / "act_freq"),
            "fan": number(hw / "fan1_input"),
            "cap": number(hw / "power1_cap", 1e6) or None,
        }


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
