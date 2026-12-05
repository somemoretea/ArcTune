"""ArcTune desktop."""

import argparse
import subprocess
import threading
import json
import math
import os
import platform
import shutil
import time
from collections import deque
from dataclasses import asdict
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk

from . import VERSION, updates, driver as driver_setup
from .core import (
    SENSOR_NAMES,
    LiveStats,
    Recording,
    Sensors,
    Settings,
    atomic,
    combined_sample,
    curve,
    discover,
    device_identity,
    undetected_arc_pro,
    session_efficiency,
)
from .firmware import mei_versions, query_xpu
from .power import WATT, board_limits, native_limits
from .service import request
from .setup import KERNEL, next_step

ASSETS = Path(__file__).resolve().parents[1] / "assets"
DATA = Path(os.getenv("XDG_DATA_HOME", Path.home() / ".local/share")) / "arctune"
VERT = Gtk.Orientation.VERTICAL
CSS = b"""
.rail {background:alpha(@window_fg_color,.038);border-right:1px solid alpha(@window_fg_color,.09);}
.panel {background:@card_bg_color;border:1px solid alpha(@window_fg_color,.09);border-radius:16px;padding:18px;}
.big {font-size:26px;font-weight:750;font-feature-settings:"tnum";}
.brand {font-size:20px;font-weight:800;letter-spacing:-.5px;}
.heading2 {font-size:17px;font-weight:700;}
.muted {opacity:.72;}
.tag {background:alpha(#28b998,.14);border-radius:16px;padding:5px 12px;font-weight:600;}

.nav {padding:10px 14px;border-radius:10px;}
.nav:checked {background:alpha(#35b89d,.19);}
.primary {background:#83ebc9;color:#102c28;font-weight:750;padding:9px 23px;}
.primary:disabled {opacity:.42;}
scale highlight {background:#32b89b;}
"""


def guide(page):
    local = ASSETS.parent / "docs" / (page + ".md")
    if local.is_file():
        return local.as_uri()
    return f"https://github.com/{updates.REPO}/blob/main/docs/{page}.md"


def box(vertical=False, gap=10, style=None):
    widget = Gtk.Box(
        orientation=VERT if vertical else Gtk.Orientation.HORIZONTAL, spacing=gap
    )
    if style:
        widget.add_css_class(style)
    return widget


def pad(widget, n):
    for edge in ("top", "bottom", "start", "end"):
        getattr(widget, "set_margin_" + edge)(n)
    return widget


def label(text, style=None, grow=False):
    w = Gtk.Label(label=text, xalign=0, hexpand=grow)
    if style:
        w.add_css_class(style)
    return w


def button(text, tip, callback, style=None):
    b = Gtk.Button(label=text, tooltip_text=tip)
    if style:
        b.add_css_class(style)
    b.connect("clicked", lambda *_: callback())
    return b


def clear(w):
    while w.get_first_child():
        w.remove(w.get_first_child())


def row(*items):
    w = box()
    for item in items:
        w.append(item)
    return w


def fmt(v, unit=""):
    return "—" if v is None else f"{v:,.0f}{unit}".replace("-", "−")


def precise(value, unit=""):
    return "—" if value is None else f"{value:,.2f}{unit}"


def graph(lines, height=134):
    area = Gtk.DrawingArea(content_height=height, hexpand=True)

    def draw(_, cr, width, h):
        sets = lines()
        values = [v for seq, _ in sets for v in seq if v is not None]
        if not values:
            return
        lo, hi = min(values), max(values)
        span = max(hi - lo, 10)
        cr.set_line_width(1)
        for i in range(5):
            y = 8 + (h - 16) * i / 4
            cr.set_source_rgba(0.5, 0.56, 0.63, 0.18)
            cr.move_to(0, y)
            cr.line_to(width, y)
            cr.stroke()
            cr.set_source_rgba(0.5, 0.56, 0.63, 1)
            cr.move_to(1, y + 4)
            cr.show_text(f"{lo + span * (1 - i / 4):.0f}")
        for seq, color in sets:
            cr.set_source_rgb(*color)
            cr.set_line_width(2.4)
            for i, v in enumerate(seq):
                if v is None:
                    cr.stroke()
                    continue
                x = 48 + (width - 53) * i / max(len(seq) - 1, 1)
                y = h - 8 - (v - lo) * (h - 16) / span
                if cr.has_current_point():
                    cr.line_to(x, y)
                else:
                    cr.move_to(x, y)
            cr.stroke()

    area.set_draw_func(draw)
    return area


class Remote:
    def __init__(self, device):
        self.device = device
        self.refresh()

    def call(self, action, **fields):
        data = request(self.device, action, **fields)
        self.current = Settings(**data["current"])
        self.factory = Settings(**data["factory"])
        self.baseline = data["baseline"]
        self.trial = (data["deadline"],) if data["deadline"] else None

    def refresh(self):
        self.call("status")

    def apply(self, settings, advanced, trial=False):
        self.call(
            "trial" if trial else "apply", settings=asdict(settings), advanced=advanced
        )

    def finish(self, keep):
        self.call("keep" if keep else "revert")


HARDWARE_REPORT = f"https://github.com/{updates.REPO}/issues/new?template=hardware.md"


class Device:
    def __init__(self, path, name):
        self.name = name
        self.path = path
        self.history = deque(maxlen=120)
        self.recording = None
        self.stats = LiveStats()
        self.restore_notice = None
        self.power_results = {}
        self.draft = None
        self.advanced = False
        self.error = ""
        self.control = None
        self.sensors = Sensors(path)
        self.remote = True
        if self.remote:
            self.refresh()
        sample = self.sensors.sample()
        self.history.append(sample)
        self.stats.add(time.monotonic(), sample)

    def refresh(self):
        try:
            if (
                self.name != "Arc Pro B70"
                or not (self.path / "tile0/gt0/arctune").exists()
            ):
                self.control = None
                self.error = ""
                return
            self.control = Remote(self.path.name)
            self.error = ""
        except (OSError, ValueError, KeyError, TypeError) as exc:
            self.control = None
            self.error = str(exc)
        try:
            self.restore_notice = request(self.path.name, "restore_status").get(
                "notice"
            )
        except (OSError, ValueError, KeyError, TypeError):
            self.restore_notice = None


