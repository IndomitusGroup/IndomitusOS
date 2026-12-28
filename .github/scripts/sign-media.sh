#!/bin/bash
# Signs a finished ISO or VM disk, so that whoever downloads it can tell that it
# was made and tested here. Next to each file goes a description:
#   IndomitusOS-45-20261228-x86_64.iso.txt       its name and checksum, the
#       system image that's on it and the commit it was made from
#   IndomitusOS-45-20261228-x86_64.iso.txt.sig   the signature of that text,
#       made with the key that also signs the system's updates (cosign.pub)
#
# Usage: sign-media.sh FOLDER IMAGE@DIGEST
#   needs COSIGN_PRIVATE_KEY. To check a download, see "Checking a download" in
#   the README.
set -euo pipefail

FOLDER="$1" IMAGE="$2"
KEY="$(cd "$(dirname "$0")/../.." && pwd)/cosign.pub"
[[ "${IMAGE}" =~ @sha256:[0-9a-f]{64}$ ]]
test -s "${KEY}"

done=0
while IFS= read -r file; do
    cd "$(dirname "${file}")"
    name="$(basename "${file}")"
    sha256sum -c "${name}.sha256"        # still what was tested
    cat > "${name}.txt" <<EOF
file: ${name}
sha256: $(cut -d' ' -f1 "${name}.sha256")
system: ${IMAGE}
source: ${GITHUB_SERVER_URL:-https://github.com}/${GITHUB_REPOSITORY:-IndomitusGroup/IndomitusOS}/commit/${GITHUB_SHA:-unknown}
made: $(date -u +%Y-%m-%d) by ${GITHUB_SERVER_URL:-https://github.com}/${GITHUB_REPOSITORY:-IndomitusGroup/IndomitusOS}/actions/runs/${GITHUB_RUN_ID:-none}
EOF
    cosign sign-blob -y --key env://COSIGN_PRIVATE_KEY --new-bundle-format=false --use-signing-config=false \
        --tlog-upload=false --output-signature "${name}.txt.sig" "${name}.txt" >/dev/null
    # As in the README. If this doesn't work here, it wouldn't for anyone.
    base64 -d "${name}.txt.sig" > "${name}.tmp"
    openssl dgst -sha256 -verify "${KEY}" -signature "${name}.tmp" "${name}.txt"
    rm "${name}.tmp"
    cat "${name}.txt"
    done=1
done < <(find "$(realpath "${FOLDER}")" -type f \( -name '*.iso' -o -name '*.qcow2' \))
(( done )) || { echo "No ISO or disk in ${FOLDER}" >&2; exit 1; }
