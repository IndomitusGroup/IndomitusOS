# IndomitusOS terminal help: package commands work in app boxes, and an
# unknown command gets a useful hint. (Named zz- to load after PackageKit's
# version, which offers to install packages the system can't accept.)
# Only for interactive bash and zsh; scripts aren't affected.
case "$-" in *i*) ;; *) return 0 2>/dev/null ;; esac

if [ -n "${BASH_VERSION-}${ZSH_VERSION-}" ] && [ -z "${CONTAINER_ID-}" ]; then
    # dnf exists on the system but can't install anything there.
    dnf() {
        case "${1-}" in
            install|in|remove|rm|erase|upgrade|update|up)
                if [ "$(id -u)" -ne 0 ]; then indomitusos-box dnf "$@"; return; fi ;;
        esac
        command dnf "$@"
    }

    _indomitusos_not_found() {
        printf '%s: command not found\n' "$1" >&2
        case "$1" in
            apt-get|aptitude) echo "Use apt here instead: apt install NAME" >&2 ;;
            dpkg)     echo "To install a .deb file: indomitusos-box install FILE.deb" >&2 ;;
            yum)      echo "Use dnf here instead: dnf install NAME" >&2 ;;
            pacman|zypper|apk) echo "Use apt or dnf here instead: apt install NAME" >&2 ;;
            snap)     echo "IndomitusOS uses Flatpak apps: open Bazaar from the menu." >&2 ;;
            *[!A-Za-z0-9._+-]*) ;;
            *)        [ -t 2 ] && echo "If it's a program you want, try: apt install $1" >&2 ;;
        esac
        return 127
    }
    if [ -n "${BASH_VERSION-}" ]; then
        command_not_found_handle() { _indomitusos_not_found "$@"; }
    else
        command_not_found_handler() { _indomitusos_not_found "$@"; }
    fi
fi
