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
    window.go("Hardware")
    window.go("Tuning")
    (device / "tile0/gt0/arctune").mkdir(parents=True)
    a.KERNEL = a.os.uname().release
    window.go("Hardware")

    def widgets(parent):
        yield parent
        for child in parent:
            yield from widgets(child)

    controls = list(widgets(window.body))
    confirm = next(w for w in controls if isinstance(w, a.Gtk.CheckButton))
    start = next(
        w
        for w in controls
        if isinstance(w, a.Gtk.Button) and w.get_label() == "Set up tuning"
    )
    assert not start.get_sensitive()
    confirm.set_active(True)
    assert start.get_sensitive()
    confirm.set_active(False)
    assert not start.get_sensitive()

    def finish():
        assert window.get_visible()
        passed.append(True)
        app.quit()
        return False

    a.GLib.timeout_add(1000, finish)


app.connect("activate", activate)
app.run([])
assert passed
print("No-GPU launch, Updates, monitoring and setup controls passed")
