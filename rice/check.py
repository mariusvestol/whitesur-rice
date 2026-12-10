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
    catalog = build / 'gnome-background-properties/whitesur-rice.xml'
    catalog.parent.mkdir()
    catalog.write_bytes((Path(__file__).parent / 'backgrounds.xml').read_bytes())
    for wallpaper in ET.parse(catalog).getroot():
        for key in ('filename', 'filename-dark'):
            (backgrounds / Path(wallpaper.findtext(key)).name).write_bytes(b'fixture')
    gtk = installer.CONFIG / 'gtk-4.0/gtk.css'
    gtk.parent.mkdir(parents=True)
    dark_css = gtk.with_name('gtk-dark.css')
    old_import = ('/* Managed by WhiteSur Rice */\n@import url("' +
                  (installer.DATA / 'themes/WhiteSur-Rice-Dark/gtk-4.0/gtk.css').as_uri() + '");\n')
    for path in (gtk, dark_css):
        path.write_text(old_import)
    interface = 'org.gnome.desktop.interface'
    background = 'org.gnome.desktop.background'
    def set_value(schema, key, value):
        subprocess.run(['gsettings', 'set', schema, key, value], check=True)
    def get_value(schema, key):
        return ast.literal_eval(subprocess.check_output(['gsettings', 'get', schema, key], text=True).strip())
    set_value(interface, 'icon-theme', 'Keep-my-icons')
    set_value(interface, 'color-scheme', 'prefer-dark')
    set_value(background, 'picture-uri', 'file:///old/Mojave-nord-light.png')
    wm = 'org.gnome.desktop.wm.preferences'
    set_value(wm, 'button-layout', ':minimize,maximize,close')
    dock = installer.DOCK_SCHEMA
    dock_keys = subprocess.run(['gsettings', 'list-keys', dock], capture_output=True, text=True)
    has_dock = {'preferred-monitor-by-connector', 'preferred-monitor', 'dash-max-icon-size'}.issubset(
        dock_keys.stdout.split())
    if has_dock:
        set_value(dock, 'preferred-monitor-by-connector', 'eDP-1')
        set_value(dock, 'preferred-monitor', '0')
        set_value(dock, 'dash-max-icon-size', '56')
    real_run = subprocess.run
    def run(command, **kwargs):
        if command[0] == 'systemctl':
            return subprocess.CompletedProcess(command, 0, stdout=(
                'G_RESOURCE_OVERLAYS=/org/gtk/libgtk/theme/Adwaita-empty=' +
                str(installer.DATA / 'whitesur-rice/libadwaita') + '\n'))
        return real_run(command, **kwargs)
    backup = Path.home() / 'backup'
    # A previous setup may have installed the catalogue directory as a file or
    # a dangling link. Exercise the real deployment for every reported shape.
    catalog_dir = installer.DATA / 'gnome-background-properties'
    catalog_dir.parent.mkdir(parents=True, exist_ok=True)
    catalog_dir.write_text('old background catalogue\n')
    with mock.patch.object(installer.subprocess, 'run', side_effect=run):
        installer.install(build, backup)
    assert catalog_dir.is_dir()
    saved_catalog = backup / catalog_dir.relative_to(catalog_dir.anchor)
    assert saved_catalog.read_text() == 'old background catalogue\n'
    for path in (gtk, dark_css):
        assert (backup / path.relative_to(path.anchor)).read_text() == old_import
        assert not path.exists()
    env_conf = installer.CONFIG / 'environment.d/80-whitesur-rice.conf'
    assert 'G_RESOURCE_OVERLAYS=' in env_conf.read_text()
    for variant, sheet in [('Light', 'gtk.css'), ('Dark', 'gtk-dark.css')]:
        source = installer.DATA / f'themes/WhiteSur-Rice-{variant}/gtk-4.0/gtk.css'
        wrapper = installer.DATA / 'whitesur-rice/libadwaita' / sheet
        assert wrapper.read_text() == f'@import url("{source.as_uri()}");\n'
    # Migration keeps rules appended to an old Rice import and leaves symlinks alone.
    gtk.write_text(old_import + '/* my own CSS */\n')
    dark_css.symlink_to(gtk)
    assert get_value(interface, 'icon-theme') == 'Keep-my-icons'
    assert get_value(interface, 'color-scheme') == 'prefer-dark'
    assert get_value(interface, 'gtk-theme') == 'WhiteSur-Rice-Dark'
    assert get_value(wm, 'button-layout') == 'close,minimize,maximize:'
    assert ':minimize,maximize,close' in (backup / 'gnome/preferences.dconf').read_text()
    installer.install_window_controls(Path.home() / 'window-rerun')
    assert not (Path.home() / 'window-rerun').exists()
    assert 'Mojave-nord-dark.png' in get_value(background, 'picture-uri-dark')
    assert 'Mojave-nord-light.png' in get_value(background, 'picture-uri')
    if has_dock:
        assert get_value(dock, 'preferred-monitor-by-connector') == 'primary'
        assert get_value(dock, 'preferred-monitor') == -2
        assert get_value(dock, 'dash-max-icon-size') == 56
        saved_dock = (backup / 'gnome/dash-to-dock.dconf').read_text()
        assert "preferred-monitor-by-connector='eDP-1'" in saved_dock
        assert 'preferred-monitor=0' in saved_dock
        installer.install_dock(Path.home() / 'dock-rerun')
        assert not (Path.home() / 'dock-rerun').exists()
    for node in ET.parse(installer.DATA / 'gnome-background-properties/whitesur-rice.xml').iter():
        if node.tag in ('filename', 'filename-dark'):
            assert Path(node.text).is_file()
    # Keep the generated XML to check preservation of an existing directory link.
    directory_target = installer.DATA / 'catalogues elsewhere'
    catalog_dir.rename(directory_target)
    for name, target in [('broken-link', installer.DATA / 'missing-catalogue'),
                         ('file-link', saved_catalog), ('directory-link', directory_target)]:
        catalog_dir.symlink_to(target)
        scenario_backup = Path.home() / name
        with mock.patch.object(installer.subprocess, 'run', side_effect=run):
            installer.install(build, scenario_backup)
        assert (catalog_dir / 'whitesur-rice.xml').is_file()
        saved = scenario_backup / catalog_dir.relative_to(catalog_dir.anchor)
        if name == 'directory-link':
            assert catalog_dir.is_symlink() and catalog_dir.readlink() == target
            assert not saved.is_symlink()
            catalog_dir.unlink()
        else:
            assert not catalog_dir.is_symlink()
            assert saved.is_symlink() and saved.readlink() == target
            if name == 'broken-link':
                assert not target.exists()
            else:
                assert target.read_text() == 'old background catalogue\n'
            # Move aside only this test's generated catalogue to set up the next case.
            catalog_dir.rename(installer.DATA / f'generated-{name}')
    directory_target.rename(catalog_dir)
    (catalog_dir / 'personal.xml').write_text('keep my background choice')
    with mock.patch.object(installer.subprocess, 'run', side_effect=run):
        installer.install(build, Path.home() / 'rerun')
    assert (catalog_dir / 'personal.xml').read_text() == 'keep my background choice'
    # The same repair applies when an ancestor of another install destination is blocked.
    blocked = installer.CONFIG / 'nested'
    blocked.write_text('old path')
    installer.replace(Path(__file__).parent / 'whitesur-rice-theme.service',
                      blocked / 'systemd/user/test.service', Path.home() / 'nested-backup')
    assert (blocked / 'systemd/user/test.service').is_file()
    assert (Path.home() / 'nested-backup' / blocked.relative_to(blocked.anchor)).read_text() == 'old path'
    for mode, variant in [('default', 'Light'), ('prefer-dark', 'Dark')]:
        set_value(interface, 'color-scheme', mode)
        sync.sync()
        assert get_value(interface, 'gtk-theme') == 'WhiteSur-Rice-' + variant
        assert gtk.read_text() == '/* my own CSS */\n'
        assert dark_css.is_symlink()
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
    print('Rice deployment, conflicting paths, backups, wallpaper pairs and light/dark switching: OK')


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
