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

# Everything downloaded has to be exactly what was looked at when its version
# was chosen: sources.sha256 next to the spec has a line for each file. After
# changing a version, the message here says what the new line is.
check_sources() {
    local spec="$1" folder="$2" list urls url file sum checked="" expected
    list="$(dirname "${spec}")/sources.sha256"
    # Not finding out what there is to check isn't the same as nothing to check.
    if ! urls="$(spectool -l "${spec}")"; then
        echo "::error::$(basename "${spec}"): couldn't find out what it downloads."
        return 1
    fi
    urls="$(sed -nE 's/^(Source|Patch)[0-9]*: *([a-z][a-z0-9+.-]*:\/\/.*)$/\2/p' <<< "${urls}")"
    while read -r url; do
        [[ -n "${url}" ]] || continue
        file="$(basename "${url##*#/}")"
        sum="$(cd "${folder}" && sha256sum "${file}")"
        if ! grep -qxF "${sum}" "${list}" 2>/dev/null; then
            echo "::error::$(basename "${spec}"): ${file} isn't the file in sources.sha256."
            echo "If the version was changed on purpose, look at the new one, and make this its line in ${list}:"
            echo "${sum}"
            return 1
        fi
        echo "Checked: ${file}"
        checked+="${sum}"$'\n'
    done <<< "${urls}"
    # And the other way around: a line for a file that isn't used any more, or
    # that wasn't looked at just now
    expected="$(grep . "${list}" 2>/dev/null || true)"
    if [[ "$(sort -u <<< "${checked%$'\n'}")" != "$(sort -u <<< "${expected}")" ]]; then
        echo "::error::$(basename "${spec}"): sources.sha256 has other files than the ones it downloads."
        return 1
    fi
}

for spec in "${specs[@]}"; do
    name="$(basename "${spec}" .spec)"
    top="/tmp/rpmbuild-${name}"
    echo "=== Building ${name} ==="
    mkdir -p "${top}/SOURCES"
    # Local patches or extra sources live next to the spec.
    cp -a "$(dirname "${spec}")"/. "${top}/SOURCES/"
    spectool -g -C "${top}/SOURCES" "${spec}"
    check_sources "${spec}" "${top}/SOURCES"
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
