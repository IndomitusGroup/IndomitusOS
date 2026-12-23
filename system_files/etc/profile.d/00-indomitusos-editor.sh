# Micro is the default terminal editor (for git commit, systemctl edit and so
# on): it uses the usual shortcuts, such as Ctrl+S and Ctrl+C. To use another,
# set EDITOR in ~/.bash_profile, for example: export EDITOR=vim
# (Loaded before Fedora's nano-default-editor.sh, which keeps an EDITOR that's
# already set.)
if [ -z "${EDITOR-}" ] && [ -x /usr/bin/micro ]; then
    export EDITOR=micro
fi
