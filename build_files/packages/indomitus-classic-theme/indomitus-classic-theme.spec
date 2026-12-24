# Indomitus Classic: an optional 1990s-style look for Cinnamon and GTK 3 apps.
# The artwork is drawn by src/make_assets.py. To change the theme, edit the
# files in src/ and rebuild with the commands at the top of each script.

Name:           indomitus-classic-theme
Version:        1.0.0
Release:        1.indomitusos%{?dist}
Summary:        Optional 1990s-style look for IndomitusOS
# The Cinnamon part builds on Cinnamon's own theme (GPL-2.0-or-later).
License:        GPL-3.0-or-later
URL:            https://github.com/IndomitusGroup/IndomitusOS
BuildArch:      noarch

BuildRequires:  desktop-file-utils
BuildRequires:  python3
BuildRequires:  systemd-rpm-macros

Requires:       python3-gobject-base

%description
A bit of 1990s nostalgia: pinstriped title bars, bevelled grey buttons and
lavender scroll bars, for Cinnamon and GTK 3 apps, Flatpaks included. Turn it
on in Welcome to IndomitusOS, or with "indomitus-classic on".

%prep
# Nothing to unpack: the files are next to this spec.

%build
python3 -m py_compile %{_sourcedir}/indomitus-classic

%install
install -d %{buildroot}%{_datadir}/themes
cp -a %{_sourcedir}/Indomitus-Classic %{buildroot}%{_datadir}/themes/
install -Dm0755 %{_sourcedir}/indomitus-classic %{buildroot}%{_bindir}/indomitus-classic
install -Dm0644 %{_sourcedir}/indomitus-classic-tidy.desktop \
    %{buildroot}%{_sysconfdir}/xdg/autostart/indomitus-classic-tidy.desktop
# Flatpak apps can't see the system's themes. Flatpak offers them any theme
# in this folder, so point it at this one; it's updated with the image.
install -d %{buildroot}%{_tmpfilesdir}
echo 'L+ /var/lib/flatpak/extension/org.gtk.Gtk3theme.Indomitus-Classic/x86_64/3.22 - - - - /usr/share/themes/Indomitus-Classic/gtk-3.0' \
    > %{buildroot}%{_tmpfilesdir}/indomitus-classic-theme.conf

%check
desktop-file-validate %{buildroot}%{_sysconfdir}/xdg/autostart/indomitus-classic-tidy.desktop
test -f %{buildroot}%{_datadir}/themes/Indomitus-Classic/gtk-3.0/gtk.css
test -f %{buildroot}%{_datadir}/themes/Indomitus-Classic/cinnamon/cinnamon.css

%files
%{_datadir}/themes/Indomitus-Classic/
%{_bindir}/indomitus-classic
%{_sysconfdir}/xdg/autostart/indomitus-classic-tidy.desktop
%{_tmpfilesdir}/indomitus-classic-theme.conf

%changelog
* Wed Dec 23 2026 IndomitusOS <hello@indomitusgroup.com> - 1.0.0-1.indomitusos
- First version
