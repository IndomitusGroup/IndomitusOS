# IndomitusOS — a hardened, curated-rolling Cinnamon desktop built on Fedora.
#
# The Fedora release is pinned on purpose. Moving to the next release is a
# deliberate decision: change FEDORA_VERSION, let CI build it, test it, then ship.
ARG FEDORA_VERSION=45

# Build context: scripts, config files and the image-signing public key are
# mounted during the build but never copied into the final image as-is.
FROM scratch AS ctx
COPY build_files /
COPY system_files /system_files
# cosign.pub is created when you generate the signing key (see README).
# The build fails here if it's missing, which is intentional.
COPY cosign.pub /cosign.pub

# Packages IndomitusOS builds itself because Fedora doesn't ship them
# (one folder per package under build_files/packages/).
FROM registry.fedoraproject.org/fedora:${FEDORA_VERSION} AS packages
COPY build_files/packages /src
RUN /src/build-rpms.sh /src /out

# Repackage Dell's fingerprint driver .deb as an RPM. Does nothing when no
# .deb has been added.
FROM registry.fedoraproject.org/fedora:${FEDORA_VERSION} AS dell-driver
COPY build_files/variants/dell-driver /src
RUN mkdir -p /out && \
    if ls /src/*.deb >/dev/null 2>&1; then \
        dnf -y install rpm-build binutils tar xz zstd && \
        /src/deb2rpm.sh /src /out; \
    fi

# The app catalog for Armory: the apps in Fedora's, Debian's and Ubuntu's
# repositories, each checked against its signature. A source that can't be
# reached is left out of this image with a warning.
FROM registry.fedoraproject.org/fedora:${FEDORA_VERSION} AS app-catalog
COPY build_files/packages/indomitusos-boxes /src/indomitusos-boxes
COPY build_files/packages/indomitusos-armory /src/indomitusos-armory
RUN mkdir -p /out && \
    dnf -y install python3-pyyaml gnupg2 ubu-keyring debian-keyring appstream-data && \
    python3 /src/indomitusos-armory/build-catalog.py /out

# Base image: Fedora's own bare bootable image, rebuilt every day and made for
# building systems like this one. It starts and updates itself, and has little
# else; build_files/scripts/base.sh adds what a desktop needs.
FROM quay.io/fedora/fedora-bootc:${FEDORA_VERSION}

ARG FEDORA_VERSION
# "main" is the image everyone uses. Reserved for hardware support that can't
# be in it, such as Nvidia's own driver.
ARG IMAGE_VARIANT=main

RUN --mount=type=bind,from=ctx,source=/,target=/ctx \
    --mount=type=bind,from=packages,source=/out,target=/local-rpms \
    --mount=type=bind,from=dell-driver,source=/out,target=/driver-rpms \
    --mount=type=bind,from=app-catalog,source=/out,target=/app-catalog \
    --mount=type=cache,dst=/var/cache \
    --mount=type=cache,dst=/var/log \
    --mount=type=tmpfs,dst=/tmp \
    FEDORA_VERSION="${FEDORA_VERSION}" IMAGE_VARIANT="${IMAGE_VARIANT}" /ctx/build.sh

### LINTING
## Verify final image and contents are correct.
RUN bootc container lint
