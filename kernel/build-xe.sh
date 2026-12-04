#!/bin/bash
# Build in a fresh directory. Never install, unload or replace a running module.
set -euo pipefail
release=$(uname -r)
[[ $release == 7.2.6-070206-generic && $(uname -m) == x86_64 ]] || { echo "Requires Ubuntu mainline 7.2.6-070206-generic on x86-64."; exit 1; }
src=$(realpath "${1:?Pass linux-7.2.6.tar.xz}")
out=$(realpath -m "${2:-arctune-build}")
patchfile=$(realpath "$(dirname "$0")/xe-7.2.6.patch")
headers=/lib/modules/$release/build
test -r "$headers/Module.symvers" && grep -qx CONFIG_DRM_XE=m "/boot/config-$release" || { echo "Install matching kernel headers and check the Xe module configuration."; exit 1; }
[[ $(sha256sum "$src" | cut -d' ' -f1) == 039aef84f2b0994aeda3f4fcfc3d02ec9d7a9bbb9020ea264c43f446c860f606 ]] || { echo "Unexpected Linux source checksum."; exit 1; }
mkdir "$out"
python3 -I - "$src" "$out" <<'PYTHON'
import sys, tarfile
with tarfile.open(sys.argv[1], "r|xz") as archive:
    archive.extractall(sys.argv[2], filter="data")
PYTHON
cd "$out/linux-7.2.6"
patch --batch --fuzz=0 -p1 < "$patchfile"
cp "/boot/config-$release" .config
export LOCALVERSION=-070206-generic
make olddefconfig
make -j"${JOBS:-6}" modules_prepare
test "$(make -s kernelrelease)" = "$release"
cp "$headers/Module.symvers" .
make -j"${JOBS:-6}" M=drivers/gpu/drm/xe modules
module=drivers/gpu/drm/xe/xe.ko
test "$(modinfo -F vermagic "$module")" = "$(modinfo -F vermagic xe)"
grep -aq xe_arctune_init "$module"
cp "$module" "$out/xe.ko"
echo "Built $out/xe.ko. No system files changed."
