#!/bin/bash
# IndomitusOS Dell variant: Broadcom ControlVault 3 Plus fingerprint reader
# (USB ID 0a5c:5865, "Broadcom Corp. 58200"), as on the Dell Latitude 7350.
#
# Two parts:
#  1. libfprint-tod: open-source libfprint with "Touch OEM Drivers" support,
#     built for Fedora in the grahamwhiteuk/libfprint-tod COPR:
#     https://copr.fedorainfracloud.org/coprs/grahamwhiteuk/libfprint-tod
#  2. Broadcom's proprietary driver, from one of:
#     - Dell's .deb placed in build_files/variants/dell-driver/, repackaged as
#       an RPM by deb2rpm.sh in a separate build stage (preferred), or
#     - the COPR's own repackaged driver, if no .deb is supplied.
set -ouex pipefail

dnf5 -y copr enable grahamwhiteuk/libfprint-tod

# Replace Fedora's libfprint with the TOD build.
dnf5 -y install --allowerasing libfprint-tod

shopt -s nullglob
driver_rpms=(/driver-rpms/*.rpm)
if (( ${#driver_rpms[@]} > 0 )); then
    echo "Using Dell's driver, repackaged from the .deb in build_files/variants/dell-driver/"
    dnf5 -y install "${driver_rpms[@]}" libfprint-tod-selinux fprintd fprintd-pam
else
    echo "No Dell .deb supplied; using the COPR's Broadcom driver"
    dnf5 -y install libfprint-2-tod1-broadcom libfprint-tod-selinux fprintd fprintd-pam
fi

# Don't leave the COPR enabled on installed systems; the image brings updates.
dnf5 -y copr disable grahamwhiteuk/libfprint-tod

rpm -qa | grep -Ei 'fprint|broadcom' | sort

# Make sure the driver sits where this libfprint-tod build looks for drivers.
LIBFPRINT="$(find /usr/lib64 -maxdepth 1 -name 'libfprint-2.so.*' -type f | head -n1)"
TOD_DIRS="$(grep -aoE '/usr/lib[^[:space:][:cntrl:]]*/tod-1' "${LIBFPRINT}" | sort -u || true)"
echo "libfprint-tod driver folder(s): ${TOD_DIRS:-not found in ${LIBFPRINT}}"
if [[ -n "${TOD_DIRS}" ]] && ! grep -qx '/usr/lib64/libfprint-2/tod-1' <<< "${TOD_DIRS}"; then
    echo "libfprint-tod looks for drivers in ${TOD_DIRS}, not /usr/lib64/libfprint-2/tod-1." >&2
    echo "Change the driver path in build_files/variants/dell-driver/deb2rpm.sh to match." >&2
    exit 1
fi
ls -l /usr/lib64/libfprint-2/tod-1/

# The driver loads sensor firmware from /var/lib/fprint/fw. Image updates
# never touch /var, so keep the firmware in /usr (updated with every image)
# and refresh /var/lib/fprint/fw from it at each boot.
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

# Optional fprintd overrides (e.g. a systemd drop-in that worked on LMDE):
# put *.conf files in build_files/variants/dell-driver/fprintd.service.d/
dropins=(/ctx/variants/dell-driver/fprintd.service.d/*.conf)
if (( ${#dropins[@]} > 0 )); then
    install -d /usr/lib/systemd/system/fprintd.service.d
    install -m0644 "${dropins[@]}" /usr/lib/systemd/system/fprintd.service.d/
fi

# Allow fingerprint login and sudo. If this can't run during the build,
# run it once on the installed system instead.
authselect enable-feature with-fingerprint || \
    echo "NOTE: run 'sudo authselect enable-feature with-fingerprint' after install"
