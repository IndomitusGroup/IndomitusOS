#!/bin/bash
# IndomitusOS image build script. Runs once, inside the container build.
set -ouex pipefail

# ---------------------------------------------------------------------------
# Settings. SIGNING_SCOPE must match where CI publishes the images:
# ghcr.io/<REPO_ORGANIZATION> from image-template.env, all lowercase
# (the build lowercases the address, and this must match it exactly). It covers every image
# in the organization (indomitusos and variants such as indomitusos-dell).
# ---------------------------------------------------------------------------
SIGNING_SCOPE="ghcr.io/indomitusgroup"
FEDORA_VERSION="${FEDORA_VERSION:-45}"
IMAGE_VARIANT="${IMAGE_VARIANT:-main}"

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
#   firewall-config: firewalld's settings app; IndomitusOS uses ufw + Gufw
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
dnf5 -y install \
    xed \
    xreader \
    pix \
    velocitty \
    xdg-desktop-portal-xapp

# Apps that Fedora doesn't package, built by IndomitusOS from source
# (build_files/packages/): Xviewer, Gufw, Mint's Calendar (clockenstein)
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
rpm -q xviewer gufw clockenstein python3-caldav indomitusos-welcome bibata-cursor-theme \
    webapp-manager bulky thingy sticky xepub superlight unfold indomitusos-backgrounds \
    hardened_malloc indomitusos-hardening indomitusos-updates

# hardened_malloc's package turns it on through /etc/ld.so.preload. Keep it
# off while the rest of this build runs (build machines have a low
# vm.max_map_count, which it needs raised). The Containerfile's last step
# puts it back.
test -s /etc/ld.so.preload
mv /etc/ld.so.preload /etc/ld.so.preload.indomitusos-build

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

# ---------------------------------------------------------------------------
# 3a. Firewall: ufw with the Gufw app, as on Linux Mint, in place of
#     Fedora's firewalld. On by default: incoming connections are refused,
#     outgoing are allowed. Users open ports in Gufw or with "sudo ufw allow".
# ---------------------------------------------------------------------------
# (Gufw itself is built from source and installed with the other local
# packages in section 2b.)
dnf5 -y install ufw
sed -i 's/^DEFAULT_INPUT_POLICY=.*/DEFAULT_INPUT_POLICY="DROP"/' /etc/default/ufw
sed -i 's/^DEFAULT_OUTPUT_POLICY=.*/DEFAULT_OUTPUT_POLICY="ACCEPT"/' /etc/default/ufw
sed -i 's/^DEFAULT_FORWARD_POLICY=.*/DEFAULT_FORWARD_POLICY="DROP"/' /etc/default/ufw
sed -i 's/^ENABLED=.*/ENABLED=yes/' /etc/ufw/ufw.conf
grep -q '^ENABLED=yes' /etc/ufw/ufw.conf
# Fedora's ufw allows SSH in from anywhere; IndomitusOS blocks it like any
# other incoming connection (users can allow it in Gufw).
python3 /ctx/scripts/ufw-drop-ssh-rule.py /etc/ufw/user.rules /etc/ufw/user6.rules
if grep -q 'dapp_SSH' /etc/ufw/user.rules /etc/ufw/user6.rules 2>/dev/null; then
    echo "ufw still allows SSH" >&2
    exit 1
fi
systemctl enable ufw.service
# Two firewalls managing the same rules would fight, so firewalld stays off.
# (The preset file in system_files/usr/lib/systemd/system-preset/ keeps
# systemd from switching it back on at first boot.)
if systemctl list-unit-files firewalld.service >/dev/null 2>&1; then
    systemctl disable firewalld.service
fi

# ---------------------------------------------------------------------------
# 3b. Firefox as a regular package rather than a Flatpak. Inside Flatpak,
#     Firefox can't use user namespaces, which weakens its own tab sandbox.
# ---------------------------------------------------------------------------
dnf5 -y install firefox

# Make it the default browser. Fedora has used both desktop file names.
FIREFOX_DESKTOP=""
for name in org.mozilla.firefox.desktop firefox.desktop; do
    if [[ -f "/usr/share/applications/${name}" ]]; then FIREFOX_DESKTOP="${name}"; break; fi
done
test -n "${FIREFOX_DESKTOP}"
cat > /usr/share/applications/mimeapps.list <<EOF
# IndomitusOS defaults; users can change them in System Settings > Preferred Applications.
[Default Applications]
x-scheme-handler/http=${FIREFOX_DESKTOP}
x-scheme-handler/https=${FIREFOX_DESKTOP}
text/html=${FIREFOX_DESKTOP}
application/xhtml+xml=${FIREFOX_DESKTOP}
EOF

# Pin Firefox (under its real launcher name) to new users' window list.
GWL_DEFAULTS=/etc/skel/.config/cinnamon/spices/grouped-window-list@cinnamon.org/2.json
sed -i "s/@FIREFOX_DESKTOP@/${FIREFOX_DESKTOP}/" "${GWL_DEFAULTS}"
grep -q "\"${FIREFOX_DESKTOP}\"" "${GWL_DEFAULTS}"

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
with open(path, "w") as f:
    cfg.write(f, space_around_delimiters=False)
