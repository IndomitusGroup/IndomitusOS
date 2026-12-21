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
# dnfdragora is a traditional package manager GUI; it doesn't work on an
# image-based system, so keep it out.
dnf5 -y install --exclude='dnfdragora*' \
    @cinnamon-desktop \
    lightdm \
    slick-greeter \
    slick-greeter-cinnamon

# ---------------------------------------------------------------------------
# 2b. Linux Mint's XApps
# ---------------------------------------------------------------------------
# The core apps and the XApp portal (which Flatpak apps use for file pickers
# and similar dialogs under Cinnamon) must be there; the build fails without them.
dnf5 -y install \
    xed \
    xreader \
    pix \
    xdg-desktop-portal-xapp

# Apps that Fedora doesn't package, built by IndomitusOS from source
# (build_files/packages/): Xviewer and Gufw. Development and debug
# packages are left out.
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
rpm -q xviewer gufw

# The rest are installed if Fedora packages them; newer XApps may not be in
# Fedora yet. The build log lists any that were skipped.
XAPPS_OPTIONAL=(
    xviewer-plugins xapp-symbolic-icons xapp-thumbnailers python3-xapp
    sticky thingy warpinator hypnotix webapp-manager bulky blueberry
    clockenstein xepub superlight unfold velocitty
    mint-y-icons mint-x-icons mint-themes
)
dnf5 -y install --skip-unavailable "${XAPPS_OPTIONAL[@]}"
for pkg in "${XAPPS_OPTIONAL[@]}"; do
    rpm -q "${pkg}" >/dev/null 2>&1 || echo "XApps: ${pkg} not available in Fedora, skipped"
done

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

# ---------------------------------------------------------------------------
# 4. Make the Cinnamon Wayland session the default and boot to the desktop
# ---------------------------------------------------------------------------
# The LightDM defaults live in system_files/etc/lightdm/lightdm.conf.d/.
test -f /usr/share/wayland-sessions/cinnamon-wayland.desktop
systemctl enable lightdm.service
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
dnf5 clean all
