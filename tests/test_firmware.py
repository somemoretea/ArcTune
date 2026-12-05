import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from arctune.firmware import mei_versions, query_xpu, xpu_versions


class FirmwareTests(unittest.TestCase):
    def test_versions_are_read_only_from_gpu_mei_node(self):
        with tempfile.TemporaryDirectory() as tmp:
            device = Path(tmp)
            version = device / "xe.mei-gscfi.0/mei/mei6/fw_ver"
            version.parent.mkdir(parents=True)
            version.write_text(
                "0:203.0.0.1589\n0:0.0.0.0\n0:203.0.0.1589\n0:203.0.0.1582\n"
            )
            self.assertEqual(mei_versions(device), ["0:203.0.0.1589", "0:203.0.0.1582"])

    def test_intel_report_filters_addresses_and_identifiers(self):
        address = "0000:03:00.0"
        row = {
            "pci_bdf_address": address,
            "gfx_firmware_version": "BMG__31.1058",
            "gfx_data_firmware_version": "0x13",
            "oprom_code_firmware_version": "17 00 2a 04 00 00 00 00 ",
            "oprom_data_firmware_version": "/private/123",
            "serial_number": "123",
            "uuid": "123456",
        }
        data = {"device_list": [dict(row, pci_bdf_address="0000:08:00.0"), row]}
        self.assertEqual(
            xpu_versions(data, address),
            {
                "gsc": "BMG__31.1058",
                "oem_data": "0x13",
                "option_rom_code": "17 00 2a 04 00 00 00 00",
            },
        )
        self.assertEqual(xpu_versions(row, "0000:06:00.0"), {})

    def test_optional_query_timeout_and_device_selection(self):
        path = Path("/sys/bus/pci/devices/0000:03:00.0")
        with patch("arctune.firmware.subprocess.run") as run:
            run.side_effect = subprocess.TimeoutExpired("xpu-smi", 3)
            self.assertEqual(query_xpu("xpu-smi", path), {})
            self.assertEqual(
                run.call_args.args[0], ["xpu-smi", "discovery", "-d", path.name, "-j"]
            )
            run.side_effect = None
            run.return_value.stdout = json.dumps(
                {"pci_bdf_address": path.name, "gfx_firmware_version": "BMG__31.1058"}
            )
            self.assertEqual(query_xpu("xpu-smi", path), {"gsc": "BMG__31.1058"})
