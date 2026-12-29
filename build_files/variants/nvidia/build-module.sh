#!/bin/bash
# Builds Nvidia's kernel modules for the kernel that's in IndomitusOS, and signs
# them with our own key, so that they load with Secure Boot on. Runs in a build
# stage of its own (Containerfile.nvidia); the compiler, the source and the key
# never get into the image. Only what's in OUTPUT-FOLDER does.
#
# Usage: build-module.sh OUTPUT-FOLDER
#   /base-modules         /usr/lib/modules of the finished IndomitusOS image
#   /run/secrets/driver-signing.key   the private key (a build secret)
#   LAST_KERNEL           the kernel of the Nvidia edition people have now
#
# New kernels sometimes break Nvidia's driver for a while. Then the modules are
# made for LAST_KERNEL, and install.sh puts that kernel back: everything else in
# the update still goes out.
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
OUT="$1"
KEY="${DRIVER_KEY:-/run/secrets/driver-signing.key}"
CERT="${HERE}/driver-signing.der"
MODULES=(nvidia nvidia-modeset nvidia-drm nvidia-uvm nvidia-peermem)
KERNEL_SOURCES="${KERNEL_SOURCES:-/usr/src/kernels}"
WORK="${WORK:-/tmp/nvidia}"
mkdir -p "${OUT}" "${WORK}"

die() { echo "::error title=Nvidia driver::$*" >&2; exit 1; }

dnf -y install binutils cpio diffutils dnf5-plugins fedora-repos-archive findutils gnupg2 kmod make openssl rpm-build xz zstd

# --- The key, before anything that takes long -----------------------------
[[ -s "${CERT}" ]] || die "build_files/variants/nvidia/driver-signing.der is missing (see the README)."
[[ -s "${KEY}" ]] || die "There's no driver signing key."
if ! cmp -s <(openssl pkey -in "${KEY}" -pubout 2>/dev/null) \
        <(openssl x509 -inform DER -in "${CERT}" -noout -pubkey); then
    die "The driver signing key (the DRIVER_SIGNING_KEY secret) doesn't belong to driver-signing.der."
fi
# Without this limit, the key could also approve a boot loader.
openssl x509 -inform DER -in "${CERT}" -noout -ext extendedKeyUsage | grep -F '1.3.6.1.4.1.2312.16.1.2' >/dev/null ||
    die "driver-signing.der isn't limited to kernel modules. Make it with tools/make-driver-key.sh."
SIGNER="$(openssl x509 -inform DER -in "${CERT}" -noout -subject -nameopt multiline | sed -n 's/^ *commonName *= //p')"

# --- The newest driver that has all its parts ------------------------------
bash "${HERE}/repository.sh"
newest() { dnf -q repoquery --disable-repo='*' --enable-repo=fedora-nvidia --arch=x86_64,noarch --qf '%{version}\n' "$1" | sort -Vu; }
VERSION="$(comm -12 <(newest akmod-nvidia | sort) <(comm -12 <(newest nvidia-driver | sort) \
    <(newest nvidia-kmod-common | sort)) | sort -V | tail -n 1)"
[[ -n "${VERSION}" ]] || die "Couldn't find a driver in negativo17's repository."
echo "Nvidia driver: ${VERSION}"

# --- Its source ------------------------------------------------------------
# In the package akmod-nvidia, made to be compiled on people's own computers.
# "dnf download" doesn't check signatures by itself.
dnf -y download --disable-repo='*' --enable-repo=fedora-nvidia --arch=x86_64 --destdir="${WORK}/akmod" "akmod-nvidia-${VERSION}"
AKMOD="$(find "${WORK}/akmod" -name 'akmod-nvidia-*.rpm' | sort -V | tail -n 1)"
rpmkeys --import /etc/pki/rpm-gpg/RPM-GPG-KEY-negativo17
rpmkeys --define '_pkgverify_level all' --checksig "${AKMOD}" || die "akmod-nvidia isn't signed by negativo17."
EPOCH="$(rpm -qp --qf '%|EPOCH?{%{EPOCH}}:{0}|' "${AKMOD}")"
mkdir -p "${WORK}/source"
(cd "${WORK}/source" && rpm2cpio "${AKMOD}" | cpio -idm --quiet)
SOURCE="$(find "${WORK}/source" -name 'nvidia-kmod-*.src.rpm' | head -n 1)"
[[ -s "${SOURCE}" ]] || die "akmod-nvidia has no source in it (any more)."

