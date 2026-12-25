# Clockenstein: Linux Mint's new Calendar app (and its Alarms app), an XApp.
# Not packaged in Fedora 45, so IndomitusOS builds it from Mint's source.
# The source is pinned to the exact git commit of the release tag.
#
# It needs python3-caldav, which Fedora doesn't package either; that one and
# its two missing dependencies are built from the specs next to this one.

%global commit 2fe49cd9644c5a6a645abea943b3b1ecb01c8a94

Name:           clockenstein
Version:        2.0.9
Release:        1.indomitusos%{?dist}
Summary:        Calendar and alarms apps from Linux Mint (XApp)
License:        GPL-3.0-only
URL:            https://github.com/xapp-project/clockenstein
Source0:        %{url}/archive/%{commit}/%{name}-%{commit}.tar.gz
BuildArch:      noarch

BuildRequires:  meson >= 0.59.0
BuildRequires:  gettext
BuildRequires:  python3-devel
BuildRequires:  /usr/bin/glib-compile-schemas
BuildRequires:  /usr/bin/gtk-update-icon-cache
BuildRequires:  desktop-file-utils
BuildRequires:  appstream

Requires:       python3
Requires:       python3-gobject
Requires:       python3-cairo
Requires:       python3-xapp >= 3.0.0
Requires:       python3-babel
Requires:       python3-caldav
Requires:       python3-icalendar
Requires:       python3-google-api-client
Requires:       python3-google-auth-httplib2
Requires:       python3-google-auth-oauthlib
Requires:       python3-httplib2
Requires:       python3-pycurl
Requires:       python3-requests
Requires:       python3-rich
Requires:       python3-setproctitle
Requires:       glib2
Requires:       gtk3
Requires:       pango
Requires:       gsound
Requires:       libsecret
Requires:       dbus
Requires:       tzdata
Requires:       xapp-symbolic-icons
Requires:       hicolor-icon-theme
# CalDAV passwords go in the desktop's keyring, through libsecret. Cinnamon
# brings in the keyring itself (oo7); asking for another here breaks it.

%description
Clockenstein is Linux Mint's calendar, made for the Cinnamon desktop and
other GTK desktops. Calendar manages local calendars, Google Calendars and
CalDAV calendars (Nextcloud and others). Alarms sets one-off and repeating
alarms. A small background service syncs calendars and shows reminders and
alarms even when the apps are closed.

%prep
%autosetup -n %{name}-%{commit}

%build
%meson
%meson_build

%install
%meson_install
%py_byte_compile %{python3} %{buildroot}%{_datadir}/%{name}
%find_lang %{name}

%check
desktop-file-validate %{buildroot}%{_datadir}/applications/org.x.clockenstein.Calendar.desktop
desktop-file-validate %{buildroot}%{_datadir}/applications/org.x.clockenstein.Clocks.desktop
desktop-file-validate %{buildroot}%{_sysconfdir}/xdg/autostart/clockenstein-daemon.desktop
desktop-file-validate %{buildroot}%{_sysconfdir}/xdg/autostart/clockenstein-notification-agent.desktop
appstreamcli validate --no-net %{buildroot}%{_metainfodir}/*.metainfo.xml

%files -f %{name}.lang
%license LICENSES/GPL-3.0.txt
%doc README.md
%{_bindir}/clockenstein-calendar
%{_bindir}/clockenstein-clocks
%{_bindir}/clockenstein-daemon
%{_bindir}/clockenstein-notification-agent
%{_bindir}/clockenstein-cli
%{_datadir}/%{name}/
%{python3_sitelib}/%{name}/
%{_datadir}/applications/org.x.clockenstein.Calendar.desktop
%{_datadir}/applications/org.x.clockenstein.Clocks.desktop
%{_metainfodir}/org.x.clockenstein.Calendar.metainfo.xml
%{_metainfodir}/org.x.clockenstein.Clocks.metainfo.xml
%{_datadir}/icons/hicolor/scalable/apps/clockenstein-calendar.svg
%{_datadir}/icons/hicolor/scalable/apps/clockenstein-clocks.svg
%{_datadir}/glib-2.0/schemas/org.x.clockenstein.gschema.xml
%{_datadir}/dbus-1/services/org.x.clockenstein.Calendar.Service.service
%{_userunitdir}/clockenstein-daemon.service
%{_userunitdir}/clockenstein-notification-agent.service
%config(noreplace) %{_sysconfdir}/xdg/autostart/clockenstein-daemon.desktop
%config(noreplace) %{_sysconfdir}/xdg/autostart/clockenstein-notification-agent.desktop

%changelog
* Mon Dec 21 2026 IndomitusOS <hello@indomitusgroup.com> - 2.0.9-1.indomitusos
- First IndomitusOS build of Clockenstein 2.0.9
