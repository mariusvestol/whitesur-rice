#!/usr/bin/env python3
"""Exercise GDM resource packaging and reversible selection in temporary paths."""
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest import mock

import gdm
import install as desktop


class GdmTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='rice-gdm-test-')
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name) / "user's home"
        self.root.mkdir()
        backgrounds = mock.patch.object(gdm, 'BACKGROUNDS', self.root / 'shared-backgrounds')
        backgrounds.start()
        self.addCleanup(backgrounds.stop)
        self.theme = self.root / 'shell'
        self.theme.mkdir()
        (self.theme / 'gnome-shell.css').write_text(
            '#lockDialogGroup { background-image: url("assets/background.png"); }\n'
            '.login-dialog { color: white; }\n')
        self.resource = self.root / 'theme.gresource'
        gdm.build(self.theme, self.resource)
        self.vendor = self.root / 'Yaru.gresource'
        self.vendor.write_bytes(b'original vendor theme')
        self.target = self.root / 'system/rice.gresource'
        self.state = self.root / 'state/gdm.json'
        self.choice = {'name': 'gdm-theme.gresource', 'link': str(self.root / 'gdm-theme.gresource'),
                       'value': str(self.vendor), 'mode': 'auto', 'registered': [str(self.vendor)]}
        self.commands = []
        self.fail_selection = False
        self.stack = contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        self.stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
        self.stack.enter_context(mock.patch.object(gdm, 'TARGET', self.target))
        self.stack.enter_context(mock.patch.object(gdm, 'STATE', self.state))
        self.stack.enter_context(mock.patch.object(gdm, 'LOCK', self.root / 'lock'))
        self.stack.enter_context(mock.patch.object(gdm.os, 'geteuid', return_value=0))
        self.stack.enter_context(mock.patch.object(gdm, 'alternatives', side_effect=lambda: {
            **self.choice, 'registered': self.choice['registered'][:]}))
        self.real_run = subprocess.run
        self.stack.enter_context(mock.patch.object(gdm.subprocess, 'run', side_effect=self.run_command))

    def run_command(self, args, **kwargs):
        if args[0] != 'update-alternatives':
            return self.real_run(args, **kwargs)
        self.commands.append(args)
        if args[1] == '--install':
            if args[4] not in self.choice['registered']:
                self.choice['registered'].append(args[4])
        elif args[1] == '--set':
            if args[3] == str(self.target) and self.fail_selection:
                raise subprocess.CalledProcessError(1, args)
            self.choice.update(value=args[3], mode='manual')
        elif args[1] == '--auto':
            self.choice.update(value=str(self.vendor), mode='auto')
        elif args[1] == '--remove':
            self.choice['registered'].remove(args[3])
        return subprocess.CompletedProcess(args, 0)

    def test_resource_contains_background_and_all_css_assets(self):
        gdm.validate(self.resource)
        image = subprocess.check_output(['gresource', 'extract', str(self.resource),
                                         gdm.PREFIX + 'assets/background.png'])
        self.assertEqual(image, (gdm.SOURCE / 'wallpapers/WhiteSur-nord-dark.png').read_bytes())
        css = subprocess.check_output(['gresource', 'extract', str(self.resource),
                                       gdm.PREFIX + 'gdm.css'], text=True)
        self.assertIn(gdm.wallpaper(os.getuid()).as_uri(), css)
        self.assertIn('WhiteSur Rice login screen', css)
        before = self.resource.stat().st_mtime_ns
        gdm.build(self.theme, self.resource)
        self.assertEqual(before, self.resource.stat().st_mtime_ns)

    def test_missing_asset_does_not_replace_previous_resource(self):
        before = self.resource.read_bytes()
        with (self.theme / 'gnome-shell.css').open('a') as css:
            css.write('.button { background-image: url("missing.png"); }')
        with self.assertRaises(ValueError):
            gdm.build(self.theme, self.resource)
        self.assertEqual(self.resource.read_bytes(), before)

    def test_install_selects_separate_resource_and_preserves_vendor(self):
        self.assertFalse(gdm.current(self.resource))
        gdm.install(self.resource)
        self.assertTrue(gdm.current(self.resource))
        self.assertEqual(self.choice['mode'], 'manual')
        self.assertEqual(self.vendor.read_bytes(), b'original vendor theme')
        self.assertEqual(json.loads(self.state.read_text())['previous']['value'], str(self.vendor))
        self.assertEqual(self.target.stat().st_mode & 0o777, 0o644)
        self.assertTrue(all(command[0] == 'update-alternatives' for command in self.commands))

    def test_unchanged_install_does_not_write_or_change_selection(self):
        gdm.install(self.resource)
        before = self.target.stat().st_mtime_ns
        self.commands.clear()
        gdm.install(self.resource)
        self.assertEqual(self.commands, [])
        self.assertEqual(self.target.stat().st_mtime_ns, before)

    def test_shared_background_is_user_owned_and_not_replaced_on_update(self):
        gdm.install(self.resource)
        picture = gdm.wallpaper(os.getuid())
        self.assertEqual(picture.parent.stat().st_uid, os.getuid())
        self.assertEqual(picture.stat().st_uid, os.getuid())
        picture.write_bytes(b'user-selected picture')
        with (self.theme / 'gnome-shell.css').open('a') as css:
            css.write('.login-dialog { font-size: 12pt; }')
        gdm.build(self.theme, self.resource)
        gdm.install(self.resource)
        self.assertEqual(picture.read_bytes(), b'user-selected picture')
        # A root update must never follow a user-controlled image symlink.
        outside = self.root / 'protected'
        outside.write_text('keep')
        picture.unlink()
        picture.symlink_to(outside)
        gdm.prepare_background(os.getuid(), self.resource)
        self.assertEqual(outside.read_text(), 'keep')

    def test_gdm_can_read_resources_with_restrictive_install_umask(self):
        previous = os.umask(0o077)
        try:
            gdm.install(self.resource)
        finally:
            os.umask(previous)
        for directory in (self.target.parent.parent, self.target.parent, self.state.parent):
            self.assertEqual(directory.stat().st_mode & 0o777, 0o755)
        self.assertEqual(self.target.stat().st_mode & 0o777, 0o644)
        self.assertTrue(gdm.current(self.resource))
        self.target.chmod(0o600)
        self.assertFalse(gdm.current(self.resource))

    def test_update_keeps_initial_restore_target(self):
        gdm.install(self.resource)
        initial = self.state.read_bytes()
        with (self.theme / 'gnome-shell.css').open('a') as css:
            css.write('.login-dialog { font-size: 12pt; }')
        gdm.build(self.theme, self.resource)
        self.assertFalse(gdm.current(self.resource))
        gdm.install(self.resource)
        self.assertTrue(gdm.current(self.resource))
        self.assertEqual(self.state.read_bytes(), initial)

    def test_failed_activation_restores_previous_theme(self):
        self.fail_selection = True
        with self.assertRaises(subprocess.CalledProcessError):
            gdm.install(self.resource)
        self.assertEqual(self.choice['value'], str(self.vendor))
        self.assertEqual(self.choice['mode'], 'auto')
        self.assertFalse(self.target.exists())
        self.assertFalse(self.state.exists())
        self.assertEqual(self.choice['registered'], [str(self.vendor)])

    def test_restore_returns_to_original_mode_and_preserves_vendor(self):
        gdm.install(self.resource)
        gdm.restore()
        self.assertEqual(self.choice['value'], str(self.vendor))
        self.assertEqual(self.choice['mode'], 'auto')
        self.assertFalse(self.target.exists())
        self.assertFalse(self.state.exists())
        self.assertEqual(self.vendor.read_bytes(), b'original vendor theme')

    def test_unmanaged_target_is_not_overwritten(self):
        self.target.parent.mkdir()
        self.target.write_bytes(b'personal theme')
        with self.assertRaises(ValueError):
            gdm.install(self.resource)
        self.assertEqual(self.target.read_bytes(), b'personal theme')
        self.assertEqual(self.commands, [])


class DesktopIntegrationTests(unittest.TestCase):
    def test_only_changed_login_theme_requests_sudo(self):
        for changed in (False, True):
            with mock.patch.object(gdm, 'build'), mock.patch.object(gdm, 'current', return_value=not changed), \
                    mock.patch.object(desktop, 'replace'), \
                    mock.patch.object(desktop.subprocess, 'run', return_value=subprocess.CompletedProcess([], 0)) as run:
                desktop.install_login()
            sudo_calls = [call.args[0] for call in run.call_args_list if call.args[0][0] == 'sudo']
            self.assertEqual(len(sudo_calls), int(changed))
            if changed:
                self.assertEqual(sudo_calls[0][:2], ['sudo', 'python3'])
                self.assertIn('--install', sudo_calls[0])

    def test_missing_sudo_auth_reports_ready_but_inactive(self):
        with mock.patch.object(gdm, 'build'), mock.patch.object(gdm, 'current', return_value=False), \
                mock.patch.object(desktop.subprocess, 'run', return_value=subprocess.CompletedProcess([], 1)), \
                self.assertRaisesRegex(SystemExit, 'klargjort, men ikke aktivert'):
            desktop.install_login()


if __name__ == '__main__':
    unittest.main(verbosity=2)
