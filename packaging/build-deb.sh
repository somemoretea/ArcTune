#!/bin/sh
set -eu
umask 022
cd "$(dirname "$0")/.."
version=$(python3 -B -c 'from arctune import VERSION; print(VERSION)')
out=${1:-"$PWD/arctune_$version.deb"}
dir=$(mktemp -d)
trap 'rm -rf "$dir"' EXIT
mkdir -p "$dir/DEBIAN" "$dir/usr/lib/arctune/arctune" "$dir/usr/bin" "$dir/usr/share/doc/arctune"
chmod 755 "$dir" "$dir/DEBIAN"
cat > "$dir/DEBIAN/control" <<END
Package: arctune
Version: $version
Architecture: all
Maintainer: ArcTune contributors <maintainers@arctune.invalid>
Depends: python3 (>= 3.10), openssl (>= 3.0), libnotify-bin, python3-gi, python3-gi-cairo, gir1.2-gtk-4.0, gir1.2-adw-1, pkexec
Section: utils
Priority: optional
Description: Monitor and tune Intel GPUs on Linux
END
install -m644 arctune/*.py "$dir/usr/lib/arctune/arctune/"
install -Dm644 assets/arctune.svg "$dir/usr/lib/arctune/assets/arctune.svg"
install -Dm644 assets/arctune.svg "$dir/usr/share/icons/hicolor/scalable/apps/io.github.arctune.ArcTune.svg"
install -Dm644 packaging/io.github.arctune.ArcTune.desktop "$dir/usr/share/applications/io.github.arctune.ArcTune.desktop"
for unit in packaging/*.service; do
 install -Dm644 "$unit" "$dir/usr/lib/systemd/system/$(basename "$unit")"
done
cat > "$dir/usr/bin/arctune" <<'END'
#!/bin/sh
cd /usr/lib/arctune || exit 1
exec /usr/bin/python3 -BEs -m arctune "$@"
END
chmod 755 "$dir/usr/bin/arctune"
install -m644 LICENSE NOTICE.md upstream-license.txt "$dir/usr/share/doc/arctune/"
install -d "$dir/usr/lib/arctune/docs" "$dir/usr/lib/arctune/kernel"
install -Dm644 docs/images/setup.png "$dir/usr/lib/arctune/docs/images/setup.png"
install -m644 docs/development.md docs/recovery.md "$dir/usr/lib/arctune/docs/"
install -m644 kernel/*.patch "$dir/usr/lib/arctune/kernel/"
install -m755 kernel/*.sh "$dir/usr/lib/arctune/kernel/"
install -Dm644 packaging/release-public.pem "$dir/usr/lib/arctune/packaging/release-public.pem"
user="$dir/usr/lib/systemd/user"
install -Dm644 packaging/arctune-update.user "$user/arctune-update.service"
install -Dm644 packaging/arctune-update.timer "$user/arctune-update.timer"
mkdir -p "$user/timers.target.wants"
ln -s ../arctune-update.timer "$user/timers.target.wants/arctune-update.timer"
python3 -B -c 'import json; from arctune.releases import components; print(json.dumps(components()))' > "$dir/usr/lib/arctune/components.json"
dpkg-deb --root-owner-group --build "$dir" "$out"
