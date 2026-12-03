#!/bin/bash
# Install the locked package set into a btrfs subvolume and send it.
set -euo pipefail
# shellcheck disable=SC1091
source /src/image/lib.sh

if [[ ! -s /src/packages/lock ]]; then
    echo "packages/lock is missing. Run just lock." >&2
    exit 1
fi

lock_include="$(awk -F= '/^# include_sha256=/{print $2}' /src/packages/lock)"
lock_exclude="$(awk -F= '/^# exclude_sha256=/{print $2}' /src/packages/lock)"
lock_repos="$(awk -F= '/^# repos_sha256=/{print $2}' /src/packages/lock)"
lock_release="$(awk -F= '/^# fedora_release=/{print $2}' /src/packages/lock)"
now_include="$(sha256sum /src/packages/include.list | awk '{print $1}')"
now_exclude="$(sha256sum /src/packages/exclude.list | awk '{print $1}')"
now_repos="$(find /src/repos -type f -print0 | sort -z | xargs -0 sha256sum | sha256sum | awk '{print $1}')"
if [[ "$lock_release" != "$RELEASE" || "$lock_include" != "$now_include" || "$lock_exclude" != "$now_exclude" || "$lock_repos" != "$now_repos" ]]; then
    [[ "$lock_release" == "$RELEASE" ]] || echo "Fedora release changed: $lock_release -> $RELEASE" >&2
    for input in include exclude; do
        locked="lock_$input"
        current="now_$input"
        if [[ "${!locked}" != "${!current}" ]]; then
            echo "Changed packages/$input.list (current entries):" >&2
            grep -vE '^[[:space:]]*(#|$)' "/src/packages/$input.list" >&2 || true
        fi
    done
    [[ "$lock_repos" == "$now_repos" ]] || echo "Repository definitions changed in repos/" >&2
    echo "packages/lock is stale. Run just lock." >&2
    exit 1
fi

modprobe loop || true
if [[ ! -e /dev/loop-control ]]; then
    mknod -m 0660 /dev/loop-control c 10 237
fi
for i in $(seq 0 15); do
    if [[ ! -b /dev/loop$i ]]; then
        mknod -m 0660 "/dev/loop$i" b 7 "$i"
    fi
done
if ! losetup -f >/dev/null 2>&1; then
    echo "losetup is not available. just root runs this in rootful podman." >&2
    exit 1
fi

dnf_build -y install btrfs-progs util-linux zstd systemd python3
write_borked_repo
install_extra_repos
rpm --import /src/out/keys/RPM-GPG-KEY-borked || true

img=/src/out/root.img
loop=""
mnt=/mnt/borked
sysroot="$mnt/@"

cleanup() {
    set +e
    if mountpoint -q "$sysroot/proc"; then umount "$sysroot/proc"; fi
    if mountpoint -q "$sysroot/sys"; then umount "$sysroot/sys"; fi
    if mountpoint -q "$sysroot/dev"; then umount "$sysroot/dev"; fi
    if mountpoint -q "$sysroot/run"; then umount "$sysroot/run"; fi
    if mountpoint -q "$mnt"; then umount "$mnt"; fi
    if [[ -n "$loop" ]]; then losetup -d "$loop"; fi
    rm -f "$img"
    borked_chown /src/out
}
trap cleanup EXIT

rm -f "$img"
truncate -s 48G "$img"
loop="$(losetup -f --show "$img")"
mkfs.btrfs -f -L borked-golden "$loop"
mkdir -p "$mnt"
mount -o compress-force=zstd:3 "$loop" "$mnt"
btrfs subvolume create "$sysroot"
install -d "$sysroot/etc/dracut.conf.d"
printf '%s\n' 'hostonly="no"' 'hostonly_cmdline="no"' 'dracut_rescue_image="no"' >"$sysroot/etc/dracut.conf.d/99-borked.conf"

mapfile -t packages < <(grep -vE '^[[:space:]]*(#|$)' /src/packages/lock)
mapfile -t excludes < <(grep -vE '^[[:space:]]*(#|$)' /src/packages/exclude.list)
exclude_args=()
for name in "${excludes[@]}"; do
    exclude_args+=("--exclude=${name}")
done
rest=()
wine=()
for pkg in "${packages[@]}"; do
    case "$pkg" in
        wine-core-*|wine-filesystem-*) wine+=("$pkg") ;;
        *) rest+=("$pkg") ;;
    esac
done
# wine-filesystem requires wine-core, so a name exclude is what keeps
# dnf from pulling the broken scriptlet back into the main transaction.
hold_wine=(--exclude=wine-core --exclude=wine-filesystem)

