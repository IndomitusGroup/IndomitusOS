# Gufw, the graphical front end for the ufw firewall (used by Linux Mint).
# Not packaged in Fedora 45, so IndomitusOS builds it from upstream source.
# Upstream installs with python-distutils-extra, which Fedora no longer has,
# so this spec installs the files by hand to the paths Gufw expects.
# The source is pinned to the exact git commit of the 26.04 tag.

%global commit 51397e7d6d660194d4d8d4c654f0ab89f67c7a6a

Name:           gufw
Version:        26.04
Release:        1.indomitusos%{?dist}
Summary:        Graphical user interface for the ufw firewall
License:        GPL-3.0-or-later
URL:            https://github.com/costales/gufw
Source0:        %{url}/archive/%{commit}/%{name}-%{commit}.tar.gz
BuildArch:      noarch

BuildRequires:  gettext
BuildRequires:  desktop-file-utils

Requires:       ufw
Requires:       python3
Requires:       python3-gobject
Requires:       gtk3
Requires:       polkit
Requires:       hicolor-icon-theme

%description
Gufw is an easy, intuitive way to manage the ufw firewall. It covers common
tasks such as allowing or blocking preconfigured applications, common
peer-to-peer programs or individual ports, and shows which services are
listening for connections.

%prep
%autosetup -n %{name}-%{commit}

%build
# Translations for the program.
for po in po/*.po; do
    lang="$(basename "${po}" .po)"
    mkdir -p "locale/${lang}/LC_MESSAGES"
    msgfmt -o "locale/${lang}/LC_MESSAGES/gufw.mo" "${po}"
done
# Translated desktop file (upstream uses intltool-style "_Name" keys).
ls po/*.po | xargs -n1 basename | sed 's/\.po$//' > po/LINGUAS
sed 's/^_//' gufw.desktop.in > gufw.desktop.tmp
msgfmt --desktop --template=gufw.desktop.tmp -d po -o gufw.desktop

%install
install -Dpm0755 bin/gufw %{buildroot}%{_bindir}/gufw
install -Dpm0755 bin/gufw-pkexec %{buildroot}%{_bindir}/gufw-pkexec
# The launcher runs /usr/share/gufw/gufw/gufw.py, and the program loads its
# interface from /usr/share/gufw/ui and /usr/share/gufw/media.
mkdir -p %{buildroot}%{_datadir}/gufw
cp -a gufw %{buildroot}%{_datadir}/gufw/gufw
cp -a data/ui data/media %{buildroot}%{_datadir}/gufw/
install -Dpm0644 data/icons/48x48/apps/gufw.png %{buildroot}%{_datadir}/icons/hicolor/48x48/apps/gufw.png
install -Dpm0644 data/icons/scalable/apps/gufw.svg %{buildroot}%{_datadir}/icons/hicolor/scalable/apps/gufw.svg
install -Dpm0644 gufw.desktop %{buildroot}%{_datadir}/applications/gufw.desktop
install -Dpm0644 policykit/actions/com.ubuntu.pkexec.gufw.policy %{buildroot}%{_datadir}/polkit-1/actions/com.ubuntu.pkexec.gufw.policy
install -Dpm0644 data/metainfo/io.github.costales.gufw.metainfo.xml %{buildroot}%{_datadir}/metainfo/io.github.costales.gufw.metainfo.xml
mkdir -p %{buildroot}%{_sysconfdir}/gufw/app_profiles
cp -p data/app_profiles/* %{buildroot}%{_sysconfdir}/gufw/app_profiles/
install -Dpm0644 man/gufw.8 %{buildroot}%{_mandir}/man8/gufw.8
mkdir -p %{buildroot}%{_datadir}/locale
cp -a locale/. %{buildroot}%{_datadir}/locale/
%find_lang %{name}

%check
desktop-file-validate %{buildroot}%{_datadir}/applications/gufw.desktop

%files -f %{name}.lang
%license COPYING.GPL3
%doc README.md
%{_bindir}/gufw
%{_bindir}/gufw-pkexec
%{_datadir}/gufw/
%{_datadir}/applications/gufw.desktop
%{_datadir}/icons/hicolor/48x48/apps/gufw.png
%{_datadir}/icons/hicolor/scalable/apps/gufw.svg
%{_datadir}/polkit-1/actions/com.ubuntu.pkexec.gufw.policy
%{_datadir}/metainfo/io.github.costales.gufw.metainfo.xml
%dir %{_sysconfdir}/gufw
%dir %{_sysconfdir}/gufw/app_profiles
%config(noreplace) %{_sysconfdir}/gufw/app_profiles/*
%{_mandir}/man8/gufw.8*

%changelog
* Mon Dec 21 2026 IndomitusOS - 26.04-1.indomitusos
- Package Gufw 26.04 for IndomitusOS (not in Fedora 45)
