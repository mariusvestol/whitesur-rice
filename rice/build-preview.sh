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
catalog="$repo_dir/rice/backgrounds.xml"
wallpaper_paths="$(xmllint --xpath '/wallpapers/wallpaper/filename/text() | /wallpapers/wallpaper/filename-dark/text()' "$catalog")"
wallpaper_sources=()
while IFS= read -r path; do
  wallpaper="${path##*/}"
  wallpaper_file="$repo_dir/rice/wallpapers/$wallpaper"
  if [[ -n "${1:-}" && ( "$wallpaper" == WhiteSur-nord-*.png || "$wallpaper" == Mojave-nord-*.png ) ]]; then
    wallpaper_file="$1/$wallpaper"
  fi
  if [[ ! -f "$wallpaper_file" || ! -r "$wallpaper_file" ]]; then
    printf 'Finner ikke %s\n' "$wallpaper_file" >&2
    exit 1
  fi
  wallpaper_sources+=("$wallpaper_file")
done <<< "$wallpaper_paths"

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

  # Named styles reload on a theme change, including in a running Mutter
  # frame process that still holds an older Rice user stylesheet.
  mkdir -p -- "$theme_dir/gtk-4.2"
  for sheet in "$theme_dir/gtk-4.0/gtk.css" "$theme_dir/gtk-4.0/gtk-dark.css"; do
    [[ -f "$sheet" ]] || continue
    {
      printf '@import url("../gtk-4.0/%s");\n' "${sheet##*/}"
      sed -nE 's/^@define-color headerbar_(bg|fg|backdrop)_color /@define-color rice_frame_\1 /p' "$sheet"
      # Apply to the actual sheet: the light theme also ships gtk-dark.css.
      backdrop_gray=0.808  # WhiteSur light button, #cecece
      if [[ "$variant" == Dark || "${sheet##*/}" == gtk-dark.css ]]; then
        backdrop_gray=0.365  # WhiteSur dark button, #5d5d5d
      fi
      cat <<'CSS'
.default-decoration > headerbar.default-decoration > windowhandle {
  background-color: @rice_frame_bg;
  color: @rice_frame_fg;
  border-top-left-radius: inherit;
  border-top-right-radius: inherit;
}
.default-decoration > headerbar.default-decoration > windowhandle:backdrop {
  background-color: @rice_frame_backdrop;
  color: mix(@rice_frame_fg, @rice_frame_backdrop, 0.3);
}
CSS
      cat <<CSS
headerbar.default-decoration windowcontrols button.close:backdrop:not(:hover):not(:active),
headerbar.default-decoration windowcontrols button.minimize:backdrop:not(:hover):not(:active),
headerbar.default-decoration windowcontrols button.maximize:backdrop:not(:hover):not(:active) {
  filter: brightness(0) invert($backdrop_gray);
}
CSS
    } > "$theme_dir/gtk-4.2/${sheet##*/}"
  done
done

mkdir -p -- "$build_dir/share/backgrounds/whitesur-rice" "$build_dir/share/gnome-background-properties"
cp -- "${wallpaper_sources[@]}" "$build_dir/share/backgrounds/whitesur-rice/"
cp -- "$catalog" "$build_dir/share/gnome-background-properties/whitesur-rice.xml"
xmllint --noout "$build_dir/share/gnome-background-properties/whitesur-rice.xml"

rm -rf -- "$build_dir/source" "$build_dir/home" "$build_dir/tmp"
trap - EXIT
printf '\nForhåndsvisning bygget i %s\n' "$build_dir/share"
