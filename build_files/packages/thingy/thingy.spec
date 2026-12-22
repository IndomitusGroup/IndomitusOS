# Library of recent and favorite documents (Linux Mint's Thingy). Not packaged in Fedora 45, so IndomitusOS builds it from
# source, pinned to the exact git commit of the 1.2.10 release tag.
# Built with upstream's own Makefile (translations) and file layout.

%global commit 2aa3eff056092a8439dcca8824a30772d312a2b8

Name:           thingy
Version:        1.2.10
Release:        1.indomitusos%{?dist}
Summary:        Library of recent and favorite documents (Linux Mint's Thingy)
License:        GPL-3.0-or-later
URL:            https://github.com/linuxmint/thingy
Source0:        %{url}/archive/%{commit}/%{name}-%{commit}.tar.gz
BuildArch:      noarch

BuildRequires:  make
BuildRequires:  gettext
BuildRequires:  desktop-file-utils

Requires:       python3
Requires:       python3-gobject
Requires:       python3-setproctitle
Requires:       gnome-desktop3
Requires:       libgsf
Requires:       xapps
Requires:       xreader

%description
Thingy shows your recent and favorite documents as a library of
covers, for quick access. Linux Mint's XApp.

%prep
%autosetup -n %{name}-%{commit}

%build
%make_build

%install
cp -a usr %{buildroot}/
if [ -d etc ]; then cp -a etc %{buildroot}/; fi
# KDE 4 menu entries aren't used on Cinnamon.
rm -rf %{buildroot}%{_datadir}/applications/kde4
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
%license debian/copyright

%changelog
* Mon Dec 21 2026 IndomitusOS <hello@indomitusgroup.com> - 1.2.10-1.indomitusos
- First IndomitusOS build of 1.2.10
