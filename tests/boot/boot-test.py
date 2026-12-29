#!/usr/bin/env python3
"""Boots an IndomitusOS disk image in a VM and checks it.

Usage: boot-test.py DISK.raw OUTPUT-FOLDER

Exits 0 if everything that must work does. OUTPUT-FOLDER gets screenshots,
the VM's console output, its system log and a summary. The disk isn't changed.
With BOOT_TEST_SECURE_BOOT=CERTIFICATE.der, Secure Boot is on in the VM and that
certificate has been approved, as somebody would have on the blue screen (needs
virt-fw-vars, from the package python3-virt-firmware).

The checks (guest-check.sh) are handed to the VM as a systemd credential, so
the image under test is exactly the one that gets published.
"""
import base64
import io
import json
import os
import shlex
import socket
import subprocess
import sys
import tarfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
TIMEOUT = int(os.environ.get("BOOT_TEST_TIMEOUT", "2700"))
UNIT = "indomitus-boot-test.service"
FIRMWARE = [("/usr/share/OVMF/OVMF_CODE_4M.fd", "/usr/share/OVMF/OVMF_VARS_4M.fd"),
            ("/usr/share/edk2/ovmf/OVMF_CODE.fd", "/usr/share/edk2/ovmf/OVMF_VARS.fd")]
# With Microsoft's certificates in it, which the first part of Fedora's bootloader is signed with
SECURE_FIRMWARE = [("/usr/share/OVMF/OVMF_CODE_4M.secboot.fd", "/usr/share/OVMF/OVMF_VARS_4M.ms.fd"),
                   ("/usr/share/edk2/ovmf/OVMF_CODE.secboot.fd", "/usr/share/edk2/ovmf/OVMF_VARS.secboot.fd")]
SHIM = "605dab50-e046-4300-abb6-3dd810dd8b23"


def credential(name, text):
    data = base64.b64encode(text.encode()).decode()
    return f"type=11,value=io.systemd.credential.binary:{name}={data}"


def guest_credentials(folder):
    """-smbios options that add and start the check service in the VM."""
    packed = io.BytesIO()
    with tarfile.open(fileobj=packed, mode="w:gz") as tar:
        for name in ("guest-check.sh", "keyring-check.py"):
            tar.add(os.path.join(HERE, name), name)
    files = base64.b64encode(packed.getvalue()).decode()
    unit = f"""[Unit]
Description=IndomitusOS boot test
ConditionPathExists=!/etc/initrd-release
[Service]
Type=simple
ExecStart=/bin/bash -c "mkdir -p /run/boot-test; echo {files} | base64 -d | tar -xzC /run/boot-test --no-same-owner; exec bash /run/boot-test/guest-check.sh"
"""
    dropin = f"[Unit]\nWants={UNIT}\n"
    # In a file: the text is longer than a command-line argument should be.
    options = []
    for name, text in ((f"systemd.extra-unit.{UNIT}", unit),
                       ("systemd.unit-dropin.graphical.target~boot-test", dropin)):
        path = os.path.join(folder, f".credential-{len(options)}")
        with open(path, "w") as f:
            f.write(credential(name, text).split("value=", 1)[1])
        options += ["-smbios", f"type=11,path={path}"]
    return options


class Monitor:
    """QEMU's control socket, used for screenshots and to stop the VM."""

    def __init__(self, path):
        self.sock = socket.socket(socket.AF_UNIX)
        for _ in range(100):
            try:
                self.sock.connect(path)
                break
            except OSError:
                time.sleep(0.1)
        self.file = self.sock.makefile("rw")
        self.file.readline()
        self.command("qmp_capabilities")

    def command(self, name, **arguments):
        try:
            self.file.write(json.dumps({"execute": name, "arguments": arguments}) + "\n")
            self.file.flush()
        except OSError:
            return {"error": {"desc": "QEMU has stopped"}}
        while True:
            line = self.file.readline()
            if not line:
                return {"error": {"desc": "QEMU has stopped"}}
            reply = json.loads(line)
            if "return" in reply or "error" in reply:
                return reply

    def screenshot(self, path):
        reply = self.command("screendump", filename=path, format="png")
        if "error" in reply:
            print(f"(no screenshot: {reply['error']['desc']})", flush=True)


