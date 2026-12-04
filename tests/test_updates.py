import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, call
from arctune import VERSION, updates as u, releases as r, installer as i


class Updates(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        for module, name, value in [
            (u, "CACHE", self.base / "cache"),
            (u, "CONFIG", self.base / "config"),
            (i, "STORE", self.base / "store"),
            (r, "KEY", self.base / "public"),
        ]:
            ctx = patch.object(module, name, value)
            ctx.start()
            self.addCleanup(ctx.stop)
        i.STORE.mkdir()
        self.private = self.base / "private"
        subprocess.run(
            ["openssl", "genpkey", "-algorithm", "ED25519", "-out", self.private],
            check=True,
        )
        subprocess.run(
            ["openssl", "pkey", "-in", self.private, "-pubout", "-out", r.KEY],
            check=True,
        )

    def build(self, v):
        folder = self.base / v
        control = folder / "root/DEBIAN"
        control.mkdir(parents=True)
        (control / "control").write_text(
            f"Package: arctune\nArchitecture: all\nVersion: {v}\nMaintainer: Tests <tests@example.org>\nDescription: Test\n"
        )
        subprocess.run(
            ["dpkg-deb", "--build", control.parent, folder / r.filename(v)],
            check=True,
            capture_output=True,
        )
        r.publish(folder, v, self.private, "Release notes")
        return folder

    def test_versions(self):
        self.assertGreater(r.number("1.10.0"), r.number("1.9.9"))
        for v in ("1.2", "1.2.3-rc1", "../1.0.0", "01.2.0"):
            with self.assertRaises(ValueError):
                r.number(v)

    def test_signature_and_payload(self):
        f = self.build(VERSION)
        manifest = f / r.META
        original = manifest.read_bytes()
        manifest.write_bytes(original + b" ")
        with self.assertRaisesRegex(ValueError, "signature"):
            r.validate(f, VERSION)
        manifest.write_bytes(original)
        (f / r.filename(VERSION)).write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "checksum"):
            r.validate(f, VERSION)

    def test_daily(self):
        with (
            patch.object(
                u, "latest", return_value=("Available", {"version": "9.0.0"})
            ) as latest,
            patch.object(u.subprocess, "run") as notify,
        ):
            u.check()
            u.check()
            latest.assert_called_once()
            notify.assert_called_once()
            u.check(True)
            self.assertEqual(latest.call_count, 2)
            notify.assert_called_once()

    def test_opt_out(self):
        u.atomic(u.CONFIG, {"daily": False})
        with patch.object(u, "latest") as latest:
            u.check()
            latest.assert_not_called()

    def test_stable_only(self):
        with patch.object(
            u, "fetch", return_value=b'{"tag_name":"v9.0.0","prerelease":true}'
        ):
            with self.assertRaises(ValueError):
                u.latest()

    def test_download_upgrade_and_recovery(self):
        v = "999.0.0"
        self.build(v)
        self.build(VERSION)

        def fetch(url, limit):
            if url == u.API:
                return json.dumps({"tag_name": "v" + v}).encode()
            tag, name = url.split("/")[-2:]
            return (self.base / tag[1:] / name).read_bytes()

        with patch.object(u, "fetch", side_effect=fetch):
            info = u.latest()[1]
            self.assertEqual(info["notes"], "Release notes")
            payload = dict(version=v, new=u.bundle(v, info), old=u.bundle(VERSION))
        with (
            patch.object(i, "installed"),
            patch.object(
                i, "apply", side_effect=[RuntimeError("failed"), None]
            ) as apply,
        ):
            with self.assertRaisesRegex(RuntimeError, "Restored"):
                i.upgrade(payload)
            self.assertEqual(apply.call_args_list[-1], call(i.STORE / VERSION, VERSION))
        del payload["old"]
        with patch.object(i, "installed"), patch.object(i, "apply") as apply:
            self.assertIn("Installed", i.upgrade(payload))
            apply.assert_called_once()
            payload["new"][r.SIG] = "AAAA"
            with self.assertRaises(ValueError):
                i.upgrade(payload)
            apply.assert_called_once()

    def test_downgrade(self):
        with self.assertRaises(ValueError):
            i.upgrade({"version": VERSION})
