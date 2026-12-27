#!/bin/bash
# Runs as root in the live system, started from the ISO (see live-test.py).
# MODE: start (only see that it starts), window (also open the installer), or
# install (install on the VM's empty disk, without questions).
# shellcheck source=tests/live/common.sh
. "$(dirname "$0")/common.sh"
KICKSTART=/usr/share/anaconda/interactive-defaults.ks
IMAGE=ghcr.io/indomitusgroup/indomitusos:latest
say "HELLO $(. /etc/os-release; echo "${PRETTY_NAME}"), kernel $(uname -r), $([[ -d /sys/firmware/efi ]] && echo UEFI || echo BIOS)"

if wait_steady 300 20 -u liveuser -x cinnamon; then
    pass "the live desktop starts"
else
    fail "the live desktop doesn't start: $(journalctl -b --no-pager -o cat _COMM=lightdm 2>/dev/null \
        | grep -iE 'fail|error|denied' | tail -n 2 | tr '\n' ' ')"
fi
if wait_steady 30 3 -u liveuser -f indomitusos-live-greeting; then
    pass "the window with the choice to install or look around appears"
else
    fail "the first window doesn't appear"
fi
shot live-desktop
if [[ "${MODE}" == start ]]; then
    [[ ! -d /sys/firmware/efi ]] || say "INFO $(mokutil --sb-state 2>&1 | head -n 1)"
    finish
fi

[[ "$(findmnt -no FSTYPE /var/tmp)" == tmpfs && "$(findmnt -no FSTYPE /var/lib/containers)" == tmpfs ]] \
    || fail "there's no room set aside for the installer's temporary files"
STORED="$(skopeo inspect --no-tags --format '{{.Digest}}' "containers-storage:${IMAGE}" 2>&1 | tail -n 1)"
if [[ "${STORED}" == sha256:* && ( -z "${DIGEST}" || "${STORED}" == "${DIGEST}" ) ]]; then
    pass "the ISO has the published image, unchanged"
else
    fail "the image on the ISO isn't the published one: ${STORED}, expected ${DIGEST}"
fi
systemctl is-active --quiet sshd.service sshd.socket && fail "remote login (sshd) is on in the live system"
failed_units

if [[ "${MODE}" == window ]]; then
    # What the button in the first window does
    pkill -u liveuser -f indomitusos-live-greeting
    session_of liveuser || fail "couldn't get into the live user's session"
    runuser -u liveuser -- env -i "${SESSION[@]}" setsid /usr/bin/liveinst >/tmp/liveinst.out 2>&1 </dev/null 3>&- &
    for _ in {1..90}; do
        [[ -e /run/anaconda/backend_ready ]] && break
        sleep 2
    done
    if [[ -e /run/anaconda/backend_ready ]] && wait_steady 60 40 -f 'firefox.*(anaconda|--new-instance)'; then
        pass "the installer opens"
    else
        fail "the installer doesn't open: $(tail -n 3 /tmp/liveinst.out | tr '\n' ' ')"
    fi
    shot installer
    if grep -qE "'indomitusos' profile (is detected|configuration)" /tmp/anaconda.log 2>/dev/null; then
        pass "the installer uses IndomitusOS's settings"
    else
        fail "the installer doesn't use IndomitusOS's settings: $(grep -i profile /tmp/anaconda.log | head -n 2 | tr '\n' ' ')"
    fi
fi

if [[ "${MODE}" == install ]]; then
    # The answers that people give in the window. German, to see that the disk's
    # passphrase is asked for with the keyboard layout that was chosen.
    cat >> "${KICKSTART}" <<KS

lang en_US.UTF-8
keyboard --vckeymap=de --xlayouts=de
timezone America/New_York --utc
clearpart --all --initlabel
autopart --encrypted --passphrase=${PASSPHRASE}
rootpw --lock
user --name=tester --groups=wheel --plaintext --password=${PASSPHRASE}
KS
    BEGAN=${SECONDS}
    ANACONDA_PRODUCTNAME=IndomitusOS ANACONDA_PRODUCTVERSION="$(. /etc/os-release; echo "${VERSION_ID}")" \
        ANACONDA_ISFINAL=true PATH="/usr/sbin:/usr/bin:${PATH}" \
        timeout 2400 anaconda --liveinst --cmdline >/tmp/install.out 2>&1 </dev/null 3>&-
    code=$?
    if (( code == 0 )) && grep -q 'ostree-image-signed:' /tmp/indomitusos-signing.log 2>/dev/null; then
        pass "installing works ($(( (SECONDS - BEGAN) / 60 )) minutes)"
    else
        fail "installing doesn't work (exit ${code}): $(grep -v '^\s*$' /tmp/install.out | tail -n 4 | tr '\n' ' ' | cut -c1-900)"
    fi
    say "INFO least memory left: $(awk '/MemAvailable/ { print int($2 / 1024) }' /proc/meminfo) MB at the end; /var/tmp uses $(du -sm /var/tmp 2>/dev/null | cut -f1) MB"
    sync
fi
for log in /tmp/liveinst.out /tmp/install.out /tmp/indomitusos-*.log /tmp/anaconda.log /tmp/program.log /tmp/storage.log; do
    [[ ! -e "${log}" ]] || tail -n 1500 "${log}" | send_log "${log##*/}"
done
finish
