#!/bin/bash
# IndomitusOS image build script. Runs once, inside the container build.
set -ouex pipefail

# ---------------------------------------------------------------------------
# Settings. SIGNING_SCOPE must match where CI publishes the images:
# ghcr.io/<REPO_ORGANIZATION> from image-template.env, all lowercase
# (the build lowercases the address, and this must match it exactly). It covers every image
# in the organization (indomitusos and indomitusos-nvidia).
# ---------------------------------------------------------------------------
SIGNING_SCOPE="ghcr.io/indomitusgroup"
FEDORA_VERSION="${FEDORA_VERSION:-45}"

# ---------------------------------------------------------------------------
# 0. Everything a desktop needs below the desktop itself, on Fedora's bare
#    bootable image: newest packages and kernel, hardware support, networking,
#    sound, printing, codecs, Flatpak. First, so that it can't overwrite any of
#    our own files.
# ---------------------------------------------------------------------------
/ctx/scripts/base.sh

# ---------------------------------------------------------------------------
# 1. Config files from the repo's system_files/ folder
# ---------------------------------------------------------------------------
cp -avf /ctx/system_files/. /

# ---------------------------------------------------------------------------
# 2. Cinnamon desktop, LightDM and the Mint login screen (slick-greeter)
# ---------------------------------------------------------------------------
# Apps that Fedora's Cinnamon desktop group (or the base image) brings in
# but IndomitusOS doesn't ship. Add a package name here to drop it.
#   dnfdragora: a traditional package manager GUI; useless on an image system
#   firewall-config: firewalld's complicated settings app; Guardroom has a simple Firewall page
#   gnome-software: Armory is the app store here
#   PackageKit-command-not-found: offers to install packages, which can't work
#     on an image system; indomitusos-boxes has its own hint for this
#   gnome-calendar: replaced by Mint's Calendar (clockenstein, built below)
#   xawtv (old TV viewer), xfburn (disc burner), shotwell (photo manager;
#     Pix covers this)
#   gnome-terminal: replaced by Mint's terminal, Velocitty
#   Fedora's wallpapers: replaced by IndomitusOS's own (system_files/usr/share/backgrounds/indomitusos/);
#     the indomitusos-backgrounds package stands in for them where other packages require them
#   mpv, celluloid: replaced by the Celluloid Flatpak, which has full codec
#     support (Fedora's RPMs can't play many common formats, such as H.264)
UNWANTED_PKGS=(
    'dnfdragora*'
    thunderbird
    eom
    zoitechat
    pidgin
    firewall-config
    'gnome-software*'
    PackageKit-command-not-found
    gnome-calendar
    mpv
    celluloid
    xawtv
    xfburn
    shotwell
    'gnome-terminal*'
    'f??-backgrounds*'
    'desktop-backgrounds*'
    gnome-backgrounds
    'fedora-workstation-backgrounds'
)
EXCLUDES=()
for pkg in "${UNWANTED_PKGS[@]}"; do EXCLUDES+=("--exclude=${pkg}"); done

# indomitusos-backgrounds (built in build_files/packages/) goes in the same
# transaction: it provides the wallpaper package names Cinnamon and
# slick-greeter require, in place of Fedora's.
# (An older version of this repo put a real folder here, which stops the
# cinnamon package from installing; see WALLPAPER_LISTS below.)
rm -rf /usr/share/cinnamon-background-properties
BACKGROUNDS_RPM=(/local-rpms/indomitusos-backgrounds-*.rpm)
test -f "${BACKGROUNDS_RPM[0]}"
dnf5 -y install "${EXCLUDES[@]}" \
    "${BACKGROUNDS_RPM[@]}" \
    @cinnamon-desktop \
    lightdm \
    slick-greeter \
    slick-greeter-cinnamon \
    lightdm-settings

# List IndomitusOS's wallpapers in System Settings > Backgrounds. In Fedora's
# Cinnamon package this folder is a link to another one, so it can only be
# filled after Cinnamon is installed (creating it earlier breaks the install).
WALLPAPER_LISTS="$(readlink -m /usr/share/cinnamon-background-properties)"
install -Dm0644 /usr/share/indomitusos/wallpapers.xml "${WALLPAPER_LISTS}/indomitusos.xml"
test -f /usr/share/cinnamon-background-properties/indomitusos.xml
# Every wallpaper in the list has to be there.
python3 - <<'PYEOF'
import os, sys
import xml.etree.ElementTree as ET
names = [e.text for e in ET.parse("/usr/share/indomitusos/wallpapers.xml").iter("filename")]
missing = [n for n in names if not os.path.isfile(n)]
print(f"{len(names)} wallpapers listed")
sys.exit(f"missing wallpapers: {missing}" if missing or not names else 0)
PYEOF
python3 /ctx/scripts/name-wallpaper-collection.py

