#!/bin/bash
# Turns Fedora's bare bootable image (quay.io/fedora/fedora-bootc) into a base
# for a desktop: newest packages and kernel, hardware support, networking,
# sound, printing, codecs, Flatpak and containers. Cinnamon and everything
# that makes it IndomitusOS comes after this, in build.sh.
#
# Most of it comes from Fedora's own package groups, so new hardware is covered
# without us keeping lists. Package names that Fedora has dropped or renamed
# are skipped; the checks at the end look for what has to work, and list
# everything that's missing at once.
set -euo pipefail

# Used at the end of the build to find the files the build made (boot-files.sh).
touch /tmp/indomitusos-build-start

section() { printf '\n=== %s ===\n' "$*"; }

HOOKS=/usr/lib/kernel/install.d
MODULES=/usr/lib/modules
KERNEL_PKGS=(kernel kernel-core kernel-modules kernel-modules-core kernel-modules-extra)

# Never wanted, whatever recommends them. Mostly the same list as Fedora's own
# Atomic desktops.
EXCLUDE=(
    # Cisco's patent-restricted H.264 plugins; the full ffmpeg covers it
    openh264 mozilla-openh264 gstreamer1-plugin-openh264
    # Edit boot entries, which is bootc's job here
    grubby sdubby
    # A whole virtual machine host
    qemu-kvm qemu-kvm-core qemu-device-display-virtio-gpu qemu-device-display-virtio-vga
    # Traditional updates and Fedora's own Flatpak and third-party repositories
    'PackageKit*' fedora-flathub-remote fedora-third-party
    hplip-gui
    # The full ffmpeg is installed instead (see the codecs section), and nano
    # is already Fedora's default editor here; the two can't be combined
    ffmpeg-free vim-default-editor
    # Makes a second, "rescue" kernel in /boot; bootc keeps the previous
    # version of the whole system instead
    dracut-config-rescue
    # Doesn't know newer processors and reports an error on them at every start;
    # the kernel logs hardware errors by itself
    mcelog
    # Can't be updated inside a container
    filesystem
)
NOT=()
for pkg in "${EXCLUDE[@]}"; do NOT+=("--exclude=${pkg}"); done

# --------------------------------------------------------------------------
section "Newest Fedora packages"
# --------------------------------------------------------------------------
# Some install scripts look for root's home folder, which is under /var.
mkdir -p /var/roothome /var/tmp
chmod 1777 /var/tmp

# A container can't run Fedora's usual "install a kernel" scripts. They're
# switched off until the kernel is in place; boot-files.sh makes the boot files
# at the end of the build.
for hook in 05-rpmostree.install 50-dracut.install; do
    [[ -e "${HOOKS}/${hook}" ]] || continue
    mv "${HOOKS}/${hook}" "${HOOKS}/${hook}.off"
    printf '#!/bin/sh\nexit 0\n' > "${HOOKS}/${hook}"
    chmod +x "${HOOKS}/${hook}"
done

kernels() { rpm -q --qf '%{EVR}.%{ARCH}\n' kernel-core | sort -V; }
before="$(kernels)"

# Fedora rebuilds this base daily, so there's usually little to do. It's here
# so that security fixes never depend on that: when Universal Blue retired our
# previous base, its kernel stayed the same for two weeks without any error.
#
# The bootloader is left alone: bootupd installs its files separately, and
# Fedora keeps those in step with the package when it builds the base.
dnf5 -y upgrade --refresh \
    --exclude='grub2*' --exclude='shim*' "${NOT[@]}"

# An image must have exactly one kernel. Fedora's image replaces the old one, but
# files made for it later (its initramfs, for one) stay behind. A plain Fedora
# setup would keep the old packages too, so both are cleaned up.
newest="$(kernels | tail -n 1)"
while read -r old; do
    [[ -n "${old}" && "${old}" != "${newest}" ]] || continue
    for pkg in "${KERNEL_PKGS[@]}"; do
        if rpm -q "${pkg}-${old}" >/dev/null; then rpm -e --nodeps "${pkg}-${old}"; fi
    done
