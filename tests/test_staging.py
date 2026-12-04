"""Exercise boot image transaction logic against temporary files and fake tools."""

import subprocess
import tempfile
import unittest
from pathlib import Path


class Staging(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.k = "7.2.6-070206-generic"
        self.base = self.root / "lib/modules" / self.k
        self.dest = self.base / "updates/arctune/xe.ko"
        self.image = self.root / "boot" / ("initrd.img-" + self.k)
        self.module = self.root / "xe.ko"
        self.bin = self.root / "bin"
        self.bin.mkdir()
        (self.base / "kernel").mkdir(parents=True)
        self.image.parent.mkdir()
        self.image.write_text("stock image")
        self.module.write_text("new module")
        device = self.root / "sys/bus/pci/drivers/xe/card/device"
        device.parent.mkdir(parents=True)
        device.write_text("0xe223")
        script = (
            Path(__file__).resolve().parents[1] / "kernel/stage-xe.sh"
        ).read_text()
        for prefix in ("/lib/modules", "/boot/", "/var/backups", "/sys/"):
            script = script.replace(prefix, str(self.root) + prefix)
        script = script.replace("$EUID", "0").replace(
            "export PATH=/usr/sbin:/usr/bin:/sbin:/bin",
            f"export PATH={self.bin}:/usr/bin:/bin",
        )
        self.script = self.root / "stage"
        self.script.write_text(script)
        self.tool(
            "uname", f'if [ "$1" = -r ]; then echo {self.k}; else echo x86_64; fi'
        )
        self.tool(
            "modinfo",
            f"""case "$2" in
        name) echo xe;;
        vermagic) echo matching;;
        srcversion) echo 353C07DAD0F6BDA855FE851;;
        xe) if test -f {self.dest}; then echo {self.dest}; else echo {self.base}/kernel/xe.ko; fi;;
        esac""",
        )
        self.tool("depmod", "exit 0")
        self.tool("systemctl", "exit 0")
        self.tool("dracut", 'echo new-image > "${!#}"')
        self.tool(
            "lsinitrd",
            f'if [ "$1" = -f ]; then cat {self.module}; else echo usr/lib/modules/{self.k}/updates/arctune/xe.ko; fi',
        )

    def tool(self, name, script):
        path = self.bin / name
        path.write_text("#!/bin/bash\n" + script + "\n")
        path.chmod(0o755)

    def invoke(self, action="--stage"):
        return subprocess.run(
            ["bash", self.script, action, self.module], capture_output=True, text=True
        )

    def test_stage_and_restore(self):
        result = self.invoke()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.image.read_text().strip(), "new-image")
        self.assertTrue(self.dest.exists())
        self.assertNotEqual(self.invoke().returncode, 0)
        result = self.invoke("--restore")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.image.read_text(), "stock image")
        self.assertFalse(self.dest.exists())

    def test_bad_image_keeps_original(self):
        self.tool("lsinitrd", "echo unexpected")
        self.assertNotEqual(self.invoke().returncode, 0)
        self.assertEqual(self.image.read_text(), "stock image")
        self.assertFalse(self.dest.exists())

    def test_changed_image_refuses_restore(self):
        self.assertEqual(self.invoke().returncode, 0)
        self.image.write_text("newer image")
        self.assertNotEqual(self.invoke("--restore").returncode, 0)
        self.assertEqual(self.image.read_text(), "newer image")

    def test_check_only_never_stages(self):
        result = self.invoke("--check")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(self.dest.exists())
        self.assertEqual(self.image.read_text(), "stock image")

    def test_retry_after_bad_image(self):
        original = (self.bin / "lsinitrd").read_text()
        self.tool("lsinitrd", "echo unexpected")
        self.assertNotEqual(self.invoke().returncode, 0)
        (self.bin / "lsinitrd").write_text(original)
        result = self.invoke()
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_secure_boot_stops_early(self):
        (self.root / "sys/firmware/efi").mkdir(parents=True)
        self.tool("mokutil", "echo SecureBoot enabled")
        self.assertNotEqual(self.invoke("--check").returncode, 0)
        self.assertFalse(self.dest.exists())
