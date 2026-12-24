#!/bin/bash
# Prints systemd-tmpfiles rules for the folders that installed packages keep
# under /var/cache and /var/log.
#
# The image build puts temporary storage over both (see the Containerfile), so
# the folders packages install there never reach the image. Programs then try
# to make them on first use, which SELinux often blocks, or they end up with
# the wrong owner or label. With these rules they're created at boot, with the
# owner and permissions from the package and the right SELinux label.
#
# Folders that already have a rule are left alone.
set -euo pipefail

covered="$(systemd-tmpfiles --cat-config \
    | awk '$1 ~ /^[dDevqQCL]/ { sub(/\/+$/, "", $2); print $2 }' | sort -u)"

echo "# Written by the image build (build_files/scripts/package-var-dirs.sh)."
rpm -qa --qf '[%{FILENAMES}\t%{FILEMODES:octal}\t%{FILEUSERNAME}\t%{FILEGROUPNAME}\t%{FILEFLAGS:fflags}\n]' \
    | awk '/^\/var\/(cache|log)\//' | sort -u -t $'\t' -k1,1 \
    | while IFS=$'\t' read -r path mode user group flags; do
        path="${path%/}"
        [[ "${mode#0}" == 4???? ]] || continue           # folders only
        [[ "${flags}" == *g* ]] && continue              # ones the program makes itself
        [[ "${path}" == *[[:space:]%]* ]] && continue    # none known; they'd need quoting
        [[ "${path}" == /var/cache/@(dnf|libdnf5)* ]] && continue
        grep -qxF -- "${path}" <<< "${covered}" && continue
        if ! getent passwd "${user}" >/dev/null || ! getent group "${group}" >/dev/null; then
            echo "Skipped ${path}: no user ${user} or group ${group}" >&2
            continue
        fi
        echo "d ${path} ${mode: -4} ${user} ${group} -"
    done
