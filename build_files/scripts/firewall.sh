#!/usr/bin/env bash
# The firewall: Fedora's own firewalld, with every port closed until someone
# opens one on Guardroom's Firewall page. The zones and extra services are in
# build_files/firewalld.
set -euo pipefail
SRC="$1"

# Fedora's version of these zones has SSH (and mDNS) open.
install -m0644 "${SRC}/public.xml" "${SRC}/home.xml" /usr/lib/firewalld/zones/
# For programs firewalld doesn't know
[[ -e /usr/lib/firewalld/services/localsend.xml ]] || \
    install -m0644 "${SRC}/localsend.xml" /usr/lib/firewalld/services/

# "loose", as on Fedora Workstation: strict drops IPv6 answers on computers
# that are on two networks at once, such as Wi-Fi and a cable.
sed -e 's/^DefaultZone=.*/DefaultZone=public/' -e 's/^IPv6_rpfilter=.*/IPv6_rpfilter=loose/' \
    /etc/firewalld/firewalld-standard.conf > /tmp/firewalld.conf
grep -qx 'DefaultZone=public' /tmp/firewalld.conf
grep -qx 'IPv6_rpfilter=loose' /tmp/firewalld.conf
rm -f /etc/firewalld/firewalld.conf
install -m0644 /tmp/firewalld.conf /etc/firewalld/firewalld.conf

# Who may do what. Fedora picks this by edition, and gives one it doesn't know
# the server's rules, where even looking takes a password. The desktop's rules
# let everyone look. Fedora Workstation also lets administrators' programs open
# ports without asking (its .rules.choice file); that's left out on purpose.
ln -sfn org.fedoraproject.FirewallD1.desktop.policy.choice \
    /usr/share/polkit-1/actions/org.fedoraproject.FirewallD1.policy
test -e /usr/share/polkit-1/actions/org.fedoraproject.FirewallD1.policy
rm -f /usr/share/polkit-1/rules.d/org.fedoraproject.FirewallD1.rules

# Every service on Guardroom's page has to exist, and nothing may be open.
for service in syncthing warpinator localsend kdeconnect mdns samba steam-streaming ssh; do
    test -e "/usr/lib/firewalld/services/${service}.xml" || { echo "firewalld has no ${service} service" >&2; exit 1; }
done
firewall-offline-cmd --check-config
[[ "$(firewall-offline-cmd --get-default-zone)" == public ]]
for zone in public home; do
    open="$(firewall-offline-cmd --zone="${zone}" --list-services) $(firewall-offline-cmd --zone="${zone}" --list-ports)"
    if [[ "$(xargs <<< "${open}")" != dhcpv6-client ]]; then
        echo "The ${zone} zone isn't closed: ${open}" >&2
        exit 1
    fi
done

if rpm -q ufw >/dev/null 2>&1 || rpm -q gufw >/dev/null 2>&1; then
    echo "ufw is in the image. Two firewalls would fight over the same rules. If build_files/packages/gufw" \
         "is still in the repository, remove it." >&2
    exit 1
fi
systemctl enable firewalld.service
