# Bibata Modern Classic: the cursor Linux Mint uses. Not packaged in Fedora 45.
# Installs upstream's prebuilt cursor files (they're generated from SVGs with
# a Python/Node toolchain upstream; the release tarball is that output).

Name:           bibata-cursor-theme
Version:        2.0.7
Release:        1.indomitusos%{?dist}
Summary:        Bibata Modern Classic cursor theme
License:        GPL-3.0-only
URL:            https://github.com/ful1e5/Bibata_Cursor
Source0:        %{url}/releases/download/v%{version}/Bibata-Modern-Classic.tar.xz
Source1:        https://raw.githubusercontent.com/ful1e5/Bibata_Cursor/v%{version}/LICENSE
BuildArch:      noarch

%description
Bibata Modern Classic, a material-style cursor theme with rounded edges,
black with a white outline.

%prep
%autosetup -c -n %{name}-%{version}
cp %{SOURCE1} LICENSE

%build
# Prebuilt.

%install
mkdir -p %{buildroot}%{_datadir}/icons
cp -a Bibata-Modern-Classic %{buildroot}%{_datadir}/icons/

%files
%license LICENSE
%{_datadir}/icons/Bibata-Modern-Classic/

%changelog
* Mon Dec 21 2026 IndomitusOS <hello@indomitusgroup.com> - 2.0.7-1.indomitusos
- First IndomitusOS build
