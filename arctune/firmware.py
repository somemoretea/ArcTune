"""Collect device-scoped, read-only firmware metadata for hardware reports."""

import json
import re
import subprocess

from .core import read_text

MEI_VERSION = re.compile(r"[0-9]{1,5}:(?:[0-9]{1,5}\.){3}[0-9]{1,5}")
BDF = re.compile(r"[0-9a-f]{4}:[0-9a-f]{2}:[0-9a-f]{2}\.[0-7]")
FIELDS = {
    "gfx_firmware_version": "gsc",
    "gfx_data_firmware_version": "oem_data",
    "oprom_code_firmware_version": "option_rom_code",
    "oprom_data_firmware_version": "option_rom_data",
}


def mei_versions(device):
    versions = []
    for path in sorted(device.glob("*.mei-gscfi.*/mei/mei*/fw_ver")):
        for value in read_text(path).splitlines():
            if (
                MEI_VERSION.fullmatch(value)
                and not value.endswith(":0.0.0.0")
                and value not in versions
            ):
                versions.append(value)
    return versions


def xpu_versions(body, address):
    if not isinstance(body, dict):
        return {}
    # A per-device request normally returns an object. Some builds wrap it in
    # the same list format used for inventory.
    entries = body.get("device_list", [body])
    if not isinstance(entries, list):
        return {}
    for entry in entries:
        if (
            not isinstance(entry, dict)
            or str(entry.get("pci_bdf_address", "")).lower() != address
        ):
            continue
        versions = {}
        for key, name in FIELDS.items():
            value = entry.get(key)
            if not isinstance(value, str):
                continue
            value = " ".join(value.split())
            if re.fullmatch(r"[A-Za-z0-9_.,: -]{1,80}", value) and any(
                c.isdecimal() for c in value
            ):
                versions[name] = value
        return versions
    return {}


def query_xpu(executable, device):
    address = device.name.lower()
    if not BDF.fullmatch(address):
        return {}
    try:
        response = subprocess.run(
            [executable, "discovery", "-d", address, "-j"],
            capture_output=True,
            text=True,
            timeout=3,
            check=True,
            stdin=subprocess.DEVNULL,
        )
        return xpu_versions(json.loads(response.stdout), address)
    except (OSError, ValueError, subprocess.SubprocessError):
        return {}