done <<< "$(kernels)"
find "${MODULES}" -mindepth 1 -maxdepth 1 ! -name "${newest}" -printf 'Removing what is left of kernel %f\n' \
    -exec rm -rf {} +
if [[ ! -s "${MODULES}/${newest}/vmlinuz" ]]; then
    echo "Kernel ${newest} is installed, but its files are missing" >&2
    exit 1
fi
# Drivers for less common hardware, for exactly this kernel.
dnf5 -y install "kernel-modules-extra-${newest}" ||
    echo "::warning::No kernel-modules-extra for ${newest} yet; the next build adds it."
echo "Kernel: ${before//$'\n'/, } -> ${newest}"

for hook in 05-rpmostree.install 50-dracut.install; do
    if [[ -e "${HOOKS}/${hook}.off" ]]; then mv -f "${HOOKS}/${hook}.off" "${HOOKS}/${hook}"; fi
done

# --------------------------------------------------------------------------
section "Video and audio codecs"
# --------------------------------------------------------------------------
# Fedora leaves out H.264, H.265, AAC and hardware video decoding for legal
# reasons. As in Universal Blue's images, these come from negativo17's
# repository, which goes before Fedora's for packages that are in both. It's
# added first, so nothing has to be swapped later.
#
# Its key is pinned: if the site ever hands out another one, the build stops
# here. When negativo17 really changes it (this one is good until 2029), look
# at https://negativo17.org and change the fingerprint.
dnf5 -y install dnf5-plugins gnupg2
dnf5 config-manager addrepo --overwrite \
    --from-repofile="https://negativo17.org/repos/fedora-multimedia.repo"
MULTIMEDIA_KEY=/etc/pki/rpm-gpg/RPM-GPG-KEY-negativo17
INDOMITUS_KEY_URL="https://negativo17.org/repos/RPM-GPG-KEY-slaanesh" \
    INDOMITUS_KEY_FINGERPRINT="0C5D0F470484AE2FC40A9B6597F3008993E8909B" \
    /ctx/scripts/fetch-indomitus-key.sh "${MULTIMEDIA_KEY}" --armor
chmod 0644 "${MULTIMEDIA_KEY}"
dnf5 config-manager setopt fedora-multimedia.enabled=1 fedora-multimedia.priority=90 \
    fedora-multimedia.gpgcheck=1 "fedora-multimedia.gpgkey=file://${MULTIMEDIA_KEY}"
dnf5 -y install --allowerasing "${NOT[@]}" ffmpeg

# --------------------------------------------------------------------------
section "Hardware, networking, sound, printing and fonts"
# --------------------------------------------------------------------------
# Groups by what Fedora calls them; where a name has changed, the first one
# that exists is used.
mapfile -t available < <(dnf5 -q group list --hidden | awk 'NR > 1 { print $1 }')
WANTED=(
    core standard hardware-support multimedia fonts
    "base-x base-graphical"
    "printing print-client"
    networkmanager-submodules
    container-management
    guest-desktop-agents
    desktop-accessibility
)
groups=()
for names in "${WANTED[@]}"; do
    found=""
    for name in ${names}; do
        for id in "${available[@]}"; do
            if [[ "${id}" == "${name}" ]]; then found="${name}"; break 2; fi
        done
    done
    if [[ -n "${found}" ]]; then
        groups+=("@${found}")
    else
        echo "::warning::Fedora has no package group called: ${names// / or }"
    fi
done
echo "Groups: ${groups[*]}"
dnf5 -y install "${NOT[@]}" "${groups[@]}"

