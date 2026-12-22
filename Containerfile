# IndomitusOS — a hardened, curated-rolling Cinnamon desktop built on Fedora Atomic.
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

# Dell variant only: repackage Dell's fingerprint driver .deb as an RPM.
# Does nothing for the main image or when no .deb has been added.
FROM registry.fedoraproject.org/fedora:${FEDORA_VERSION} AS dell-driver
ARG IMAGE_VARIANT=main
COPY build_files/variants/dell-driver /src
RUN mkdir -p /out && \
    if [ "${IMAGE_VARIANT}" = "dell" ] && ls /src/*.deb >/dev/null 2>&1; then \
        dnf -y install rpm-build binutils tar xz zstd && \
        /src/deb2rpm.sh /src /out; \
    fi

# Base image: Universal Blue's "base" — Fedora Atomic with codecs and hardware
# fixes, and no desktop environment, so there is nothing to strip out.
# If the build can't find this tag, check the available tags at
# https://github.com/orgs/ublue-os/packages and use the matching one.
FROM ghcr.io/ublue-os/base-main:${FEDORA_VERSION}

ARG FEDORA_VERSION
# "main" for the standard image; "dell" adds the Broadcom fingerprint driver.
ARG IMAGE_VARIANT=main

RUN --mount=type=bind,from=ctx,source=/,target=/ctx \
    --mount=type=bind,from=packages,source=/out,target=/local-rpms \
    --mount=type=bind,from=dell-driver,source=/out,target=/driver-rpms \
    --mount=type=cache,dst=/var/cache \
    --mount=type=cache,dst=/var/log \
    --mount=type=tmpfs,dst=/tmp \
    FEDORA_VERSION="${FEDORA_VERSION}" IMAGE_VARIANT="${IMAGE_VARIANT}" /ctx/build.sh

### LINTING
## Verify final image and contents are correct.
RUN bootc container lint
# Turn hardened_malloc back on; build.sh keeps it off while the image is built.
RUN mv /etc/ld.so.preload.indomitusos-build /etc/ld.so.preload && \
    grep -qx /usr/lib64/libhardened_malloc-light.so /etc/ld.so.preload
