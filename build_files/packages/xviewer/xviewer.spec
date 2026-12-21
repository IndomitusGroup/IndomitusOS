# Xviewer, Linux Mint's image viewer (an XApp based on Eye of GNOME).
# Not packaged in Fedora 45, so IndomitusOS builds it from Mint's source.
# The source is pinned to the exact git commit of the release tag.

%global commit 00afecd91274621d46998cca519454375a4e15ff

Name:           xviewer
Version:        3.4.21
Release:        1.indomitusos%{?dist}
Summary:        Simple and fast image viewer (Linux Mint XApp)
License:        GPL-2.0-or-later
URL:            https://github.com/linuxmint/xviewer
Source0:        %{url}/archive/%{commit}/%{name}-%{commit}.tar.gz

BuildRequires:  gcc
BuildRequires:  meson
BuildRequires:  gettext
BuildRequires:  itstool
BuildRequires:  yelp-tools
BuildRequires:  desktop-file-utils
BuildRequires:  pkgconfig(gio-unix-2.0) >= 2.38.0
BuildRequires:  pkgconfig(glib-2.0) >= 2.38.0
BuildRequires:  pkgconfig(gtk+-3.0)
BuildRequires:  pkgconfig(libpeas-1.0) >= 0.7.4
BuildRequires:  pkgconfig(libpeas-gtk-1.0) >= 0.7.4
BuildRequires:  pkgconfig(gobject-introspection-1.0)
BuildRequires:  pkgconfig(gdk-pixbuf-2.0) >= 2.19.1
BuildRequires:  pkgconfig(x11)
BuildRequires:  pkgconfig(zlib)
BuildRequires:  pkgconfig(cinnamon-desktop) >= 3.2.0
BuildRequires:  pkgconfig(xapp) >= 2.5.0
BuildRequires:  pkgconfig(exempi-2.0) >= 1.99.5
BuildRequires:  pkgconfig(libexif) >= 0.6.14
BuildRequires:  pkgconfig(libjpeg)
BuildRequires:  pkgconfig(lcms2)
BuildRequires:  pkgconfig(librsvg-2.0) >= 2.36.2

%description
Xviewer is a simple and fast image viewer for the Cinnamon desktop, part of
Linux Mint's XApps. It supports zooming, slideshows, image rotation and
EXIF information, and can be extended with plugins.

%package devel
Summary:        Development files for writing Xviewer plugins
Requires:       %{name}%{?_isa} = %{version}-%{release}

%description devel
Headers, pkg-config file and GObject introspection data for building
Xviewer plugins.

%prep
%autosetup -n %{name}-%{commit}

%build
%meson -Ddocs=false
%meson_build

%install
%meson_install
install -Dpm0644 debian/xviewer.1 %{buildroot}%{_mandir}/man1/xviewer.1
%find_lang %{name} --with-gnome

%check
desktop-file-validate %{buildroot}%{_datadir}/applications/xviewer.desktop

%files -f %{name}.lang
%license COPYING
%doc AUTHORS README.md
%{_bindir}/xviewer
%{_libdir}/xviewer/libxviewer.so
%{_libdir}/xviewer/girepository-1.0/
%{_datadir}/xviewer/icons/
%{_datadir}/xviewer/pixmaps/
%{_datadir}/applications/xviewer.desktop
%{_datadir}/glib-2.0/schemas/org.x.viewer.enums.xml
%{_datadir}/glib-2.0/schemas/org.x.viewer.gschema.xml
%{_datadir}/icons/hicolor/*/apps/xviewer.*
%{_datadir}/metainfo/xviewer.appdata.xml
%{_mandir}/man1/xviewer.1*
%dir %{_libdir}/xviewer
%dir %{_datadir}/xviewer

%files devel
%{_includedir}/xviewer/
%{_libdir}/pkgconfig/xviewer.pc
%{_datadir}/xviewer/gir-1.0/

%changelog
* Sun Dec 20 2026 IndomitusOS - 3.4.21-1.indomitusos
- Package Xviewer 3.4.21 for IndomitusOS (not in Fedora 45)
