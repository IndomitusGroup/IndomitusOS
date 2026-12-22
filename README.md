# IndomitusOS

IndomitusOS is a hardened, curated-rolling Cinnamon desktop built as a signed bootable container image on Fedora Atomic. Updates arrive as a complete, tested image and can be rolled back from the boot menu.

This repository builds the image. It started from Universal Blue's [image-template](https://github.com/ublue-os/image-template).

## What's in the image (Phase 1)

| Area | Included |
|---|---|
| Base | Universal Blue `base-main` (Fedora Atomic with codecs, no desktop), Fedora 45 |
| Desktop | Cinnamon 6.8, Wayland session by default, X11 session still available |
| Login | LightDM with slick-greeter, the same login screen Linux Mint uses, and Mint's Login Window settings app (lightdm-settings) |
| Look | Linux Mint's Mint-Y theme, dark with the teal accent (Mint-Y-Dark-Teal), Mint-Y-Cyan icons and the Bibata Modern Classic cursor, on the desktop and the login screen. Nine IndomitusOS wallpapers (`system_files/usr/share/backgrounds/indomitusos/`, IndomitusOS 1 by default, also on the login screen) replace Fedora's. Two panels: a top bar (menu with the IndomitusOS shield, clock in the middle, status icons) and a bottom dock with the window list that hides when a window needs the space. Settings are defaults in `system_files/usr/share/glib-2.0/schemas/zz-indomitusos.gschema.override`; per-applet defaults for new users are in `system_files/etc/skel/.config/cinnamon/spices/`. Users can change all of it |
| Welcome | IndomitusOS Welcome opens at login until turned off: checks updates, the firewall, Secure Boot, graphics and the fingerprint reader; one-click installs of the indiSuite apps and recommended apps from Flathub; help links. Source in `build_files/packages/indomitusos-welcome/`; the app lists are in its `apps.json` |
| Mint apps | XApps: Xed, Xreader, Pix, Xviewer, Calendar (with Alarms), Velocitty (terminal), Web Apps, Bulky (file renamer), Thingy (document library), Sticky (notes), Xepub (e-books), Superlight (system monitor) and Unfold (archives); Warpinator (local file sharing) from Flathub. Fedora 45 packages few of these, so IndomitusOS builds them from Mint's source (see below) |
| Browser | Firefox (Fedora package, not Flatpak, so its own sandbox can use user namespaces), set as the default |
| Firewall | ufw, on by default (incoming connections refused, outgoing allowed), with Gufw to manage it, as on Linux Mint. Replaces Fedora's firewalld. |
| Tools | fastfetch (with the IndomitusOS shield logo; see `branding/fastfetch-logo.py`), btop, Lynis, ClamAV (signature updates on, on-demand scans), Distrobox, Syncthing (off until a user enables it), git |
| Apps | Flathub added on first boot; Bazaar (software center), Celluloid (video player), Flatseal (Flatpak permissions), Warehouse (Flatpak manager) and Warpinator (local file sharing) installed from Flathub on first boot, with progress shown in the welcome app (users can remove them). Celluloid comes as a Flatpak because Flathub's build plays formats Fedora's own can't, such as H.264. |
| Updates | Signed with cosign; installed systems reject unsigned images |

### Images

| Image | For |
|---|---|
| `ghcr.io/indomitusgroup/indomitusos` | Everyone |
| `ghcr.io/indomitusgroup/indomitusos-dell` | Dell laptops with the Broadcom ControlVault 3 Plus fingerprint reader (`lsusb` shows `0a5c:5865 Broadcom Corp. 58200`), such as the Latitude 7350 |

The Dell image is the main image plus two fingerprint pieces, kept out of the main image:

- **libfprint-tod**, Fedora's open-source fingerprint library with support for vendor drivers, from the [grahamwhiteuk/libfprint-tod](https://copr.fedorainfracloud.org/coprs/grahamwhiteuk/libfprint-tod) COPR.
- **Broadcom's proprietary driver.** If Dell's `.deb` is in `build_files/variants/dell-driver/`, the build repackages it as an RPM (see below). If not, the COPR's own copy of the driver is used.