PACKAGES=(
    # Boot, power, firmware updates, memory
    plymouth plymouth-system-theme fwupd tuned tuned-ppd switcheroo-control
    upower zram-generator-defaults systemd-oomd-defaults systemd-container
    systemd-resolved chrony
    # Firmware that's in a package of its own; the group has the rest
    linux-firmware iwlwifi-mld-firmware
    # Languages
    glibc-all-langpacks langpacks-en
    # Networks and devices
    NetworkManager-wifi NetworkManager-wwan NetworkManager-bluetooth
    NetworkManager-adsl NetworkManager-ppp ModemManager wpa_supplicant
    mobile-broadband-provider-info wireguard-tools bluez avahi nss-mdns
    usbmuxd libimobiledevice-utils libratbag-ratbagd
    openrgb-udev-rules solaar-udev
    alsa-firmware libcamera libcamera-ipa libcamera-gstreamer libcamera-tools
    pipewire-plugin-libcamera
    # Security keys
    pam-u2f pamu2fcfg pam_yubico yubikey-manager gnupg2-scdaemon
    # Printers
    cups cups-browsed samba-client c2esp dymo-cups-drivers printer-driver-brlaser
    ptouch-driver splix
    # Graphics and sound
    xorg-x11-server-Xorg xorg-x11-server-Xwayland xorg-x11-drv-libinput
    xorg-x11-xauth xhost xinput mesa-dri-drivers mesa-vulkan-drivers libva-utils
    pipewire-alsa pipewire-pulseaudio pipewire-libs-extra wireplumber rtkit
    ffmpegthumbnailer libfdk-aac libva-intel-media-driver intel-vaapi-driver
    libheif heif-pixbuf-loader
    # Flatpak, containers, AppImages
    flatpak flatpak-spawn xdg-desktop-portal xdg-utils xdg-user-dirs
    podman buildah skopeo fuse fuse-overlayfs
    # Disks
    cryptsetup lvm2 btrfs-progs dosfstools exfatprogs ntfs-3g xfsprogs udisks2
    # Fonts for scripts the main fonts leave out
    google-noto-sans-cjk-fonts google-noto-sans-balinese-fonts
    google-noto-sans-egyptian-hieroglyphs-fonts google-noto-sans-javanese-fonts
    google-noto-sans-sundanese-fonts
    # Terminal
    bash-completion man-db ncurses gnupg2 openssl net-tools nvtop
    squashfs-tools tcpdump wl-clipboard zstd
    fedora-repos-archive
)
dnf5 -y install --skip-unavailable "${NOT[@]}" "${PACKAGES[@]}"
for pkg in "${PACKAGES[@]}"; do
    rpm -q --whatprovides "${pkg}" >/dev/null 2>&1 || echo "Not in Fedora, skipped: ${pkg}"
done

# Graphics packages that were in Fedora's base image already: change them to
# negativo17's, which can decode H.264 and H.265 in hardware.
dnf5 -y distro-sync --skip-unavailable --repo=fedora-multimedia \
    intel-gmmlib intel-mediasdk intel-vpl-gpu-rt libheif libva \
    libva-intel-media-driver mesa-dri-drivers mesa-filesystem mesa-libEGL \
    mesa-libGL mesa-libgbm mesa-va-drivers mesa-vulkan-drivers

# --------------------------------------------------------------------------
section "Settings"
# --------------------------------------------------------------------------
# Software installed by hand goes to /usr/local or /opt. /usr is read-only on
# an installed system, so both live in /var, as on Fedora's Atomic desktops.
if [[ -d /usr/local && ! -L /usr/local ]]; then
    # Indexes that install scripts make for every folder with apps, icons or
    # settings, even empty ones. Not anyone's files.
    find /usr/local -type f \( -name mimeinfo.cache -o -name icon-theme.cache \
        -o -name gschemas.compiled -o -name mime.cache -o -name ld.so.cache \) -print -delete
    if [[ -n "$(find /usr/local ! -type d -print -quit)" ]]; then
        echo "A package has put files in /usr/local, which users can't see:" >&2
        find /usr/local ! -type d >&2
        exit 1
    fi
    find /usr/local -depth -type d -exec rmdir {} +
    ln -s ../var/usrlocal /usr/local
fi
if [[ -d /opt && ! -L /opt ]]; then
    if ! rmdir /opt; then
        echo "A package has put files in /opt, which users can't see:" >&2
        find /opt -mindepth 1 -maxdepth 2 >&2
        exit 1
    fi
    ln -s var/opt /opt
