#!/bin/bash
# Publishes a tested image so that nobody is ever offered one that isn't signed.
#
#   1. push it under a name that nobody follows
#   2. sign exactly what was pushed
#   3. check that signature with cosign.pub, the key that computers check with
#   4. only then point the public names at it, "latest" last
#
# If this fails or is cancelled at any point, every public name still leads to
# a signed image: the one from before, or this one.
#
# Usage: publish.sh LOCAL-IMAGE REPOSITORY TAG...
#   needs COSIGN_PRIVATE_KEY; writes the digest to $GITHUB_OUTPUT
set -euo pipefail

IMAGE="$1" REPO="$2"; shift 2
KEY="$(cd "$(dirname "$0")/../.." && pwd)/cosign.pub"
CANDIDATE="build-${GITHUB_RUN_ID:-local}-${GITHUB_RUN_ATTEMPT:-1}"
WORK="$(mktemp -d)"
trap 'rm -rf "${WORK}"' EXIT
PUSH=() COPY=() LOOK=() SIGN=() CHECK=()
if [[ "${REPO}" == localhost:* ]]; then      # for trying this script out
    PUSH=(--tls-verify=false) COPY=(--src-tls-verify=false --dest-tls-verify=false) LOOK=(--tls-verify=false)
    SIGN=(--tlog-upload=false) CHECK=(--insecure-ignore-tlog=true)
fi
test -s "${KEY}"

# Registries have a bad moment now and then.
again() {
    local try
    for try in 1 2 3; do
        "$@" && return 0
        echo "Didn't work (${try}): $*" >&2
        sleep $((try * ${RETRY_WAIT:-15}))
    done
    return 1
}

again podman push "${PUSH[@]}" --digestfile="${WORK}/digest" "${IMAGE}" "docker://${REPO}:${CANDIDATE}"
DIGEST="$(< "${WORK}/digest")"
[[ "${DIGEST}" =~ ^sha256:[0-9a-f]{64}$ ]]
echo "Pushed ${CANDIDATE}: ${DIGEST}"

# The old bundle format, because what checks it on installed systems doesn't
# read the new one yet:
# https://github.com/containers/container-libs/issues/388
# https://github.com/coreos/rpm-ostree/issues/5509
again cosign sign -y --new-bundle-format=false --use-signing-config=false "${SIGN[@]}" \
    --key env://COSIGN_PRIVATE_KEY "${REPO}@${DIGEST}"
again cosign verify --new-bundle-format=false "${CHECK[@]}" --key "${KEY}" "${REPO}@${DIGEST}" >/dev/null
echo "Signed, and checked with cosign.pub"

LAST=()
for tag in "$@"; do
    if [[ "${tag}" == latest ]]; then LAST=(latest); continue; fi
    again skopeo copy --quiet --preserve-digests "${COPY[@]}" "docker://${REPO}@${DIGEST}" "docker://${REPO}:${tag}"
done
for tag in "${LAST[@]}"; do
    again skopeo copy --quiet --preserve-digests "${COPY[@]}" "docker://${REPO}@${DIGEST}" "docker://${REPO}:${tag}"
done
for tag in "$@"; do
    found="$(again skopeo inspect "${LOOK[@]}" --no-tags --format '{{.Digest}}' "docker://${REPO}:${tag}")"
    if [[ "${found}" != "${DIGEST}" ]]; then
        echo "::error::${tag} leads to ${found} instead of ${DIGEST}"
        exit 1
    fi
done
echo "Published as: $*"
if [[ -n "${GITHUB_OUTPUT:-}" ]]; then echo "digest=${DIGEST}" >> "${GITHUB_OUTPUT}"; fi
