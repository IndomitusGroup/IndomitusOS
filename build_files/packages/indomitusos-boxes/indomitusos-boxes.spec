# App boxes: .deb and .rpm packages, apt and dnf, and development tools on a
# read-only system, using Distrobox and rootless Podman. Every file lives next
# to this spec.

Name:           indomitusos-boxes
Version:        1.9.2
Release:        1.indomitusos%{?dist}
Summary:        Install .deb and .rpm packages and development tools in app boxes
License:        GPL-3.0-or-later
URL:            https://github.com/IndomitusGroup/IndomitusOS
Source0:        boxes.py
Source1:        boxes.json
Source2:        flatpaks.json
Source3:        indomitusos-box
Source4:        indomitusos-install-package
Source5:        com.indomitusgroup.InstallPackage.desktop
Source6:        apt
Source7:        zz-indomitusos-boxes.sh
Source8:        indomitusos-open-in-box.nemo_action
Source9:        indomitusos-open-folder-in-box.nemo_action
Source10:       indomitusos-have-box
Source11:       indomitusos-boxes-check.service
Source12:       indomitusos-boxes-check.timer
Source13:       indomitusos-boxes-tidy.service
Source14:       install-node.sh
Source15:       user-tmpfiles.conf
Source16:       indomitusos-box-launch
Source17:       indomitusos-app-boxes
Source18:       com.indomitusgroup.AppBoxes.desktop
Source19:       com.indomitusgroup.AppBoxes.svg
Source20:       test_boxes.py
Source21:       test_launch.py
Source22:       nodejs-keys.gpg
BuildArch:      noarch

BuildRequires:  desktop-file-utils
BuildRequires:  python3
BuildRequires:  zstd
BuildRequires:  systemd-rpm-macros

Requires:       distrobox
Requires:       podman
Requires:       python3
Requires:       python3-gobject
Requires:       gtk3
Requires:       flatpak
Requires:       libnotify
Requires:       velocitty
Requires:       zstd
Requires:       hicolor-icon-theme

%description
App boxes let IndomitusOS run software that isn't available as a Flatpak:
double-click a .deb or .rpm package to install it, use apt and dnf in the
terminal, or set up a box with development tools. Boxes are ordinary
Distrobox containers, run by Podman without administrator rights.

%prep
# Nothing to unpack.

%build
python3 -m json.tool %{SOURCE1} >/dev/null
python3 -m json.tool %{SOURCE2} >/dev/null

%install
install -Dpm0644 %{SOURCE0} %{buildroot}%{_datadir}/indomitusos-boxes/boxes.py
install -Dpm0644 %{SOURCE1} %{buildroot}%{_datadir}/indomitusos-boxes/boxes.json
install -Dpm0644 %{SOURCE2} %{buildroot}%{_datadir}/indomitusos-boxes/flatpaks.json
install -Dpm0755 %{SOURCE3} %{buildroot}%{_bindir}/indomitusos-box
install -Dpm0755 %{SOURCE4} %{buildroot}%{_bindir}/indomitusos-install-package
install -Dpm0644 %{SOURCE5} %{buildroot}%{_datadir}/applications/com.indomitusgroup.InstallPackage.desktop
install -Dpm0755 %{SOURCE17} %{buildroot}%{_bindir}/indomitusos-app-boxes
install -Dpm0644 %{SOURCE18} %{buildroot}%{_datadir}/applications/com.indomitusgroup.AppBoxes.desktop
install -Dpm0644 %{SOURCE19} %{buildroot}%{_datadir}/icons/hicolor/scalable/apps/com.indomitusgroup.AppBoxes.svg
install -Dpm0755 %{SOURCE6} %{buildroot}%{_bindir}/apt
install -Dpm0644 %{SOURCE7} %{buildroot}%{_sysconfdir}/profile.d/zz-indomitusos-boxes.sh
install -Dpm0644 %{SOURCE8} %{buildroot}%{_datadir}/nemo/actions/indomitusos-open-in-box.nemo_action
install -Dpm0644 %{SOURCE9} %{buildroot}%{_datadir}/nemo/actions/indomitusos-open-folder-in-box.nemo_action
install -Dpm0755 %{SOURCE10} %{buildroot}%{_libexecdir}/indomitusos-have-box
install -Dpm0755 %{SOURCE16} %{buildroot}%{_libexecdir}/indomitusos-box-launch
install -Dpm0644 %{SOURCE11} %{buildroot}%{_userunitdir}/indomitusos-boxes-check.service
install -Dpm0644 %{SOURCE12} %{buildroot}%{_userunitdir}/indomitusos-boxes-check.timer
install -Dpm0644 %{SOURCE13} %{buildroot}%{_userunitdir}/indomitusos-boxes-tidy.service
install -Dpm0644 %{SOURCE14} %{buildroot}%{_datadir}/indomitusos-boxes/install-node.sh
install -Dpm0644 %{SOURCE22} %{buildroot}%{_datadir}/indomitusos-boxes/nodejs-keys.gpg
install -Dpm0644 %{SOURCE15} %{buildroot}%{_datadir}/user-tmpfiles.d/indomitusos-boxes.conf

%check
desktop-file-validate %{buildroot}%{_datadir}/applications/com.indomitusgroup.InstallPackage.desktop
desktop-file-validate %{buildroot}%{_datadir}/applications/com.indomitusgroup.AppBoxes.desktop
python3 -B %{SOURCE20}
INDOMITUSOS_BOXES_SOURCE=%{_sourcedir} python3 -B %{SOURCE21}

