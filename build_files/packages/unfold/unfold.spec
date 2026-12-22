# Archive manager (XApp). Not packaged in Fedora 45, so IndomitusOS builds it from
# source, pinned to the exact git commit of the 1.0.8 release tag.
# Built with upstream's own meson build.

%global commit 14bb906685f6060b118de869f523182cabe1aab3

Name:           unfold
Version:        1.0.8
Release:        1.indomitusos%{?dist}
Summary:        Archive manager (XApp)
License:        GPL-3.0-or-later
URL:            https://github.com/xapp-project/unfold
Source0:        %{url}/archive/%{commit}/%{name}-%{commit}.tar.gz
BuildArch:      noarch

BuildRequires:  meson
BuildRequires:  gettext
BuildRequires:  python3
BuildRequires:  desktop-file-utils
BuildRequires:  /usr/bin/glib-compile-schemas

Requires:       python3
Requires:       python3-gobject
Requires:       python3-setproctitle
Requires:       python3-xapp
Requires:       gtk3
Requires:       7zip >= 25.01
Requires:       xapp-symbolic-icons

%description
Unfold opens, extracts and creates archives (zip, 7z, tar and more),
using 7-Zip. An XApp from the Linux Mint team.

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
%license LICENSES/GPL-3.0-or-later.txt

%changelog
* Mon Dec 21 2026 IndomitusOS <hello@indomitusgroup.com> - 1.0.8-1.indomitusos
- First IndomitusOS build of 1.0.8