# Remove any that were already in the base image. (rpm -qa expands the
# wildcard entries into real package names.)
# A removal must never take anything else with it (dnf would silently remove
# whatever depends on the package), so each is checked with rpm first and
# the build stops if something still needs it.
for pkg in "${UNWANTED_PKGS[@]}"; do
    while read -r name; do
        [ -n "${name}" ] || continue
        if ! rpm -e --test "${name}"; then
            echo "Can't remove ${name}: other packages need it (see above)." >&2
            exit 1
        fi
        dnf5 -y remove "${name}"
    done < <(rpm -qa --qf '%{NAME}\n' "${pkg}")
done

# ---------------------------------------------------------------------------
# 2b. Linux Mint's XApps
# ---------------------------------------------------------------------------
# The core apps and the XApp portal (which Flatpak apps use for file pickers
# and similar dialogs under Cinnamon) must be there; the build fails without them.
XAPPS=(xed xreader velocitty xdg-desktop-portal-xapp)
dnf5 -y install "${XAPPS[@]}"
# dnf also accepts the name of a program, whatever package it's in: "pix" once
# brought in an unrelated KDE app. So check that these are the real packages.
rpm -q "${XAPPS[@]}"

# Apps that Fedora doesn't package, built by IndomitusOS from source
# (build_files/packages/): Xviewer, Pix, Mint's Calendar (clockenstein)
# with the three Python libraries it needs, Web Apps (webapp-manager), Bulky,
# Thingy, Sticky, Xepub, Superlight and Unfold. Development and debug packages
# are left out.
shopt -s nullglob
LOCAL_RPMS=()
for rpmfile in /local-rpms/*.rpm; do
    case "$(basename "${rpmfile}")" in
        *-devel-*|*-debuginfo-*|*-debugsource-*) ;;
        *) LOCAL_RPMS+=("${rpmfile}") ;;
    esac
done
shopt -u nullglob
test ${#LOCAL_RPMS[@]} -gt 0
dnf5 -y install "${LOCAL_RPMS[@]}"
rpm -q xviewer pix clockenstein python3-caldav indomitusos-welcome bibata-cursor-theme \
    webapp-manager bulky thingy sticky fingwit xepub superlight unfold indomitusos-backgrounds \
    hardened_malloc indomitusos-hardening indomitusos-updates indomitusos-boxes indomitusos-armory indomitus-classic-theme \
    indomitusos-logos indomitusos-guardroom indomitusos-file-dialogs indomitusos-layouts indomitusos-graphics
# indomitusos-logos took its place, so nothing shows Fedora's logo any more.
if rpm -qa --qf '%{NAME}\n' | grep -E '^(fedora|generic)-logos'; then
    echo "Fedora's logos are still in the image (see above)" >&2
    exit 1
fi

# Superlight replaces GNOME System Monitor, as in Linux Mint 27. Only removed
# if nothing else needs it.
if rpm -q gnome-system-monitor >/dev/null 2>&1; then
    if rpm -e --test gnome-system-monitor; then
        dnf5 -y remove gnome-system-monitor
    else
        echo "Keeping gnome-system-monitor: other packages need it (see above)"
    fi
fi

# Unfold replaces File Roller, also in Nemo's right-click menu, where there
# would otherwise be two sets of the same entries. The extension goes first,
# because it needs the app.
test -f /usr/share/nemo/actions/unfold-extract-here.nemo_action
test -f /usr/share/nemo/actions/unfold-compress.nemo_action
for pkg in nemo-fileroller file-roller-nautilus file-roller; do
    rpm -q "${pkg}" >/dev/null 2>&1 || continue
    if rpm -e --test "${pkg}"; then
        dnf5 -y remove "${pkg}"
    else
        echo "::warning::Keeping ${pkg}: other packages need it (see above)"
    fi
done
rpm -q unfold 7zip

# hardened_malloc is installed but off: with it loaded into every program,
# LightDM didn't start and the computer never reached the login screen.
# Don't turn it on by default again until a boot test passes with it.
if [[ -s /etc/ld.so.preload ]]; then
    echo "/etc/ld.so.preload must be empty" >&2
    exit 1
fi

# The rest are installed if Fedora packages them; newer XApps may not be in
# Fedora yet. The build log lists any that were skipped.
XAPPS_OPTIONAL=(
    xviewer-plugins xapp-symbolic-icons xapp-thumbnailers python3-xapp
    mint-x-icons
)
dnf5 -y install --skip-unavailable "${XAPPS_OPTIONAL[@]}"
for pkg in "${XAPPS_OPTIONAL[@]}"; do
    rpm -q "${pkg}" >/dev/null 2>&1 || echo "XApps: ${pkg} not available in Fedora, skipped"
done

# ---------------------------------------------------------------------------
# 2c. Linux Mint's look: Mint-Y themes and icons
# ---------------------------------------------------------------------------
# The defaults (Mint-Y-Dark-Teal with Mint-Y-Cyan icons) are set in
# system_files/usr/share/glib-2.0/schemas/zz-indomitusos.gschema.override.
# Fedora splits Linux Mint's theme source into several packages (Mint-Y is
# in mint-y-theme); install them all and check the variant IndomitusOS uses.
dnf5 -y install \
    mint-themes \
    mint-themes-gtk3 \
    mint-themes-gtk4 \
    mint-y-theme \
    cinnamon-themes \
    mint-y-icons
test -d /usr/share/themes/Mint-Y-Dark-Teal/gtk-3.0
test -d /usr/share/themes/Mint-Y-Dark-Teal/cinnamon
test -f /usr/share/icons/Mint-Y-Cyan/index.theme

# ---------------------------------------------------------------------------
# 3. Included tools
# ---------------------------------------------------------------------------
dnf5 -y install \
    fastfetch \
    btop \
    lynis \
    clamav \
    clamav-freshclam \
    distrobox \
    syncthing \
    git \
    jq

# Command-line tools people expect to find. More can be added with
# "apt install" or "dnf install" (see App boxes), except login shells, which
# have to be part of the system.
CLI_PKGS=(
    # Editors: Vim, Micro (the default, see /etc/profile.d/) and Nano
    vim-enhanced micro nano wl-clipboard xclip
    # Everyday
    tmux htop tree less file which bc pv bash-completion man-db man-pages
    ripgrep fd-find fzf bat
    # Downloads, copying and archives
    curl wget rsync zip unzip 7zip
    # Network
    bind-utils traceroute whois
    # Hardware, disks and troubleshooting
    inxi lshw pciutils usbutils lsof strace smartmontools nvme-cli
    exfatprogs ntfsprogs
    # Other shells (change with: chsh -s /usr/bin/zsh)
    zsh fish
)
dnf5 -y install "${CLI_PKGS[@]}"
for pkg in "${CLI_PKGS[@]}"; do
    rpm -q "${pkg}" >/dev/null 2>&1 || echo "Command-line tools: ${pkg} is provided by $(rpm -q --whatprovides "${pkg}" 2>&1 | head -n 1)"
done
for command in vim micro nano tmux htop tree rg fd fzf bat curl wget rsync zip unzip 7z \
        dig traceroute whois inxi lshw lspci lsusb lsof strace smartctl nvme zsh fish; do
    command -v "${command}" >/dev/null || { echo "Missing command: ${command}" >&2; exit 1; }
done
# Disk health checks on request (smartctl), without the background service.
systemctl disable smartd.service || true
# They belong in the terminal, not in the menu.
for entry in vim micro htop fish; do
    file="/usr/share/applications/${entry}.desktop"
    [[ -f "${file}" ]] || continue
    sed -i '/^NoDisplay=/d; s/^\[Desktop Entry\]$/&\nNoDisplay=true/' "${file}"
done

# App boxes (the indomitusos-boxes package, installed with the other local
# packages above): .deb and .rpm packages, apt and dnf, in Distrobox
# containers run by rootless Podman. podman-docker makes "docker" and
# "docker compose" work with Podman; the empty file silences its reminder.
dnf5 -y install podman podman-docker podman-compose
touch /etc/containers/nodocker
docker --version
systemctl --global enable indomitusos-boxes-check.timer indomitusos-boxes-tidy.service
# Makes the folders for a user's own menu entries at login (see user-tmpfiles.conf)
systemctl --global enable systemd-tmpfiles-setup.service
# Distrobox needs to find its commands from the exported menu entries.
test -x /usr/bin/distrobox-enter

# Armory's list of the apps in Fedora, Debian and Ubuntu, made in its own
# stage (see the Containerfile). The names below put it in a part of the update
# of its own, because it changes more often than what's around it.
if [[ -s /app-catalog/repos.json.gz ]]; then
    cp -R /app-catalog/repos.json.gz /app-catalog/icons /usr/share/indomitusos-armory/
    chmod -R u=rwX,go=rX /usr/share/indomitusos-armory
    dnf5 -y install attr
    setfattr -n user.component -v indomitusos-app-list /usr/share/indomitusos-armory/repos.json.gz
    setfattr -n user.update-interval -v daily /usr/share/indomitusos-armory/repos.json.gz
    find /usr/share/indomitusos-armory/icons -exec setfattr -n user.component -v indomitusos-app-icons {} +
    setfattr -n user.update-interval -v monthly /usr/share/indomitusos-armory/icons
fi
indomitusos-armory --stats || echo "::warning title=Armory::The app catalog can't be read"

# ---------------------------------------------------------------------------
# Password keyring
# ---------------------------------------------------------------------------
# Where apps keep passwords and sign-ins. Fedora's Cinnamon uses oo7, which the
# login unlocks (pam_oo7), but it still picks GNOME's old keyring if that's
# there. With both, the old one starts first, the login password never reaches
# the new one, and Flatpak apps that ask for a key freeze without a window
# (Mozilla VPN, for one). So there must be only one.
# seahorse is Passwords and Keys, the app to see what's stored. gcr remembers
# the passwords of SSH keys.
dnf5 -y install \
    oo7-daemon oo7-portal pam_oo7 seahorse gcr libsecret
for pkg in gnome-keyring-pam gnome-keyring; do
    rpm -q "${pkg}" >/dev/null 2>&1 || continue
    if rpm -e --test "${pkg}"; then
        dnf5 -y remove --no-autoremove "${pkg}"
        continue
    fi
    # Something needs the package, so keep it, but never let it start.
    echo "::warning title=Keyring::Something needs ${pkg}, so it's kept but switched off"
    rm -f /etc/xdg/autostart/gnome-keyring-*.desktop \
        /usr/share/xdg-desktop-portal/portals/gnome-keyring.portal
    grep -lE '^Exec=.*gnome-keyring-daemon' /usr/share/dbus-1/services/*.service | xargs -r rm -f
    systemctl --global mask gnome-keyring-daemon.service gnome-keyring-daemon.socket
done
systemctl --global enable oo7-daemon.service
rpm -q oo7-daemon oo7-portal pam_oo7 seahorse gcr
grep -q pam_oo7 /usr/lib/pam.d/lightdm /etc/pam.d/lightdm 2>/dev/null ||
    { echo "The login screen doesn't unlock the keyring" >&2; exit 1; }
# Which keyring Flatpak apps get under Cinnamon
PORTALS=/usr/share/xdg-desktop-portal/x-cinnamon-portals.conf
sed -i '/^org\.freedesktop\.impl\.portal\.Secret=/d' "${PORTALS}"
sed -i '/^\[preferred\]/a org.freedesktop.impl.portal.Secret=oo7-portal;' "${PORTALS}"
grep -qx 'org.freedesktop.impl.portal.Secret=oo7-portal;' "${PORTALS}"
test -f /usr/share/xdg-desktop-portal/portals/oo7-portal.portal

# ---------------------------------------------------------------------------
# 3a. Firewall: Fedora's firewalld. On by default: incoming connections are
#     refused, outgoing are allowed. Guardroom's Firewall page opens things.
# ---------------------------------------------------------------------------
dnf5 -y install firewalld
bash /ctx/scripts/firewall.sh /ctx/firewalld

# ---------------------------------------------------------------------------
# 3b. Firefox: Mozilla's own Flatpak, installed on first boot (see
#     /usr/share/flatpak/preinstall.d/). Updates reach it without a new image
#     or a restart, and it can't read the home folder. In exchange, Firefox's
#     tabs can't use user namespaces, one of the layers that separate them.
# ---------------------------------------------------------------------------
if rpm -q firefox >/dev/null 2>&1; then
    dnf5 -y remove firefox
fi
grep -q '^\[Flatpak Preinstall org.mozilla.firefox\]' /usr/share/flatpak/preinstall.d/*.preinstall

# Make it the default browser (this takes effect once it's installed).
cat > /usr/share/applications/mimeapps.list <<'EOF'
# IndomitusOS defaults; users can change them in System Settings > Preferred Applications.
[Default Applications]
x-scheme-handler/http=org.mozilla.firefox.desktop
x-scheme-handler/https=org.mozilla.firefox.desktop
text/html=org.mozilla.firefox.desktop
application/xhtml+xml=org.mozilla.firefox.desktop
EOF

# ---------------------------------------------------------------------------
# 3c. indiEdit: a Flatpak from Indomitus Group's repository, installed on first
#     boot like Firefox, so new versions don't take a new image or a restart.
#     It runs compilers, Git, debuggers and its terminal's shell outside its
#     sandbox. /usr/bin/indiedit (in system_files/) opens it from a terminal.
# ---------------------------------------------------------------------------
grep -q '^\[Flatpak Preinstall com.indomitusgroup.indiedit\]' /usr/share/flatpak/preinstall.d/*.preinstall
test -x /usr/bin/indiedit

# Double-clicking plain text and logs opens Xed, as on Linux Mint; source code
# and markup opens indiEdit. (Web pages stay with Firefox, set above.)
XED_DESKTOP="$(rpm -ql xed | grep '^/usr/share/applications/.*\.desktop$' | head -n 1)"
test -n "${XED_DESKTOP}"
# indiEdit isn't here yet, so this is the list from its launcher.
INDIEDIT_TYPES=(
    text/markdown text/x-markdown text/x-c text/x-csrc text/x-c++ text/x-c++src text/x-chdr text/x-java
    text/x-python text/x-python3 text/x-script.python text/x-rust application/x-shellscript text/x-shellscript
    text/x-ruby text/javascript application/javascript application/json text/css text/x-scss text/xml
    application/xml application/toml text/x-toml application/x-yaml text/x-yaml text/x-go text/x-php
    text/x-typescript application/typescript text/x-vue text/x-svelte text/x-lua text/x-perl text/x-diff
    text/x-patch text/x-makefile text/x-cmake text/x-meson
)
{
    echo "text/plain=$(basename "${XED_DESKTOP}")"
    echo "text/x-log=$(basename "${XED_DESKTOP}")"
    printf '%s=com.indomitusgroup.indiedit.desktop\n' "${INDIEDIT_TYPES[@]}"
    # Double-clicked pictures open in Xviewer, as on Linux Mint. Pix, for
    # organizing them, would otherwise get them too.
    sed -n 's/^MimeType=//p' /usr/share/applications/xviewer.desktop | tr ';' '\n' | sort -u \
        | grep '^image/' | sed 's/$/=xviewer.desktop/'
    # Packages open in the app box installer, not in an archive manager.
    for type in application/vnd.debian.binary-package application/x-deb application/x-debian-package \
            application/x-rpm application/x-redhat-package-manager; do
        echo "${type}=com.indomitusgroup.InstallPackage.desktop"
    done
    # "Install" on Flathub's website
    for type in application/vnd.flatpak.ref x-scheme-handler/flatpak+https x-scheme-handler/appstream; do
        echo "${type}=com.indomitusgroup.Armory.desktop"
    done
} >> /usr/share/applications/mimeapps.list

# ---------------------------------------------------------------------------
# 4. Make the Cinnamon Wayland session the default and boot to the desktop
# ---------------------------------------------------------------------------
# The LightDM defaults live in system_files/etc/lightdm/lightdm.conf.d/.
test -f /usr/share/wayland-sessions/cinnamon-wayland.desktop
systemctl enable lightdm.service

# Login screen look: same theme as the desktop. Set key by key, so anything
# else in Fedora's slick-greeter.conf (such as its background) is kept.
python3 - <<'PYEOF'
import configparser
path = "/etc/lightdm/slick-greeter.conf"
cfg = configparser.ConfigParser(interpolation=None)
cfg.optionxform = str
cfg.read(path)
if not cfg.has_section("Greeter"):
    cfg.add_section("Greeter")
cfg["Greeter"]["theme-name"] = "Mint-Y-Dark-Teal"
cfg["Greeter"]["icon-theme-name"] = "Mint-Y-Cyan"
cfg["Greeter"]["cursor-theme-name"] = "Bibata-Modern-Classic"
cfg["Greeter"]["background"] = "/usr/share/backgrounds/indomitusos/IndomitusOS_1.jpg"
# Fedora puts its own logo in the bottom left corner. The background has ours.
cfg["Greeter"]["logo"] = ""
with open(path, "w") as f:
    cfg.write(f, space_around_delimiters=False)
PYEOF
cat /etc/lightdm/slick-greeter.conf
test -f /usr/share/backgrounds/indomitusos/IndomitusOS_1.jpg
systemctl set-default graphical.target

# Automatic login to a Wayland desktop fails with LightDM 1.33.1: it gives the
# screen's name as /dev/tty/7, not /dev/tty7, and pam_selinux then refuses the
# login. "nottys" makes pam_selinux leave the screen's label alone, which only
# matters for text logins. (Logging in with a password isn't affected.)
AUTOLOGIN=/usr/lib/pam.d/lightdm-autologin
[[ -e "${AUTOLOGIN}" ]] || AUTOLOGIN=/etc/pam.d/lightdm-autologin
sed -Ei '/^session[[:space:]]+required[[:space:]]+pam_selinux\.so[[:space:]]+open/{/nottys/!s/$/ nottys/}' "${AUTOLOGIN}"
grep -Eq 'pam_selinux\.so[[:space:]]+open.* nottys' "${AUTOLOGIN}"

# ---------------------------------------------------------------------------
# 5. ClamAV: keep virus signatures up to date and scan on request.
#    There's no clamd, ClamAV's always-on scanner. Instead,
#    indomitusos-scan.socket (in system_files/) listens where apps look for it
#    and runs clamscan when an app, such as indiMailbox, sends it a file.
# ---------------------------------------------------------------------------
if grep -q '^Example' /etc/freshclam.conf 2>/dev/null; then
    sed -i 's/^Example/#Example/' /etc/freshclam.conf
fi
# /var isn't updated by image updates, so (re)create the signature folder at
# boot with whatever owner the Fedora package uses.
CLAM_OWNER="$(stat -c %U /var/lib/clamav 2>/dev/null || echo root)"
echo "d /var/lib/clamav 0755 ${CLAM_OWNER} ${CLAM_OWNER} -" \
    > /usr/lib/tmpfiles.d/indomitusos-clamav.conf
systemctl enable clamav-freshclam.service indomitusos-scan.socket
test -x /usr/bin/clamscan

# ---------------------------------------------------------------------------
# 6. Flathub and preinstalled Flatpaks, set up at boot once the network is
#    up. Unit in system_files/usr/lib/systemd/system/, app list in
#    system_files/usr/share/flatpak/preinstall.d/.
# ---------------------------------------------------------------------------
flatpak preinstall --help >/dev/null

# Contacts, one of them, only shows the contacts: Flathub's version has to ask
# evolution-data-server on the system for them. Accounts to sync with, such as
# Nextcloud, are added in System Settings > Online Accounts, which needs the
# second package. (Contacts' own button for that opens GNOME's settings.)
dnf5 -y install evolution-data-server gnome-online-accounts-gtk
rpm -q evolution-data-server gnome-online-accounts-gtk
for name in AddressBook10 Sources5; do      # the names that Flathub's version asks for
    [[ -e "/usr/share/dbus-1/services/org.gnome.evolution.dataserver.${name}.service" ]] \
        || echo "::warning::Contacts won't work: evolution-data-server has no ${name} (any more). See the manifest at https://github.com/flathub/org.gnome.Contacts"
done

# Indomitus Group's own Flatpak repository (indiEdit, indiMailbox and
# indiBudget; built from their own source repositories). Flatpak adds remotes
# listed in remotes.d by itself, once: if a user removes it, it stays removed.
# The signing key is built in, so apps from it are only accepted if they're
# signed with that key.
INDOMITUS_KEY=/tmp/indomitus-signing-key.asc
/ctx/scripts/fetch-indomitus-key.sh "${INDOMITUS_KEY}" --armor
mkdir -p /usr/share/flatpak/remotes.d
cat > /usr/share/flatpak/remotes.d/indomitus.flatpakrepo <<EOF
[Flatpak Repo]
Title=Indomitus Group
Comment=Apps from Indomitus Group
Homepage=https://indomitusgroup.com
Url=https://downloads.indomitusgroup.com/flatpak/
DefaultBranch=stable
GPGKey=$(gpg --dearmor < "${INDOMITUS_KEY}" | base64 -w0)
EOF
grep -Eq '^GPGKey=[A-Za-z0-9+/=]{200,}$' /usr/share/flatpak/remotes.d/indomitus.flatpakrepo
systemctl enable indomitusos-flathub.service

# ---------------------------------------------------------------------------
# 6a. Privacy: turn off rpm-ostree's weekly anonymous "countme" check-in,
#     which Fedora Atomic systems use to count installs.
# ---------------------------------------------------------------------------
if [[ -f /usr/lib/systemd/system/rpm-ostree-countme.timer ]]; then
    systemctl mask rpm-ostree-countme.timer
fi

# ---------------------------------------------------------------------------
# 6b. Swap: zram (Fedora's default, compressed swap in RAM) plus a 4 GiB
#     swap file at /var/swap/swapfile, created on first boot, used after zram.
#     No swap partition.
# ---------------------------------------------------------------------------
systemctl enable indomitusos-swapfile.service var-swap-swapfile.swap

# ---------------------------------------------------------------------------
# 6c. Hardening (indomitusos-hardening package; build_files/packages/)
#     Most settings are drop-in files the package installs under /usr/lib.
#     chrony and Firefox only read theirs from /etc, so they're copied here.
# ---------------------------------------------------------------------------
# Authenticated time (NTS) only.
install -m0644 /usr/share/indomitusos/chrony.conf /etc/chrony.conf
grep -q '^authselectmode require' /etc/chrony.conf
# Firefox privacy policies. The Flatpak can't read /etc; it looks for settings
# in a folder of Flatpak's, which tmpfiles.d/indomitusos-firefox.conf points
# at /etc/firefox, so they can still be changed there.
install -Dm0644 /usr/share/indomitusos/firefox-policies.json /etc/firefox/policies/policies.json
jq -e '.policies.DisableTelemetry == true' /etc/firefox/policies/policies.json
# USBGuard is installed for the opt-in strict level only.
systemctl disable usbguard.service 2>/dev/null || true

# ---------------------------------------------------------------------------
# 6d. Updates: notify by default; automatic downloads are opt-in
#     (indomitusos-updates package). Turn off every other automatic updater
#     the base image may carry. bootc's own timer would also reboot the
#     computer by itself, so it's masked.
# ---------------------------------------------------------------------------
for unit in bootc-fetch-apply-updates.timer rpm-ostreed-automatic.timer \
            flatpak-system-update.timer; do
    # (Checked by file: "systemctl cat" needs a running systemd.)
    if [[ -e "/usr/lib/systemd/system/${unit}" ]]; then
        systemctl disable "${unit}" || true
        echo "Turned off ${unit}"
    fi
done
systemctl mask bootc-fetch-apply-updates.timer
if [[ -e /usr/lib/systemd/user/flatpak-user-update.timer ]]; then
    systemctl --global disable flatpak-user-update.timer || true
fi
systemctl enable indomitusos-update-check.timer
systemctl --global enable indomitusos-update-notifier.timer indomitusos-update-notifier.path

# ---------------------------------------------------------------------------
# 7. Only accept updates signed with our cosign key
# ---------------------------------------------------------------------------
install -Dm0644 /ctx/cosign.pub /etc/pki/containers/indomitusos.pub

# The policy that says which signature an image needs. Fedora's own accepts
# anything by default, and with that bootc refuses to check signatures at all
# ("specifies a default of insecureAcceptAnything"), so no installed system
# could update. Here the default is to refuse, and each kind of source is then
# allowed by name: containers from anywhere (Podman, app boxes) work as usual,
# and only IndomitusOS images need our signature.
POLICY=/etc/containers/policy.json
FEDORA_POLICY="${POLICY}"
if [[ ! -f "${FEDORA_POLICY}" ]]; then
    FEDORA_POLICY=/usr/share/containers/policy.json     # since Fedora 45
fi
jq --arg repo "${SIGNING_SCOPE}" \
   '.default = [{"type": "reject"}]
    | reduce ("docker", "docker-daemon", "docker-archive", "containers-storage",
              "oci", "oci-archive", "dir", "atomic", "sif", "tarball") as $source
        (.; .transports[$source][""] = [{"type": "insecureAcceptAnything"}])
    | .transports.docker[$repo] = [{
        "type": "sigstoreSigned",
        "keyPath": "/etc/pki/containers/indomitusos.pub",
        "signedIdentity": {"type": "matchRepository"}
      }]' "${FEDORA_POLICY}" > /tmp/policy.json
install -Dm0644 /tmp/policy.json "${POLICY}"
jq -e --arg repo "${SIGNING_SCOPE}" \
   '.default == [{"type": "reject"}]
    and .transports.docker[$repo][0].type == "sigstoreSigned"
    and .transports.docker[""][0].type == "insecureAcceptAnything"' "${POLICY}" >/dev/null

mkdir -p /etc/containers/registries.d
cat > /etc/containers/registries.d/indomitusos.yaml <<EOF
docker:
  ${SIGNING_SCOPE}:
    use-sigstore-attachments: true
EOF

# ---------------------------------------------------------------------------
# 8. Branding. ID stays "fedora" for now so Fedora tooling keeps working;
#    VARIANT_ID identifies IndomitusOS.
# ---------------------------------------------------------------------------
set_os_release() {
    local key="$1" value="$2"
    if grep -q "^${key}=" /usr/lib/os-release; then
        sed -i "s|^${key}=.*|${key}=\"${value}\"|" /usr/lib/os-release
    else
        echo "${key}=\"${value}\"" >> /usr/lib/os-release
    fi
}
set_os_release NAME "IndomitusOS"
set_os_release LOGO "indomitusos-logo"
set_os_release PRETTY_NAME "IndomitusOS (Fedora ${FEDORA_VERSION})"
set_os_release VARIANT "IndomitusOS"
set_os_release VARIANT_ID "indomitusos"
set_os_release HOME_URL "https://indomitusgroup.com"
# Hostname used when the installer or user doesn't set one (Fedora's is "fedora").
set_os_release DEFAULT_HOSTNAME "indomitusos"

# ---------------------------------------------------------------------------
# 9. Hardware support
# ---------------------------------------------------------------------------
# Dell laptops: in every image. It only acts on the hardware it's for.
/ctx/variants/dell.sh
# Nvidia's own driver isn't here, but in an edition of its own, which is made
# from this image: Containerfile.nvidia and build_files/variants/nvidia/. What's
# here is the certificate that its drivers are signed with, so that it can be
# approved for Secure Boot before going there.
if [[ -s /ctx/variants/nvidia/driver-signing.der ]]; then
    install -Dm0644 /ctx/variants/nvidia/driver-signing.der /usr/share/indomitusos/driver-signing.der
else
    echo "::notice::No driver-signing.der yet, so Nvidia's own driver isn't offered"
fi

# ---------------------------------------------------------------------------
# Clean up
# ---------------------------------------------------------------------------
# Fail the build if anything later in this script pulled an unwanted app
# back in, rather than shipping it quietly.
leftover=()
for pkg in "${UNWANTED_PKGS[@]}"; do
    while read -r name; do
        [ -n "${name}" ] && leftover+=("${name}")
    done < <(rpm -qa --qf '%{NAME}\n' "${pkg}")
done
if (( ${#leftover[@]} > 0 )); then
    echo "Unwanted apps still installed: ${leftover[*]}" >&2
    exit 1
fi

# Folders packages keep under /var/cache and /var/log. The build has temporary
# storage over both, so they'd be missing from the image; create them at boot.
/ctx/scripts/package-var-dirs.sh > /tmp/indomitusos-package-dirs.conf
install -m 0644 /tmp/indomitusos-package-dirs.conf /usr/lib/tmpfiles.d/indomitusos-package-dirs.conf
echo "Folders created at boot:"
cat /usr/lib/tmpfiles.d/indomitusos-package-dirs.conf
# The login screen's is the one we know SELinux complains about.
systemd-tmpfiles --cat-config | grep '^d /var/cache/lightdm ' >/dev/null

# Apps pinned to the dock, and showing them once the Flatpaks are installed.
python3 /ctx/scripts/dock-defaults.py

# The Add Printer window froze when an HP printer on the network was chosen.
python3 /ctx/scripts/add-printer-window.py

# Links in the theme, icon and font folders have to work in app boxes too,
# which see those folders somewhere else. Without this, apps in a box look plain.
python3 /ctx/scripts/portable-theme-links.py
test -s /usr/share/themes/Mint-Y-Dark-Teal/gtk-3.0/gtk.css
if [[ -n "$(find /usr/share/themes /usr/share/icons -type l \
        \( -lname '/usr/share/themes/*' -o -lname '/usr/share/icons/*' \) -print -quit)" ]]; then
    echo "Some theme or icon links still lead to a fixed path" >&2
    exit 1
fi
# Flatpak apps can't see the themes at all by themselves.
/ctx/scripts/flatpak-themes.sh
grep -q 'Gtk3theme.Mint-Y-Dark-Teal/' /usr/lib/tmpfiles.d/indomitusos-flatpak-themes.conf

# Compile GSettings schemas so IndomitusOS's defaults
# (/usr/share/glib-2.0/schemas/zz-indomitusos.gschema.override) take effect.
glib-compile-schemas /usr/share/glib-2.0/schemas
# Pick up icons added by system_files (such as the menu's shield icon).
gtk-update-icon-cache --force /usr/share/icons/hicolor
gsettings_default="$(XDG_DATA_DIRS=/usr/share gsettings get org.cinnamon calendar-backend 2>/dev/null || true)"
echo "Cinnamon calendar backend default: ${gsettings_default:-unknown}"

# Python bytecode that stays valid on the installed system. The deployed
# image gives every file in /usr the same fixed timestamp, which makes
# Python's usual timestamp-checked bytecode look out of date, so Python
# recompiles on every run (slower). Hash-based bytecode that isn't rechecked is right for
# /usr, which never changes outside an image update.
python3 -m compileall -q -f -j 0 --invalidation-mode unchecked-hash \
    /usr/lib/python3*/site-packages /usr/lib64/python3*/site-packages \
    /usr/share/clockenstein \
    /usr/lib/webapp-manager /usr/lib/bulky /usr/lib/thingy /usr/lib/sticky >/dev/null || true