%files
%dir %{_datadir}/indomitusos-boxes
%{_datadir}/indomitusos-boxes/*
%{_bindir}/indomitusos-box
%{_bindir}/indomitusos-install-package
%{_bindir}/indomitusos-app-boxes
%{_bindir}/apt
%{_datadir}/applications/com.indomitusgroup.InstallPackage.desktop
%{_datadir}/applications/com.indomitusgroup.AppBoxes.desktop
%{_datadir}/icons/hicolor/scalable/apps/com.indomitusgroup.AppBoxes.svg
%config(noreplace) %{_sysconfdir}/profile.d/zz-indomitusos-boxes.sh
%{_datadir}/nemo/actions/indomitusos-open-in-box.nemo_action
%{_datadir}/nemo/actions/indomitusos-open-folder-in-box.nemo_action
%{_libexecdir}/indomitusos-have-box
%{_libexecdir}/indomitusos-box-launch
%{_datadir}/user-tmpfiles.d/indomitusos-boxes.conf
%{_userunitdir}/indomitusos-boxes-check.service
%{_userunitdir}/indomitusos-boxes-check.timer
%{_userunitdir}/indomitusos-boxes-tidy.service

%changelog
* Tue Dec 29 2026 IndomitusOS <hello@indomitusgroup.com> - 1.9.2-1.indomitusos
- "sudo apt install NAME" doesn't ask for a password first, like "apt install"
- With Nvidia's own driver, apps in new boxes use it too. Rebuild a box that was
  made before in App Boxes

* Tue Dec 29 2026 IndomitusOS <hello@indomitusgroup.com> - 1.9.1-1.indomitusos
- Notes the boxes' titles with their updates, for the update icon
- The Development tools box really picks a version of Rust when it's set up. A
  box made before gets one with its next update
- It also has xdg-utils, which packaging a Tauri app as an AppImage can need

* Tue Dec 29 2026 IndomitusOS <hello@indomitusgroup.com> - 1.9.0-1.indomitusos
- "sudo dnf install NAME", as most guides have it, works in the Fedora box too,
  and so do yum, apt-get and options in front: dnf -y install NAME

* Mon Dec 28 2026 IndomitusOS <hello@indomitusgroup.com> - 1.8.0-1.indomitusos
- Rebuilding a box notes how far it is, so that what was interrupted is finished
  the right way. If what's installed in a box can't be found out, it asks first
  and keeps the old box
- Boxes that couldn't be looked at are no longer shown as up to date
- What apps print doesn't go to the system's log any more, and last-problem.txt
  leaves out file names and addresses and is deleted after a week
- Node.js is only installed if its release is signed by someone who may

* Sun Dec 27 2026 IndomitusOS <hello@indomitusgroup.com> - 1.7.1-1.indomitusos
- npm in the Development box no longer asks to be updated; the box does that

* Sat Dec 26 2026 IndomitusOS <hello@indomitusgroup.com> - 1.7.0-1.indomitusos
- A rebuild that can't put everything back changes nothing, and asks whether to
  go on without it
- Updates of a box count as failed if its list of packages couldn't be renewed,
  and nothing is forgotten when Podman doesn't answer
- Looking into a package takes little memory, whatever its size
- The report about an app that didn't start leaves out what it was to open
- "rpm-ostree install" says why packages can't be added to the system, and what to
  do instead

* Sat Dec 26 2026 IndomitusOS <hello@indomitusgroup.com> - 1.6.0-1.indomitusos
- Any command that's in a box works in every terminal: typing it runs it there
- The Development box's commands work everywhere from the start
- A command from one box no longer takes the place of another box's own

* Fri Dec 25 2026 IndomitusOS <hello@indomitusgroup.com> - 1.5.1-1.indomitusos
- Leave ordinary updates to the update icon when it's in the panel

* Fri Dec 25 2026 IndomitusOS <hello@indomitusgroup.com> - 1.5.0-1.indomitusos
- Make boxes of your own in App Boxes: Arch, openSUSE, Kali and others, or any
  container image, with a home folder of their own if wanted
- Add apps that were installed in a box's terminal to the menu
- Look for updates in Arch and openSUSE boxes too

* Fri Dec 25 2026 IndomitusOS <hello@indomitusgroup.com> - 1.4.0-1.indomitusos
- App Boxes, an app to look after boxes
- Downloaded .deb and .rpm files have boxes of their own
- Rebuild a broken box and put its apps back
- Installs and updates can report progress and be cancelled
- Only one program changes a box at a time
- Don't stop a box after a check if an app in it was opened meanwhile
- Boxes get updates that need a new package too

* Fri Dec 25 2026 IndomitusOS <hello@indomitusgroup.com> - 1.3.1-1.indomitusos
- Every box has the libraries for apps that draw with the graphics card, and
  keeps them when other apps are removed (Alacritty, for one, didn't open)

* Fri Dec 25 2026 IndomitusOS <hello@indomitusgroup.com> - 1.3.0-1.indomitusos
- An app from a box that can't start says why, instead of doing nothing
- Say so when a box is still starting
- The terminal suggests dnf, or the Development tools box for what's in it
- Packages installed with dnf under another name are added to the system too

* Fri Dec 25 2026 IndomitusOS <hello@indomitusgroup.com> - 1.2.0-1.indomitusos
- Apps in boxes follow the desktop's theme, icons and font on Wayland
- Make the folder for a user's own menu entries before the desktop starts;
  Cinnamon ignored apps added to it if it was made later

* Fri Dec 25 2026 IndomitusOS <hello@indomitusgroup.com> - 1.1.0-1.indomitusos
- Install packages by name from a box's own repositories, for Armory
- Add a box for apps from Debian 13
- Say so when an app couldn't be added to the menu
- Wait for a running update of the box before installing or removing

* Tue Dec 22 2026 IndomitusOS <hello@indomitusgroup.com> - 1.0.0-1.indomitusos
- First version
