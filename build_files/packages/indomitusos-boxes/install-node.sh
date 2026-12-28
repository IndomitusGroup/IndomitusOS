#!/bin/sh
# Runs as root inside the Development box: installs the newest Node.js 24 from
# nodejs.org, or updates it. Debian 13 only has Node 20, which Node.js stopped
# supporting in 2026, and NodeSource's packages are signed with a key Debian
# 13 no longer accepts.
#
# With --check it changes nothing and prints 1 if there's a newer version,
# 0 if not. When Node 24 goes out of support, change MAJOR.
set -eu
MAJOR=24
DIST="${NODE_DIST:-https://nodejs.org/dist}/latest-v${MAJOR}.x"
# Who may sign a release (see nodejs-keys.txt). In a box, the system's own files
# are in /run/host.
KEYS="${NODE_KEYS:-/run/host/usr/share/indomitusos-boxes/nodejs-keys.gpg}"

case "$(uname -m)" in
    x86_64) arch=x64 ;;
    aarch64) arch=arm64 ;;
    *) echo "There's no Node.js download for $(uname -m)" >&2; exit 1 ;;
esac

sums="$(curl -fsSL --retry 3 "${DIST}/SHASUMS256.txt")"
line="$(printf '%s\n' "${sums}" | grep -E "  node-v${MAJOR}\.[0-9]+\.[0-9]+-linux-${arch}\.tar\.xz\$")"
file="${line##* }"
new="${file#node-}"; new="${new%-linux-*}"
current="$(/usr/local/bin/node --version 2>/dev/null || echo none)"

if [ "${1:-}" = --check ]; then
    if [ "${current}" = "${new}" ]; then echo 0; else echo 1; fi
    exit 0
fi
# npm comes with Node.js and is updated with it. Without this it keeps asking
# people to update it with a command that has no permission to.
NPMRC="${NPMRC:-/usr/local/etc/npmrc}"
if ! grep -qs '^update-notifier' "${NPMRC}"; then
    mkdir -p "$(dirname "${NPMRC}")"
    echo 'update-notifier=false' >> "${NPMRC}"
fi
if [ "${current}" = "${new}" ]; then
    echo "Node.js ${new} is up to date."
    exit 0
fi

work="$(mktemp -d)"
trap 'rm -rf "${work}"' EXIT
cd "${work}"
echo "Installing Node.js ${new}"
# The list of checksums has to be signed. It comes from the same place as the
# download, so on its own it only shows that nothing broke on the way.
command -v gpgv >/dev/null || { apt-get update -q; apt-get install -yq gpgv; }
printf '%s\n' "${sums}" > SHASUMS256.txt
curl -fsSL --retry 3 -o SHASUMS256.txt.sig "${DIST}/SHASUMS256.txt.sig"
if ! gpgv --keyring "${KEYS}" SHASUMS256.txt.sig SHASUMS256.txt; then
    echo "Node.js ${new} isn't signed by anyone IndomitusOS knows to make its releases, so it wasn't installed." >&2
    echo "If somebody new does now, the next system update brings their key." >&2
    exit 1
fi
curl -fsSL --retry 3 -o "${file}" "${DIST}/${file}"
printf '%s\n' "${line}" | sha256sum -c -
mkdir node
tar -xJf "${file}" -C node --strip-components=1 --no-same-owner
# npm is replaced whole, so no files of an older one stay behind. Packages
# installed with "npm install -g" are kept.
rm -rf /usr/local/lib/node_modules/npm
rm -f node/*.md node/LICENSE
cp -a node/. /usr/local/
/usr/local/bin/node --version
