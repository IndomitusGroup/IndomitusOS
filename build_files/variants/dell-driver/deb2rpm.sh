#!/bin/bash
# Repackage Dell's Broadcom ControlVault 3 Plus fingerprint driver
# (libfprint-2-tod1-broadcom-cv3plus_*.deb) as an RPM for Fedora.
#
# Usage: deb2rpm.sh <folder with the .deb> <output folder>
#
# Only the proprietary Broadcom driver is repackaged. The open-source TOD
# fingerprint library itself (libfprint-tod) comes from Fedora COPR, built
# for Fedora, rather than from a Debian/Ubuntu build.
#
# Layout changes from the .deb:
#   driver library  /usr/lib/x86_64-linux-gnu/libfprint-2/tod-1/  ->  /usr/lib64/libfprint-2/tod-1/
#   udev rules      /lib/udev/rules.d/ or /usr/lib/udev/rules.d/  ->  /usr/lib/udev/rules.d/
#   reader firmware /var/lib/fprint/ (.broadcomCv3plusFW/)        ->  /usr/share/indomitusos/fprint-fw/
#                   (copied into /var/lib/fprint at boot, because image
#                    updates never change /var)
set -euo pipefail

SRC="$1"
OUT="$2"
mkdir -p "${OUT}"

shopt -s nullglob
debs=("${SRC}"/libfprint-2-tod1-broadcom-cv3plus_*.deb)
if (( ${#debs[@]} == 0 )); then
    echo "No libfprint-2-tod1-broadcom-cv3plus .deb in ${SRC}; nothing to repackage."
    exit 0
fi
if (( ${#debs[@]} > 1 )); then
    echo "Found ${#debs[@]} driver .debs in ${SRC}; keep exactly one." >&2
    exit 1
fi
DEB="$(realpath "${debs[0]}")"
echo "Repackaging ${DEB}"
sha256sum "${DEB}"

WORK="$(mktemp -d)"
trap 'rm -rf "${WORK}"' EXIT
cd "${WORK}"

# A .deb is an ar archive holding control.tar.* and data.tar.*
ar x "${DEB}"
mkdir control data stage
tar -xf control.tar.* -C control
tar -xf data.tar.* -C data

# Version: "1:6.1.155.0-0ubuntu1~oem1" -> "6.1.155.0"
DEB_VERSION="$(awk -F': *' '/^Version:/ {print $2}' control/control)"
VERSION="${DEB_VERSION#*:}"
VERSION="${VERSION%%-*}"
VERSION="${VERSION//[^A-Za-z0-9._+~]/.}"
echo "Driver version: ${VERSION} (from ${DEB_VERSION})"

# --- Driver library -------------------------------------------------------
mapfile -t libs < <(find data -path '*/libfprint-2/tod-1/*' \( -type f -o -type l \))
if (( ${#libs[@]} == 0 )); then
    echo "No TOD driver library (libfprint-2/tod-1/) found in the .deb." >&2
    find data -type f >&2
    exit 1
fi
mkdir -p stage/usr/lib64/libfprint-2/tod-1
for f in "${libs[@]}"; do cp -a "${f}" stage/usr/lib64/libfprint-2/tod-1/; done

# --- udev rules -----------------------------------------------------------
mapfile -t rules < <(find data -path '*/udev/rules.d/*' -type f)
if (( ${#rules[@]} > 0 )); then
    mkdir -p stage/usr/lib/udev/rules.d
    for f in "${rules[@]}"; do cp -a "${f}" stage/usr/lib/udev/rules.d/; done
fi

# --- Sensor firmware ------------------------------------------------------
if [[ ! -d data/var/lib/fprint ]]; then
    echo "No firmware (/var/lib/fprint) found in the .deb; the reader needs it." >&2
    find data -type f >&2
    exit 1
fi
mkdir -p stage/usr/share/indomitusos/fprint-fw
cp -a data/var/lib/fprint/. stage/usr/share/indomitusos/fprint-fw/

# --- License text ---------------------------------------------------------
mkdir -p stage/license
copyright="$(find data -path '*/doc/*/copyright' -type f | head -n1)"
if [[ -n "${copyright}" ]]; then
    cp "${copyright}" stage/license/COPYRIGHT
else
    # Broadcom's license only allows sharing the driver with its text included.
    echo "No license (doc/*/copyright) found in the .deb." >&2
    exit 1
fi

# Report anything in the .deb this script doesn't carry over, so nothing is
# dropped silently (Debian docs and changelogs are expected here).
echo "Files in the .deb not repackaged:"
find data \( -type f -o -type l \) \
    ! -path '*/libfprint-2/tod-1/*' \
    ! -path '*/udev/rules.d/*' \
    ! -path 'data/var/lib/fprint/*' \
    ! -path '*/doc/*' -print | sed 's|^data||' || true

# --- Build the RPM --------------------------------------------------------
cat > driver.spec <<SPEC
# Prebuilt proprietary binaries: no debuginfo, stripping or other
# post-processing that would modify the vendor's files.
%global debug_package %{nil}
%global __os_install_post %{nil}
%global _build_id_links none

Name:           libfprint-2-tod1-broadcom-cv3plus
Version:        ${VERSION}
Release:        1.indomitusos%{?dist}
Summary:        Broadcom ControlVault 3 Plus fingerprint driver (Dell), repackaged from Dell's .deb
License:        LicenseRef-Proprietary
URL:            https://git.launchpad.net/~oem-solutions-engineers/pc-enablement/+git/libfprint-2-tod1-broadcom-cv3plus
ExclusiveArch:  x86_64
Requires:       libfprint-tod
Conflicts:      libfprint-2-tod1-broadcom

%description
Proprietary Broadcom driver and sensor firmware for the ControlVault 3 Plus
fingerprint reader (USB 0a5c:5865 and related IDs) in Dell laptops,
repackaged unchanged from Dell's Ubuntu package ${DEB_VERSION}.

%install
mkdir -p %{buildroot}
cp -a %{stage}/usr %{buildroot}/
install -Dm0644 %{stage}/license/COPYRIGHT %{buildroot}/usr/share/licenses/%{name}/COPYRIGHT

%files
/usr/share/licenses/%{name}/COPYRIGHT
/usr/lib64/libfprint-2/tod-1/*
SPEC
if [[ -d stage/usr/lib/udev/rules.d ]]; then
    echo "/usr/lib/udev/rules.d/*" >> driver.spec
fi
if [[ -d stage/usr/share/indomitusos/fprint-fw ]]; then
    echo "/usr/share/indomitusos/fprint-fw" >> driver.spec
fi

rpmbuild -bb driver.spec \
    --define "_topdir ${WORK}/rpmbuild" \
    --define "stage ${WORK}/stage" \
    --define "_rpmdir ${OUT}" \
    --define "_build_name_fmt %%{NAME}-%%{VERSION}-%%{RELEASE}.%%{ARCH}.rpm"

echo "Built:"
ls -l "${OUT}"
rpm -qlp "${OUT}"/*.rpm
echo "Requires:"
rpm -qp --requires "${OUT}"/*.rpm