def main():
    disk, out = sys.argv[1], os.path.abspath(sys.argv[2])
    os.makedirs(out, exist_ok=True)
    port, qmp = os.path.join(out, "report.txt"), os.path.join(out, ".qmp")
    open(port, "w").close()
    certificate = os.environ.get("BOOT_TEST_SECURE_BOOT")
    code, variables = next(pair for pair in (SECURE_FIRMWARE if certificate else FIRMWARE) if os.path.exists(pair[0]))
    nvram = os.path.join(out, ".nvram")
    machine = ["-machine", "q35"]
    if certificate:
        pem = os.path.join(out, ".certificate.pem")
        subprocess.run(["openssl", "x509", "-inform", "DER", "-in", certificate, "-out", pem], check=True)
        subprocess.run(["virt-fw-vars", "--input", variables, "--output", nvram, "--secure-boot",
                        "--add-mok", SHIM, pem], check=True)
        machine = ["-machine", "q35,smm=on", "-global", "driver=cfi.pflash01,property=secure,value=on"]
    else:
        with open(variables, "rb") as src, open(nvram, "wb") as dst:
            dst.write(src.read())
    print("Secure Boot:", "on" if certificate else "off", flush=True)
    kvm = os.access("/dev/kvm", os.R_OK | os.W_OK)
    print("Hardware virtualization:", "yes" if kvm else "NO (this will be very slow)", flush=True)

    vm = subprocess.Popen([
        "qemu-system-x86_64", *machine, "-accel", "kvm" if kvm else "tcg",
        "-cpu", "host" if kvm else "max", "-smp", str(min(4, os.cpu_count() or 2)), "-m", "4096",
        "-drive", f"if=pflash,format=raw,readonly=on,file={code}",
        "-drive", f"if=pflash,format=raw,file={nvram}",
        "-drive", f"if=virtio,format=raw,snapshot=on,file={disk}",
        "-nic", "user,model=virtio-net-pci", "-device", "virtio-vga", "-device", "virtio-rng-pci",
        "-display", "none", "-serial", f"file:{os.path.join(out, 'console.txt')}",
        "-device", "virtio-serial-pci", "-chardev", f"file,id=report,path={port}",
        "-device", "virtserialport,chardev=report,name=org.indomitus.boottest",
        "-qmp", f"unix:{qmp},server=on,wait=off",
        *guest_credentials(out), *shlex.split(os.environ.get("BOOT_TEST_QEMU_ARGS", ""))])
    monitor = Monitor(qmp)

    results, journal, finished, stopped, extras = [], [], False, "", False
    deadline = time.monotonic() + TIMEOUT
    with open(port, errors="replace") as report:
        partial = ""
        while not finished:
            chunk = report.readline()
            if not chunk:
                if vm.poll() is not None:
                    stopped = "the VM stopped by itself"
                    break
                if time.monotonic() > deadline and extras:
                    results.append(("WARN", f"the checks weren't finished after {TIMEOUT // 60} minutes"))
                    monitor.screenshot(os.path.join(out, "when-it-stopped.png"))
                    break
                if time.monotonic() > deadline:
                    stopped = f"no result after {TIMEOUT // 60} minutes"
                    break
                time.sleep(0.5)
                continue
            partial += chunk
            if not partial.endswith("\n"):
                continue
            line, partial = partial.rstrip("\r\n"), ""
            kind, _, text = line.partition(" ")
            if kind == "J":
                journal.append(text)
            elif kind == "SHOT":
                monitor.screenshot(os.path.join(out, f"{text}.png"))
            elif kind == "EXTRAS":
                extras = True       # everything that can stop a release has been checked
            elif kind == "DONE":
                finished = True
            else:
                print(line, flush=True)
                if kind in ("PASS", "FAIL", "WARN"):
                    results.append((kind, text))
    if stopped:
        results.append(("FAIL", stopped if results else f"IndomitusOS didn't start: {stopped}"))
        print("FAIL", results[-1][1], flush=True)
        monitor.screenshot(os.path.join(out, "when-it-stopped.png"))
    if vm.poll() is None:
        monitor.command("quit")
    try:
        vm.wait(30)
    except subprocess.TimeoutExpired:
        vm.kill()

    with open(os.path.join(out, "journal.txt"), "w") as f:
        f.write("\n".join(journal) + "\n")
    for name in os.listdir(out):
        if name.startswith("."):
            os.unlink(os.path.join(out, name))
    failed = [t for k, t in results if k == "FAIL"]
    if failed:
        print("\n--- last console output ---")
        with open(os.path.join(out, "console.txt"), errors="replace") as f:
            print("".join(f.readlines()[-60:]))

    icons = {"PASS": "✅", "FAIL": "❌", "WARN": "⚠️"}
    name = os.environ.get("IMAGE_NAME", "image")
    lines = [f"### Boot test: {name} {'failed' if failed else 'passed'}", ""]
    lines += [f"- {icons[k]} {t.replace('<', '&lt;')}" for k, t in results]
    with open(os.path.join(out, "summary.md"), "w") as f:
        f.write("\n".join(lines) + "\n")
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as f:
            f.write("\n".join(lines) + "\n\n")
        for text in failed:
            print(f"::error::{text}")
        for text in (t for k, t in results if k == "WARN"):
            print(f"::warning title=Boot test::{text}")
    print(f"\nBoot test {'FAILED' if failed else 'passed'}.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
