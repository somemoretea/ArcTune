"""Run with the installed package under Xvfb, without host GPU access."""

from dataclasses import replace
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, "/usr/lib/arctune")
from arctune import app as a
from arctune import updates

tmp = tempfile.TemporaryDirectory()
updates.CONFIG = Path(tmp.name) / "settings"
updates.CACHE = Path(tmp.name) / "cache"
a.DATA = Path(tmp.name) / "data"
a.atomic(updates.CONFIG, {"daily": False})
assert not a.discover(), "Use an isolated environment without GPUs"
app = a.Adw.Application(application_id="org.example.ArcTuneSmoke")
passed = []


def activate(app):
    window = a.Window(app)
    window.present()
    assert not window.cards
    a.undetected_arc_pro = lambda _: [{"model": "Arc Pro B65", "driver": None}]
    window.go("Hardware")
    assert (
        window.compatibility_report()["pci_devices_without_drm"][0]["model"]
        == "Arc Pro B65"
    )
    window.copy_compatibility()
    a.undetected_arc_pro = lambda _: []
    window.go("Updates")
    assert Path("/usr/lib/arctune/docs/recovery.md").is_file()
    assert a.guide("development").startswith("file:")
    device = Path(tmp.name) / "card"
    device.mkdir()
    window.cards.append(a.Device(device, "Arc Pro B70"))
    a.KERNEL = a.os.uname().release
    a.driver_setup.STATE = Path(tmp.name) / "state"
    a.driver_setup.PENDING = Path(tmp.name) / "pending"
    window.go("Hardware")
    window.go("Tuning")

    def widgets(parent):
        yield parent
        for child in parent:
            yield from widgets(child)

    def find(name):
        return next(
            w
            for w in widgets(window.body)
            if isinstance(w, a.Gtk.Button) and w.get_label() == name
        )

    window.update_busy = False
    window.go("Hardware")
    enable = find("Enable tuning…")
    assert enable.get_sensitive()
    enable.emit("clicked")
    dialog = next(
        w for w in a.Gtk.Window.list_toplevels() if isinstance(w, a.Adw.MessageDialog)
    )
    assert dialog.get_heading() == "Enable tuning?"
    dialog.response("cancel")
    assert not window.setup_busy
    a.driver_setup.PENDING.write_text("install")
    window.go("Hardware")
    assert find("Power off…")
    a.driver_setup.PENDING.unlink()
    (device / "tile0/gt0/arctune").mkdir(parents=True)
    a.driver_setup.STATE.mkdir()
    (a.driver_setup.STATE / "managed").touch()
    window.go("Hardware")
    assert find("Restore original driver…")
    controls = list(widgets(window.body))
    confirm = next(w for w in controls if isinstance(w, a.Gtk.CheckButton))
    start = next(
        w
        for w in controls
        if isinstance(w, a.Gtk.Button) and w.get_label() == "Save factory reference"
    )
    assert not start.get_sensitive()
    confirm.set_active(True)
    assert start.get_sensitive()
    confirm.set_active(False)
    assert not start.get_sensitive()

    a.next_step = lambda device: "verify"
    window.go("Hardware")
    assert find("Verify factory settings")
    a.next_step = lambda device: "restart"
    window.go("Hardware")
    assert find("Power off…")

    def simulate(action, report):
        assert action == "restore"
        report("Checking saved image")
        return "Simulated restore complete"

    a.driver_setup.request = simulate
    window.start_driver("restore")
    assert window.driver_working

    def exercise_measurements():
        d = window.cards[0]
        d.remote = False
        d.control = SimpleNamespace(
            current=a.Settings(0, 275, 1200, 2800),
            factory=a.Settings(0, 275, 1200, 2800),
            trial=None,
            baseline=list(range(600, 686)),
        )
        window.go("Tuning")
        window.offset.set_value(-30)
        find("Save profile").emit("clicked")
        save = next(
            w
            for w in a.Gtk.Window.list_toplevels()
            if isinstance(w, a.Adw.MessageDialog) and w.get_heading() == "Save profile"
        )
        save.get_extra_child().set_text("Daily")
        save.response("save")
        assert window.profiles["Daily"]["offset"] == -30
        assert window.profiles_path.is_file()
        window.offset.set_value(0)
        find("Load").emit("clicked")
        assert window.values().offset == -30 and d.control.current.offset == 0
        assert window.apply_button.get_sensitive()
        enrolled_hw = d.path / "hwmon/hwmon0"
        enrolled_hw.mkdir(parents=True)
        (enrolled_hw / "name").write_text("xe")
        (d.path / "driver").symlink_to("/sys/bus/pci/drivers/xe")
        burst = enrolled_hw / "power1_cap"
        burst.write_text("275000000")

        def start_trial(settings, advanced, trial):
            assert trial
            d.control.current = settings
            d.control.trial = (a.time.monotonic() + 60,)
            burst.write_text(str(settings.watts * 1_000_000))

        def finish_trial(keep):
            assert not keep
            d.control.current = replace(d.control.current, watts=275)
            d.control.trial = None
            burst.write_text("275000000")

        d.control.apply = start_trial
        d.control.finish = finish_trial
        window.power.set_value(260)
        find("Test 60 s").emit("clicked")
        assert (
            window.compatibility_report()["devices"][0]["power_limit_results"]["burst"][
                "status"
            ]
            == "trial"
        )
        find("Revert").emit("clicked")
        result = window.compatibility_report()["devices"][0]["power_limit_results"][
            "burst"
        ]
        assert result == {
            "before_w": 275,
            "requested_w": 260,
            "readback_w": 260,
            "status": "reverted",
            "mode": "arctune_trial",
            "final_w": 275,
        }
        window.go("Hardware")
        find("Copy report").emit("clicked")
        window.go("Overview")
        find("Reset stats").emit("clicked")
        assert d.stats.energy_wh is None
        window.go("Sessions")
        find("Record").emit("clicked")
        assert d.recording
        assert window.testing()
        for t, watts in ((0, 100), (1, 120), (2, 100)):
            d.recording.samples.append(
                (d.recording.start + t, {"power": watts, "clock": 2500, "core": 50})
            )
        find("Stop & save").emit("clicked")
        assert not d.recording
        find("Set token count").emit("clicked")
        token = next(
            w
            for w in a.Gtk.Window.list_toplevels()
            if isinstance(w, a.Adw.MessageDialog)
            and w.get_heading() == "Generated tokens"
        )
        token.get_extra_child().set_text("1000")
        token.response("save")
        find("1,000 tokens")
        # Existing recordings have no scope or token-count field.
        a.atomic(
            a.DATA / "live-session-1.json",
            {
                "label": "Earlier recording",
                "summary": {
                    "seconds": 2,
                    "power": {"mean": 130},
                    "energy_wh": 0.07,
                    "measured_seconds": 2,
                },
            },
        )
        window.go("Sessions")
        assert any(
            isinstance(w, a.Gtk.Label) and w.get_text() == "Compare sessions"
            for w in widgets(window.body)
        )
        window.cards.append(a.Device(device.parent / "second", "Arc Pro B70"))
        window.go("Sessions")
        window.record(combined=True)
        assert window.combined_recording and window.testing()
        window.record(combined=True)
        assert not window.combined_recording

        # A non-B70 never uses the tuning endpoint even if the node is present.
        monitor_path = device.parent / "b65"
        (monitor_path / "tile0/gt0/arctune").mkdir(parents=True)
        old_request = a.request

        def unexpected_request(*args, **kwargs):
            raise AssertionError("Monitoring-only card contacted the tuning controller")

        a.request = unexpected_request
        try:
            monitor = a.Device(monitor_path, "Arc Pro B65")
        finally:
            a.request = old_request
        assert not monitor.control
        window.cards.append(monitor)
        window.go("Hardware")
        report = window.compatibility_report()
        assert report["devices"][-1]["model"] == "Arc Pro B65"
        assert report["devices"][-1]["missing_metrics"]
        assert "power" in report["devices"][-1]["missing_metrics"]
        assert not a.native_limits(monitor_path)
        (monitor_path / "tile0/gt0/arctune").rmdir()
        (monitor_path / "vendor").write_text("0x8086")
        (monitor_path / "device").write_text("0xe222")
        (monitor_path / "driver").symlink_to("/sys/bus/pci/drivers/xe")
        hw = monitor_path / "hwmon/hwmon0"
        hw.mkdir(parents=True)
        (hw / "name").write_text("xe")
        (hw / "power1_max").write_text("195000000")
        window.index = len(window.cards) - 1
        window.go("Tuning")
        assert find("Apply lower limit")
        assert not find("Apply lower limit").get_sensitive()
        cap = next(w for w in widgets(window.body) if isinstance(w, a.Gtk.SpinButton))
        assert cap.get_adjustment().get_upper() == 195
        cap.set_value(172)
        assert find("Apply lower limit").get_sensitive()
        assert (hw / "power1_max").read_text() == "195000000"

        version = monitor_path / "xe.mei-gscfi.0/mei/mei9/fw_ver"
        version.parent.mkdir(parents=True)
        version.write_text("0:203.0.0.1589\n")
        original_run = a.subprocess.run

        def simulate_power(command, **kwargs):
            assert command[-3:] == ["sustained", "195000000", "172"]
            (hw / "power1_max").write_text("172000000")
            return SimpleNamespace(returncode=0, stdout="172", stderr="")

        a.subprocess.run = simulate_power
        try:
            find("Apply lower limit").emit("clicked")
            while window.setup_busy:
                a.GLib.MainContext.default().iteration(True)
        finally:
            a.subprocess.run = original_run
        window.go("Hardware")
        copied = []

        def clip_read(clipboard, result):
            copied.append(a.json.loads(clipboard.read_text_finish(result)))

        find("Copy report").emit("clicked")
        window.get_clipboard().read_text_async(None, clip_read)
        while not copied:
            a.GLib.MainContext.default().iteration(True)
        new_report = copied[0]["devices"][-1]
        assert new_report["firmware"]["mei_gsc_versions"] == ["0:203.0.0.1589"]
        assert new_report["board_limits_w"] == {"sustained": 172}
        assert new_report["power_limit_results"]["sustained"] == {
            "before_w": 195,
            "requested_w": 172,
            "readback_w": 172,
            "status": "applied",
            "mode": "native_xe",
        }

    def finish():
        assert (
            not window.driver_working
            and window.driver_status == "Simulated restore complete"
        )
        assert window.get_visible()
        exercise_measurements()
        passed.append(True)
        app.quit()
        return False

    a.GLib.timeout_add(1000, finish)


app.connect("activate", activate)
app.run([])
assert passed
print("Desktop setup, local profiles, recordings and session comparison passed")
