#!/bin/bash
# Builds, signs and publishes Indomitus Group's Flatpak repository.
#
#   ./publish.sh build [FILE.deb]   build indiMailbox and try it here first
#                                   (without a file, downloads the released one)
#   ./publish.sh run                run the build you just made
#   ./publish.sh publish            sign the last build and put it online
#
# Settings are in publish.conf. README.md has the one-time setup.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
# shellcheck source=publish.conf
source "${PUBLISH_CONF:-./publish.conf}"

APP=com.indomitusgroup.indimailbox
REPO="${STATE_DIR}/repo"
KEY_SCRIPT=../build_files/scripts/fetch-indomitus-key.sh

say()  { printf '\n\033[1m== %s\033[0m\n' "$*"; }
die()  { echo "publish.sh: $*" >&2; exit 1; }
need() { for c in "$@"; do command -v "$c" >/dev/null || die "$c isn't installed (see README.md)"; done; }

# The same commands sign the repository here or on the server.
SIGN_COMMANDS='
set -euo pipefail
repo="$1"; key="$2"
flatpak build-sign --gpg-sign="$key" "$repo"
flatpak build-update-repo --gpg-sign="$key" --generate-static-deltas \
    --prune --prune-depth=5 --default-branch=stable \
    --title="Indomitus Group" --comment="Apps from Indomitus Group" \
    --homepage=https://indomitusgroup.com "$repo"
'

make_repo() {
    [[ -d "${REPO}/objects" ]] && return
    mkdir -p "${STATE_DIR}"
    # On a new computer, continue from what's already online.
    if ssh "${SERVER}" "test -d '${SERVER_DIR}/repo/objects'"; then
        say "Fetching the published repository"
        rsync -a "${SERVER}:${SERVER_DIR}/repo/" "${REPO}/"
    else
        ostree --repo="${REPO}" init --mode=archive
    fi
}

cmd_build() {
    need flatpak flatpak-builder ostree dpkg-deb curl python3
    local deb="${1:-}" work="${APP}/build" version
    rm -rf "${work}"; mkdir -p "${work}" "${STATE_DIR}"
    if [[ -n "${deb}" ]]; then
        cp "${deb}" "${work}/indimailbox.deb"
    else
        local base=https://downloads.indomitusgroup.com/indimailbox
        version="$(curl -fsSL "${base}/latest.json" | python3 -c 'import json,sys; print(json.load(sys.stdin)["version"])')"
        [[ "${version}" =~ ^[0-9]+(\.[0-9]+)+$ ]] || die "latest.json has an odd version: ${version}"
        say "Downloading indiMailbox ${version}"
        curl -fL --progress-bar -o "${work}/indimailbox.deb" "${base}/indiMailbox_${version}_amd64.deb"
    fi
    version="$(dpkg-deb -f "${work}/indimailbox.deb" Version)"
    sed -e "s/@VERSION@/${version}/" -e "s/@DATE@/$(date -u +%F)/" \
        "${APP}/${APP}.metainfo.xml.in" > "${work}/${APP}.metainfo.xml"

    say "Building indiMailbox ${version}"
    flatpak remotes --user --columns=name | grep -x flathub >/dev/null \
        || flatpak remote-add --user flathub https://dl.flathub.org/repo/flathub.flatpakrepo
    # A separate repository for trying it out, so nothing unfinished is published.
    rm -rf "${STATE_DIR}/test-repo"
    flatpak-builder --user --install --install-deps-from=flathub --force-clean \
        --default-branch=stable --state-dir="${STATE_DIR}/builder" \
        --repo="${STATE_DIR}/test-repo" "${STATE_DIR}/app" "${APP}/${APP}.yml"
    echo "${version}" > "${STATE_DIR}/built-version"
    say "Built and installed for you. Try it with: ./publish.sh run"
}

cmd_run() { flatpak run --user --branch=stable "${APP}"; }

