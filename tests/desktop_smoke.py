"""Run with the installed package under Xvfb, without host GPU access."""

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, "/usr/lib/arctune")
from arctune import app as a
from arctune import updates

tmp = tempfile.TemporaryDirectory()
updates.CONFIG = Path(tmp.name) / "settings"
updates.CACHE = Path(tmp.name) / "cache"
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

    def finish():
        assert (
            not window.driver_working
            and window.driver_status == "Simulated restore complete"
        )
        assert window.get_visible()
        passed.append(True)
        app.quit()
        return False

    a.GLib.timeout_add(1000, finish)


app.connect("activate", activate)
app.run([])
assert passed
print("No-GPU launch, Updates, monitoring and setup controls passed")
