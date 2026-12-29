#!/bin/bash
# Adds negativo17's Nvidia repository. The codecs come from the same people, and
# their packages are signed with the same key, which is pinned (see base.sh).
set -euo pipefail
FETCH="$(dirname "$0")/../../scripts/fetch-indomitus-key.sh"
KEY=/etc/pki/rpm-gpg/RPM-GPG-KEY-negativo17
INDOMITUS_KEY_URL="https://negativo17.org/repos/RPM-GPG-KEY-slaanesh" \
    INDOMITUS_KEY_FINGERPRINT="0C5D0F470484AE2FC40A9B6597F3008993E8909B" \
    bash "${FETCH}" "${KEY}" --armor
chmod 0644 "${KEY}"
cat > /etc/yum.repos.d/fedora-nvidia.repo <<REPO
[fedora-nvidia]
name=negativo17 - Nvidia
baseurl=https://negativo17.org/repos/nvidia/fedora-\$releasever/\$basearch/
enabled=0
gpgcheck=1
gpgkey=file://${KEY}
REPO
