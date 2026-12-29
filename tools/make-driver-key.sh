#!/bin/bash
# Makes the key that Nvidia's driver is signed with, once. Computers with Secure
# Boot on only load drivers signed with a key that their owner has approved.
#
#   - the private key goes to ~/IndomitusKeys/, outside this repository
#   - the certificate goes to build_files/variants/nvidia/driver-signing.der,
#     which is public and belongs in the repository
#
# It's made so that it can only approve kernel modules (drivers). Even someone
# who steals it can't use it to approve a boot loader.
set -euo pipefail

FOLDER="${1:-${HOME}/IndomitusKeys}"
KEY="${FOLDER}/driver-signing.key"
CERT="$(cd "$(dirname "$0")/.." && pwd)/build_files/variants/nvidia/driver-signing.der"

for file in "${KEY}" "${CERT}"; do
    if [[ -e "${file}" ]]; then
        echo "There's already a ${file}." >&2
        echo "A new key would have to be approved by every user again, so nothing was changed." >&2
        exit 1
    fi
done
mkdir -p "${FOLDER}"
chmod 0700 "${FOLDER}"

# 2048 bits: some firmware can't deal with longer ones. The first two purposes
# are for signing code in general. The last one is what shim, which starts the
# computer, knows as "only for kernel modules".
umask 077
openssl req -new -x509 -newkey rsa:2048 -sha256 -nodes -days 7300 \
    -subj "/O=Indomitus Group LLC/CN=IndomitusOS drivers" \
    -addext "basicConstraints=critical,CA:FALSE" \
    -addext "keyUsage=digitalSignature" \
    -addext "extendedKeyUsage=codeSigning,1.3.6.1.4.1.311.10.3.6,1.3.6.1.4.1.2312.16.1.2" \
    -keyout "${KEY}" -outform DER -out "${CERT}" 2>/dev/null
chmod 0644 "${CERT}"
cmp -s <(openssl pkey -in "${KEY}" -pubout) <(openssl x509 -inform DER -in "${CERT}" -noout -pubkey)

cat <<MESSAGE
Made the driver signing key.

  Private key:  ${KEY}
                Never commit or share it. Put a copy with your backup of cosign.key.
  Certificate:  ${CERT#"$(pwd)/"}
                Public; commit it.

Next: give GitHub the private key, as the secret DRIVER_SIGNING_KEY.
MESSAGE
