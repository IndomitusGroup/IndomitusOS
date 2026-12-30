# Tidies GTK 3's Save and Open dialogs. The source is next to this spec.

%global module indomitusos-file-dialogs

Name:           indomitusos-file-dialogs
Version:        1.3.0
Release:        1.indomitusos%{?dist}
Summary:        Tidier Save and Open dialogs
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
file names opens only while typing, and not when another folder is clicked. In
Save dialogs, it's only for typing a path. The
home folder goes by one name, so files aren't listed twice under Recent, and
Nemo doesn't spell out its real path when another program opens a folder. Save
and Cancel are at the bottom, as in Linux Mint, and not in the title bar.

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
* Tue Dec 29 2026 IndomitusOS <hello@indomitusgroup.com> - 1.3.0-1.indomitusos
- Put the buttons of dialogs at the bottom on Wayland too, as on X11
- Find the name field in dialogs that have it in the title bar, where the list
  of files still opened
- Nemo: show the home folder as such when another program opens a folder in it,
  such as a browser's "Show in folder"

* Tue Dec 29 2026 IndomitusOS <hello@indomitusgroup.com> - 1.2.0-1.indomitusos
- Show the home folder as such when an app opens the dialog at its real path,
  /var/home, instead of spelling out the path

* Sun Dec 27 2026 IndomitusOS <hello@indomitusgroup.com> - 1.1.0-1.indomitusos
- Always call the home folder /home: no files listed twice under Recent
- No list for the folder that a dialog opens in, or while typing a plain name in
  a Save dialog

* Sat Dec 26 2026 IndomitusOS <hello@indomitusgroup.com> - 1.0.0-1.indomitusos
- First version