fi
{
    echo "# Written by the image build (build_files/scripts/base.sh)."
    echo "d /var/opt 0755 root root -"
    for dir in "" /bin /etc /games /include /lib /lib64 /sbin /share /share/man /src; do
        echo "d /var/usrlocal${dir} 0755 root root -"
    done
} > /usr/lib/tmpfiles.d/indomitusos-usrlocal.conf

# Keep the system log across restarts.
install -d /usr/lib/systemd/journald.conf.d
printf '[Journal]\nStorage=persistent\n' > /usr/lib/systemd/journald.conf.d/10-persistent.conf

# Smaller, faster boot files.
install -d /usr/lib/dracut/dracut.conf.d
echo 'compress="zstd"' > /usr/lib/dracut/dracut.conf.d/90-indomitusos-compression.conf

# Accounts for system services, such as "lightdm", are made at boot when
# they're missing. systemd only looks when it thinks /usr has changed, which it
# can't tell on an image system, so a service added by an update would have no
# account. Look at every start; it takes a few milliseconds.
install -d /usr/lib/systemd/system/systemd-sysusers.service.d
printf '# IndomitusOS: see build_files/scripts/base.sh\n[Unit]\nConditionNeedsUpdate=\n' \
    > /usr/lib/systemd/system/systemd-sysusers.service.d/10-indomitusos-every-boot.conf

# How accounts sign in. The Dell support adds fingerprints to this.
#
# Part of the system's own accounts can be in /usr/lib/passwd, which is only
# read with "altfiles" in nsswitch.conf. On image systems, Fedora's authselect
# package always turns that on and has no option for it; ask for it only where
# there is one. (boot-files.sh checks the result.)
options="$(authselect list-features local)"
features=()
for feature in with-silent-lastlog with-mdns4 with-altfiles; do
    if grep -qx "${feature}" <<< "${options}"; then features+=("${feature}"); fi
done
if ! authselect current >/dev/null 2>&1; then
    authselect select local "${features[@]}" --force
else
    for feature in "${features[@]}"; do authselect enable-feature "${feature}"; done
fi
authselect current

# Fedora's base is made for servers, and lists failed services every time a
# terminal opens. On a desktop that's noise the user can't act on.
for pkg in console-login-helper-messages-profile console-login-helper-messages; do
    rpm -q "${pkg}" >/dev/null 2>&1 || continue
    if rpm -e --test "${pkg}"; then
        rpm -e "${pkg}"
    else
        echo "::warning::Keeping ${pkg}: other packages need it (see above)"
    fi
done

# Printing to printers shared by Windows computers.
if [[ -x /usr/libexec/samba/cups_backend_smb && ! -e /usr/lib/cups/backend/smb ]]; then
    ln -s /usr/libexec/samba/cups_backend_smb /usr/lib/cups/backend/smb
fi

# Add printers on the network by themselves, as on Linux Mint. Fedora's settings
# have cups-browsed look for nothing (BrowseRemoteProtocols none), and then it
# stops right after it starts. And unless told so, it only adds printers that
# other computers share. It doesn't listen for anything itself: it asks Avahi,
# which hears about printers only on networks where "Finding printers and other
# devices" is open on the Firewall page.
BROWSED=/etc/cups/cups-browsed.conf
sed -Ei 's/^[[:space:]]*(BrowseRemoteProtocols|BrowseProtocols|CreateIPPPrinterQueues)[[:space:]]/# (IndomitusOS: see the end) &/I' "${BROWSED}"
cat >> "${BROWSED}" <<'EOF'

# IndomitusOS: add printers on the network by themselves
BrowseRemoteProtocols dnssd
CreateIPPPrinterQueues All
EOF

for unit in NetworkManager.service systemd-resolved.service systemd-oomd.service \
        chronyd.service bluetooth.service cups.socket cups-browsed.service avahi-daemon.service \
        ModemManager.service tuned.service tuned-ppd.service \
        switcheroo-control.service fstrim.timer fwupd-refresh.timer \
        bootc-update-ca-trust.service bootc-update-crypto-policies.service; do
    [[ -e "/usr/lib/systemd/system/${unit}" ]] || continue
    systemctl enable "${unit}" || echo "::warning::Couldn't turn on ${unit}"
