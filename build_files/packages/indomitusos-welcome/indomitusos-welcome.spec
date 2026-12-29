# IndomitusOS Welcome: the window that greets new users. Its source lives in
# this folder (no download), so it builds from the files next to this spec.

Name:           indomitusos-welcome
Version:        1.8.0
Release:        1.indomitusos%{?dist}
Summary:        First steps, apps and help for IndomitusOS
License:        GPL-3.0-or-later
URL:            https://github.com/IndomitusGroup/IndomitusOS
Source0:        indomitusos-welcome
Source1:        apps.json
Source2:        com.indomitusgroup.Welcome.desktop
Source3:        indomitusos-welcome-autostart.desktop
Source4:        logo.png
Source5:        icon-48.png
Source6:        icon-128.png
BuildArch:      noarch

BuildRequires:  desktop-file-utils
BuildRequires:  python3

Requires:       python3
Requires:       python3-gobject
Requires:       gtk3
Requires:       flatpak
Requires:       polkit
Requires:       rpm-ostree
Requires:       bootc
Requires:       indomitusos-updates >= 1.2.0
Requires:       indomitusos-hardening
Requires:       indomitusos-boxes >= 1.8.0
Requires:       indomitusos-guardroom >= 1.1.0
Requires:       indomitus-classic-theme
Requires:       indomitusos-layouts
Requires:       indomitusos-graphics

%description
The IndomitusOS welcome window: checks updates, the firewall, Secure Boot,
graphics and the fingerprint reader; offers the indiSuite apps and a few
recommended apps from Flathub; and links to help.

%prep
# Nothing to unpack.

%build
python3 -m py_compile %{SOURCE0}
python3 -c "import json, sys; json.load(open(sys.argv[1]))" %{SOURCE1}

%install
install -Dm0755 %{SOURCE0} %{buildroot}%{_bindir}/indomitusos-welcome
install -Dm0644 %{SOURCE1} %{buildroot}%{_datadir}/%{name}/apps.json
install -Dm0644 %{SOURCE4} %{buildroot}%{_datadir}/%{name}/logo.png
install -Dm0644 %{SOURCE2} %{buildroot}%{_datadir}/applications/com.indomitusgroup.Welcome.desktop
install -Dm0644 %{SOURCE3} %{buildroot}%{_sysconfdir}/xdg/autostart/indomitusos-welcome.desktop
install -Dm0644 %{SOURCE5} %{buildroot}%{_datadir}/icons/hicolor/48x48/apps/indomitusos-welcome.png
install -Dm0644 %{SOURCE6} %{buildroot}%{_datadir}/icons/hicolor/128x128/apps/indomitusos-welcome.png

%check
desktop-file-validate %{buildroot}%{_datadir}/applications/com.indomitusgroup.Welcome.desktop
desktop-file-validate %{buildroot}%{_sysconfdir}/xdg/autostart/indomitusos-welcome.desktop

%files
%{_bindir}/indomitusos-welcome
%{_datadir}/%{name}/
%{_datadir}/applications/com.indomitusgroup.Welcome.desktop
%config(noreplace) %{_sysconfdir}/xdg/autostart/indomitusos-welcome.desktop
%{_datadir}/icons/hicolor/48x48/apps/indomitusos-welcome.png
%{_datadir}/icons/hicolor/128x128/apps/indomitusos-welcome.png

%changelog
* Tue Dec 29 2026 IndomitusOS <hello@indomitusgroup.com> - 1.8.0-1.indomitusos
- First steps offers the edition with Nvidia's own driver on computers with a
  card that it supports, with the approval that Secure Boot needs, and the way back

* Tue Dec 29 2026 IndomitusOS <hello@indomitusgroup.com> - 1.7.0-1.indomitusos
- First steps opens Desktop Layout, to arrange the panels another way

* Mon Dec 28 2026 IndomitusOS <hello@indomitusgroup.com> - 1.6.6-1.indomitusos
- Switching the Classic look doesn't hold up the window
- Says when it isn't known whether a downloaded update has an urgent fix

* Sun Dec 27 2026 IndomitusOS <hello@indomitusgroup.com> - 1.6.5-1.indomitusos
- The fingerprint reader's row opens Fingerprints. It said Users and Groups,
  which has nothing for fingerprints on Cinnamon

* Sat Dec 26 2026 IndomitusOS <hello@indomitusgroup.com> - 1.6.4-1.indomitusos
- Apps that get installed while the window is open, as on the first boot, no
  longer keep saying Install

* Sat Dec 26 2026 IndomitusOS <hello@indomitusgroup.com> - 1.6.3-1.indomitusos
- The window opens without waiting for other programs
- Tells when system updates are blocked

* Sat Dec 26 2026 IndomitusOS <hello@indomitusgroup.com> - 1.6.2-1.indomitusos
- indiEdit is a Flatpak now

* Fri Dec 25 2026 IndomitusOS <hello@indomitusgroup.com> - 1.6.1-1.indomitusos
- The firewall is firewalld now, and opens in Guardroom

* Fri Dec 25 2026 IndomitusOS <hello@indomitusgroup.com> - 1.6.0-1.indomitusos
- Open Guardroom from First steps
- Choose when the update icon is shown; checking for updates needs no password

* Fri Dec 25 2026 IndomitusOS <hello@indomitusgroup.com> - 1.5.0-1.indomitusos
- App boxes have their own app now
- Armory instead of Bazaar

* Fri Dec 25 2026 IndomitusOS <hello@indomitusgroup.com> - 1.4.2-1.indomitusos
- Suggest dnf for the terminal

* Fri Dec 25 2026 IndomitusOS <hello@indomitusgroup.com> - 1.4.1-1.indomitusos
- Says when a system update is urgent, and why

* Thu Dec 24 2026 IndomitusOS <hello@indomitusgroup.com> - 1.4.0-2.indomitusos
- LibreOffice now comes with IndomitusOS, so it's no longer a suggestion

* Wed Dec 23 2026 IndomitusOS <hello@indomitusgroup.com> - 1.4.0-1.indomitusos
- Classic look switch

* Tue Dec 22 2026 IndomitusOS <hello@indomitusgroup.com> - 1.3.0-1.indomitusos
- indiMailbox installs from Indomitus Group's Flatpak repository; indiEdit opens
- App boxes page
- No separate Dell edition any more

* Mon Dec 21 2026 IndomitusOS <hello@indomitusgroup.com> - 1.2.0-1.indomitusos
- Security level row and automatic-downloads switch; --page option

* Mon Dec 21 2026 IndomitusOS <hello@indomitusgroup.com> - 1.1.0-1.indomitusos
- Show progress while the included Flatpak apps install on first boot

* Mon Dec 21 2026 IndomitusOS <hello@indomitusgroup.com> - 1.0.0-1.indomitusos
- First version
