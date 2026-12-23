#!/usr/bin/env python3
"""Test Shell extension deployment and Bluetooth repair in an isolated session."""
import contextlib
import io
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import audio
import install as desktop


class ShellExtensionTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(dir=Path.home())
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.source = self.root / 'rice/extensions' / desktop.MICROPHONE
        shutil.copytree(Path(__file__).parent / 'extensions' / desktop.MICROPHONE, self.source)
        self.data = self.root / 'data'
        self.target = self.data / 'gnome-shell/extensions' / desktop.MICROPHONE
        self.settings = desktop.Gio.Settings.new('org.gnome.shell')
        self.settings.set_strv('enabled-extensions', ['keep@example.com'])
        self.settings.set_strv('disabled-extensions', [desktop.MICROPHONE, 'disabled@example.com'])
        self.settings.set_boolean('disable-user-extensions', False)
        desktop.Gio.Settings.sync()
        real_output = subprocess.check_output
        real_run = subprocess.run
        def output(command, **kwargs):
            return 'GNOME Shell 46.0\n' if command[0] == 'gnome-shell' else real_output(command, **kwargs)
        def run(command, **kwargs):
            if command[0] == 'gnome-extensions':
                return subprocess.CompletedProcess(command, 0, 'State: ACTIVE\n', '')
            return real_run(command, **kwargs)
        self.stack = contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        self.stack.enter_context(mock.patch.object(desktop, 'REPO', self.root))
        self.stack.enter_context(mock.patch.object(desktop, 'DATA', self.data))
        self.stack.enter_context(mock.patch.object(desktop.subprocess, 'check_output', side_effect=output))
        self.stack.enter_context(mock.patch.object(desktop.subprocess, 'run', side_effect=run))
        self.stack.enter_context(mock.patch.object(desktop.shutil, 'which', return_value='/usr/bin/pw-metadata'))

    def install(self, name):
        desktop.install_extension(desktop.MICROPHONE, self.root / name)

    def test_blur_uses_shell_controls_and_preserves_popup_settings(self):
        schemas = self.data / 'gnome-shell/extensions/blur-my-shell@aunetx/schemas'
        schemas.mkdir(parents=True)
        path = '/org/gnome/shell/extensions/blur-my-shell/popup/'
        source = schemas / 'popup.gschema.xml'
        for supported in (False, True):
            key = ('<key name="preserve-shell-theme" type="b"><default>false</default></key>'
                   if supported else '')
            source.write_text(f'''<schemalist>
                <schema id="{desktop.BLUR_POPUP_SCHEMA}" path="{path}">
                    <key name="static-blur" type="b"><default>false</default></key>
                    {key}
                </schema>
            </schemalist>''')
            subprocess.run(['glib-compile-schemas', '--strict', schemas], check=True)
            if not supported:
                desktop.use_shell_popup_theme(self.root / 'old-version')
                self.assertFalse((self.root / 'old-version').exists())
        subprocess.run(['dconf', 'write', path + 'static-blur', 'true'], check=True)
        before = subprocess.check_output(['dconf', 'dump', path])
        desktop.use_shell_popup_theme(self.root / 'backup')
        self.assertEqual((self.root / 'backup/gnome/popup.dconf').read_bytes(), before)
        for name in ('static-blur', 'preserve-shell-theme'):
            self.assertEqual(subprocess.check_output(['dconf', 'read', path + name]).strip(), b'true')
        desktop.use_shell_popup_theme(self.root / 'again')
        self.assertFalse((self.root / 'again').exists())

    def test_install_enable_backup_repeat_and_source_update(self):
        before = subprocess.check_output(['dconf', 'dump', '/org/gnome/shell/'])
        self.install('backup')
        self.assertTrue(desktop.same_files(self.source, self.target))
        self.assertEqual(self.settings.get_strv('enabled-extensions'), ['keep@example.com', desktop.MICROPHONE])
        self.assertEqual(self.settings.get_strv('disabled-extensions'), ['disabled@example.com'])
        self.assertEqual((self.root / 'backup/gnome/microphone-extensions.dconf').read_bytes(), before)
        original = (self.target / 'extension.js').read_bytes()
        mtime = (self.target / 'extension.js').stat().st_mtime_ns
        self.install('repeat')
        self.assertFalse((self.root / 'repeat').exists())
        self.assertEqual((self.target / 'extension.js').stat().st_mtime_ns, mtime)
        (self.source / 'extension.js').write_bytes(original + b'\n// updated fixture\n')
        self.install('update')
        self.assertTrue(desktop.same_files(self.source, self.target))
        saved = self.root / 'update' / self.target.relative_to(self.target.anchor) / 'extension.js'
        self.assertEqual(saved.read_bytes(), original)

    def test_shell_integrations_coexist_on_install_and_repeat(self):
        source = self.source.parent / desktop.SWITCHER
        shutil.copytree(Path(__file__).parent / 'extensions' / desktop.SWITCHER, source)
        music = self.source.parent / desktop.MUSIC
        shutil.copytree(Path(__file__).parent / 'extensions' / desktop.MUSIC, music)
        motion = self.source.parent / desktop.MOTION
        shutil.copytree(Path(__file__).parent / 'extensions' / desktop.MOTION, motion)
        self.settings.set_strv('disabled-extensions', [desktop.SWITCHER, 'disabled@example.com'])
        with mock.patch.object(audio, 'repair_bluetooth'):
            desktop.install_shell_integrations(self.root / 'backup')
            desktop.install_shell_integrations(self.root / 'repeat')
        target = self.target.parent / desktop.SWITCHER
        for variant in ('light', 'dark'):
            sheet = (target / f'stylesheet-{variant}.css').read_text()
            self.assertIn('.switcher-list .item-box', sheet)
            if variant == 'light':
                self.assertIn('.bms-popup-surface-light .osd-window {', sheet)
                self.assertIn('.bms-popup-surface-light .osd-window .level {', sheet)
            else:
                self.assertNotIn('.bms-popup-surface-light', sheet)
        self.assertTrue(desktop.same_files(source, target))
        installed = self.target.parent / desktop.MUSIC
        self.assertTrue((installed / 'icons/music-play-symbolic.svg').is_file())
        schemas = desktop.Gio.SettingsSchemaSource.new_from_directory(
            str(installed / 'schemas'), None, False)
        schema = schemas.lookup('org.gnome.shell.extensions.whitesur-music', False)
        self.assertEqual(schema.get_path(), '/org/gnome/Music/Mod/')
        self.assertFalse((music / 'schemas/gschemas.compiled').exists())
        self.assertEqual(self.settings.get_strv('enabled-extensions'),
                         ['keep@example.com', desktop.MICROPHONE, desktop.SWITCHER,
                          desktop.MUSIC, desktop.MOTION])
        self.assertEqual(self.settings.get_strv('disabled-extensions'), ['disabled@example.com'])
        self.assertFalse((self.root / 'repeat').exists())

    def test_global_extension_switch_is_preserved(self):
        self.settings.set_boolean('disable-user-extensions', True)
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.install('backup')
        self.assertTrue(self.settings.get_boolean('disable-user-extensions'))
        self.assertIn('globalt', output.getvalue())

    def test_unsupported_gnome_does_not_install_or_change_settings(self):
        with mock.patch.object(desktop.subprocess, 'check_output', return_value='GNOME Shell 47.0\n'):
            self.install('backup')
        self.assertFalse(self.target.exists())
        self.assertFalse((self.root / 'backup').exists())
        self.assertEqual(self.settings.get_strv('enabled-extensions'), ['keep@example.com'])

    def test_missing_dependency_fails_before_installation(self):
        with mock.patch.object(desktop.shutil, 'which', return_value=None), self.assertRaisesRegex(RuntimeError, 'pipewire-bin'):
            self.install('backup')
        self.assertFalse(self.target.exists())

    def test_symlinked_extension_is_backed_up_without_modifying_its_source(self):
        self.target.parent.mkdir(parents=True)
        other = self.root / 'personal-source'
        shutil.copytree(self.source, other)
        self.target.symlink_to(other)
        self.install('backup')
        self.assertFalse(self.target.is_symlink())
        self.assertTrue(desktop.same_files(self.source, other))
        saved = self.root / 'backup' / self.target.relative_to(self.target.anchor)
        self.assertTrue(saved.is_symlink())
        self.assertEqual(saved.readlink(), other)


