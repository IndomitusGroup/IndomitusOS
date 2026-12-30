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
check "the question for the passphrase is told the chosen keyboard layout" \
    "the question for the passphrase isn't told the chosen keyboard layout" grep -qw 'vconsole.keymap=de' /proc/cmdline
[[ "${MODE}" != secure ]] || secure_boot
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

# ... and with another key, updates are refused. With the right one, they work again.
KEY=/etc/pki/containers/indomitusos.pub
look_again() {
    : > /run/live-test-out
    timeout 240 systemd-run --quiet --wait --collect --property="StandardOutput=file:/run/live-test-out" \
        --property="StandardError=file:/run/live-test-out" bootc upgrade --check
}
cp "${KEY}" /root/real-key.pub
openssl ecparam -name prime256v1 -genkey -noout 2>/dev/null | openssl ec -pubout -out "${KEY}" 2>/dev/null
look_again
WRONG="$(cat /run/live-test-out)"
cat /root/real-key.pub > "${KEY}"
look_again
if grep -qE '^(Update available|No changes)' <<< "${WRONG}"; then
    fail "an update signed with a different key was accepted"
elif ! grep -qiE 'signature|rejected' <<< "${WRONG}" || ! grep -qE '^(Update available|No changes)' /run/live-test-out; then
    warn "couldn't test an update signed with a different key: $(tail -n 2 <<< "${WRONG}" | tr '\n' ' ')"
else
    pass "an update signed with a different key is refused"
fi

ABOUT="$(LC_ALL=C firewall-cmd --list-all 2>&1)"
# Every zone that a network uses, and not only the one for new networks
ACTIVE="$(firewall-cmd --get-active-zones 2>/dev/null | grep -vE '^ ' | sed 's/ (.*//' | grep -vx public | tr '\n' ' ')"
if [[ "$(firewall-cmd --state 2>&1)" == running && "$(firewall-cmd --get-default-zone)" == public ]] \
        && grep -qx '  services: dhcpv6-client' <<< "${ABOUT}" && ! grep -qE '^  ports: *[^ ]' <<< "${ABOUT}" \
        && ! grep -qE '^  (protocols|forward-ports|source-ports): *[^ ]|^\s+rule ' <<< "${ABOUT}" && [[ -z "${ACTIVE}" ]]; then
    pass "nothing is open to other computers"
else
    fail "something is open to other computers: $(tr '\n' ' ' <<< "${ABOUT}") ${ACTIVE:+(other zones: ${ACTIVE})}"
fi
ON=""
for unit in sshd.service sshd.socket; do
    if systemctl is-active --quiet "${unit}" || systemctl is-enabled --quiet "${unit}" 2>/dev/null; then ON+="${unit} "; fi
done
check "remote login (sshd) is off" "remote login is on: ${ON}" test -z "${ON}"
# Labels: what signing in and a person's own files depend on has to be right.
LABELS="$(restorecon -nRv /etc /var/lib /var/log /var/home /var/roothome /boot 2>/dev/null | grep 'Would relabel')"
# Not worth a word: SELinux gives any new folder called "shared" there the label
# for containers, and some Flatpak runtimes have one. Apps read it all the same.
LABELS="$(grep -vE '^Would relabel /var/lib/flatpak/.*:container_ro_file_t:' <<< "${LABELS}")"
BAD="$(grep -E 'Would relabel (/var/home|/var/roothome|/boot|/etc/(passwd|shadow|group|gshadow|subuid|subgid|fstab|crypttab|hostname|locale\.conf|vconsole\.conf|localtime|sudoers|ssh|pam\.d|lightdm|containers|pki|NetworkManager|selinux|X11)\b)' <<< "${LABELS}")"
check "home folders and system files have the right SELinux labels" \
    "files that matter have the wrong SELinux label: $(head -n 3 <<< "${BAD}" | tr '\n' ' ')" test -z "${BAD}"
[[ -z "${LABELS}" || -n "${BAD}" ]] || warn "$(wc -l <<< "${LABELS}") files have the wrong SELinux label, such as: $(head -n 3 <<< "${LABELS}" | tr '\n' ' ')"
# What gives the live system's user every right, without a password
LEFT="$(for path in /etc/sudoers.d/liveuser /etc/polkit-1/rules.d/00-live.rules /etc/lightdm/lightdm.conf.d/99-live.conf \
        /etc/systemd/system-preset/00-live.preset /etc/xdg/autostart/indomitusos-live-greeting.desktop \
        /usr/bin/indomitusos-live-greeting /usr/libexec/indomitusos-installer-efi; do
    [[ ! -e "${path}" ]] || echo "${path}"
done; getent passwd liveuser; grep -rlE '^[^#]*NOPASSWD' /etc/sudoers /etc/sudoers.d 2>/dev/null; grep -rlE '^autologin-user=.' /etc/lightdm 2>/dev/null)"
check "nothing of the live system is left on it" "left from the live system: $(tr '\n' ' ' <<< "${LEFT}")" test -z "${LEFT}"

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
