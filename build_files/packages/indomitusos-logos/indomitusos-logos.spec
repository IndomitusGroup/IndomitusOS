# Stands in for Fedora's logo package (fedora-logos), which programs require
# as "system-logos": the boot and shutdown screen, the login screen and others
# take the system's logo from there. Fedora's logos are a trademark that a
# system other than Fedora may not use. Some file names here say "fedora"
# because programs look for them by those names; the pictures are ours.
# The pictures are made by branding/system-logos.py.

Name:           indomitusos-logos
Version:        1.0.0
Release:        1.indomitusos%{?dist}
Summary:        IndomitusOS logos (in place of Fedora's)
License:        LicenseRef-IndomitusOS-Artwork
URL:            https://github.com/IndomitusGroup/IndomitusOS
Source0:        watermark.png
Source1:        logo-white.png
Source2:        logo.png
BuildArch:      noarch

Requires:       hicolor-icon-theme
Provides:       system-logos = 99:%{version}-%{release}
Provides:       redhat-logos = 99:%{version}-%{release}
Provides:       gnome-logos = 99:%{version}-%{release}
Provides:       fedora-logos = 99:%{version}-%{release}
Obsoletes:      fedora-logos < 99:%{version}-%{release}
Obsoletes:      generic-logos < 99:%{version}-%{release}

%description
The IndomitusOS logo for the boot and shutdown screen, and for programs that
show the logo of the system they run on.

%prep
# Nothing to unpack.

%build
# Nothing to build.

%install
# The boot and shutdown screen (Plymouth's bgrt and spinner themes)
install -Dpm0644 %{SOURCE0} %{buildroot}%{_datadir}/plymouth/themes/spinner/watermark.png
install -Dpm0644 %{SOURCE1} %{buildroot}%{_datadir}/pixmaps/system-logo-white.png
install -Dpm0644 %{SOURCE1} %{buildroot}%{_datadir}/pixmaps/fedora-gdm-logo.png
install -Dpm0644 %{SOURCE2} %{buildroot}%{_datadir}/pixmaps/fedora-logo.png
install -Dpm0644 %{SOURCE2} %{buildroot}%{_datadir}/pixmaps/fedora-logo-small.png
for size in 16 22 24 32 36 48 96 256; do
    icons=%{buildroot}%{_datadir}/icons/hicolor/${size}x${size}
    install -Dpm0644 %{_sourcedir}/icons/${size}.png ${icons}/apps/indomitusos-logo.png
    install -Dpm0644 %{_sourcedir}/icons/${size}.png ${icons}/apps/fedora-logo-icon.png
    install -Dpm0644 %{_sourcedir}/icons/${size}.png ${icons}/places/start-here.png
done

%files
%dir %{_datadir}/plymouth
%dir %{_datadir}/plymouth/themes
%dir %{_datadir}/plymouth/themes/spinner
%{_datadir}/plymouth/themes/spinner/watermark.png
%{_datadir}/pixmaps/system-logo-white.png
%{_datadir}/pixmaps/fedora-gdm-logo.png
%{_datadir}/pixmaps/fedora-logo.png
%{_datadir}/pixmaps/fedora-logo-small.png
%{_datadir}/icons/hicolor/*/apps/indomitusos-logo.png
%{_datadir}/icons/hicolor/*/apps/fedora-logo-icon.png
%{_datadir}/icons/hicolor/*/places/start-here.png

%changelog
* Fri Dec 25 2026 IndomitusOS <hello@indomitusgroup.com> - 1.0.0-1.indomitusos
- First version
