"""Signed release format shared by the publisher, desktop and installer."""

import hashlib
import json
import re
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KEY = ROOT / "packaging/release-public.pem"
REPO = "somemoretea/ArcTune"
LIMIT = 32 * 1024 * 1024
META = "arctune-release.json"
SIG = META + ".sig"


def number(value):
    if not isinstance(value, str) or not re.fullmatch(
        r"(?:0|[1-9][0-9]{0,7})(?:\.(?:0|[1-9][0-9]{0,7})){2}", value
    ):
        raise ValueError("Invalid release version.")
    return tuple(map(int, value.split(".")))


def filename(version):
    number(version)
    return f"arctune_{version}_all.deb"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def verify(data, signature, version, key=None):
    if len(data) > 65536 or len(signature) != 64:
        raise ValueError("Invalid release metadata.")
    with tempfile.TemporaryDirectory() as folder:
        source = Path(folder) / "manifest"
        sig = Path(folder) / "signature"
        source.write_bytes(data)
        sig.write_bytes(signature)
        result = subprocess.run(
            [
                "/usr/bin/openssl",
                "pkeyutl",
                "-verify",
                "-rawin",
                "-pubin",
                "-inkey",
                key or KEY,
                "-in",
                source,
                "-sigfile",
                sig,
            ],
            capture_output=True,
        )
        if result.returncode:
            raise ValueError("Release signature verification failed.")
    info = json.loads(data)
    number(version)
    if (
        not isinstance(info, dict)
        or info.get("version") != version
        or info.get("package") != filename(version)
        or not isinstance(info.get("notes"), str)
        or any(
            not re.fullmatch("[0-9a-f]{64}", str(info.get(k)))
            for k in ("sha256", "controller", "driver")
        )
    ):
        raise ValueError("Release details do not match.")
    return info


def validate(folder, version, key=None):
    info = verify(
        (folder / META).read_bytes(), (folder / SIG).read_bytes(), version, key
    )
    package = folder / filename(version)
    if package.stat().st_size > LIMIT or digest(package.read_bytes()) != info["sha256"]:
        raise ValueError("Package checksum mismatch.")
    for field, expected in (
        ("Package", "arctune"),
        ("Architecture", "all"),
        ("Version", version),
    ):
        if (
            subprocess.check_output(
                ["/usr/bin/dpkg-deb", "-f", package, field], text=True
            ).strip()
            != expected
        ):
            raise ValueError("Wrong package identity.")
    return info


def components():
    return {
        name: digest(b"".join(p.name.encode() + b"\0" + p.read_bytes() for p in paths))
        for name, paths in {
            "controller": [
                ROOT / "arctune/service.py",
                ROOT / "arctune/core.py",
                *sorted((ROOT / "packaging").glob("*.service")),
            ],
            "driver": sorted((ROOT / "kernel").glob("*.patch")),
        }.items()
    }


def publish(folder, version, private, notes):
    package = folder / filename(version)
    info = dict(
        version=version,
        package=package.name,
        notes=notes,
        sha256=digest(package.read_bytes()),
        **components(),
    )
    manifest = folder / META
    manifest.write_text(json.dumps(info, sort_keys=True))
    subprocess.run(
        [
            "openssl",
            "pkeyutl",
            "-sign",
            "-rawin",
            "-inkey",
            private,
            "-in",
            manifest,
            "-out",
            folder / SIG,
        ],
        check=True,
    )
    validate(folder, version)


if __name__ == "__main__":
    import sys
    from . import VERSION

    publish(
        Path(sys.argv[1]), VERSION, Path(sys.argv[2]), Path(sys.argv[3]).read_text()
    )
