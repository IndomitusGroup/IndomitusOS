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
#  2. Broadcom's proprietary driver and reader firmware, from the same COPR
#     (libfprint-2-tod1-broadcom-cv3plus; the package without "cv3plus" is for
#     older readers, 0a5c:5842 to 5845). To use a different version, put
#     Dell's .deb in build_files/variants/dell-driver/: deb2rpm.sh repackages
#     it as an RPM in a separate build stage, and it's used instead.
set -ouex pipefail

COPR=grahamwhiteuk/libfprint-tod

shopt -s nullglob
driver_rpms=(/driver-rpms/*.rpm)
if (( ${#driver_rpms[@]} > 0 )); then
    echo "Using Dell's driver, repackaged from the .deb in build_files/variants/dell-driver/"
    DRIVER=("${driver_rpms[@]}")
else
    echo "Using the COPR's Broadcom driver"
    DRIVER=(libfprint-2-tod1-broadcom-cv3plus)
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

# The driver updates the reader from the firmware in
# /var/lib/fprint/.broadcomCv3plusFW. Image updates never touch /var, so keep
# the firmware in /usr (updated with every image) and refresh the copy in
# /var from it at each boot, on Dell computers only. Enrolled fingerprints are
# left alone. (The repackaged Dell driver already has its firmware in /usr;
# the COPR's installs it in /var, so move it.)
FW=/usr/share/indomitusos/fprint-fw
if [[ -d /var/lib/fprint && -n "$(ls -A /var/lib/fprint)" ]]; then
    mkdir -p "${FW}"
    cp -a /var/lib/fprint/. "${FW}/"
    rm -rf /var/lib/fprint
fi
if [[ "${FINGERPRINT}" == yes && ! -d "${FW}/.broadcomCv3plusFW" ]]; then
    echo "::warning::The Broadcom driver has no firmware (.broadcomCv3plusFW), so the reader won't work."
fi
#
# The driver also writes status files to /run and /var/log, which fprintd isn't
# normally allowed to do, and fprintd has to stay running while the reader
# updates. The override for that loosens fprintd's restrictions, so the same
# boot step adds it in /run, and other computers never get it.
FPRINTD=/usr/libexec/fprintd
if [[ ! -x "${FPRINTD}" ]]; then
    echo "fprintd isn't at ${FPRINTD}; update the override in $0" >&2
    exit 1
fi
install -d /usr/share/indomitusos
cat > /usr/share/indomitusos/fprintd-broadcom.conf <<CONF
[Service]
ExecStart=
ExecStart=${FPRINTD} --no-timeout
ReadWritePaths=/run /var/log
CONF
cat > /usr/libexec/indomitusos-fprint-fw <<'SCRIPT'
#!/bin/bash
# Prepares fprintd for the Broadcom fingerprint reader in Dell laptops: adds
# its override and refreshes the reader firmware in /var from the OS image.
# See build_files/variants/dell.sh in the IndomitusOS repository.
set -euo pipefail

DROPIN=/run/systemd/system/fprintd.service.d
mkdir -p "${DROPIN}"
cp /usr/share/indomitusos/fprintd-broadcom.conf "${DROPIN}/20-indomitusos-broadcom.conf"
restorecon -R /run/systemd/system
systemctl daemon-reload

FROM=/usr/share/indomitusos/fprint-fw
TO=/var/lib/fprint
shopt -s nullglob dotglob
mkdir -p "${TO}"
for item in "${FROM}"/*; do
    copy="${TO}/${item##*/}"
    if ! diff -rq "${item}" "${copy}" >/dev/null 2>&1; then
        rm -rf "${copy}"
        cp -a "${item}" "${copy}"
        echo "Updated ${copy}"
    fi
done
restorecon -RF "${TO}"
SCRIPT
chmod 0755 /usr/libexec/indomitusos-fprint-fw
cat > /usr/lib/systemd/system/indomitusos-fprint-fw.service <<'UNIT'
[Unit]
Description=Prepare fprintd for the Broadcom fingerprint reader in Dell laptops
Before=fprintd.service
ConditionPathIsDirectory=/usr/share/indomitusos/fprint-fw
ConditionFirmware=smbios-field(sys_vendor $= "Dell*")

[Service]
Type=oneshot
ExecStart=/usr/libexec/indomitusos-fprint-fw

[Install]
WantedBy=multi-user.target
UNIT
systemctl enable indomitusos-fprint-fw.service

# The first start with newer firmware updates the reader before fprintd
# reports that it's ready, which can take minutes. systemd would stop it after
# 90 seconds, in the middle of the update; give it time instead. Has no effect
# otherwise.
install -d /usr/lib/systemd/system/fprintd.service.d
cat > /usr/lib/systemd/system/fprintd.service.d/10-indomitusos-firmware-update.conf <<'CONF'
[Service]
TimeoutStartSec=20min
CONF

