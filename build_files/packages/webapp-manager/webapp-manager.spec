# Run websites as if they were apps (Linux Mint's Web Apps). Not packaged in Fedora 45, so IndomitusOS builds it from
# source, pinned to the exact git commit of the 1.4.10 release tag.
# Built with upstream's own Makefile (translations) and file layout.

%global commit 7af47ddf77f966a2118e8540e255c0788cfed270

Name:           webapp-manager
Version:        1.4.10
Release:        2.indomitusos%{?dist}
Summary:        Run websites as if they were apps (Linux Mint's Web Apps)
License:        GPL-3.0-or-later
URL:            https://github.com/linuxmint/webapp-manager
Source0:        %{url}/archive/%{commit}/%{name}-%{commit}.tar.gz
Patch0:         flatpak-windows.patch
BuildArch:      noarch

BuildRequires:  make
BuildRequires:  gettext
BuildRequires:  desktop-file-utils

Requires:       python3
Requires:       python3-gobject
Requires:       python3-cairo
Requires:       python3-beautifulsoup4
Requires:       python3-configobj
Requires:       python3-pillow
Requires:       python3-setproctitle
Requires:       python3-tldextract
Requires:       python3-xapp
Requires:       xapps
Requires:       xapp-symbolic-icons

%description
Web Apps turns websites into apps with their own launcher, window and
icon. Linux Mint's XApp.

%prep
%autosetup -n %{name}-%{commit} -p1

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
%license LICENSE

%changelog
* Sun Dec 27 2026 IndomitusOS <hello@indomitusgroup.com> - 1.4.10-2.indomitusos
- Give web apps of Flatpak browsers their own icon in the panel

* Mon Dec 21 2026 IndomitusOS <hello@indomitusgroup.com> - 1.4.10-1.indomitusos
- First IndomitusOS build of 1.4.10
