# What the installer on the live ISO installs, and how. It reads this file by
# itself. The language, disk, user account and so on are chosen in the window.

# The image on the ISO is the published one, unchanged, and updates come from
# the address it was published at. So a new computer isn't offered the version
# it already has, and its first update only downloads what's new.
bootc --source-imgref=containers-storage:ghcr.io/indomitusgroup/indomitusos:latest --target-imgref=ghcr.io/indomitusgroup/indomitusos:latest

# The picture while starting, which is also where the disk's passphrase is asked
# for. The installer adds these if it finds Plymouth on the new system, but for
# this kind of system it looks before there's anything on it.
bootloader --append="rhgb quiet"

# The computer's name. It can be changed on the last page before installing.
network --hostname=indomitusos
# Without this, the installer opens SSH in the firewall of every computer it
# sets up. The image's own settings have nothing open.
firewall --use-system-defaults

# Next to a Fedora that stays: both keep their boot files in a folder with this
# name on the EFI partition, and the new ones need an empty one.
%pre-install --interpreter=/bin/bash --log=/tmp/indomitusos-efi.log
for efi in /mnt/sysroot/boot/efi/EFI /mnt/sysimage/boot/efi/EFI; do
    [[ -d "$efi/fedora" ]] || continue
    rm -rf "$efi/fedora.before-indomitusos"
    mv -v "$efi/fedora" "$efi/fedora.before-indomitusos"
done
%end

# Updates have to be signed; the installer has no setting for that. If this
# doesn't work, it says so and stops, rather than leaving a computer that looks
# fine and isn't set up right.
%post --nochroot --erroronfail --interpreter=/bin/bash --log=/tmp/indomitusos-signing.log
set -euxo pipefail
shopt -s nullglob
signed='container-image-reference=ostree-image-signed:docker://ghcr.io/indomitusgroup/indomitusos:latest'
origins=(/mnt/sysimage/ostree/deploy/*/deploy/*.origin)
[[ ${#origins[@]} -eq 1 ]]
cat "${origins[0]}"
[[ -w "${origins[0]}" ]] || mount -o remount,rw /mnt/sysimage    # bootc leaves it read-only
sed -i -E "s#^container-image-reference=.*ghcr\.io/indomitusgroup/indomitusos:latest\$#$signed#" "${origins[0]}"
grep -qxF "$signed" "${origins[0]}"
%end

# The keyboard layout for the disk's passphrase. The installer doesn't pass it
# on for this kind of system yet, and without it the question uses the US one.
%post --nochroot --interpreter=/bin/bash --log=/tmp/indomitusos-keymap.log
set -euxo pipefail
KEYMAP=
[[ ! -e /mnt/sysroot/etc/vconsole.conf ]] || . /mnt/sysroot/etc/vconsole.conf
if [[ -z "$KEYMAP" || "$KEYMAP" == us ]]; then exit 0; fi
for place in /mnt/sysimage /mnt/sysimage/boot; do
    ! mountpoint -q "$place" || mount -o remount,rw "$place"
done
ostree admin --sysroot=/mnt/sysimage instutil set-kargs --merge "vconsole.keymap=$KEYMAP"
%end

# SELinux labels for what the installer made: files such as the keyboard layout
# and time zone, and the user's home folder. It tries this itself, but from
# inside the new system, where it has no effect on a live ISO.
%post --nochroot --interpreter=/bin/bash --log=/tmp/indomitusos-labels.log
set -euxo pipefail
contexts=/mnt/sysroot/etc/selinux/targeted/contexts/files/file_contexts
setfiles -v -r /mnt/sysroot "$contexts" /mnt/sysroot/etc /mnt/sysroot/var/home /mnt/sysroot/var/roothome
%end