# The driver's udev rules give this group access to the reader.
cat > /usr/lib/sysusers.d/indomitusos-controlvault.conf <<'CONF'
u broadcom-controlvault - "Broadcom ControlVault" - -
CONF

# Optional fprintd overrides: *.conf files in
# build_files/variants/dell-driver/fprintd.service.d/. The one the Broadcom
# driver needs is already added above. These apply on every computer.
dropins=(/ctx/variants/dell-driver/fprintd.service.d/*.conf)
if (( ${#dropins[@]} > 0 )); then
    install -d /usr/lib/systemd/system/fprintd.service.d
    install -m0644 "${dropins[@]}" /usr/lib/systemd/system/fprintd.service.d/
fi

# Signing in with a fingerprint, on any computer with a reader. Without one, or
# without a finger added in Fingerprints (Fingwit), it's skipped.
#
# Fedora's settings allow three tries of 30 seconds each. Cinnamon's lock screen
# hides the password box for as long, so do as Linux Mint does: one try, for 15
# seconds. Fedora's settings can't be changed in place, so make a copy with that
# difference. It's made again for each image, from Fedora's settings of the day.
PROFILE=/usr/share/authselect/vendor/indomitusos
read -ra current < <(authselect current --raw)      # the profile, and what's on in it
[[ "${current[0]}" == local ]]
authselect create-profile indomitusos --vendor --base-on=local
sed -Ei '/pam_fprintd\.so/s/pam_fprintd\.so[[:space:]]*/pam_fprintd.so max-tries=1 timeout=15 /' "${PROFILE}/system-auth"
grep -Eq '^auth[[:space:]]+sufficient[[:space:]]+pam_fprintd\.so max-tries=1 timeout=15 ' "${PROFILE}/system-auth"
sed -i '1s/.*/IndomitusOS: local users only/' "${PROFILE}/README"
authselect select indomitusos "${current[@]:1}" --force
authselect enable-feature with-fingerprint
authselect check
grep -Eq '^auth[[:space:]]+sufficient[[:space:]]+pam_fprintd\.so max-tries=1 timeout=15$' /etc/authselect/system-auth

# The login screen asks for the password the first time after each start, and
# takes a finger after that, until the computer is off or restarted. Whoever
# signs in there gets added to a list in /run, which starts out empty each time.
# (A finger doesn't unlock the saved passwords, so the first app that needs one
# asks. password-auth is the same as system-auth, without fingerprints.)
LIST=/run/indomitusos-password-logins
cat > /usr/libexec/indomitusos-password-login <<SCRIPT
#!/bin/bash
# Run by the login screen (/etc/pam.d/lightdm) when someone signs in: from now
# on, their finger is enough there, until the computer restarts. See
# build_files/variants/dell.sh in the IndomitusOS repository.
[[ "\${PAM_TYPE}" == open_session && "\${PAM_SERVICE}" == lightdm && -n "\${PAM_USER}" ]] || exit 0
umask 077
grep -qxFe "\${PAM_USER}" ${LIST} 2>/dev/null || printf '%s\n' "\${PAM_USER}" >> ${LIST}
SCRIPT
chmod 0755 /usr/libexec/indomitusos-password-login
LOGIN=/etc/pam.d/lightdm       # counts before the one in /usr/lib
[[ -e "${LOGIN}" ]] || LOGIN=/usr/lib/pam.d/lightdm
python3 - "${LOGIN}" "${LIST}" <<'PYEOF'
import re
import sys
path, users = sys.argv[1:]
text = open(path).read()
text, count = re.subn(r"^auth[ \t]+(?:substack|include)[ \t]+system-auth[ \t]*$", f"""\
# IndomitusOS: the password first, and a finger too once this person has signed
# in here since the computer started. On the list, it skips two lines.
auth        [success=2 default=ignore] pam_listfile.so item=user sense=allow file={users} onerr=fail quiet
auth        substack      password-auth
auth        [default=1]   pam_permit.so
auth        substack      system-auth""", text, flags=re.M)
if count != 1:
    sys.exit(f"{path} asks for the password in another way: see build_files/variants/dell.sh")
# Before pam_selinux, so that it runs with the login screen's own rights
text, count = re.subn(r"^session[ \t]", "session     optional      pam_exec.so quiet /usr/libexec/indomitusos-password-login\n\\g<0>",
                      text, count=1, flags=re.M)
if count != 1:
    sys.exit(f"{path} has no session rules")
open(path, "w").write(text)
PYEOF
cat "${LOGIN}"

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
