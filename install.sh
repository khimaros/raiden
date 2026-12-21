#!/bin/sh
# raiden bootstrap: drop a prebuilt static raiden binary into a live environment,
# so installing on real hardware needs no rust toolchain. run as root (or set
# RAIDEN_DEST to a writable path):
#
#   wget -qO- https://raw.githubusercontent.com/khimaros/raiden/master/install.sh | sh
#
# overrides: RAIDEN_VERSION=v0.13.0 (default: latest release), RAIDEN_DEST=/path.
set -eu

REPO="khimaros/raiden"
VERSION="${RAIDEN_VERSION:-latest}"
DEST="${RAIDEN_DEST:-/usr/local/bin/raiden}"

arch="$(uname -m)"
case "$arch" in
    x86_64)  TARGET="x86_64-unknown-linux-musl" ;;
    aarch64) TARGET="aarch64-unknown-linux-musl" ;;
    *)
        echo "no prebuilt binary for $arch (only x86_64 and aarch64); build from source with 'make dist'." >&2
        exit 1
        ;;
esac

fetch() {
    if command -v curl >/dev/null 2>&1; then
        curl -fsSL "$1" -o "$2"
    elif command -v wget >/dev/null 2>&1; then
        wget -qO "$2" "$1"
    else
        echo "need curl or wget to download raiden." >&2
        exit 1
    fi
}

if [ "$VERSION" = "latest" ]; then
    base="https://github.com/$REPO/releases/latest/download"
else
    base="https://github.com/$REPO/releases/download/$VERSION"
fi

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT

# resolve the exact archive filename and checksum from SHA256SUMS so latest
# needs no github api query; fall back to the legacy bare binary for <= v0.12.1.
if fetch "$base/SHA256SUMS" "$tmp/SHA256SUMS" 2>/dev/null; then
    asset="$(awk -v s="-$TARGET.tar.gz" 'length($2) >= length(s) && substr($2, length($2) - length(s) + 1) == s { print $2; exit }' "$tmp/SHA256SUMS")"
    if [ -z "$asset" ]; then
        echo "no $TARGET archive listed in SHA256SUMS" >&2
        exit 1
    fi
    echo "downloading $base/$asset"
    fetch "$base/$asset" "$tmp/$asset"
    if command -v sha256sum >/dev/null 2>&1; then
        ( cd "$tmp" && awk -v a="$asset" '$2 == a { print }' SHA256SUMS | sha256sum -c - >/dev/null )
    fi
    tar -C "$tmp" -xzf "$tmp/$asset"
    mkdir -p "$(dirname "$DEST")"
    cp "$tmp/${asset%.tar.gz}/raiden" "$DEST"
else
    asset="raiden-${arch}-linux-musl"
    echo "downloading $base/$asset"
    mkdir -p "$(dirname "$DEST")"
    fetch "$base/$asset" "$DEST"
fi
chmod +x "$DEST"

echo "installed raiden to $DEST"
echo "next: raiden install   # discovers disks, generates a config, then provisions"
