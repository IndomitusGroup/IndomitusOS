#!/bin/bash
# Turns the finished IndomitusOS image into the Nvidia edition: the same system
# with Nvidia's own driver in it. Runs inside Containerfile.nvidia.
#
#   /driver     what build-module.sh made: the package with the kernel modules,
#               and which kernel and driver version they're for
set -ouex pipefail

HERE=/ctx/variants/nvidia
DRIVER="$(< /driver/driver)"
KERNEL="$(< /driver/kernel)"
MODULES=/usr/lib/modules
touch /tmp/indomitusos-build-start      # boot-files.sh gives newer files a fixed date

# Some install scripts look for these (see base.sh).
mkdir -p /var/roothome /var/tmp
chmod 1777 /var/tmp

# ---------------------------------------------------------------------------
# 1. The kernel. Nearly always the one that's here. If Nvidia's driver doesn't
#    work with it yet, the last one that it did work with.
# ---------------------------------------------------------------------------
NEWEST="$(find "${MODULES}" -mindepth 1 -maxdepth 1 -type d -printf '%f\n')"
if [[ "${KERNEL}" != "${NEWEST}" ]]; then
    echo "Going from kernel ${NEWEST} to ${KERNEL}"
    HOOKS=/usr/lib/kernel/install.d
    for hook in 05-rpmostree.install 50-dracut.install; do      # as in base.sh
        [[ -e "${HOOKS}/${hook}" ]] || continue
        mv "${HOOKS}/${hook}" "${HOOKS}/${hook}.off"
        printf '#!/bin/sh\nexit 0\n' > "${HOOKS}/${hook}"
        chmod +x "${HOOKS}/${hook}"
    done
    dnf5 -y install --enable-repo=updates-archive \
        "kernel-${KERNEL}" "kernel-core-${KERNEL}" "kernel-modules-${KERNEL}" "kernel-modules-core-${KERNEL}"
    dnf5 -y install --enable-repo=updates-archive "kernel-modules-extra-${KERNEL}" ||
        echo "::warning::No kernel-modules-extra for ${KERNEL}"
    for pkg in kernel kernel-core kernel-modules kernel-modules-core kernel-modules-extra; do
        if rpm -q "${pkg}-${NEWEST}" >/dev/null; then rpm -e --nodeps "${pkg}-${NEWEST}"; fi
    done
    find "${MODULES}" -mindepth 1 -maxdepth 1 ! -name "${KERNEL}" -exec rm -rf {} +
    for hook in 05-rpmostree.install 50-dracut.install; do
        if [[ -e "${HOOKS}/${hook}.off" ]]; then mv -f "${HOOKS}/${hook}.off" "${HOOKS}/${hook}"; fi
    done
fi
test -s "${MODULES}/${KERNEL}/vmlinuz"

# ---------------------------------------------------------------------------
# 2. The driver, all of it from one place and in one version
# ---------------------------------------------------------------------------
bash "${HERE}/repository.sh"
# The codecs' repository has a few of these too, and goes before the others.
FROM=(--disable-repo=fedora-multimedia --enable-repo=fedora-nvidia --setopt=install_weak_deps=False)
# nvidia-kmod-common changes the start-up options in files that an image doesn't
# have. Ours are in files/usr/lib/bootc/kargs.d/, so nothing may be left of it.
dnf5 -y install "${FROM[@]}" /driver/x86_64/kmod-nvidia-*.rpm \
    "nvidia-kmod-common-${DRIVER}" "nvidia-driver-${DRIVER}" "nvidia-driver-libs-${DRIVER}" \
    "nvidia-driver-cuda-${DRIVER}" "nvidia-driver-cuda-libs-${DRIVER}" "libnvidia-fbc-${DRIVER}" \
    "xorg-x11-nvidia-${DRIVER}" "nvidia-settings-${DRIVER}" "nvidia-modprobe-${DRIVER}"
# Lets apps on the system decode video on the card
dnf5 -y install --setopt=install_weak_deps=False libva-nvidia-driver ||
    echo "::warning title=Nvidia driver::libva-nvidia-driver isn't available"
rpm -q kmod-nvidia nvidia-driver nvidia-driver-libs nvidia-driver-cuda nvidia-kmod-common
for pkg in kmod-nvidia nvidia-driver nvidia-driver-libs nvidia-kmod-common; do
    [[ "$(rpm -q --qf '%{VERSION}' "${pkg}")" == "${DRIVER}" ]]
done

# ---------------------------------------------------------------------------
# 3. Our part: start-up options, the way back to the open driver if Nvidia's
#    doesn't start, and the driver for Flatpak apps
# ---------------------------------------------------------------------------
cp -av "${HERE}/files/." /
systemctl enable indomitusos-nvidia-fallback.service indomitusos-nvidia-flatpak.timer
# Nvidia's modules go into the boot files, so that the login screen doesn't start
# on a picture that disappears when they load. The processor's own graphics go
# first, because apps take the first card they find. As in Universal Blue.
cat > /usr/lib/dracut/dracut.conf.d/99-nvidia.conf <<'CONF'
# IndomitusOS: see build_files/variants/nvidia/install.sh
force_drivers+=" xe i915 amdgpu nvidia nvidia_modeset nvidia_uvm nvidia_drm "
CONF

# The list of serious flaws this image has the fix for. With an older kernel, a
# fix in the newest one isn't in here, and people mustn't be told that it is.
python3 /ctx/scripts/security-notices.py /ctx/security-notices.json /usr/share/indomitusos/security-notices.json

# And what's in it, on top of what the image it's made from had
python3 -B /usr/share/indomitusos-updates/changes.py --describe /ctx /usr/share/indomitusos/contents.json

jq -n --arg driver "${DRIVER}" --arg kernel "${KERNEL}" --arg newest "${NEWEST}" \
    '{driver: $driver, kernel: $kernel, newest_kernel: $newest}' > /usr/share/indomitusos/nvidia-edition.json
sed -i 's|^VARIANT=.*|VARIANT="IndomitusOS with the Nvidia driver (experimental)"|' /usr/lib/os-release
grep -q '^VARIANT="IndomitusOS with the Nvidia driver' /usr/lib/os-release

# ---------------------------------------------------------------------------
# 4. Boot files, and a look at what's in them
# ---------------------------------------------------------------------------
/ctx/scripts/boot-files.sh
SIGNER="$(openssl x509 -inform DER -in /usr/share/indomitusos/driver-signing.der -noout -subject -nameopt multiline \
    | sed -n 's/^ *commonName *= //p')"
test -n "${SIGNER}"
for module in nvidia nvidia-modeset nvidia-drm nvidia-uvm nvidia-peermem; do
    [[ "$(modinfo -k "${KERNEL}" -F signer "${module}")" == "${SIGNER}" ]]
    [[ "$(modinfo -k "${KERNEL}" -F version "${module}")" == "${DRIVER}" ]]
done
contents="$(lsinitrd "${MODULES}/${KERNEL}/initramfs.img")"
for part in nvidia.ko nvidia-modeset.ko nvidia-drm.ko nvidia-uvm.ko; do
    grep "/${part}" <<< "${contents}" >/dev/null || { echo "The boot files have no ${part}" >&2; exit 1; }
done
# Nothing may turn these on by itself: the first is for servers.
[[ "$(systemctl is-enabled nvidia-persistenced.service 2>/dev/null || true)" != enabled ]]

dnf5 clean all
