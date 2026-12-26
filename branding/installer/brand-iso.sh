#!/bin/bash
# Put IndomitusOS's look on the installer in a finished ISO.
#
# Anaconda (the installer) reads images/product.img from its boot media at
# start-up and lays its files over its own, so this replaces Fedora's
# sidebar logo and backgrounds, and sets ext4 as the default filesystem
# (99-indomitusos.conf), without rebuilding the installer. The ISO's
# boot setup (BIOS, UEFI, Secure Boot) is kept exactly as it was.
#
# With an image (NAME@sha256:...), it also puts exactly that one, as it was
# published, in place of the copy that's in the ISO. The ISO builder packs the
# image again. The content stays the same, but every part gets another checksum,
# so a new computer's first update would download the whole system.
#
# Usage: brand-iso.sh <install.iso> [IMAGE@DIGEST]   (the ISO is replaced in place)
set -euo pipefail

ISO="$1" IMAGE="${2:-}"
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

# From an ISO: the checksum of the image in it, and that of its configuration.
# The second one doesn't depend on how the image is packed.
image_in() {
    local folder
    folder="$(mktemp -d "${WORK}/look.XXXXXX")"
    xorriso -osirrox on -indev "$1" -extract_single /container/index.json "${folder}/index.json" 2>/dev/null
    local digest
    digest="$(jq -er 'select(.manifests | length == 1) | .manifests[0].digest' "${folder}/index.json")"
    xorriso -osirrox on -indev "$1" -extract_single "/container/blobs/sha256/${digest#sha256:}" "${folder}/manifest.json" 2>/dev/null
    echo "${digest} $(jq -er .config.digest "${folder}/manifest.json")"
}

SWAP=() INSECURE=()
[[ "${IMAGE}" != localhost:* ]] || INSECURE=(--src-tls-verify=false)      # for trying this script out
if [[ -n "${IMAGE}" ]]; then
    DIGEST="${IMAGE##*@}"
    [[ "${DIGEST}" =~ ^sha256:[0-9a-f]{64}$ ]]
    config=""
    read -r _packed config < <(image_in "${ISO}") || true
    skopeo copy --quiet --preserve-digests --remove-signatures "${INSECURE[@]}" "docker://${IMAGE}" "oci:${WORK}/container"
    published="$(jq -er .config.digest "${WORK}/container/blobs/sha256/${DIGEST#sha256:}")"
    if [[ -z "${config}" || "${config}" != "${published}" ]]; then
        echo "brand-iso: the ISO was made from another image (${config:-unknown}) than ${IMAGE} (${published})" >&2
        exit 1
    fi
    SWAP=(-rm_r /container -- -map "${WORK}/container" /container)
fi

xorriso -indev "${ISO}" -outdev "${WORK}/branded.iso" \
    -map "${WORK}/product.img" /images/product.img \
    "${SWAP[@]}" \
    -boot_image any replay
if [[ -n "${IMAGE}" ]]; then
    now=""
    read -r now _config < <(image_in "${WORK}/branded.iso") || true
    if [[ "${now}" != "${DIGEST}" ]]; then
        echo "brand-iso: the image in the ISO is ${now:-unknown} instead of ${DIGEST}" >&2
        exit 1
    fi
    echo "brand-iso: the ISO has the image as it was published, ${DIGEST}"
fi
mv "${WORK}/branded.iso" "${ISO}"

# Keep the installer's "check media" option working.
if command -v implantisomd5 >/dev/null; then
    implantisomd5 --force "${ISO}"
fi
echo "brand-iso: added installer branding to ${ISO}"
