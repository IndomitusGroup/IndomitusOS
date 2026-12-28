#!/usr/bin/env python3
"""Starts the live installer ISO in VMs and installs IndomitusOS from it.

Usage: live-test.py IMAGE.iso OUTPUT-FOLDER [sha256:DIGEST-OF-THE-SYSTEM-IMAGE]

  1. BIOS, from a USB stick: the desktop starts and the installer opens
  2. UEFI, from a disc: installs on an empty, encrypted disk
  3. that disk, with Secure Boot: IndomitusOS starts from it and is set up right
  4. UEFI with Secure Boot: the ISO starts

Exits 0 if everything that must work does. Secure Boot is only left out if this
computer doesn't have the firmware for it, and then the summary says so. OUTPUT-FOLDER gets screenshots, logs
and a summary. The scripts that run inside are handed to the VM as a systemd
credential, so the ISO under test is exactly the one that people download.
"""
import base64
import importlib.util
import io
import os
import subprocess
import sys
import tarfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("boot_test", os.path.join(HERE, "..", "boot", "boot-test.py"))
boot_test = importlib.util.module_from_spec(spec)
spec.loader.exec_module(boot_test)

UNIT = "indomitus-live-test.service"
# The test installs with a German keyboard, where these two are swapped. Typing
# the passphrase shows if the question for it uses the layout that was chosen.
PASSPHRASE = "indomituszy"
GERMAN = {"z": "y", "y": "z"}
OVMF = "/usr/share/OVMF/"
FIRMWARE = {"uefi": (OVMF + "OVMF_CODE_4M.fd", OVMF + "OVMF_VARS_4M.fd"),
            "secure": (OVMF + "OVMF_CODE_4M.ms.fd", OVMF + "OVMF_VARS_4M.ms.fd")}


def credentials(folder, script, mode, digest):
    """-smbios options that add and start SCRIPT in the VM."""
    packed = io.BytesIO()
    with tarfile.open(fileobj=packed, mode="w:gz") as tar:
        for name in ("common.sh", script):
            tar.add(os.path.join(HERE, name), name)
    files = base64.b64encode(packed.getvalue()).decode()
    unit = f"""[Unit]
Description=IndomitusOS live test
ConditionPathExists=!/etc/initrd-release
[Service]
Type=simple
Environment=MODE={mode} DIGEST={digest} PASSPHRASE={PASSPHRASE} HOME=/root
ExecStart=/bin/bash -c "mkdir -p /run/live-test; echo {files} | base64 -d | tar -xzC /run/live-test --no-same-owner; exec bash /run/live-test/{script}"
"""
    wanted = [(f"systemd.extra-unit.{UNIT}", unit),
              ("systemd.unit-dropin.graphical.target~live-test", f"[Unit]\nWants={UNIT}\n")]
    options = []
    for name, text in wanted:
        path = os.path.join(folder, f".credential-{len(options)}")
        with open(path, "w") as f:
            f.write(boot_test.credential(name, text).split("value=", 1)[1])
        options += ["-smbios", f"type=11,path={path}"]
    return options


