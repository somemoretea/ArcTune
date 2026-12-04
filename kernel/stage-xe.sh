#!/bin/bash
# Stage a local build for the next boot. Never unload an active graphics driver.
set -euo pipefail
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
k=7.2.6-070206-generic
base=/lib/modules/$k
dest=$base/updates/arctune
image=/boot/initrd.img-$k
backup=/var/backups/arctune/stock-$k
fail() { echo "$*" >&2; exit 1; }
[[ $EUID == 0 ]] || fail "Run as administrator after reviewing the build."
[[ -f $image && -d $base/kernel ]] || fail "Matching kernel and boot image required."
case ${1:-} in
 --restore)
    [[ -f $backup/initrd && -f $backup/sha256 && -f $dest/xe.ko ]] || fail "Missing backup or staged module."
    sha256sum -c "$backup/staged-image.sha256" || fail "Boot image changed. Rebuild from current system files with your administrator."
    sha256sum -c "$backup/sha256" || fail "Module changed. Inspect manually."
    sha256sum -c "$backup/original.sha256" || fail "Original backup changed. Inspect manually."
    systemctl disable --now arctune-sleep.service arctune.service
    cp -p "$backup/initrd" "$image.arctune-restore"
    mv "$image.arctune-restore" "$image"
    mv "$dest/xe.ko" "$backup/removed.ko"
    depmod -a "$k"
    rmdir "$dest"
    mv "$backup" "$backup.restored-$(date +%s)"
    echo "Original boot image restored. Power off completely before restarting."
    exit 0;;
 --stage|--check) ;;
 *) fail "Use --stage PATH/xe.ko or --restore.";;
esac
[[ $(uname -r) == "$k" && $(uname -m) == x86_64 ]] || fail "Unsupported running kernel."
[[ ! -e $dest && ! -e $backup && ! -e $image.arctune-new ]] || fail "Existing installation or backup. No changes made."
[[ $(realpath "$(modinfo -n xe)") == "$(realpath "$base")"/kernel/* ]] || fail "Another Xe override is installed."
if [[ -d /sys/firmware/efi ]]; then
    mokutil --sb-state | grep -q '^SecureBoot disabled' || fail "Unsigned installation unavailable. Use your distribution's trusted module signing process."
fi
[[ $(cat /sys/module/module/parameters/sig_enforce 2>/dev/null || true) != Y ]] || fail "Module signature required."
grep -l '^0xe223$' /sys/bus/pci/drivers/xe/*/device >/dev/null || fail "No supported B70 bound to Xe."
for tool in dracut lsinitrd depmod modinfo; do command -v "$tool" >/dev/null || fail "Missing $tool"; done
[[ ${1} != --check ]] || exit 0
module=$(realpath "${2:?Pass the verified local xe.ko}")
[[ $(modinfo -F name "$module") == xe && $(modinfo -F vermagic "$module") == "$(modinfo -F vermagic xe)" ]] || fail "Wrong module."
[[ $(modinfo -F srcversion "$module") == 353C07DAD0F6BDA855FE851 ]] || fail "Unrecognised build. Review manually."
umask 077
mkdir -p "$backup"
cp -p "$image" "$backup/initrd"
sha256sum "$backup/initrd" > "$backup/original.sha256"
mkdir -p "$dest"
rollback() {
    rm -f "$dest/xe.ko" "$image.arctune-new"
    depmod -a "$k"
    rmdir "$dest"
    mv "$backup" "$backup.failed-$(date +%s)"
    echo "Staging stopped. Original boot image retained." >&2
}
trap rollback EXIT
trap 'exit 1' HUP INT TERM
install -m644 "$module" "$dest/xe.ko"
sha256sum "$dest/xe.ko" > "$backup/sha256"
depmod -a "$k"
[[ $(realpath "$(modinfo -n xe)") == "$(realpath "$dest/xe.ko")" ]] || fail "Module selection failed."
dracut --force-drivers xe --kver "$k" "$image.arctune-new"
entry=$(lsinitrd "$image.arctune-new" | awk '$NF ~ /\/xe\.ko(\.(xz|gz|zst))?$/ {print $NF}')
[[ $entry == */updates/arctune/xe.ko && $entry != *$'\n'* ]] || fail "Unexpected boot module selection."
lsinitrd -f "$entry" "$image.arctune-new" | cmp - "$dest/xe.ko"
sha256sum "$image.arctune-new" | sed 's/\.arctune-new$//' > "$backup/staged-image.sha256"
trap '' HUP INT TERM
mv "$image.arctune-new" "$image"
trap - EXIT
echo "Staged for the next boot. Backup in $backup. Power off completely when ready."
