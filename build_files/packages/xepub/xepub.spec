# E-book reader for EPUB files (XApp). Not packaged in Fedora 45, so IndomitusOS builds it from
# source, pinned to the exact git commit of the 1.0.9 release tag.
# Built with upstream's own meson build.

%global commit f8f6ae39e07eb008f11546008e14816c5d05c17d

Name:           xepub
Version:        1.0.9
Release:        1.indomitusos%{?dist}
Summary:        E-book reader for EPUB files (XApp)
License:        GPL-3.0-only
URL:            https://github.com/xapp-project/xepub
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
Requires:       webkit2gtk4.1
Requires:       xapp-symbolic-icons

%description
Xepub reads EPUB e-books. An XApp from the Linux Mint team.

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
%license LICENSES/GPL-3.0.txt

%changelog
* Mon Dec 21 2026 IndomitusOS <hello@indomitusgroup.com> - 1.0.9-1.indomitusos
- First IndomitusOS build of 1.0.9
