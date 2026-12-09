#!/usr/bin/env python3
"""Check browser integration with disposable profiles; never open the user's Chrome."""
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import chrome
import install as installer


class ChromeTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix='rice-chrome-')
        self.addCleanup(self.temporary.cleanup)
        self.home = Path(self.temporary.name) / "user's home $test %space"
        self.home.mkdir()
        self.environment = mock.patch.dict(os.environ, {
            'HOME': str(self.home), 'XDG_CONFIG_HOME': str(self.home / '.config'),
            'XDG_DATA_HOME': str(self.home / '.local/share'),
            'XDG_STATE_HOME': str(self.home / '.local/state'),
            'CHROME_CONFIG_HOME': '', 'CHROME_USER_DATA_DIR': '',
            'XDG_CURRENT_DESKTOP': 'ubuntu:GNOME', 'DISPLAY': ':99',
        })
        self.environment.start()
        self.addCleanup(self.environment.stop)
        self.root = chrome.user_data_dir()
        self.backup = self.home / 'backups'
        self.output = io.StringIO()
        for redirect in (contextlib.redirect_stdout(self.output), contextlib.redirect_stderr(self.output)):
            redirect.__enter__()
            self.addCleanup(redirect.__exit__, None, None, None)

    def profile(self, name='Default', data=None):
        path = self.root / name / 'Preferences'
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data if data is not None else {
            'extensions': {'theme': {'id': 'user_color_theme_id', 'system_theme': 0},
                           'settings': {'keep-extension': {'enabled': True}}},
            'browser': {'theme': {'user_color2': -806210, 'is_grayscale2': True,
                                  'color_scheme2': 2, 'color_scheme': 2}, 'other': 'keep'},
            'session': {'restore_on_startup': 1}, 'keep': ['unrelated', 42],
        }))
        return path

    def test_profiles_preserve_unrelated_data_and_private_backup(self):
        for name in ('Default', 'Profile 2'):
            path = self.profile(name)
            original = path.read_bytes()
            before = json.loads(original)
            chrome.configure(self.root, self.backup)
            after = json.loads(path.read_bytes())
            self.assertEqual(after['extensions']['theme'], {'id': '', 'system_theme': 1})
            self.assertFalse(after['browser']['custom_chrome_frame'])
            self.assertEqual(after['browser']['theme']['color_scheme2'], 0)
            self.assertEqual(after['browser']['theme']['color_scheme'], 0)
            for key in ('keep', 'session'):
                self.assertEqual(after[key], before[key])
            self.assertEqual(after['extensions']['settings'], before['extensions']['settings'])
            self.assertEqual(after['browser']['other'], 'keep')
            saved = self.backup / name / 'Preferences'
            self.assertEqual(saved.read_bytes(), original)
            self.assertEqual(saved.stat().st_mode & 0o777, 0o600)

    def test_repeated_setup_does_not_rewrite_or_backup(self):
        path = self.profile()
        chrome.configure(self.root, self.backup)
        before = path.stat().st_mtime_ns
        chrome.configure(self.root, self.home / 'second-backup')
        self.assertEqual(before, path.stat().st_mtime_ns)
        self.assertFalse((self.home / 'second-backup').exists())

    def test_first_start_seeds_default_profile(self):
        chrome.configure(self.root, self.backup)
        path = self.root / 'Default/Preferences'
        self.assertEqual(json.loads(path.read_text())['extensions']['theme']['system_theme'], 1)
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.assertFalse(self.backup.exists())

    def test_live_or_stale_lock_leaves_all_profiles_untouched(self):
        path = self.profile()
        original = path.read_bytes()
        for name in ('SingletonLock', 'SingletonSocket'):
            lock = self.root / name
            lock.symlink_to('nonexistent-target')
            chrome.configure(self.root, self.backup)
            self.assertEqual(path.read_bytes(), original)
            self.assertFalse(self.backup.exists())
            lock.unlink()

    def test_browser_starting_during_update_defers_write(self):
        path = self.profile()
        original = path.read_bytes()
        with mock.patch.object(chrome, 'busy', side_effect=[False, False, True]):
            chrome.configure(self.root, self.backup)
        self.assertEqual(path.read_bytes(), original)
        self.assertFalse(self.backup.exists())
        self.assertEqual(list(path.parent.glob('.rice-preferences-*')), [])

    def test_corrupt_or_unexpected_profile_does_not_block_other_profiles(self):
        broken = self.profile()
        broken.write_text('{broken json')
        strange = self.profile('Profile 2', {'browser': 'not a dictionary'})
        original = strange.read_bytes()
        good = self.profile('Profile 3')
        chrome.configure(self.root, self.backup)
        self.assertEqual(broken.read_text(), '{broken json')
        self.assertEqual(strange.read_bytes(), original)
        self.assertEqual(json.loads(good.read_text())['extensions']['theme']['system_theme'], 1)

    def test_symlink_preferences_and_guest_profiles_are_preserved(self):
        path = self.profile()
        outside = self.home / 'outside'
        path.rename(outside)
        original = outside.read_bytes()
        path.symlink_to(outside)
        guest = self.profile('Guest Profile')
        guest_before = guest.read_bytes()
        chrome.configure(self.root, self.backup)
        self.assertEqual(outside.read_bytes(), original)
        self.assertTrue(path.is_symlink())
        self.assertEqual(guest.read_bytes(), guest_before)

    def test_launch_preserves_arguments_and_skips_custom_user_data_dir(self):
        argv = ['helper', '--launch', '/usr/bin/google-chrome-stable', '--incognito',
                '--user-data-dir=/tmp/custom profile', 'https://example.com/a?b=x&c=y']
        with mock.patch.object(sys, 'argv', argv), mock.patch.object(chrome.os, 'execv') as launch, \
                mock.patch.object(chrome, 'configure') as configure:
            chrome.main()
        configure.assert_not_called()
        launch.assert_called_once_with(argv[2], argv[2:])

    def test_default_launch_configures_then_executes_chrome(self):
        argv = ['helper', '--launch', '/usr/bin/google-chrome-stable', '--incognito', 'https://example.com']
        events = []
        with mock.patch.object(sys, 'argv', argv), \
                mock.patch.object(chrome, 'configure', side_effect=lambda: events.append('configure')), \
                mock.patch.object(chrome.os, 'execv', side_effect=lambda *args: events.append(args)):
            chrome.main()
        self.assertEqual(events, ['configure', (argv[2], [argv[2], '--ozone-platform=x11', *argv[3:]])])

    def test_frame_selection_matches_reference_on_both_gnome_sessions(self):
        for session in ['x11', 'wayland']:
            with mock.patch.dict(os.environ, {'XDG_SESSION_TYPE': session}):
                args = ['/usr/bin/slack', '--ozone-platform=wayland', '--ozone-platform-hint', 'auto',
                        '--ozone-platform', 'wayland', 'slack://open?team=example', '--', '--ozone-platform=keep']
                self.assertEqual(chrome.frame_arguments(args), [
                    '/usr/bin/slack', '--ozone-platform=x11', 'slack://open?team=example',
                    '--', '--ozone-platform=keep'])
        for environment in [{'DISPLAY': ''}, {'XDG_CURRENT_DESKTOP': 'KDE'}]:
            with mock.patch.dict(os.environ, environment):
                self.assertEqual(chrome.frame_arguments(args), args)

    def test_slack_launch_never_reads_chrome_preferences(self):
        args = ['helper', '--launch-app', '/usr/bin/slack', 'slack://open?team=example']
        with mock.patch.object(sys, 'argv', args), mock.patch.object(chrome.os, 'execv') as launch, \
                mock.patch.object(chrome, 'configure') as configure:
            chrome.main()
        configure.assert_not_called()
        launch.assert_called_once_with(args[2], [args[2], '--ozone-platform=x11', args[3]])

    def test_installer_repairs_both_launchers_and_is_idempotent(self):
        source = self.home / 'system-applications'
        source.mkdir()
        for name in ['google-chrome', 'slack']:
            (source / (name + '.desktop')).write_text(
                f'[Desktop Entry]\nType=Application\nName={name}\nExec=/usr/bin/{name} %U\n')
        data = self.home / '.local/share'
        target = data / 'applications/slack.desktop'
        target.parent.mkdir(parents=True)
        target.write_text('old Slack launcher\n')
        with mock.patch.object(installer, 'DATA', data), mock.patch.object(chrome, 'configure'):
            installer.install_chrome(self.backup, source)
            self.assertIn('--launch /usr/bin/google-chrome %U', (target.parent / 'google-chrome.desktop').read_text())
            self.assertIn('--launch-slack /usr/bin/slack %U', target.read_text())
            self.assertEqual((self.backup / target.relative_to(target.anchor)).read_text(), 'old Slack launcher\n')
            stamp = target.stat().st_mtime_ns
            installer.install_chrome(self.home / 'unchanged', source)
            self.assertEqual(target.stat().st_mtime_ns, stamp)
            self.assertFalse((self.home / 'unchanged').exists())

    def slack_profile(self, data=None):
        path = self.home / '.config/Slack/storage/root-state.json'
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data if data is not None else {
            'settings': {'systemThemeSyncEnabled': False, 'userTheme': 'light',
                         'userChoices': {'systemThemeSyncEnabled': False, 'zoomLevel': 2},
                         'slackDefaults': {'systemThemeSyncEnabled': False},
                         'itPolicy': {'useHwAcceleration': False}},
            'workspaces': {'fixture': {'keep': 'workspace data'}},
            'webapp': {'teams': {'fixture': {'theme': {'color': '#123456'}}}},
            '_persist': {'version': 1, 'rehydrated': True},
        }))
        return path

    def test_slack_system_mode_preserves_all_other_data_and_private_backup(self):
        path = self.slack_profile()
        original = path.read_bytes()
        self.assertTrue(chrome.configure_slack(backup_root=self.backup))
        expected = json.loads(original)
        expected['settings']['systemThemeSyncEnabled'] = True
        expected['settings']['userChoices']['systemThemeSyncEnabled'] = True
        self.assertEqual(json.loads(path.read_text()), expected)
        self.assertEqual((self.backup / path.name).read_bytes(), original)
        self.assertEqual((self.backup / path.name).stat().st_mode & 0o777, 0o600)
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        stamp = path.stat().st_mtime_ns
        self.assertFalse(chrome.configure_slack(backup_root=self.home / 'again'))
        self.assertEqual(path.stat().st_mtime_ns, stamp)
        self.assertFalse((self.home / 'again').exists())

    def test_slack_first_launch_and_old_settings_without_user_choices(self):
        root = self.home / '.config/Slack'
        self.assertTrue(chrome.configure_slack())
        path = root / 'storage/root-state.json'
        self.assertEqual(json.loads(path.read_text()), {'settings': {
            'systemThemeSyncEnabled': True, 'userChoices': {'systemThemeSyncEnabled': True}}})
        path.write_text(json.dumps({'settings': {'userTheme': 'dark', 'zoomLevel': 1}}))
        self.assertTrue(chrome.configure_slack(backup_root=self.backup))
        settings = json.loads(path.read_text())['settings']
        self.assertEqual(settings['userTheme'], 'dark')
        self.assertEqual(settings['zoomLevel'], 1)
        self.assertTrue(settings['userChoices']['systemThemeSyncEnabled'])

    def test_slack_open_stale_or_foreign_profile_locks_are_preserved(self):
        path = self.slack_profile()
        original = path.read_bytes()
        for name in ['SingletonLock', 'SingletonSocket']:
            lock = path.parent.parent / name
            lock.symlink_to(self.home / 'missing-or-foreign-lock')
            self.assertFalse(chrome.configure_slack(backup_root=self.backup))
            self.assertEqual(path.read_bytes(), original)
            lock.unlink()
        self.assertFalse(self.backup.exists())

    def test_slack_concurrent_write_or_start_is_not_overwritten(self):
        path = self.slack_profile()
        original = path.read_bytes()
        real_dump = json.dump
        def changed(*args, **kwargs):
            real_dump(*args, **kwargs)
            path.write_text('{"changed-by-slack":true}')
        with mock.patch.object(chrome.json, 'dump', side_effect=changed):
            self.assertFalse(chrome.configure_slack(backup_root=self.backup))
        self.assertEqual(path.read_text(), '{"changed-by-slack":true}')
        path.write_bytes(original)
        with mock.patch.object(chrome, 'busy', side_effect=[False, False, True]):
            self.assertFalse(chrome.configure_slack(backup_root=self.backup))
        self.assertEqual(path.read_bytes(), original)
        self.assertFalse(self.backup.exists())
        self.assertEqual(list(path.parent.glob('.rice-slack-*')), [])

    def test_slack_bad_json_schema_symlink_and_policy_are_preserved(self):
        path = self.slack_profile()
        for content in ['{bad json', '[]', '{"settings":[]}', '{"settings":{"userChoices":[]}}',
                        '{"settings":{"itPolicy":{"systemThemeSyncEnabled":false}}}']:
            path.write_text(content)
            self.assertFalse(chrome.configure_slack(backup_root=self.backup))
            self.assertEqual(path.read_text(), content)
        outside = self.home / 'outside-slack-state'
        path.rename(outside)
        path.symlink_to(outside)
        self.assertFalse(chrome.configure_slack(backup_root=self.backup))
        self.assertTrue(path.is_symlink())
        self.assertFalse(self.backup.exists())

    def test_slack_launch_configures_only_slack_before_starting(self):
        argv = ['helper', '--launch-slack', '/usr/bin/slack', 'slack://open?team=fixture']
        events = []
        with mock.patch.object(sys, 'argv', argv), \
             mock.patch.object(chrome, 'configure') as configure_chrome, \
             mock.patch.object(chrome, 'configure_slack', side_effect=lambda: events.append('slack')), \
             mock.patch.object(chrome.os, 'execv', side_effect=lambda *args: events.append(args)):
            chrome.main()
        configure_chrome.assert_not_called()
        self.assertEqual(events, ['slack', (argv[2], [argv[2], '--ozone-platform=x11', argv[3]])])
        argv.insert(3, '--user-data-dir=/tmp/isolated-slack')
        with mock.patch.object(sys, 'argv', argv), mock.patch.object(chrome, 'configure_slack') as configure, \
             mock.patch.object(chrome.os, 'execv') as launch:
            chrome.main()
        configure.assert_not_called()
        launch.assert_called_once_with(argv[2], argv[2:])

    def test_desktop_entry_launches_with_special_paths_and_preserves_actions(self):
        helper = self.home / 'helper.py'
        log = self.home / 'argv.json'
        helper.write_text('import json, os, sys\nfrom pathlib import Path\n'
                          "Path(os.environ['RICE_TEST_ARGV']).write_text(json.dumps(sys.argv[1:]))\n")
        original = ('[Desktop Entry]\nType=Application\nName=Chrome fixture\n'
                    'Exec=/usr/bin/google-chrome-stable %U\nStartupWMClass=google-chrome\n'
                    'Actions=incognito;\n[Desktop Action incognito]\nName=Incognito\n'
                    'Exec=/usr/bin/google-chrome-stable --incognito\n')
        desktop = self.home / 'google-chrome.desktop'
        desktop.write_text(chrome.desktop_entry(original, helper))
        subprocess.run(['desktop-file-validate', str(desktop)], check=True)
        # Use the real GLib desktop parser instead of shell approximations of
        # Exec quoting. No actual browser or user's D-Bus session is involved.
        code = '''
import json, os, sys, time
from pathlib import Path
from gi.repository import Gio
desktop = Gio.DesktopAppInfo.new_from_filename(sys.argv[1])
assert desktop.get_startup_wm_class() == 'google-chrome'
desktop.launch_uris(['https://example.com/a?b=x&c=y'], None)
log = Path(os.environ['RICE_TEST_ARGV'])
for _ in range(100):
    if log.exists(): break
    time.sleep(.02)
assert json.loads(log.read_text()) == ['--launch', '/usr/bin/google-chrome-stable', 'https://example.com/a?b=x&c=y']
log.unlink()
desktop.launch_action('incognito', None)
for _ in range(100):
    if log.exists(): break
    time.sleep(.02)
assert json.loads(log.read_text()) == ['--launch', '/usr/bin/google-chrome-stable', '--incognito']
'''
        subprocess.run(['dbus-run-session', '--', '/usr/bin/python3', '-c', code, str(desktop)],
                       env={**os.environ, 'RICE_TEST_ARGV': str(log)}, check=True,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE)


if __name__ == '__main__':
    unittest.main()