# crypto-policies' %pre execs /bin/sh, and rpm only orders that after
# glibc when the package set happens to sort that way. A small first
# transaction puts glibc and bash down with nothing that runs /bin/sh.
# openssl-libs is what pulls crypto-policies in.
boot=()
for pkg in "${rest[@]}"; do
    case "$pkg" in
        filesystem-[0-9]*|bash-[0-9]*|glibc-[0-9]*) boot+=("$pkg") ;;
    esac
done
dnf_build -y \
    --installroot="$sysroot" \
    --use-host-config \
    --setopt=tsflags=nocontexts \
    "${exclude_args[@]}" \
    "${hold_wine[@]}" \
    --exclude=crypto-policies \
    --exclude=openssl-libs \
    --exclude=curl \
    install "${boot[@]}"
# With the identity packages excluded, dnf's empty-root setup installs
# generic-release, which conflicts with borked-release. Drop it.
for pkg in generic-release generic-release-common fedora-release-identity-basic; do
    if rpm --root "$sysroot" -q "$pkg" >/dev/null 2>&1; then
        rpm --root "$sysroot" -e --nodeps "$pkg"
    fi
done

dnf_build -y \
    --installroot="$sysroot" \
    --use-host-config \
    --setopt=tsflags=nocontexts \
    "${exclude_args[@]}" \
    "${hold_wine[@]}" \
    install "${rest[@]}"

