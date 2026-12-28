#!/bin/bash
# Turns IndomitusOS into the live system on the installer ISO. Runs inside the
# container build (see Containerfile). Nothing here reaches installed systems.
set -euxo pipefail
FILES=/tmp/live/files
BOOT=/iso-files         # what make-iso.sh takes out, for the ISO's own boot files

# Folders that a running system would have made under /var
mkdir -p "$(realpath -m /root)" "$(realpath -m /home)" /var/lib/rpm-state /var/lib/containers

# --- The installer ----------------------------------------------------------
# firefox: the installer's pages are shown in it, in a window of their own.
# (Installed systems have Mozilla's Flatpak.) xhost: lets the installer, which
# runs as administrator, use the live user's screen.
dnf5 -y install anaconda-live anaconda-webui firefox zenity gparted jq \
    /usr/bin/{xhost,desktop-file-edit,gtk-update-icon-cache} \
    libblockdev-{btrfs,lvm,dm,crypto} udisks2-btrfs
test -e /usr/share/cockpit/anaconda-webui
test -x /usr/bin/liveinst
test -e /usr/share/xsessions/cinnamon.desktop

cp -R "${FILES}/." /
chmod 0440 /etc/sudoers.d/liveuser
chmod 0755 /usr/bin/indomitusos-live-greeting /usr/libexec/indomitusos-installer-efi

# The installer calls the system what this file says.
echo "IndomitusOS release $(. /etc/os-release; echo "${VERSION_ID}")" > /tmp/system-release
cat /tmp/system-release > "$(realpath /etc/system-release)"

# The shield, next to the installer's title and for its window and icons
for brand in fedora-indomitusos fedora; do
    mkdir -p "/usr/share/cockpit/branding/${brand}"
    cp /usr/share/icons/hicolor/256x256/apps/indomitusos-logo.png "/usr/share/cockpit/branding/${brand}/logo.png"
    [[ "${brand}" == fedora-indomitusos ]] \
        || cp /usr/share/cockpit/branding/{fedora-indomitusos,fedora}/branding.css
done
for name in org.fedoraproject.AnacondaInstaller com.indomitusgroup.Installer; do
    install -Dm0644 /usr/share/icons/hicolor/256x256/apps/indomitusos-logo.png \
        "/usr/share/icons/hicolor/256x256/apps/${name}.png"
done
find /usr/share/icons/hicolor -name 'org.fedoraproject.AnacondaInstaller*.svg' -delete
gtk-update-icon-cache -q -f /usr/share/icons/hicolor || true

# The settings in anaconda/profile.d only count if they match this system.
( . /etc/os-release
  grep -qx "os_id = ${ID}" /etc/anaconda/profile.d/indomitusos.conf
  grep -qx "variant_id = ${VARIANT_ID}" /etc/anaconda/profile.d/indomitusos.conf )

# Fedora's 2 GiB for /boot, which has no setting, is made for ordinary systems.
# Each version of this one keeps about 300 MB there; there can be three of them
# during an update, and more if someone pins some or has larger drivers in it.
# It can't grow later, so 5 GiB: room for fifteen or so.
PLATFORM="$(find /usr/lib64/python3.* /usr/lib/python3.* -path '*/pyanaconda/modules/storage/platform.py' 2>/dev/null | head -n 1)"
python3 - "${PLATFORM}" <<'PYEOF'
import importlib.machinery
import importlib.util
import py_compile
import re
import sys
import types
path = sys.argv[1]


def size_in_use():
    """The size in what Python runs. That's the compiled copy in __pycache__,
    if it takes it for current, and not what the file says."""
    def inside(code, name):
        return next(c for c in code.co_consts if isinstance(c, types.CodeType) and c.co_name == name)
    code = importlib.machinery.SourceFileLoader("platform_to_check", path).get_code("platform_to_check")
    code = inside(inside(code, "Platform"), "_boot_partition")
    return next(c for c in code.co_consts if isinstance(c, str) and re.fullmatch(r"\d+ ?GiB", c))


text = open(path).read()
# The one that computers with BIOS and UEFI use; other platforms have their own
text, count = re.subn(r'(\nclass Platform\b(?:(?!\nclass ).)*?mountpoint="/boot",\s*size=Size\(")2 ?GiB("\))',
                      r"\g<1>5GiB\2", text, count=1, flags=re.S)
if count != 1:
    sys.exit("The installer's size for /boot isn't where it was: see live/build.sh")
open(path, "w").write(text)
print("Size of /boot with the old compiled copy:", size_in_use())
for optimize in (0, 1, 2):
    py_compile.compile(path, cfile=importlib.util.cache_from_source(path, optimization=optimize or ""),
                       doraise=True, optimize=optimize,
                       invalidation_mode=py_compile.PycInvalidationMode.CHECKED_HASH)
print("Size of /boot now:", size_in_use())
if size_in_use() != "5GiB":
    sys.exit("The installer would still make /boot another size: see live/build.sh")
PYEOF

# --- The live session -------------------------------------------------------
# The dock starts with the installer and the Firefox that's here.
PINS=/etc/skel/.config/cinnamon/spices/grouped-window-list@cinnamon.org/2.json
FIREFOX="$(rpm -ql firefox | grep -E '/applications/[^/]*firefox[^/]*\.desktop$' | head -n 1)"
test -n "${FIREFOX}"
jq --arg firefox "$(basename "${FIREFOX}")" '."pinned-apps".value |=
    ["com.indomitusgroup.Installer.desktop", $firefox] + map(select(test(":flatpak$|Armory|Guardroom") | not))' \
    "${PINS}" > /tmp/pins.json
