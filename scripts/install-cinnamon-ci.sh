#!/bin/sh
# Chronos Calendar — a Cinnamon calendar applet.
# Copyright (C) Geraldo Netto <geraldonetto@gmail.com> and contributors.
#
# SPDX-License-Identifier: GPL-2.0-or-later

# Installs the Cinnamon the applet supports (metadata.json cinnamon-version)
# plus the packages named on the command line, for every CI job that runs or
# parses the applet with Cinnamon's own runtime (T1293). Ubuntu 24.04 ships
# Cinnamon 6.0; Linux Mint's zena repository, on the same Ubuntu base, carries
# 6.6. Its signed repository is bootstrapped from a checksum-pinned keyring
# package without granting the key global trust.
set -eu

keyring="${RUNNER_TEMP:-/tmp}/linuxmint-keyring"
curl --fail --silent --show-error --retry 3 --connect-timeout 15 --max-time 60 \
    http://packages.linuxmint.com/pool/main/l/linuxmint-keyring/linuxmint-keyring_2022.06.21_all.deb \
    --output "$keyring.deb"
echo "b71be690c543112ea7b65f43e9bbce9a3f17dd5cc784074858f0824154942a99  $keyring.deb" | sha256sum --check
dpkg-deb --extract "$keyring.deb" "$keyring"
sudo install -m 644 "$keyring/etc/apt/trusted.gpg.d/linuxmint-keyring.gpg" /usr/share/keyrings/chronos-linuxmint.gpg
echo 'deb [signed-by=/usr/share/keyrings/chronos-linuxmint.gpg] http://packages.linuxmint.com zena main upstream import backport' |
    sudo tee /etc/apt/sources.list.d/chronos-linuxmint.list
sudo apt-get update
sudo apt-get install --yes --no-install-recommends 'cinnamon=6.6.*' "$@"
