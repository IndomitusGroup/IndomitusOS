#!/bin/bash
# Compares an image that was just built with the published one. Writes what's
# new to the run's summary. If the nightly build ($DAILY is true) has nothing new at all, there's
# no reason to publish it: everyone would only be asked to restart for nothing.
#
# Usage: whats-new.sh LOCAL-IMAGE REPOSITORY TAG
#   $GITHUB_OUTPUT gets same=yes, with digest= of the published image, in that case.
#   If anything can't be found out, the new image just gets published.
set -euo pipefail

IMAGE="$1" REPO="$2" TAG="$3"
CHANGES="$(cd "$(dirname "$0")/../.." && pwd)/build_files/packages/indomitusos-updates/changes.py"
WORK="$(mktemp -d)"
trap 'rm -rf "${WORK}"' EXIT
SUMMARY="${GITHUB_STEP_SUMMARY:-/dev/null}"

podman run --rm --network=none --entrypoint cat "${IMAGE}" /usr/share/indomitusos/contents.json > "${WORK}/new"
if ! DIGEST="$(skopeo inspect --no-tags --format '{{.Digest}}' "docker://${REPO}:${TAG}")" ||
        ! skopeo inspect --config "docker://${REPO}@${DIGEST}" \
            | jq -r '.config.Labels["com.indomitusgroup.contents"] // ""' > "${WORK}/old"; then
    echo "There's no published image to compare with."
    exit 0
fi

CODE=0
python3 -B "${CHANGES}" --compare "${WORK}/old" "${WORK}/new" > "${WORK}/report" || CODE=$?
{ echo "### What's new"; echo; cat "${WORK}/report"; echo; } | tee -a "${SUMMARY}"
if [[ "${CODE}" -eq 3 && "${DAILY:-}" == true ]]; then
    echo "::notice title=Nothing new::This is the same as what's published, so it isn't published again."
    { echo "same=yes"; echo "digest=${DIGEST}"; } >> "${GITHUB_OUTPUT}"
fi
