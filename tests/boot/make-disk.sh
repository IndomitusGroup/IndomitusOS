#!/bin/bash
# Installs a locally built image to a virtual disk, as a real install would.
# Usage: make-disk.sh IMAGE:TAG DISK.raw   (needs sudo and podman)
set -euxo pipefail
IMAGE="$1"
DISK="$(realpath -m "$2")"
mkdir -p "$(dirname "${DISK}")"

# bootc installs from root's image storage; the build is in the user's.
if [[ "${UID}" -ne 0 ]]; then
    podman save --quiet "${IMAGE}" | sudo podman load --quiet
fi
truncate -s 24G "${DISK}"
sudo podman run --rm --privileged --pid=host --pull=never \
    --security-opt label=type:unconfined_t \
    -v /dev:/dev -v /var/lib/containers:/var/lib/containers \
    -v "$(dirname "${DISK}"):/output" \
    "localhost/${IMAGE#localhost/}" \
    bootc install to-disk --via-loopback --generic-image --skip-fetch-check \
    --filesystem ext4 --karg console=tty0 --karg console=ttyS0,115200 \
    "/output/$(basename "${DISK}")"
sudo chown "$(id -u):$(id -g)" "${DISK}"
# Free the space again; publishing uses the user's copy.
if [[ "${UID}" -ne 0 ]]; then
    sudo podman rmi --force "localhost/${IMAGE#localhost/}" >/dev/null
fi
df -h "$(dirname "${DISK}")"
