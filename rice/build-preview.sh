#!/usr/bin/env bash
set -euo pipefail

if (( $# > 1 )); then
  printf 'Bruk %s [mappe med Nord-bilder]\n' "$0" >&2
  exit 2
fi
if (( EUID == 0 )); then
  printf 'Kjør bygget som vanlig bruker, uten sudo.\n' >&2
  exit 1
fi

for dependency in sassc glib-compile-resources xmllint; do
  if ! command -v "$dependency" >/dev/null; then
    printf 'Mangler byggeverktøyet %s\n' "$dependency" >&2
    exit 1
  fi
done

repo_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
wallpaper_source="${1:-$repo_dir/rice/wallpapers}"
wallpapers=(WhiteSur-nord-light.png WhiteSur-nord-dark.png Mojave-nord-light.png Mojave-nord-dark.png)
for wallpaper in "${wallpapers[@]}"; do
  if [[ ! -f "$wallpaper_source/$wallpaper" || ! -r "$wallpaper_source/$wallpaper" ]]; then
    printf 'Finner ikke %s\n' "$wallpaper_source/$wallpaper" >&2
    exit 1
  fi
done

mkdir -p -- "$repo_dir/.build"
build_dir="$(mktemp -d "$repo_dir/.build/preview.XXXXXXXX")"
trap 'rm -rf -- "$build_dir"' EXIT
mkdir -p -- "$build_dir/source" "$build_dir/share/themes"
cp -a -- "$repo_dir"/{install.sh,libs,src,other} "$build_dir/source/"

# Probe namespace support before invoking the builder. Some Ubuntu AppArmor
# configurations allow bwrap to be installed but reject its loopback/uid setup.
# A compilation failure after a successful probe must still fail the build.
if command -v bwrap >/dev/null && \
    bwrap --unshare-all --die-with-parent --ro-bind / / -- true 2> "$build_dir/bwrap-probe.log"; then
  bwrap --unshare-all --die-with-parent --ro-bind / / --dev /dev --proc /proc \
  --tmpfs /tmp --bind "$build_dir" /tmp/whitesur-preview --chdir /tmp/whitesur-preview/source \
  --setenv HOME /tmp/preview-home \
  --setenv XDG_CONFIG_HOME /tmp/preview-home/.config \
  --setenv XDG_CACHE_HOME /tmp/preview-home/.cache \
  --setenv XDG_DATA_HOME /tmp/preview-home/.local/share \
  --unsetenv XDG_RUNTIME_DIR --unsetenv DBUS_SESSION_BUS_ADDRESS \
  --unsetenv DISPLAY --unsetenv WAYLAND_DISPLAY --unsetenv XAUTHORITY \
  --setenv WHITESUR_TMP_DIR /tmp/whitesur-preview/work \
  --setenv GSETTINGS_BACKEND memory \
  -- bash ./install.sh -d /tmp/whitesur-preview/share/themes -n WhiteSur-Rice -o normal --shell -b blank
else
  printf 'Bubblewrap er utilgjengelig her. Bygger i midlertidig arbeidsmappe med eget hjem.\n' >&2
  # This is a normal user build, not an OS sandbox. Use only a source copy,
  # disposable home and private scratch directory; omit desktop-session and
  # credential variables. The reviewed installer writes its launchers into HOME.
  # Dependencies were checked above, so the compiler needs neither sudo nor net.
  preview_home="$build_dir/home"
  mkdir -p -- "$preview_home" "$build_dir/tmp"
  env -i PATH=/usr/bin:/bin TERM="${TERM:-xterm-256color}" USER="$(id -un)" LOGNAME="$(id -un)" \
    HOME="$preview_home" XDG_CONFIG_HOME="$preview_home/.config" \
    XDG_CACHE_HOME="$preview_home/.cache" XDG_DATA_HOME="$preview_home/.local/share" \
    TMPDIR="$build_dir/tmp" WHITESUR_TMP_DIR="$build_dir/work" GSETTINGS_BACKEND=memory \
    bash "$build_dir/source/install.sh" -d "$build_dir/share/themes" -n WhiteSur-Rice -o normal --shell -b blank
fi

for variant in Light Dark; do
  theme_dir="$build_dir/share/themes/WhiteSur-Rice-$variant"
  test -s "$theme_dir/gtk-3.0/gtk.css"
  test -s "$theme_dir/gtk-4.0/gtk.css"
  sed -i '/^IconTheme=/d; /^CursorTheme=/d' "$theme_dir/index.theme"
done

mkdir -p -- "$build_dir/share/backgrounds/whitesur-rice" "$build_dir/share/gnome-background-properties"
for wallpaper in "${wallpapers[@]}"; do
  cp -- "$wallpaper_source/$wallpaper" "$build_dir/share/backgrounds/whitesur-rice/"
done
cp -- "$repo_dir/rice/backgrounds.xml" "$build_dir/share/gnome-background-properties/whitesur-rice.xml"
xmllint --noout "$build_dir/share/gnome-background-properties/whitesur-rice.xml"

rm -rf -- "$build_dir/source" "$build_dir/home" "$build_dir/tmp"
trap - EXIT
printf '\nForhåndsvisning bygget i %s\n' "$build_dir/share"
