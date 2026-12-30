# Shows and changes the driver for Nvidia graphics cards. The edition with
# Nvidia's own driver is made by Containerfile.nvidia. Every file lives next to
# this spec.

Name:           indomitusos-graphics
Version:        0.1.1
Release:        1.indomitusos%{?dist}
Summary:        Choose the driver for an Nvidia graphics card
License:        GPL-3.0-or-later
URL:            https://github.com/IndomitusGroup/IndomitusOS
Source0:        indomitusos-graphics
Source1:        org.indomitusgroup.indomitusos.graphics.policy
Source2:        test_graphics.py
BuildArch:      noarch

BuildRequires:  python3

Requires:       python3
Requires:       bootc
Requires:       rpm-ostree
Requires:       polkit
Requires:       mokutil
Requires:       efibootmgr
Requires:       util-linux

%description
Goes to the IndomitusOS edition with Nvidia's own graphics driver and back, and
has the key that this driver is signed with approved for Secure Boot. Welcome
to IndomitusOS uses it, and it works in a terminal too.

%prep
# Nothing to unpack.

%build
python3 -c "import ast, sys; ast.parse(open(sys.argv[1]).read())" %{SOURCE0}

%install
install -Dpm0755 %{SOURCE0} %{buildroot}%{_bindir}/indomitusos-graphics
install -Dpm0644 %{SOURCE1} %{buildroot}%{_datadir}/polkit-1/actions/org.indomitusgroup.indomitusos.graphics.policy

%check
INDOMITUSOS_GRAPHICS=%{buildroot}%{_bindir}/indomitusos-graphics python3 -B %{SOURCE2}

%files
%{_bindir}/indomitusos-graphics
%{_datadir}/polkit-1/actions/org.indomitusgroup.indomitusos.graphics.policy

%changelog
* Tue Dec 29 2026 IndomitusOS <hello@indomitusgroup.com> - 0.1.1-1.indomitusos
- With the strict security level on a computer without Secure Boot, say before
  the download that the driver's key can't be approved, not after it

* Tue Dec 29 2026 IndomitusOS <hello@indomitusgroup.com> - 0.1.0-1.indomitusos
- First version