done
# Remote login is off until the user turns it on, and Fedora's own Flatpak
# repository isn't used (Flathub is set up by indomitusos-flathub.service).
# The preset file in system_files/ keeps them off at first boot.
for unit in sshd.service sshd.socket flatpak-add-fedora-repos.service; do
    if [[ -e "/usr/lib/systemd/system/${unit}" ]]; then systemctl disable "${unit}"; fi
done

# --------------------------------------------------------------------------
section "Checks"
# --------------------------------------------------------------------------
missing=()
need() { local what="$1"; shift; "$@" >/dev/null 2>&1 || missing+=("${what}"); }
has_file() { compgen -G "$1"; }
has_locale() { locale -a | grep -i "^$1"; }
has_firmware() { [[ -n "$(find /usr/lib/firmware/ -iname "$1" -print -quit)" ]]; }
has_bootloader() { has_file '/usr/lib/bootupd/updates/*' || has_file '/usr/lib/efi/*'; }
decodes() { ffmpeg -hide_banner -decoders 2>/dev/null | grep -E "^ [A-Z.]+ $1 " ; }

need "X server"                    command -v Xorg
need "Xwayland"                    command -v Xwayland
need "X input driver"              has_file '/usr/lib64/xorg/modules/input/libinput_drv.so'
need "3D graphics (Mesa)"          rpm -q mesa-dri-drivers
need "Vulkan drivers"              rpm -q mesa-vulkan-drivers
need "Wi-Fi in NetworkManager"     has_file '/usr/lib64/NetworkManager/*/libnm-device-plugin-wifi.so'
need "Wi-Fi security"              command -v wpa_supplicant
need "mobile broadband"            command -v ModemManager
need "Bluetooth"                   has_file '/usr/libexec/bluetooth/bluetoothd'
need "sound server"                command -v pipewire
need "sound session manager"       command -v wireplumber
need "PulseAudio support"          command -v pipewire-pulse
need "printing"                    command -v cupsd
need "network printer discovery"   command -v avahi-daemon
need "network printers by themselves" test -e /etc/systemd/system/multi-user.target.wants/cups-browsed.service
need "Intel Wi-Fi firmware"        has_firmware 'iwlwifi-*'
need "Intel BE200 Wi-Fi 7 firmware" has_firmware 'iwlwifi-gl-*'
need "Realtek firmware"            has_firmware 'rtl_nic'
need "Intel graphics firmware"     has_firmware 'i915'
need "AMD graphics firmware"       has_firmware 'amdgpu'
need "Nvidia graphics firmware"    has_firmware 'nvidia'
need "Intel sound firmware"        has_firmware 'sof*'
need "Intel processor updates"     has_firmware 'intel-ucode'
need "AMD processor updates"       has_firmware 'amd-ucode'
need "firmware updates (fwupd)"    command -v fwupdmgr
need "boot splash"                 command -v plymouth
need "power profiles"              command -v tuned-ppd
need "compressed swap (zram)"      has_file '/usr/lib/systemd/zram-generator.conf'
need "clock setting"               command -v chronyd
need "Flatpak"                     command -v flatpak
need "Podman"                      command -v podman
need "encrypted disks"             command -v cryptsetup
need "languages other than English" has_locale de_DE
need "Chinese, Japanese and Korean fonts" has_file '/usr/share/fonts/google-noto-sans-cjk*'
need "H.264 video"                 decodes h264
need "H.265 video"                 decodes hevc
need "AAC audio"                   decodes aac
need "bootloader"                  has_bootloader
need "SELinux policy"              has_file '/etc/selinux/targeted/policy/policy.*'

if (( ${#missing[@]} > 0 )); then
    printf '::error::Missing from the base: %s\n' "${missing[@]}" >&2
    exit 1
fi
echo "Everything is there. $(rpm -qa | wc -l) packages in the base."
