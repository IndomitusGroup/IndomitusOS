# Indomitus Group's Flatpak repository

Builds indiMailbox as a Flatpak, signs it, and publishes it at `https://downloads.indomitusgroup.com/flatpak/`. IndomitusOS has this repository built in and installs indiMailbox from it on first boot. The app's libraries (the GNOME runtime) come from Flathub.

Apps are signed with the key that already signs the APT and DNF repositories, so there's no new key to back up.

## One-time setup

On the computer you build on (Debian, Ubuntu, Mint, LMDE):

```bash
sudo apt install flatpak flatpak-builder appstream-compose ostree rsync
```

If the signing key's private half is on the server rather than this computer, the server signs instead. It then needs Flatpak too: `sudo apt install flatpak`. `publish.sh` works out which applies; `publish.conf` can force it. If your server account can't write to `/srv/downloads`, set `SERVER_SUDO="sudo"` there.

## Publishing a version

Release indiMailbox as usual first (the `.deb` and `latest.json`), then:

```bash
./publish.sh build      # downloads the released .deb; or: ./publish.sh build path/to/file.deb
./publish.sh run        # try it
./publish.sh publish    # sign it and put it online
```

`publish` checks the signature the way a user's computer will before it uploads anything. Everyone who has the app gets the new version through normal Flatpak updates.

Other distributions can install it with:

```bash
flatpak install https://downloads.indomitusgroup.com/flatpak/indimailbox.flatpakref
```

## What indiMailbox may access

Set in `finish-args` in its manifest. Apart from the network, display and printing, that's the system keyring, notifications, the system address book, the Downloads folder, and read-only: `~/.gnupg`, Thunderbird's mail and Evolution's mail. Everything else in the home folder is out of reach except files the user picks in a file dialog. Remove any line the app turns out not to need; `~/.gnupg` matters most, because it holds private keys.

## Flathub

Don't submit these files to Flathub: they were written with an AI assistant, which its rules don't allow for manifests.