PYEOF
cat /etc/lightdm/slick-greeter.conf
test -f /usr/share/backgrounds/indomitusos/IndomitusOS_1.jpg
systemctl set-default graphical.target

# ---------------------------------------------------------------------------
# 5. ClamAV: keep virus signatures up to date (on-demand scanning only;
#    no always-on clamd scanner by default, to keep the desktop light)
# ---------------------------------------------------------------------------
if grep -q '^Example' /etc/freshclam.conf 2>/dev/null; then
    sed -i 's/^Example/#Example/' /etc/freshclam.conf
fi
# /var isn't updated by image updates, so (re)create the signature folder at
# boot with whatever owner the Fedora package uses.
CLAM_OWNER="$(stat -c %U /var/lib/clamav 2>/dev/null || echo root)"
echo "d /var/lib/clamav 0755 ${CLAM_OWNER} ${CLAM_OWNER} -" \
    > /usr/lib/tmpfiles.d/indomitusos-clamav.conf
systemctl enable clamav-freshclam.service

# ---------------------------------------------------------------------------
# 6. Flathub and preinstalled Flatpaks (Bazaar), set up at boot once the
#    network is up. Unit in system_files/usr/lib/systemd/system/, app list in
#    system_files/usr/share/flatpak/preinstall.d/.
# ---------------------------------------------------------------------------
flatpak preinstall --help >/dev/null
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
# Firefox privacy policies. Firefox reads only one policies file and prefers
# /etc, so any policies Fedora ships with Firefox are merged in.
FF_DIST_POLICIES="$(ls /usr/lib64/firefox/distribution/policies.json 2>/dev/null || true)"
install -d /etc/firefox/policies
if [[ -n "${FF_DIST_POLICIES}" ]]; then
    jq -s '{policies: (.[0].policies + .[1].policies)}' \
        "${FF_DIST_POLICIES}" /usr/share/indomitusos/firefox-policies.json > /etc/firefox/policies/policies.json
else
    install -m0644 /usr/share/indomitusos/firefox-policies.json /etc/firefox/policies/policies.json
fi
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
            uupd.timer ublue-update.timer flatpak-system-update.timer; do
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
systemctl --global enable indomitusos-update-notifier.timer

# ---------------------------------------------------------------------------
# 7. Only accept updates signed with our cosign key
# ---------------------------------------------------------------------------
install -Dm0644 /ctx/cosign.pub /etc/pki/containers/indomitusos.pub

POLICY=/etc/containers/policy.json
test -f "${POLICY}"
jq --arg repo "${SIGNING_SCOPE}" \
   '.transports.docker[$repo] = [{
        "type": "sigstoreSigned",
        "keyPath": "/etc/pki/containers/indomitusos.pub",
        "signedIdentity": {"type": "matchRepository"}
    }]' "${POLICY}" > /tmp/policy.json
install -m0644 /tmp/policy.json "${POLICY}"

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
set_os_release PRETTY_NAME "IndomitusOS (Fedora ${FEDORA_VERSION})"
set_os_release VARIANT "IndomitusOS"
set_os_release VARIANT_ID "indomitusos"
set_os_release HOME_URL "https://indomitusgroup.com"
# Hostname used when the installer or user doesn't set one (Fedora's is "fedora").
set_os_release DEFAULT_HOSTNAME "indomitusos"

# ---------------------------------------------------------------------------
# 9. Hardware variants
# ---------------------------------------------------------------------------
case "${IMAGE_VARIANT}" in
    main) ;;
    dell) /ctx/variants/dell.sh ;;
    *) echo "Unknown IMAGE_VARIANT: ${IMAGE_VARIANT}" >&2; exit 1 ;;
esac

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
# recompiles on every run (slower, and it prints warnings, such as ufw's,
# that confuse Gufw). Hash-based bytecode that isn't rechecked is right for
# /usr, which never changes outside an image update.
python3 -m compileall -q -f -j 0 --invalidation-mode unchecked-hash \
    /usr/lib/python3*/site-packages /usr/lib64/python3*/site-packages \
    /usr/share/gufw /usr/share/clockenstein \
    /usr/lib/webapp-manager /usr/lib/bulky /usr/lib/thingy /usr/lib/sticky >/dev/null || true
python3 - <<'PYEOF'
import glob, importlib.util, sys
import ufw.common
pyc = importlib.util.cache_from_source(ufw.common.__file__)
flags = int.from_bytes(open(pyc, "rb").read()[4:8], "little")
print(f"{pyc}: flags={flags}")
sys.exit(0 if flags == 1 else "ufw bytecode is not unchecked-hash")
PYEOF

dnf5 clean all
# hardened_malloc is turned back on by the Containerfile's last step, after
# bootc's checks (see section 2b).
