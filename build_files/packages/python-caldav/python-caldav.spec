# python3-caldav, the CalDAV client library that Mint's Calendar
# (clockenstein) uses. Fedora 45 doesn't package it, so IndomitusOS builds it.
#
# Pinned to the 1.x series on purpose: that's what Linux Mint ships with
# Clockenstein, and Clockenstein uses calendar.date_search(), which caldav
# 2.x deprecates and 3.x changes.
# upstream-check: series 1

%global pypi_name caldav

Name:           python-%{pypi_name}
Version:        1.6.0
Release:        1.indomitusos%{?dist}
Summary:        CalDAV (RFC 4791) client library for Python
License:        GPL-3.0-or-later OR Apache-2.0
URL:            https://github.com/python-caldav/caldav
Source0:        https://files.pythonhosted.org/packages/source/c/%{pypi_name}/%{pypi_name}-%{version}.tar.gz
BuildArch:      noarch

BuildRequires:  python3-devel
BuildRequires:  python3-pip
BuildRequires:  python3-setuptools
BuildRequires:  python3-setuptools_scm

%description
A CalDAV (RFC 4791) client library for Python.

%package -n python3-%{pypi_name}
Summary:        %{summary}
# Dependencies are listed by hand (the automatic generator is off) so the
# package installs against what Fedora actually ships.
%{?python_disable_dependency_generator}
Requires:       python3-icalendar
Requires:       python3-lxml
Requires:       python3-requests
Requires:       python3-vobject
Requires:       python3-recurring-ical-events >= 2.0.0
Provides:       python3dist(%{pypi_name}) = %{version}

%description -n python3-%{pypi_name}
A CalDAV (RFC 4791) client library for Python.

%prep
%autosetup -n %{pypi_name}-%{version}

%build
export SETUPTOOLS_SCM_PRETEND_VERSION=%{version}
%{python3} -m pip wheel --no-deps --no-build-isolation --no-index --wheel-dir dist .

%install
%{python3} -m pip install --no-deps --no-index --no-compile --ignore-installed --root %{buildroot} --prefix %{_prefix} dist/*.whl
rm -rf %{buildroot}%{python3_sitelib}/tests

%check
%{python3} -c "import sys; sys.path.insert(0, '%{buildroot}%{python3_sitelib}'); import importlib.util as u; assert u.find_spec('caldav')"

%files -n python3-%{pypi_name}
%license COPYING.GPL COPYING.APACHE
%doc README.md CHANGELOG.md
%{python3_sitelib}/%{pypi_name}/
%{python3_sitelib}/%{pypi_name}-%{version}.dist-info/

%changelog
* Mon Dec 21 2026 IndomitusOS <hello@indomitusgroup.com> - 1.6.0-1.indomitusos
- First IndomitusOS build