cmd_publish() {
    need flatpak ostree rsync ssh curl gpg
    [[ -f "${STATE_DIR}/built-version" ]] || die "nothing built yet; run ./publish.sh build first"
    local version sign="${SIGN_ON}"
    version="$(cat "${STATE_DIR}/built-version")"
    if [[ "${sign}" == auto ]]; then
        if gpg --batch --list-secret-keys "${SIGNING_KEY}" >/dev/null 2>&1; then sign=local; else sign=server; fi
    fi

    make_repo
    say "Adding indiMailbox ${version} to the repository"
    flatpak build-commit-from --src-repo="${STATE_DIR}/test-repo" --no-update-summary \
        --subject="indiMailbox ${version}" "${REPO}" "app/${APP}/x86_64/stable"

    if [[ "${sign}" == local ]]; then
        say "Signing on this computer"
        bash -c "${SIGN_COMMANDS}" sign "${REPO}" "${SIGNING_KEY}"
    else
        say "Signing on ${SERVER}"
        ssh "${SERVER}" "command -v flatpak >/dev/null && mkdir -p -m 0700 '${SERVER_WORK_DIR}'" \
            || die "install flatpak on the server first: sudo apt install flatpak"
        rsync -a --delete "${REPO}/" "${SERVER}:${SERVER_WORK_DIR}/repo/"
        # -t so gpg can ask for the key's passphrase, if it has one.
        # shellcheck disable=SC2029
        ssh -t "${SERVER}" "export GPG_TTY=\$(tty); bash -c $(printf %q "${SIGN_COMMANDS}") sign $(printf %q "${SERVER_WORK_DIR}/repo") $(printf %q "${SIGNING_KEY}")"
        rsync -a --delete "${SERVER}:${SERVER_WORK_DIR}/repo/" "${REPO}/"
    fi

    say "Checking the signature the way an IndomitusOS computer will"
    local tmp; tmp="$(mktemp -d)"
    # shellcheck disable=SC2064
    trap "rm -rf '${tmp}'" EXIT
    "${KEY_SCRIPT}" "${tmp}/key.gpg"
    FLATPAK_USER_DIR="${tmp}/fp" flatpak remote-add --user --gpg-import="${tmp}/key.gpg" check "file://${REPO}"
    FLATPAK_USER_DIR="${tmp}/fp" flatpak remote-ls --user check --columns=application | grep -x "${APP}" >/dev/null \
        || die "the repository didn't pass the signature check; nothing was published"
    FLATPAK_USER_DIR="${tmp}/fp" flatpak install --user --noninteractive --no-deps --no-deploy --no-related \
        check "${APP}//stable" >/dev/null || die "indiMailbox didn't pass the signature check; nothing was published"

    cat > "${tmp}/indomitus.flatpakrepo" <<REPOFILE
[Flatpak Repo]
Title=Indomitus Group
Comment=Apps from Indomitus Group
Homepage=https://indomitusgroup.com
Url=${PUBLIC_URL}/repo/
DefaultBranch=stable
GPGKey=$(base64 -w0 < "${tmp}/key.gpg")
REPOFILE
    cat > "${tmp}/indimailbox.flatpakref" <<REFFILE
[Flatpak Ref]
Name=${APP}
Branch=stable
Title=indiMailbox
Url=${PUBLIC_URL}/repo/
SuggestRemoteName=indomitus
IsRuntime=false
RuntimeRepo=https://dl.flathub.org/repo/flathub.flatpakrepo
GPGKey=$(base64 -w0 < "${tmp}/key.gpg")
REFFILE
    chmod 0644 "${tmp}"/*.flatpak*

    say "Uploading"
    local rs=(rsync -a --no-owner --no-group --chmod=D755,F644 "--rsync-path=${SERVER_SUDO:+${SERVER_SUDO} }rsync")
    ssh "${SERVER}" "${SERVER_SUDO} mkdir -p '${SERVER_DIR}/repo'"
    # Files first, then the index that points to them, then clean up, so
    # someone updating at this moment never sees a half-uploaded version.
    "${rs[@]}" --exclude='/summary*' --exclude='/refs' --exclude=/tmp --exclude=/.lock "${REPO}/" "${SERVER}:${SERVER_DIR}/repo/"
    "${rs[@]}" --delete-after --exclude=/tmp --exclude=/.lock "${REPO}/" "${SERVER}:${SERVER_DIR}/repo/"
    "${rs[@]}" "${tmp}/indomitus.flatpakrepo" "${tmp}/indimailbox.flatpakref" "${SERVER}:${SERVER_DIR}/"

    say "Checking the public address"
    FLATPAK_USER_DIR="${tmp}/fp" flatpak remote-add --user --from live "${PUBLIC_URL}/indomitus.flatpakrepo"
    FLATPAK_USER_DIR="${tmp}/fp" flatpak remote-ls --user live --columns=application,version,branch
    say "indiMailbox ${version} is published"
}

case "${1:-}" in
    build)   shift; cmd_build "$@" ;;
    run)     cmd_run ;;
    publish) cmd_publish ;;
    *)       sed -n '2,11p' "$0" | sed 's/^# \{0,1\}//'; exit 1 ;;
esac
