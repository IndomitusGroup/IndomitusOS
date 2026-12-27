#!/bin/bash
# Makes the live installer ISO from a published image.
#
#   make-iso.sh NAME@sha256:DIGEST WORK-FOLDER OUTPUT.iso
#
# Runs as root, on a computer with podman, squashfs-tools, xorriso, mtools,
# dosfstools and isomd5sum. The layout of the ISO follows Fedora's own (lorax),
# and Titanoboa's idea of using a container's files as the live system.
set -euo pipefail

IMAGE="$1" WORK="$(realpath -m "$2")" OUTPUT="$(realpath -m "$3")"
HERE="$(cd "$(dirname "$0")" && pwd)"
NAME="${IMAGE%@*}"
[[ "${IMAGE}" == *@sha256:* ]] || { echo "The image has to be given with its digest" >&2; exit 1; }
RELEASE="$(sed -nE 's/^ARG FEDORA_VERSION="?([0-9]+).*/\1/p' "${HERE}/../Containerfile" | head -1)"
[[ -n "${RELEASE}" ]]
LABEL="IndomitusOS-${RELEASE}"
LIVE=localhost/indomitusos-live
# Podman, skopeo and bootc look here by themselves for images they may only read
STORE=usr/lib/containers/storage
mkdir -p "${WORK}"/{store,iso/LiveOS,iso/images/pxeboot,iso/EFI/BOOT,iso/boot/grub2} "$(dirname "${OUTPUT}")"

step() { printf '\n=== %s (%s)\n' "$*" "$(date +%T)"; df -h "${WORK}" | tail -n 1; }

step "The live system"
podman build --security-opt label=disable --build-arg "BASE=${IMAGE}" -t "${LIVE}" "${HERE}"

# The image that gets installed, exactly as it was published. IndomitusOS's own
# skopeo fetches it, so that the same version writes and reads the store, and
# checks its signature.
step "The image to install"
podman run --rm --privileged --security-opt label=disable -v "${WORK}/store:/store" "${IMAGE}" \
    skopeo copy "docker://${IMAGE}" "containers-storage:[overlay@/store+/run/store]${NAME}:latest"
stored="$(podman run --rm --privileged --security-opt label=disable -v "${WORK}/store:/store" "${IMAGE}" \
    skopeo inspect --no-tags --format '{{.Digest}}' "containers-storage:[overlay@/store+/run/store]${NAME}:latest")"
if [[ "${stored}" != "${IMAGE#*@}" ]]; then
    echo "The image on the ISO is ${stored}, not the published ${IMAGE#*@}" >&2
    exit 1
fi
# And the live system has to find it there, without being told where it is
found="$(podman run --rm --privileged --security-opt label=disable --tmpfs /var/lib/containers \
    -v "${WORK}/store:/${STORE}:ro" "${LIVE}" \
    skopeo inspect --no-tags --format '{{.Digest}}' "containers-storage:${NAME}:latest")"
if [[ "${found}" != "${IMAGE#*@}" ]]; then
    echo "The live system doesn't find the image to install: ${found}" >&2
    exit 1
fi

# Nearly every file is in there twice, as part of the live system and as part
# of the image to install. mksquashfs keeps only one copy of each.
step "One file with all of it"
container="$(podman create "${LIVE}")"
root="$(podman mount "${container}")"
# Podman leaves empty ones of its own here
ln -sfn ../run/systemd/resolve/stub-resolv.conf "${root}/etc/resolv.conf"
printf '127.0.0.1 localhost\n::1 localhost\n' > "${root}/etc/hosts"
[[ -s "${root}/etc/hostname" ]] || echo indomitusos > "${root}/etc/hostname"
[[ ! -L "${root}/${STORE}" ]] || unlink "${root}/${STORE}"
mkdir -p "${root}/${STORE}"
mount --bind "${WORK}/store" "${root}/${STORE}"
trap 'umount "${root}/${STORE}" 2>/dev/null || true' EXIT
mksquashfs "${root}" "${WORK}/iso/LiveOS/squashfs.img" -noappend -no-progress \
    -comp zstd -Xcompression-level 19 -b 1M -wildcards \
    -e 'proc/*' 'sys/*' 'dev/*' 'run/*' 'tmp/*' 'boot/*' 'sysroot/*' ostree iso-files .dockerenv
ls -lh "${WORK}/iso/LiveOS"

step "The files it starts from"
cp "${root}"/iso-files/pxeboot/{vmlinuz,initrd.img} "${WORK}/iso/images/pxeboot/"
cp "${root}/iso-files/eltorito.img" "${WORK}/iso/images/eltorito.img"
cp "${root}/iso-files/boot_hybrid.img" "${WORK}/boot_hybrid.img"
cp -R "${root}/iso-files/i386-pc" "${WORK}/iso/boot/grub2/i386-pc"
cp "${root}"/iso-files/EFI/* "${WORK}/iso/EFI/BOOT/"
umount "${root}/${STORE}"
trap - EXIT
podman umount "${container}" >/dev/null
podman rm "${container}" >/dev/null

"${HERE}/pack-iso.sh" "${WORK}" "${LABEL}" "${OUTPUT}"
step "Done"
ls -lh "${OUTPUT}"
