"""Local ArcTune controller."""

import argparse
import hashlib
import json
import os
import socket
import socketserver
import time
from dataclasses import asdict, replace
from pathlib import Path

from .core import Sensors, Settings, atomic, curve, discover

ROOT = Path("/var/lib/arctune")
SOCKET = "/run/arctune/control"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def request(device, action, **fields):
    with socket.socket(socket.AF_UNIX) as client:
        client.settimeout(8)
        client.connect(SOCKET)
        payload = dict(device=device, action=action, **fields)
        client.sendall(json.dumps(payload).encode() + b"\n")
        result = json.loads(client.makefile("rb").readline(32768))
        require("error" not in result, result.get("error"))
        return result


class Board:
    def __init__(self, device):
        self.device = device
        self.gt = device / "tile0/gt0"
        self.node = self.gt / "arctune"
        self.freq = self.gt / "freq0"
        self.hw = next((device / "hwmon").glob("hwmon*"))
        identity = [device.name] + [
            (device / k).read_text().strip()
            for k in (
                "vendor",
                "device",
                "subsystem_vendor",
                "subsystem_device",
                "revision",
            )
        ]
        require(
            identity[1:3] == ["0x8086", "0xe223"] and self.node.is_dir(),
            "Unsupported device",
        )
        self.path = ROOT / (
            hashlib.sha256("|".join(identity).encode()).hexdigest() + ".json"
        )
        self.state = json.loads(self.path.read_text()) if self.path.exists() else {}
        self.trial = None
        self.restore_notice = None

    def raw(self):
        rows = [
            [int(v, 0) for v in line.split()]
            for line in (self.node / "vf_raw").read_text().splitlines()
        ]
        require(
            len(rows) == 86
            and all(
                len(r) == 3 and r[0] == i and r[1] & 255 == i and r[2] == 0
                for i, r in enumerate(rows)
            ),
            "Invalid voltage readback",
        )
        return curve([r[1] >> 8 for r in rows], 0)

    def limits(self):
        cap = int((self.hw / "power1_cap").read_text())
        require(cap % 1000000 == 0, "Fractional power limit")
        return Settings(
            int((self.node / "offset_mv").read_text()),
            cap // 1000000,
            int((self.freq / "min_freq").read_text()),
            int((self.freq / "max_freq").read_text()),
        )

    def save(self):
        atomic(self.path, self.state)

    def enroll(self):
        require(not self.state, "Already enrolled")
        factory = self.limits()
        require(
            factory.offset == 0 and 100 <= factory.watts <= 275,
            "Confirm factory power and voltage first",
        )
        factory.validate(factory)
        baseline = self.raw()
        require(self.raw() == baseline, "Unstable factory readings")
        self.state = {
            "factory": asdict(factory),
            "baseline": baseline,
            "saved": asdict(factory),
            "blocked": False,
        }
        self.save()
        self.prepare()

    def prepare(self):
        require(self.state, "Enrollment required")
        require(not self.state["blocked"], "Recovery required")
        session = (self.node / "session_test").read_text()
        require("faulted=0" in session, "Driver fault")
        stock = self.state["baseline"]
        if "enrolled=0" in session:
            require(self.raw() == stock, "Factory baseline mismatch")
            (self.node / "enroll").write_text(" ".join(map(str, stock)))
        elif self.raw() == stock and "attempted=1" in session:
            (self.node / "resume_rearm").write_text("1")
        self.verify()

    def verify(self):
        session = (self.node / "session_test").read_text().split()
        require(
            "enrolled=1" in session and "faulted=0" in session,
            "Check enrollment and driver health",
        )
        current = self.limits()
        require(
            self.raw() == curve(self.state["baseline"], current.offset),
            "Voltage mismatch",
        )
        flags = Settings(**self.state["saved"])
        return replace(current, boot=flags.boot, wake=flags.wake)

    def idle(self):
        sensor = Sensors(self.device)
        sensor.sample()
        time.sleep(0.65)
        watts = sensor.sample().get("power")
        require(watts is not None and watts < 90, "Wait for idle power")

    def transition(self, target, recovery=False):
        before = self.verify()
        if not recovery:
            self.idle()
        require(
            target.high <= int((self.freq / "rp0_freq").read_text()),
            "Clock ceiling exceeded",
        )
        self.state["blocked"] = True
        self.save()
        cap = self.hw / "power1_cap"
        if before.watts == 0 or target.watts < before.watts:
            cap.write_text(str(target.watts * 1000000))
            require(self.limits().watts == target.watts, "Power limit rejected")
        if target.offset != before.offset:
            if target.offset and "ready=0" in (self.node / "session_test").read_text():
                (self.node / "session_test").write_text("1")
            (self.node / "offset_mv").write_text(str(target.offset))
            require(self.verify().offset == target.offset, "Voltage rejected")
        if target.high > before.high:
            (self.freq / "max_freq").write_text(str(target.high))
        if target.low != before.low:
            (self.freq / "min_freq").write_text(str(target.low))
        if target.high < before.high:
            (self.freq / "max_freq").write_text(str(target.high))
        if 0 < before.watts < target.watts:
            cap.write_text(str(target.watts * 1000000))
        require(
            replace(self.verify(), boot=target.boot, wake=target.wake) == target,
            "Readback failed",
        )

    def commit(self, target):
        self.state.update(saved=asdict(target), blocked=False)
        self.save()
        self.trial = None

    def finish(self, keep):
        require(self.trial, "No active trial")
        deadline, previous, target = self.trial
        self.trial = None
        if keep and time.monotonic() < deadline:
            require(
                replace(self.verify(), boot=target.boot, wake=target.wake) == target,
                "Trial readback failed",
            )
            self.commit(target)
        else:
            self.transition(previous, recovery=True)
            self.state["blocked"] = False
            self.save()

    def tick(self):
        if self.trial and time.monotonic() >= self.trial[0]:
            self.finish(False)

    def restore(self, event):
        if self.trial:
            # Sleep can reset the voltage table. Never confirm an interrupted trial.
            self.trial = None
            self.state["blocked"] = True
            self.save()
            raise ValueError("Trial interrupted by sleep. Recovery required")
        self.prepare()
        saved = Settings(**self.state["saved"])
        if getattr(saved, event):
            saved.validate(Settings(**self.state["factory"]), True)
            self.transition(saved)
            self.commit(saved)

    def disable_restore(self):
        # Offline recovery. Clear auto-restore only. A cold boot is required
        # to discard an unknown hardware state before fresh enrollment.
        require(self.state, "Enrollment required")
        self.state["saved"].update(boot=False, wake=False)
        self.state["blocked"] = True
        self.save()

    def report_restore(self, title, detail):
        self.restore_notice = {
            "id": f"arctune-restore-{time.time_ns()}",
            "title": title,
            "detail": detail,
        }

    def dispatch(self, action, data):
        if action == "restore_status":
            return {"notice": self.restore_notice}
        self.tick()
        require(self.state, "Enrollment required")
        require(not self.state["blocked"] or self.trial, "Recovery required")
        if action in ("apply", "trial"):
            require(not self.trial, "Trial running")
            target = Settings(**data["settings"])
            target.validate(
                Settings(**self.state["factory"]), data.get("advanced") is True
            )
            previous = self.verify()
            if action == "trial":
                previous.validate(Settings(**self.state["factory"]), True)
            self.transition(target)
            if action == "trial":
                self.trial = (time.monotonic() + 60, previous, target)
            else:
                self.commit(target)
                self.restore_notice = None
        elif action in ("keep", "revert"):
            self.finish(action == "keep")
        elif action != "status":
            raise ValueError("Unknown action")
        current = self.verify()
        if self.trial:
            current = replace(current, boot=self.trial[2].boot, wake=self.trial[2].wake)
        return {
            "current": asdict(current),
            "factory": self.state["factory"],
            "baseline": self.state["baseline"],
            "deadline": self.trial[0] if self.trial else None,
        }