class Window(Adw.ApplicationWindow):
    def __init__(self, app):
        super().__init__(
            application=app, title="ArcTune", default_width=1100, default_height=820
        )
        self.update_busy = False
        self.report_busy = False
        self.update_status = "Checking for updates…"
        self.candidate = None
        self.syncing = False
        self.index = 0
        self.page = "Overview"
        self.metric = "power"
        self.setup_busy = False
        self.setup_messages = {}
        self.driver_status = ""
        self.driver_working = False
        self.tick_count = 0
        self.combined_stats = LiveStats()
        self.combined_recording = None
        self.comparison = (None, None)
        self.seen_notices = set()
        self.profiles_path = DATA / "profiles.json"
        self.profiles = (
            json.loads(self.profiles_path.read_text())
            if self.profiles_path.exists()
            else {}
        )
        self.cards = [Device(p, n) for p, n in discover()]
        root = box(True, 0)
        bar = Adw.HeaderBar()
        bar.set_title_widget(Gtk.Box())
        root.append(bar)
        shell = box(False, 0)
        root.append(shell)
        rail = box(True, 0, "rail")
        shell.append(rail)
        side = pad(box(True, 12), 18)
        rail.append(side)
        logo = Gtk.Image.new_from_file(str(ASSETS / "arctune.svg"))
        logo.set_pixel_size(38)
        side.append(row(logo, label("ArcTune", "brand")))
        side.append(Gtk.Separator())
        self.selector = Gtk.DropDown.new_from_strings(
            [f"GPU {i + 1}   {d.name}" for i, d in enumerate(self.cards)]
        )
        self.selector.connect("notify::selected", self.switch)
        side.append(self.selector)
        self.nav = {}
        for title, icon in [
            ("Overview", "view-grid-symbolic"),
            ("Tuning", "preferences-system-symbolic"),
            ("Profiles", "folder-symbolic"),
            ("Sessions", "media-record-symbolic"),
            ("Hardware", "computer-symbolic"),
        ]:
            b = Gtk.ToggleButton()
            b.set_child(row(Gtk.Image.new_from_icon_name(icon), label(title)))
            b.add_css_class("flat")
            b.add_css_class("nav")
            if self.nav:
                b.set_group(self.nav["Overview"])
            b.connect("clicked", lambda _, t=title: self.go(t))
            self.nav[title] = b
            side.append(b)
        spacer = box()
        spacer.set_vexpand(True)
        side.append(spacer)
        side.set_vexpand(True)
        self.version_button = button(
            "Updates   ·   " + VERSION,
            "Version and updates",
            lambda: self.go("Updates"),
            "flat",
        )
        side.append(self.version_button)
        self.scroll = Gtk.ScrolledWindow(
            hexpand=True, vexpand=True, hscrollbar_policy=Gtk.PolicyType.AUTOMATIC
        )
        self.body = pad(box(True, 16), 26)
        self.scroll.set_child(self.body)
        shell.append(self.scroll)
        self.toasts = Adw.ToastOverlay(child=root)
        self.set_content(self.toasts)
        self.installed_update = False
        resume = driver_setup.PENDING.exists() or (
            (driver_setup.STATE / "managed").is_file()
            and any(
                d.name == "Arc Pro B70"
                and not d.control
                and next_step(d.path.name) != "configured"
                for d in self.cards
            )
        )
        self.go("Hardware" if resume else "Overview")
        self.timer = GLib.timeout_add_seconds(1, self.tick)
        self.connect("close-request", self.close_window)
        self.check_updates("local")
        self.update_timer = GLib.timeout_add_seconds(300, self.poll_releases)
        self.notify_restore_failures()

    def close_window(self, *_):
        if self.setup_busy:
            self.message("Wait for setup to finish before closing ArcTune.")
            return True
        if self.combined_recording or any(d.recording for d in self.cards):
            self.go("Sessions")
            self.message("Stop and save the active recordings before closing ArcTune.")
            return True
        GLib.source_remove(self.timer)
        GLib.source_remove(self.update_timer)
        return False

    @property
    def card(self):
        return self.cards[self.index]

    def switch(self, *_):
        self.index = self.selector.get_selected()
        self.render()

    def go(self, page):
        self.page = page
        for title, item in self.nav.items():
            item.set_active(title == page)
        self.render()

    def panel(self, title=None):
        p = box(True, 12, "panel")
        if title:
            p.append(label(title, "heading2"))
        self.body.append(p)
        return p

    def render(self):
        clear(self.body)
        self.updates = []
        self.body.append(label(self.page, "big", True))
        self.scroll.get_vadjustment().set_value(0)
        self.notice = label("", "error")
        self.notice.set_wrap(True)
        self.notice.set_visible(False)
        self.body.append(self.notice)
        if self.page == "Updates":
            self.updates_page()
            self.update()
            return
        if not self.cards and self.page not in ("Hardware", "Profiles", "Sessions"):
            self.body.append(label("No Intel GPUs detected"))
            return
        getattr(
            self, "profile_page" if self.page == "Profiles" else self.page.lower()
        )()
        self.update()

    def message(self, text):
        self.notice.set_text(text)
        self.notice.set_visible(bool(text))

    def toast(self, text):
        self.toasts.add_toast(Adw.Toast(title=text))

    def notify_restore_failures(self):
        for index, d in enumerate(self.cards, 1):
            notice = d.restore_notice
            if notice and notice["id"] not in self.seen_notices:
                self.seen_notices.add(notice["id"])
                title = f"GPU {index} · {notice['title']}"
                self.toast(title)
                notification = Gio.Notification.new(title)
                notification.set_body(notice["detail"])
                self.get_application().send_notification(notice["id"], notification)

    def update(self):
        for fn in self.updates:
            fn()

    def tick(self):
        self.tick_count += 1
        redraw = False
        now = time.monotonic()
        for d in self.cards:
            previous_notice = d.restore_notice
            old = (d.control.current, bool(d.control.trial)) if d.control else None
            if d.remote and (
                self.tick_count % (30 if d.control else 5) == 0
                or (d.control and d.control.trial)
            ):
                d.refresh()
            new = (d.control.current, bool(d.control.trial)) if d.control else None
            if old != new:
                if old and old[1] and new and not new[1]:
                    result = d.power_results.get("burst")
                    if result and result["status"] == "trial":
                        result.update(status="trial_ended", final_w=new[0].watts)
                d.draft = None
                redraw = True
            if d.restore_notice != previous_notice:
                redraw = True
            data = d.sensors.sample()
            d.history.append(data)
            d.stats.add(now, data)
            if d.recording:
                d.recording.samples.append((now, data))
        combined = combined_sample([d.history[-1] for d in self.cards])
        self.combined_stats.add(now, combined)
        if self.combined_recording:
            self.combined_recording.samples.append((now, combined))
        self.notify_restore_failures()
        if redraw:
            self.render()
        else:
            self.update()
        return True

    def overview(self):
        total = label("", "big")
        energy = label("", "muted")
        self.body.append(
            row(
                label("Combined board power", "muted", True),
                total,
                energy,
                button(
                    "Reset stats",
                    "Reset live readings and energy for all GPUs",
                    self.reset_stats,
                ),
            )
        )

        def combined():
            powers = [d.history[-1].get("power") for d in self.cards]
            total.set_text(fmt(sum(powers) if None not in powers else None, " W"))
            energy.set_text(precise(self.combined_stats.energy_wh, " Wh"))

        self.updates.append(combined)
        for i, d in enumerate(self.cards):
            p = self.panel()
            status = "Verified" if d.control else "Monitoring"
            p.append(
                row(
                    label(f"{d.name}   ·   GPU {i + 1}", "heading2", True),
                    label(status, "tag"),
                )
            )
            metrics = box()
            metrics.set_homogeneous(True)
            for title, key, unit in [
                ("Power", "power", " W"),
                ("Core", "core", " °C"),
                ("Clock", "clock", " MHz"),
                ("Memory", "memory", " °C"),
                ("Fan", "fan", " RPM"),
            ]:
                col = box(True, 4)
                col.append(label(title, "muted"))
                value = label("", "heading2")
                col.append(value)
                metrics.append(col)
                self.updates.append(
                    lambda v=value, k=key, u=unit, c=d: v.set_text(
                        fmt(c.history[-1].get(k), u)
                    )
                )
            p.append(metrics)
            package = label("", "muted")
            p.append(package)

            def package_readout(c=d, control=package):
                latest = c.history[-1]
                visible = (
                    latest.get("power") is None
                    and latest.get("package_power") is not None
                )
                control.set_visible(visible)
                if visible:
                    control.set_text(
                        "Package power  " + fmt(latest["package_power"], " W")
                    )

            self.updates.append(package_readout)
            stats = Gtk.Expander(label="Statistics")
            grid = box(True, 8)
            stats.set_child(grid)
            grid.append(label("Minimum / average / maximum", "muted"))
            for name, key, unit in [
                ("Power", "power", " W"),
                ("GPU", "core", " °C"),
                ("Memory", "memory", " °C"),
                ("Clock", "clock", " MHz"),
                ("Fan", "fan", " RPM"),
            ]:
                values = label("")
                grid.append(row(label(name, grow=True), values))
                self.updates.append(
                    lambda v=values, c=d, k=key, u=unit: v.set_text(
                        " / ".join(fmt(x, u) for x in c.stats.values(k))
                    )
                )
            board_energy = label("")
            grid.append(row(label("Board energy", grow=True), board_energy))
            self.updates.append(
                lambda w=board_energy, c=d: w.set_text(
                    precise(c.stats.energy_wh, " Wh")
                )
            )
            p.append(stats)
            detail = label("", "muted", True)

            def refresh(c=d, w=detail):
                offset = fmt(c.control.current.offset, " mV") if c.control else "—"
                w.set_text(
                    "Offset  "
                    + offset
                    + "     Limit  "
                    + fmt(c.history[-1].get("cap"), " W")
                )

            self.updates.append(refresh)

            def select(index=i):
                self.selector.set_selected(index)
                self.go("Tuning")

            p.append(
                row(
                    detail,
                    button(
                        "Tune" if d.control else "Inspect", "Open this card", select
                    ),
                )
            )
        p = self.panel()
        fields = {
            "Board power (W)": "power",
            "Package power (W)": "package_power",
            "Clock (MHz)": "clock",
            "Core (°C)": "core",
            "Memory (°C)": "memory",
            "Fan (RPM)": "fan",
        }
        picker = Gtk.DropDown.new_from_strings(list(fields))
        picker.set_selected(list(fields.values()).index(self.metric))

        def change(*_):
            self.metric = list(fields.values())[picker.get_selected()]

        picker.connect("notify::selected", change)
        p.append(row(label("History", "heading2", True), picker))
        chart = graph(
            lambda: [
                ([s.get(self.metric) for s in d.history], color(i))
                for i, d in enumerate(self.cards)
            ]
        )
        p.append(chart)
        self.updates.append(chart.queue_draw)
        legend = box()
        for i in range(len(self.cards)):
            text = label("")
            text.set_markup(
                '<span foreground="#'
                + "".join(f"{int(v * 255):02x}" for v in color(i))
                + f'">●</span>  GPU {i + 1}'
            )
            legend.append(text)
        p.append(legend)

    def reset_stats(self):
        for d in self.cards:
            d.stats = LiveStats()
        self.combined_stats = LiveStats()
        self.update()
        self.toast("Statistics reset")

    def tuning(self):
        d = self.card
        c = d.control
        if not c:
            p = self.panel("Monitoring only")
            self.setup_panel(p, d)
            self.native_power_panel(d)
            if (
                not (d.path / "tile0/gt0/arctune").is_dir()
                or driver_setup.PENDING.exists()
            ):
                self.driver_panel()
            return
        actual = c.current
        draft = d.draft or actual
        p = self.panel()
        p.append(
            row(
                label("Applied", "heading2", True),
                label(
                    fmt(actual.offset, " mV") + "   /   " + fmt(actual.watts, " W"),
                    "tag",
                ),
            )
        )
        if c.trial:
            countdown = label("", "big")
            p.append(countdown)
            self.updates.append(
                lambda: countdown.set_text(
                    f"{max(0, math.ceil(d.control.trial[0] - time.monotonic()))} s remaining"
                    if d.control and d.control.trial
                    else ""
                )
            )
            p.append(
                row(
                    button(
                        "Revert",
                        "Restore the preceding settings",
                        lambda: self.finish(False),
                    ),
                    button(
                        "Keep",
                        "Confirm this trial and save its restore options",
                        lambda: self.finish(True),
                        "primary",
                    ),
                )
            )
            return
        self.profile_controls(p)
        self.syncing = True
        self.advanced = Gtk.Switch(
            active=d.advanced or draft.offset < -50, valign=Gtk.Align.CENTER
        )
        self.advanced.set_tooltip_text(
            "Extend the range to −100 mV. Deep undervolts can crash the system."
        )
        p.append(row(label("Advanced range", "muted", True), self.advanced))
        self.offset = self.slider(
            p,
            "Voltage offset",
            "mV",
            -100 if self.advanced.get_active() else -50,
            0,
            draft.offset,
            "Changes each voltage point relative to the factory curve. The factory floor is preserved.",
        )
        self.power = self.slider(
            p,
            "Burst power limit",
            "W",
            100,
            c.factory.watts,
            draft.watts,
            "Board burst limit (PL2). The upper bound comes from this card’s saved factory settings.",
        )
        self.low = Gtk.SpinButton.new_with_range(400, c.factory.high, 1)
        self.low.set_value(draft.low)
        self.high = Gtk.SpinButton.new_with_range(400, c.factory.high, 1)
        self.high.set_value(draft.high)
        expand = Gtk.Expander(label="Clock limits")
        expand.set_child(
            row(
                label("Min MHz", grow=True),
                self.low,
                label("Max MHz", grow=True),
                self.high,
            )
        )
        p.append(expand)
        self.boot = Gtk.CheckButton(label="Apply at startup", active=draft.boot)
        self.wake = Gtk.CheckButton(label="Restore after sleep", active=draft.wake)
        self.boot.set_tooltip_text(
            "Save this choice with Apply or Keep. Starts even when the window is closed."
        )
        self.wake.set_tooltip_text(
            "Restore the confirmed settings after waking when supported."
        )
        p.append(row(self.boot, self.wake))
        self.pending = label("", "muted", True)
        self.test = button(
            "Test 60 s",
            "Automatically revert unless you choose Keep",
            lambda: self.apply(True),
        )
        self.apply_button = button(
            "Apply",
            "Apply settings and save the selected restore options",
            lambda: self.apply(False),
            "primary",
        )
        p.append(
            row(
                self.pending,
                button("Discard", "Reset the edits", lambda: self.stage(actual)),
                self.test,
                self.apply_button,
            )
        )
        p = self.panel("Voltage curve")
        legend = box()
        for title, shade in [
            ("Factory", "#8792a2"),
            ("Applied", "#15af85"),
            ("Pending", "#408de8"),
        ]:
            item = label("")
            item.set_markup(f'<span foreground="{shade}">●</span>  {title}')
            legend.append(item)
        legend.append(label("mV", "muted"))
        p.append(legend)
        self.chart = graph(
            lambda: (
                [
                    (c.baseline, (0.52, 0.55, 0.61)),
                    (curve(c.baseline, actual.offset), color(0)),
                ]
                + (
                    [(curve(c.baseline, self.values().offset), color(1))]
                    if self.values().offset != actual.offset
                    else []
                )
            )
        )
        self.chart.set_tooltip_text(
            "Millivolts across the voltage points. The pending curve includes the per-card floor."
        )
        p.append(self.chart)
        p.append(
            row(
                button(
                    "Stock voltage",
                    "Stage zero offset and retain other settings",
                    lambda: self.offset.set_value(0),
                ),
                button(
                    "Factory settings",
                    "Stage the original limits and disable automatic restore",
                    lambda: self.stage(c.factory),
                ),
            )
        )
        for spin in (self.offset, self.power, self.low, self.high):
            spin.connect("value-changed", self.edit)
        for toggle in (self.boot, self.wake):
            toggle.connect("toggled", self.edit)
        self.advanced.connect("notify::active", self.range_changed)
        self.syncing = False
        self.edit()

    def native_power_panel(self, device):
        limits = native_limits(device.path)
        if not limits or driver_setup.PENDING.exists():
            return
        panel = self.panel("Board power limits")
        for limit in limits:
            title = (
                "Sustained limit (PL1)"
                if limit.kind == "sustained"
                else "Burst limit (PL2)"
            )
            current = limit.current / WATT
            control = self.slider(
                panel,
                f"{title} · {current:g} W applied",
                "W",
                math.ceil(limit.minimum / WATT),
                math.floor(current),
                math.floor(current),
                "Lower this limit until the driver resets it. The driver may round the result.",
            )
            apply = button(
                "Apply lower limit",
                "Set the selected board limit with administrator approval",
                lambda entry=control, saved=limit: self.apply_native_limit(
                    device, saved, entry.get_value_as_int()
                ),
                "primary",
            )
            apply.set_sensitive(False)

            def sensitivity(_, entry=control, saved=limit, action=apply):
                action.set_sensitive(
                    entry.get_value_as_int() * WATT < saved.current
                    and not self.setup_busy
                    and not self.testing()
                    and not self.update_busy
                )

            control.connect("value-changed", sensitivity)
            self.updates.append(
                lambda entry=control, refresh=sensitivity: refresh(entry)
            )
            panel.append(row(apply))

    def apply_native_limit(self, device, limit, watts):
        if (
            self.setup_busy
            or self.testing()
            or self.update_busy
            or self.installed_update
            or driver_setup.PENDING.exists()
        ):
            return
        self.setup_busy = True
        self.message("Waiting for administrator approval…")

        def done(message, status):
            self.setup_busy = False
            readback = board_limits(device.path).get(limit.kind)
            device.power_results[limit.kind] = {
                "before_w": limit.current / WATT,
                "requested_w": watts,
                "readback_w": readback,
                "status": status,
                "mode": "native_xe",
            }
            self.render()
            if status == "applied":
                self.toast(f"Board limit applied · {message} W")
            else:
                self.message(message)
            return False

        def worker():
            try:
                result = subprocess.run(
                    [
                        "/usr/bin/pkexec",
                        "/usr/bin/python3",
                        "-IB",
                        "/usr/lib/arctune/arctune/power.py",
                        device.path.name,
                        limit.kind,
                        str(limit.current),
                        str(watts),
                    ],
                    capture_output=True,
                    text=True,
                )
                if result.returncode in (126, 127):
                    GLib.idle_add(
                        done,
                        "Power change cancelled or administrator approval unavailable.",
                        "authorization_unavailable",
                    )
                elif result.returncode == 0:
                    GLib.idle_add(done, result.stdout.strip(), "applied")
                else:
                    GLib.idle_add(
                        done, result.stderr.strip() or "Power change failed.", "failed"
                    )
            except OSError as exc:
                GLib.idle_add(done, str(exc), "failed")

        threading.Thread(target=worker, daemon=True).start()

    def slider(self, p, title, unit, low, high, value, tip):
        adj = Gtk.Adjustment(
            value=value, lower=low, upper=high, step_increment=1, page_increment=5
        )
        spin = Gtk.SpinButton(
            adjustment=adj, numeric=True, snap_to_ticks=True, width_chars=5
        )
        scale = Gtk.Scale(
            orientation=Gtk.Orientation.HORIZONTAL,
            adjustment=adj,
            draw_value=False,
            hexpand=True,
        )
        scale.set_round_digits(0)
        for w in (scale, spin):
            w.set_tooltip_text(tip)
        p.append(row(label(title, grow=True), spin, label(unit, "muted")))
        p.append(scale)
        return spin

    def values(self):
        return Settings(
            *(
                w.get_value_as_int()
                for w in (self.offset, self.power, self.low, self.high)
            ),
            self.boot.get_active(),
            self.wake.get_active(),
        )

    def range_changed(self, *_):
        self.card.advanced = self.advanced.get_active()
        self.offset.get_adjustment().set_lower(-100 if self.card.advanced else -50)
        self.edit()

    def edit(self, *_):
        if self.syncing:
            return
        d = self.card
        value = self.values()
        d.draft = value
        changed = value != d.control.current
        try:
            value.validate(d.control.factory, self.advanced.get_active())
            self.pending.set_text("Pending changes" if changed else "Up to date")
            self.message(
                "Deep undervolt · risk of instability" if value.offset < -50 else ""
            )
        except ValueError as exc:
            self.pending.set_text(str(exc))
            changed = False
        if d.recording or self.combined_recording:
            self.pending.set_text("Recording in progress")
            changed = False
        self.test.set_sensitive(changed)
        self.apply_button.set_sensitive(changed)
        self.chart.queue_draw()

    def stage(self, value):
        self.card.draft = value
        self.go("Tuning")

    def operation(self, fn):
        d = self.card
        try:
            fn()
            d.draft = None
            self.render()
            return True
        except (OSError, ValueError, KeyError, TypeError) as exc:
            if d.remote:
                d.refresh()
            self.render()
            self.message(str(exc))
            return False

    def apply(self, trial):
        if self.card.recording or self.combined_recording:
            return
        device = self.card
        before = device.control.current.watts
        target = self.values()
        if self.operation(
            lambda: device.control.apply(target, self.advanced.get_active(), trial)
        ):
            status = "trial" if trial else "applied"
        else:
            status = "failed"
        if target.watts != before:
            device.power_results["burst"] = {
                "before_w": before,
                "requested_w": target.watts,
                "readback_w": board_limits(device.path).get("burst"),
                "status": status,
                "mode": "arctune_trial" if trial else "arctune_tuning",
            }

    def finish(self, keep):
        device = self.card
        if self.operation(lambda: device.control.finish(keep)):
            result = device.power_results.get("burst")
            if result and result["status"] == "trial":
                result.update(
                    status="kept" if keep else "reverted",
                    final_w=device.control.current.watts,
                )

    def profile_controls(self, panel):
        names = sorted(self.profiles, key=str.casefold)
        picker = Gtk.DropDown.new_from_strings(names or ["No saved profiles"])
        picker.set_sensitive(bool(names))
        load = button(
            "Load",
            "Review the profile for this GPU. Apply or Test to change the card.",
            lambda: self.load_profile(names[picker.get_selected()]),
        )
        load.set_sensitive(bool(names))
        panel.append(
            row(
                label("Profile", "muted", True),
                picker,
                load,
                button(
                    "Save profile",
                    "Save the values shown for this GPU",
                    lambda: self.save_profile(self.values()),
                ),
            )
        )

    def save_profile(self, value):
        try:
            value.validate(
                self.card.control.factory,
                self.advanced.get_active() if self.page == "Tuning" else True,
            )
        except ValueError as exc:
            self.message(str(exc))
            return
        dialog = Adw.MessageDialog(
            transient_for=self, modal=True, heading="Save profile"
        )
        dialog.add_response("cancel", "Cancel")
        dialog.add_response("save", "Save")
        dialog.set_close_response("cancel")
        dialog.set_default_response("save")
        dialog.set_response_enabled("save", False)
        entry = Gtk.Entry(
            placeholder_text="Profile name", max_length=40, activates_default=True
        )
        dialog.set_extra_child(entry)
        entry.connect(
            "changed",
            lambda field: dialog.set_response_enabled(
                "save", bool(field.get_text().strip())
            ),
        )

        def done(_, response):
            if response != "save":
                return
            name = entry.get_text().strip()
            stored = dict(self.profiles, **{name: asdict(value)})

            def write():
                try:
                    atomic(self.profiles_path, stored)
                except OSError as exc:
                    self.message(str(exc))
                    return
                self.profiles = stored
                self.render()
                self.toast("Profile saved")

            if name in self.profiles:
                self.confirm_action("Replace profile?", name, "Replace", write)
            else:
                write()

        dialog.connect("response", done)
        dialog.present()

    def load_profile(self, name):
        control = self.card.control
        if not control or control.trial:
            self.message("Select an available GPU to load this profile.")
            return
        try:
            value = Settings(**self.profiles[name])
            value.validate(control.factory, True)
        except (TypeError, ValueError, KeyError) as exc:
            self.message(str(exc))
            return
        self.stage(value)
        self.toast(f"{name} loaded for review")

    def profile_page(self):
        control = self.card.control if self.cards else None
        if control and not control.trial:
            self.body.append(
                row(
                    button(
                        "Save current settings",
                        "Save the applied settings for this GPU",
                        lambda: self.save_profile(control.current),
                    )
                )
            )
        if not self.profiles:
            self.panel().append(label("No saved profiles", "muted"))
        for name, data in sorted(
            self.profiles.items(), key=lambda item: item[0].casefold()
        ):
            panel = self.panel(name)
            try:
                value = Settings(**data)
                limits = f"{value.offset} mV  /  {value.watts} W  ·  {value.low}–{value.high} MHz"
            except TypeError:
                panel.append(label("Invalid saved profile", "muted"))
                continue
            load = button(
                "Load",
                "Review on the selected GPU",
                lambda n=name: self.load_profile(n),
            )
            load.set_sensitive(bool(control and not control.trial))
            panel.append(
                row(
                    label(limits.replace("-", "−"), grow=True),
                    load,
                    button(
                        "Delete",
                        "Remove this named profile",
                        lambda n=name: self.confirm_action(
                            "Delete profile?", n, "Delete", lambda: self.delete(n)
                        ),
                    ),
                )
            )

    def delete(self, name):
        stored = dict(self.profiles)
        del stored[name]
        try:
            atomic(self.profiles_path, stored)
        except OSError as exc:
            self.message(str(exc))
            return
        self.profiles = stored
        self.render()

    def sessions(self):
        if self.cards:
            d = self.card
            self.recording_panel(
                f"GPU {self.index + 1} · {d.name}", d.recording, self.record
            )
            if len(self.cards) > 1:
                self.recording_panel(
                    "All GPUs",
                    self.combined_recording,
                    lambda: self.record(combined=True),
                )
        saved = {}
        invalid = 0
        for path in sorted(DATA.glob("live-session-*.json"), reverse=True):
            try:
                result = json.loads(path.read_text())
                if not isinstance(result["label"], str) or not isinstance(
                    result["summary"]["seconds"], (int, float)
                ):
                    raise ValueError("Invalid session")
            except (OSError, ValueError, TypeError, KeyError):
                invalid += 1
                continue
            saved[path] = result
        if invalid:
            self.body.append(label(f"{invalid} unreadable recording(s)", "muted"))
        if len(saved) >= 2:
            self.session_comparison(saved)
        if not saved:
            self.panel().append(label("No saved sessions", "muted"))
        for path, result in list(saved.items())[:12]:
            stats = result["summary"]
            p = self.panel(self.session_name(result))
            summary = (
                f"{stats['seconds']:.1f} s   ·   "
                + fmt(stats.get("power", {}).get("mean"), " W")
                + "   ·   "
                + precise(stats.get("energy_wh"), " Wh")
            )
            efficiency = session_efficiency(result)
            if efficiency is not None:
                summary += "   ·   " + fmt(efficiency, " tok/Wh")
            p.append(label(summary))
            count = result.get("generated_tokens")
            p.append(
                row(
                    button(
                        f"{count:,} tokens"
                        if type(count) is int and count > 0
                        else "Set token count",
                        "Use the generated tokens from this recording to calculate tokens per Wh.",
                        lambda r=result, f=path: self.set_token_count(f, r),
                    ),
                    button(
                        "Export",
                        "Choose where to save this recording",
                        lambda r=result: self.export(r),
                    ),
                )
            )

    def recording_panel(self, title, recording, callback):
        p = self.panel(title)
        duration = label("Ready", "muted", True)
        if recording:
            self.updates.append(
                lambda: duration.set_text(
                    f"{time.monotonic() - recording.start:.0f} s recording"
                )
            )
        p.append(
            row(
                duration,
                button(
                    "Stop & save" if recording else "Record",
                    "Measure board energy and sensors during a workload",
                    callback,
                ),
            )
        )

    def session_name(self, result):
        title = result["label"]
        settings = result.get("settings_at_start")
        if settings:
            title += f"  ·  {settings['offset']} mV / {settings['watts']} W"
        return title.replace("-", "−")

    def session_comparison(self, saved):
        panel = self.panel("Compare sessions")
        paths = list(saved)
        names = [self.session_name(saved[path]) for path in paths]
        selectors = [Gtk.DropDown.new_from_strings(names) for _ in range(2)]
        for i, (title, selector) in enumerate(
            zip(("Baseline", "Comparison"), selectors)
        ):
            selected = self.comparison[i]
            selector.set_selected(paths.index(selected) if selected in paths else 1 - i)
            panel.append(row(label(title, grow=True), selector))
        result = box(True, 8)
        panel.append(result)

        def refresh(*_):
            clear(result)
            first, second = (paths[item.get_selected()] for item in selectors)
            self.comparison = (first, second)
            if first == second:
                result.append(label("Choose two different sessions.", "muted"))
                return
            a, b = saved[first], saved[second]
            if a.get("scope", "single") != b.get("scope", "single"):
                result.append(
                    label("Choose recordings with the same GPU scope.", "muted")
                )
                return
            grid = Gtk.Grid(column_spacing=18, row_spacing=8)
            result.append(grid)
            for i, name in enumerate(("Metric", "Baseline", "Comparison", "Change")):
                grid.attach(label(name, "muted", grow=i == 0), i, 0, 1, 1)
            left, right = a["summary"], b["summary"]
            fields = [
                ("Recorded time", " s", left["seconds"], right["seconds"]),
                (
                    "Average power",
                    " W",
                    left.get("power", {}).get("mean"),
                    right.get("power", {}).get("mean"),
                ),
                ("Board energy", " Wh", left.get("energy_wh"), right.get("energy_wh")),
                (
                    "Average clock",
                    " MHz",
                    left.get("clock", {}).get("mean"),
                    right.get("clock", {}).get("mean"),
                ),
                (
                    "Peak GPU temperature",
                    " °C",
                    left.get("core", {}).get("peak"),
                    right.get("core", {}).get("peak"),
                ),
                (
                    "Peak memory temperature",
                    " °C",
                    left.get("memory", {}).get("peak"),
                    right.get("memory", {}).get("peak"),
                ),
                ("Efficiency", " tok/Wh", session_efficiency(a), session_efficiency(b)),
            ]
            for i, (name, unit, x, y) in enumerate(fields, 1):
                change = (
                    "—"
                    if x is None or y is None
                    else f"{y - x:+,.2f}{unit}".replace("-", "−")
                )
                for j, text in enumerate(
                    (name, precise(x, unit), precise(y, unit), change)
                ):
                    grid.attach(label(text, grow=j == 0), j, i, 1, 1)
            if any(
                stats.get("measured_seconds", 0) < stats["seconds"] - 0.02
                for stats in (left, right)
            ):
                result.append(
                    label("Energy covers part of one or both sessions.", "muted")
                )

        for selector in selectors:
            selector.connect("notify::selected", refresh)
        refresh()

    def set_token_count(self, path, result):
        dialog = Adw.MessageDialog(
            transient_for=self, modal=True, heading="Generated tokens"
        )
        entry = Gtk.Entry(
            placeholder_text="Token count",
            input_purpose=Gtk.InputPurpose.DIGITS,
            max_length=12,
            activates_default=True,
        )
        entry.set_text(str(result.get("generated_tokens") or ""))
        dialog.set_extra_child(entry)
        dialog.add_response("cancel", "Cancel")
        dialog.add_response("save", "Save")
        dialog.set_close_response("cancel")
        dialog.set_default_response("save")

        def valid():
            text = entry.get_text()
            return not text or (text.isascii() and text.isdecimal() and int(text) > 0)

        def done(_, response):
            if response == "save" and valid():
                try:
                    atomic(
                        path,
                        dict(
                            result,
                            generated_tokens=int(entry.get_text())
                            if entry.get_text()
                            else None,
                        ),
                    )
                except OSError as exc:
                    self.message(str(exc))
                    return
                self.render()

        entry.connect(
            "changed", lambda *_: dialog.set_response_enabled("save", valid())
        )
        dialog.connect("response", done)
        dialog.present()

    def record(self, combined=False):
        d = self.card
        recording = self.combined_recording if combined else d.recording
        if recording is None:
            if any(
                c.control and c.control.trial for c in (self.cards if combined else [d])
            ):
                self.message("Finish the tuning trial before recording.")
                return
            recording = Recording()
            recording.settings = (
                asdict(d.control.current) if not combined and d.control else None
            )
            if combined:
                self.combined_recording = recording
            else:
                d.recording = recording
        else:
            title = "All GPUs" if combined else f"GPU {self.index + 1}"
            result = {
                "label": time.strftime("%d %b  %H:%M:%S") + f"   ·   {title}",
                "scope": "combined" if combined else "single",
                "summary": recording.summary(),
                "settings_at_start": recording.settings,
                "samples": [
                    (round(t - recording.start, 3), values)
                    for t, values in recording.samples
                ],
            }
            if combined:
                result["gpu_settings_at_start"] = recording.gpu_settings
            try:
                atomic(DATA / f"live-session-{time.time_ns()}.json", result)
            except OSError as exc:
                self.message(str(exc))
                return
            if combined:
                self.combined_recording = None
            else:
                d.recording = None
        if combined and self.combined_recording:
            recording.gpu_settings = [
                asdict(c.control.current) if c.control else None for c in self.cards
            ]
        self.render()

    def export(self, data):
        chooser = Gtk.FileChooserNative(
            title="Export", transient_for=self, action=Gtk.FileChooserAction.SAVE
        )
        chooser.set_current_name("arctune-report.json")

        def save(_, response):
            if response == Gtk.ResponseType.ACCEPT:
                atomic(Path(chooser.get_file().get_path()), data)

        chooser.connect("response", save)
        chooser.show()

    def poll_releases(self):
        if not self.installed_update and updates.automatic():
            self.check_updates("local")
        return True

    def updates_page(self):
        panel = self.panel("ArcTune  " + VERSION)
        status = label(self.update_status, "muted")
        status.set_wrap(True)
        panel.append(status)
        daily = Gtk.Switch(active=updates.automatic(), valign=Gtk.Align.CENTER)
        daily.set_tooltip_text(
            "Check GitHub daily and notify me about stable releases."
        )
        daily.connect("notify::active", self.toggle_daily)
        panel.append(row(label("Check automatically", grow=True), daily))
        actions = box()
        check = button(
            "Check for updates",
            "GitHub Releases · " + updates.REPO,
            lambda: self.check_updates("refresh"),
        )
        check.set_sensitive(not self.update_busy and not self.installed_update)
        actions.append(check)
        if self.candidate:
            version = self.candidate["version"]
            install = button(
                "Install " + version,
                "Verify and install with administrator approval. Finish recordings and trials first.",
                lambda: self.check_updates("install"),
                "primary",
            )

            def sensitivity():
                install.set_sensitive(
                    not self.update_busy
                    and not self.testing()
                    and not self.setup_busy
                    and not driver_setup.PENDING.exists()
                )

            self.updates.append(sensitivity)
            actions.append(install)
            notes = self.panel("What’s new")
            path = updates.ROOT / "components.json"
            if path.exists():
                previous = json.loads(path.read_text())
                for key, message in [
                    ("controller", "Controller update · Restart required"),
                    (
                        "driver",
                        "Driver available separately · Check kernel compatibility",
                    ),
                ]:
                    if previous[key] != self.candidate[key]:
                        notes.append(label(message, "muted"))
            body = label(self.candidate["notes"])
            body.set_wrap(True)
            body.set_wrap_mode(2)
            body.set_selectable(True)
            notes.append(body)
            notes.append(
                Gtk.LinkButton(
                    uri=f"https://github.com/{updates.REPO}/releases/tag/v{version}",
                    label="View on GitHub",
                )
            )
        panel.append(actions)

    def testing(self):
        return bool(self.combined_recording) or any(
            d.recording or (d.control and d.control.trial) for d in self.cards
        )

    def toggle_daily(self, switch, *_):
        atomic(updates.CONFIG, {"daily": switch.get_active()})
        if switch.get_active() and not self.installed_update:
            self.check_updates("local")

    def check_updates(self, action):
        if (
            self.update_busy
            or self.installed_update
            or (
                action == "install"
                and (self.testing() or self.setup_busy or driver_setup.PENDING.exists())
            )
        ):
            return
        candidate = self.candidate
        self.update_busy = True
        if action != "local":
            self.update_status = (
                "Verifying and installing…" if action == "install" else "Checking…"
            )
            if self.page == "Updates":
                self.render()

        def done(message, info, installed):
            self.update_busy = False
            self.installed_update = installed
            self.update_status = message
            self.candidate = info
            self.version_button.set_label(
                "Reopen ArcTune"
                if installed
                else "Update available"
                if info
                else "Updates   ·   " + VERSION
            )
            if self.page == "Updates":
                self.render()
            return False

        def worker():
            try:
                result = (
                    updates.install(candidate)
                    if action == "install"
                    else updates.check(action == "refresh")
                )
                GLib.idle_add(done, *result, action == "install")
            except Exception as error:
                GLib.idle_add(done, str(error), candidate, False)

        threading.Thread(target=worker, daemon=True).start()

    def setup_panel(self, p, d):
        supported = d.name == "Arc Pro B70"
        kernel = os.uname().release
        compatible = kernel == KERNEL and os.uname().machine == "x86_64"
        driver = supported and (d.path / "tile0/gt0/arctune").is_dir()
        identity = device_identity(d.path)
        if d.control:
            mode = "Tuning"
        elif native_limits(d.path):
            mode = "Power limits"
        else:
            mode = "Monitoring only"
        rows = [
            ("Mode", mode),
            ("Linux driver", identity["driver"] or "Unavailable"),
        ]
        board = " ".join(
            v for v in (identity["board_brand"], identity["board_model"]) if v
        )
        if board:
            rows.append(("Board", board))
        if supported:
            rows.extend(
                [
                    ("Kernel", kernel + (" · Tested" if compatible else " · Untested")),
                    ("Tuning driver", "Detected" if driver else "Missing"),
                    ("Controller", "Connected" if d.control else "Disconnected"),
                ]
            )
        for title, value in rows:
            p.append(row(label(title, grow=True), label(value, "muted")))
        power_status = label("", "muted")
        power_status.set_wrap(True)
        p.append(power_status)

        def show_power():
            limits = board_limits(d.path)
            labels = {
                "sustained": "Sustained",
                "burst": "Burst",
                "rated": "Rated",
                "burst_min": "Burst minimum",
                "burst_max": "Burst maximum",
            }
            power_status.set_visible(bool(limits))
            power_status.set_text(
                "  ·  ".join(
                    f"{labels[key]} {value:g} W" for key, value in limits.items()
                )
            )

        self.updates.append(show_power)
        sensors = label("", "muted")
        sensors.set_wrap(True)
        p.append(row(label("Readings", grow=True), sensors))

        def readings():
            current = d.history[-1]
            available = [
                title
                for key, title in SENSOR_NAMES.items()
                if current.get(key) is not None
            ]
            sensors.set_text(", ".join(available) or "Waiting for readings")

        self.updates.append(readings)
        if not supported:
            return
        if d.restore_notice:
            msg = label(
                f"{d.restore_notice['title']} · {d.restore_notice['detail']}", "error"
            )
            msg.set_wrap(True)
            p.append(msg)
        if d.control:
            return
        step = next_step(d.path.name)
        if (
            supported
            and compatible
            and driver
            and step in ("first", "verify")
            and not driver_setup.PENDING.exists()
        ):
            confirm = Gtk.CheckButton(
                label="Factory settings confirmed after a full power-off"
            )
            confirm.set_tooltip_text(
                "Check against a known stock configuration with other tuning tools disabled. Setup compares two boots and grants this account control of all enrolled GPUs."
            )
            start = button(
                "Verify factory settings"
                if step == "verify"
                else "Save factory reference",
                "Save or verify this card’s factory reference. Administrator approval required.",
                lambda: self.start_setup(d),
                "primary",
            )
            start.set_sensitive(False)
            confirm.connect(
                "toggled",
                lambda c: start.set_sensitive(
                    c.get_active() and not self.setup_busy and not self.installed_update
                ),
            )
            p.append(confirm)
            access = label(
                "Setup grants this account control of all enrolled GPUs.", "muted"
            )
            access.set_wrap(True)
            p.append(access)
            p.append(start)
        hint = {
            "shutdown": "Reference saved. Power off before verification.",
            "restart": "Verified. Restart to connect the controller.",
            "configured": "Previously configured. Check controller access or Recovery.",
        }.get(step, "")
        status = self.setup_messages.get(d.path, hint or d.error)
        if step in ("shutdown", "restart") and not self.setup_busy:
            p.append(
                button(
                    "Power off…",
                    "Finish setup for any remaining cards first.",
                    self.power_off,
                )
            )
        if status:
            msg = label(status, "muted")
            msg.set_wrap(True)
            p.append(msg)
        if self.page != "Hardware":
            p.append(self.setup_links())

    def setup_links(self):
        return row(
            Gtk.LinkButton(uri=guide("development"), label="Setup guide"),
            Gtk.LinkButton(uri=guide("recovery"), label="Recovery"),
        )

    def start_setup(self, d):
        if self.setup_busy or self.installed_update or driver_setup.PENDING.exists():
            return
        self.setup_busy = True
        self.setup_messages[d.path] = "Checking factory settings…"
        self.render()

        def done(message):
            self.setup_busy = False
            self.setup_messages[d.path] = message
            self.render()
            return False

        def worker():
            try:
                result = subprocess.run(
                    [
                        "/usr/bin/pkexec",
                        "/usr/bin/python3",
                        "-IB",
                        "/usr/lib/arctune/arctune/setup.py",
                        d.path.name,
                        "--confirmed-factory",
                    ],
                    capture_output=True,
                    text=True,
                )
                message = (
                    result.stdout if not result.returncode else result.stderr
                ).strip() or "Setup cancelled."
            except OSError as exc:
                message = str(exc)
            GLib.idle_add(done, message)

        threading.Thread(target=worker, daemon=True).start()

    def confirm_action(self, title, body, action, callback):
        dialog = Adw.MessageDialog(
            transient_for=self, modal=True, heading=title, body=body
        )
        dialog.add_response("cancel", "Cancel")
        dialog.add_response("accept", action)
        dialog.set_default_response("cancel")
        dialog.set_close_response("cancel")
        dialog.connect(
            "response", lambda _, choice: callback() if choice == "accept" else None
        )
        dialog.present()

    def power_off(self):
        def request_shutdown():
            if self.setup_busy or self.testing():
                self.message("Finish setup, trials and recordings first.")
                return

            def worker():
                try:
                    result = subprocess.run(
                        ["/usr/bin/systemctl", "poweroff"],
                        capture_output=True,
                        text=True,
                    )
                    if result.returncode:
                        GLib.idle_add(
                            self.message,
                            result.stderr.strip() or "Use the desktop power menu.",
                        )
                except OSError as exc:
                    GLib.idle_add(self.message, str(exc))

            threading.Thread(target=worker, daemon=True).start()

        self.confirm_action(
            "Power off this PC?",
            "Save your work and close other applications first. Start the PC again manually.",
            "Power off",
            request_shutdown,
        )

    def driver_panel(self):
        pending = driver_setup.PENDING.exists()
        managed = (driver_setup.STATE / "managed").is_file()
        supported = (
            os.uname().release == KERNEL
            and os.uname().machine == "x86_64"
            and any(d.name == "Arc Pro B70" for d in self.cards)
        )
        present = any((d.path / "tile0/gt0/arctune").is_dir() for d in self.cards)
        if not (
            pending or managed or self.driver_status or (supported and not present)
        ):
            return
        panel = self.panel()
        heading = row(label("Xe driver · All GPUs", "heading2", True))
        panel.append(heading)
        if self.driver_working:
            text = label(self.driver_status, grow=True)
            text.set_wrap(True)
            panel.append(row(Gtk.Spinner(spinning=True), text))
            self.updates.append(lambda: text.set_text(self.driver_status))
            return
        if self.driver_status or pending:
            text = label(
                self.driver_status
                or "Driver change pending. Power off and start again."
            )
            text.set_wrap(True)
            text.set_selectable(True)
            panel.append(text)
        if pending:
            power = button(
                "Power off…",
                "Save your work before shutting down.",
                self.power_off,
                "primary",
            )
            power.set_sensitive(not self.setup_busy and not self.testing())
            heading.append(power)
            return
        if managed:
            action = "restore"
            title = "Restore original driver"
            detail = "Disable tuning for all cards and restore the saved boot image. Return each card to factory settings first. A full shutdown is required."
            style = None
        elif supported and not present:
            action = "install"
            title = "Enable tuning"
            detail = "ArcTune will download Linux 7.2.6 (153 MB), install missing build tools and headers, and back up the boot image before updating it. This affects all Xe GPUs. Keep a working fallback kernel. You choose when to power off."
            style = "primary"
        else:
            return
        control = button(
            title + "…",
            detail,
            lambda: self.confirm_action(
                title + "?", detail, title, lambda: self.start_driver(action)
            ),
            style,
        )

        def sensitive():
            control.set_sensitive(
                not (
                    self.setup_busy
                    or self.testing()
                    or self.update_busy
                    or self.installed_update
                )
            )

        self.updates.append(sensitive)
        sensitive()
        heading.append(control)

    def start_driver(self, action):
        if (
            self.setup_busy
            or self.testing()
            or self.update_busy
            or self.installed_update
        ):
            return
        self.setup_busy = self.driver_working = True
        self.driver_status = "Waiting for administrator approval…"
        self.render()
        dialog = Adw.MessageDialog(
            transient_for=self, modal=True, heading="Xe driver", body=self.driver_status
        )
        dialog.set_extra_child(Gtk.Spinner(spinning=True))
        dialog.set_deletable(False)
        dialog.connect("close-request", lambda *_: self.driver_working)
        dialog.present()

        def status(message):
            self.driver_status = message
            dialog.set_body(message)
            return False

        def done(message):
            self.setup_busy = self.driver_working = False
            dialog.destroy()
            self.driver_status = message
            self.go("Hardware")
            return False

        def worker():
            try:
                message = driver_setup.request(
                    action, lambda line: GLib.idle_add(status, line)
                )
            except Exception as exc:
                message = str(exc)
            GLib.idle_add(done, message)

        threading.Thread(target=worker, daemon=True).start()

    def hardware(self):
        self.driver_panel()
        for i, d in enumerate(self.cards):
            p = self.panel(f"GPU {i + 1}   ·   {d.name}")
            self.setup_panel(p, d)
        if not self.cards:
            self.panel().append(label("No Intel GPUs detected"))
        for gpu in undetected_arc_pro(d.path for d in self.cards):
            panel = self.panel(gpu["model"])
            driver = gpu["driver"] or "No Linux driver bound"
            panel.append(
                label(f"PCI device found · {driver} · No display device", "muted")
            )
        self.body.append(self.setup_links())
        self.body.append(
            row(
                button(
                    "Copy report",
                    "Copy card identification and sensor availability",
                    self.copy_compatibility,
                ),
                button(
                    "Export report",
                    "Save a compatibility report",
                    lambda: self.collect_compatibility(self.export),
                ),
                Gtk.LinkButton(uri=HARDWARE_REPORT, label="Report hardware"),
            )
        )

    def compatibility_report(self):
        devices = []
        for d in self.cards:
            available = [
                key
                for key in SENSOR_NAMES
                if any(sample.get(key) is not None for sample in d.history)
            ]
            devices.append(
                {
                    "model": d.name,
                    **device_identity(d.path),
                    "metrics": available,
                    "missing_metrics": [
                        key for key in SENSOR_NAMES if key not in available
                    ],
                    "sensor_sources": d.sensors.sources,
                    "board_limits_w": board_limits(d.path),
                    "power_limit_results": {
                        kind: dict(result) for kind, result in d.power_results.items()
                    },
                    "firmware": {"mei_gsc_versions": versions}
                    if (versions := mei_versions(d.path))
                    else {},
                    "pci_function": (
                        "virtual"
                        if (d.path / "physfn").exists()
                        else "physical"
                        if (d.path / "sriov_totalvfs").exists()
                        else "unknown"
                    ),
                    "tuning": bool(d.control),
                }
            )
        try:
            distribution = platform.freedesktop_os_release()
        except OSError:
            distribution = {}
        return {
            "version": VERSION,
            "distribution": {
                key: distribution[key]
                for key in ("ID", "VERSION_ID")
                if key in distribution
            },
            "kernel": os.uname().release.split("-")[0],
            "architecture": os.uname().machine,
            "devices": devices,
            "pci_devices_without_drm": undetected_arc_pro(d.path for d in self.cards),
        }

    def collect_compatibility(self, deliver):
        if self.report_busy:
            return
        report = self.compatibility_report()
        executable = shutil.which("xpu-smi")
        paths = [d.path for d in self.cards]
        if not executable or not paths:
            deliver(report)
            return
        self.report_busy = True
        self.toast("Reading firmware versions…")

        def done():
            self.report_busy = False
            deliver(report)
            return False

        def worker():
            for data, path in zip(report["devices"], paths):
                data["firmware"].update(query_xpu(executable, path))
            GLib.idle_add(done)

        threading.Thread(target=worker, daemon=True).start()

    def copy_compatibility(self):
        def copy(report):
            self.get_clipboard().set(json.dumps(report, indent=2))
            self.toast("Compatibility report copied")

        self.collect_compatibility(copy)


def color(i):
    return [
        (0.07, 0.73, 0.55),
        (0.25, 0.58, 0.99),
        (0.93, 0.61, 0.21),
        (0.75, 0.43, 0.92),
    ][i % 4]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--version", action="version", version=VERSION)
    parser.parse_args()
    app = Adw.Application(
        application_id="io.github.arctune.ArcTune",
        flags=Gio.ApplicationFlags.DEFAULT_FLAGS,
    )

    def activate(app):
        if app.get_active_window():
            app.get_active_window().present()
            return
        css = Gtk.CssProvider()
        css.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_display(
            Gdk.Display.get_default(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )
        Gtk.IconTheme.get_for_display(Gdk.Display.get_default()).add_search_path(
            str(ASSETS)
        )
        Gtk.Window.set_default_icon_name("arctune")
        Window(app).present()

    app.connect("activate", activate)
    app.run([])


if __name__ == "__main__":
    main()
