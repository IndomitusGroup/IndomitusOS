#!/bin/bash
# Extra support for Dell laptops, part of the one image everyone uses:
#   - Broadcom ControlVault 3 Plus fingerprint reader (USB 0a5c:5865,
#     "Broadcom Corp. 58200"), as on the Latitude 7350
#   - a fix for unreliable Intel BE200 Wi-Fi in these laptops
# On other computers it does nothing: the driver only acts on that reader,
# and the two services below only start on Dell hardware.
#
# The fingerprint support has two parts:
#  1. libfprint-tod: the open-source fingerprint library with support for
#     vendor drivers. It has all of Fedora's own drivers too, so other
#     readers work as before. Built for Fedora in the COPR
#     https://copr.fedorainfracloud.org/coprs/grahamwhiteuk/libfprint-tod
#  2. Broadcom's proprietary driver, from one of:
#     - Dell's .deb placed in build_files/variants/dell-driver/, repackaged as
#       an RPM by deb2rpm.sh in a separate build stage (preferred), or
#     - the COPR's own repackaged driver, if no .deb is supplied.
set -ouex pipefail

COPR=grahamwhiteuk/libfprint-tod

shopt -s nullglob
driver_rpms=(/driver-rpms/*.rpm)
if (( ${#driver_rpms[@]} > 0 )); then
    echo "Using Dell's driver, repackaged from the .deb in build_files/variants/dell-driver/"
    DRIVER=("${driver_rpms[@]}")
else
    echo "No Dell .deb supplied; using the COPR's Broadcom driver"
    DRIVER=(libfprint-2-tod1-broadcom)
fi

# In one transaction, replacing Fedora's libfprint. The COPR is one person's
# project, so a problem there must not hold up everyone's security updates:
# the image is then built with Fedora's libfprint, and the boot test reports
# that the Dell driver is missing.
if dnf5 -y copr enable "${COPR}" \
        && dnf5 -y install --allowerasing libfprint-tod libfprint-tod-selinux \
            fprintd fprintd-pam "${DRIVER[@]}"; then
    FINGERPRINT=yes
else
    FINGERPRINT=no
    echo "::warning::The Broadcom fingerprint driver couldn't be installed. This image doesn't have it."
fi
# Don't leave the COPR enabled on installed systems; the image brings updates.
dnf5 -y copr disable "${COPR}" || rm -f /etc/yum.repos.d/*libfprint-tod*.repo
dnf5 -y install fprintd fprintd-pam
rpm -qa | grep -Ei 'fprint|broadcom' | sort

if [[ "${FINGERPRINT}" == yes ]]; then
    # Make sure the driver sits where this libfprint-tod build looks for it.
    LIBFPRINT="$(find /usr/lib64 -maxdepth 1 -name 'libfprint-2.so.*' -type f | head -n1)"
    TOD_DIRS="$(grep -aoE '/usr/lib[^[:space:][:cntrl:]]*/tod-1' "${LIBFPRINT}" | sort -u || true)"
    echo "libfprint-tod driver folder(s): ${TOD_DIRS:-not found in ${LIBFPRINT}}"
    if [[ -n "${TOD_DIRS}" ]] && ! grep -x '/usr/lib64/libfprint-2/tod-1' <<< "${TOD_DIRS}" >/dev/null; then
        echo "::warning::libfprint-tod looks for drivers in ${TOD_DIRS}, not /usr/lib64/libfprint-2/tod-1. Change the path in build_files/variants/dell-driver/deb2rpm.sh to match."
    fi
    ls -l /usr/lib64/libfprint-2/tod-1/
fi

# The driver loads sensor firmware from /var/lib/fprint/fw. Image updates
# never touch /var, so keep the firmware in /usr (updated with every image)
# and refresh /var/lib/fprint/fw from it at each boot, on Dell computers only.
# (The repackaged Dell driver already installs its firmware in /usr; the
# COPR driver installs it in /var, so move it.)
if [[ -d /var/lib/fprint/fw ]]; then
    mkdir -p /usr/share/indomitusos/fprint-fw
    cp -a /var/lib/fprint/fw/. /usr/share/indomitusos/fprint-fw/
    rm -rf /var/lib/fprint/fw
fi
if [[ -d /usr/share/indomitusos/fprint-fw ]]; then
    cat > /usr/lib/systemd/system/indomitusos-fprint-fw.service <<'UNIT'
[Unit]
Description=Refresh Broadcom fingerprint firmware from the OS image
Before=fprintd.service
ConditionPathIsDirectory=/usr/share/indomitusos/fprint-fw
ConditionFirmware=smbios-field(sys_vendor $= "Dell*")

[Service]
Type=oneshot
ExecStart=/usr/bin/mkdir -p /var/lib/fprint
ExecStart=/usr/bin/rm -rf /var/lib/fprint/fw
ExecStart=/usr/bin/cp -a /usr/share/indomitusos/fprint-fw /var/lib/fprint/fw
ExecStart=/usr/sbin/restorecon -RF /var/lib/fprint

[Install]
WantedBy=multi-user.target
UNIT
    systemctl enable indomitusos-fprint-fw.service
fi

# Optional fprintd overrides: *.conf files in
# build_files/variants/dell-driver/fprintd.service.d/. These apply on every
# computer, so only add one if the reader doesn't work without it.
dropins=(/ctx/variants/dell-driver/fprintd.service.d/*.conf)
if (( ${#dropins[@]} > 0 )); then
    install -d /usr/lib/systemd/system/fprintd.service.d
    install -m0644 "${dropins[@]}" /usr/lib/systemd/system/fprintd.service.d/
fi

# Allow fingerprint login and sudo, as Fedora does by default. Without a
# reader or an enrolled finger it's skipped. If this can't run during the
# build, run it once on the installed system instead.
authselect enable-feature with-fingerprint || \
    echo "NOTE: run 'sudo authselect enable-feature with-fingerprint' after install"

# ---------------------------------------------------------------------------
# Wi-Fi and Bluetooth: Intel BE200
# ---------------------------------------------------------------------------
# With power saving on, the BE200 in these laptops drops its Wi-Fi and
# Bluetooth connections. This turns it off, on Dell computers with that card
# only, so everyone else keeps the battery savings. (NetworkManager is what
# turns it on; the iwlwifi driver's own setting is off by default.)
cat > /usr/libexec/indomitusos-dell-wifi <<'SCRIPT'
#!/bin/bash
# See build_files/variants/dell.sh in the IndomitusOS repository.
for card in /sys/bus/pci/devices/*; do
    if [[ "$(<"${card}/vendor")" == 0x8086 && "$(<"${card}/device")" == 0x272b ]]; then
        mkdir -p /run/NetworkManager/conf.d
        printf '[connection]\n# 2 = off\nwifi.powersave=2\n' \
            > /run/NetworkManager/conf.d/70-indomitusos-dell-wifi.conf
        restorecon -R /run/NetworkManager
        echo "Intel BE200 found: Wi-Fi power saving is off"
        exit 0
    fi
done
echo "No Intel BE200; nothing to do"
SCRIPT
chmod 0755 /usr/libexec/indomitusos-dell-wifi
cat > /usr/lib/systemd/system/indomitusos-dell-wifi.service <<'UNIT'
[Unit]
Description=Turn off Wi-Fi power saving for the Intel BE200 in Dell laptops
Before=NetworkManager.service
ConditionFirmware=smbios-field(sys_vendor $= "Dell*")

[Service]
Type=oneshot
ExecStart=/usr/libexec/indomitusos-dell-wifi

[Install]
WantedBy=multi-user.target
UNIT
systemctl enable indomitusos-dell-wifi.service