# wine-core 11.20 registers its d3d8 DLL under the dxgi alternative name,
# and that non-zero scriptlet fails the whole transaction. The DLLs are
# already files in the package. Install without scripts, then point wine
# at wine64. wine32 stays available as its own binary.
if ((${#wine[@]} > 0)); then
    dnf_build -y \
        --installroot="$sysroot" \
        --use-host-config \
        --setopt=tsflags=nocontexts,noscripts \
        "${exclude_args[@]}" \
        install "${wine[@]}"
    chroot "$sysroot" /usr/bin/alternatives --install /usr/bin/wine wine /usr/bin/wine64 20
    chroot "$sysroot" /usr/bin/alternatives --install /usr/bin/wineserver wineserver /usr/bin/wineserver64 20
fi

variant="${BORKED_VARIANT:-Development}"
case "$variant" in
    COSMIC|cosmic) variant=COSMIC; variant_id=cosmic ;;
    *) variant=Development; variant_id=development ;;
esac
cat >"$sysroot/usr/lib/os-release" <<EOF
NAME="Borked"
VERSION="${RELEASE}"
ID=borked
ID_LIKE=fedora
VERSION_ID=${RELEASE}
PRETTY_NAME="Borked"
ANSI_COLOR="0;38;2;232;80;70"
CPE_NAME="cpe:/o:borked:borked:${RELEASE}"
HOME_URL="https://projectborked.com"
VARIANT="${variant}"
VARIANT_ID=${variant_id}
EOF
ln -sfn ../usr/lib/os-release "$sysroot/etc/os-release"
install_extra_repos "$sysroot"
cp /src/branding/issue "$sysroot/etc/issue"
cp /src/branding/issue "$sysroot/usr/lib/issue"
install -d "$sysroot/usr/share/backgrounds/borked"
cp /src/branding/wallpaper.png "$sysroot/usr/share/backgrounds/borked/default.png"
# cosmic-panel owns this file and ships Panel plus Dock. The top edge
# belongs to Quickshell. A later cosmic-panel update is put back by
# borked-defaults' file trigger.
panel_entries="$sysroot/usr/share/cosmic/com.system76.CosmicPanel/v1/entries"
if [[ ! -f "$panel_entries" ]]; then
    echo "cosmic-panel entries file is missing" >&2
    exit 1
fi
cp /src/branding/cosmic-panel-entries "$panel_entries"
# cosmic-bg ships this entry pointed at Fedora's default-dark wallpaper.
# The greeter reads it when the greeter user has no wallpaper of their own.
bgdir="$sysroot/usr/share/cosmic/com.system76.CosmicBackground/v1"
if [[ -d "$bgdir" ]]; then
    cat >"$bgdir/all" <<'EOF'
(
    output: "all",
    source: Path("/usr/share/backgrounds/borked/default.png"),
    filter_by_theme: false,
    rotation_frequency: 3600,
    filter_method: Lanczos,
    scaling_mode: Zoom,
    sampling_method: Alphanumeric,
)
EOF
fi
cp /src/packages/exclude.list "$sysroot/usr/share/borked/exclude.list"
printf '%s\n' 'LANG=en_US.UTF-8' >"$sysroot/etc/locale.conf"
: >"$sysroot/etc/machine-id"
rm -f "$sysroot/var/lib/dbus/machine-id"
if [[ -f "$sysroot/etc/resolv.conf" && ! -L "$sysroot/etc/resolv.conf" ]]; then
    rm -f "$sysroot/etc/resolv.conf"
fi
rm -rf "$sysroot/var/cache/libdnf5" "$sysroot/var/cache/dnf"
if [[ -d "$sysroot/var/log" ]]; then
    find "$sysroot/var/log" -type f -delete
else
    install -d "$sysroot/var/log"
fi

if ! grep -q '^SELINUX=enforcing$' "$sysroot/etc/selinux/config"; then
    echo "SELinux config is not enforcing" >&2
    exit 1
fi
grep -q '^ID=borked$' "$sysroot/etc/os-release"

systemctl --root="$sysroot" enable cosmic-greeter.service
systemctl --root="$sysroot" enable cosmic-greeter-daemon.service
systemctl --root="$sysroot" enable NetworkManager.service
systemctl --root="$sysroot" enable bluetooth.service
systemctl --root="$sysroot" disable NetworkManager-wait-online.service || true
systemctl --root="$sysroot" disable flatpak-add-fedora-repos.service || true
systemctl --root="$sysroot" set-default graphical.target

install -D -m 0644 /src/repos/flathub.flatpakrepo "$sysroot/usr/share/borked/flathub.flatpakrepo"
install -D -m 0644 /src/repos/cosmic.flatpakrepo "$sysroot/usr/share/borked/cosmic.flatpakrepo"
for fs in proc sys dev run; do
    mount --bind "/$fs" "$sysroot/$fs"
done
# Full Flathub, not Fedora's filtered remote, plus Pop's COSMIC remote.
# The flatpakrepo files carry the signing keys, so this does not depend on
# a second download of either key.
chroot "$sysroot" flatpak remote-add --if-not-exists --system flathub /usr/share/borked/flathub.flatpakrepo
chroot "$sysroot" flatpak remote-add --if-not-exists --system cosmic /usr/share/borked/cosmic.flatpakrepo
chroot "$sysroot" flatpak remotes --system --show-details | grep -q '^flathub'
chroot "$sysroot" flatpak remotes --system --show-details | grep -q '^cosmic'
awk '
    /^\[remote "flathub"\]$/ { remote = "flathub"; next }
    /^\[remote "cosmic"\]$/ { remote = "cosmic"; next }
    /^\[/ { remote = "" }
    remote == "flathub" && $0 == "url=https://dl.flathub.org/repo/" { flathub_url = 1 }
    remote == "flathub" && $0 == "gpg-verify=true" { flathub_gpg = 1 }
    remote == "cosmic" && $0 == "url=https://apt.pop-os.org/cosmic/" { cosmic_url = 1 }
    remote == "cosmic" && $0 == "gpg-verify=true" { cosmic_gpg = 1 }
    END { exit (flathub_url && flathub_gpg && cosmic_url && cosmic_gpg) ? 0 : 1 }
' "$sysroot/var/lib/flatpak/repo/config"
for kdir in "$sysroot"/lib/modules/*; do
    [[ -d "$kdir" ]] || continue
    kver="$(basename "$kdir")"
    chroot "$sysroot" dracut --force --no-hostonly "/boot/initramfs-${kver}.img" "$kver"
done
chroot "$sysroot" passwd -l root
umount "$sysroot/proc" "$sysroot/sys" "$sysroot/dev" "$sysroot/run"

dnf_build --installroot="$sysroot" --use-host-config clean all || true
btrfs filesystem sync "$mnt"
btrfs property set "$sysroot" ro true
install -d /src/out
rm -f /src/out/borked-root.btrfs.zst
btrfs send --compressed-data "$sysroot" | zstd -3 -T0 -f -o /src/out/borked-root.btrfs.zst
btrfs property set "$sysroot" ro false

stream_sha="$(sha256sum /src/out/borked-root.btrfs.zst | awk '{print $1}')"
lock_sha="$(sha256sum /src/packages/lock | awk '{print $1}')"
count="$(grep -Ecve '^[[:space:]]*(#|$)' /src/packages/lock || true)"
signed=0
if [[ -n "${BORKED_RELEASE_KEY:-}" ]]; then
    signed=1
fi
python3 - "$stream_sha" "$lock_sha" "$count" "$variant" "$signed" <<'PY'
import json, sys
from pathlib import Path
stream, lock, count, variant, signed = sys.argv[1:]
Path("/src/out/manifest.json").write_text(json.dumps({
    "fedora_release": int(open("/src/release/fedora").read()),
    "variant": variant,
    "package_count": int(count),
    "lock_sha256": lock,
    "stream_sha256": stream,
    "signed": signed == "1",
}, indent=2) + "\n")
PY
echo "stream sha256 ${stream_sha}"
