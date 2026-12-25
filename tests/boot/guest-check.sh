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

KERNELS="$(ls /usr/lib/modules)"
if [[ "${KERNELS}" == "$(uname -r)" ]]; then
    pass "the image has one kernel, and it's running"
else
    fail "kernels in the image: $(tr '\n' ' ' <<< "${KERNELS}"); running: $(uname -r)"
fi

if bootc status >/dev/null 2>&1; then
    pass "the update system (bootc) works"
else
    fail "bootc status doesn't work: $(bootc status 2>&1 | tail -n 1)"
fi

LOOPS="$(journalctl -b --no-pager -o cat 2>/dev/null | grep 'deleted to break ordering cycle')"
if [[ -z "${LOOPS}" ]]; then
    pass "no services wait for each other in a loop"
else
    fail "services wait for each other in a loop: $(head -n 3 <<< "${LOOPS}" | tr '\n' ' ')"
fi

# Updates, the way an installed computer gets them: point this system at the
# published image, as the installer does, and look for an update. Then again
# with a different signing key, which has to be refused.
KEY=/etc/pki/containers/indomitusos.pub
SCOPE="$(jq -r --arg key "${KEY}" '.transports.docker | to_entries[]
    | select(.value[0].keyPath == $key).key' /etc/containers/policy.json 2>/dev/null)"
nm-online -q -t 60
mount -o remount,rw /sysroot
UPDATE="$(bootc switch --mutate-in-place --enforce-container-sigpolicy --transport registry \
    "${SCOPE}/indomitusos:latest" 2>&1 && timeout 180 bootc upgrade --check 2>&1)"
if grep -qE '^(Update available|No changes)' <<< "${UPDATE}"; then
    pass "checking for updates works, with the signature verified"
    if CHECK="$(/usr/libexec/indomitusos-update-check 2>&1)" \
            && [[ "$(jq -r .system /run/indomitusos/updates.json 2>/dev/null)" =~ ^(available|none)$ ]] \
            && ! grep -q "Couldn't read" <<< "${CHECK}"; then
        pass "the update checker works"
    else
        warn "the update checker has a problem: $(tail -n 2 <<< "${CHECK}" | tr '\n' ' ')"
    fi
    cp "${KEY}" /root/real-key.pub
    openssl ecparam -name prime256v1 -genkey -noout 2>/dev/null | openssl ec -pubout -out "${KEY}" 2>/dev/null
    WRONG="$(timeout 180 bootc upgrade --check 2>&1)"
    if grep -qE '^(Update available|No changes)' <<< "${WRONG}"; then
        fail "an update signed with a different key was accepted"
    else
        pass "an update signed with a different key is refused"
    fi
    cat /root/real-key.pub > "${KEY}"
elif grep -qE 'insecureAcceptAnything|policy\.json' <<< "${UPDATE}"; then
    fail "installed systems couldn't update: $(tail -n 2 <<< "${UPDATE}" | tr '\n' ' ')"
else
    warn "couldn't check for updates: $(tail -n 2 <<< "${UPDATE}" | tr '\n' ' ')"
fi

# The base below the desktop (build_files/scripts/base.sh).
if systemctl is-enabled --quiet sshd.service 2>/dev/null || systemctl is-active --quiet sshd.service sshd.socket; then
    fail "remote login (sshd) is on"
else
    pass "remote login (sshd) is off"
fi
if [[ -z "$(find /etc/machine-id -size 33c 2>/dev/null)" ]]; then
    fail "the system has no machine ID of its own"
fi
for account in root lightdm polkitd; do
    getent passwd "${account}" >/dev/null || fail "the system account ${account} doesn't exist"
done

# --- Reported, but doesn't stop publishing --------------------------------
# Fedora's installer writes an fstab line for "/", which this disk doesn't have
# (bootc made it, without the installer). It must not make a service fail.
cp /etc/fstab /root/fstab 2>/dev/null || : > /root/fstab
echo "UUID=$(findmnt -no UUID /sysroot) / ext4 defaults 1 1" >> /etc/fstab
systemctl restart systemd-remount-fs.service 2>/dev/null
if systemctl is-failed --quiet systemd-remount-fs.service; then
    warn "systemd-remount-fs fails with the fstab the installer writes"
    systemctl reset-failed systemd-remount-fs.service
else
    pass "the fstab the installer writes doesn't make a service fail"
fi
cat /root/fstab > /etc/fstab

