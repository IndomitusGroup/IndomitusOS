# x-wr-timezone: fixes calendars that use the non-standard X-WR-TIMEZONE
# property. Needed by recurring-ical-events (for Mint's Calendar); Fedora 45
# doesn't package it.

%global pypi_name x-wr-timezone
%global mod_name x_wr_timezone

Name:           python-%{pypi_name}
Version:        3.0.0
Release:        1.indomitusos%{?dist}
Summary:        Handle the non-standard X-WR-TIMEZONE iCalendar property
License:        LGPL-3.0-or-later
URL:            https://github.com/niccokunzmann/x-wr-timezone
Source0:        https://files.pythonhosted.org/packages/source/x/%{mod_name}/%{mod_name}-%{version}.tar.gz
BuildArch:      noarch

BuildRequires:  python3-devel
BuildRequires:  python3-pip
BuildRequires:  python3-setuptools >= 77

%description
Converts calendars that use the non-standard X-WR-TIMEZONE property into
standard iCalendar data, so their events show at the right times.

%package -n python3-%{pypi_name}
Summary:        %{summary}
# Listed by hand: the upstream metadata asks for the PyPI "tzdata" package,
# which Fedora doesn't ship because Python uses the system time zone data.
%{?python_disable_dependency_generator}
%global __requires_exclude ^python3(\\.[0-9]+)?dist\\(tzdata\\)
Requires:       python3-icalendar >= 6.1.0
Requires:       tzdata
Provides:       python3dist(%{pypi_name}) = %{version}

%description -n python3-%{pypi_name}
Converts calendars that use the non-standard X-WR-TIMEZONE property into
standard iCalendar data, so their events show at the right times.

%prep
%autosetup -n %{mod_name}-%{version}

%build
%{python3} -m pip wheel --no-deps --no-build-isolation --no-index --wheel-dir dist .

%install
%{python3} -m pip install --no-deps --no-index --no-compile --ignore-installed --root %{buildroot} --prefix %{_prefix} dist/*.whl
# The command-line tool needs python3-click and isn't needed by anything here.
rm -f %{buildroot}%{_bindir}/x-wr-timezone

%files -n python3-%{pypi_name}
%license LICENSE
%doc README.rst
%pycached %{python3_sitelib}/%{mod_name}.py
%{python3_sitelib}/%{mod_name}-%{version}.dist-info/

%changelog
* Mon Dec 21 2026 IndomitusOS <hello@indomitusgroup.com> - 3.0.0-1.indomitusos
- First IndomitusOS build
