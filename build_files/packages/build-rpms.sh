#!/bin/bash
# Build every package in build_files/packages/<name>/<name>.spec into RPMs.
# Runs in a plain Fedora container during the image build; the finished
# RPMs are installed into the image by build.sh.
#
# Usage: build-rpms.sh <packages folder> <output folder>
set -euo pipefail

SRC="$1"
OUT="$2"
mkdir -p "${OUT}"

shopt -s nullglob
specs=("${SRC}"/*/*.spec)
if (( ${#specs[@]} == 0 )); then
    echo "No package specs to build."
    exit 0
fi

dnf -y install rpm-build rpmdevtools dnf5-plugins

for spec in "${specs[@]}"; do
    name="$(basename "${spec}" .spec)"
    top="/tmp/rpmbuild-${name}"
    echo "=== Building ${name} ==="
    mkdir -p "${top}/SOURCES"
    # Local patches or extra sources live next to the spec.
    cp -a "$(dirname "${spec}")"/. "${top}/SOURCES/"
    spectool -g -C "${top}/SOURCES" "${spec}"
    dnf -y builddep "${spec}"
    # The build date is the changelog's, not today's. Otherwise every package
    # here looks new in every image, and users download it again every day.
    rpmbuild -bb "${spec}" \
        --define "_topdir ${top}" \
        --define "_rpmdir ${OUT}" \
        --define "use_source_date_epoch_as_buildtime 1" \
        --define "_build_name_fmt %%{NAME}-%%{VERSION}-%%{RELEASE}.%%{ARCH}.rpm"
done

echo "Built:"
ls -l "${OUT}"
