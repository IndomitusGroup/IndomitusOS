# Micro is the default terminal editor; see /etc/profile.d/00-indomitusos-editor.sh.
if not set -q EDITOR; and test -x /usr/bin/micro
    set -gx EDITOR micro
end
