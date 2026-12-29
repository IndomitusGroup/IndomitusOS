#!/bin/bash
# Signs kernel modules and looks at the result: signed by the right key, for the
# right kernel. Leaves out the debugging information, which is most of their size,
# and compresses them, as Fedora does with its own.
#
# Usage: sign-modules.sh KEY CERT.der SIGN-FILE KERNEL SIGNER MODULE.ko...
set -euo pipefail

KEY="$1" CERT="$2" SIGN_FILE="$3" KERNEL="$4" SIGNER="$5"; shift 5
for module in "$@"; do
    # Before signing, never after: it changes the file.
    strip --strip-debug "${module}"
    "${SIGN_FILE}" sha256 "${KEY}" "${CERT}" "${module}"
    signer="$(modinfo -F signer "${module}")"
    made_for="$(modinfo -F vermagic "${module}")"
    if [[ "${signer}" != "${SIGNER}" ]]; then
        echo "::error title=Nvidia driver::$(basename "${module}") is signed by \"${signer}\" instead of \"${SIGNER}\"" >&2
        exit 1
    fi
    if [[ "${made_for%% *}" != "${KERNEL}" ]]; then
        echo "::error title=Nvidia driver::$(basename "${module}") is for kernel ${made_for%% *} instead of ${KERNEL}" >&2
        exit 1
    fi
    xz --check=crc32 --force "${module}"
    echo "Signed: $(basename "${module}")"
done