class Handler(socketserver.StreamRequestHandler):
    def handle(self):
        self.connection.settimeout(1)
        try:
            data = json.loads(self.rfile.readline(4096))
            board = self.server.boards[data["device"]]
            result = board.dispatch(data["action"], data)
        except (OSError, ValueError, TypeError, KeyError, IndexError) as exc:
            result = {"error": str(exc)}
        self.wfile.write(json.dumps(result).encode() + b"\n")


class Server(socketserver.UnixStreamServer):
    def service_actions(self):
        for board in self.boards.values():
            try:
                board.tick()
            except (OSError, ValueError, TypeError, KeyError, IndexError) as exc:
                print("Trial recovery failed:", exc, flush=True)
        if Path("/run/arctune/wake").exists():
            Path("/run/arctune/wake").unlink()
            self.restore("wake")

    def restore(self, event):
        for board in self.boards.values():
            if board.state:
                attempted = board.state["saved"].get(event) or (event == "wake" and board.trial)
                try:
                    board.restore(event)
                    if attempted:
                        board.restore_notice = None
                except (OSError, ValueError, TypeError, KeyError, IndexError) as exc:
                    if attempted:
                        title = "Startup restore failed" if event == "boot" else "Wake restore failed"
                        board.report_restore(title, str(exc))
                    print("Restore failed:", exc, flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--enroll-confirmed-factory", metavar="DEVICE")
    parser.add_argument("--disable-restore", metavar="DEVICE")
    parser.add_argument("--recover-confirmed-factory", metavar="DEVICE")
    args = parser.parse_args()
    require(os.geteuid() == 0, "Administrator required")
    # Device nodes can appear after the service starts during boot.
    expected = {p.stem for p in ROOT.glob("*.json")}
    deadline = time.monotonic() + 45
    while expected and time.monotonic() < deadline:
        ready = {Board(p).path.stem for p, _ in discover()
                 if (p / "tile0/gt0/arctune").is_dir() and list((p / "hwmon").glob("hwmon*"))}
        if expected <= ready:
            break
        time.sleep(1)
    boards = {
        p.name: Board(p) for p, _ in discover() if (p / "tile0/gt0/arctune").is_dir()
    }
    missing = expected - {board.path.stem for board in boards.values()}
    if missing:
        print(f"Missing {len(missing)} enrolled device(s)", flush=True)
    if args.recover_confirmed_factory:
        from .setup import recover
        require(not Path(SOCKET).exists(),
                "Stop the controller before recovery")
        recover(boards[args.recover_confirmed_factory])
        print("Factory settings verified. Automatic restoration is off.")
        return
    if args.disable_restore:
        boards[args.disable_restore].disable_restore()
        return
    if args.enroll_confirmed_factory:
        boards[args.enroll_confirmed_factory].enroll()
        return
    import signal

    # An unclean stop with automatic restoration armed suppresses the next
    # automatic write. This also covers a crash after a successful readback.
    marker = ROOT / "armed"
    if marker.exists():
        for board in boards.values():
            if board.state and (
                board.state["saved"]["boot"] or board.state["saved"]["wake"]
            ):
                board.disable_restore()
                board.report_restore("Automatic restore paused", "ArcTune detected an unclean shutdown. See Recovery in Hardware.")
    atomic(marker, True)

    def stop(*_):
        raise SystemExit

    signal.signal(signal.SIGTERM, stop)
    Path(SOCKET).unlink(missing_ok=True)
    with Server(SOCKET, Handler) as server:
        import grp

        os.chown(SOCKET, 0, grp.getgrnam("arctune")[2])
        os.chmod(SOCKET, 0o660)
        server.boards = boards
        server.restore("boot")
        try:
            server.serve_forever(0.25)
        except SystemExit:
            for board in boards.values():
                if board.trial:
                    board.finish(False)
            marker.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
