# IndomitusOS update checks and notifications. By default updates are only
# announced; users can turn on automatic background downloads in Welcome to
# IndomitusOS. Every file lives next to this spec.

Name:           indomitusos-updates
Version:        1.6.1
Release:        1.indomitusos%{?dist}
Summary:        IndomitusOS update icon, notifications and optional automatic downloads
License:        GPL-3.0-or-later
URL:            https://github.com/IndomitusGroup/IndomitusOS
Source0:        indomitusos-update-check
Source1:        indomitusos-update-notifier
Source2:        indomitusos-set-auto-updates
Source3:        updates.conf
Source4:        indomitusos-update-check.service
Source5:        indomitusos-update-check.timer
Source6:        indomitusos-update-notifier.service
Source7:        indomitusos-update-notifier.timer
Source8:        org.indomitusgroup.indomitusos.policy
Source9:        indomitusos-update-icon
Source10:       indomitusos-update-icon.desktop
Source11:       indomitusos-updates-none-symbolic.svg
Source12:       indomitusos-updates-available-symbolic.svg
Source13:       indomitusos-updates-restart-symbolic.svg
Source14:       indomitusos-updates-urgent-symbolic.svg
Source15:       indomitusos-update-check-scheduled.service
Source16:       indomitusos-update-download.service
Source17:       indomitusos-update-refresh.service
Source18:       indomitusos-update-notifier.path
Source19:       50-indomitusos-updates.rules
Source20:       tmpfiles.conf
Source21:       test_updates.py
Source22:       changes.py
BuildArch:      noarch

BuildRequires:  desktop-file-utils
BuildRequires:  python3
BuildRequires:  systemd-rpm-macros

Requires:       bootc
Requires:       flatpak
Requires:       flatpak-libs >= 1.14
Requires:       gtk3
Requires:       hicolor-icon-theme
Requires:       libnotify
Requires:       polkit
Requires:       python3
Requires:       python3-gobject
Requires:       skopeo
Requires:       xapps

%description
Checks for IndomitusOS system updates and Flatpak app updates every few
hours, and shows them with an icon in the panel and notifications. With automatic downloads turned on,
it also downloads them; the system update is used at the next restart.

%prep
# Nothing to unpack.

%build
# Nothing to build.

%install
install -Dm0755 %{SOURCE0} %{buildroot}%{_libexecdir}/indomitusos-update-check
install -Dm0755 %{SOURCE1} %{buildroot}%{_libexecdir}/indomitusos-update-notifier
install -Dm0755 %{SOURCE2} %{buildroot}%{_libexecdir}/indomitusos-set-auto-updates
install -Dm0644 %{SOURCE3} %{buildroot}%{_sysconfdir}/indomitusos/updates.conf
install -Dm0644 %{SOURCE4} %{buildroot}%{_unitdir}/indomitusos-update-check.service
install -Dm0644 %{SOURCE5} %{buildroot}%{_unitdir}/indomitusos-update-check.timer
install -Dm0644 %{SOURCE6} %{buildroot}%{_userunitdir}/indomitusos-update-notifier.service
install -Dm0644 %{SOURCE7} %{buildroot}%{_userunitdir}/indomitusos-update-notifier.timer
install -Dm0644 %{SOURCE8} %{buildroot}%{_datadir}/polkit-1/actions/org.indomitusgroup.indomitusos.policy
install -Dm0755 %{SOURCE9} %{buildroot}%{_libexecdir}/indomitusos-update-icon
install -Dm0644 %{SOURCE10} %{buildroot}%{_sysconfdir}/xdg/autostart/indomitusos-update-icon.desktop
for icon in %{SOURCE11} %{SOURCE12} %{SOURCE13} %{SOURCE14}; do
    install -Dm0644 "${icon}" "%{buildroot}%{_datadir}/icons/hicolor/scalable/status/$(basename "${icon}")"
done
install -Dm0644 %{SOURCE15} %{buildroot}%{_unitdir}/indomitusos-update-check-scheduled.service
install -Dm0644 %{SOURCE16} %{buildroot}%{_unitdir}/indomitusos-update-download.service
install -Dm0644 %{SOURCE17} %{buildroot}%{_unitdir}/indomitusos-update-refresh.service
install -Dm0644 %{SOURCE18} %{buildroot}%{_userunitdir}/indomitusos-update-notifier.path
install -Dm0644 %{SOURCE19} %{buildroot}%{_datadir}/polkit-1/rules.d/50-indomitusos-updates.rules
install -Dm0644 %{SOURCE20} %{buildroot}%{_tmpfilesdir}/indomitusos-updates.conf
install -Dm0644 %{SOURCE22} %{buildroot}%{_datadir}/indomitusos-updates/changes.py

