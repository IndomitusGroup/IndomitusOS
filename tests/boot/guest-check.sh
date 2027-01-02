#!/bin/bash
# Runs as root inside the test VM (boot-test.py passes it in; it isn't part of
# the image). Reports over a virtual serial port, one line at a time:
#   PASS/FAIL/WARN text, SHOT name (take a screenshot), J line (system log), DONE
# FAIL stops the image from being published. WARN is only reported. EXTRAS says
# that what's left is only reported, so running out of time then isn't a FAIL.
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

for unit in lightdm NetworkManager firewalld; do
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

# The firewall: on, nothing open in either zone, and really so. The last part
# makes a second "computer" (a network namespace) and tries to connect from it.
zone_is_closed() {
    local zone="$1" about
    about="$(LC_ALL=C firewall-cmd "--zone=${zone}" --list-all 2>&1)"
    grep -qx '  target: default' <<< "${about}" && grep -qx '  services: dhcpv6-client' <<< "${about}" \
        && ! grep -qE '^  (ports|protocols|forward-ports|source-ports|rich rules): *[^ ]|^\s+rule ' <<< "${about}"
}
if [[ "$(firewall-cmd --state 2>&1)" == running && "$(firewall-cmd --get-default-zone)" == public ]] \
        && zone_is_closed public && zone_is_closed home; then
    pass "the firewall is on with no ports open"
else
    fail "the firewall is off or has open ports: $(LC_ALL=C firewall-cmd --list-all 2>&1 | tr '\n' ' ')"
fi
# (nsenter, not "ip netns exec": SELinux keeps what that starts from connecting
# at all, which looks just like a firewall that works.)
from_outside() {
    nsenter --net=/run/netns/other-computer curl -s -o /dev/null --max-time 4 http://198.51.100.1:8099/ 3>&-
}
if ip netns add other-computer 3>&- && ip link add fwtest0 type veth peer name fwtest1 netns other-computer 3>&- \
        && ip addr add 198.51.100.1/24 dev fwtest0 3>&- && ip link set fwtest0 up 3>&- \
        && ip -n other-computer addr add 198.51.100.2/24 dev fwtest1 3>&- \
        && ip -n other-computer link set fwtest1 up 3>&-; then
    mkdir -p /tmp/fwtest
    python3 -m http.server 8099 --bind 198.51.100.1 --directory /tmp/fwtest >/dev/null 2>&1 3>&- &
    SERVER=$!
    sleep 4
    from_outside; CLOSED=$?
    SAID="$(/usr/libexec/indomitusos-firewall open 8099/tcp everywhere 2>&1)"
    from_outside; OPENED=$?
    /usr/libexec/indomitusos-firewall open 8099/tcp closed
    from_outside; AGAIN=$?
    if (( CLOSED == 0 )); then
        fail "another computer can reach a closed port"
    elif (( OPENED != 0 )); then
        # Then being unreachable before proves nothing either.
        warn "couldn't test the firewall from outside: an open port can't be reached either (${OPENED}) ${SAID}"
    elif (( AGAIN == 0 )) || ! zone_is_closed public; then
        fail "a port that was closed again is still open"
    else
        pass "another computer reaches a port only while it's open"
    fi
    kill "${SERVER}"
    ip link del fwtest0 3>&-
else
    warn "couldn't test the firewall from outside"
fi

# What's open at home closes on another network and opens again at home. Two saved
# networks take turns on a pretend network card.
if nmcli connection add type dummy ifname fwswitch0 con-name fwtest-home autoconnect no \
            ipv4.method manual ipv4.addresses 203.0.113.1/24 ipv6.method disabled >/dev/null 2>&1 \
        && nmcli connection add type dummy ifname fwswitch0 con-name fwtest-cafe autoconnect no \
            ipv4.method manual ipv4.addresses 203.0.113.2/24 ipv6.method disabled >/dev/null 2>&1; then
    HOME_NETWORK="$(nmcli --get-values connection.uuid connection show fwtest-home)"
    SAID="$(/usr/libexec/indomitusos-firewall open 8098/tcp home "${HOME_NETWORK}" 2>&1)"
    ZONES=""
    for network in home cafe home; do
        nmcli --wait 20 connection up "fwtest-${network}" >/dev/null 2>&1
        ZONE="$(firewall-cmd --get-zone-of-interface=fwswitch0 2>&1)"
        ZONES+="${ZONE}:$(firewall-cmd --zone="${ZONE}" --query-port=8098/tcp 2>&1) "
    done
    /usr/libexec/indomitusos-firewall open 8098/tcp closed
    if [[ "${ZONES}" == "home:yes public:no home:yes " ]]; then
        pass "the firewall switches with the network"
    else
        warn "the firewall doesn't switch with the network: ${ZONES}${SAID}"
    fi
    nmcli connection delete fwtest-home fwtest-cafe >/dev/null 2>&1
else
    warn "couldn't test whether the firewall switches with the network"
fi
zone_is_closed home || fail "the firewall test left something open"

# Off for a while, as from Guardroom's switch, and on again by itself
/usr/libexec/indomitusos-firewall-off 1 || fail "the firewall can't be turned off"
OFF="$(systemctl is-active firewalld.service)/$(systemctl is-enabled firewalld.service)"
WAITING="$(systemctl list-units --plain --no-legend 'indomitusos-firewall-on@*.timer')"
for _ in {1..20}; do
    sleep 4
    [[ "$(firewall-cmd --state 2>&1)" == running ]] && break
done
if [[ "${OFF}" == inactive/enabled && "${WAITING}" == *" active waiting "* && "$(firewall-cmd --state 2>&1)" == running ]] \
        && zone_is_closed public; then
    pass "the firewall comes back on by itself"
else
    fail "the firewall doesn't come back on by itself (${OFF}; ${WAITING:-no timer}; now $(firewall-cmd --state 2>&1))"
    /usr/libexec/indomitusos-firewall on
fi

