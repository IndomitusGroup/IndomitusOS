# Sticky notes for the desktop (Linux Mint's Notes). Not packaged in Fedora 45, so IndomitusOS builds it from
# source, pinned to the exact git commit of the 1.36 release tag.
# Built with upstream's own meson build.

%global commit 92f1e788a4e1d7b028a2beb8c53f5601f2945c76

Name:           sticky
Version:        1.36
Release:        1.indomitusos%{?dist}
Summary:        Sticky notes for the desktop (Linux Mint's Notes)
License:        GPL-2.0-only
URL:            https://github.com/linuxmint/sticky
Source0:        %{url}/archive/%{commit}/%{name}-%{commit}.tar.gz
BuildArch:      noarch

BuildRequires:  meson
BuildRequires:  gettext
BuildRequires:  python3
BuildRequires:  desktop-file-utils
BuildRequires:  /usr/bin/glib-compile-schemas

Requires:       python3
Requires:       python3-gobject
Requires:       python3-xapp
Requires:       gtk3
Requires:       gspell
Requires:       xapps

%description
Sticky puts notes on your desktop, with formatting, spell checking,
colors, groups and backups. Linux Mint's XApp.

%prep
%autosetup -n %{name}-%{commit}

%build
%meson
%meson_build

%install
%meson_install
%find_lang %{name}
# Everything the build installed, apart from translations (listed by
# find_lang) and folders other packages own.
(
  cd %{buildroot}
  # Python packages are listed as whole folders: rpm adds compiled files to
  # them after this step.
  find ./usr/lib/python3*/site-packages -mindepth 1 -maxdepth 1 2>/dev/null | sed 's|^\.||' || :
  find . \( -type f -o -type l \) ! -path './usr/share/locale/*' ! -path './usr/lib/python3*/site-packages/*' | sed 's|^\.||; s|^\(/etc/.*\)|%config(noreplace) \1|'
  find . -mindepth 2 -type d -name '*%{name}*' ! -path './usr/share/locale/*' ! -path './usr/lib/python3*/site-packages/*' | sed 's|^\.|%dir |'
) > %{name}.files

%check
for f in %{buildroot}%{_datadir}/applications/*.desktop; do desktop-file-validate "$f"; done

%files -f %{name}.lang -f %{name}.files
%license COPYING

%changelog
* Mon Dec 21 2026 IndomitusOS <hello@indomitusgroup.com> - 1.36-1.indomitusos
- First IndomitusOS build of 1.36