# --- Compile ----------------------------------------------------------------
# Compiles for kernel $1. Leaves the modules in ${WORK}/modules-$1.
compile() {
    local kernel="$1" top="${WORK}/rpmbuild-$1" package
    dnf -y install "kernel-devel-${kernel}" || return 1
    dnf -y builddep "${SOURCE}" || return 1
    # Links that come with the kernel itself, which isn't installed here
    mkdir -p "/usr/lib/modules/${kernel}"
    for link in build source; do
        [[ -e "/usr/lib/modules/${kernel}/${link}" ]] || ln -s "${KERNEL_SOURCES}/${kernel}" "/usr/lib/modules/${kernel}/${link}"
    done
    # What akmods does
    mkdir -p "${top}"
    if ! rpmbuild --define "_topdir ${top}" --define "kernels ${kernel}" --define '_pkgverify_level none' \
            --target x86_64 --rebuild "${SOURCE}" > "${top}/log" 2>&1; then
        grep -E ' error: |^error: |ERROR: ' "${top}/log" | head -n 20
        tail -n 40 "${top}/log"
        return 1
    fi
    mkdir -p "${WORK}/unpacked-${kernel}" "${WORK}/modules-${kernel}"
    while read -r package; do
        (cd "${WORK}/unpacked-${kernel}" && rpm2cpio "${package}" | cpio -idm --quiet)
    done < <(find "${top}/RPMS" -name '*.rpm')
    for module in "${MODULES[@]}"; do
        found="$(find "${WORK}/unpacked-${kernel}" -name "${module}.ko*" | head -n 1)"
        case "${found}" in
            *.ko) cp "${found}" "${WORK}/modules-${kernel}/${module}.ko" ;;
            *.ko.xz) xz -dc "${found}" > "${WORK}/modules-${kernel}/${module}.ko" ;;
            *.ko.zst) zstd -qdc "${found}" > "${WORK}/modules-${kernel}/${module}.ko" ;;
            *) echo "No ${module} in what was compiled"; return 1 ;;
        esac
    done
}

NEWEST="$(find /base-modules/ -mindepth 1 -maxdepth 1 -type d -printf '%f\n')"
[[ "$(wc -l <<< "${NEWEST}")" -eq 1 && -n "${NEWEST}" ]] || die "Expected one kernel in the image, found: ${NEWEST:-none}"
KERNEL="${NEWEST}"
echo "Compiling for kernel ${KERNEL}"
if ! compile "${KERNEL}"; then
    if [[ -z "${LAST_KERNEL:-}" || "${LAST_KERNEL}" == "${KERNEL}" ]]; then
        die "Nvidia ${VERSION} doesn't compile for kernel ${KERNEL}, and there's no other kernel to stay on."
    fi
    echo "::warning title=Nvidia driver::Nvidia ${VERSION} doesn't compile for kernel ${KERNEL}. This update of the Nvidia edition stays on kernel ${LAST_KERNEL}."
    KERNEL="${LAST_KERNEL}"
    echo "Compiling for kernel ${KERNEL}"
    compile "${KERNEL}" || die "Nvidia ${VERSION} doesn't compile for kernel ${NEWEST}, and not for ${KERNEL} either."
fi

# --- Sign, check and pack ----------------------------------------------------
bash "${HERE}/sign-modules.sh" "${KEY}" "${CERT}" "${KERNEL_SOURCES}/${KERNEL}/scripts/sign-file" \
    "${KERNEL}" "${SIGNER}" "${WORK}/modules-${KERNEL}"/*.ko
rpmbuild -bb --define "_topdir ${WORK}/package" --define "_rpmdir ${OUT}" --define "driver_version ${VERSION}" \
    --define "driver_epoch ${EPOCH}" --define "kernel_version ${KERNEL}" \
    --define "modules_folder ${WORK}/modules-${KERNEL}" "${HERE}/kmod-nvidia.spec"
echo "${KERNEL}" > "${OUT}/kernel"
echo "${VERSION}" > "${OUT}/driver"
echo "Nvidia ${VERSION} is ready for kernel ${KERNEL}, signed by \"${SIGNER}\""