cat /tmp/pins.json > "${PINS}"

# A user without a password, who may do everything. Exists only on the ISO.
useradd --create-home --comment "Live user" liveuser
usermod --password "" liveuser
LIVE_HOME="$(getent passwd liveuser | cut -d: -f6)"
install -d -o liveuser -g liveuser "${LIVE_HOME}/Desktop"
install -m0755 -o liveuser -g liveuser /usr/share/applications/com.indomitusgroup.Installer.desktop \
    "${LIVE_HOME}/Desktop/"
glib-compile-schemas /usr/share/glib-2.0/schemas 2>&1 | tee /tmp/schemas.txt
if grep -q zzz-indomitusos-live /tmp/schemas.txt; then exit 1; fi     # one of those settings doesn't exist

# Things for an installed computer, which would only get in the way here. Apps
# to download would go into memory, a swap file too, and a fingerprint reader
# shouldn't get new firmware from a system that may be switched off any moment.
# systemd-firstboot would ask for a time zone before the desktop starts.
for unit in indomitusos-flathub.service indomitusos-swapfile.service var-swap-swapfile.swap \
        indomitusos-update-check.timer indomitusos-fprint-fw.service clamav-freshclam.service \
        bootloader-update.service bootc-fetch-apply-updates.timer rpm-ostree-countme.timer \
        rpm-ostreed-automatic.timer fwupd-refresh.timer systemd-firstboot.service; do
    ln -sfn /dev/null "/etc/systemd/system/${unit}"
done
mkdir -p /etc/systemd/user
for unit in indomitusos-update-notifier.timer indomitusos-update-notifier.path \
        indomitusos-boxes-check.timer indomitusos-boxes-tidy.service; do
    ln -sfn /dev/null "/etc/systemd/user/${unit}"
done
for entry in indomitusos-welcome indomitusos-update-icon liveinst-setup org.fedoraproject.welcome-screen; do
    printf '[Desktop Entry]\nType=Application\nName=%s\nExec=true\nHidden=true\n' "${entry}" \
        > "/etc/xdg/autostart/${entry}.desktop"
done
[[ ! -e /usr/share/applications/liveinst.desktop ]] \
    || desktop-file-edit --set-key=NoDisplay --set-value=true /usr/share/applications/liveinst.desktop
systemctl enable var-tmp.mount var-lib-containers.mount
[[ -e /etc/locale.conf ]] || echo 'LANG=en_US.UTF-8' > /etc/locale.conf

# Real folders, which the installer and those two need. On an installed system
# /mnt is a link into /var.
for folder in /mnt /var/tmp; do
    [[ ! -L "${folder}" ]] || unlink "${folder}"
    mkdir -p "${folder}"
done
chmod 1777 /var/tmp

# --- What the ISO starts from -----------------------------------------------
dnf5 -y install dracut-live isomd5sum grub2-efi-x64-cdboot grub2-pc-modules shim-x64 /usr/bin/grub2-mkimage
kernel="$(ls /usr/lib/modules)"
test -s "/usr/lib/modules/${kernel}/vmlinuz"
DRACUT_NO_XATTR=1 dracut --force --no-hostonly --reproducible --add dmsquash-live \
    --kver "${kernel}" /tmp/initrd.img
lsinitrd /tmp/initrd.img > /tmp/initrd.list
grep -q 'dmsquash-live-root' /tmp/initrd.list
grep -q 'bin/checkisomd5' /tmp/initrd.list
grep -q '/overlay\.ko' /tmp/initrd.list || grep -q '/overlay\.ko' "/usr/lib/modules/${kernel}/modules.builtin"
mkdir -p "${BOOT}/pxeboot" "${BOOT}/EFI" "${BOOT}/i386-pc"
install -m0644 "/usr/lib/modules/${kernel}/vmlinuz" "${BOOT}/pxeboot/vmlinuz"
install -m0644 /tmp/initrd.img "${BOOT}/pxeboot/initrd.img"

# UEFI, with Secure Boot: Microsoft's signature is on shim, which checks
# Fedora's on the rest. gcdx64 is the GRUB that's made for discs.
find_efi() {
    local found
    found="$(find /usr/lib/efi /boot/efi /usr/lib/ostree-boot -name "$1" -type f 2>/dev/null | sort | tail -n 1)"
    [[ -n "${found}" ]] || { echo "$1 not found" >&2; return 1; }
    echo "${found}"
}
install -m0644 "$(find_efi shimx64.efi)" "${BOOT}/EFI/BOOTX64.EFI"
install -m0644 "$(find_efi mmx64.efi)" "${BOOT}/EFI/mmx64.efi"
install -m0644 "$(find_efi gcdx64.efi)" "${BOOT}/EFI/grubx64.efi"
# BIOS: older computers, and virtual machines that are set up that way
grub2-mkimage -O i386-pc-eltorito -d /usr/lib/grub/i386-pc -p /boot/grub2 \
    -o "${BOOT}/eltorito.img" iso9660 biosdisk
install -m0644 /usr/lib/grub/i386-pc/boot_hybrid.img "${BOOT}/boot_hybrid.img"
cp /usr/lib/grub/i386-pc/*.mod /usr/lib/grub/i386-pc/*.lst "${BOOT}/i386-pc/"

# --- Tidy up ----------------------------------------------------------------
: > /etc/machine-id
dnf5 clean all
rm -f /tmp/schemas.txt /tmp/initrd.img /tmp/initrd.list /tmp/pins.json /tmp/system-release /var/log/dnf5.log*
