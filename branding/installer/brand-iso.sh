#!/bin/bash
# Put IndomitusOS's look on the installer in a finished ISO.
#
# Anaconda (the installer) reads images/product.img from its boot media at
# start-up and lays its files over its own, so this replaces Fedora's
# sidebar logo and backgrounds, and sets ext4 as the default filesystem
# (99-indomitusos.conf), without rebuilding the installer. The ISO's
# boot setup (BIOS, UEFI, Secure Boot) is kept exactly as it was.
#
# Usage: brand-iso.sh <install.iso>      (the ISO is replaced in place)
set -euo pipefail

ISO="$1"
HERE="$(cd "$(dirname "$0")" && pwd)"
WORK="$(mktemp -d)"
trap 'rm -rf "${WORK}"' EXIT

# The installer must keep its usual layout, with its files under /images.
if ! grep -q "/images/install.img" < <(xorriso -indev "${ISO}" -find /images -maxdepth 1 2>/dev/null); then
    echo "brand-iso: ${ISO} has no /images/install.img; not an installer layout this script knows" >&2
    exit 1
fi

# product.img: a gzipped cpio archive of the files to lay over the installer.
mkdir -p "${WORK}/root/usr/share/anaconda/pixmaps"
cp "${HERE}"/pixmaps/*.png "${WORK}/root/usr/share/anaconda/pixmaps/"
install -Dm0644 "${HERE}/99-indomitusos.conf" "${WORK}/root/etc/anaconda/conf.d/99-indomitusos.conf"
(cd "${WORK}/root" && find . | cpio --quiet -o -H newc | gzip -9) > "${WORK}/product.img"

xorriso -indev "${ISO}" -outdev "${WORK}/branded.iso" \
    -map "${WORK}/product.img" /images/product.img \
    -boot_image any replay
mv "${WORK}/branded.iso" "${ISO}"

# Keep the installer's "check media" option working.
if command -v implantisomd5 >/dev/null; then
    implantisomd5 --force "${ISO}"
fi
echo "brand-iso: added installer branding to ${ISO}"
