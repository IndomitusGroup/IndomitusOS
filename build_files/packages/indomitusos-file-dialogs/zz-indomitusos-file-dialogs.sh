# Has GTK 3 apps load the module that keeps Save and Open dialogs from dropping
# a list of files over themselves, and puts their buttons at the bottom. To do without it, put this in ~/.bash_profile:
#   unset GTK3_MODULES
case ":${GTK3_MODULES-}:" in
    *:indomitusos-file-dialogs:*) ;;
    *) export GTK3_MODULES="${GTK3_MODULES:+${GTK3_MODULES}:}indomitusos-file-dialogs" ;;
esac