python3 - <<'PYEOF'
import glob, importlib.util, sys
import firewall.functions
pyc = importlib.util.cache_from_source(firewall.functions.__file__)
flags = int.from_bytes(open(pyc, "rb").read()[4:8], "little")
print(f"{pyc}: flags={flags}")
sys.exit(0 if flags == 1 else "firewalld's bytecode is not unchecked-hash")
PYEOF

# Keep a few harmless SELinux denials quiet that would show a notice each time
semodule -n -X 400 -i /usr/share/selinux/packages/indomitusos-quiet.cil
[[ "$(semodule -l)" == *indomitusos-quiet* ]]

# Nothing installed since may bring the old password keyring back.
if [[ -e /usr/share/xdg-desktop-portal/portals/gnome-keyring.portal ]]; then
    echo "gnome-keyring is back in the image; see \"Password keyring\" above" >&2
    exit 1
fi

# Remote login must be off in the image itself, not only on a fresh install. The
# preset turns it off the first time a system starts, which would hide it from
# the boot test, but an update copies what's enabled here to every computer.
for unit in sshd.service sshd.socket; do
    if [[ "$(systemctl is-enabled "${unit}" 2>/dev/null || true)" == enabled* ]]; then
        echo "::warning::${unit} was on in the image; turned it off"
        systemctl disable "${unit}"
    fi
    [[ "$(systemctl is-enabled "${unit}" 2>/dev/null || true)" != enabled* ]]
