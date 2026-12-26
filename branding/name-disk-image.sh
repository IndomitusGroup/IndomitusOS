#!/bin/bash
# Give a finished ISO or VM disk a name that says what it is, and a checksum:
#   IndomitusOS-45-20261225-x86_64.iso        (.sha256 next to it)
# 45 is the Fedora release it's built on, the date is when its system image was
# built. That's not always today: the ISO holds the newest published image.
#
# Usage: name-disk-image.sh FOLDER IMAGE
set -euo pipefail

FOLDER="$1" IMAGE="$2"
HERE="$(cd "$(dirname "$0")/.." && pwd)"

RELEASE="$(sed -nE 's/^ARG FEDORA_VERSION="?([0-9]+).*/\1/p' "${HERE}/Containerfile" | head -1)"
test -n "${RELEASE}"
LABELS="$(skopeo inspect --no-tags "docker://${IMAGE}" | jq '.Labels // {}' || echo '{}')"
# latest.20261225-0e00755, or else 2026-12-25T10:05:00Z
DATE="$(jq -r '."org.opencontainers.image.version" // ""' <<< "${LABELS}" | grep -oE '20[0-9]{6}' | head -1 || true)"
[[ -n "${DATE}" ]] || DATE="$(jq -r '."org.opencontainers.image.created" // ""' <<< "${LABELS}" | cut -c1-10 | tr -d - \
    | grep -xE '20[0-9]{6}' || true)"
[[ -n "${DATE}" ]] || { DATE="$(date -u +%Y%m%d)"; echo "The image doesn't say when it was built; using today"; }

found=0
while IFS= read -r file; do
    name="IndomitusOS-${RELEASE}-${DATE}-$(uname -m).${file##*.}"
    mv "${file}" "$(dirname "${file}")/${name}"
    (cd "$(dirname "${file}")" && sha256sum "${name}" | tee "${name}.sha256")
    found=1
done < <(find "${FOLDER}" -type f \( -name '*.iso' -o -name '*.qcow2' \))
(( found )) || { echo "No ISO or disk in ${FOLDER}" >&2; exit 1; }
