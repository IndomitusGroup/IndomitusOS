# Home folders really live in /var/home, and /home is a link to it. A terminal
# opened by its real path (/var/home/you) doesn't notice it's in your home
# folder, so the prompt spells it out instead of showing ~. Go to the same
# folder by its usual name. Interactive shells only; nothing else is affected.
case "$-" in
    *i*)
        case "${PWD-}/" in
            "/var${HOME:-/nonexistent}/"*)
                if [ "${PWD#/var}" -ef "${PWD}" ]; then
                    cd "${PWD#/var}" && unset OLDPWD
                fi ;;
        esac ;;
esac
