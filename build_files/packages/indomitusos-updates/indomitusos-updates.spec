# IndomitusOS update checks and notifications. By default updates are only
# announced; users can turn on automatic background downloads in Welcome to
# IndomitusOS. Every file lives next to this spec.

Name:           indomitusos-updates
Version:        1.1.3
Release:        1.indomitusos%{?dist}
Summary:        IndomitusOS update notifications and optional automatic downloads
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
BuildArch:      noarch

BuildRequires:  python3
BuildRequires:  systemd-rpm-macros

Requires:       bootc
Requires:       flatpak
Requires:       libnotify
Requires:       polkit
Requires:       python3
Requires:       skopeo

%description
Checks for IndomitusOS system updates and Flatpak app updates every few
hours and shows a desktop notification. With automatic downloads turned on,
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

%check
python3 -m py_compile %{SOURCE0} %{SOURCE1}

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

%changelog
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
