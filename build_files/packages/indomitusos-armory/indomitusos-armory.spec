# Armory: one store for apps from Flathub, Fedora, Debian and Ubuntu. Every
# file lives next to this spec. The list of apps isn't in this package: the
# Containerfile makes it with build-catalog.py in every image build.

Name:           indomitusos-armory
Version:        0.2.0
Release:        1.indomitusos%{?dist}
Summary:        Find and install apps from Flathub, Fedora, Debian and Ubuntu
License:        GPL-3.0-or-later
URL:            https://github.com/IndomitusGroup/IndomitusOS
Source0:        indomitusos-armory
Source1:        catalog.py
Source2:        rules.json
Source3:        com.indomitusgroup.Armory.desktop
Source4:        com.indomitusgroup.Armory.svg
BuildArch:      noarch
Obsoletes:      indomitusos-store < 0.2.0

BuildRequires:  desktop-file-utils
BuildRequires:  python3

Requires:       flatpak
Requires:       gtk3
Requires:       indomitusos-boxes >= 1.2.0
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
install -Dpm0644 %{SOURCE2} %{buildroot}%{_datadir}/indomitusos-armory/rules.json
install -Dpm0644 %{SOURCE3} %{buildroot}%{_datadir}/applications/com.indomitusgroup.Armory.desktop
install -Dpm0644 %{SOURCE4} %{buildroot}%{_datadir}/icons/hicolor/scalable/apps/com.indomitusgroup.Armory.svg

%check
desktop-file-validate %{buildroot}%{_datadir}/applications/com.indomitusgroup.Armory.desktop

%files
%{_bindir}/indomitusos-armory
%dir %{_datadir}/indomitusos-armory
%{_datadir}/indomitusos-armory/catalog.py
%{_datadir}/indomitusos-armory/rules.json
%{_datadir}/applications/com.indomitusgroup.Armory.desktop
%{_datadir}/icons/hicolor/scalable/apps/com.indomitusgroup.Armory.svg

%changelog
* Fri Dec 25 2026 IndomitusOS <hello@indomitusgroup.com> - 0.2.0-1.indomitusos
- Call it Armory

* Fri Dec 25 2026 IndomitusOS <hello@indomitusgroup.com> - 0.1.0-1.indomitusos
- First version
