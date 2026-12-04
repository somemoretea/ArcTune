import hashlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock
from arctune import driver as d


class DriverTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        context = patch.multiple(
            d,
            HEADERS=self.root / "headers",
            STATE=self.root,
            PENDING=self.root / "pending",
            progress=Mock(),
        )
        context.start()
        assert d.HEADERS.parent == self.root
        d.HEADERS.touch()
        self.addCleanup(context.stop)

    def test_download_checks_pinned_digest(self):
        data = b"verified archive"
        with (
            patch.object(d, "DIGEST", hashlib.sha256(data).hexdigest()),
            patch.object(d.urllib.request, "build_opener") as opener,
        ):
            for index, body in enumerate([data, b"different"]):
                response = io.BytesIO(body)
                response.headers = {"Content-Length": str(len(body))}
                opener.return_value.open.return_value = response
                if index:
                    with self.assertRaisesRegex(ValueError, "verification"):
                        d.download(self.root / "bad")
                else:
                    d.download(self.root / "good")
                    self.assertEqual((self.root / "good").read_bytes(), data)

    def test_failure_never_marks_pending(self):
        with patch.object(d, "install", side_effect=RuntimeError("failed")):
            with self.assertRaises(RuntimeError):
                d.perform("install")
        self.assertFalse(d.PENDING.exists())
        self.assertFalse((d.STATE / "managed").exists())

    def test_restore_only_managed_and_after_boot(self):
        with patch.object(d, "install") as install, patch.object(d, "run") as run:
            with self.assertRaises(ValueError):
                d.perform("restore")
            d.perform("install")
            install.assert_called_once()
            with self.assertRaises(ValueError):
                d.perform("restore")
            run.assert_not_called()
            d.PENDING.unlink()
            d.perform("restore")
            run.assert_called_once_with(d.TOOLS / "stage-xe.sh", "--restore")
            self.assertFalse((d.STATE / "managed").exists())

    def test_incompatible_system_stops_before_download(self):
        with (
            patch.object(d, "prerequisites", side_effect=ValueError("unsupported")),
            patch.object(d, "download") as download,
        ):
            with self.assertRaises(ValueError):
                d.install()
            download.assert_not_called()

    def test_failed_build_never_stages(self):
        with (
            patch.object(d, "prerequisites"),
            patch.object(d, "download"),
            patch.object(d, "dependencies"),
            patch.object(
                d.tempfile,
                "TemporaryDirectory",
                return_value=tempfile.TemporaryDirectory(dir=self.root),
            ),
            patch.object(d, "build", side_effect=RuntimeError("failed")),
            patch.object(d, "run") as run,
        ):
            with self.assertRaises(RuntimeError):
                d.install()
            run.assert_not_called()

    def test_fixed_actions(self):
        with self.assertRaises(ValueError):
            d.request("/tmp/other.ko", print)
        with self.assertRaises(ValueError):
            d.perform("unknown")

    def test_dependencies_do_not_replace_existing_packages(self):
        with (
            patch.object(d.subprocess, "run", return_value=Mock(stdout="installed")),
            patch.object(d, "run") as run,
        ):
            d.dependencies(self.root)
            run.assert_not_called()
        with (
            patch.object(d.subprocess, "run", return_value=Mock(stdout="")),
            patch.object(d, "run") as run,
        ):
            d.dependencies(self.root)
            self.assertIn("--no-remove", run.call_args.args)
            self.assertIn("--no-upgrade", run.call_args.args)

    def test_missing_headers_use_both_verified_packages(self):
        d.HEADERS.unlink()
        with (
            patch.object(d.subprocess, "run", return_value=Mock(stdout="installed")),
            patch.object(d, "fetch") as fetch,
            patch.object(d, "run", side_effect=lambda *args: d.HEADERS.touch()) as run,
        ):
            d.dependencies(self.root)
            self.assertEqual(fetch.call_count, 2)
            for name, digest in d.HEADER_FILES.items():
                fetch.assert_any_call(
                    d.HEADER_URL + name, self.root / name, digest, "kernel headers"
                )
                self.assertIn(str(self.root / name), run.call_args.args)

    def test_invalid_headers_stop_before_package_install(self):
        d.HEADERS.unlink()
        with (
            patch.object(d.subprocess, "run", return_value=Mock(stdout="installed")),
            patch.object(d, "fetch", side_effect=ValueError("verification failed")),
            patch.object(d, "run") as run,
        ):
            with self.assertRaises(ValueError):
                d.dependencies(self.root)
            run.assert_not_called()