Both images build from the same commit.

#### Using Dell's driver .deb

1. Copy Dell's driver package, `libfprint-2-tod1-broadcom-cv3plus_<version>_amd64.deb`, into `build_files/variants/dell-driver/`. Use the same version that works on your laptop today, and keep exactly one `.deb` there. Only the driver package is needed: the open-source library comes from the COPR, built for Fedora.
2. If your LMDE setup needed an fprintd systemd drop-in, copy its `.conf` file into `build_files/variants/dell-driver/fprintd.service.d/`.
3. Commit and push. The build log shows the converted RPM's file list, the libraries it needs, and anything in the `.deb` that wasn't carried over.

`deb2rpm.sh` copies Dell's files unchanged, only moving them to Fedora's locations: the driver to `/usr/lib64/libfprint-2/tod-1/`, udev rules to `/usr/lib/udev/rules.d/`, and the sensor firmware to `/usr/share/indomitusos/fprint-fw/`, which is copied to `/var/lib/fprint/fw` at each boot. The build stops if libfprint-tod looks for drivers somewhere else.

Committing the `.deb` puts a proprietary file in the repository. If the repository is public, check the driver's license first, or make the repository private: GitHub Actions can still publish a public image from a private repository.

Hardening packages, Mint-style defaults and the `:stable` channel come in later phases (see Roadmap).

## One-time setup

1. **Create the GitHub organization** (here, `IndomitusGroup`). If you use a different name, change it in three places, writing it in lowercase in the last two:
   - `REPO_ORGANIZATION` in `image-template.env`
   - `SIGNING_SCOPE` in `build_files/build.sh`
   - the image address in `disk_config/iso.toml`
2. **Create an empty public repository** named `IndomitusOS` in that organization. Capitalization doesn't matter here: image addresses are always lowercase.
3. **Push these files** from inside this folder:
   ```bash
   git init -b main
   git remote add origin git@github.com:IndomitusGroup/IndomitusOS.git
   ```
   Don't commit yet; do step 4 first.
