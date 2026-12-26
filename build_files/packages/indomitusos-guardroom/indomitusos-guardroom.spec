# Guardroom: how the computer is protected, on one page. Every file lives next
# to this spec.

Name:           indomitusos-guardroom
Version:        1.0.0
Release:        1.indomitusos%{?dist}
Summary:        See how this computer is protected, and what could be better
License:        GPL-3.0-or-later
URL:            https://github.com/IndomitusGroup/IndomitusOS
Source0:        indomitusos-guardroom
Source1:        checks.py
Source2:        com.indomitusgroup.Guardroom.desktop
Source3:        com.indomitusgroup.Guardroom.svg
Source4:        test_checks.py
BuildArch:      noarch

BuildRequires:  desktop-file-utils
BuildRequires:  openssl
BuildRequires:  python3

Requires:       python3
Requires:       python3-gobject
Requires:       gtk3
Requires:       hicolor-icon-theme
Requires:       iproute
Requires:       openssl
Requires:       polkit
Requires:       procps-ng
Requires:       util-linux
Requires:       indomitusos-boxes
Requires:       indomitusos-hardening
Requires:       indomitusos-updates

%description
Guardroom shows how a computer is protected: updates and their signatures, the
firewall and listening programs, remote access, Secure Boot, disk encryption,
logins, SELinux, the virus list, what Flatpak apps can reach and certificates
that were added. It only reads and reports, without administrator rights.

%prep
# Nothing to unpack.

%build
python3 -c "import ast, sys; [ast.parse(open(f).read()) for f in sys.argv[1:]]" %{SOURCE0} %{SOURCE1}

%install
install -Dpm0755 %{SOURCE0} %{buildroot}%{_bindir}/indomitusos-guardroom
install -Dpm0644 %{SOURCE1} %{buildroot}%{_datadir}/indomitusos-guardroom/checks.py
install -Dpm0644 %{SOURCE2} %{buildroot}%{_datadir}/applications/com.indomitusgroup.Guardroom.desktop
install -Dpm0644 %{SOURCE3} %{buildroot}%{_datadir}/icons/hicolor/scalable/apps/com.indomitusgroup.Guardroom.svg

%check
desktop-file-validate %{buildroot}%{_datadir}/applications/com.indomitusgroup.Guardroom.desktop
PYTHONPATH=%{buildroot}%{_datadir}/indomitusos-guardroom python3 -B %{SOURCE4}

%files
%{_bindir}/indomitusos-guardroom
%dir %{_datadir}/indomitusos-guardroom
%{_datadir}/indomitusos-guardroom/checks.py
%{_datadir}/applications/com.indomitusgroup.Guardroom.desktop
%{_datadir}/icons/hicolor/scalable/apps/com.indomitusgroup.Guardroom.svg

%changelog
* Fri Dec 25 2026 IndomitusOS <hello@indomitusgroup.com> - 1.0.0-1.indomitusos
- First version
