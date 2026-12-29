# IndomitusOS terminal help: package commands work in app boxes, and an
# unknown command gets a useful hint. (Named zz- to load after PackageKit's
# version, which offers to install packages the system can't accept.)
# Only for interactive bash and zsh; scripts aren't affected.
case "$-" in *i*) ;; *) return 0 2>/dev/null ;; esac

if [ -n "${BASH_VERSION-}${ZSH_VERSION-}" ] && [ -z "${CONTAINER_ID-}" ]; then
    # dnf exists on the system but can't install anything there.
    _indomitusos_dnf_in_box() {
        local arg
        for arg in "$@"; do     # options can come first: dnf -y install NAME
            case "$arg" in
                -*) ;;
                install|in|remove|rm|erase|upgrade|update|up) return 0 ;;
                *) return 1 ;;
            esac
        done
        return 1
    }
    dnf() {
        if [ "$(id -u)" -ne 0 ] && _indomitusos_dnf_in_box "$@"; then
            indomitusos-box dnf "$@"
        else
            command dnf "$@"
        fi
    }
    # Its other names
    dnf5() { dnf "$@"; }
    yum() { dnf "$@"; }

    # Adding packages to the system itself stops its updates, so it's locked
    # (/etc/rpm-ostreed.conf). rpm-ostree only says that it can't.
    # Returns whether to go on.
    _indomitusos_layering() {
        case "${1-} ${2-}" in "install "*|"override remove"|"override replace") ;; *) return 0 ;; esac
        case " $* " in *" --help "*|*" -h "*|*" --dry-run "*|*" -n "*) return 0 ;; esac
        if grep -qiE '^[[:space:]]*LockLayering[[:space:]]*=[[:space:]]*(true|yes|1)' /etc/rpm-ostreed.conf 2>/dev/null; then
            echo "Packages can't be added to the system itself: its updates, security fixes included, would stop." >&2
            echo "  For an app, look in Armory, in the menu." >&2
            echo "  For a program in the terminal: dnf install NAME" >&2
            echo "If it really has to be part of the system, /etc/rpm-ostreed.conf says how." >&2
            return 1
        fi
        echo "Note: with this, system updates no longer come by themselves. Get them often: sudo rpm-ostree upgrade" >&2
    }
    _indomitusos_sudo() {
        case "${1-}" in
            rpm-ostree)
                shift
                _indomitusos_layering "$@" || return 1
                set -- rpm-ostree "$@" ;;
            # As most guides have it. The box has its own sudo, so this one
            # doesn't need to ask for a password.
            dnf|dnf5|yum)
                if [ "$(id -u)" -ne 0 ] && _indomitusos_dnf_in_box "${@:2}"; then
                    shift
                    indomitusos-box dnf "$@"
                    return
                fi ;;
            apt|apt-get)
                if [ "$(id -u)" -ne 0 ]; then shift; indomitusos-box apt "$@"; return; fi ;;
        esac
        command sudo "$@"
    }
    _indomitusos_rpm_ostree() { _indomitusos_layering "$@" || return 1; command rpm-ostree "$@"; }
    # (In quotes, so that an alias named sudo doesn't get in the way, and other
    # shells don't trip over it. bash as "sh" doesn't allow such a name.)
    eval 'function sudo { _indomitusos_sudo "$@"; }'
    case ":${SHELLOPTS-}:" in *:posix:*) ;; *) eval 'function rpm-ostree { _indomitusos_rpm_ostree "$@"; }' ;; esac

    _indomitusos_not_found() {
        # Is it in one of the person's boxes? Then it runs there. The first
        # time also puts it in ~/.local/bin, so the next one doesn't come here.
        if /usr/libexec/indomitusos-have-box; then
            _indomitusos_command="$(indomitusos-box bring "$1")"
            case $? in
                0) shift; "$_indomitusos_command" "$@"; return ;;
                127) ;;             # not in a box either
                *) return 127 ;;    # it said why
            esac
        fi
        # The older name of apt, which many guides still use
        if [ "$1" = apt-get ]; then shift; indomitusos-box apt "$@"; return; fi
        printf '%s: command not found\n' "$1" >&2
        case "$1" in
            aptitude) echo "Use apt here instead: apt install NAME" >&2 ;;
            dpkg)     echo "To install a .deb file: indomitusos-box install FILE.deb" >&2 ;;
            pacman|zypper|apk) echo "Use dnf or apt here instead: dnf install NAME" >&2 ;;
            snap)     echo "IndomitusOS doesn't use snaps. Look for the app in Armory, in the menu." >&2 ;;
            *[!A-Za-z0-9._+-]*) ;;
            # What the Development tools box has (see boxes.json)
            node|npm|npx|corepack|cargo|rustc|rustup|gcc|g++|cc|c++|make|cmake|meson|ninja|gdb|pip|pip3|pkg-config)
                [ -t 2 ] || return 127
                if [ -e "${HOME}/.local/share/applications/indomitusos-box-development.desktop" ]; then
                    echo "Your Development tools box doesn't have it, or it only works in there: indomitusos-box terminal development" >&2
                else
                    echo "It comes with the Development tools box. To set that up: indomitusos-box create development" >&2
                fi
                echo "Or, to have just this one in every terminal: dnf install $1" >&2 ;;
            # dnf also finds packages by the name of a program in them.
            *)        [ -t 2 ] && echo "If it's a program you want, try: dnf install $1" >&2 ;;
        esac
        return 127
    }
    if [ -n "${BASH_VERSION-}" ]; then
        command_not_found_handle() { _indomitusos_not_found "$@"; }
    else
        command_not_found_handler() { _indomitusos_not_found "$@"; }
    fi
fi
