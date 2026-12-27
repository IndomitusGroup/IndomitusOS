# Fingerprint settings (Linux Mint's Fingwit). Not packaged in Fedora 45, so
# IndomitusOS builds it from source, pinned to the exact git commit of the
# 1.1.4 release tag.
# Only the app: its PAM module and the settings for it are for Debian's way of
# signing in. build_files/variants/dell.sh sets up what they do for Fedora's.

%global commit 5876d15597c6af01f14b60ddfdd8e6f830fdeb64

Name:           fingwit
Version:        1.1.4
Release:        1.indomitusos%{?dist}
Summary:        Fingerprint settings (Linux Mint's Fingwit)
License:        GPL-3.0-only
URL:            https://github.com/xapp-project/fingwit
Source0:        %{url}/archive/%{commit}/%{name}-%{commit}.tar.gz
Patch0:         fedora-authselect.patch
BuildArch:      noarch

BuildRequires:  gettext
BuildRequires:  python3
BuildRequires:  desktop-file-utils

Requires:       python3
Requires:       python3-gobject
Requires:       python3-setproctitle
Requires:       gtk3
Requires:       xapps
Requires:       xapp-symbolic-icons
Requires:       authselect
Requires:       polkit
Requires:       fprintd
Requires:       fprintd-pam

%description
Fingwit adds and removes your fingerprints, and switches signing in with them
on and off. Linux Mint's XApp, set up for Fedora's authselect.

%prep
%autosetup -p1 -n %{name}-%{commit}

%build
sed -i 's/__PROJECT_VERSION__/%{version}/g' fingwit
msgfmt --desktop --template=data/fingwit.desktop.in -d po -o fingwit.desktop

%install
install -Dpm0755 fingwit %{buildroot}%{_bindir}/fingwit
install -Dpm0644 -t %{buildroot}%{_datadir}/fingwit data/fingwit/fingwit.ui data/fingwit/fingwit.css
install -Dpm0644 data/org.x.fingwit.gschema.xml %{buildroot}%{_datadir}/glib-2.0/schemas/org.x.fingwit.gschema.xml
install -Dpm0644 fingwit.desktop %{buildroot}%{_datadir}/applications/fingwit.desktop
for icon in fingwit fingwit-symbolic; do
    install -Dpm0644 data/icons/hicolor/scalable/apps/${icon}.svg \
        %{buildroot}%{_datadir}/icons/hicolor/scalable/apps/${icon}.svg
done
for lang in $(grep -v '^#' po/LINGUAS); do
    install -d %{buildroot}%{_datadir}/locale/${lang}/LC_MESSAGES
    msgfmt po/${lang}.po -o %{buildroot}%{_datadir}/locale/${lang}/LC_MESSAGES/%{name}.mo
done
%find_lang %{name}

%check
desktop-file-validate %{buildroot}%{_datadir}/applications/fingwit.desktop
python3 -c "import ast; ast.parse(open('%{buildroot}%{_bindir}/fingwit').read())"
# Nothing of Debian's setup may be left
! grep -nE 'pam-auth-update|common-auth|common-licenses|pam_fingwit' %{buildroot}%{_bindir}/fingwit

%files -f %{name}.lang
%license LICENSE
%{_bindir}/fingwit
%{_datadir}/fingwit/
%{_datadir}/applications/fingwit.desktop
%{_datadir}/glib-2.0/schemas/org.x.fingwit.gschema.xml
%{_datadir}/icons/hicolor/scalable/apps/fingwit*.svg

%changelog
* Sun Dec 27 2026 IndomitusOS <hello@indomitusgroup.com> - 1.1.4-1.indomitusos
- First IndomitusOS build of 1.1.4
