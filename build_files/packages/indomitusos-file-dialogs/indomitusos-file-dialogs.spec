# Keeps GTK 3's Save and Open dialogs from dropping a list of files over
# themselves when a folder is clicked. The source is next to this spec.

%global module indomitusos-file-dialogs

Name:           indomitusos-file-dialogs
Version:        1.0.0
Release:        1.indomitusos%{?dist}
Summary:        No surprise lists in Save and Open dialogs
License:        GPL-3.0-or-later
URL:            https://github.com/IndomitusGroup/IndomitusOS
Source0:        %{name}.c
Source1:        zz-%{name}.sh
Source2:        60-%{name}.conf

BuildRequires:  gcc
BuildRequires:  pkgconfig(gtk+-3.0)
BuildRequires:  pkgconfig(gmodule-2.0)

%description
A small module for GTK 3. In its Save and Open dialogs, the list that completes
file names opens only while typing, and not when another folder is clicked.

%prep
cp -p %{SOURCE0} .

%build
gcc %{optflags} -Wall -Wextra -shared -fPIC -o lib%{module}.so %{name}.c \
    $(pkg-config --cflags --libs gtk+-3.0 gmodule-2.0) %{build_ldflags}

%install
install -Dpm0755 lib%{module}.so %{buildroot}%{_libdir}/gtk-3.0/modules/lib%{module}.so
install -Dpm0644 %{SOURCE1} %{buildroot}%{_sysconfdir}/profile.d/zz-%{name}.sh
install -Dpm0644 %{SOURCE2} %{buildroot}%{_prefix}/lib/environment.d/60-%{name}.conf

%check
nm -D lib%{module}.so | grep -q ' T gtk_module_init$'

%files
%{_libdir}/gtk-3.0/modules/lib%{module}.so
%config(noreplace) %{_sysconfdir}/profile.d/zz-%{name}.sh
%{_prefix}/lib/environment.d/60-%{name}.conf

%changelog
* Sat Dec 26 2026 IndomitusOS <hello@indomitusgroup.com> - 1.0.0-1.indomitusos
- First version
