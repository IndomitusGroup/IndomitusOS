#!/bin/bash
# The last part of make-iso.sh: makes WORK/iso into an ISO that starts from a
# USB stick or a disc, on UEFI (Secure Boot too) and BIOS.
#
#   pack-iso.sh WORK-FOLDER LABEL OUTPUT.iso
set -euo pipefail
WORK="$1" LABEL="$2" OUTPUT="$3"
HERE="$(cd "$(dirname "$0")" && pwd)"
ISO="${WORK}/iso"

sed "s/@LABEL@/${LABEL}/g" "${HERE}/grub.cfg" > "${ISO}/boot/grub2/grub.cfg"
grep -q "root=live:CDLABEL=${LABEL} " "${ISO}/boot/grub2/grub.cfg"
cp "${ISO}/boot/grub2/grub.cfg" "${ISO}/EFI/BOOT/grub.cfg"

# UEFI starts from a small FAT partition with the same files.
truncate -s 24M "${WORK}/efiboot.img"
mkfs.fat -F 16 -n INDOMITUS "${WORK}/efiboot.img" >/dev/null
mmd -i "${WORK}/efiboot.img" ::/EFI ::/EFI/BOOT
mcopy -i "${WORK}/efiboot.img" "${ISO}"/EFI/BOOT/*.* ::/EFI/BOOT/

xorriso -as mkisofs -quiet -o "${OUTPUT}" -R -J -joliet-long -V "${LABEL}" -iso-level 3 \
    --grub2-mbr "${WORK}/boot_hybrid.img" -partition_offset 16 -appended_part_as_gpt \
    -append_partition 2 C12A7328-F81F-11D2-BA4B-00A0C93EC93B "${WORK}/efiboot.img" \
    -iso_mbr_part_type EBD0A0A2-B9E5-4433-87C0-68B6B72699C7 \
    -c boot.cat --boot-catalog-hide \
    -b images/eltorito.img -no-emul-boot -boot-load-size 4 -boot-info-table --grub2-boot-info \
    -eltorito-alt-boot -e '--interval:appended_partition_2:all::' -no-emul-boot \
    "${ISO}"
# For the menu's "Check that the download is intact"
implantisomd5 "${OUTPUT}"
