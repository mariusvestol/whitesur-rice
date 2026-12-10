#!/usr/bin/env bash
set -euo pipefail
repo_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
if ((EUID == 0)); then
  printf 'Kjør som vanlig bruker, uten sudo.\n' >&2
  exit 1
fi
for argument in "$@"; do
  if [[ "$argument" == --help || "$argument" == -h ]]; then
    exec python3 "$repo_dir/rice/install.py" "$@"
  fi
done
missing=()
for package in sassc libglib2.0-dev-bin libxml2-utils python3 python3-gi gir1.2-gnomedesktop-3.0 dconf-cli pipewire-bin xwayland plymouth plymouth-label plymouth-theme-spinner initramfs-tools; do
  if [[ "$(dpkg-query -W -f='${db:Status-Status}' "$package" 2>/dev/null || true)" != installed ]]; then
    missing+=("$package")
  fi
done
if ((${#missing[@]})); then
  sudo apt-get update
  sudo apt-get install -y "${missing[@]}"
fi
exec python3 "$repo_dir/rice/install.py" "$@"
