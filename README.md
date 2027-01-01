# IndomitusOS

IndomitusOS is a hardened, curated-rolling Cinnamon desktop built as a signed bootable container image on Fedora. Updates arrive as a complete, tested image and can be rolled back from the boot menu.

This repository builds the image. It started from Universal Blue's [image-template](https://github.com/ublue-os/image-template).

## What's in the image (Phase 1)

| Area | Included |
|---|---|
| Base | Fedora's own bare bootable image, `quay.io/fedora/fedora-bootc:45`, which Fedora rebuilds daily. `build_files/scripts/base.sh` adds what a desktop needs under it: the newest packages and kernel, hardware support and firmware, networking, sound, printing, Flatpak, containers, and video and audio codecs from [negativo17](https://negativo17.org/). It checks that all of it is there and stops the build if something is missing |
| Desktop | Cinnamon 6.8, Wayland session by default, X11 session still available |
| Login | LightDM with slick-greeter, the same login screen Linux Mint uses, and Mint's Login Window settings app (lightdm-settings) |
| Look | Linux Mint's Mint-Y theme, dark with the teal accent (Mint-Y-Dark-Teal), Mint-Y-Cyan icons and the Bibata Modern Classic cursor, on the desktop and the login screen. Fifteen wallpapers, nine with the IndomitusOS shield and six with Indomitus Group's winged guardian (`system_files/usr/share/backgrounds/indomitusos/`, IndomitusOS 1 by default, also on the login screen), replace Fedora's. Two panels: a top bar (menu with the IndomitusOS shield, clock in the middle, status icons) and a bottom dock with the window list that hides when a window needs the space. Pinned to the dock for new users: Firefox, indiMailbox, Files, LibreOffice Writer and Calc, Document Viewer, Pix, indiEdit, Velocitty, Armory, Guardroom, System Settings and System Monitor; the ones installed on first boot appear as they arrive (`build_files/scripts/dock-defaults.py`). Settings are defaults in `system_files/usr/share/glib-2.0/schemas/zz-indomitusos.gschema.override`; per-applet defaults for new users are in `system_files/etc/skel/.config/cinnamon/spices/`. Users can change all of it. The boot and shutdown screen and any program that shows the system's logo get IndomitusOS's, from the `indomitusos-logos` package; Fedora's logo package isn't in the image (its logos are a trademark). Flatpak apps get the same GTK 3 themes (`build_files/scripts/flatpak-themes.sh`); apps made with libadwaita keep their own look and take only light or dark and the accent color |
| Classic look | Indomitus Classic, an optional 1990s-style look: a switch in Welcome (First steps), or `indomitus-classic on` and `off`. It also moves the close button to the left, keeps scroll bars visible and switches to light mode, and puts everything back when turned off. The theme alone is in System Settings > Themes. GTK 3 Flatpaks follow it; newer GNOME apps and the login screen keep their own look. Source and how to change it: `build_files/packages/indomitus-classic-theme/` |
| Welcome | IndomitusOS Welcome opens at login until turned off: checks updates, the firewall, Secure Boot, graphics and the fingerprint reader; one-click installs of the indiSuite apps and recommended apps from Flathub; help links. Source in `build_files/packages/indomitusos-welcome/`; the app lists are in its `apps.json` |
| Passwords | Kept in the oo7 keyring, which your login password unlocks. Passwords and Keys (Seahorse) shows what's stored |
| Mint apps | XApps: Xed, Xreader, Pix, Xviewer, Calendar (with Alarms), Velocitty (terminal), Web Apps, Bulky (file renamer), Thingy (document library), Sticky (notes), Xepub (e-books), Superlight (system monitor) and Unfold (archives); Warpinator (local file sharing) from Flathub. Fedora 45 packages few of these, so IndomitusOS builds them from Mint's source (see below) |
| indiSuite | indiEdit (code editor) and indiMailbox (email) install on first boot from Indomitus Group's own Flatpak repository, `https://downloads.indomitusgroup.com/flatpak/`, where indiBudget is also available. indiEdit runs compilers, Git, debuggers and its terminal's shell outside its sandbox, and `indiedit` works in the terminal. Apps must be published there on the `stable` branch. They're checked against a signing key pinned by fingerprint in `build_files/scripts/fetch-indomitus-key.sh` |
| Browser | Firefox, set as the default. It's Mozilla's own Flatpak from Flathub, installed on first boot, so it needs an internet connection first; updates don't need a new image or a restart |
| Firewall | Fedora's firewalld, on by default (incoming connections refused, outgoing allowed). Guardroom's Firewall page opens things, on trusted networks only or everywhere |
| Tools | fastfetch (with the IndomitusOS shield logo; see `branding/fastfetch-logo.py`), btop, Lynis, ClamAV (signature updates on; scans only on request, see Virus scanning), Distrobox and Podman (see App boxes; `docker` runs Podman), Syncthing (off until a user enables it), git |
| Command line | Vim, Micro (the default editor) and Nano; tmux, htop, ripgrep, fd, fzf, bat, wget, rsync, 7zip, dig, inxi, strace, smartctl and more; zsh and fish. The full list is `CLI_PKGS` in `build_files/build.sh` |
| Apps | Flathub added on first boot; Celluloid (video player), Flatseal (Flatpak permissions), Warehouse (Flatpak manager), Warpinator (local file sharing), GNOME Contacts and LibreOffice installed from Flathub on first boot, along with indiMailbox, with progress shown in the welcome app (users can remove them). Celluloid comes as a Flatpak because Flathub's build plays formats Fedora's own can't, such as H.264. Contacts keeps its contacts in `evolution-data-server`, which is part of the image; accounts to sync with are added in System Settings > Online Accounts. |
| Updates | Signed with cosign; installed systems reject unsigned images |

### Images

