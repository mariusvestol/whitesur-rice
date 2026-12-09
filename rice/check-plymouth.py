#!/usr/bin/env python3
"""Test boot-theme updates and recovery without sudo or touching /boot."""
import contextlib
import importlib.util
import io
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import install as desktop

spec = importlib.util.spec_from_file_location('boot', Path(__file__).parent / 'plymouth/install.py')
boot = importlib.util.module_from_spec(spec)
spec.loader.exec_module(boot)


class BootTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='rice-boot-test-')
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.themes = self.root / 'system themes'
        self.themes.mkdir()
        self.source = self.root / 'source'
        shutil.copytree(boot.SOURCE, self.source)
        self.plugin = self.root / 'plugin'
        self.plugin.mkdir()
        (self.plugin / 'script.so').touch()
        self.previous = str(self.themes / 'bgrt/bgrt.plymouth')
        self.selected = self.previous
        self.mode = 'manual'
        self.registered = {self.previous}
        self.commands = []
        self.fail_initramfs = False
        self.output = io.StringIO()
        self.stack = contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        self.stack.enter_context(contextlib.redirect_stdout(self.output))
        self.stack.enter_context(contextlib.redirect_stderr(self.output))
        self.stack.enter_context(mock.patch.object(boot, 'SOURCE', self.source))
        self.stack.enter_context(mock.patch.object(boot, 'THEME_ROOT', self.themes))
        self.stack.enter_context(mock.patch.object(boot, 'LOCK_FILE', self.root / 'lock'))
        self.stack.enter_context(mock.patch.object(boot.os, 'geteuid', return_value=0))
        self.stack.enter_context(mock.patch.object(boot, 'read_alternatives', side_effect=self.alternatives))
        self.stack.enter_context(mock.patch.object(boot.subprocess, 'check_output', return_value=str(self.plugin)))
        self.stack.enter_context(mock.patch.object(boot, 'run', side_effect=self.run_command))

    def alternatives(self):
        return self.selected, self.mode, self.registered.copy()

    def run_command(self, *args):
        self.commands.append(args)
        if args[0] == 'update-alternatives':
            if args[1] == '--install':
                self.registered.add(args[4])
            elif args[1] == '--set':
                self.selected, self.mode = args[3], 'manual'
            elif args[1] == '--remove':
                self.registered.remove(args[3])
            elif args[1] == '--auto':
                self.selected, self.mode = self.previous, 'auto'
        elif args[0] == 'update-initramfs' and self.fail_initramfs:
            raise subprocess.CalledProcessError(1, args)

    def path(self, variant):
        name = boot.THEMES[variant][0]
        return self.themes / name / (name + '.plymouth')

    def test_default_cli_selects_revolve_and_updates_boot_image(self):
        with mock.patch.object(sys, 'argv', ['install.py']):
            boot.main()
        self.assertEqual(self.selected, str(self.path('revolve')))
        self.assertEqual(self.mode, 'manual')
        self.assertTrue(self.path('mainframe').is_file())
        self.assertIn(('update-initramfs', '-u'), self.commands)
        self.assertTrue(boot.is_current())

    def test_unchanged_setup_needs_no_sudo_or_initramfs_rebuild(self):
        boot.install_themes()
        before = self.path('revolve').stat().st_mtime_ns
        self.commands.clear()
        with mock.patch.object(boot.os, 'geteuid', return_value=1000), \
                mock.patch.object(sys, 'argv', ['install.py', '--check']):
            boot.main()
        self.assertEqual(self.commands, [])
        boot.install_themes()
        self.assertEqual(self.commands, [])
        self.assertEqual(before, self.path('revolve').stat().st_mtime_ns)

    def test_changed_assets_are_reinstalled_and_rebuilt(self):
        boot.install_themes()
        (self.source / 'assets/revolve/logo-0.png').write_bytes(b'new image fixture')
        self.assertFalse(boot.is_current())
        self.commands.clear()
        boot.install_themes()
        self.assertEqual((self.path('revolve').parent / 'logo-0.png').read_bytes(), b'new image fixture')
        self.assertIn(('update-initramfs', '-u'), self.commands)
        self.assertTrue(boot.is_current())

    def test_other_selection_and_missing_registration_need_update(self):
        boot.install_themes('mainframe')
        self.assertFalse(boot.is_current())
        self.assertTrue(boot.is_current('mainframe'))
        boot.install_themes()
        self.assertEqual(self.selected, str(self.path('revolve')))
        self.mode = 'auto'
        self.assertFalse(boot.is_current())
        self.mode = 'manual'
        self.registered.remove(str(self.path('mainframe')))
        self.assertFalse(boot.is_current())

    def test_check_reports_update_without_mutation(self):
        with mock.patch.object(sys, 'argv', ['install.py', '--check']), self.assertRaises(SystemExit) as exit:
            boot.main()
        self.assertEqual(exit.exception.code, 1)
        self.assertEqual(list(self.themes.iterdir()), [])
        self.assertEqual(self.commands, [])

    def test_removed_assets_and_symlinks_need_repair(self):
        boot.install_themes()
        image = self.path('revolve').parent / 'logo-0.png'
        image.unlink()
        self.assertFalse(boot.is_current())
        image.symlink_to(self.source / 'assets/revolve/logo-0.png')
        self.assertFalse(boot.is_current())

    def test_initramfs_failure_restores_previous_files_and_theme(self):
        boot.install_themes('mainframe')
        original = (self.path('revolve').parent / 'logo-0.png').read_bytes()
        (self.source / 'assets/revolve/logo-0.png').write_bytes(b'new image fixture')
        self.fail_initramfs = True
        with self.assertRaises(subprocess.CalledProcessError):
            boot.install_themes()
        self.assertEqual(self.selected, str(self.path('mainframe')))
        self.assertEqual((self.path('revolve').parent / 'logo-0.png').read_bytes(), original)
        self.assertEqual(len(self.registered), 3)

    def test_failed_first_install_removes_new_registrations(self):
        self.mode = 'auto'
        self.fail_initramfs = True
        with self.assertRaises(subprocess.CalledProcessError):
            boot.install_themes()
        self.assertEqual(self.alternatives(), (self.previous, 'auto', {self.previous}))
        self.assertEqual(list(self.themes.iterdir()), [])

    def test_unmanaged_theme_is_preserved(self):
        target = self.path('mainframe')
        target.parent.mkdir()
        target.write_text('personal theme')
        with self.assertRaises(ValueError):
            boot.install_themes()
        self.assertEqual(target.read_text(), 'personal theme')
        self.assertFalse(self.path('revolve').exists())
        self.assertEqual(self.commands, [])

    def test_register_only_preserves_selected_theme(self):
        with mock.patch.object(sys, 'argv', ['install.py', '--register-only']):
            boot.main()
        self.assertEqual(self.selected, self.previous)
        self.assertNotIn(('update-initramfs', '-u'), self.commands)
        self.assertTrue(self.path('revolve').is_file())


