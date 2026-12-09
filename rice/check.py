#!/usr/bin/env python3
"""Exercise deployment in a temporary HOME and an isolated D-Bus session."""
import ast
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest import mock
import xml.etree.ElementTree as ET


def load(name, filename):
    spec = importlib.util.spec_from_file_location(name, Path(__file__).parent / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def worker():
    installer = load('installer', 'install.py')
    sync = load('sync', 'theme-sync.py')
    build = Path.home() / 'build'
    for variant in ('Light', 'Dark'):
        for version in ('3.0', '4.0'):
            css = build / f'themes/WhiteSur-Rice-{variant}/gtk-{version}/gtk.css'
            css.parent.mkdir(parents=True)
            css.write_text('/* test theme */\n')
    backgrounds = build / 'backgrounds/whitesur-rice'
    backgrounds.mkdir(parents=True)
    for name in ('WhiteSur', 'Mojave'):
        for mode in ('light', 'dark'):
            (backgrounds / f'{name}-nord-{mode}.png').write_bytes(b'fixture')
    catalog = build / 'gnome-background-properties/whitesur-rice.xml'
    catalog.parent.mkdir()
    catalog.write_bytes((Path(__file__).parent / 'backgrounds.xml').read_bytes())
    gtk = installer.CONFIG / 'gtk-4.0/gtk.css'
    gtk.parent.mkdir(parents=True)
    gtk.write_text('/* user override */\n')
    interface = 'org.gnome.desktop.interface'
    background = 'org.gnome.desktop.background'
    def set_value(schema, key, value):
        subprocess.run(['gsettings', 'set', schema, key, value], check=True)
    def get_value(schema, key):
        return ast.literal_eval(subprocess.check_output(['gsettings', 'get', schema, key], text=True).strip())
    set_value(interface, 'icon-theme', 'Keep-my-icons')
    set_value(interface, 'color-scheme', 'prefer-dark')
    set_value(background, 'picture-uri', 'file:///old/Mojave-nord-light.png')
    real_run = subprocess.run
    def run(command, **kwargs):
        if command[0] == 'systemctl':
            return subprocess.CompletedProcess(command, 0)
        return real_run(command, **kwargs)
    backup = Path.home() / 'backup'
    with mock.patch.object(installer.subprocess, 'run', side_effect=run):
        installer.install(build, backup)
    assert (backup / gtk.relative_to(gtk.anchor)).read_text() == '/* user override */\n'
    assert get_value(interface, 'icon-theme') == 'Keep-my-icons'
    assert get_value(interface, 'color-scheme') == 'prefer-dark'
    assert get_value(interface, 'gtk-theme') == 'WhiteSur-Rice-Dark'
    assert 'Mojave-nord-dark.png' in get_value(background, 'picture-uri-dark')
    assert 'Mojave-nord-light.png' in get_value(background, 'picture-uri')
    for node in ET.parse(installer.DATA / 'gnome-background-properties/whitesur-rice.xml').iter():
        if node.tag in ('filename', 'filename-dark'):
            assert Path(node.text).is_file()
    for mode, variant in [('default', 'Light'), ('prefer-dark', 'Dark')]:
        set_value(interface, 'color-scheme', mode)
        sync.sync()
        assert get_value(interface, 'gtk-theme') == 'WhiteSur-Rice-' + variant
        expected = (installer.DATA / f'themes/WhiteSur-Rice-{variant}/gtk-4.0/gtk.css').as_uri()
        assert expected in gtk.read_text()
    before = gtk.stat().st_mtime_ns
    sync.sync()
    assert before == gtk.stat().st_mtime_ns
    # Incomplete builds must not overwrite the installed theme or create backups.
    (build / 'themes/WhiteSur-Rice-Dark/gtk-4.0/gtk.css').unlink()
    try:
        installer.install(build, Path.home() / 'invalid-backup')
    except RuntimeError:
        pass
    else:
        raise AssertionError('Incomplete build accepted')
    assert not (Path.home() / 'invalid-backup').exists()
    assert gtk.stat().st_mtime_ns == before
    print('Rice deployment, backups, wallpaper pairs and light/dark switching: OK')


if __name__ == '__main__':
    if '--worker' in sys.argv:
        worker()
    else:
        with tempfile.TemporaryDirectory(prefix='rice-check-') as temporary:
            home = Path(temporary) / "user's home"
            home.mkdir()
            runtime = Path(temporary) / 'runtime'
            runtime.mkdir(mode=0o700)
            env = {**os.environ, 'HOME': str(home), 'XDG_CONFIG_HOME': str(home / '.config'),
                   'XDG_DATA_HOME': str(home / '.local/share'), 'XDG_STATE_HOME': str(home / '.local/state'),
                   'XDG_RUNTIME_DIR': str(runtime), 'GSETTINGS_BACKEND': 'dconf'}
            env.pop('DCONF_PROFILE', None)
            env.pop('DBUS_SESSION_BUS_ADDRESS', None)
            subprocess.run(['dbus-run-session', '--', sys.executable, __file__, '--worker'], env=env, check=True)