done

# Startup loops: services that wait for each other. systemd breaks one by
# dropping a service at random, so an image with a loop can start fine one day
# and without a login screen the next.
loops="$(systemd-analyze verify --man=no graphical.target 2>&1 | grep -i 'ordering cycle' || true)"
if [[ -n "${loops}" ]]; then
    echo "Services wait for each other in a loop:" >&2
    echo "${loops}" >&2
    exit 1
fi

# Which serious flaws this image has the fix for (build_files/security-notices.json).
# "just rechunk" copies the list into a label, where systems can read it before
# they download the image, and tell users why the update is urgent.
python3 /ctx/scripts/security-notices.py /ctx/security-notices.json \
    /usr/share/indomitusos/security-notices.json

# What's in this image, for computers that compare it with what they run and for
# telling whether there's anything new at all. "just rechunk" copies this into a
# label, too. Comes after everything that installs packages.
python3 -B /usr/share/indomitusos-updates/changes.py --describe /ctx /usr/share/indomitusos/contents.json
[[ "$(jq '.packages | length' /usr/share/indomitusos/contents.json)" -gt 500 ]]
echo "Packages with a security fix: $(jq '[.packages[] | select(.[2] != "")] | length' /usr/share/indomitusos/contents.json)"

# The files the computer starts from.
/ctx/scripts/boot-files.sh

dnf5 clean all