KERNELS="$(ls /usr/lib/modules)"
if [[ "${KERNELS}" == "$(uname -r)" ]]; then
    pass "the image has one kernel, and it's running"
else
    fail "kernels in the image: $(tr '\n' ' ' <<< "${KERNELS}"); running: $(uname -r)"
fi

# These checks run from a script, where SELinux gives bootc fewer permissions
# than it has on a real system. As a service of its own it gets all of them.
# Its output goes through a file: SELinux doesn't let a script like this one
# hand its open files to systemd, which is what --pipe does.
run_bootc() {
    local folder code said
    folder="$(mktemp -d /run/boot-test-bootc.XXXXXX)"
    said="$(timeout 180 systemd-run --quiet --wait --collect --property="StandardOutput=file:${folder}/out" \
        --property="StandardError=file:${folder}/err" bootc "$@" 2>&1)"
    code=$?
    if [[ -e "${folder}/out" ]]; then
        cat "${folder}/out" "${folder}/err"
        return "${code}"
    fi
    warn "bootc couldn't be started as a service of its own: ${said}"
    bootc "$@" 2>&1
}

if STATUS="$(run_bootc status)"; then
    pass "the update system (bootc) works"
else
    fail "bootc status doesn't work: $(tail -n 1 <<< "${STATUS}")"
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
UPDATE="$(run_bootc switch --mutate-in-place --enforce-container-sigpolicy --transport registry \
    "${SCOPE}/indomitusos:latest" && run_bootc upgrade --check)"
if grep -qE '^(Update available|No changes)' <<< "${UPDATE}"; then
    pass "checking for updates works, with the signature verified"
    CHECK_START="$(date '+%Y-%m-%d %H:%M:%S')"
    if systemctl start indomitusos-update-check.service \
            && CHECK="$(journalctl -u indomitusos-update-check.service --since "${CHECK_START}" --no-pager -o cat)" \
            && [[ "$(jq -r .system /run/indomitusos/updates.json 2>/dev/null)" =~ ^(available|none)$ ]] \
            && jq -e '.flatpak_checked > 0 and (.flatpak_apps | length) == .flatpak_updates' \
                /run/indomitusos/updates.json >/dev/null \
            && ! grep -qE "Couldn't (read|start)" <<< "${CHECK}"; then
        pass "the update checker works"
    else
        warn "the update checker has a problem: $(journalctl -u indomitusos-update-check.service \
            --no-pager -o cat | tail -n 3 | tr '\n' ' ')"
    fi
    # The image says what's in it, so an update can say what's new (changes.py).
    if jq -e --arg kernel "$(uname -r)" '. as $all | (.recipe | length) == 64 and (.packages | length) > 500
            and ($kernel | startswith($all.packages["kernel-core"][0]))' /usr/share/indomitusos/contents.json >/dev/null \
            && jq -e '.changes | type == "object"' /run/indomitusos/updates.json >/dev/null; then
        pass "the image says what's in it ($(jq '.packages | length' /usr/share/indomitusos/contents.json) packages, new in the update that's offered: $(jq '.changes.packages // [] | length' /run/indomitusos/updates.json))"
    else
        warn "the image doesn't say right what's in it, so Armory can't show what's new in updates"
    fi
    cp "${KEY}" /root/real-key.pub
    openssl ecparam -name prime256v1 -genkey -noout 2>/dev/null | openssl ec -pubout -out "${KEY}" 2>/dev/null
    WRONG="$(run_bootc upgrade --check)"
    cat /root/real-key.pub > "${KEY}"
    # Refused has to mean refused because of the signature, and not that the
    # registry couldn't be reached just then; with the right key it works again.
    if grep -qE '^(Update available|No changes)' <<< "${WRONG}"; then
        fail "an update signed with a different key was accepted"
    elif ! grep -qiE 'signature|rejected' <<< "${WRONG}"; then
        warn "couldn't test an update signed with a different key: $(tail -n 2 <<< "${WRONG}" | tr '\n' ' ')"
    elif ! grep -qE '^(Update available|No changes)' <<< "$(run_bootc upgrade --check)"; then
        warn "couldn't test an update signed with a different key: now the right one doesn't work either"
    else
        pass "an update signed with a different key is refused"
    fi
elif grep -qE 'insecureAcceptAnything|policy\.json' <<< "${UPDATE}"; then
    fail "installed systems couldn't update: $(tail -n 2 <<< "${UPDATE}" | tr '\n' ' ')"
else
    warn "couldn't check for updates: $(tail -n 2 <<< "${UPDATE}" | tr '\n' ' ')"
fi

# The base below the desktop (build_files/scripts/base.sh).
if systemctl is-enabled --quiet sshd.service 2>/dev/null || systemctl is-enabled --quiet sshd.socket 2>/dev/null \
        || systemctl is-active --quiet sshd.service || systemctl is-active --quiet sshd.socket; then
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

# Why a service isn't running, in a line. The whole story goes to the log.
why_not() {
    { systemctl status --no-pager --full --lines=40 "$1"; systemctl show "$1" -p Result,ExecMainStatus,ConditionResult,InactiveEnterTimestamp
      systemctl list-dependencies --no-pager --plain "$1" | head -n 20; } 2>&1 | sed "s/^/J $1: /" >&3
    echo "$(systemctl show "$1" -p ActiveState,SubState,Result,ExecMainStatus,UnitFileState --value 2>&1 | tr '\n' ' ')" \
        "$(journalctl -b -u "$1" --no-pager -o cat 2>/dev/null | tail -n 3 | tr '\n' ' ' | cut -c1-400)"
}
for unit in systemd-resolved chronyd tuned cups.socket cups-browsed avahi-daemon ModemManager systemd-oomd; do
    for _ in {1..10}; do systemctl is-active --quiet "${unit}" && break; sleep 2; done
    systemctl is-active --quiet "${unit}" || warn "${unit} isn't running: $(why_not "${unit}")"
