#!/bin/bash
# Tests what the installer does with boot files that are on the disk already
# (live/files/usr/libexec/indomitusos-installer-efi), on made-up folders.
set -euo pipefail
TOOL="$(cd "$(dirname "$0")/../.." && pwd)/live/files/usr/libexec/indomitusos-installer-efi"
WORK="$(mktemp -d)"
trap 'rm -rf "${WORK}"' EXIT
OLD=11111111-2222-3333-4444-555555555555
mkdir "${WORK}/bin"
printf '#!/bin/bash\ncat "%s/disks"\n' "${WORK}" > "${WORK}/bin/lsblk"
chmod +x "${WORK}/bin/lsblk"
export PATH="${WORK}/bin:${PATH}" INSTALLER_EFI_STATE="${WORK}/state"
FAILED=0
ok() { if [[ "$2" == "$3" ]]; then echo "ok: $1"; else echo "WRONG: $1: \"$2\" instead of \"$3\""; FAILED=1; fi; }
fresh() {       # an EFI partition with Windows and another system's files
    EFI="${WORK}/$1/EFI"
    mkdir -p "${EFI}/fedora" "${EFI}/Microsoft/Boot"
    echo windows > "${EFI}/Microsoft/Boot/bootmgfw.efi"
    echo "old shim" > "${EFI}/fedora/shimx64.efi"
    printf '%s\n' "$2" > "${EFI}/fedora/grub.cfg"
    : > "${WORK}/state"
    export INSTALLER_EFI_PLACES="${EFI} ${WORK}/$1/EFI-that-is-not-there"
}
all() { (cd "${EFI}" && find . -type f -print0 | sort -z | xargs -0 sha256sum); }

printf '\n%s\nABCD-1234\n' "${OLD^^}" > "${WORK}/disks"
fresh stays "search --no-floppy --fs-uuid --set=dev ${OLD}"
BEFORE="$(all)"
SAID="$("${TOOL}" aside)" && CODE=0 || CODE=$?
ok "stops if the other system stays" "${CODE}/$(grep -c 'another Fedora' <<< "${SAID}")" 1/1
ok "... and changes nothing" "$(all)" "${BEFORE}"
fresh stays-too 'source ${config_directory}/bootuuid.cfg'
echo "set BOOT_UUID=\"${OLD}\"" > "${EFI}/fedora/bootuuid.cfg"
"${TOOL}" aside >/dev/null && CODE=0 || CODE=$?
ok "also if that's an IndomitusOS" "${CODE}" 1

echo "ABCD-1234" > "${WORK}/disks"
fresh leftover "search --no-floppy --fs-uuid --set=dev ${OLD}"
mkdir "${EFI}/fedora.before-indomitusos"
echo first > "${EFI}/fedora.before-indomitusos/shimx64.efi"
BEFORE="$(all)"
"${TOOL}" aside >/dev/null
ok "a leftover is kept" "$(cat "${EFI}/fedora.before-indomitusos-2/shimx64.efi")" "old shim"
ok "an earlier one stays" "$(cat "${EFI}/fedora.before-indomitusos/shimx64.efi")" first
ok "the folder is free" "$(ls -d "${EFI}/fedora" 2>/dev/null)" ""
mkdir "${EFI}/fedora"; echo half > "${EFI}/fedora/grubx64.efi"
"${TOOL}" back >/dev/null
ok "all is as it was if installing fails" "$(all)" "${BEFORE}"
"${TOOL}" back
ok "... also if that's done twice" "$(all)" "${BEFORE}"

fresh empty ""
rm -r "${EFI}/fedora"
BEFORE="$(all)"
"${TOOL}" aside && "${TOOL}" back
ok "nothing to do without another system" "$(all)" "${BEFORE}"
exit "${FAILED}"
