FROM ubuntu:26.04
# Fox-Agentic-OS image builder: root-capable squashfs/layer tooling.
# (Extraction must run as root to preserve /dev nodes and security.capability xattrs.)
RUN apt-get update && apt-get install -y --no-install-recommends \
      squashfs-tools rsync python3 ca-certificates util-linux xorriso dconf-cli zstd xz-utils gzip \
    && rm -rf /var/lib/apt/lists/*