done
if [[ "$(readlink -m /etc/resolv.conf)" != /run/systemd/resolve/* ]]; then
    warn "/etc/resolv.conf isn't managed by systemd-resolved: $(stat -c '%F, %s bytes' /etc/resolv.conf 2>&1)"
fi
LISTENING="$(ss -Hltunp 2>/dev/null | awk '$5 !~ /^(127\.|\[::1\])/ { print $1, $5, $7 }' | tr '\n' ';')"
pass "programs listening, all behind the firewall: ${LISTENING:-none}"
swapon --show=NAME --noheadings | grep zram >/dev/null || warn "compressed swap (zram) isn't in use"

# The edition with Nvidia's own driver (build_files/variants/nvidia/). There's no
# such card in this VM. That's enough to see whether the kernel takes the driver:
# then it says "No such device". If it doesn't like the signature, or the driver
# is for another kernel, it says that first.
EDITION=/usr/share/indomitusos/nvidia-edition.json
if [[ -e "${EDITION}" ]]; then
    say "Nvidia edition: driver $(jq -r .driver "${EDITION}"), kernel $(jq -r .kernel "${EDITION}")"
    if [[ "$(mokutil --sb-state 2>&1)" == *"SecureBoot enabled"* ]]; then
        pass "Secure Boot is on"
        if [[ "$(mokutil --test-key /usr/share/indomitusos/driver-signing.der 2>&1)" == *"already enrolled"* ]]; then
            pass "the key for drivers is approved"
        else
            fail "the key for drivers isn't approved in this test, so it can't show anything"
        fi
    else
        warn "Secure Boot is off, so whether the driver's signature is right wasn't tested"
    fi
    LOADED="$(modprobe nvidia 2>&1)"
    if [[ "${LOADED}" == *"No such device"* ]]; then
        pass "the kernel accepts Nvidia's driver (and there's no card for it here)"
    else
        fail "the kernel doesn't take Nvidia's driver: ${LOADED:-it loaded without a card}"
        journalctl -k -b --no-pager -o cat | grep -iE 'nvidia|nvrm|module|x\.?509' | tail -n 30 | sed 's/^/J nvidia: /' >&3
    fi
    for option in rd.driver.blacklist=nouveau,nova_core modprobe.blacklist=nouveau,nova_core; do
        grep -qw -- "${option}" /proc/cmdline || fail "the start-up option ${option} is missing"
    done
    if systemctl is-active --quiet indomitusos-nvidia-fallback.service; then
        pass "the system goes on without Nvidia's driver"
    else
        fail "indomitusos-nvidia-fallback doesn't work: $(journalctl -b -u indomitusos-nvidia-fallback --no-pager -o cat | tail -n 3 | tr '\n' ' ')"
    fi
    STATE="$(indomitusos-graphics status --json 2>&1)"
    if [[ "$(jq -r '[.edition, .support, .key] | join(" ")' <<< "${STATE}" 2>/dev/null)" =~ ^nvidia\ none\ (approved|not-needed)$ ]]; then
        pass "indomitusos-graphics knows this edition"
    else
        warn "indomitusos-graphics gets this edition wrong: ${STATE}"
    fi
    systemctl is-active --quiet indomitusos-nvidia-flatpak.timer || warn "nothing gets the driver for Flatpak apps"
    # The desktop and everything else is the same as in the image this one was
    # made from, which has just been through the rest.
    while read -r unit; do
        [[ -n "${unit}" ]] && warn "failed service: ${unit}"
    done < <(systemctl list-units --state=failed --plain --no-legend | awk '{ print $1 }')
    while read -r count line; do
        [[ -n "${line}" ]] && warn "SELinux denial (${count}x): ${line}"
    done < <(journalctl -b --no-pager -o cat 2>/dev/null | grep -E 'avc: +denied' \
        | sed -E 's/^.*(avc: +denied)/\1/; s/ (pid|ino)=[0-9]+//g' | sort | uniq -c)
    journalctl -b --no-pager -o short-monotonic 2>/dev/null | tail -n 6000 | sed 's/^/J /' >&3
    say DONE
    exit 0
fi

say "EXTRAS"
# Asking for the driver key's approval, as Welcome does for Nvidia's driver, and
# taking it back. Only firmware that knows Secure Boot can do that, on or off.
if [[ -s /usr/share/indomitusos/driver-signing.der ]] && compgen -G '/sys/firmware/efi/efivars/SecureBoot-*' >/dev/null; then
    KEYFILE=/usr/share/indomitusos/driver-signing.der
    LEVEL="$(cat /etc/indomitusos/security-level 2>/dev/null)"
    mkdir -p /etc/indomitusos; echo strict > /etc/indomitusos/security-level     # so that a key is needed
    ASKED="$(indomitusos-graphics approve --json 2>&1)"
    REQUEST="$(mokutil --test-key "${KEYFILE}" 2>&1)"
    if [[ "$(jq -r .code <<< "${ASKED}" 2>/dev/null)" =~ ^[0-9]{8}$ && "${REQUEST}" == *"enrollment request"* ]]; then
        pass "the approval of the key for Nvidia's driver can be asked"
    else
        warn "the approval of the key for Nvidia's driver can't be asked: $(tail -n 2 <<< "${ASKED}" | tr '\n' ' ') ${REQUEST}"
    fi
    mokutil --revoke-import >/dev/null 2>&1; mokutil --timeout 10 >/dev/null 2>&1
    if [[ -n "${LEVEL}" ]]; then echo "${LEVEL}" > /etc/indomitusos/security-level; else rm -f /etc/indomitusos/security-level; fi
fi

# Signs in as a throwaway user to see the desktop itself. (3>&-: these programs
# don't need the report, and SELinux would note that they may not have it.)
if useradd -m tester 3>&- && echo "tester:$(head -c 18 /dev/urandom | base64)" | chpasswd 3>&-; then
    restorecon -R "$(getent passwd tester | cut -d: -f6)" 2>/dev/null 3>&-
    mkdir -p /etc/lightdm/lightdm.conf.d
    printf '[Seat:*]\nautologin-user=tester\nautologin-user-timeout=0\n' \
        > /etc/lightdm/lightdm.conf.d/99-boot-test.conf
    systemctl restart lightdm.service
    if wait_steady 240 25 -u tester -x cinnamon; then
        pass "the Cinnamon desktop starts"
    else
        warn "the Cinnamon desktop didn't start in the test VM: $(journalctl -b --no-pager -o cat \
            _COMM=lightdm 2>/dev/null | grep -iE 'fail|error|denied' | tail -n 2 | tr '\n' ' ')"
        # Some checks below only need the user to be there.
        loginctl enable-linger tester
        sleep 5
    fi
    shot desktop

    # Cinnamon only notices apps from boxes if this folder was there first.
    MADE="$(stat -c %W /var/home/tester/.local/share/applications 2>/dev/null || echo 0)"
    STARTED=$(( $(date +%s) - $(ps -o etimes= -p "$(pgrep -u tester -x cinnamon | head -n 1)" 2>/dev/null || echo 0) ))
    if ! pgrep -u tester -x cinnamon >/dev/null; then
        :   # nothing to compare with
    elif (( MADE > 0 && MADE <= STARTED )); then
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
    if grep -qs indomitusos-file-dialogs "/proc/$(pgrep -u tester -o nemo-desktop)/maps"; then
        pass "apps load the module for quiet Save dialogs"
    else
        warn "apps don't load the module for quiet Save dialogs (GTK3_MODULES: $(printf '%s\n' "${SESSION[@]}" | grep '^GTK3_MODULES=' || echo not set))"
    fi
    BUTTONS="$(timeout 20 runuser -u tester -- env -i "${SESSION[@]}" python3 -c 'import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk
print(Gtk.Settings.get_default().get_property("gtk-dialogs-use-header"))' 2>/dev/null </dev/null | tail -n 1)"
    if [[ "${BUTTONS}" == False ]]; then
        pass "file dialogs have their buttons at the bottom"
    else
        warn "file dialogs have their buttons in the title bar (${BUTTONS:-no answer})"
    fi
    LOGO="$(timeout 20 runuser -u tester -- env -i "${SESSION[@]}" python3 -c 'import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gio, Gtk
name = Gio.Settings(schema="org.cinnamon").get_string("system-icon")
print(name, "found" if Gtk.IconTheme.get_default().has_icon(name) else "missing")' 2>/dev/null </dev/null | tail -n 1)"
    if [[ "${LOGO}" == "indomitusos-logo found" ]]; then
        pass "System Info shows our logo"
    else
        warn "System Info doesn't show our logo (${LOGO:-no answer})"
    fi
    BROKEN=()
    TRIED=0
    for app in pix xed xreader xviewer nemo velocitty superlight clockenstein-calendar bulky \
            sticky thingy fingwit unfold xepub webapp-manager clockenstein-clocks cinnamon-settings \
            indomitusos-welcome indomitusos-armory indomitusos-app-boxes indomitusos-guardroom indomitusos-layouts; do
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
        # A crash: where in the program it happened
        if grep -qE 'exit (139|134)' <<< "${BROKEN[*]}"; then
            sleep 5
            warn "crash: $(coredumpctl info --no-pager 2>/dev/null | grep -E '^ *(Command Line:|#[0-9]+ )' | tail -n 12 \
                | tr -s ' ' | tr '\n' ';' | cut -c1-900)"
        fi
    fi

    # Desktop layouts: Cinnamon puts the panels where each one says, without
    # losing an applet, and the way back ends at the defaults.
    in_desktop() { timeout 30 runuser -u tester -- env -i "${SESSION[@]}" "$@" 2>&1 </dev/null; }
    panels_now() {
        in_desktop gdbus call --session -d org.Cinnamon -o /org/Cinnamon -m org.Cinnamon.Eval \
            "imports.ui.main.panelManager.panels.filter(p => p).map(p => p.panelPosition).sort().join('') + ' ' \
             + imports.ui.appletManager.definitions.filter(d => !d.applet).map(d => d.uuid).join(',')" \
            | sed -nE "s/^\(true, '\"(.*)\"'\)$/\1/p"
    }
    if (( ${#SESSION[@]} > 0 )); then
        LAYOUTS=()
        BEFORE="$(panels_now)"          # "01 ": a panel at the top and one at the bottom, every applet loaded
        DESKTOP="$(pgrep -u tester -x cinnamon | head -n 1)"
        for want in taskbar:1 side-dock:02 two-panels:01 indomitusos:01; do
            if ! SAID="$(in_desktop indomitusos-layouts set "${want%:*}")"; then
                LAYOUTS+=("${want%:*} ($(tail -n 1 <<< "${SAID}"))")
                continue
            fi
            sleep 5
            NOW="$(panels_now)"
            [[ "${NOW}" == "${want#*:} ${BEFORE#* }" ]] || LAYOUTS+=("${want%:*} (${NOW:-no answer})")
        done
        [[ "$(in_desktop indomitusos-layouts status)" == indomitusos ]] || LAYOUTS+=("the way back")
        [[ -z "$(in_desktop dconf read /org/cinnamon/enabled-applets)" ]] || LAYOUTS+=("not the same as the image's defaults")
        [[ "$(pgrep -u tester -x cinnamon | head -n 1)" == "${DESKTOP}" ]] || LAYOUTS+=("Cinnamon restarted")
        if (( ${#LAYOUTS[@]} == 0 )); then
            pass "desktop layouts change the panels and back"
        else
            warn "desktop layouts: ${LAYOUTS[*]} (at first: ${BEFORE:-no answer})"
        fi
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
    # The update icon runs and has a place in the panel, and a new status is
    # noticed right away (it asks for a refresh when something's installed).
    USER_BUS="$(as_tester busctl --user list --no-legend | cut -d' ' -f1)"
    if grep -qx com.indomitusgroup.UpdateIcon <<< "${USER_BUS}" && grep -q '^org.x.StatusIcon.*UpdateIcon' <<< "${USER_BUS}" \
            && [[ "$(as_tester systemctl --user is-active indomitusos-update-notifier.path)" == active ]]; then
        pass "the update icon is in the panel"
    else
        warn "the update icon isn't in the panel: $(grep -iE 'updateicon|statusicon' <<< "${USER_BUS}" | tr '\n' ' ')"
    fi
    BEFORE="$(stat -c %Y /run/indomitusos/updates.lock 2>/dev/null)"
    touch /ostree/deploy 2>/dev/null
    sleep 8
    if [[ -n "${BEFORE}" && "$(stat -c %Y /run/indomitusos/updates.lock)" -gt "${BEFORE}" ]]; then
        pass "the update icon notices updates installed by hand"
    else
        warn "the update icon didn't notice a change: $(journalctl -u indomitusos-update-refresh.service --no-pager -o cat \
            | tail -n 2 | tr '\n' ' ')"
    fi
    # Guardroom sees what this test already knows, and can read what it needs
    # to without administrator rights. The update checks may not have run yet.
    GUARD="$(as_tester indomitusos-guardroom --text)"
    MISSED=()
    for title in Firewall "Remote login" SELinux "Protective settings"; do
        grep -qF "[Fine] ${title}:" <<< "${GUARD}" || MISSED+=("$(grep -F -A5 "] ${title}:" <<< "${GUARD}" \
            | awk 'NR == 1 || /^      / {print; next} {exit}' | tr '\n' ' ')")
    done
    while IFS= read -r line; do MISSED+=("${line}"); done < <(
        grep -F "[Couldn't check]" <<< "${GUARD}" | grep -vE '\] (System updates|Update signatures|App updates|Virus list):')
    if (( ${#MISSED[@]} == 0 )); then
        pass "Guardroom's checks work"
    else
        warn "Guardroom: $(printf '%s; ' "${MISSED[@]}" | tr -s ' ' | cut -c1-600)"
    fi
    # The password keyring: only the new one may run, and an app that asks for
    # its key gets it without a question. Logging in with a password unlocks
    # it; the test user is logged in without one, so hand it over the same way.
    if pgrep -x gnome-keyring-d >/dev/null; then
        warn "GNOME's old keyring is running, so Flatpak apps that need a key can freeze"
    fi
    OUT="$(as_tester bash -c 'printf boot-test | /usr/libexec/oo7-daemon-login & sleep 2
        systemctl --user restart oo7-daemon.service; sleep 3
        python3 /run/boot-test/keyring-check.py 20 &&
        printf hello | timeout 20 secret-tool store --label=Test boot test &&
        timeout 20 secret-tool lookup boot test')"
    if [[ "$(tail -n 2 <<< "${OUT}" | tr '\n' ' ')" == "ok hello " ]]; then
        pass "apps can keep passwords in the keyring without being asked for one"
    else
        warn "apps can't use the password keyring: $(tail -n 3 <<< "${OUT}" | tr '\n' ' ')"
    fi
    for source in fedora debian ubuntu; do
        COUNT="$(as_tester indomitusos-armory --stats | sed -n "s/^  ${source^}: \([0-9]*\),.*/\1/p")"
        if (( ${COUNT:-0} < 500 )); then
            warn "Armory lists ${COUNT:-no} apps from ${source^}"
            continue
        fi
        if OUT="$(as_tester indomitusos-armory --install "${source}" galculator)" \
                && grep -q '^Exec=/usr/libexec/indomitusos-box-launch .* -- env GTK_USE_PORTAL=1 ' \
                    "${HOME_DIR}/.local/share/applications/${source}-apps-galculator.desktop" \
                && as_tester distrobox enter --no-tty --name "${source}-apps" -- test -x /usr/bin/galculator; then
            pass "Armory lists ${COUNT} apps from ${source^}, and installs them"
        else
            warn "Armory couldn't install an app from ${source^}: $(tail -n 3 <<< "${OUT}" | tr '\n' ' ')"
        fi
    done
    say "NOTE free disk space: $(df -h --output=avail /var | tail -n 1)"
    # Something installed in a box's own terminal works when it's typed
    OUT="$(as_tester distrobox enter --no-tty --name ubuntu-apps -- sudo apt-get install -y -q figlet)"
    INSTALLED=$?
    # (in a terminal, which Python makes here)
    TYPED="$(as_tester python3 -c 'import os, pty, sys
sys.exit(os.waitstatus_to_exitcode(pty.spawn(["bash", "-ic", "figlet -v"])))' < /dev/null)"
    RAN=$?
    AGAIN="$(as_tester "${HOME_DIR}/.local/bin/figlet" -v)"
    if grep -q 'FIGlet Copyright' <<< "${TYPED}" && grep -q 'FIGlet Copyright' <<< "${AGAIN}"; then
        pass "typing a command that's only in a box runs it there"
    else
        warn "typing a command that's only in a box doesn't run it: installing it ended with ${INSTALLED}" \
            "($(tail -n 1 <<< "${OUT}" | cat -v | cut -c1-120)), typing it with ${RAN}" \
            "($(tail -n 3 <<< "${TYPED}" | cat -v | tr '\n' ' ' | cut -c1-300)), then: $(head -n 1 <<< "${AGAIN}" | cat -v | cut -c1-120)"
    fi
    # A downloaded package goes into a box of its own, and comes back when
    # that box is made again.
    if OUT="$(as_tester distrobox enter --no-tty --name ubuntu-apps -- sh -c 'cd ~ && apt-get download cowsay' &&
            as_tester bash -c 'indomitusos-box install ~/cowsay_*.deb' &&
            as_tester indomitusos-box rebuild deb-files)" \
            && as_tester distrobox enter --no-tty --name deb-files -- test -x /usr/games/cowsay \
            && [[ -x "${HOME_DIR}/.local/bin/cowsay" ]]; then
        pass "a downloaded package installs in a box of its own, and survives a rebuild of it"
    else
        warn "installing a downloaded package and rebuilding its box didn't work: $(tail -n 3 <<< "${OUT}" | tr '\n' ' ')"
    fi
    # A box of someone's own, with the system most people would want it for
    if OUT="$(as_tester indomitusos-box new arch && as_tester indomitusos-box run arch sudo pacman -Syu --noconfirm tree)" \
            && as_tester distrobox enter --no-tty --name arch -- test -x /usr/bin/tree; then
        pass "a box with Arch Linux can be made and used"
    else
        warn "making a box with Arch Linux didn't work: $(tail -n 3 <<< "${OUT}" | tr '\n' ' ')"
    fi
    # What Armory and App Boxes show: whether there are updates
    if OUT="$(as_tester indomitusos-box check)"; then
        pass "app boxes can be checked for updates"
    else
        warn "app boxes couldn't be checked for updates: $(tail -n 3 <<< "${OUT}" | tr '\n' ' ')"
    fi
    as_tester indomitusos-box delete arch >/dev/null    # makes room for what follows
    as_tester podman image prune --all --force >/dev/null
    # Apps in boxes need to read the desktop's theme and icons.
    for source in fedora debian ubuntu; do
        UNREADABLE="$(as_tester distrobox enter --no-tty --name "${source}-apps" -- sh -c \
            'for f in themes/Mint-Y-Dark-Teal/gtk-3.0/gtk.css icons/Mint-Y-Cyan/index.theme; do
                 test -r "/usr/local/share/$f" || test -r "/usr/share/$f" || echo "$f"; done
             find -L /usr/local/share/themes/Mint-Y-Dark-Teal /usr/local/share/icons/Mint-Y -type l 2>/dev/null | head -n 3
             echo checked' | grep -E '^(themes|icons|/usr/local/share)/|^checked$')"
        if [[ -z "${UNREADABLE}" ]]; then
            warn "couldn't check the theme in the ${source^} box"
        elif [[ "${UNREADABLE}" == checked ]]; then
            pass "apps from ${source^} can use the desktop's theme and icons"
        else
            warn "apps from ${source^} can't read parts of the theme: $(tr '\n' ' ' <<< "${UNREADABLE}")"
        fi
    done
    # Open box apps the way the menu does, from a stopped box as after a
    # restart: one that uses GTK, and one that draws with the graphics card.
    for app in galculator:galculator Alacritty:alacritty; do
        entry="fedora-apps-${app%%:*}.desktop"
        program="${app##*:}"
        OUT="$(as_tester indomitusos-armory --install fedora "${program}")"
        if [[ ! -e "${HOME_DIR}/.local/share/applications/${entry}" ]]; then
            warn "${program} isn't in the menu: $(tail -n 3 <<< "${OUT}" | tr '\n' ' ')"
            continue
        fi
        as_tester podman stop --time 5 fedora-apps >/dev/null
        rm -f "${HOME_DIR}/.local/share/indomitusos-boxes/last-problem.txt"
        # What the menu runs when the app is clicked
        timeout 30 runuser -u tester -- env -i "${SESSION[@]}" gdbus call --session \
            -d org.Cinnamon -o /org/Cinnamon -m org.Cinnamon.Eval \
            "imports.gi.Cinnamon.AppSystem.get_default().lookup_app('${entry}').open_new_window(-1)" \
            >/tmp/box-app.log 2>&1 </dev/null
        OPENED=0
        for _ in $(seq 90); do
            sleep 1
            [[ -e "${HOME_DIR}/.local/share/indomitusos-boxes/last-problem.txt" ]] && break
            if pgrep -u tester -x "${program}" >/dev/null; then OPENED=1; break; fi
        done
        sleep 10
        if (( OPENED )) && pgrep -u tester -x "${program}" >/dev/null; then
            pass "${program} from the Fedora box opens from the menu"
        else
            warn "${program} from the Fedora box doesn't stay open: $(cat /tmp/box-app.log \
                "${HOME_DIR}/.local/share/indomitusos-boxes/last-problem.txt" 2>/dev/null \
                | grep -v '^$' | tail -n 6 | tr '\n' ' ' | cut -c1-600)"
        fi
        shot "box-${program}"
        pkill -u tester -x "${program}"
    done
    # A program whose package has another name (nodejs24-npm, for example)
    if as_tester distrobox enter --no-tty --name fedora-apps -- true >/dev/null; then
        if OUT="$(as_tester bash -ic 'sudo dnf install -y npm' && as_tester "${HOME_DIR}/.local/bin/npm" --version)" \
                && [[ "$(tail -n 1 <<< "${OUT}")" == [0-9]*.* ]]; then
            pass "sudo dnf install adds a program to the terminal, whatever its package is called"
        else
            warn "sudo dnf install npm didn't make npm work: $(tail -n 3 <<< "${OUT}" | tr '\n' ' ')"
        fi
    fi
    # Firefox is a Flatpak that installs on first boot, so give it time to download.
    for _ in $(seq 60); do
        flatpak info --system org.mozilla.firefox >/dev/null 2>&1 && break
        sleep 10
    done
    FF="$(timeout 60 runuser -u tester -- env HOME="$(getent passwd tester | cut -d: -f6)" \
        XDG_RUNTIME_DIR="/run/user/${uid}" DBUS_SESSION_BUS_ADDRESS="unix:path=/run/user/${uid}/bus" \
        flatpak run --command=sh org.mozilla.firefox -c \
        'grep -c DisableTelemetry /app/etc/firefox/policies/policies.json; cd /usr/share/runtime/share/themes; ls; for t in Mint-Y*; do head -c 1 $t/gtk-3.0/gtk.css >/dev/null && ls $t/gtk-3.0/assets/*.png >/dev/null && ! find $t -xtype l | grep . && echo "complete $t"; done' 2>&1 </dev/null)"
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
    TOLD="$(timeout 30 runuser -u tester -- env -i "${SESSION[@]}" gdbus call --session \
        --dest org.freedesktop.portal.Desktop --object-path /org/freedesktop/portal/desktop \
        --method org.freedesktop.portal.Settings.ReadOne org.gnome.desktop.interface gtk-theme 2>&1 </dev/null)"
    MINT="$(grep -c '^complete Mint-Y' <<< "${FF}")"
    if grep -qx 'complete Mint-Y-Dark-Teal' <<< "${FF}" && (( MINT >= 20 )) && [[ "${TOLD}" == *Mint-Y-Dark-Teal* ]]; then
        pass "Flatpak apps get the desktop's theme and accent color (${MINT} Mint-Y themes)"
    else
        warn "Flatpak apps don't get the desktop's theme: ${MINT} complete Mint-Y themes, and apps are told ${TOLD}"
    fi
    # The Themes window leaves out colors whose themes aren't installed.
    COLORS="$(python3 - 2>&1 <<'PY'
import json, os
share = "/usr/share"
missing, colors, used = set(), 0, []
with open(f"{share}/cinnamon/styles.d/90_indomitusos.styles") as f:
    styles = json.load(f)["styles"]
for style in styles:
    for mode in ("mixed", "dark", "light"):
        for v in style.get(mode, []):
            gtk, icons, desktop = (v.get(k, v.get("themes")) for k in ("gtk", "icons", "cinnamon"))
            colors += 1
            for path in (f"themes/{gtk}/gtk-3.0", f"icons/{icons}/index.theme",
                         f"themes/{desktop}/cinnamon", f"icons/{v['cursor']}/cursors"):
                if not os.path.exists(f"{share}/{path}"):
                    missing.add(path)
            if (gtk, icons, desktop) == ("Mint-Y-Dark-Teal", "Mint-Y-Cyan", "Mint-Y-Dark-Teal"):
                used.append(v["name"])
print("missing " + " ".join(sorted(missing)) if missing else "complete", colors, *used)
PY
)"
    if [[ "${COLORS}" == "complete "*" cyan" ]]; then
        pass "every color in the Themes window is installed"
    else
        warn "the Themes window won't show every color: ${COLORS}"
    fi
    # So is indiEdit, from our own repository. The command in /usr/bin opens it.
    for _ in $(seq 60); do
        flatpak info --system com.indomitusgroup.indiedit >/dev/null 2>&1 && break
        sleep 5
    done
    timeout --kill-after=3 15 runuser -u tester -- env -i "${SESSION[@]}" indiedit /etc/os-release \
        >/tmp/app.log 2>&1 </dev/null
    code=$?
    if [[ ${code} -eq 124 || ${code} -eq 137 || ${code} -eq 0 ]]; then
        pass "indiEdit installed on first boot and opens ($(flatpak info --system com.indomitusgroup.indiedit | sed -n 's/^ *Version: *//p'))"
    else
        warn "indiEdit isn't installed or doesn't open (exit ${code}: $(grep -v '^$' /tmp/app.log | tail -n 1 | cut -c1-200))"
    fi
    # Contacts comes from Flathub, but the system keeps the contacts.
    for _ in $(seq 60); do
        flatpak info --system org.gnome.Contacts >/dev/null 2>&1 && break
        sleep 5
    done
    BOOK="$(as_tester timeout 60 busctl --user call org.gnome.evolution.dataserver.AddressBook10 \
        /org/gnome/evolution/dataserver/AddressBookFactory org.freedesktop.DBus.Peer Ping)"
    book=$?
    timeout --kill-after=3 15 runuser -u tester -- env -i "${SESSION[@]}" flatpak run org.gnome.Contacts \
        >/tmp/app.log 2>&1 </dev/null
    code=$?
    if [[ ${book} -eq 0 && ( ${code} -eq 124 || ${code} -eq 137 || ${code} -eq 0 ) ]]; then
        pass "Contacts installed on first boot and opens, and the system keeps its contacts"
    else
        warn "Contacts doesn't work: the address book service answers with ${book} ($(tail -n 1 <<< "${BOOK}" | cut -c1-150))," \
            "the app ends with ${code} ($(grep -v '^$' /tmp/app.log | tail -n 1 | cut -c1-200))"
    fi
    if docker --version 2>/dev/null | grep -qi podman; then
        pass "the docker command runs Podman"
    else
        warn "the docker command doesn't run Podman"
    fi
