# Nvidia's kernel modules, compiled and signed by build-module.sh, as a package.
# That way the rest of the driver finds what it needs, and they're in a part of
# the update of their own.
#
# Never let rpm change the modules: that would break their signatures.
%global debug_package %{nil}
%global __os_install_post %{nil}
%global __strip /usr/bin/true
%global _build_id_links none

Name:           kmod-nvidia
Epoch:          %{driver_epoch}
Version:        %{driver_version}
Release:        1.indomitusos%{?dist}
Summary:        Nvidia's kernel modules for kernel %{kernel_version}
# The open modules; what they load onto the card isn't.
License:        MIT AND GPL-2.0-only
URL:            https://github.com/NVIDIA/open-gpu-kernel-modules
ExclusiveArch:  x86_64

Provides:       nvidia-kmod = %{epoch}:%{version}
Requires:       nvidia-kmod-common = %{epoch}:%{version}
Requires:       kernel-uname-r = %{kernel_version}

%description
Nvidia's open kernel modules for the GeForce GTX 16 series, RTX and newer,
compiled for the kernel in IndomitusOS and signed by Indomitus Group.

%install
for module in %{modules_folder}/*.ko.xz; do
    install -Dpm0644 "${module}" "%{buildroot}/usr/lib/modules/%{kernel_version}/extra/nvidia/$(basename "${module}")"
done

%files
%dir /usr/lib/modules/%{kernel_version}/extra
/usr/lib/modules/%{kernel_version}/extra/nvidia/

%changelog
* Tue Dec 29 2026 IndomitusOS <hello@indomitusgroup.com> - 620.85.02-1.indomitusos
- First version