4. **Create the signing key** in the same folder ([install cosign](https://docs.sigstore.dev/cosign/system_config/installation/) first):
   ```bash
   COSIGN_PASSWORD="" cosign generate-key-pair
   gh secret set SIGNING_SECRET < cosign.key
   ```
   No `gh` CLI? Paste the contents of `cosign.key` into **Settings → Secrets and variables → Actions → New repository secret**, named `SIGNING_SECRET`.
   - `cosign.pub` gets committed. The build fails without it.
   - `cosign.key` must **never** be committed (`.gitignore` already excludes it). Keep an offline backup: losing it means you can't sign updates for existing installs.
5. **Commit and push:**
   ```bash
   git add .
   git commit -m "IndomitusOS: initial image"
   git push -u origin main
   ```
6. **Make the images public.** After the first successful run under the repo's **Actions** tab, open the organization's **Packages** page and, for both `indomitusos` and `indomitusos-dell`, choose **Package settings → Change visibility → Public**. Organization packages start private, and machines can't pull a private image.

The image rebuilds every day at 10:05 UTC and on every push to `main`.

## Testing it

### In a VM, from an existing Fedora Atomic install (recommended first)

1. Install Fedora Silverblue 45 in a VM (virt-manager) and create your user during setup.
2. Switch to IndomitusOS. The first switch can't check the signature yet, because the key only arrives with the image:
   ```bash
   sudo bootc switch ghcr.io/indomitusgroup/indomitusos:latest
   sudo systemctl reboot
   ```
3. Turn on signature checking for every later update:
   ```bash
   sudo bootc switch --enforce-container-sigpolicy ghcr.io/indomitusgroup/indomitusos:latest
   sudo systemctl reboot
   ```

For the Dell image, use `ghcr.io/indomitusgroup/indomitusos-dell:latest` in both commands.

### From an installer ISO

Go to **Actions → Build disk images → Run workflow**. The ISO is attached to the run as an artifact. The installer creates the user account and turns on signature checking. The ISO installs the main image; on a Dell, switch afterward:

```bash
sudo bootc switch --enforce-container-sigpolicy ghcr.io/indomitusgroup/indomitusos-dell:latest
```

### Fingerprint reader (Dell image)

```bash
fprintd-enroll                     # enroll a finger
fprintd-verify                     # test it
sudo authselect current            # should list with-fingerprint
```

If `with-fingerprint` isn't listed, run `sudo authselect enable-feature with-fingerprint` once. If enrollment fails with permission errors, run `sudo restorecon -RFv /var/lib/fprint`.

Known issue: Fedora users with this reader report that the COPR's bundled driver version 6.0.055 hangs on some machines and Broadcom's 6.1.155 release fixes it. Supplying Dell's newer `.deb` (above) avoids this.

### Building locally

Requires `podman` and `just`:

```bash
just build                         # build the main image
IMAGE_VARIANT=dell just build      # build the Dell variant
just build-qcow2        # build a VM disk (set a test user in disk_config/disk.toml first)
just run-vm-qcow2       # boot it in a browser-based VM viewer
```

### What to check after booting

```bash
fastfetch                                   # should report IndomitusOS (Fedora 45)
echo $XDG_SESSION_TYPE                      # should print wayland
systemctl status clamav-freshclam           # virus signature updates running
flatpak remotes                             # flathub listed
flatpak list --app                          # Bazaar (io.github.kolunmi.Bazaar) installed
sudo lynis audit system                     # baseline score to compare against later phases
bootc status                                # image, signature policy, rollback target
mokutil --sb-state                          # should print: SecureBoot enabled
sudo ufw status verbose                     # Status: active, deny (incoming), allow (outgoing)
swapon --show                               # /dev/zram0 (priority 100) and /var/swap/swapfile (priority 10)
```

### Secure Boot

IndomitusOS boots with Secure Boot on using Fedora's signed shim, bootloader and kernel. Secure Boot itself is switched on in the computer's firmware settings, not by the OS. On Dell laptops: press F2 at power-on, open **Secure Boot**, turn on **Secure Boot Enable**, and make sure **Enable Microsoft UEFI CA** is on, since Linux's shim is signed by that authority. The Dell fingerprint driver runs in user space, so it needs no extra signing. A future Nvidia variant will need its kernel modules signed and the signing key enrolled.

## Packages built by IndomitusOS

Some apps aren't packaged by Fedora, so the build compiles them from source: one folder per package under `build_files/packages/`, each with an RPM spec. A separate Fedora container builds them on every image build, and the image installs the results. Each spec pins its source to an exact git commit or PyPI release.

| Package | Version | Why |
|---|---|---|
| Xviewer | 3.4.21 | Mint's image viewer; not in Fedora 45 |
| Gufw | 26.04 | Firewall settings app for ufw, as on Linux Mint; not in Fedora 45 |
| Clockenstein | 2.0.9 | Mint's Calendar and Alarms apps; not in Fedora 45 |
| python3-caldav | 1.6.0 | CalDAV library Calendar needs; not in Fedora 45. Held at 1.x, the series Mint ships, because Calendar uses an API that 2.x deprecates |
| python3-recurring-ical-events | 3.10.3 | Needed by python3-caldav; not in Fedora 45 |
| python3-x-wr-timezone | 3.0.0 | Needed by python3-recurring-ical-events; not in Fedora 45 |
| indomitusos-welcome | 1.2.0 | IndomitusOS's own welcome app; its source is in the same folder as its spec |
| hardened_malloc | git d84693b | GrapheneOS's hardened memory allocator (light and full variants); not in Fedora 45 |
| indomitusos-hardening | 1.0.0 | IndomitusOS security settings and the `indomitusos-security` command |
| indomitusos-updates | 1.0.0 | Update checks, notifications and optional automatic downloads |
| indomitusos-backgrounds | 1.0.0 | Stands in for Fedora's wallpaper packages, which Cinnamon requires by name |
| bibata-cursor-theme | 2.0.7 | Bibata Modern Classic cursor, as on Linux Mint; not in Fedora 45 |
| webapp-manager | 1.4.10 | Mint's Web Apps; not in Fedora 45 |
| bulky | 4.6 | Mint's file renamer; not in Fedora 45 |
| thingy | 1.2.10 | Mint's document library; not in Fedora 45 |
| sticky | 1.36 | Mint's sticky notes; not in Fedora 45 |
| xepub | 1.0.9 | XApp e-book reader; not in Fedora 45 |
| superlight | 1.0.11 | XApp system monitor; not in Fedora 45 |
| unfold | 1.0.8 | XApp archive manager (uses Fedora's 7zip); not in Fedora 45 |

To update one, change `Version` and `commit` in its spec and add a changelog entry. To add another, create `build_files/packages/<name>/<name>.spec`; it's built automatically. If this list grows, moving these specs to a COPR repository saves build time.

## Firewall

ufw is on from the first boot and refuses all incoming connections. Apps that need to be reached from your network need a rule, added in Gufw (**Firewall Configuration** in the menu) or in a terminal. Syncthing, for example:

```bash
sudo ufw allow 22000          # Syncthing transfers (TCP and UDP)
sudo ufw allow 21027/udp      # Syncthing local discovery
```

## Disk layout

| Part | Size | Notes |
|---|---|---|
| Root filesystem | Rest of the disk | ext4, not btrfs. Set in `system_files/usr/lib/bootc/install/50-indomitusos.toml`, which the installer, disk images and `bootc install` all read. System rollback doesn't depend on btrfs: bootc keeps the previous version and offers it in the boot menu. |
| `/boot` | 2 GiB | Fedora's default since Fedora 43, pinned in `disk_config/disk.toml` for disk images. IndomitusOS keeps only the current and previous system versions (plus a downloaded update, if one is waiting), so this is several times what it uses. |
| Swap | zram + 4 GiB file | No swap partition. zram (compressed swap in RAM, Fedora's default) is used first; `/var/swap/swapfile` is created on first boot as overflow, if the disk has room. On btrfs it gets its own subvolume. Change `SIZE_GIB` in `system_files/usr/libexec/indomitusos-swapfile` for a different size. |

The installer's **Automatic** partitioning takes its default filesystem from the same bootc install config, so it should also choose ext4. Check this on the first ISO test: after installing, `findmnt -no FSTYPE /sysroot` should print `ext4`. If it prints `btrfs`, choose **Custom** partitioning and ext4 until the installer itself is customized.

Hibernation isn't supported: with Secure Boot on, the kernel's lockdown mode disables it.

## Moving to a new Fedora release

Change `FEDORA_VERSION` in the `Containerfile`, push, test the build, then let it ship. Nothing moves to a new Fedora release until you do this.

## Roadmap

1. ✅ **Phase 1:** booting, signed Cinnamon image
2. **Phase 2:** ✅ Mint-like defaults (theme, panel, applets), ✅ a Flatpak store front (Bazaar), ✅ welcome app, ✅ indiSuite apps as optional Flatpaks
3. ✅ **Phase 3:** hardening (see **Security** below), update notifications with optional automatic downloads
4. **Phase 4:** daily `:testing` and weekly `:stable` tags with a CI boot test, Nvidia variant (built the same way as the Dell variant)
5. **Phase 5:** dogfooding, benchmarks against LMDE 7, public preview

## Security

**Standard level (always on)**, from the `indomitusos-hardening` package
(`build_files/packages/`):

| Area | What it does |
| --- | --- |
| Kernel settings | Kernel addresses and log hidden from users, no unprivileged BPF, ptrace limited to child processes, legacy terminal injection off, stricter shared-folder rules, network redirect and source-route protections (`/usr/lib/sysctl.d/60-indomitusos-hardening.conf`) |
| Kernel boot options | Memory cleared on allocation and free, page shuffling, kernel stack randomization, `slab_nomerge`, no legacy vsyscall (`/usr/lib/bootc/kargs.d/`) |
| Kernel modules | Rare network protocols and filesystems blocked (`/usr/lib/modprobe.d/60-indomitusos-hardening.conf`) |
| DNS | Quad9 over DNS-over-TLS when the network allows it, plain DNS otherwise; local names still use the network's DNS |
| Time | chrony with authenticated time (NTS) only |
| Network privacy | Random Wi-Fi MAC address per network and while scanning, IPv6 privacy addresses, computer name not sent to networks |
| Firefox | Telemetry, studies, Pocket and sponsored content off; HTTPS-Only on (`/etc/firefox/policies/policies.json`) |
| Crash dumps | Not stored |

**No open ports:** nothing can connect in until the user allows it in Gufw or with `sudo ufw allow`.
This includes SSH and network discovery (mDNS and UPnP), which Fedora's ufw allows. If printers or other
devices aren't found automatically, `sudo ufw allow mDNS` turns discovery on.

**Strict level (opt-in, per computer):** `sudo indomitusos-security strict on`, or the Security level
row in Welcome to IndomitusOS. Adds kernel options `lockdown=confidentiality`,
`module.sig_enforce=1`, `debugfs=off`, strict IOMMU and no early-boot device memory access; admin-only
ptrace, no kexec, io_uring off, strict reverse-path filtering, no SysRq, FireWire blocked; and USBGuard
(devices connected when strict is turned on are allowed, new ones blocked until allowed). Restart to finish.
`indomitusos-security strict off` reverses it.

**hardened_malloc (experimental, off by default):** installed, but with it on, LightDM didn't start.
`sudo indomitusos-security malloc on` turns it on for testing; `malloc off` turns it off again.

**Updates:** `indomitusos-update-check.timer` checks every 6 hours and a desktop notification
announces system and app updates. Automatic downloads are off by default; the switch in Welcome to
IndomitusOS (or `AUTO_DOWNLOAD=yes` in `/etc/indomitusos/updates.conf`) turns them on. They skip
metered connections and never restart the computer. bootc's own auto-update timer, which would
reboot by itself, is masked.

## Installer branding

The ISO's installer (Anaconda) shows IndomitusOS's shield and colors instead of Fedora's logo. After
bootc-image-builder makes the ISO, the **Build disk images** workflow runs
`branding/installer/brand-iso.sh`, which adds `images/product.img` (an overlay Anaconda loads at
start-up) with the pictures in `branding/installer/pixmaps/`. The ISO's boot setup, including Secure
Boot, is kept as it was. The workflow rebuilds when those files change.

## Third-party Cinnamon add-ons

Two add-ons from Linux Mint's Cinnamon Spices collection ship in the image, unchanged, in
`system_files/usr/share/cinnamon/`. Both are GPL-3.0:

| Add-on | What it does | Source |
| --- | --- | --- |
| Notification Mute (`notification-mute@jgillula`) | Panel button to silence notifications | [cinnamon-spices-applets](https://github.com/linuxmint/cinnamon-spices-applets/tree/master/notification-mute@jgillula), commit 332fbbc |
| Transparent panels (`transparent-panels@germanfr`) | See-through bottom dock when no window is maximized | [cinnamon-spices-extensions](https://github.com/linuxmint/cinnamon-spices-extensions/tree/master/transparent-panels@germanfr), commit 7905dbf |

Their translations are compiled into `system_files/usr/share/locale/`.

## License

Build files are Apache-2.0, inherited from Universal Blue's image-template. Packages in the image keep their own licenses. The Broadcom fingerprint driver in the Dell image is proprietary: check its license terms before publishing that image publicly.
