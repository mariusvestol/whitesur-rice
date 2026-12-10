#!/usr/bin/env python3
"""Regression checks for hosts that reject Bubblewrap namespaces."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET

RICE = Path(__file__).resolve().parent


class BuildTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='rice-build-test-')
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.repo = self.root / 'repo with spaces'
        self.rice = self.repo / 'rice'
        self.rice.mkdir(parents=True)
        shutil.copy2(RICE / 'build-preview.sh', self.rice)
        shutil.copy2(RICE / 'backgrounds.xml', self.rice)
        shutil.copytree(RICE / 'wallpapers', self.rice / 'wallpapers')
        for name in ('libs', 'src', 'other'):
            (self.repo / name).mkdir()
        self.home = self.root / 'caller-home'
        self.home.mkdir()
        (self.home / 'keep').write_text('unchanged')
        self.bin = self.root / 'bin'
        self.bin.mkdir()
        self.env = {**os.environ, 'HOME': str(self.home), 'PATH': str(self.bin) + os.pathsep + os.environ['PATH'],
                    'DBUS_SESSION_BUS_ADDRESS': 'must-not-reach-compiler', 'DISPLAY': 'must-not-reach-compiler',
                    'XDG_RUNTIME_DIR': 'must-not-reach-compiler'}

    def executable(self, path, content):
        path.write_text('#!/bin/bash\nset -e\n' + content)
        path.chmod(0o755)

    def rejected_bwrap(self):
        self.executable(self.bin / 'bwrap', 'echo "bwrap: loopback: Failed RTM_NEWADDR: Operation not permitted" >&2\nexit 1\n')

    def build(self):
        return subprocess.run(['bash', str(self.rice / 'build-preview.sh')], env=self.env,
                              capture_output=True, text=True, timeout=30)

    def test_rejected_namespace_uses_private_build_paths(self):
        self.rejected_bwrap()
        self.executable(self.repo / 'install.sh', '''
[[ -z "${DBUS_SESSION_BUS_ADDRESS:-}${DISPLAY:-}${WAYLAND_DISPLAY:-}${XDG_RUNTIME_DIR:-}" ]]
[[ "$GSETTINGS_BACKEND" == memory ]]
[[ "$HOME" == */.build/preview.*/home ]]
[[ "$WHITESUR_TMP_DIR" == */.build/preview.*/work ]]
[[ "$XDG_CONFIG_HOME" == "$HOME/.config" ]]
[[ "$1" == -d ]]
for variant in Light Dark; do
  theme="$2/WhiteSur-Rice-$variant"
  mkdir -p "$theme/gtk-3.0" "$theme/gtk-4.0" "$HOME/.local/bin"
  echo compiled > "$theme/gtk-3.0/gtk.css"
  color=white
  [[ "$variant" == Light ]] || color=black
  printf '@define-color headerbar_bg_color %s;\n' "$color" > "$theme/gtk-4.0/gtk.css"
  echo '@define-color headerbar_bg_color black;' > "$theme/gtk-4.0/gtk-dark.css"
  for sheet in "$theme"/gtk-4.0/*.css; do
    echo '@define-color headerbar_fg_color silver;' >> "$sheet"
    echo '@define-color headerbar_backdrop_color gray;' >> "$sheet"
  done
  printf 'Name=Rice\nIconTheme=old\nCursorTheme=old\n' > "$theme/index.theme"
  echo launcher > "$HOME/.local/bin/preview-launcher"
done
''')
        result = self.build()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('Bubblewrap er utilgjengelig', result.stderr)
        builds = list((self.repo / '.build').glob('preview.*'))
        self.assertEqual(len(builds), 1)
        build = builds[0]
        self.assertTrue((build / 'share/themes/WhiteSur-Rice-Dark/gtk-4.0/gtk.css').is_file())
        for variant, normal in [('Light', 'white'), ('Dark', 'black')]:
            theme = build / 'share/themes' / f'WhiteSur-Rice-{variant}'
            for sheet, color in [('gtk.css', normal), ('gtk-dark.css', 'black')]:
                named = (theme / 'gtk-4.2' / sheet).read_text()
                self.assertIn(f'@import url("../gtk-4.0/{sheet}");', named)
                self.assertIn(f'@define-color rice_frame_bg {color};', named)
                gray = '0.808' if color == 'white' else '0.365'
                self.assertIn(f'filter: brightness(0) invert({gray});', named)
                for button in ('close', 'minimize', 'maximize'):
                    self.assertIn(f'button.{button}:backdrop:not(:hover):not(:active)', named)
                self.assertIn('@define-color rice_frame_fg silver;', named)
                self.assertIn('@define-color rice_frame_backdrop gray;', named)
                self.assertNotIn('rice_frame_bg', (theme / 'gtk-4.0' / sheet).read_text())
        catalog = build / 'share/gnome-background-properties/whitesur-rice.xml'
        for wallpaper in ET.parse(catalog).getroot():
            for key in ('filename', 'filename-dark'):
                self.assertTrue((catalog.parent / wallpaper.findtext(key)).resolve().is_file())
        self.assertNotIn('IconTheme', (build / 'share/themes/WhiteSur-Rice-Light/index.theme').read_text())
        self.assertFalse((build / 'source').exists())
        self.assertFalse((build / 'home').exists())
        self.assertEqual([path.name for path in self.home.iterdir()], ['keep'])
        self.assertEqual((self.home / 'keep').read_text(), 'unchanged')

    def test_compiler_failure_stops_and_removes_partial_build(self):
        self.rejected_bwrap()
        self.executable(self.repo / 'install.sh', 'echo "compiler failed" >&2\nexit 23\n')
        result = self.build()
        self.assertEqual(result.returncode, 23)
        self.assertIn('compiler failed', result.stderr)
        self.assertEqual(list((self.repo / '.build').iterdir()), [])

    def test_successful_probe_does_not_hide_a_later_build_failure(self):
        self.executable(self.bin / 'bwrap', '[[ "${@: -1}" == true ]] && exit 0\nexit 42\n')
        self.executable(self.repo / 'install.sh', 'echo "should not run outside bwrap" >&2\nexit 3\n')
        result = self.build()
        self.assertEqual(result.returncode, 42)
        self.assertNotIn('Bubblewrap er utilgjengelig', result.stderr)
        self.assertNotIn('should not run', result.stderr)
        self.assertEqual(list((self.repo / '.build').iterdir()), [])


if __name__ == '__main__':
    unittest.main(verbosity=2)
