# Desktop Layout: other arrangements of the panels, a click away. Every file
# lives next to this spec.

Name:           indomitusos-layouts
Version:        1.0.0
Release:        1.indomitusos%{?dist}
Summary:        Choose how the panels of the Cinnamon desktop are arranged
License:        GPL-3.0-or-later
URL:            https://github.com/IndomitusGroup/IndomitusOS
Source0:        indomitusos-layouts
Source1:        layouts.py
Source2:        com.indomitusgroup.Layouts.desktop
Source3:        com.indomitusgroup.Layouts.svg
Source4:        test_layouts.py
BuildArch:      noarch

BuildRequires:  desktop-file-utils
BuildRequires:  python3

Requires:       python3
Requires:       python3-gobject
Requires:       python3-cairo
Requires:       gtk3
Requires:       hicolor-icon-theme
Requires:       cinnamon

%description
Changes the panels of the Cinnamon desktop to one of a few well-known
arrangements: a top bar with a dock at the bottom or at the side, a taskbar, or
two panels. Pinned apps and applets that were added come along, and the panels
somebody arranged before can be brought back.

%prep
# Nothing to unpack.

%build
python3 -c "import ast, sys; [ast.parse(open(f).read()) for f in sys.argv[1:]]" %{SOURCE0} %{SOURCE1}

%install
install -Dpm0755 %{SOURCE0} %{buildroot}%{_bindir}/indomitusos-layouts
install -Dpm0644 %{SOURCE1} %{buildroot}%{_datadir}/indomitusos-layouts/layouts.py
install -Dpm0644 %{SOURCE2} %{buildroot}%{_datadir}/applications/com.indomitusgroup.Layouts.desktop
install -Dpm0644 %{SOURCE3} %{buildroot}%{_datadir}/icons/hicolor/scalable/apps/com.indomitusgroup.Layouts.svg

%check
desktop-file-validate %{buildroot}%{_datadir}/applications/com.indomitusgroup.Layouts.desktop
PYTHONPATH=%{buildroot}%{_datadir}/indomitusos-layouts python3 -B %{SOURCE4}

%files
%{_bindir}/indomitusos-layouts
%{_datadir}/indomitusos-layouts/
%{_datadir}/applications/com.indomitusgroup.Layouts.desktop
%{_datadir}/icons/hicolor/scalable/apps/com.indomitusgroup.Layouts.svg

%changelog
* Tue Dec 29 2026 IndomitusOS <hello@indomitusgroup.com> - 1.0.0-1.indomitusos
- First version
