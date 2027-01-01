# Armory: one store for apps from Flathub, Fedora, Debian and Ubuntu. Every
# file lives next to this spec. The list of apps isn't in this package: the
# Containerfile makes it with build-catalog.py in every image build.

Name:           indomitusos-armory
Version:        0.8.2
Release:        1.indomitusos%{?dist}
Summary:        Find and install apps from Flathub, Fedora, Debian and Ubuntu
License:        GPL-3.0-or-later
URL:            https://github.com/IndomitusGroup/IndomitusOS
Source0:        indomitusos-armory
Source1:        catalog.py
Source2:        rules.json
Source3:        com.indomitusgroup.Armory.desktop
Source4:        com.indomitusgroup.Armory.svg
Source5:        flatpaks.py
Source6:        test_catalog.py
BuildArch:      noarch
Obsoletes:      indomitusos-store < 0.2.0

BuildRequires:  desktop-file-utils
BuildRequires:  python3

Requires:       flatpak
Requires:       flatpak-libs >= 1.14
Requires:       gtk3
Requires:       indomitusos-boxes >= 1.8.0
Requires:       indomitusos-updates >= 1.6.0
Requires:       python3
Requires:       python3-gobject
Requires:       hicolor-icon-theme

%description
One place to find apps. Each app is listed once, with the best source chosen:
a Flatpak if there is one, and otherwise Fedora's, Debian's or Ubuntu's own
package. Packages go into an app box, which is set up the first time.

%prep
# Nothing to unpack.

%build
python3 -m json.tool %{SOURCE2} >/dev/null

%install
install -Dpm0755 %{SOURCE0} %{buildroot}%{_bindir}/indomitusos-armory
install -Dpm0644 %{SOURCE1} %{buildroot}%{_datadir}/indomitusos-armory/catalog.py
install -Dpm0644 %{SOURCE5} %{buildroot}%{_datadir}/indomitusos-armory/flatpaks.py
install -Dpm0644 %{SOURCE2} %{buildroot}%{_datadir}/indomitusos-armory/rules.json
install -Dpm0644 %{SOURCE3} %{buildroot}%{_datadir}/applications/com.indomitusgroup.Armory.desktop
install -Dpm0644 %{SOURCE4} %{buildroot}%{_datadir}/icons/hicolor/scalable/apps/com.indomitusgroup.Armory.svg

%check
desktop-file-validate %{buildroot}%{_datadir}/applications/com.indomitusgroup.Armory.desktop
INDOMITUSOS_ARMORY_SOURCE=%{buildroot}%{_datadir}/indomitusos-armory python3 -B %{SOURCE6}

%files
%{_bindir}/indomitusos-armory
%dir %{_datadir}/indomitusos-armory
%{_datadir}/indomitusos-armory/catalog.py
%{_datadir}/indomitusos-armory/flatpaks.py
%{_datadir}/indomitusos-armory/rules.json
%{_datadir}/applications/com.indomitusgroup.Armory.desktop
%{_datadir}/icons/hicolor/scalable/apps/com.indomitusgroup.Armory.svg

%changelog
* Fri Jan 01 2027 IndomitusOS <hello@indomitusgroup.com> - 0.8.2-1.indomitusos
- On a new system, waits for Flathub's list of apps. Before, apps that Flathub
  has were offered from Fedora for the first minute

* Wed Dec 30 2026 IndomitusOS <hello@indomitusgroup.com> - 0.8.1-1.indomitusos
- An installed app's page shows the version you have. Before, it was the one in
  the source's list of apps, which could be older
- The Updates page gets the newest list if it doesn't know an update's version

* Wed Dec 30 2026 IndomitusOS <hello@indomitusgroup.com> - 0.8.0-1.indomitusos
- The Updates page says what's new in a system update before it's downloaded:
  our own changes, security fixes, and each part with its old and new version.
  After the restart, it still shows what the update changed

* Tue Dec 29 2026 IndomitusOS <hello@indomitusgroup.com> - 0.7.0-1.indomitusos
- The system update is on the Updates page too, with its download and restart
- If the update icon's list differs from what Armory finds, it's made again

* Mon Dec 28 2026 IndomitusOS <hello@indomitusgroup.com> - 0.6.0-1.indomitusos
- An app is tied to one exact source: where it's set up, its name and its
  address. A person's own source called flathub isn't taken for Flathub, and
  its apps are installed only for them
- A link on a website only opens the source it's about
- Says when app boxes couldn't be looked at, instead of showing no updates
- Typing in the search field is never held up

* Sat Dec 26 2026 IndomitusOS <hello@indomitusgroup.com> - 0.5.1-1.indomitusos
- Opens the size it was left at, ready to type in the search field

* Sat Dec 26 2026 IndomitusOS <hello@indomitusgroup.com> - 0.5.0-1.indomitusos
- Only Flathub's own list can say that an app is by its developer
- A .flatpakref file opens the source it names, or says that it isn't known
- Faster search and "Show more"; checks for updates no longer overlap
- Tells when system updates are blocked

* Sat Dec 26 2026 IndomitusOS <hello@indomitusgroup.com> - 0.4.0-1.indomitusos
- A button (and F5) that looks for new apps and updates right away
- App lists are looked at every four hours instead of daily, and new apps show
  up without opening Armory again
- Change where an installed app comes from, also for apps that are part of
  IndomitusOS

* Fri Dec 25 2026 IndomitusOS <hello@indomitusgroup.com> - 0.3.0-1.indomitusos
- Updates page for Flatpaks and app boxes
- Real progress while installing, and a way to cancel
- Opens .flatpakref files and links from Flathub's website

* Fri Dec 25 2026 IndomitusOS <hello@indomitusgroup.com> - 0.2.0-1.indomitusos
- Call it Armory

* Fri Dec 25 2026 IndomitusOS <hello@indomitusgroup.com> - 0.1.0-1.indomitusos
- First version
