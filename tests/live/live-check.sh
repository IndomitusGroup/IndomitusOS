#!/bin/bash
# Runs as root in the live system, started from the ISO (see live-test.py).
# MODE: secure (only see that it starts, with Secure Boot), window (also open the installer), or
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
if [[ "${MODE}" == secure ]]; then
    secure_boot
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
    # What the installer is going to make, before spending the time on it. The
    # installed system's own test looks at what it did make.
    PLAN="$(python3 - 2>&1 3>&- <<'PY' | tail -n 1
from pyanaconda.modules.storage.partitioning.automatic.utils import get_default_partitioning
print(*(int(p.size) // 1048576 for p in get_default_partitioning() if p.mountpoint == "/boot"))
PY
)"
    case "${PLAN}" in
        5120) pass "the installer plans 5 GB for /boot" ;;
        *[!0-9]*|"") say "INFO couldn't ask the installer about /boot: ${PLAN}" ;;
        *) fail "the installer plans ${PLAN} MB for /boot, not 5 GB"; NO_INSTALL=1 ;;
    esac
fi
if [[ "${MODE}" == install && -z "${NO_INSTALL:-}" ]]; then
    # The answers that people give in the window, in a file. German, to see that
    # the disk's passphrase is asked for with the keyboard layout that was
    # chosen. (xconfig: without the window, Anaconda would set up a system that
    # starts without a desktop.)
    cp "${KICKSTART}" /tmp/answers.ks
    cat >> /tmp/answers.ks <<KS

lang en_US.UTF-8
keyboard --vckeymap=de --xlayouts=de
timezone America/New_York --utc
zerombr
clearpart --all --initlabel
autopart --encrypted --passphrase=${PASSPHRASE}
rootpw --lock
user --name=tester --groups=wheel --plaintext --password=${PASSPHRASE}
xconfig --startxonboot
KS
    # On a live system, Anaconda doesn't take answers from a file. Only this
    # check is changed, and only in this VM.
    STARTUP="$(find /usr/lib64/python3.* /usr/lib/python3.* -path '*/pyanaconda/startup_utils.py' 2>/dev/null | head -n 1)"
    sed -i 's/ and not options\.liveinst:$/:/' "${STARTUP}"
    grep -q '^    if options\.ksfile:$' "${STARTUP}" || warn "Anaconda has changed: the test can't give it a file with answers"
    rm -f "$(dirname "${STARTUP}")"/__pycache__/startup_utils.*.pyc

    # As liveinst does: as root, but in the live user's session. The empty lines
    # are for "Press ENTER to quit" at the end.
    session_of liveuser || fail "couldn't get into the live user's session"
    BEGAN=${SECONDS}
    env "${SESSION[@]}" HOME=/root PATH="/usr/sbin:/usr/bin" PKEXEC_UID="$(id -u liveuser)" \
        ANACONDA_PRODUCTNAME=IndomitusOS ANACONDA_PRODUCTVERSION="$(. /etc/os-release; echo "${VERSION_ID}")" \
        ANACONDA_ISFINAL=true \
        timeout 2400 anaconda --liveinst --cmdline --kickstart /tmp/answers.ks \
        >/tmp/install.out 2>&1 < <(yes '') 3>&-
    code=$?
    if grep -q 'The installation has finished' /tmp/anaconda.log && grep -qs 'ostree-image-signed:' /tmp/indomitusos-signing.log; then
        pass "installing works ($(( (SECONDS - BEGAN) / 60 )) minutes)"
        (( code == 0 )) || say "INFO Anaconda ended with ${code}"
    else
        fail "installing doesn't work (exit ${code}): $(grep -v '^\s*$' /tmp/install.out | tail -n 5 | tr '\n' ' ' | cut -c1-1200)"
        # What's needed to see why, without downloading the logs
        while IFS= read -r line; do warn "installer: ${line:0:400}"; done < <(
            grep -hE 'ERR|CRT|WRN' /tmp/anaconda.log | tail -n 6
            grep -hE 'bootc|error|ERROR|skopeo' /tmp/program.log | tail -n 10)
    fi
    # What the installer noted about boot files that were there: none, here
    [[ ! -s /run/indomitusos-installer-efi ]] || fail "the installer found boot files on an empty disk"
    say "INFO least memory left: $(awk '/MemAvailable/ { print int($2 / 1024) }' /proc/meminfo) MB at the end; /var/tmp uses $(du -sm /var/tmp 2>/dev/null | cut -f1) MB"
    sync
fi
for log in /tmp/liveinst.out /tmp/install.out /tmp/indomitusos-*.log /tmp/anaconda.log /tmp/program.log /tmp/storage.log; do
    [[ ! -e "${log}" ]] || tail -n 1500 "${log}" | send_log "${log##*/}"
done
finish