else
    warn "couldn't create a test user, so the desktop wasn't checked"
fi

LOGIN=/usr/lib/pam.d/lightdm
[[ -e /etc/pam.d/lightdm ]] && LOGIN=/etc/pam.d/lightdm
if authselect check >/dev/null 2>&1 && grep -q 'pam_fprintd.so max-tries=1 timeout=15' /etc/pam.d/system-auth \
        && ! grep -q pam_fprintd /etc/pam.d/password-auth && grep -Eq '^auth.*password-auth' "${LOGIN}"; then
    pass "fingerprints work for the lock screen and sudo"
else
    fail "signing in with fingerprints isn't set up right: $(authselect current 2>&1 | tr '\n' ' ')"
fi
# The login screen: a password after each start, a finger too after that. Signs
# in through its rules, before and after the person is on its list, and asks
# SELinux whether the login screen may write that list.
if ENTRY="$(useradd -M entrytest 2>&1 3>&- && PAM_TYPE=open_session PAM_SERVICE=lightdm PAM_USER=entrytest \
        python3 - 2>&1 3>&- <<'PY'
import ctypes as C, os, secrets, subprocess, sys
LIST = "/run/indomitusos-password-logins"
password = secrets.token_hex(12)
subprocess.run(["chpasswd"], input=f"entrytest:{password}", text=True, check=True)
pam, libc = C.CDLL("libpam.so.0"), C.CDLL(None)
libc.calloc.restype = libc.strdup.restype = C.c_void_p
class Message(C.Structure): _fields_ = [("style", C.c_int), ("text", C.c_char_p)]
class Response(C.Structure): _fields_ = [("text", C.c_void_p), ("code", C.c_int)]
Talk = C.CFUNCTYPE(C.c_int, C.c_int, C.POINTER(C.POINTER(Message)), C.POINTER(C.POINTER(Response)), C.c_void_p)
class Conversation(C.Structure): _fields_ = [("talk", Talk), ("data", C.c_void_p)]
def sign_in(answer):
    def talk(count, messages, responses, _):
        answers = C.cast(libc.calloc(count, C.sizeof(Response)), C.POINTER(Response))
        for i in range(count):
            if messages[i].contents.style in (1, 2):
                answers[i].text = libc.strdup(answer.encode())
        responses[0] = answers
        return 0
    talk = Talk(talk)
    conversation, handle = Conversation(talk, None), C.c_void_p()
    pam.pam_start(b"lightdm", b"entrytest", C.byref(conversation), C.byref(handle))
    result = pam.pam_authenticate(handle, 0)
    pam.pam_end(handle, result)
    return result == 0