class BluetoothTests(unittest.TestCase):
    path = '/org/bluez/hci0/dev_00_11_22_33_44_55'

    def snapshot(self, stereo=False, capture=False, profile='headset-head-unit'):
        profiles = [{'name': 'headset-head-unit', 'available': 'yes'}]
        if stereo:
            profiles.append({'name': 'a2dp-sink-sbc_xq', 'available': stereo if isinstance(stereo, str) else 'yes'})
        result = [{'type': 'PipeWire:Interface:Device', 'info': {
            'props': {'device.api': 'bluez5', 'api.bluez5.path': self.path},
            'params': {'Profile': [{'name': profile}], 'EnumProfile': profiles}}}]
        if capture:
            result.append({'type': 'PipeWire:Interface:Node', 'info': {
                'state': 'running', 'props': {'media.class': 'Stream/Input/Audio'}}})
        return result

    def setUp(self):
        self.devices = {self.path: {'Connected': True, 'Paired': True, 'ServicesResolved': True,
                                   'UUIDs': [audio.A2DP_SINK], 'Alias': 'Test headset'}}
        self.stack = contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        self.snapshot_mock = self.stack.enter_context(mock.patch.object(audio, 'pipewire_snapshot', return_value=self.snapshot()))
        self.devices_mock = self.stack.enter_context(mock.patch.object(audio, 'bluez_devices', return_value=self.devices))
        self.connect = self.stack.enter_context(mock.patch.object(audio, 'connect_a2dp'))
        self.stack.enter_context(mock.patch.object(audio.time, 'sleep'))
        self.output = io.StringIO()
        self.stack.enter_context(contextlib.redirect_stdout(self.output))

    def test_missing_stereo_is_connected_once_and_verified(self):
        self.snapshot_mock.side_effect = [self.snapshot(), self.snapshot(), self.snapshot(stereo=True)]
        audio.repair_bluetooth()
        self.connect.assert_called_once_with(self.path)
        self.assertIn('stereoprofilen er tilgjengelig', self.output.getvalue())

    def test_available_stereo_and_selected_headset_profile_are_preserved(self):
        self.snapshot_mock.return_value = self.snapshot(stereo=True)
        audio.repair_bluetooth()
        self.connect.assert_not_called()

    def test_disabled_unpaired_disconnected_unresolved_and_non_audio_devices_are_skipped(self):
        for key, value in [('Connected', False), ('Paired', False), ('ServicesResolved', False), ('UUIDs', [])]:
            with self.subTest(key=key):
                original = self.devices[self.path][key]
                self.devices[self.path][key] = value
                audio.repair_bluetooth()
                self.devices[self.path][key] = original
        self.snapshot_mock.return_value = self.snapshot(profile='off')
        audio.repair_bluetooth()
        self.connect.assert_not_called()

    def test_recording_defers_repair_including_a_new_capture_before_connect(self):
        self.snapshot_mock.return_value = self.snapshot(capture=True)
        audio.repair_bluetooth()
        self.devices_mock.assert_not_called()
        self.snapshot_mock.side_effect = [self.snapshot(), self.snapshot(capture=True)]
        audio.repair_bluetooth()
        self.connect.assert_not_called()

    def test_device_disconnecting_before_connect_is_skipped(self):
        self.devices_mock.side_effect = [self.devices, {}]
        audio.repair_bluetooth()
        self.connect.assert_not_called()

    def test_no_bluetooth_hardware_needs_no_system_bus(self):
        self.snapshot_mock.return_value = []
        audio.repair_bluetooth()
        self.devices_mock.assert_not_called()
        self.connect.assert_not_called()

    def test_missing_pipewire_or_bluez_does_not_abort_the_desktop_update(self):
        self.snapshot_mock.side_effect = FileNotFoundError('pw-dump')
        audio.repair_bluetooth()
        self.snapshot_mock.side_effect = None
        self.devices_mock.side_effect = audio.GLib.Error('BlueZ is not available')
        audio.repair_bluetooth()
        self.connect.assert_not_called()
        self.assertIn('kunne ikke kjøres', self.output.getvalue())

    def test_failed_reconnect_does_not_claim_success(self):
        self.connect.side_effect = audio.GLib.Error('NotReady')
        audio.repair_bluetooth()
        self.assertNotIn('stereoprofilen er tilgjengelig', self.output.getvalue())
        self.assertIn('kunne ikke gjenopprettes', self.output.getvalue())

    def test_successful_request_without_a_profile_does_not_claim_success(self):
        audio.repair_bluetooth()
        self.connect.assert_called_once_with(self.path)
        self.assertIn('ennå ikke tilgjengelig', self.output.getvalue())
        self.assertNotIn('stereoprofilen er tilgjengelig', self.output.getvalue())

    def test_unavailable_stereo_is_repaired_but_unknown_availability_is_preserved(self):
        self.snapshot_mock.side_effect = [self.snapshot(stereo='no'), self.snapshot(stereo='no'), self.snapshot(stereo=True)]
        audio.repair_bluetooth()
        self.connect.assert_called_once_with(self.path)
        self.connect.reset_mock()
        self.snapshot_mock.side_effect = None
        self.snapshot_mock.return_value = self.snapshot(stereo='unknown')
        audio.repair_bluetooth()
        self.connect.assert_not_called()

    def test_dbus_operation_only_connects_the_remote_stereo_service(self):
        # Exercise the real adapter against a mock bus, not this PC's Bluetooth.
        self.stack.close()
        with mock.patch.object(audio.Gio, 'bus_get_sync') as get_bus:
            audio.connect_a2dp(self.path)
            arguments = get_bus.return_value.call_sync.call_args.args
            self.assertEqual(arguments[:4], ('org.bluez', self.path, audio.DEVICE, 'ConnectProfile'))
            self.assertEqual(arguments[4].unpack(), (audio.A2DP_SINK,))
            self.assertEqual(arguments[6], audio.Gio.DBusCallFlags.NO_AUTO_START)


