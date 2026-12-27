#!/usr/bin/env bash
# Continuous deploy: after GitHub Actions builds the images, it connects with a deploy-only key
# whose authorized_keys entry forces this script, which fetches deploy/ from main and runs up.sh.
# `docker compose up -d` only restarts containers whose image or settings changed.
# shortcut: a change to nginx.conf.template reaches nginx at its next restart, not at once.
set -euo pipefail
: "${DOMAIN:?set DOMAIN}" "${SETU_DIR:?set SETU_DIR}"
repo=${REPO:-Bikram-ghuku/sarvam-hackathon}
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
curl -fsSL "https://codeload.github.com/$repo/tar.gz/refs/heads/main" | tar -xz -C "$tmp" --strip-components=1 --wildcards '*/deploy'
cp -r "$tmp/deploy/." "$SETU_DIR/deploy/"
DOMAIN=$DOMAIN "$SETU_DIR/deploy/up.sh"
