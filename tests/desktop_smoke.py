"""Run with the installed package under Xvfb, without host GPU access."""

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