class DesktopIntegrationTests(unittest.TestCase):
    def test_current_boot_setup_skips_sudo(self):
        with mock.patch.object(desktop.subprocess, 'run', return_value=subprocess.CompletedProcess([], 0)) as run:
            desktop.install_boot()
        self.assertEqual(len(run.call_args_list), 1)
        self.assertEqual(run.call_args.args[0][-1], '--check')

    def test_missing_boot_setup_installs_default_with_sudo(self):
        with mock.patch.object(desktop.subprocess, 'run', side_effect=[subprocess.CompletedProcess([], 1),
                                                                    subprocess.CompletedProcess([], 0)]) as run:
            desktop.install_boot()
        command = run.call_args.args[0]
        self.assertEqual(command[:2], ['sudo', 'python3'])
        self.assertTrue(command[2].endswith('/rice/plymouth/install.py'))
        self.assertTrue(run.call_args.kwargs['check'])

    def test_unexpected_check_failure_stops_before_sudo(self):
        with mock.patch.object(desktop.subprocess, 'run', return_value=subprocess.CompletedProcess([], 2)) as run, \
                self.assertRaises(subprocess.CalledProcessError):
            desktop.install_boot()
        self.assertEqual(len(run.call_args_list), 1)


if __name__ == '__main__':
    unittest.main(verbosity=2)
