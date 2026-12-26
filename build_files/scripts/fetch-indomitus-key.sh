#!/bin/bash
# Downloads Indomitus Group's package-signing key and writes it to $1, but only
# if it's the exact key below (published at https://indomitusgroup.com/repos).
# If the download server were ever compromised, a swapped key would stop the
# build here. Only this key is written out, whatever else the file contains.
#
# Usage: fetch-indomitus-key.sh OUTPUT-FILE [--armor]
# INDOMITUS_KEY_URL and INDOMITUS_KEY_FINGERPRINT get another key the same way
# (base.sh does, for the codecs).
# If the key is ever replaced, change the fingerprint here and on the website.
set -euo pipefail

FINGERPRINT="817084DF885BD9D0480E2E7FAA87C564CA01837C"
KEY_URL="${INDOMITUS_KEY_URL:-https://downloads.indomitusgroup.com/keys/indomitus.gpg.key}"
FINGERPRINT="${INDOMITUS_KEY_FINGERPRINT:-${FINGERPRINT}}"

OUT="$1"
ARMOR=()
[[ "${2:-}" == "--armor" ]] && ARMOR=(--armor)

WORK="$(mktemp -d)"
trap 'gpgconf --homedir "${WORK}/gnupg" --kill all 2>/dev/null || true; rm -rf "${WORK}"' EXIT
mkdir -m 0700 "${WORK}/gnupg"
GPG=(gpg --homedir "${WORK}/gnupg" --batch --quiet --no-tty)

curl -fsSL --retry 5 --retry-delay 3 --retry-all-errors -o "${WORK}/key" "${KEY_URL}"
"${GPG[@]}" --import "${WORK}/key"
if ! "${GPG[@]}" --with-colons --list-keys \
        | awk -F: '$1=="pub"{p=1} $1=="fpr"&&p{print $10; p=0}' | grep -x "${FINGERPRINT}" >/dev/null; then
    echo "The key at ${KEY_URL} isn't ${FINGERPRINT}. Stopping." >&2
    exit 1
fi
"${GPG[@]}" "${ARMOR[@]}" --export "${FINGERPRINT}" > "${OUT}"
test -s "${OUT}"