%check
desktop-file-validate %{buildroot}%{_sysconfdir}/xdg/autostart/indomitusos-update-icon.desktop
python3 -B %{SOURCE21}

%files
%{_libexecdir}/indomitusos-update-check
%{_libexecdir}/indomitusos-update-notifier
%{_libexecdir}/indomitusos-set-auto-updates
%dir %{_sysconfdir}/indomitusos
%config(noreplace) %{_sysconfdir}/indomitusos/updates.conf
%{_unitdir}/indomitusos-update-check.service
%{_unitdir}/indomitusos-update-check.timer
%{_userunitdir}/indomitusos-update-notifier.service
%{_userunitdir}/indomitusos-update-notifier.timer
%{_datadir}/polkit-1/actions/org.indomitusgroup.indomitusos.policy
%{_libexecdir}/indomitusos-update-icon
%config(noreplace) %{_sysconfdir}/xdg/autostart/indomitusos-update-icon.desktop
%{_datadir}/icons/hicolor/scalable/status/indomitusos-updates-*-symbolic.svg
%{_unitdir}/indomitusos-update-check-scheduled.service
%{_unitdir}/indomitusos-update-download.service
%{_unitdir}/indomitusos-update-refresh.service
%{_userunitdir}/indomitusos-update-notifier.path
%{_datadir}/polkit-1/rules.d/50-indomitusos-updates.rules
%{_tmpfilesdir}/indomitusos-updates.conf
%{_datadir}/indomitusos-updates/

%changelog
* Wed Dec 30 2026 IndomitusOS <hello@indomitusgroup.com> - 1.6.1-1.indomitusos
- The update icon in the panel is larger, with more of its color, so orange and
  red are easier to tell apart

* Wed Dec 30 2026 IndomitusOS <hello@indomitusgroup.com> - 1.6.0-1.indomitusos
- Finds out what's new in a system update before it's downloaded, for Armory to
  show, and remembers it after the restart

* Wed Dec 30 2026 IndomitusOS <hello@indomitusgroup.com> - 1.5.1-1.indomitusos
- Notifications about a system update open Armory's Updates page instead of Welcome

* Tue Dec 29 2026 IndomitusOS <hello@indomitusgroup.com> - 1.5.0-1.indomitusos
- The icon says which updates there are: the system's, with the day it was
  built, and the apps by name
- App updates are counted the way Armory counts them, so the two can't disagree,
  and are looked for again right after something was updated
- "Show updates" in the icon's menu opens Armory's Updates page

* Mon Dec 28 2026 IndomitusOS <hello@indomitusgroup.com> - 1.4.0-1.indomitusos
- An urgent fix is only promised for a restart if what's downloaded is known to
  have it
- If the newest version's fixes can't be read, that's tried again within the hour
- If bootc doesn't answer, the running version isn't offered as an update
- The icon says when app updates or app boxes couldn't be looked at

* Sat Dec 26 2026 IndomitusOS <hello@indomitusgroup.com> - 1.3.0-1.indomitusos
- An urgent update stays announced until it's really downloaded, also offline
  and after a restart; a download that fails says so
- Counts updates of what Flatpak apps run on, and says when it couldn't look
- Looking at what was installed never waits for a server
- Tells when a system that was changed with rpm-ostree can't be updated, instead
  of treating that like being offline

* Fri Dec 25 2026 IndomitusOS <hello@indomitusgroup.com> - 1.2.0-1.indomitusos
- An icon in the panel shows whether there are updates, whether a restart is
  needed, and whether that's urgent
- With the icon there, only urgent updates and ones that waited a week are
  announced
- Notify right after a check instead of up to an hour later
- A laptop that slept through a check does it after waking up; after a check
  that didn't work, try again in an hour
- Checking doesn't need a password, nor does downloading for administrators
- Notice updates that were installed or downloaded by hand
- Offline, keep showing the update that was found before

* Fri Dec 25 2026 IndomitusOS <hello@indomitusgroup.com> - 1.1.3-1.indomitusos
- App updates open in Armory

* Fri Dec 25 2026 IndomitusOS <hello@indomitusgroup.com> - 1.1.2-1.indomitusos
- Read bootc's output from files: SELinux doesn't let a background service pass
  its open files to systemd, so 1.1.1 couldn't check for updates

* Fri Dec 25 2026 IndomitusOS <hello@indomitusgroup.com> - 1.1.1-1.indomitusos
- Run bootc as its own service, so it has the SELinux permission it needs

* Fri Dec 25 2026 IndomitusOS <hello@indomitusgroup.com> - 1.1.0-1.indomitusos
- Updates that fix something urgent are announced right away, with the reason;
  others at most once a week
- Notification buttons open their app reliably

* Mon Dec 21 2026 IndomitusOS <hello@indomitusgroup.com> - 1.0.0-1.indomitusos
- First version