class InstallerPathTests(unittest.TestCase):
    def test_both_cached_and_new_theme_installs_run_shell_integrations(self):
        with tempfile.TemporaryDirectory(dir=Path.home()) as name, contextlib.ExitStack() as stack:
            root = Path(name)
            marker = root / 'state/whitesur-rice/revision'
            marker.parent.mkdir(parents=True)
            marker.write_text('revision\n')
            stack.enter_context(mock.patch.object(desktop, 'STATE', root / 'state'))
            stack.enter_context(mock.patch.object(desktop, 'DATA', root / 'data'))
            stack.enter_context(mock.patch.object(desktop, 'CONFIG', root / 'config'))
            stack.enter_context(mock.patch.object(desktop.subprocess, 'run', return_value=subprocess.CompletedProcess([], 0)))
            def output(command, **kwargs):
                return '' if 'status' in command else 'revision\n'
            stack.enter_context(mock.patch.object(desktop.subprocess, 'check_output', side_effect=output))
            setup = stack.enter_context(mock.patch.object(desktop, 'install_shell_integrations'))
            for function in ('install', 'install_boot', 'install_login', 'install_dock', 'install_window_controls', 'install_chrome'):
                stack.enter_context(mock.patch.object(desktop, function))
            with mock.patch.object(sys, 'argv', ['install.py', '--build', str(root / 'build')]):
                desktop.main()
                setup.assert_called_once()
            setup.reset_mock()
            # Model an already complete theme without creating real desktop files.
            with mock.patch.object(sys, 'argv', ['install.py']), mock.patch.object(Path, 'is_file', return_value=True):
                desktop.main()
                setup.assert_called_once()


if __name__ == '__main__':
    if '--worker' in sys.argv:
        sys.argv.remove('--worker')
        unittest.main(verbosity=2)
    else:
        with tempfile.TemporaryDirectory(prefix='rice-audio-check-') as name:
            root = Path(name)
            home = root / "user's home"
            home.mkdir()
            runtime = root / 'runtime'
            runtime.mkdir(mode=0o700)
            env = {**os.environ, 'HOME': str(home), 'XDG_CONFIG_HOME': str(home / '.config'),
                   'XDG_DATA_HOME': str(home / '.local/share'), 'XDG_STATE_HOME': str(home / '.local/state'),
                   'XDG_RUNTIME_DIR': str(runtime), 'GSETTINGS_BACKEND': 'dconf'}
            env.pop('DCONF_PROFILE', None)
            env.pop('DBUS_SESSION_BUS_ADDRESS', None)
            subprocess.run(['dbus-run-session', '--', sys.executable, __file__, '--worker'], env=env, check=True)
