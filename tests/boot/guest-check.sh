#!/bin/bash
# Runs as root inside the test VM (boot-test.py passes it in; it isn't part of
# the image). Reports over a virtual serial port, one line at a time:
#   PASS/FAIL/WARN text, SHOT name (take a screenshot), J line (system log), DONE
# FAIL stops the image from being published. WARN is only reported.
PORT="${BOOT_TEST_PORT:-/dev/virtio-ports/org.indomitus.boottest}"
for _ in {1..30}; do [[ -e "${PORT}" ]] && break; sleep 1; done
exec 3>"${PORT}"
say()  { printf '%s\n' "$*" >&3; }
pass() { say "PASS $*"; }
warn() { say "WARN $*"; }
fail() { say "FAIL $*"; }
shot() { say "SHOT $1"; sleep "${SHOT_WAIT:-8}"; }
say "HELLO $(. /etc/os-release; echo "${PRETTY_NAME}"), kernel $(uname -r)"

# wait_steady SECONDS HOLD PGREP-ARGS... : a matching program starts within
# SECONDS and the same one is still running HOLD seconds later.
wait_steady() {
    local limit="$1" hold="$2" end first; shift 2
    end=$((SECONDS + limit))
    while (( SECONDS < end )); do
        first="$(pgrep -o "$@")" || { sleep 2; continue; }
        sleep "${hold}"
        [[ "$(pgrep -o "$@")" == "${first}" ]] && return 0
    done
    return 1
}

# --- Must work ------------------------------------------------------------
if wait_steady 300 15 -x slick-greeter; then
    pass "the login screen appears and stays up"
else
    fail "the login screen didn't appear (or kept crashing)"
fi
shot login-screen

for unit in lightdm NetworkManager ufw; do
    if systemctl is-active --quiet "${unit}.service"; then
        pass "${unit} is running"
    else
        fail "${unit} isn't running"
    fi
done

if [[ "$(getenforce 2>/dev/null)" == Enforcing ]]; then
    pass "SELinux is enforcing"
else
    fail "SELinux isn't enforcing"
fi

UFW="$(LC_ALL=C ufw status verbose 2>&1)"
if grep -q '^Status: active' <<< "${UFW}" && grep -q 'deny (incoming)' <<< "${UFW}" \
        && ! grep -q 'ALLOW IN' <<< "${UFW}"; then
    pass "the firewall is on with no ports open"
else
    fail "the firewall is off or has open ports: $(tr '\n' ' ' <<< "${UFW}")"
fi

if bootc status >/dev/null 2>&1; then
    pass "the update system (bootc) works"
else
    fail "bootc status doesn't work: $(bootc status 2>&1 | tail -n 1)"
fi

# --- Reported, but doesn't stop publishing --------------------------------
# Signs in as a throwaway user to see the desktop itself.
if useradd -m tester && echo "tester:$(head -c 18 /dev/urandom | base64)" | chpasswd; then
    restorecon -R "$(getent passwd tester | cut -d: -f6)" 2>/dev/null
    mkdir -p /etc/lightdm/lightdm.conf.d
    printf '[Seat:*]\nautologin-user=tester\nautologin-user-timeout=0\n' \
        > /etc/lightdm/lightdm.conf.d/99-boot-test.conf
    systemctl restart lightdm.service
    if wait_steady 240 25 -u tester -x cinnamon; then
        pass "the Cinnamon desktop starts"
    else
        warn "the Cinnamon desktop didn't start in the test VM"
    fi
    shot desktop

    # App boxes, the way a user would: set up a box, install a program with
    # apt, and run it from the system. Needs to download about 200 MB.
    uid="$(id -u tester)"
    if BOX="$(timeout 600 runuser -u tester -- env HOME="$(getent passwd tester | cut -d: -f6)" \
            XDG_RUNTIME_DIR="/run/user/${uid}" DBUS_SESSION_BUS_ADDRESS="unix:path=/run/user/${uid}/bus" \
            bash -c 'cd && apt install -y hello && ~/.local/bin/hello' 2>&1 </dev/null)" \
            && grep -q 'Hello, world!' <<< "${BOX}"; then
        pass "app boxes work (apt install, then running the program)"
    else
        warn "app boxes don't work: $(tail -n 2 <<< "${BOX}" | tr '\n' ' ')"
    fi
    if docker --version 2>/dev/null | grep -qi podman; then
        pass "the docker command runs Podman"
    else
        warn "the docker command doesn't run Podman"
    fi
else
    warn "couldn't create a test user, so the desktop wasn't checked"
fi

if compgen -G '/usr/lib64/libfprint-2/tod-1/*cv3plus*.so*' >/dev/null \
        && compgen -G '/usr/share/indomitusos/fprint-fw/.broadcomCv3plusFW/*.bin' >/dev/null; then
    pass "the Dell fingerprint driver and its firmware are included"
else
    warn "the Dell fingerprint driver or its firmware is missing (its COPR may be down; see the build log)"
fi

while read -r unit _; do
    [[ -n "${unit}" ]] && warn "service failed: ${unit}"
done < <(systemctl list-units --failed --plain --no-legend)

swapon --show=NAME --noheadings | grep swapfile >/dev/null \
    || warn "the swap file isn't in use"

# SELinux denials on this first boot, each distinct one once.
while read -r count line; do
    [[ -n "${line}" ]] && warn "SELinux denial (${count}x): ${line}"
done < <(journalctl -b --no-pager -o cat 2>/dev/null | grep -E 'avc: +denied' \
    | sed -E 's/^.*(avc: +denied)/\1/; s/ (pid|ino)=[0-9]+//g' | sort | uniq -c)

journalctl -b --no-pager -o short-monotonic 2>/dev/null | tail -n 6000 | sed 's/^/J /' >&3
say DONE
