# System monitor (XApp). Not packaged in Fedora 45, so IndomitusOS builds it from
# source, pinned to the exact git commit of the 1.0.11 release tag.
# Built with upstream's own meson build.

%global commit bc167cbee787a6999424d2fd78685d7b9e603c4c

Name:           superlight
Version:        1.0.11
Release:        2.indomitusos%{?dist}
Summary:        System monitor (XApp)
License:        GPL-3.0-or-later
URL:            https://github.com/xapp-project/superlight
Source0:        %{url}/archive/%{commit}/%{name}-%{commit}.tar.gz
BuildArch:      noarch

BuildRequires:  meson
BuildRequires:  gettext
BuildRequires:  python3
BuildRequires:  desktop-file-utils
BuildRequires:  /usr/bin/glib-compile-schemas

Requires:       python3
Requires:       python3-gobject
Requires:       python3-cairo
Requires:       python3-setproctitle
Requires:       python3-xapp
Requires:       gtk3
Requires:       upower
Requires:       upower-libs
Requires:       xapp-symbolic-icons

%description
Superlight shows what your computer is doing: processor, memory,
disks, network, battery and running apps. An XApp from the Linux Mint team.

%prep
%autosetup -n %{name}-%{commit}

%build
%meson
%meson_build

%install
%meson_install
# Easier to find: "battery" and "power" in the menu, and the battery's page when
# its icon is clicked with the right button. (A computer without one shows the
# usual page.) After the build, so that the translations still fit.
DESKTOP=%{buildroot}%{_datadir}/applications/org.x.superlight.desktop
sed -i -e '/^Keywords=/s/;*$/;battery;power;energy;charge;/' -e '/^Actions=/s/;*$/;battery;/' "${DESKTOP}"
printf '\n[Desktop Action battery]\nName=Battery\nExec=superlight --page=battery\n' >> "${DESKTOP}"
grep -q '^Keywords=.*;battery;' "${DESKTOP}"
grep -q '^Actions=.*;battery;$' "${DESKTOP}"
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
* Mon Dec 28 2026 IndomitusOS <hello@indomitusgroup.com> - 1.0.11-2.indomitusos
- Searching the menu for "battery" finds it, and its icon has a Battery entry

* Mon Dec 21 2026 IndomitusOS <hello@indomitusgroup.com> - 1.0.11-1.indomitusos
- First IndomitusOS build of 1.0.11
