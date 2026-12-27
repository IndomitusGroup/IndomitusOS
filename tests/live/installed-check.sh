#!/bin/bash
# Runs as root in the system that live-check.sh installed (see live-test.py).
# shellcheck source=tests/live/common.sh
. "$(dirname "$0")/common.sh"
say "HELLO $(. /etc/os-release; echo "${PRETTY_NAME}"), kernel $(uname -r)"

if wait_steady 300 15 -x slick-greeter; then
    pass "the installed system starts and shows the login screen"
else
    fail "the installed system doesn't get to the login screen"
fi
shot login-screen

ROOT="$(findmnt -no SOURCE /sysroot | sed 's/\[.*//')"
if [[ "$(lsblk -no TYPE "${ROOT}" | head -n 1)" == crypt ]]; then
    pass "the disk is encrypted, and it opened with the passphrase"
else
    fail "the disk isn't encrypted (${ROOT})"
fi
check "the filesystem is ext4" "the filesystem is $(findmnt -no FSTYPE /sysroot), not ext4" \
    test "$(findmnt -no FSTYPE /sysroot)" = ext4
BOOT="$(( $(lsblk -bno SIZE "$(findmnt -no SOURCE /boot)" | head -n 1) / 1048576 ))"
USED="$(df --output=used -m /boot | tail -n 1 | tr -d ' ')"
if (( BOOT >= 4900 && BOOT <= 5300 )); then
    pass "/boot has ${BOOT} MB, of which this version uses ${USED}"
else
    fail "/boot has ${BOOT} MB, not 5 GB"
fi
check "SELinux is enforcing" "SELinux isn't enforcing" test "$(getenforce)" = Enforcing
check "the computer is called indomitusos" "the computer is called $(hostname)" test "$(hostname)" = indomitusos
check "the user account is there and may administer" "the user account isn't set up right: $(id tester 2>&1)" \
    bash -c 'id -nG tester | grep -qw wheel'
grep -qw 'vconsole.keymap=de' /proc/cmdline || warn "the question for the passphrase isn't told the chosen keyboard layout"
check "there's a picture while starting, instead of messages" "messages are shown while starting, instead of a picture" \
    bash -c 'grep -qw rhgb /proc/cmdline && grep -qw quiet /proc/cmdline'

# Updates: signed ones only, and what's installed isn't offered again
if grep -qx 'container-image-reference=ostree-image-signed:docker://ghcr.io/indomitusgroup/indomitusos:latest' \
        /sysroot/ostree/deploy/*/deploy/*.origin; then
    pass "updates have to be signed"
else
    fail "updates don't have to be signed: $(cat /sysroot/ostree/deploy/*/deploy/*.origin | tr '\n' ' ')"
fi
# As a service of its own, where SELinux gives bootc what it has on a real system
as_service() {
    systemd-run --quiet --wait --collect --property="StandardOutput=file:/run/live-test-out" \
        --property="StandardError=file:/run/live-test-out" "$@"
}
as_service bootc status --json
RUNNING="$(jq -r '.status.booted.image.imageDigest // ""' /run/live-test-out 2>/dev/null)"
if [[ -n "${RUNNING}" && ( -z "${DIGEST}" || "${RUNNING}" == "${DIGEST}" ) ]]; then
    pass "exactly the published image is installed"
else
    fail "the installed image is ${RUNNING:-unknown}, not the published ${DIGEST}"
fi
for _ in {1..30}; do nm-online -q -t 2 && break; done
: > /run/live-test-out
timeout 240 systemd-run --quiet --wait --collect --property="StandardOutput=file:/run/live-test-out" \
    --property="StandardError=file:/run/live-test-out" bootc upgrade --check
if grep -q 'No changes' /run/live-test-out; then
    pass "no update is offered for what was just installed"
elif [[ "$(skopeo inspect --no-tags --format '{{.Digest}}' docker://ghcr.io/indomitusgroup/indomitusos:latest 2>/dev/null)" != "${RUNNING}" ]]; then
    warn "couldn't tell if a false update is offered: a newer image has been published"
else
    fail "an update is offered for what was just installed: $(tail -n 3 /run/live-test-out | tr '\n' ' ')"
fi

ABOUT="$(LC_ALL=C firewall-cmd --list-all 2>&1)"
if [[ "$(firewall-cmd --state 2>&1)" == running && "$(firewall-cmd --get-default-zone)" == public ]] \
        && grep -qx '  services: dhcpv6-client' <<< "${ABOUT}" && ! grep -qE '^  ports: *[^ ]' <<< "${ABOUT}" \
        && ! systemctl is-active --quiet sshd.service && ! systemctl is-enabled --quiet sshd.service 2>/dev/null; then
    pass "nothing is open to other computers"
else
    fail "something is open to other computers: $(tr '\n' ' ' <<< "${ABOUT}")"
fi
WRONG="$(restorecon -nRv /etc /var/lib /var/home /var/roothome /boot 2>/dev/null | grep -c 'Would relabel')"
(( WRONG == 0 )) || warn "${WRONG} files have the wrong SELinux label, such as: $(restorecon -nRv /etc /var/lib /var/home /var/roothome /boot 2>/dev/null | grep 'Would relabel' | head -n 3 | tr '\n' ' ')"
id liveuser >/dev/null 2>&1 && fail "the live system's user is on the installed system"

# Sign in and look at the desktop
mkdir -p /etc/lightdm/lightdm.conf.d
printf '[Seat:*]\nautologin-user=tester\nautologin-user-timeout=0\n' > /etc/lightdm/lightdm.conf.d/99-live-test.conf
systemctl restart lightdm.service
if wait_steady 240 25 -u tester -x cinnamon; then
    pass "the new user's desktop starts"
else
    fail "the new user's desktop doesn't start"
fi
shot desktop
failed_units
finish
