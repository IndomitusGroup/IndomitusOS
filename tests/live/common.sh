# shellcheck shell=bash
# Used by the scripts that run inside the test VMs. They report over a virtual
# serial port, a line at a time: PASS/FAIL/WARN text, SHOT name (take a
# screenshot), J line (for the log), DONE.
PORT="${BOOT_TEST_PORT:-/dev/virtio-ports/org.indomitus.boottest}"
for _ in {1..30}; do [[ -e "${PORT}" ]] && break; sleep 1; done
exec 3>"${PORT}"
say()  { printf '%s\n' "$*" >&3; }
pass() { say "PASS $*"; }
warn() { say "WARN $*"; }
fail() { say "FAIL $*"; }
shot() { say "SHOT $1"; sleep "${SHOT_WAIT:-8}"; }
# check "what's right" "what's wrong" COMMAND... : FAIL if the command fails
check() { local good="$1" bad="$2"; shift 2; if "$@" >/dev/null 2>&1; then pass "${good}"; else fail "${bad}"; fi; }
send_log() { local line; while IFS= read -r line; do say "J $1: ${line}"; done; }
finish() {
    journalctl -b --no-pager -o short-monotonic 2>/dev/null | tail -n 4000 | send_log journal
    say "DONE"
    exit 0
}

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

# The settings for reaching USER's desktop, from a program that's running in it
session_of() {
    SESSION=()
    local line
    while IFS= read -r -d '' line; do
        [[ "${line}" == [A-Za-z_]*=* ]] && SESSION+=("${line}")
    done < <(cat "/proc/$(pgrep -u "$1" -o '^(csd-|nemo-desktop)')/environ" 2>/dev/null)
    (( ${#SESSION[@]} ))
}

failed_units() {
    local units
    units="$(systemctl list-units --failed --plain --no-legend | awk '{ print $1 }' | tr '\n' ' ')"
    [[ -z "${units}" ]] || warn "parts of the system that failed to start: ${units}"
}