if os.path.exists(LIST) and "entrytest" in open(LIST).read().split():
    sys.exit("LOGIN: the list isn't empty after a start")
if not sign_in(password) or sign_in("wrong"):
    sys.exit("LOGIN: the first sign-in doesn't go by the password")
subprocess.run(["/usr/libexec/indomitusos-password-login"], check=True)
if "entrytest" not in open(LIST).read().split():
    sys.exit("LOGIN: someone who signed in isn't on the list")
about = os.stat(LIST)
if about.st_uid or about.st_mode & 0o077:
    sys.exit("LOGIN: others can read or change the list")
if not sign_in(password) or sign_in("wrong"):
    sys.exit("LOGIN: once someone is on the list, signing in doesn't go by the password when there's no finger")
selinux = C.CDLL("libselinux.so.1")
login = b"system_u:system_r:xdm_t:s0-s0:c0.c1023"
label = C.c_char_p()
if selinux.security_compute_create(login, b"system_u:object_r:var_run_t:s0",
                                   selinux.string_to_security_class(b"file"), C.byref(label)):
    sys.exit("couldn't ask SELinux")
for target, kind, right in ((b"system_u:object_r:var_run_t:s0", b"dir", b"add_name"), (label.value, b"file", b"create"),
                            (label.value, b"file", b"append"), (label.value, b"file", b"read"),
                            (b"system_u:object_r:bin_t:s0", b"file", b"execute_no_trans")):
    if selinux.selinux_check_access(login, target, kind, right, None):
        sys.exit(f"SELinux doesn't let the login screen {right.decode()} a {kind.decode()} ({target.decode()})")
