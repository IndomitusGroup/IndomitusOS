# GrapheneOS's hardened memory allocator. Installed but off by
# default; "indomitusos-security malloc on" loads the "light" variant into
# every program through /etc/ld.so.preload, which catches many
# memory-corruption bugs (use-after-free, double free, overflows into heap
# metadata) and makes them much harder to exploit. The full "default"
# variant is included too.
#
# Built for generic CPUs (CONFIG_NATIVE=false): upstream's default would
# tune it to the build machine's processor.
#
# Flatpak apps aren't affected: they run on their own runtime's libraries.
#
# upstream-check: branch

%global commit caa826e2fa07c731d599dc47ed1814b5c08cdd97

Name:           hardened_malloc
# Upstream has no version numbers; this is the commit's date and hash.
Version:        0^20261219gitcaa826e
Release:        1.indomitusos%{?dist}
Summary:        Hardened memory allocator from GrapheneOS
License:        MIT
URL:            https://github.com/GrapheneOS/hardened_malloc
Source0:        %{url}/archive/%{commit}/%{name}-%{commit}.tar.gz
Source1:        ld.so.preload
ExclusiveArch:  x86_64 aarch64

BuildRequires:  gcc
BuildRequires:  gcc-c++
BuildRequires:  make

%description
hardened_malloc is a security-focused general purpose memory allocator from
GrapheneOS. It's off by default in IndomitusOS.

%prep
%autosetup -n %{name}-%{commit}

%build
# Upstream sets its own optimization and hardening flags; keep Fedora's
# for the rest (debug info, annotations).
for variant in light default; do
    make %{?_smp_mflags} VARIANT=${variant} CONFIG_NATIVE=false CONFIG_WERROR=false
done

%install
install -Dm0755 out-light/libhardened_malloc-light.so %{buildroot}%{_libdir}/libhardened_malloc-light.so
install -Dm0755 out/libhardened_malloc.so %{buildroot}%{_libdir}/libhardened_malloc.so
install -Dm0644 %{SOURCE1} %{buildroot}%{_sysconfdir}/ld.so.preload

%check
# Upstream's quick self-test: run a program with each variant preloaded.
for lib in out-light/libhardened_malloc-light.so out/libhardened_malloc.so; do
    LD_PRELOAD=$PWD/${lib} /usr/bin/true
done

%files
%license LICENSE
%doc README.md
%{_libdir}/libhardened_malloc-light.so
%{_libdir}/libhardened_malloc.so
# Empty by default; "indomitusos-security malloc on|off" changes it, and
# updates keep that choice.
%config(noreplace) %{_sysconfdir}/ld.so.preload

%changelog
* Mon Dec 28 2026 IndomitusOS <hello@indomitusgroup.com> - 0^20261219gitcaa826e-1.indomitusos
- Newest commit. It only adds a link for developers; the allocator is the same

* Mon Dec 21 2026 IndomitusOS <hello@indomitusgroup.com> - 0^20261203gitd84693b-2.indomitusos
- Off by default: LightDM didn't start with it loaded

* Mon Dec 21 2026 IndomitusOS <hello@indomitusgroup.com> - 0^20261203gitd84693b-1.indomitusos
- First IndomitusOS build, from commit d84693b
