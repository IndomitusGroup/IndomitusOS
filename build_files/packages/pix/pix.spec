# Pix, Linux Mint's photo organizer (an XApp based on gThumb).
# Not packaged in Fedora 45, so IndomitusOS builds it from Mint's source.
# (Fedora has an unrelated KDE program called pix, in maui-mauikit-pix.)
# The source is pinned to the exact git commit of the release tag.

%global commit e6ea14862a7cd5ea63d18036ea0264483156439b

Name:           pix
Version:        3.4.15
Release:        1.indomitusos%{?dist}
Summary:        Browse, organize and edit photos (Linux Mint XApp)
License:        GPL-2.0-or-later
URL:            https://github.com/linuxmint/pix
Source0:        %{url}/archive/%{commit}/%{name}-%{commit}.tar.gz

BuildRequires:  bison
BuildRequires:  desktop-file-utils
BuildRequires:  flex
BuildRequires:  gcc
BuildRequires:  gcc-c++
BuildRequires:  gettext
BuildRequires:  itstool
BuildRequires:  libjpeg-devel
BuildRequires:  libtiff-devel
BuildRequires:  meson
BuildRequires:  yelp-tools
BuildRequires:  pkgconfig(colord) >= 1.3
BuildRequires:  pkgconfig(exiv2) >= 0.21
BuildRequires:  pkgconfig(gio-unix-2.0)
BuildRequires:  pkgconfig(glib-2.0) >= 2.54.0
BuildRequires:  pkgconfig(gsettings-desktop-schemas)
BuildRequires:  pkgconfig(gstreamer-1.0)
BuildRequires:  pkgconfig(gstreamer-plugins-base-1.0)
BuildRequires:  pkgconfig(gstreamer-video-1.0)
BuildRequires:  pkgconfig(gtk+-3.0) >= 3.16
BuildRequires:  pkgconfig(lcms2) >= 2.6
BuildRequires:  pkgconfig(libheif) >= 1.11
BuildRequires:  pkgconfig(libjxl) >= 0.3.0
BuildRequires:  pkgconfig(libjxl_threads) >= 0.3.0
BuildRequires:  pkgconfig(libpng)
BuildRequires:  pkgconfig(libraw) >= 0.14
BuildRequires:  pkgconfig(librsvg-2.0) >= 2.34.0
BuildRequires:  pkgconfig(libwebp) >= 0.2.0
BuildRequires:  pkgconfig(x11)
BuildRequires:  pkgconfig(xapp) >= 2.5.0
BuildRequires:  pkgconfig(zlib)

Requires:       gsettings-desktop-schemas
Requires:       hicolor-icon-theme

Conflicts:      maui-mauikit-pix

%description
Pix browses, organizes and edits photos: albums, tags, slide shows, importing
from cameras, renaming and converting many at once, and quick edits such as
cropping, rotating and color changes. Part of Linux Mint's XApps.

%package devel
Summary:        Development files for writing Pix extensions
Requires:       %{name}%{?_isa} = %{version}-%{release}

%description devel
Headers and pkg-config file for building Pix extensions.

%prep
%autosetup -n %{name}-%{commit}

%build
# Left out: uploading to web services, which needs a version of libsoup that's
# no longer maintained, and writing discs.
%meson -Dwebservices=false -Dlibbrasero=false
%meson_build

%install
%meson_install
%find_lang %{name} --with-gnome

%check
desktop-file-validate %{buildroot}%{_datadir}/applications/pix.desktop
desktop-file-validate %{buildroot}%{_datadir}/applications/pix-import.desktop

%files -f %{name}.lang
%license COPYING
%doc AUTHORS README.md
%{_bindir}/pix
%{_libdir}/pix/
%{_datadir}/pix/
%{_datadir}/applications/pix.desktop
%{_datadir}/applications/pix-import.desktop
%{_datadir}/glib-2.0/schemas/org.x.pix.*
%{_datadir}/icons/hicolor/*/apps/pix.*
%{_mandir}/man1/pix.1*

%files devel
%{_includedir}/pix/
%{_libdir}/pkgconfig/pix.pc
%{_datadir}/aclocal/pix.m4

%changelog
* Thu Dec 24 2026 IndomitusOS <hello@indomitusgroup.com> - 3.4.15-1.indomitusos
- Package Pix 3.4.15 for IndomitusOS (not in Fedora 45)
