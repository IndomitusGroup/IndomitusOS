# IndomitusOS standard hardening, plus the "indomitusos-security" command for
# the opt-in strict level. Every file lives next to this spec.

Name:           indomitusos-hardening
Version:        1.2.0
Release:        1.indomitusos%{?dist}
Summary:        IndomitusOS security and privacy settings
License:        GPL-3.0-or-later
URL:            https://github.com/IndomitusGroup/IndomitusOS
Source0:        60-indomitusos-hardening.sysctl.conf
Source1:        10-indomitusos-hardening.kargs.toml
Source2:        11-indomitusos-hardening-x86.kargs.toml
Source3:        60-indomitusos-hardening.modprobe.conf
Source4:        60-indomitusos-privacy.nm.conf
Source5:        60-indomitusos-dns.resolved.conf
Source6:        60-indomitusos.coredump.conf
Source7:        chrony.conf
Source8:        firefox-policies.json
Source9:        indomitusos-security
Source10:       strict-kernel-options
Source11:       test_security.py
BuildArch:      noarch

BuildRequires:  python3

Requires:       hardened_malloc
Requires:       usbguard
Requires:       chrony
Requires:       systemd-resolved
Requires:       rpm-ostree

%description
Kernel settings and boot options, blocked rarely used kernel modules,
network privacy defaults, encrypted DNS (Quad9, DNS-over-TLS when the
network allows it), authenticated time (NTS), Firefox privacy policies and
no crash dumps. "indomitusos-security" turns the opt-in strict level on
and off.

%prep
# Nothing to unpack.

%build
# Check the files that would fail quietly if they were malformed.
python3 -c "import json, sys; json.load(open(sys.argv[1]))" %{SOURCE8}
python3 -c "import sys, tomllib; [tomllib.load(open(f, 'rb')) for f in sys.argv[1:]]" %{SOURCE1} %{SOURCE2}

%install
install -Dm0644 %{SOURCE0} %{buildroot}%{_prefix}/lib/sysctl.d/60-indomitusos-hardening.conf
install -Dm0644 %{SOURCE1} %{buildroot}%{_prefix}/lib/bootc/kargs.d/10-indomitusos-hardening.toml
install -Dm0644 %{SOURCE2} %{buildroot}%{_prefix}/lib/bootc/kargs.d/11-indomitusos-hardening-x86.toml
install -Dm0644 %{SOURCE3} %{buildroot}%{_prefix}/lib/modprobe.d/60-indomitusos-hardening.conf
install -Dm0644 %{SOURCE4} %{buildroot}%{_prefix}/lib/NetworkManager/conf.d/60-indomitusos-privacy.conf
install -Dm0644 %{SOURCE5} %{buildroot}%{_prefix}/lib/systemd/resolved.conf.d/60-indomitusos-dns.conf
install -Dm0644 %{SOURCE6} %{buildroot}%{_prefix}/lib/systemd/coredump.conf.d/60-indomitusos.conf
# Copied into /etc by the image build (chrony and Firefox read them there).
install -Dm0644 %{SOURCE7} %{buildroot}%{_datadir}/indomitusos/chrony.conf
install -Dm0644 %{SOURCE8} %{buildroot}%{_datadir}/indomitusos/firefox-policies.json
install -Dm0755 %{SOURCE9} %{buildroot}%{_bindir}/indomitusos-security

install -Dm0644 %{SOURCE10} %{buildroot}%{_datadir}/indomitusos/strict-kernel-options

%check
bash -n %{SOURCE9}
INDOMITUSOS_SECURITY_SOURCE=%{_sourcedir} python3 -B %{SOURCE11}

%files
%{_datadir}/indomitusos/strict-kernel-options
%{_prefix}/lib/sysctl.d/60-indomitusos-hardening.conf
%dir %{_prefix}/lib/bootc
%dir %{_prefix}/lib/bootc/kargs.d
%{_prefix}/lib/bootc/kargs.d/10-indomitusos-hardening.toml
%{_prefix}/lib/bootc/kargs.d/11-indomitusos-hardening-x86.toml
%{_prefix}/lib/modprobe.d/60-indomitusos-hardening.conf
%{_prefix}/lib/NetworkManager/conf.d/60-indomitusos-privacy.conf
%{_prefix}/lib/systemd/resolved.conf.d/60-indomitusos-dns.conf
%{_prefix}/lib/systemd/coredump.conf.d/60-indomitusos.conf
%{_datadir}/indomitusos/chrony.conf
%{_datadir}/indomitusos/firefox-policies.json
%{_bindir}/indomitusos-security

%changelog
* Mon Dec 28 2026 IndomitusOS <hello@indomitusgroup.com> - 1.2.0-1.indomitusos
- Turning strict off when it's off already changes nothing. Before, that could
  turn off an administrator's own USBGuard and take away their kernel options
- What was there before is noted completely before the first change and kept
  until the last one is undone, also if the computer goes off in between
- Settings go back right away where the kernel allows it, and it says which
  ones need a restart

* Sat Dec 26 2026 IndomitusOS <hello@indomitusgroup.com> - 1.1.0-1.indomitusos
- Turning strict off puts back what was there before, and an administrator's own
  USBGuard rules are never replaced
- If turning strict on fails halfway, it's undone

* Thu Dec 24 2026 IndomitusOS <hello@indomitusgroup.com> - 1.0.1-1.indomitusos
- The hardened allocator needs --test to turn on, because LightDM doesn't
  start with it

* Mon Dec 21 2026 IndomitusOS <hello@indomitusgroup.com> - 1.0.0-1.indomitusos
- First version