for unit in systemd-resolved chronyd tuned cups.socket avahi-daemon ModemManager systemd-oomd; do
    systemctl is-active --quiet "${unit}" || warn "${unit} isn't running"
done
if [[ "$(readlink -m /etc/resolv.conf)" != /run/systemd/resolve/* ]]; then
    warn "/etc/resolv.conf isn't managed by systemd-resolved: $(stat -c '%F, %s bytes' /etc/resolv.conf 2>&1)"
fi
LISTENING="$(ss -Hltunp 2>/dev/null | awk '$5 !~ /^(127\.|\[::1\])/ { print $1, $5, $7 }' | tr '\n' ';')"
pass "programs listening, all behind the firewall: ${LISTENING:-none}"
swapon --show=NAME --noheadings | grep zram >/dev/null || warn "compressed swap (zram) isn't in use"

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

    # Cinnamon only notices apps from boxes if this folder was there first.
    MADE="$(stat -c %W /var/home/tester/.local/share/applications 2>/dev/null || echo 0)"
    STARTED=$(( $(date +%s) - $(ps -o etimes= -p "$(pgrep -u tester -x cinnamon | head -n 1)" 2>/dev/null || echo 0) ))
    if (( MADE > 0 && MADE <= STARTED )); then
        pass "apps from boxes show up in the menu right away"
    else
        warn "the folder for a user's own menu entries wasn't there before the desktop started"
    fi

    PROMPT="$(runuser -u tester -- env HOME=/home/tester bash -c \
        'cd /var/home/tester && exec bash -ic '"'"'p="\w"; echo "${p@P}"'"'" 2>/dev/null </dev/null | tail -n 1)"
    if [[ "${PROMPT}" == "~" ]]; then
        pass "the terminal prompt shows the home folder as ~"
    else
        warn "the terminal prompt shows the home folder as ${PROMPT:-nothing}"
    fi

    # Open every app in the image and see that it stays open. The settings for
    # reaching the desktop come from a program that's already running in it.
    SESSION=()
    while IFS= read -r -d '' line; do
        [[ "${line}" == [A-Za-z_]*=* ]] && SESSION+=("${line}")
    done < <(cat "/proc/$(pgrep -u tester -o '^(csd-|nemo-desktop)')/environ" 2>/dev/null)
    BROKEN=()
    TRIED=0
    for app in pix xed xreader xviewer nemo velocitty indiedit superlight clockenstein-calendar bulky \
            sticky thingy unfold xepub webapp-manager clockenstein-clocks gufw cinnamon-settings \
            indomitusos-welcome indomitusos-armory; do
        if ! command -v "${app}" >/dev/null; then BROKEN+=("${app} (not installed)"); continue; fi
        TRIED=$((TRIED + 1))
        timeout --kill-after=3 8 runuser -u tester -- env -i "${SESSION[@]}" "${app}" \
            >/tmp/app.log 2>&1 </dev/null
        code=$?
        # 124 means it was still open. Some hand over to a copy that's already
        # running and end normally.
        if [[ ${code} -ne 124 && ${code} -ne 137 && ${code} -ne 0 ]]; then
            BROKEN+=("${app} (exit ${code}: $(grep -v '^$' /tmp/app.log | tail -n 1 | cut -c1-200))")
        fi
    done
    if (( ${#SESSION[@]} == 0 )); then
        warn "couldn't open the apps: no running desktop to open them in"
    elif (( ${#BROKEN[@]} == 0 )); then
        pass "${TRIED} apps open"
    else
        for app in "${BROKEN[@]}"; do warn "app doesn't open: ${app}"; done
    fi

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
    # Armory: every repository's apps are listed, and one from each installs
    # and is in the menu. Sets up two more boxes.
    HOME_DIR="$(getent passwd tester | cut -d: -f6)"
    as_tester() {
        timeout 600 runuser -u tester -- env HOME="${HOME_DIR}" XDG_RUNTIME_DIR="/run/user/${uid}" \
            DBUS_SESSION_BUS_ADDRESS="unix:path=/run/user/${uid}/bus" "$@" 2>&1 </dev/null
    }
    for source in fedora debian ubuntu; do
        COUNT="$(as_tester indomitusos-armory --stats | sed -n "s/^  ${source^}: \([0-9]*\),.*/\1/p")"
        if (( ${COUNT:-0} < 500 )); then
            warn "Armory lists ${COUNT:-no} apps from ${source^}"
            continue
        fi
        if OUT="$(as_tester indomitusos-armory --install "${source}" galculator)" \
                && grep -q '^Exec=.* -- env GTK_USE_PORTAL=1 ' \
                    "${HOME_DIR}/.local/share/applications/${source}-apps-galculator.desktop" \
                && as_tester distrobox enter --no-tty --name "${source}-apps" -- test -x /usr/bin/galculator; then
            pass "Armory lists ${COUNT} apps from ${source^}, and installs them"
        else
            warn "Armory couldn't install an app from ${source^}: $(tail -n 3 <<< "${OUT}" | tr '\n' ' ')"
        fi
    done
    # Firefox is a Flatpak that installs on first boot, so give it time to download.
    for _ in $(seq 60); do
        flatpak info --system org.mozilla.firefox >/dev/null 2>&1 && break
        sleep 10
    done
    FF="$(timeout 60 runuser -u tester -- env HOME="$(getent passwd tester | cut -d: -f6)" \
        XDG_RUNTIME_DIR="/run/user/${uid}" DBUS_SESSION_BUS_ADDRESS="unix:path=/run/user/${uid}/bus" \
        flatpak run --command=sh org.mozilla.firefox -c \
        'grep -c DisableTelemetry /app/etc/firefox/policies/policies.json; ls /usr/share/runtime/share/themes' 2>&1 </dev/null)"
    if grep -qx 1 <<< "${FF}"; then
        pass "Firefox installed on first boot, with IndomitusOS's privacy settings"
    else
        warn "Firefox isn't installed, or doesn't see its privacy settings: $(tail -n 2 <<< "${FF}" | tr '\n' ' ')"
    fi
    if grep -qx Indomitus-Classic <<< "${FF}"; then
        pass "Flatpak apps can use the Indomitus Classic theme"
    else
        warn "Flatpak apps can't see the Indomitus Classic theme"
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

# Asks for a virus scan the way an app does, with a definition for a harmless
# test text so it doesn't depend on the real ones being downloaded yet.
SAMPLE="IndomitusOS boot test sample"
printf '%s:%s:BootTest\n' "$(printf %s "${SAMPLE}" | md5sum | cut -d' ' -f1)" "${#SAMPLE}" \
    > /var/lib/clamav/boot-test.hdb
chmod 0644 /var/lib/clamav/boot-test.hdb
SCAN="$(timeout 180 runuser -u nobody -- python3 -c '
import socket, struct, sys
data = sys.argv[1].encode()
s = socket.socket(socket.AF_UNIX)
s.connect("/run/clamd.scan/clamd.sock")
s.sendall(b"nINSTREAM\n" + struct.pack("!L", len(data)) + data + bytes(4))
print(s.makefile().read().strip())' "${SAMPLE}" 2>&1 | tail -n 1)"
SCAN="${SCAN:-$(journalctl -b -t indomitusos-scan -o cat | tail -n 1)}"
rm -f /var/lib/clamav/boot-test.hdb
if grep -q 'BootTest.* FOUND' <<< "${SCAN}"; then
    pass "apps can ask for a virus scan"
else
    warn "apps can't ask for a virus scan: ${SCAN:-no answer}"
fi

while read -r unit _; do
    [[ -n "${unit}" ]] && warn "service failed: ${unit}"
done < <(systemctl list-units --failed --plain --no-legend)

swapon --show=NAME --noheadings | grep swapfile >/dev/null \
    || warn "the swap file isn't in use"

if [[ "$(stat -c %C /var/cache/lightdm 2>/dev/null)" == *:xdm_var_lib_t:* ]]; then
    pass "the login screen's cache folder exists, with its SELinux label"
else
    warn "the login screen's cache folder is missing or mislabeled: $(stat -c '%C %a' /var/cache/lightdm 2>&1)"
fi

# SELinux denials on this first boot, each distinct one once.
while read -r count line; do
    [[ -n "${line}" ]] && warn "SELinux denial (${count}x): ${line}"
done < <(journalctl -b --no-pager -o cat 2>/dev/null | grep -E 'avc: +denied' \
    | sed -E 's/^.*(avc: +denied)/\1/; s/ (pid|ino)=[0-9]+//g' | sort | uniq -c)

journalctl -b --no-pager -o short-monotonic 2>/dev/null | tail -n 6000 | sed 's/^/J /' >&3
say DONE
