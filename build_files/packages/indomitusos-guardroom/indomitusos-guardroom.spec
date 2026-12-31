# Guardroom: how the computer is protected, on one page. Every file lives next
# to this spec.

Name:           indomitusos-guardroom
Version:        1.6.0
Release:        1.indomitusos%{?dist}
Summary:        See how this computer is protected, and what could be better
License:        GPL-3.0-or-later
URL:            https://github.com/IndomitusGroup/IndomitusOS
Source0:        indomitusos-guardroom
Source1:        checks.py
Source2:        com.indomitusgroup.Guardroom.desktop
Source3:        com.indomitusgroup.Guardroom.svg
Source4:        test_checks.py
Source5:        firewall_page.py
Source6:        indomitusos-firewall
Source7:        com.indomitusgroup.guardroom.policy
Source8:        com.indomitusgroup.Firewall.desktop
Source9:        indomitusos-firewall-off
Source10:       indomitusos-firewall-on@.timer
BuildArch:      noarch

BuildRequires:  desktop-file-utils
BuildRequires:  openssl
BuildRequires:  python3
BuildRequires:  systemd-rpm-macros

Requires:       python3
Requires:       python3-gobject
Requires:       firewalld
Requires:       NetworkManager
Requires:       gtk3
Requires:       hicolor-icon-theme
Requires:       iproute
Requires:       openssl
Requires:       polkit
Requires:       procps-ng
Requires:       util-linux
Requires:       indomitusos-boxes
Requires:       indomitusos-hardening
Requires:       indomitusos-updates >= 1.4.0

%description
Guardroom shows how a computer is protected: updates and their signatures, the
firewall and listening programs, remote access, Secure Boot, disk encryption,
logins, SELinux, the virus list, what Flatpak apps can reach and certificates
that were added. That page only reads and reports, without administrator
rights. A second page chooses what other devices can reach through the firewall,
and turns it on or off.

%prep
# Nothing to unpack.

%build
python3 -c "import ast, sys; [ast.parse(open(f).read()) for f in sys.argv[1:]]" %{SOURCE0} %{SOURCE1} %{SOURCE5} %{SOURCE6} %{SOURCE9}

%install
install -Dpm0755 %{SOURCE0} %{buildroot}%{_bindir}/indomitusos-guardroom
install -Dpm0644 %{SOURCE1} %{buildroot}%{_datadir}/indomitusos-guardroom/checks.py
install -Dpm0644 %{SOURCE2} %{buildroot}%{_datadir}/applications/com.indomitusgroup.Guardroom.desktop
install -Dpm0644 %{SOURCE3} %{buildroot}%{_datadir}/icons/hicolor/scalable/apps/com.indomitusgroup.Guardroom.svg
install -Dpm0644 %{SOURCE5} %{buildroot}%{_datadir}/indomitusos-guardroom/firewall_page.py
install -Dpm0755 %{SOURCE6} %{buildroot}%{_libexecdir}/indomitusos-firewall
install -Dpm0644 %{SOURCE7} %{buildroot}%{_datadir}/polkit-1/actions/com.indomitusgroup.guardroom.policy
install -Dpm0644 %{SOURCE8} %{buildroot}%{_datadir}/applications/com.indomitusgroup.Firewall.desktop
install -Dpm0755 %{SOURCE9} %{buildroot}%{_libexecdir}/indomitusos-firewall-off
install -Dpm0644 %{SOURCE10} %{buildroot}%{_unitdir}/indomitusos-firewall-on@.timer

%check
desktop-file-validate %{buildroot}%{_datadir}/applications/com.indomitusgroup.Firewall.desktop
desktop-file-validate %{buildroot}%{_datadir}/applications/com.indomitusgroup.Guardroom.desktop
PYTHONPATH=%{buildroot}%{_datadir}/indomitusos-guardroom python3 -B %{SOURCE4}

%files
%{_bindir}/indomitusos-guardroom
%dir %{_datadir}/indomitusos-guardroom
%{_datadir}/indomitusos-guardroom/checks.py
%{_datadir}/indomitusos-guardroom/firewall_page.py
%{_libexecdir}/indomitusos-firewall
%{_libexecdir}/indomitusos-firewall-off
%{_unitdir}/indomitusos-firewall-on@.timer
%{_datadir}/polkit-1/actions/com.indomitusgroup.guardroom.policy
%{_datadir}/applications/com.indomitusgroup.Firewall.desktop
%{_datadir}/applications/com.indomitusgroup.Guardroom.desktop
%{_datadir}/icons/hicolor/scalable/apps/com.indomitusgroup.Guardroom.svg

%changelog
* Wed Dec 30 2026 IndomitusOS <hello@indomitusgroup.com> - 1.6.0-1.indomitusos
- Firewall: a list of trusted networks instead of one home network, such as
  those at home and at work. Add ones you've used before, or remove them, from
  anywhere. A network you marked as home is on the list already
- Firewall: next to what you've opened, it says whether that's open right now

* Wed Dec 30 2026 IndomitusOS <hello@indomitusgroup.com> - 1.5.0-1.indomitusos
- Firewall: if you open something on your home network and no network is marked
  as home yet, it asks whether the one you're on is. Before, it stayed closed
- Firewall: the page follows along when you change networks

* Wed Dec 30 2026 IndomitusOS <hello@indomitusgroup.com> - 1.4.1-1.indomitusos
- System updates open Armory's Updates page, like app updates, instead of Welcome

* Mon Dec 28 2026 IndomitusOS <hello@indomitusgroup.com> - 1.4.0-1.indomitusos
- Says that something protects this computer only if it's really running, not if
  it's just set to start
- Strict: also looks at what USBGuard does with new devices, and at FireWire
- Remote login: says so if another open port may be the one it uses
- Updates: says so if the signing key can't be compared with the original, or if
  it isn't known whether a downloaded update has an urgent fix
- Reads only the start of the virus list, not the whole file

* Sat Dec 26 2026 IndomitusOS <hello@indomitusgroup.com> - 1.3.1-1.indomitusos
- Opens the size it was left at

* Sat Dec 26 2026 IndomitusOS <hello@indomitusgroup.com> - 1.3.0-1.indomitusos
- Update signatures: tells apart ours, someone else's and a rule that blocks
  every update, and goes by where updates come from now
- Says when it can't tell what detailed firewall rules let in
- Strict: also checks its kernel options and the block on USB devices
- App updates: says when Flatpak couldn't be asked
- Turning the firewall off or on never leaves it without what brings it back
- Tells when a system that was changed with rpm-ostree can't be updated, and how
  to undo it

* Fri Dec 25 2026 IndomitusOS <hello@indomitusgroup.com> - 1.2.0-1.indomitusos
- A switch to turn the firewall off: for a while, until a restart or for good
- Say that the firewall is off when it's stopped but starts with the computer

* Fri Dec 25 2026 IndomitusOS <hello@indomitusgroup.com> - 1.1.1-1.indomitusos
- Don't count firewall rules of zones that no network uses

* Fri Dec 25 2026 IndomitusOS <hello@indomitusgroup.com> - 1.1.0-1.indomitusos
- A Firewall page, for firewalld: what other devices can reach, and from where
- The overview says exactly what's open, and which programs can be reached
- Say so when a computer doesn't offer Secure Boot, instead of "couldn't check"

* Fri Dec 25 2026 IndomitusOS <hello@indomitusgroup.com> - 1.0.0-1.indomitusos
- First version