print("fine")
PY
)"; then
    pass "the login screen wants the password after a start, and takes a finger after that"
elif grep -q '^LOGIN: ' <<< "${ENTRY}"; then
    fail "signing in at the login screen isn't safe or doesn't work: $(grep '^LOGIN: ' <<< "${ENTRY}")"
else
    warn "the login screen's fingerprint rule doesn't work: $(tail -n 2 <<< "${ENTRY}" | tr '\n' ' ')"
fi
userdel entrytest >/dev/null 2>&1 3>&-
sed -i '/^entrytest$/d' /run/indomitusos-password-logins 2>/dev/null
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

# Changing the system itself is locked (/etc/rpm-ostreed.conf), because bootc
# then refuses to update it. The kernel options of the strict security level
# have to work all the same. Tracking a file in the initramfs counts as such a
# change, and needs no download. Nothing here is ever started: it's all undone.
LAYERING="$(timeout 300 rpm-ostree initramfs-etc --track=/etc/passwd 2>&1)"
if grep -q 'LockLayering' <<< "${LAYERING}"; then
    pass "the system itself is locked against changes"
else
    warn "the system itself isn't locked against changes: $(tail -n 2 <<< "${LAYERING}" | tr '\n' ' ')"
fi
timeout 300 rpm-ostree cleanup --pending >/dev/null 2>&1
if OUT="$(timeout 300 rpm-ostree kargs --append-if-missing=indomitusos.boot-test=1 2>&1)" \
        && grep -q 'indomitusos.boot-test=1' <<< "$(rpm-ostree kargs 2>&1)"; then
    pass "kernel options can still be changed, for the strict security level"
