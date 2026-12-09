#!/usr/bin/env python3
"""Test background export and live preference changes in an isolated desktop session."""
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
import xml.etree.ElementTree as ET

SOURCE = Path(__file__).parent / 'background-sync.py'


def worker():
    spec = importlib.util.spec_from_file_location('background_sync', SOURCE)
    sync = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sync)

    class BackgroundTests(unittest.TestCase):
        def setUp(self):
            temporary = tempfile.TemporaryDirectory(dir=Path.home())
            self.addCleanup(temporary.cleanup)
            self.root = Path(temporary.name)
            self.target = self.root / 'public/background.png'
            self.target.parent.mkdir(mode=0o755)
            self.light = self.image("my light 'å'.png", 0xff0000ff)
            self.dark = self.image('dark.png', 0x0000ffff)
            self.other = self.image('other.png', 0x00ff00ff)
            self.background = sync.Gio.Settings.new('org.gnome.desktop.background')
            self.interface = sync.Gio.Settings.new('org.gnome.desktop.interface')
            self.background.set_string('picture-uri', self.light.as_uri())
            self.background.set_string('picture-uri-dark', self.dark.as_uri())
            self.background.set_string('picture-options', 'zoom')
            self.background.set_string('primary-color', '#00ff00')
            self.background.set_string('color-shading-type', 'solid')
            self.interface.set_string('color-scheme', 'default')
            sync.Gio.Settings.sync()

        def image(self, name, color):
            path = self.root / name
            pixels = sync.GdkPixbuf.Pixbuf.new(sync.GdkPixbuf.Colorspace.RGB, False, 8, 64, 36)
            pixels.fill(color)
            pixels.savev(str(path), 'png', [], [])
            return path

        def publish(self):
            return sync.sync(self.target, self.background, self.interface, (64, 36))

        def color(self):
            return bytes(sync.GdkPixbuf.Pixbuf.new_from_file(str(self.target)).get_pixels()[:3])

        def test_active_light_and_dark_backgrounds_follow_preferences(self):
            self.publish()
            self.assertEqual(self.color(), b'\xff\x00\x00')
            self.interface.set_string('color-scheme', 'prefer-dark')
            self.publish()
            self.assertEqual(self.color(), b'\x00\x00\xff')
            self.background.set_string('picture-uri-dark', self.other.as_uri())
            self.publish()
            self.assertEqual(self.color(), b'\x00\xff\x00')
            self.background.set_string('picture-uri-dark', '')
            self.publish()
            self.assertEqual(self.color(), b'\xff\x00\x00')

        def test_identical_image_keeps_mtime_and_export_is_public(self):
            previous = os.umask(0o077)
            try:
                self.assertTrue(self.publish())
            finally:
                os.umask(previous)
            before = self.target.stat().st_mtime_ns
            self.assertFalse(self.publish())
            self.assertEqual(before, self.target.stat().st_mtime_ns)
            self.assertEqual(self.target.stat().st_mode & 0o777, 0o644)

        def test_missing_image_preserves_last_working_background(self):
            self.publish()
            before = self.target.read_bytes()
            self.background.set_string('picture-uri', (self.root / 'missing.png').as_uri())
            with self.assertRaises((ValueError, sync.GLib.Error)):
                self.publish()
            self.assertEqual(self.target.read_bytes(), before)
            self.assertEqual(list(self.target.parent.glob('.background-*')), [])

        def test_export_replaces_symlink_without_touching_its_target(self):
            outside = self.root / 'keep'
            outside.write_text('unchanged')
            self.target.symlink_to(outside)
            self.publish()
            self.assertFalse(self.target.is_symlink())
            self.assertEqual(outside.read_text(), 'unchanged')

        def test_solid_background_is_exported(self):
            self.background.set_string('picture-options', 'none')
            self.publish()
            self.assertEqual(self.color(), b'\x00\xff\x00')

        def test_xml_slideshow_exports_current_frame(self):
            document = ET.Element('background')
            start = ET.SubElement(document, 'starttime')
            for key, value in [('year','2020'), ('month','1'), ('day','1'), ('hour','0'), ('minute','0'), ('second','0')]:
                ET.SubElement(start, key).text = value
            static = ET.SubElement(document, 'static')
            ET.SubElement(static, 'duration').text = '86400.0'
            ET.SubElement(static, 'file').text = str(self.light)
            path = self.root / 'slideshow.xml'
            ET.ElementTree(document).write(path)
            self.background.set_string('picture-uri', path.as_uri())
            self.publish()
            self.assertEqual(self.color(), b'\xff\x00\x00')

        def test_live_watcher_reacts_without_restarting_or_sudo(self):
            code = '''
import importlib.util, sys
from pathlib import Path
spec = importlib.util.spec_from_file_location('sync', sys.argv[1])
sync = importlib.util.module_from_spec(spec); spec.loader.exec_module(sync)
sync.watch(Path(sys.argv[2]), sync.Gio.Settings.new('org.gnome.desktop.background'),
           sync.Gio.Settings.new('org.gnome.desktop.interface'), (64, 36))
'''
            process = subprocess.Popen([sys.executable, '-c', code, str(SOURCE), str(self.target)],
                                       stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
            def wait_for(color):
                deadline = time.monotonic() + 8
                while time.monotonic() < deadline:
                    if self.target.is_file() and self.color() == color:
                        return
                    if process.poll() is not None:
                        self.fail(process.stderr.read())
                    time.sleep(.05)
                self.fail('Live background update did not arrive')
            try:
                wait_for(b'\xff\x00\x00')
                self.background.set_string('picture-uri', self.other.as_uri())
                sync.Gio.Settings.sync()
                wait_for(b'\x00\xff\x00')
                self.interface.set_string('color-scheme', 'prefer-dark')
                sync.Gio.Settings.sync()
                wait_for(b'\x00\x00\xff')
                self.assertIsNone(process.poll())
            finally:
                process.terminate()
                process.communicate(timeout=5)

    suite = unittest.defaultTestLoader.loadTestsFromTestCase(BackgroundTests)
    if not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful():
        raise SystemExit(1)


if __name__ == '__main__':
    if '--worker' in sys.argv:
        worker()
    else:
        with tempfile.TemporaryDirectory(prefix='rice-background-check-') as temporary:
            home = Path(temporary) / "user's home"
            home.mkdir()
            runtime = Path(temporary) / 'runtime'
            runtime.mkdir(mode=0o700)
            env = {**os.environ, 'HOME': str(home), 'XDG_CONFIG_HOME': str(home / '.config'),
                   'XDG_DATA_HOME': str(home / '.local/share'), 'XDG_STATE_HOME': str(home / '.local/state'),
                   'XDG_RUNTIME_DIR': str(runtime), 'GSETTINGS_BACKEND': 'dconf', 'GIO_USE_VFS': 'local'}
            for key in ('DCONF_PROFILE', 'DBUS_SESSION_BUS_ADDRESS', 'DISPLAY', 'WAYLAND_DISPLAY'):
                env.pop(key, None)
            subprocess.run(['dbus-run-session', '--', sys.executable, __file__, '--worker'], env=env, check=True)