There is one image for every computer: `ghcr.io/indomitusgroup/indomitusos`.

It includes support for Dell laptops (`build_files/variants/dell.sh`), which only acts on the hardware it's for:

- **Fingerprint reader:** Broadcom ControlVault 3 Plus (`lsusb` shows `0a5c:5865 Broadcom Corp. 58200`), as on the Latitude 7350. The open-source part is libfprint-tod from the [grahamwhiteuk/libfprint-tod](https://copr.fedorainfracloud.org/coprs/grahamwhiteuk/libfprint-tod) COPR, which replaces Fedora's libfprint and supports the same readers plus vendor drivers. The driver and reader firmware are Broadcom's proprietary ones, from the same COPR (`libfprint-2-tod1-broadcom-cv3plus`). Older readers (`0a5c:5842` to `5845`) need a different driver, which isn't included. If the COPR is ever unavailable, the image is built with Fedora's libfprint and without this driver, and the boot test reports it.
- **Wi-Fi:** power saving is turned off for the Intel BE200 card, in Dell computers only, because it's unreliable with it on.

The first time the driver starts, it may update the reader's own firmware. That can take several minutes and shouldn't be interrupted, so leave the computer on. fprintd is given 20 minutes for it instead of the usual 90 seconds.

On Dell computers, a boot service (`indomitusos-fprint-fw`) also lets fprintd write the driver's status files to `/run` and `/var/log`, and keeps it running instead of stopping when idle. Other computers keep fprintd's normal restrictions.

#### Using a different driver version

Normally nothing is needed. If the COPR's driver has a problem, or Dell releases a newer one first, put Dell's `libfprint-2-tod1-broadcom-cv3plus_<version>_amd64.deb` in `build_files/variants/dell-driver/` (exactly one file). The build repackages it with `deb2rpm.sh` and uses it instead of the COPR's. Its files aren't changed, only moved: the driver to `/usr/lib64/libfprint-2/tod-1/` and the firmware to `/usr/share/indomitusos/fprint-fw/`, which is copied to `/var/lib/fprint/` at boot. The other `libfprint-2-*` packages from Debian or Ubuntu aren't needed.

This puts a proprietary file in a public repository. Broadcom's license allows sharing the driver complete, unmodified and with the license text included, for use with its own chips; read the copy in the `.deb` first.

Hardening packages, Mint-style defaults and the `:stable` channel come in later phases (see Roadmap).

## One-time setup

1. **Create the GitHub organization** (here, `IndomitusGroup`). If you use a different name, change it in three places, writing it in lowercase in the last two:
   - `REPO_ORGANIZATION` in `image-template.env`
   - `SIGNING_SCOPE` in `build_files/build.sh`
   - the image address in `live/files/usr/share/anaconda/interactive-defaults.ks`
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
6. **Make the image public.** After the first successful run under the repo's **Actions** tab, open the organization's **Packages** page and, for `indomitusos` (and later `indomitusos-nvidia`), choose **Package settings → Change visibility → Public**. Organization packages start private, and machines can't pull a private image.

The image rebuilds every night at 05:00 UTC and on every push to `main`. If a daily build has nothing new, it isn't published (see [How updates reach users](#how-updates-reach-users)).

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

### From an installer ISO

Go to **Actions → Build disk images → Run workflow**. The ISO is attached to the run as an artifact, named after the Fedora release and the day its system image was built, such as `IndomitusOS-45-20261225-x86_64.iso`, with its checksum.

It starts a live system: IndomitusOS as it is, to look around in or to install from. **Install IndomitusOS** opens Fedora's web installer, where **Use entire disk** erases the disk, other choices keep what's there, and encryption is a checkbox. It needs 4 GB of memory. The run also tests the ISO (see below); if something doesn't work, the artifact's name ends in `FAILED-ITS-TEST`.

If an EFI partition is kept and another Fedora system (or an IndomitusOS) would stay on the computer, installing stops before anything of it is changed: both need the same folder there for their boot files, so only one of them could start. Boot files of a system that's gone are kept as `EFI/fedora.before-indomitusos`, with a number if there's one already (`live/files/usr/libexec/indomitusos-installer-efi`).

#### Checking a download

Next to the ISO, and to the virtual machine's disk, is a `.txt` file with its name, its SHA-256 checksum, the system image that's on it and the commit it was made from. The `.sig` file is the signature of that text, made after the ISO passed its test with the key that also signs updates, `cosign.pub`. Get that key from this repository, and not from where the ISO came from. Then, in the folder with the files:

```bash
FILE=IndomitusOS-45-20261228-x86_64.iso
openssl dgst -sha256 -verify cosign.pub -signature <(base64 -d "$FILE.txt.sig") "$FILE.txt"   # Verified OK
grep "^sha256: $(sha256sum "$FILE" | cut -d' ' -f1)\$" "$FILE.txt"                              # shows the checksum
```

### Virus scanning

Nothing is scanned in the background. `clamscan FILE` scans a file in a terminal, and apps can ask for a scan: `indomitusos-scan.socket` listens at `/run/clamd.scan/clamd.sock`, where apps look for ClamAV's background service, and starts `clamscan` only when a file arrives. This also works for Flatpaks that are allowed to see `/run/clamd.scan`. The scan runs as a temporary user with no network and no access to anyone's files. Files can be up to 100 MB. Each scan loads all the virus definitions first, so expect it to take a while.

Errors are in `journalctl -t indomitusos-scan`. If you install and start ClamAV's own service (`clamd@scan`), it takes over the address.

### Fingerprint readers

Add fingers in **Fingerprints** (Mint's Fingwit), in the menu and in System Settings. It can also switch fingerprints off. After that, a finger unlocks the lock screen and answers `sudo` and other questions for the password. As on Linux Mint, the lock screen offers the password after one try or 15 seconds, and the login screen always asks for the password first after a start or restart. Once you've signed in there, it also takes a finger, until the next restart; saved passwords stay locked after that, so the first app that needs one asks for your password. `build_files/variants/dell.sh` sets this up, for every computer, in an authselect profile called `indomitusos`.

In the terminal:

```bash
fprintd-enroll                     # enroll a finger
fprintd-verify                     # test it
sudo authselect current            # should list with-fingerprint
```

If `with-fingerprint` isn't listed, run `sudo authselect enable-feature with-fingerprint` once. If enrollment fails with permission errors, run `sudo restorecon -RFv /var/lib/fprint`.

To see what the driver is doing, including a firmware update: `journalctl -b -u fprintd`. If the reader isn't found or enrolling fails, check whether SELinux blocked something: `sudo journalctl -b -o cat | grep -E 'avc: +denied.*fprintd'`.

### Nextcloud's sync folders

The Nextcloud client puts every folder it syncs into the sidebar of open and
save dialogs. New accounts hide them with
`~/.local/share/cloud-providers/hide-nextcloud.ini` (from `/etc/skel`). Delete
that file, then log out and back in, to show them again. It has no effect on
syncing, or on the bookmarks Nextcloud adds to Nemo when a sync folder is set
up; those can be removed in Nemo.

### Building locally

Requires `podman` and `just`:

```bash
just build                         # build the main image
just build-qcow2        # build a VM disk (set a test user in disk_config/disk.toml first)
just run-vm-qcow2       # boot it in a browser-based VM viewer
```

### What to check after booting

```bash
fastfetch                                   # should report IndomitusOS (Fedora 45)
echo $XDG_SESSION_TYPE                      # should print wayland
systemctl status clamav-freshclam           # virus signature updates running
flatpak remotes                             # flathub and indomitus listed
flatpak info com.indomitusgroup.indiedit    # installed on first boot, and so is
flatpak info com.indomitusgroup.indimailbox # indiMailbox
flatpak list --app                          # Firefox and the other included apps
sudo lynis audit system                     # baseline score to compare against later phases
bootc status                                # image, signature policy, rollback target
mokutil --sb-state                          # should print: SecureBoot enabled
firewall-cmd --list-all                     # public (default, active), services: dhcpv6-client
swapon --show                               # /dev/zram0 (priority 100) and /var/swap/swapfile (priority 10)
```

### Secure Boot

IndomitusOS boots with Secure Boot on using Fedora's signed shim, bootloader and kernel. Secure Boot itself is switched on in the computer's firmware settings, not by the OS. On Dell laptops: press F2 at power-on, open **Secure Boot**, turn on **Secure Boot Enable**, and make sure **Enable Microsoft UEFI CA** is on, since Linux's shim is signed by that authority. The Dell fingerprint driver runs in user space, so it needs no extra signing. Nvidia's own driver does need it: see the next section.

### Nvidia graphics cards

Every computer starts on the open-source driver (Nouveau), which is in the image for everyone. Nvidia's own driver is in an edition of its own, `indomitusos-nvidia`: the same system plus the driver. **It's experimental**: the build tests that the system starts and that the kernel accepts the driver, but not a real card.

For users, it's in **Welcome > First steps > Graphics drivers**, which only offers it on a computer with a card that it supports, or in a terminal:

```bash
indomitusos-graphics                  # the card, the driver in use, and what's possible
sudo indomitusos-graphics nvidia      # go to the Nvidia edition at the next restart
sudo indomitusos-graphics standard    # and back
sudo indomitusos-graphics approve     # a new code for approving the key (Secure Boot)
```

| Cards | Driver |
|---|---|
| GeForce GTX 16 series, RTX and newer | Nvidia's current driver, with its open kernel modules |
| GeForce GTX 750, 900 and 10 series | Not yet. They need Nvidia's 580 driver, which gets security fixes until October 2028 |
| Older | Nvidia doesn't make drivers for them any more; Nouveau supports them |

- **Secure Boot** only accepts drivers signed with a key the computer knows. So the user approves ours once: Welcome shows a code, and at the next restart a blue screen asks for it (Enroll MOK, Continue, Yes, the code, Reboot). The strict security level needs this too.
- **If the driver doesn't start,** `indomitusos-nvidia-fallback.service` loads Nouveau before the login screen, so there's still a picture. If there isn't, the previous version is in the boot menu; from there, Welcome or `sudo indomitusos-graphics standard` goes back for good.
- **Flatpak apps** need the same version of the driver from Flathub. `indomitusos-nvidia-flatpak.timer` gets it after the driver changed, even though other app updates only get announced.
- **App boxes** made with this driver running use it. Older ones need **Rebuild** in App Boxes.

How it's made: after the main image is published, the second job of **Build container image** builds `Containerfile.nvidia` from it. `build_files/variants/nvidia/build-module.sh` compiles the kernel modules from [negativo17](https://negativo17.org/nvidia-driver/)'s packages and signs them, and `install.sh` puts them and the rest of the driver in. It has its own boot test, with Secure Boot on. If that job fails, the main image is out already, and Nvidia users keep the last version that worked.

**When a new kernel breaks the driver,** which happens now and then, the edition stays on the kernel it had and still gets every other update. The build shows a warning then, and goes to the new kernel by itself once a driver supports it.

**The driver signing key** is one more key to keep safe. Make it once:

```bash
tools/make-driver-key.sh
```

It writes the private key to `~/IndomitusKeys/driver-signing.key`, outside this folder, and the certificate to `build_files/variants/nvidia/driver-signing.der`, which gets committed. Put the private key in GitHub as the secret `DRIVER_SIGNING_KEY`, and keep an offline backup. The key can only approve drivers, never a boot loader. Losing it isn't as bad as losing the one for updates, but every user would have to approve a new one. Until the secret and the certificate are there, the Nvidia job skips itself and Welcome doesn't offer the edition.

## Boot test

Every build is installed to a virtual disk and started in a VM before it's published (`tests/boot/`). If any of these fail, nothing is published and everyone keeps the last working version:

- the login screen appears and stays up
- LightDM, NetworkManager and the firewall are running, with no ports open
- SELinux is enforcing
- `bootc status` works

It also signs in as a throwaway user to see whether the Cinnamon desktop starts and app boxes work, and lists failed services and SELinux denials. Those are only reported. Once the desktop check has passed reliably for a while, make it required by changing its `warn` to `fail` in `guest-check.sh`.

Results are on the run's summary page; screenshots and logs are under **Artifacts** as `boot-test-main` and `boot-test-nvidia`. The VM can't test real hardware: Wi-Fi, suspend, graphics drivers and the fingerprint reader still need a real computer. If the test itself ever breaks, **Run workflow** has a box to publish without it.

## Folders under /var

The build puts temporary storage over `/var/cache` and `/var/log` to keep downloads and logs out of the image, so the empty folders packages install there don't reach it either. `build_files/scripts/package-var-dirs.sh` reads them from the package database and writes `/usr/lib/tmpfiles.d/indomitusos-package-dirs.conf`, which creates them at boot with the right owner, permissions and SELinux label. Without it, SELinux stops programs such as LightDM from making their own.

## Packages built by IndomitusOS

Some apps aren't packaged by Fedora, so the build compiles them from source: one folder per package under `build_files/packages/`, each with an RPM spec. A separate Fedora container builds them on every image build, and the image installs the results. Each spec pins its source to an exact git commit or PyPI release.

| Package | Version | Why |
|---|---|---|
| Xviewer | 3.4.21 | Mint's image viewer; not in Fedora 45 |
| Pix | 3.4.15 | Mint's photo organizer; not in Fedora 45, whose `pix` is an unrelated KDE program. Built without web uploads (they need an unmaintained library) and disc burning |
| Clockenstein | 2.0.9 | Mint's Calendar and Alarms apps; not in Fedora 45 |
| python3-caldav | 1.6.0 | CalDAV library Calendar needs; not in Fedora 45. Held at 1.x, the series Mint ships, because Calendar uses an API that 2.x deprecates |
| python3-recurring-ical-events | 3.10.3 | Needed by python3-caldav; not in Fedora 45 |
| python3-x-wr-timezone | 3.0.0 | Needed by python3-recurring-ical-events; not in Fedora 45 |
| indomitusos-welcome | 1.8.0 | IndomitusOS's own welcome app; its source is in the same folder as its spec |
| hardened_malloc | git caa826e | GrapheneOS's hardened memory allocator (light and full variants); not in Fedora 45 |
| indomitusos-hardening | 1.2.0 | IndomitusOS security settings and the `indomitusos-security` command |
| indomitusos-updates | 1.6.1 | Update checks, the update icon, notifications and optional automatic downloads |
| indomitusos-boxes | 1.9.2 | App boxes and the App Boxes app |
| indomitusos-file-dialogs | 1.3.0 | Puts Save and Cancel at the bottom of file dialogs, as in Linux Mint. Keeps the Save dialog of GTK 3 apps from dropping a list of files over itself when a folder is clicked or a name is typed, files from being listed twice under Recent, and the home folder from being shown as `/var/home/NAME` |
| indomitusos-armory | 0.8.2 | Armory, the app store |
| indomitusos-guardroom | 1.6.0 | Guardroom, the security overview |
| indomitusos-layouts | 1.0.0 | Desktop Layout, to arrange the panels another way |
| indomitusos-graphics | 0.1.1 | Goes to the edition with Nvidia's own driver and back |
| indomitusos-logos | 1.0.0 | IndomitusOS's logos in place of Fedora's |
| indomitusos-backgrounds | 1.0.0 | Stands in for Fedora's wallpaper packages, which Cinnamon requires by name |
| bibata-cursor-theme | 2.0.7 | Bibata Modern Classic cursor, as on Linux Mint; not in Fedora 45 |
| webapp-manager | 1.4.10 | Mint's Web Apps, changed so that web apps of Flatpak browsers get their own icon in the panel (`flatpak-windows.patch`); not in Fedora 45 |
| bulky | 4.6 | Mint's file renamer; not in Fedora 45 |
| thingy | 1.2.10 | Mint's document library; not in Fedora 45 |
| sticky | 1.36 | Mint's sticky notes; not in Fedora 45 |
| fingwit | 1.1.4 | Mint's Fingerprints, changed to use Fedora's authselect (`fedora-authselect.patch`) and without its PAM module; not in Fedora 45 |
| xepub | 1.0.9 | XApp e-book reader; not in Fedora 45 |
| superlight | 1.0.11 | XApp system monitor, with "battery" added to its menu entry; not in Fedora 45 |
| unfold | 1.0.8 | XApp archive manager (uses Fedora's 7zip, and bsdtar for rar through `unfold-rar.patch`, since Fedora's 7zip leaves rar out); not in Fedora 45 |

Every Monday, **Check for new app versions** (`.github/workflows/check-upstream.yml`) compares these with the original projects and looks up known security problems in the versions used here. It also says when to renew the container images that builds use, which are pinned by digest in `Justfile`, `image-template.env` and `build-disk.yml`, and when somebody new may sign Node.js releases. When it finds something, it opens a GitHub issue, and closes it once everything is current. Packages held back on purpose have an `# upstream-check:` comment in their spec.

To update one, change `Version` and `commit` in its spec and add a changelog entry, and put the new download's checksum in `sources.sha256` next to it (the build stops and shows the new line if it doesn't match). That way a changed download can't get in unnoticed. To add another, create `build_files/packages/<name>/<name>.spec`; it's built automatically. If this list grows, moving these specs to a COPR repository saves build time.

## Armory

**Armory** (`build_files/packages/indomitusos-armory/`) is one store for apps from Flathub, Fedora, Debian and Ubuntu. It opens when someone clicks Install on Flathub's website, too. Not there yet: browsing add-ons for Flatpak apps.

- **One entry per app.** The same app from several places is shown once, with the best source chosen: a Flatpak, then Fedora, then Ubuntu's own supported packages, then Debian, then Ubuntu's community packages. People can pick another.
- **Boxes stay out of sight.** An app from a repository goes into that repository's app box, which is set up on the first install. All apps from the same place share one box.
- **The list ships in the image.** `build-catalog.py` makes it in every build from what the repositories publish, checked against their signatures, so searching works offline and tells no one what you search for. If a repository can't be reached, the build shows a warning and leaves its apps out. Flathub's list is Flatpak's own. Screenshots are only downloaded when an app's page is opened.
- **New apps:** Flatpak's app lists are fetched when Armory opens, if the last time was over four hours ago, or right away with the button at the top right (F5, or `indomitusos-armory --refresh`). What's new shows up in the open window.
- **Switching sources:** "Where it comes from" on an app's page also works for installed apps. The new one is installed first, and then the old one is removed. The version of an app that's part of the image can't be removed, but a Flatpak with the same ID takes its place in the menu, and Armory adds a command in `~/.local/bin` so that it does in the terminal too. Choosing IndomitusOS there goes back.
- **Updates:** one page for Flatpaks (through Flatpak's own library, `flatpaks.py`) and boxes. A box is updated as a whole. Installs and updates show real progress and can be cancelled until files are being put in place. `indomitusos-armory --updates` opens it.
- **Some apps are hidden or marked.** `rules.json` lists what's hidden: disk tools, drivers, VPNs and parts of other desktops, which can't work from a box. Apps with a driver or background service say so on their page. The apps on the front page are in the same file.
- **In the terminal:** `indomitusos-armory --stats`, `--search WORDS` and `--install SOURCE NAME`.

When a box moves to a new release in `boxes.json`, change it in `build-catalog.py` too.

## App boxes

Software that isn't on Flathub runs in app boxes: Distrobox containers, run by Podman without administrator rights. The `indomitusos-boxes` package (`build_files/packages/indomitusos-boxes/`) hides the container part:

- **Double-click a `.deb` or `.rpm`** to install it in a box for downloaded packages and add it to the menu. Those are kept apart from Armory's apps, because a downloaded package can bring anything along. The window suggests the Flatpak when there is one (`flatpaks.json`), and warns about packages with drivers or background services, which can't work from a box.
- **`dnf install NAME`** (Fedora) and **`apt install NAME`** (Ubuntu) work in the terminal, with or without `sudo`. So do `yum` and `apt-get`. In a script, `sudo dnf` is still the system's own dnf, which can't install anything. The hint for an unknown command suggests dnf, which also finds a package by the name of its program, or the Development tools box for what's in it. Programs they add can be run from the system directly. A command the system, another box or the user already has is never replaced; `indomitusos-box run BOX COMMAND` runs the box's own copy. If an image update later adds a command a box provides, the box's is put aside at the next login, and comes back if the system loses it again (after a rollback, say).
- **Commands work outside their box.** Typing a command that only a box has runs it there, in the current folder. The first time also puts it in `~/.local/bin`, so scripts and editors find it from then on. If several boxes have it, the terminal asks which one once. What the Development tools box is for (`commands` in `boxes.json`) is there from the start. Tools that manage the box itself, such as `apt-cache`, stay in it. `indomitusos-box commands` lists them; `command NAME [BOX]` and `remove-command NAME` change it.
- **App Boxes**, in the menu, shows the boxes and their apps, updates them, opens a terminal in them and has the settings.
- **New box** (in App Boxes, or `indomitusos-box new arch`) makes a box of someone's own from another distribution (`distros` in `boxes.json`) or any container image. Apps installed in its terminal can be added to the menu from App Boxes. Those from Fedora, Debian, Ubuntu and relatives can be rebuilt; for others, delete the box and make it again.
- **Rebuild** (in App Boxes, or `indomitusos-box rebuild BOX`) makes a broken box again and puts its apps back, including downloaded ones, which are kept in `~/.local/share/indomitusos-boxes/packages`. The old box is only deleted once the new one has everything: if something can't be put back, nothing changes, and you're asked whether to go on without it. If what's installed can't be read, as when the box doesn't start any more, you're asked first, and the old box stays next to the new one as `BOX-old`. How far a rebuild is gets noted, so one that's interrupted is undone, or finished if the new box was complete, at the next login.
- **Ready-made boxes** are in App Boxes and in `boxes.json`: Ubuntu apps, Fedora apps, Debian apps, and Development tools (Rust, Node.js 24, Python, C/C++, GTK and Tauri libraries on Debian 13).
- **Updates:** boxes are checked daily, with a notification, or updated automatically if the user turns that on. Not on metered connections. A box that can't be checked is reported as such, with a notification after three failed days or the first failed automatic update.
- **Terminals:** each box has a menu entry, and right-clicking in a folder offers Open in Box.
- **Docker:** `docker` and `docker compose` run Podman. App Boxes has a switch for tools that connect to Docker's socket.

Boxes are ordinary Distrobox containers, so App Boxes, `distrobox` and `podman` manage the same ones. `indomitusos-box` without arguments lists every command.

Node.js in the Development box comes from nodejs.org, because Debian 13's version is out of support; `install-node.sh` installs it and updates it along with the box, if it's signed by one of Node.js's release keys (`nodejs-keys.txt`). When Node 24 goes out of support, change `MAJOR` there.

A box is not a sandbox. Apps in it can open and change everything in the user's home folder, even if the box is given a separate home. Flatpak is the safer choice whenever there is one.

What an app from a box prints isn't kept, because it can hold the names of files and private addresses. If an app doesn't start, the end of its output is in `~/.local/share/indomitusos-boxes/last-problem.txt` for a week, without those. To see all of it, start the app with `indomitusos-box-launch BOX -- COMMAND` in a terminal (it's in `/usr/libexec`).

When IndomitusOS moves to a new Fedora release, change the Fedora images in `boxes.json` too (`boxes` and `distros`). Boxes people already have keep their old release until they delete and set them up again.

## Guardroom

**Guardroom** (`build_files/packages/indomitusos-guardroom/`) shows how a computer is protected on one page: updates and their signatures, the firewall and listening programs, remote access, Secure Boot, disk encryption, logins, SELinux and the other protective settings, the virus list, what Flatpak apps can reach, and certificates someone added. Each item has a sentence in plain words and, where something can be changed, a button that opens the place for it.

- **It only reads**, as the user, without administrator rights. The only things it changes itself, after asking for a password, are the firewall (see **Firewall** below), turning off remote login and turning on virus list updates.
- **No score, and no "you're secure".** It says what it found. What couldn't be read is shown as such, never as fine, and the page says that it can't tell whether someone has already broken in.
- **"This is how I want it"** stops it from pointing something out. That's kept per finding (`~/.config/indomitusos/guardroom.json`), so it comes back if something about it changes, such as another app that can open all files.
- **`indomitusos-guardroom --text`** prints the same report. The boot test uses it too.
- **To add a check**, write a function in `checks.py` that returns a `Finding`, add it to `GROUPS`, and test it in `test_checks.py`, which every build runs.

## Desktop layouts

**Desktop Layout** (`build_files/packages/indomitusos-layouts/`, also in Welcome under First steps) changes how the panels are arranged:

| Layout | Panels |
| --- | --- |
| `indomitusos` | A bar at the top, a dock at the bottom (the default) |
| `taskbar` | One panel at the bottom, like Windows and Linux Mint |
| `side-dock` | A bar at the top, a dock down the left side, like Ubuntu |
| `two-panels` | A bar at the top, windows by their titles at the bottom, like GNOME 2 and MATE |

- Applets keep their settings, so pinned apps come along, and so does anything that was added to the panels. Panels on other screens than the main one don't change.
- Panels somebody arranged themselves are saved before the first change, and get a card of their own to go back to.
- In the terminal: `indomitusos-layouts set taskbar`, `indomitusos-layouts undo`.
- The `indomitusos` layout is also in `zz-indomitusos.gschema.override`. If the panels change there, change them in `layouts.py` too: the boot test says so if they differ.

## Firewall

Fedora's **firewalld** is on from the first boot and refuses all incoming connections. Programs that other devices need to reach are opened on the **Firewall** page in Guardroom (also in the menu by itself): Syncthing, Warpinator, LocalSend, KDE Connect and others by name, or any port. Each is closed, open on trusted networks, or open everywhere.

- **Two zones.** `home` is for the networks on that page's list of trusted networks, `public` (the default) for all others. (firewalld also has a zone called `trusted`, which lets everything in; don't use that one.) NetworkManager keeps this with each saved network (`connection.zone`) and tells firewalld at every connection, so what's open on trusted networks closes by itself elsewhere. Someone who opens something on trusted networks and doesn't have any yet gets asked about the one they're on. The page warns about Wi-Fi without a password, which anyone can imitate, and about wired connections, which usually share one entry.
- **Everyone can look, changes take a password.** Fedora Workstation lets administrators' programs open ports without asking. That's left out here, so a program can't quietly open one.
- **Changes** go through a small helper, `indomitusos-firewall`, which runs as administrator after one password question. Everything else in Guardroom runs as the user.
- **Turning it off**, for troubleshooting, is the switch at the top of the page: for 15 minutes (the default), an hour, until a restart, or until it's turned on again. That's `indomitusos-firewall-off`, a helper of its own that asks for the password every time. A timer (`indomitusos-firewall-on@.timer`) turns it on again; after sleep, too.
- **In a terminal**, `firewall-cmd` works as usual, for example `sudo firewall-cmd --permanent --zone=home --add-service=syncthing` and then `sudo firewall-cmd --reload`. Guardroom shows what was opened that way too.
- **To add a program to the page**, add it to `SERVICES` in Guardroom's `checks.py` and to the list in `build_files/scripts/firewall.sh`. If firewalld doesn't know it, add a file like `localsend.xml`.

The boot test connects from a second network inside the VM, and an image where a closed port can be reached isn't published. It installs without Fedora's installer, though, which opens SSH in the firewall unless its kickstart has `firewall --use-system-defaults` (`live/files/usr/share/anaconda/interactive-defaults.ks`). After changing the installer, check that a fresh install says "Other devices can't reach anything on this computer" on the Firewall page.

It replaced ufw and Gufw in December 2026: Fedora's ufw dates from 2016, needed several corrections and switched off one of our kernel settings.

## Disk layout

| Part | Size | Notes |
|---|---|---|
| Root filesystem | Rest of the disk | ext4, not btrfs. Set in `system_files/usr/lib/bootc/install/50-indomitusos.toml`, which disk images and `bootc install` read; the installer has its own (see below). System rollback doesn't depend on btrfs: bootc keeps the previous version and offers it in the boot menu. |
| `/boot` | 5 GiB | Fedora's 2 GiB is made for ordinary systems. IndomitusOS keeps about 300 MB here for each version: the current and the previous one, plus a downloaded update if one is waiting. This leaves room to pin several versions, with Nvidia's drivers too, and it can't be made larger later. Set in `live/build.sh` for the installer and `disk_config/disk.toml` for disk images. Installs from before December 27, 2026 have 2 GiB, which is enough for normal use. |
| Swap | zram + 4 GiB file | No swap partition. zram (compressed swap in RAM, Fedora's default) is used first; `/var/swap/swapfile` is created on first boot as overflow, if the disk has room. On btrfs it gets its own subvolume. Change `SIZE_GIB` in `system_files/usr/libexec/indomitusos-swapfile` for a different size. |

The installer doesn't read that bootc setting, and Fedora's default for it is btrfs. `live/files/etc/anaconda/profile.d/indomitusos.conf` makes it use ext4, with one big root filesystem and no separate `/home`. ISOs made before 25 December 2026 install btrfs, which works but keeps btrfs until the computer is reinstalled. To check: `findmnt -no FSTYPE /sysroot`.

Hibernation isn't supported: with Secure Boot on, the kernel's lockdown mode disables it.

## How updates reach users

1. Every night at 05:00 UTC (midnight in New York), or as soon as Fedora's updates of the day are out, the Indomitus server starts **Build container image** (`indomitusos-build.timer`, with a token that can only start builds). That way, updates are there in the morning. GitHub's own schedule often runs 6 to 10 hours late, so it's only the safety net for a night when that didn't work. The build rebuilds everything with the newest Fedora packages, kernel included, even if Fedora's own base image is late.
2. The image has to boot to the login screen in a virtual machine. If it doesn't, nothing is published and everyone keeps the last working version.
   Then it's pushed under a name nobody follows, signed, and checked with `cosign.pub`; only after that does `latest` lead to it (`.github/scripts/publish.sh`). A signing problem or a cancelled run never leaves an unsigned image where computers look for updates.
   A daily build that has the same packages and the same recipe as the published image ends before that, so nobody is asked to restart for nothing (`.github/scripts/whats-new.sh`). Each run's summary on GitHub lists what's new.
3. Installed systems check every 6 hours. Flatpak apps update separately, straight from Flathub or our own Flatpak repository.

**Urgent fix:** Actions → Build container image → Run workflow.

**If something stalls:** a check on the Indomitus server (`indomitusos-watch`, daily) sends an email when the nightly build fails or doesn't start, when the published image or its base gets too old, or when GitHub has switched off the daily build, which it does after 60 days without activity in the repository. `sudo indomitusos-watch --status` shows the current state.

### Urgent security updates

Fixes arrive with the daily build either way. When a flaw is serious enough that users should restart soon, add it to `build_files/security-notices.json` and push:

```json
{
  "id": "2026-12-dirty-wrap",
  "why": "Fixes a flaw in the Linux kernel (Dirty Wrap) that lets anyone with an account on this computer take full control of it.",
  "package": "kernel-core",
  "fixed": "7.3.9",
  "cve": ["CVE-2026-145930"]
}
```

`why` is what users read, so keep it short and plain. The build checks that the image really has that version of the package; if Fedora hasn't released it yet, the notice waits (with a warning in the build log) and goes out with the first build that has the fix. Each image carries its list in `/usr/share/indomitusos/security-notices.json` and in the label `com.indomitusgroup.security-notices`, which is covered by its signature. An installed system calls an update urgent when the list has something its own doesn't, so only computers that still need the fix are told. Remove entries after about a year.

Use it sparingly: for flaws being used in attacks, or that let someone take over a computer. App updates (Firefox included) come separately and don't need this.

## Moving to a new Fedora release

Change `FEDORA_VERSION` in the `Containerfile`, push, test the build, then let it ship. Nothing moves to a new Fedora release until you do this.

## Roadmap

1. ✅ **Phase 1:** booting, signed Cinnamon image
2. **Phase 2:** ✅ Mint-like defaults (theme, panel, applets), ✅ an app store (Armory), ✅ welcome app, ✅ indiSuite apps as optional Flatpaks
3. ✅ **Phase 3:** hardening (see **Security** below), update notifications with optional automatic downloads
4. **Phase 4:** ✅ automatic boot test before publishing, ✅ Nvidia edition (experimental), daily `:testing` and weekly `:stable` tags
5. **Phase 5:** dogfooding, benchmarks against LMDE 7, public preview. For the preview: the ISO's label is its own now (`IndomitusOS-45`), so GNOME Boxes and virt-manager don't know it and may suggest too little memory; that needs an IndomitusOS entry in [osinfo-db](https://gitlab.com/libosinfo/osinfo-db), which is where they get names and recommended memory from. Until then, give a VM at least 4 GB by hand.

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
| Firefox | Telemetry, studies, Pocket and sponsored content off; HTTPS-Only on (`/etc/firefox/policies/policies.json`, which `/usr/lib/tmpfiles.d/indomitusos-firefox.conf` passes to the Flatpak). `about:policies` in Firefox shows them |
| Crash dumps | Not stored |

**No open ports:** nothing can connect in until the user opens it on Guardroom's Firewall page (see
**Firewall** above). This includes SSH and network discovery (mDNS), which Fedora leaves open. The SSH
server is also off: `sudo systemctl enable --now sshd` turns it on. If printers or other devices aren't
found automatically, open "Finding printers and other devices" on that page. Printers on the network are
then added by themselves (`cups-browsed`), and go away again when you leave that network.

**Strict level (opt-in, per computer):** `sudo indomitusos-security strict on`, or the Security level
row in Welcome to IndomitusOS. Adds kernel options `lockdown=confidentiality`,
`module.sig_enforce=1`, `debugfs=off`, strict IOMMU and no early-boot device memory access; admin-only
ptrace, no kexec, io_uring off, strict reverse-path filtering, no SysRq, FireWire blocked; and USBGuard
(devices connected when strict is turned on are allowed, new ones blocked until allowed). Restart to finish.
`indomitusos-security strict off` reverses it. What was there before is noted first, so kernel options and
USBGuard rules that an administrator set stay, however often it's run. (If strict was turned on by a version
before 1.1.0, nothing was noted. Then those two stay as they are, and `strict off --everything` takes them away.)

**Adding packages to the system itself is locked** (`LockLayering=true` in `/etc/rpm-ostreed.conf`), because
bootc refuses to update a system changed with `rpm-ostree install`, and it would miss every security fix.
In the terminal, that command says what to do instead: Armory for apps, `dnf install NAME` for programs.
What really has to be part of the system, such as a driver, belongs in the image. The file explains how to
unlock it anyway, and how to get updates then. If a system was changed, the update icon, Welcome and
Guardroom say that its updates are blocked; `sudo rpm-ostree reset` and a restart undo it. Kernel options,
which the strict level uses, aren't affected.

**hardened_malloc (for testing only, off):** installed, but with it on, LightDM doesn't start (last tried
on the Fedora 45 base, 24 December 2026). `sudo indomitusos-security malloc on --test` turns it on;
`malloc off` turns it off again.

**Updates:** the computer looks for updates a few minutes after it starts and every 6 hours by the clock,
so a laptop that was asleep catches up after waking (`indomitusos-update-check.timer` runs hourly and
skips until it's time). An **icon in the panel** (`indomitusos-update-icon`) shows the result: a plain
shield, orange inside when there are updates, orange with an arrow when a restart finishes one, and red
with an exclamation mark for urgent security updates. Red is only for those, so it keeps its meaning.
It names what's waiting: the system update, with the day it was built, and the apps. Armory's Updates page
shows the same, system update included, and both find app updates the same way, so they agree.
**What's new:** Armory's Updates page also says what's in a system update before it's downloaded: our own
changes, security fixes, and every package with its old and new version. Each image describes itself in
`/usr/share/indomitusos/contents.json` and in its label `com.indomitusgroup.contents`; the update check compares
the two (`changes.py` in indomitusos-updates), so it's right for whichever version a computer has now. What we
changed comes from the changelogs in our own packages' spec files: people read those, so write them for users.
The icon can check, download and restart, and also notices updates made in Armory or by hand. Welcome sets whether it's
always there, only when there's something to do, or off. Checking needs no password; downloading a
system update needs none for administrators, since it has to carry our signature and is only used after
a restart (`50-indomitusos-updates.rules`).

A system update that fixes something urgent is also announced right away with the reason, then daily
until the restart (see **Urgent security updates** above). With the icon in the panel, others are only
announced once one has waited a week. Without it: system updates at most once a week, app updates at
most every other day. Automatic downloads are off by default; the switch in Welcome to
IndomitusOS (or `AUTO_DOWNLOAD=yes` in `/etc/indomitusos/updates.conf`) turns them on. They skip
metered connections and never restart the computer. bootc's own auto-update timer, which would
reboot by itself, is masked.

## The installer ISO

Everything about it is in `live/`:

| File | What it does |
| --- | --- |
| `make-iso.sh` | Makes the ISO from a published image, given with its digest |
| `Containerfile`, `build.sh`, `files/` | Turn that image into the live system: adds Fedora's web installer (Anaconda), a live user, and the window with **Try It First** and **Install IndomitusOS** |
| `files/usr/share/anaconda/interactive-defaults.ks` | What gets installed, where updates come from, and that they have to be signed |
| `files/etc/anaconda/profile.d/indomitusos.conf` | The installer's settings, such as ext4 |
| `pack-iso.sh`, `grub.cfg` | The ISO's boot files and menu, for UEFI (Secure Boot too) and BIOS, from USB sticks and discs |

What gets installed is the published image itself, unchanged. It's on the ISO in a read-only store of its own, so nothing that's added for the live system reaches an installed one, a new computer isn't offered the version it already has, and its first update only downloads what's new. Nearly every file is on the ISO twice that way, but takes up room once.

After making the ISO, the workflow tests it in virtual machines (`tests/live/`): the live desktop and the installer's window with BIOS, then an installation on an encrypted disk with UEFI, then that disk. The screenshots and logs are in the run's `installer-test` artifact. The test answers the installer's questions from a file, so after changing something about its window, also go through it by hand.

The layout of the ISO follows Fedora's own ([lorax](https://github.com/weldr/lorax)). Making a live system from a container image is an idea from [Titanoboa](https://github.com/ublue-os/titanoboa), and [Bazzite](https://github.com/ublue-os/bazzite)'s installer showed what this kind of system needs. Until December 2026, the ISO was made with bootc-image-builder, which isn't developed any more; the VM disk still is.

## Third-party Cinnamon add-ons

Two add-ons from Linux Mint's Cinnamon Spices collection ship in the image, unchanged, in
`system_files/usr/share/cinnamon/`. Both are GPL-3.0:

| Add-on | What it does | Source |
| --- | --- | --- |
| Notification Mute (`notification-mute@jgillula`) | Panel button to silence notifications | [cinnamon-spices-applets](https://github.com/linuxmint/cinnamon-spices-applets/tree/master/notification-mute@jgillula), commit 332fbbc |
| Transparent panels (`transparent-panels@germanfr`) | See-through bottom dock when no window is maximized | [cinnamon-spices-extensions](https://github.com/linuxmint/cinnamon-spices-extensions/tree/master/transparent-panels@germanfr), commit 7905dbf |

Their translations are compiled into `system_files/usr/share/locale/`.

## License

Build files are Apache-2.0, inherited from Universal Blue's image-template. Packages in the image keep their own licenses. The Broadcom fingerprint driver is proprietary; its license is in the image at `/usr/share/licenses/libfprint-2-tod1-broadcom-cv3plus/`.
