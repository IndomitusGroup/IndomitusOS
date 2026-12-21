# recurring-ical-events: expands repeating calendar events. Needed by
# python3-caldav (for Mint's Calendar); Fedora 45 doesn't package it.

%global pypi_name recurring-ical-events
%global mod_name recurring_ical_events

Name:           python-%{pypi_name}
Version:        3.10.3
Release:        1.indomitusos%{?dist}
Summary:        Repeat iCalendar events by RRULE, RDATE and EXDATE
License:        LGPL-3.0-or-later
URL:            https://github.com/niccokunzmann/python-recurring-ical-events
Source0:        https://files.pythonhosted.org/packages/source/r/%{mod_name}/%{mod_name}-%{version}.tar.gz
BuildArch:      noarch

BuildRequires:  python3-devel
BuildRequires:  python3-pip
BuildRequires:  python3-hatchling
BuildRequires:  python3-hatch-vcs

%description
Calculates the occurrences of repeating events and todos in iCalendar
files, using RRULE, RDATE and EXDATE.

%package -n python3-%{pypi_name}
Summary:        %{summary}
# Listed by hand: the upstream metadata asks for the PyPI "tzdata" package,
# which Fedora doesn't ship because Python uses the system time zone data.
%{?python_disable_dependency_generator}
%global __requires_exclude ^python3(\\.[0-9]+)?dist\\(tzdata\\)
Requires:       python3-icalendar >= 6.1.0
Requires:       python3-dateutil
Requires:       python3-x-wr-timezone >= 1.0.0
Requires:       tzdata
Provides:       python3dist(%{pypi_name}) = %{version}

%description -n python3-%{pypi_name}
Calculates the occurrences of repeating events and todos in iCalendar
files, using RRULE, RDATE and EXDATE.

%prep
%autosetup -n %{mod_name}-%{version}

%build
export SETUPTOOLS_SCM_PRETEND_VERSION=%{version}
%{python3} -m pip wheel --no-deps --no-build-isolation --no-index --wheel-dir dist .

%install
%{python3} -m pip install --no-deps --no-index --no-compile --ignore-installed --root %{buildroot} --prefix %{_prefix} dist/*.whl
rm -rf %{buildroot}%{python3_sitelib}/%{mod_name}/test

%files -n python3-%{pypi_name}
%license LICENSE
%doc README.rst
%{python3_sitelib}/%{mod_name}/
%{python3_sitelib}/%{mod_name}-%{version}.dist-info/

%changelog
* Mon Dec 21 2026 IndomitusOS <hello@indomitusgroup.com> - 3.10.3-1.indomitusos
- First IndomitusOS build
