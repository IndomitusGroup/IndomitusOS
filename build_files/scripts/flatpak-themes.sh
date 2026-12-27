#!/bin/bash
# Lets Flatpak apps use the image's GTK 3 themes. They're told which theme was
# chosen, but can't see /usr/share/themes, so without this they get GTK's own
# look: other title bars and buttons, and no accent color.
#
# Flatpak offers apps any theme in /var/lib/flatpak/extension, which is linked
# to the image here, so the themes are updated with it. It shows an app only the
# folder of the theme itself. Fedora's Mint themes share files with links to
# each other, which would lead nowhere in there, so those get a copy without
# links. (Installed systems store files that are the same only once.)
#
#   flatpak-themes.sh [ROOT]
set -euo pipefail
ROOT="${1:-}"
COPIES=/usr/share/indomitusos/flatpak-themes
CONF="${ROOT}/usr/lib/tmpfiles.d/indomitusos-flatpak-themes.conf"
mkdir -p "${ROOT}${COPIES}" "$(dirname "${CONF}")"
echo "# Made by build_files/scripts/flatpak-themes.sh in the IndomitusOS repository" > "${CONF}"
count=0
for css in "${ROOT}"/usr/share/themes/*/gtk-3.0/gtk.css; do
    folder="$(dirname "${css}")"
    name="$(basename "$(dirname "${folder}")")"
    case "${name}" in
        Adwaita*|HighContrast*|Default|Emacs|Raleigh) continue ;;   # apps have these
        Indomitus-Classic) continue ;;                              # does it itself
        *[!A-Za-z0-9._-]*) echo "Skipping a theme with an unusual name: ${name}"; continue ;;
    esac
    from="/usr/share/themes/${name}/gtk-3.0"
    if [[ -n "$(find "${folder}" -type l -print -quit)" ]]; then
        cp -RL "${folder}" "${ROOT}${COPIES}/${name}"
        from="${COPIES}/${name}"
    fi
    test -s "${ROOT}${from}/gtk.css"
    echo "L+ /var/lib/flatpak/extension/org.gtk.Gtk3theme.${name}/x86_64/3.22 - - - - ${from}" >> "${CONF}"
    count=$((count + 1))
done
echo "Themes for Flatpak apps: ${count}"
(( count > 0 ))
