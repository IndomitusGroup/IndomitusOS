# Stands in for Fedora's wallpaper packages. Cinnamon, slick-greeter and
# lightdm-settings require them by name (desktop-backgrounds-gnome,
# -compat, -basic and system-backgrounds-gnome); this package provides
# those names, so Fedora's wallpapers can stay out of the image. The
# wallpapers themselves are in system_files/usr/share/backgrounds/indomitusos/.

Name:           indomitusos-backgrounds
Version:        1.0.0
Release:        1.indomitusos%{?dist}
Summary:        IndomitusOS wallpapers (in place of Fedora's)
License:        LicenseRef-IndomitusOS-Artwork
URL:            https://github.com/IndomitusGroup/IndomitusOS
BuildArch:      noarch

Provides:       desktop-backgrounds-gnome = 99:%{version}-%{release}
Provides:       desktop-backgrounds-compat = 99:%{version}-%{release}
Provides:       desktop-backgrounds-basic = 99:%{version}-%{release}
Provides:       system-backgrounds-gnome = %{version}-%{release}
Provides:       system-backgrounds = %{version}-%{release}

%description
Makes IndomitusOS's own wallpapers the system's wallpapers, in place of
Fedora's. Programs that look for the generic default wallpaper get
IndomitusOS 1.

%prep
# Nothing to unpack.

%build
# Nothing to build.

%install
mkdir -p %{buildroot}%{_datadir}/backgrounds
# The generic default wallpaper, which some programs open by this name.
ln -s indomitusos/IndomitusOS_1.jpg %{buildroot}%{_datadir}/backgrounds/default.png
ln -s indomitusos/IndomitusOS_1.jpg %{buildroot}%{_datadir}/backgrounds/default-dark.png

%files
%{_datadir}/backgrounds/default.png
%{_datadir}/backgrounds/default-dark.png

%changelog
* Mon Dec 21 2026 IndomitusOS <hello@indomitusgroup.com> - 1.0.0-1.indomitusos
- First version
