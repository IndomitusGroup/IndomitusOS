#!/bin/bash
# Runs inside the Flatpak build. Takes indiMailbox's released .deb apart and
# installs it under /app with the names Flatpak requires (everything named
# after the app ID). Stops if the .deb isn't laid out as expected.
set -euo pipefail
ID="${FLATPAK_ID:?}"
DEST="${FLATPAK_DEST:?}"

ar x "$1"
mkdir root
tar -xf data.tar.* -C root

one() { # one DESCRIPTION FILE... : exactly one existing file, or stop
    local what="$1"; shift
    if [[ $# -ne 1 || ! -f "$1" ]]; then
        echo "Expected one ${what} in the .deb, found: $*" >&2
        find root >&2
        exit 1
    fi
    echo "$1"
}
shopt -s nullglob
BIN="$(one program root/usr/bin/*)"
DESKTOP="$(one launcher root/usr/share/applications/*.desktop)"

install -Dm755 "${BIN}" "${DEST}/bin/indimailbox"

# Tauri looks for the app's own files in ../lib/<product name>.
for dir in root/usr/lib/*/; do
    mkdir -p "${DEST}/lib"
    cp -r "${dir%/}" "${DEST}/lib/"
done
find "${DEST}/lib" -maxdepth 2 \( -name 'LICENSE*' -o -name 'NOTICE*' -o -name 'THIRD-PARTY*' \) \
    -exec install -Dm644 -t "${DEST}/share/licenses/${ID}" {} +

# Launcher: same contents, with the command, icon and file name changed.
install -Dm644 "${DESKTOP}" "${DEST}/share/applications/${ID}.desktop"
sed -i -E \
    -e 's#^Exec=("[^"]*"|[^ ]*)#Exec=indimailbox#' \
    -e "s#^Icon=.*#Icon=${ID}#" \
    -e '/^TryExec=/d' \
    "${DEST}/share/applications/${ID}.desktop"
grep -q '^Exec=indimailbox' "${DEST}/share/applications/${ID}.desktop"

# Icons. (Tauri names the double-size one 256x256@2, which menus don't read.)
icons=0
for icon in root/usr/share/icons/hicolor/*/apps/*; do
    size="$(basename "$(dirname "$(dirname "${icon}")")")"
    size="${size%@*}"
    install -Dm644 "${icon}" "${DEST}/share/icons/hicolor/${size}/apps/${ID}.${icon##*.}"
    icons=$((icons + 1))
done
test "${icons}" -gt 0

install -Dm644 "${ID}.metainfo.xml" -t "${DEST}/share/metainfo"

# Every library must come from the GNOME runtime; stop now rather than ship
# an app that won't start.
if ldd "${DEST}/bin/indimailbox" | grep 'not found'; then
    echo "indiMailbox needs libraries the GNOME runtime doesn't have (above)." >&2
    exit 1
fi
