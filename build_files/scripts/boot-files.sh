#!/bin/bash
# Last step of the build: the files the computer starts from, and a clean
# first boot.
set -euo pipefail

MODULES=/usr/lib/modules
mapfile -t kernels < <(find "${MODULES}" -mindepth 1 -maxdepth 1 -type d -printf '%f\n')
if [[ "${#kernels[@]}" -ne 1 || ! -s "${MODULES}/${kernels[0]}/vmlinuz" ]]; then
    echo "The image must have exactly one kernel; found: ${kernels[*]:-none}" >&2
    # Which packages brought them, to see where a second one came from
    for found in "${kernels[@]}"; do
        if owners="$(rpm -qf --qf '%{NAME} ' "${MODULES}/${found}" 2>/dev/null)"; then
            echo "${found}: ${owners}" >&2
        else
            echo "${found}: no package (left over)" >&2
        fi
    done
    exit 1
fi
kernel="${kernels[0]}"

# The initramfs: what starts first, finds the disk and shows the boot splash.
# Made here so that it has the drivers of this exact kernel, the splash, and
# our kernel module settings.
depmod -a "${kernel}"
initramfs="${MODULES}/${kernel}/initramfs.img"
DRACUT_NO_XATTR=1 dracut --force --no-hostonly --reproducible --add ostree \
    --kver "${kernel}" "${initramfs}"
chmod 0600 "${initramfs}"
contents="$(lsinitrd "${initramfs}")"
for part in ostree-prepare-root plymouthd systemd-cryptsetup; do
    if ! grep "${part}" <<< "${contents}" >/dev/null; then
        echo "The initramfs has no ${part}, so computers might not start." >&2
        exit 1
    fi
done
# The logo on the boot screen comes from the initramfs, not from the system.
if ! lsinitrd -f usr/share/plymouth/themes/spinner/watermark.png "${initramfs}" 2>/dev/null \
        | cmp -s - /usr/share/plymouth/themes/spinner/watermark.png; then
    echo "::warning::The boot screen may not show the IndomitusOS logo"
fi
echo "Boot files made for kernel ${kernel} ($(du -h "${initramfs}" | cut -f1))"

# Every system account in the image must be found by name on the installed
# system, wherever it's listed; a service whose account isn't can't start.
unknown=()
for list in /etc/passwd /usr/lib/passwd; do
    [[ -s "${list}" ]] || continue
    while IFS=: read -r name _; do
        getent passwd "${name}" >/dev/null || unknown+=("${name}")
    done < "${list}"
done
if (( ${#unknown[@]} > 0 )); then
    echo "Accounts that can't be looked up: ${unknown[*]}" >&2
    grep -E '^(passwd|group):' /etc/nsswitch.conf >&2
    exit 1
fi

# bootc fills /boot itself.
find /boot -mindepth 1 -delete

# Updating systemd in a container gives the image a machine ID, and every
# computer would then have the same one. Empty means: make one at first boot.
: > /etc/machine-id

# Files the build made or changed get the same date every time. Images are sent
# in pieces, and a piece whose files only have a new date would be downloaded
# again with every daily update. (Installed systems never see these dates.)
find /usr /etc -xdev -newer /tmp/indomitusos-build-start \
    -exec touch --no-create --no-dereference --date="2026-01-01 00:00 UTC" {} +