def run(name, out, firmware, drives, script, mode, digest, minutes):
    """One VM. Returns its results as (PASS/FAIL/WARN, text)."""
    folder = os.path.join(out, name)
    os.makedirs(folder, exist_ok=True)
    print(f"\n--- {name} ---", flush=True)
    port, qmp = os.path.join(folder, "report.txt"), os.path.join(folder, ".qmp")
    open(port, "w").close()
    kvm = os.access("/dev/kvm", os.R_OK | os.W_OK)
    machine, extra = "q35", []
    if firmware != "bios":
        code, variables = FIRMWARE[firmware]
        nvram = os.path.join(folder, ".nvram")
        with open(variables, "rb") as src, open(nvram, "wb") as dst:
            dst.write(src.read())
        extra = ["-drive", f"if=pflash,format=raw,readonly=on,file={code}",
                 "-drive", f"if=pflash,format=raw,file={nvram}"]
        if firmware == "secure":
            machine += ",smm=on"
            extra += ["-global", "driver=cfi.pflash01,property=secure,value=on"]
    vm = subprocess.Popen([
        "qemu-system-x86_64", "-machine", machine, "-accel", "kvm" if kvm else "tcg",
        "-cpu", "host" if kvm else "max", "-smp", str(min(4, os.cpu_count() or 2)), "-m", "4096", *extra, *drives,
        "-nic", "user,model=virtio-net-pci", "-device", "virtio-vga", "-device", "virtio-rng-pci",
        "-display", "none", "-serial", f"file:{os.path.join(folder, 'console.txt')}",
        "-device", "virtio-serial-pci", "-chardev", f"file,id=report,path={port}",
        "-device", "virtserialport,chardev=report,name=org.indomitus.boottest",
        "-qmp", f"unix:{qmp},server=on,wait=off", *credentials(folder, script, mode, digest)])
    monitor = boot_test.Monitor(qmp)

    results, logs, stopped, heard, typed = [], [], "", False, 0
    started = time.monotonic()
    with open(port, errors="replace") as report:
        partial = ""
        while True:
            chunk = report.readline()
            if not chunk:
                waited = time.monotonic() - started
                if vm.poll() is not None:
                    stopped = "the VM stopped by itself"
                elif waited > minutes * 60:
                    stopped = f"no result after {minutes} minutes"
                elif not heard and waited > 300 * (1 if kvm else 5) and script == "live-check.sh":
                    stopped = "the live system didn't start"
                if stopped:
                    break
                # Type the disk's passphrase, as a person would. If that doesn't
                # work, try it as if the keyboard were an American one.
                if script == "installed-check.sh" and not heard and waited > 50 * (typed + 1) and typed < 6:
                    layout = {} if typed % 2 else GERMAN
                    monitor.screenshot(os.path.join(folder, f"passphrase-{typed}.png"))
                    for key in [*(layout.get(letter, letter) for letter in PASSPHRASE), "ret"]:
                        monitor.command("send-key", keys=[{"type": "qcode", "data": key}])
                        time.sleep(0.2)
                    typed += 1
                time.sleep(0.5)
                continue
            partial += chunk
            if not partial.endswith("\n"):
                continue
            line, partial = partial.rstrip("\r\n"), ""
            if typed and not heard:
                results.append(("PASS", "the disk's passphrase is typed with the chosen keyboard layout") if typed % 2
                               else ("FAIL", "the question for the disk's passphrase uses the American keyboard layout"))
                print(*results[-1], flush=True)
            heard = True
            kind, _, text = line.partition(" ")
            if kind == "J":
                logs.append(text)
            elif kind == "SHOT":
                monitor.screenshot(os.path.join(folder, f"{text}.png"))
            elif kind == "DONE":
                break
            else:
                print(line, flush=True)
                if kind in ("PASS", "FAIL", "WARN"):
                    results.append((kind, text))
    if stopped:
        results.append(("FAIL", stopped))
        print("FAIL", stopped, flush=True)
        monitor.screenshot(os.path.join(folder, "when-it-stopped.png"))
    if vm.poll() is None:
        monitor.command("quit")
    try:
        vm.wait(60)
    except subprocess.TimeoutExpired:
        vm.kill()
    with open(os.path.join(folder, "log.txt"), "w") as f:
        f.write("\n".join(logs) + "\n")
    for file in os.listdir(folder):
        if file.startswith("."):
            os.unlink(os.path.join(folder, file))
    return results


def main():
    iso, out = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
    digest = sys.argv[3] if len(sys.argv) > 3 else ""
    os.makedirs(out, exist_ok=True)
    disk = os.path.join(out, ".disk.qcow2")
    subprocess.run(["qemu-img", "create", "-q", "-f", "qcow2", disk, "40G"], check=True)
    disc = ["-drive", f"if=none,id=iso,format=raw,readonly=on,media=cdrom,file={iso}",
            "-device", "ide-cd,drive=iso,bootindex=1"]
    stick = ["-drive", f"if=none,id=iso,format=raw,readonly=on,file={iso}",
             "-device", "qemu-xhci", "-device", "usb-storage,drive=iso,bootindex=1"]
    hard = ["-drive", f"if=none,id=disk,format=qcow2,cache=unsafe,discard=unmap,file={disk}",
            "-device", "virtio-blk-pci,drive=disk,bootindex=2"]

    secure = all(os.path.exists(path) for path in FIRMWARE["secure"])
    everything = []
    first = run("1-desktop-and-installer", out, "bios", [*stick, *hard], "live-check.sh", "window", digest, 20)
    everything.append(("The live desktop and the installer's window (BIOS, USB)", first))
    second = run("2-install", out, "uefi", [*disc, *hard], "live-check.sh", "install", digest, 45)
    everything.append(("Installing on an encrypted disk (UEFI, disc)", second))
    if any(kind == "FAIL" for kind, _ in second):
        everything.append(("The installed system", [("WARN", "not tried: it wasn't installed")]))
    else:
        everything.append(("The installed system", run(
            "3-installed-system", out, "secure" if secure else "uefi", hard, "installed-check.sh",
            "secure" if secure else "installed", digest, 25)))
    if secure:
        everything.append(("Secure Boot", run("4-secure-boot", out, "secure", disc, "live-check.sh", "secure", digest, 10)))
    else:
        everything.append(("Secure Boot", [("WARN", "not tried: there's no firmware for it here")]))
    os.unlink(disk)

    failed = [text for _, results in everything for kind, text in results if kind == "FAIL"]
    icons = {"PASS": "✅", "FAIL": "❌", "WARN": "⚠️"}
    lines = [f"### Installer ISO: test {'failed' if failed else 'passed'}", ""]
    for title, results in everything:
        lines += [f"**{title}**", ""] + [f"- {icons[k]} {t.replace('<', '&lt;')}" for k, t in results] + [""]
    with open(os.path.join(out, "summary.md"), "w") as f:
        f.write("\n".join(lines))
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as f:
            f.write("\n".join(lines) + "\n")
        for title, results in everything:
            for kind, text in results:
                if kind != "PASS":
                    print(f"::{'error' if kind == 'FAIL' else 'warning'} title={title}::{text}")
    print(f"\nInstaller test {'FAILED' if failed else 'passed'}.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