else
    warn "kernel options can't be changed, so the strict security level doesn't work: $(tail -n 2 <<< "${OUT}" | tr '\n' ' ')"
fi
timeout 300 rpm-ostree cleanup --pending >/dev/null 2>&1

# And on a computer where someone unlocked and did it, that has to be noticed.
cp /etc/rpm-ostreed.conf /root/rpm-ostreed.conf
sed -i 's/^LockLayering=.*/LockLayering=false/' /etc/rpm-ostreed.conf
rpm-ostree reload
if OUT="$(timeout 300 rpm-ostree initramfs-etc --track=/etc/passwd 2>&1)"; then
    systemctl start indomitusos-update-check.service
    FOUND="$(jq -r .system /run/indomitusos/updates.json 2>&1)"
    timeout 300 rpm-ostree cleanup --pending >/dev/null 2>&1
    systemctl start indomitusos-update-refresh.service
    AFTER="$(jq -r .system /run/indomitusos/updates.json 2>&1)"
    if [[ "${FOUND}" == blocked && "${AFTER}" != *block* ]]; then
        pass "the update checker notices when a changed system blocks updates"
    else
        warn "the update checker says ${FOUND} for a changed system, and ${AFTER} after that was undone"
    fi
else
    warn "couldn't test a changed system: $(tail -n 2 <<< "${OUT}" | tr '\n' ' ')"
fi
cat /root/rpm-ostreed.conf > /etc/rpm-ostreed.conf
rpm-ostree reload

# SELinux denials on this first boot, each distinct one once.
while read -r count line; do
    [[ -n "${line}" ]] && warn "SELinux denial (${count}x): ${line}"
done < <(journalctl -b --no-pager -o cat 2>/dev/null | grep -E 'avc: +denied' \
    | sed -E 's/^.*(avc: +denied)/\1/; s/ (pid|ino)=[0-9]+//g' | sort | uniq -c)

journalctl -b --no-pager -o short-monotonic 2>/dev/null | tail -n 6000 | sed 's/^/J /' >&3
say DONE
