#!/usr/bin/env python3
"""Build and activate WhiteSur Rice for the current user, with backups."""
import argparse
import ast
from datetime import datetime
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET

from gi.repository import Gio, GLib

import chrome
import gdm
import audio

REPO = Path(__file__).resolve().parents[1]
DATA = Path(os.environ.get('XDG_DATA_HOME') or Path.home() / '.local/share')
CONFIG = Path(os.environ.get('XDG_CONFIG_HOME') or Path.home() / '.config')
STATE = Path(os.environ.get('XDG_STATE_HOME') or Path.home() / '.local/state')
DOCK_SCHEMA = 'org.gnome.shell.extensions.dash-to-dock'
DOCK_PATH = '/org/gnome/shell/extensions/dash-to-dock/'
BLUR_POPUP_SCHEMA = 'org.gnome.shell.extensions.blur-my-shell.popup'
MICROPHONE = 'default-microphone@whitesur-rice'
SWITCHER = 'switcher@whitesur-rice'
MUSIC = 'music@whitesur-rice'
MOTION = 'motion@whitesur-rice'
SHELL_EXTENSIONS = {
    MICROPHONE: ('Mikrofonutvidelsen', 'microphone-extensions.dconf'),
    SWITCHER: ('Programvelgeren', 'switcher-extensions.dconf'),
    MUSIC: ('Minispilleren', 'music-extensions.dconf'),
    MOTION: ('Vindusanimasjoner', 'motion-extensions.dconf'),
}


def backup(path, root):
    if not path.exists() and not path.is_symlink():
        return
    target = root / path.relative_to(path.anchor)
    if target.exists() or target.is_symlink():
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink():
        target.symlink_to(path.readlink())
    elif path.is_dir():
        shutil.copytree(path, target, symlinks=True)
    else:
        shutil.copy2(path, target)


def ensure_directory(path, root):
    """Keep usable directory links; back up files or broken links blocking a directory."""
    if path.is_dir():
        return
    ensure_directory(path.parent, root)
    if path.exists() or path.is_symlink():
        backup(path, root)
        path.unlink()  # Unlink the entry, never a symlink's target.
        saved = root / path.relative_to(path.anchor)
        print(f'Erstatter {path} med en mappe. Sikkerhetskopi: {saved}')
    path.mkdir()


def replace(source, target, root):
    if source.is_file() and target.is_file() and not target.is_symlink() and source.read_bytes() == target.read_bytes():
        return
    ensure_directory(target.parent, root)
    backup(target, root)
    if target.is_symlink() or target.is_file():
        target.unlink()
    elif target.is_dir():
        shutil.rmtree(target)
    if source.is_dir():
        shutil.copytree(source, target, symlinks=True)
    else:
        shutil.copy2(source, target)


def install_live_theme(root):
    # libadwaita switches between its two GTK resource paths in-process.
    # Import by file URI so images resolve in the installed theme directory.
    overlay = DATA / 'whitesur-rice/libadwaita'
    ensure_directory(overlay, root)
    for variant, filename in [('Light', 'gtk.css'), ('Dark', 'gtk-dark.css')]:
        source = DATA / f'themes/WhiteSur-Rice-{variant}/gtk-4.0/gtk.css'
        target = overlay / filename
        desired = f'@import url("{source.as_uri()}");\n'
        if not target.is_symlink() and target.is_file() and target.read_text() == desired:
            continue
        backup(target, root)
        with tempfile.NamedTemporaryFile(dir=overlay, mode='w', delete=False) as pending:
            pending.write(desired)
        os.replace(pending.name, target)
    replace(REPO / 'rice/80-whitesur-rice.conf', CONFIG / 'environment.d/80-whitesur-rice.conf', root)
    replace(REPO / 'rice/theme-sync.py', Path.home() / '.local/bin/whitesur-rice-theme.py', root)
    replace(REPO / 'rice/whitesur-rice-theme.service', CONFIG / 'systemd/user/whitesur-rice-theme.service', root)
    subprocess.run(['systemctl', '--user', 'daemon-reload'], check=True)
    # D-Bus can also start Settings directly during the current login.
    setting = f'G_RESOURCE_OVERLAYS=/org/gtk/libgtk/theme/Adwaita-empty={overlay}'
    manager = subprocess.check_output(['systemctl', '--user', 'show-environment'], text=True)
    if setting in manager.splitlines() and not os.environ.get('G_RESOURCE_OVERLAYS'):
        subprocess.run(['dbus-update-activation-environment', setting], check=True)
    subprocess.run(['systemctl', '--user', 'enable', 'whitesur-rice-theme.service'], check=True)
    subprocess.run(['systemctl', '--user', 'restart', 'whitesur-rice-theme.service'], check=True)
    subprocess.run(['python3', str(Path.home() / '.local/bin/whitesur-rice-theme.py')], check=True)
    # The old watcher could recreate the import until its process exited.
    # Remove its prefix only, keeping any custom CSS appended to it.
    for variant in ('Light', 'Dark'):
        sheet = DATA / f'themes/WhiteSur-Rice-{variant}/gtk-4.0/gtk.css'
        prefix = f'/* Managed by WhiteSur Rice */\n@import url("{sheet.as_uri()}");\n'.encode()
        for filename in ('gtk.css', 'gtk-dark.css'):
            path = CONFIG / 'gtk-4.0' / filename
            if path.is_symlink() or not path.is_file():
                continue
            content = path.read_bytes()
            if content.startswith(prefix):
                backup(path, root)
                if content == prefix:
                    path.unlink()
                else:
                    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as pending:
                        pending.write(content[len(prefix):])
                    shutil.copymode(path, pending.name)
                    os.replace(pending.name, path)


def backup_dconf(branch, root):
    destination = root / 'gnome' / (branch.rstrip('/').split('/')[-1] + '.dconf')
    if not destination.exists():
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(subprocess.check_output(['dconf', 'dump', branch]))


def install_dock(root):
    desired = {
        'preferred-monitor-by-connector': GLib.Variant('s', 'primary'),
        'preferred-monitor': GLib.Variant('i', -2),
    }
    schemas = Gio.SettingsSchemaSource.get_default()
    schema = schemas.lookup(DOCK_SCHEMA, True) if schemas else None
    if schema is None or any(not schema.has_key(key) for key in desired):
        return
    settings = Gio.Settings.new_full(schema, None, None)
    changes = [(key, value) for key, value in desired.items() if not settings.get_value(key).equal(value)]
    if not changes:
        return
    backup_dconf(DOCK_PATH, root)
    settings.delay()
    if not all(settings.set_value(key, value) for key, value in changes):
        settings.revert()
        raise RuntimeError('GNOME tillater ikke å endre dockens skjermvalg.')
    settings.apply()
    Gio.Settings.sync()


def use_shell_popup_theme(root):
    """Keep Blur my Shell's blur and let GNOME style the controls."""
    source = Gio.SettingsSchemaSource.get_default()
    directory = DATA / 'gnome-shell/extensions/blur-my-shell@aunetx/schemas'
    if (directory / 'gschemas.compiled').is_file():
        try:
            source = Gio.SettingsSchemaSource.new_from_directory(str(directory), source, False)
        except GLib.Error as error:
            print(f'Kunne ikke lese innstillingene til Blur my Shell. {error.message}')
            return
    schema = source.lookup(BLUR_POPUP_SCHEMA, True) if source else None
    key = 'preserve-shell-theme'
    if not schema or not schema.has_key(key):
        return
    settings = Gio.Settings.new_full(schema, None, None)
    if settings.get_boolean(key) or not settings.is_writable(key):
        return
    backup_dconf(schema.get_path(), root)
    if not settings.set_boolean(key, True):
        raise RuntimeError('Kunne ikke aktivere GNOME-temaet for Blur my Shell.')
    Gio.Settings.sync()


def install_window_controls(root):
    schema = 'org.gnome.desktop.wm.preferences'
    desired = 'close,minimize,maximize:'
    current = ast.literal_eval(subprocess.check_output(
        ['gsettings', 'get', schema, 'button-layout'], text=True).strip())
    if current != desired:
        backup_dconf('/org/gnome/desktop/wm/preferences/', root)
        subprocess.run(['gsettings', 'set', schema, 'button-layout', desired], check=True)


def install_chrome(root, applications=Path('/usr/share/applications')):
    # Keep the existing helper name for older shortcuts. Each app updates
    # only its own appearance settings before opening its normal profile.
    helper = Path.home() / '.local/bin/whitesur-rice-chrome.py'
    replace(REPO / 'rice/chrome.py', helper, root)
    changed = False
    for name, mode in [('google-chrome.desktop', '--launch'), ('slack.desktop', '--launch-slack')]:
        source = applications / name
        if not source.is_file():
            continue
        destination = DATA / 'applications' / name
        desired = chrome.desktop_entry(source.read_text(), helper, mode)
        if not destination.is_file() or destination.is_symlink() or destination.read_text() != desired:
            ensure_directory(destination.parent, root)
            backup(destination, root)
            pending = destination.with_name('.rice-' + name)
            pending.unlink(missing_ok=True)
            pending.write_text(desired)
            pending.replace(destination)
            changed = True
    if changed and shutil.which('update-desktop-database'):
        subprocess.run(['update-desktop-database', str(DATA / 'applications')], check=True)
    # Never modify open browser profiles. The desktop launcher retries before
    # the next full startup, preserving URLs, incognito and the dock identity.
    if (applications / 'google-chrome.desktop').is_file():
        chrome.configure()
    if (applications / 'slack.desktop').is_file():
        chrome.configure_slack()


def install_boot():
    installer = str(REPO / 'rice/plymouth/install.py')
    result = subprocess.run(['python3', installer, '--check'])
    if result.returncode == 1:
        # Only the system-wide boot theme needs root. The desktop installer
        # continues to run as the GNOME user, even on an unchanged revision.
        subprocess.run(['sudo', 'python3', installer], check=True)
    elif result.returncode:
        raise subprocess.CalledProcessError(result.returncode, result.args)


def install_login():
    resource = STATE / 'whitesur-rice/gdm/gnome-shell-theme.gresource'
    gdm.build(DATA / 'themes/WhiteSur-Rice-Dark/gnome-shell', resource)
    if gdm.current(resource):
        print('GDM bruker allerede siste WhiteSur Rice-tema.')
    else:
        print('Aktiverer WhiteSur Rice for innloggingsskjermen (krever sudo).', flush=True)
        result = subprocess.run(['sudo', 'python3', str(REPO / 'rice/gdm.py'), '--install', str(resource)])
        if result.returncode:
            raise SystemExit('GDM er klargjort, men ikke aktivert. Kjør ./update.sh --only rice '
                             'i terminalen og oppgi sudo-passordet der.')
    backup_root = STATE / 'whitesur-rice/backups' / (
        datetime.now().strftime('%Y%m%d-%H%M%S') + f'-{os.getpid()}')
    helper = Path.home() / '.local/bin/whitesur-rice-background.py'
    replace(REPO / 'rice/background-sync.py', helper, backup_root)
    replace(REPO / 'rice/whitesur-rice-background.service',
            CONFIG / 'systemd/user/whitesur-rice-background.service', backup_root)
    # Run once in this desktop session, then subscribe to future preference changes.
    result = subprocess.run(['python3', str(helper)])
    if result.returncode:
        print('Bakgrunnsbildet kunne ikke kopieres nå; bakgrunnstjenesten prøver ved neste endring.')
    subprocess.run(['systemctl', '--user', 'daemon-reload'], check=True)
    subprocess.run(['systemctl', '--user', 'enable', 'whitesur-rice-background.service'], check=True)
    subprocess.run(['systemctl', '--user', 'restart', 'whitesur-rice-background.service'], check=True)


def install(build, root):
    # Validate the complete build before replacing anything on the desktop.
    for variant in ('Light', 'Dark'):
        for version in ('3.0', '4.0'):
            css = build / 'themes' / f'WhiteSur-Rice-{variant}' / f'gtk-{version}/gtk.css'
            if not css.is_file() or not css.stat().st_size:
                raise RuntimeError(f'Ufullstendig bygg: {css}')
    catalog = ET.parse(build / 'gnome-background-properties/whitesur-rice.xml')
    for wallpaper in catalog.getroot():
        for key in ('filename', 'filename-dark'):
            item = wallpaper.find(key)
            source = (build / 'gnome-background-properties' / item.text).resolve()
            if not source.is_file():
                raise RuntimeError(f'Mangler bakgrunn: {source}')
            item.text = str(DATA / 'backgrounds/whitesur-rice' / source.name)
    for branch in ('/org/gnome/desktop/interface/', '/org/gnome/desktop/background/'):
        backup_dconf(branch, root)
    for variant in ('Light', 'Dark'):
        name = f'WhiteSur-Rice-{variant}'
        replace(build / 'themes' / name, DATA / 'themes' / name, root)
    replace(build / 'backgrounds/whitesur-rice', DATA / 'backgrounds/whitesur-rice', root)
    destination = DATA / 'gnome-background-properties/whitesur-rice.xml'
    ensure_directory(destination.parent, root)
    backup(destination, root)
    catalog.write(destination, encoding='utf-8', xml_declaration=True)
    install_live_theme(root)
    # Migrate the old Nord paths without changing the selected motif or replacing a custom background.
    background = 'org.gnome.desktop.background'
    previous = ast.literal_eval(subprocess.check_output(['gsettings', 'get', background, 'picture-uri'], text=True).strip())
    motif = next((name for name in ('WhiteSur', 'Mojave') if f'{name}-nord-' in previous), None)
    if motif is None and ('/usr/share/backgrounds/' in previous or not previous):
        motif = 'WhiteSur'
    if motif:
        for key, mode in [('picture-uri', 'light'), ('picture-uri-dark', 'dark')]:
            uri = (DATA / f'backgrounds/whitesur-rice/{motif}-nord-{mode}.png').as_uri()
            subprocess.run(['gsettings', 'set', background, key, uri], check=True)
    install_dock(root)
    install_window_controls(root)
    install_chrome(root)


def same_files(source, target):
    if target.is_symlink() or not target.is_dir():
        return False
    expected = {path.relative_to(source) for path in source.rglob('*') if path.is_file()}
    actual = {path.relative_to(target) for path in target.rglob('*') if path.is_file() or path.is_symlink()}
    return expected == actual and all(not (target / name).is_symlink()
                                      and (source / name).read_bytes() == (target / name).read_bytes()
                                      for name in expected)


def extension_active(uuid):
    result = subprocess.run(['gnome-extensions', 'info', uuid], capture_output=True, text=True,
                            env={**os.environ, 'LC_ALL': 'C'}, timeout=10)
    return result.returncode == 0 and re.search(r'^\s*State:\s*ACTIVE\s*$', result.stdout, re.MULTILINE) is not None


def install_extension(uuid, root):
    label, snapshot = SHELL_EXTENSIONS[uuid]
    source = REPO / 'rice/extensions' / uuid
    metadata = json.loads((source / 'metadata.json').read_text())
    if metadata['uuid'] != uuid:
        raise ValueError(f'Uventet utvidelse i {source}.')
    version = subprocess.check_output(['gnome-shell', '--version'], text=True, timeout=10)
    major = re.search(r'\d+', version).group()
    if major not in metadata['shell-version']:
        print(f'{label} støtter ikke GNOME {major}.')
        return
    if uuid == MICROPHONE and not shutil.which('pw-metadata'):
        raise RuntimeError('Mikrofonutvidelsen trenger pipewire-bin. Kjør rice/install.sh.')
    target = DATA / 'gnome-shell/extensions' / uuid
    with tempfile.TemporaryDirectory() as staging:
        if (source / 'schemas').is_dir():
            source = Path(shutil.copytree(source, Path(staging) / uuid))
            subprocess.run(['glib-compile-schemas', '--strict', source / 'schemas'],
                           check=True, timeout=10)
        changed = not same_files(source, target)
        if changed:
            replace(source, target, root)
    settings = Gio.Settings.new('org.gnome.shell')
    enabled = settings.get_strv('enabled-extensions')
    disabled = settings.get_strv('disabled-extensions')
    desired_enabled = list(dict.fromkeys([*enabled, uuid]))
    desired_disabled = [item for item in disabled if item != uuid]
    if enabled != desired_enabled or disabled != desired_disabled:
        saved = root / 'gnome' / snapshot
        saved.parent.mkdir(parents=True, exist_ok=True)
        if not saved.exists():
            saved.write_bytes(subprocess.check_output(['dconf', 'dump', '/org/gnome/shell/']))
        settings.delay()
        if (not settings.set_strv('disabled-extensions', desired_disabled)
                or not settings.set_strv('enabled-extensions', desired_enabled)):
            settings.revert()
            raise RuntimeError(f'GNOMEs utvidelsesvalg er låst. Kunne ikke aktivere {uuid}.')
        settings.apply()
        Gio.Settings.sync()
    # GNOME discovers a newly installed extension at the next login. Persist its
    # enabled state now, without restarting the shell or ending the user's session.
    subprocess.run(['gnome-extensions', 'enable', uuid], capture_output=True, timeout=10)
    if settings.get_boolean('disable-user-extensions'):
        print(f'{label} er installert. GNOME har slått av brukerutvidelser globalt.')
    elif changed or not extension_active(uuid):
        print(f'{label} er klargjort. Logg ut og inn én gang for å laste siste utgave.')
    else:
        print(f'{label} er aktiv.')


def install_shell_integrations(root):
    use_shell_popup_theme(root)
    for uuid in SHELL_EXTENSIONS:
        install_extension(uuid, root)
    audio.repair_bluetooth()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--build', type=Path, help='Installer et allerede kontrollert share-bygg')
    parser.add_argument('--force', action='store_true', help='Bygg og installer på nytt selv om revisjonen er uendret')
    args = parser.parse_args()
    if not os.environ.get('DBUS_SESSION_BUS_ADDRESS'):
        parser.error('Kjør fra GNOME-sesjonen din.')
    subprocess.run(['systemctl', '--user', 'show-environment'], stdout=subprocess.DEVNULL, check=True)
    revision = subprocess.check_output(['git', '-C', str(REPO), 'rev-parse', 'HEAD'], text=True)
    clean = not subprocess.check_output(['git', '-C', str(REPO), 'status', '--porcelain'], text=True).strip()
    marker = STATE / 'whitesur-rice/revision'
    root = STATE / 'whitesur-rice/backups' / (datetime.now().strftime('%Y%m%d-%H%M%S') + f'-{os.getpid()}')
    required = [DATA / f'themes/WhiteSur-Rice-{v}/gtk-{g}/gtk.css'
                for v in ('Light', 'Dark') for g in ('3.0', '4.0', '4.2')]
    required += [DATA / f'themes/WhiteSur-Rice-{v}/gtk-4.2/gtk-dark.css' for v in ('Light', 'Dark')]
    required += [DATA / f'backgrounds/whitesur-rice/{name}-nord-{mode}.png'
                 for name in ('WhiteSur', 'Mojave') for mode in ('light', 'dark')]
    required += [DATA / 'whitesur-rice/libadwaita' / sheet for sheet in ('gtk.css', 'gtk-dark.css')]
    required += [CONFIG / 'environment.d/80-whitesur-rice.conf',
                 DATA / 'themes/WhiteSur-Rice-Dark/gnome-shell/gnome-shell.css',
                 CONFIG / 'systemd/user/whitesur-rice-theme.service',
                 Path.home() / '.local/bin/whitesur-rice-theme.py',
                 DATA / 'gnome-background-properties/whitesur-rice.xml']
    if not args.force and not args.build and clean and marker.is_file() and marker.read_text() == revision \
            and all(path.is_file() for path in required):
        subprocess.run(['python3', str(Path.home() / '.local/bin/whitesur-rice-theme.py')], check=True)
        subprocess.run(['systemctl', '--user', 'enable', '--now', 'whitesur-rice-theme.service'], check=True)
        install_dock(root)
        install_window_controls(root)
        # Chrome may have been installed/upgraded since the theme was built.
        install_chrome(root)
        install_shell_integrations(root)
        install_boot()
        install_login()
        print('Siste WhiteSur Rice-revisjon er allerede installert.')
        return
    build = args.build
    if build is None:
        # One builder per checkout; identify the new output without parsing translated logs.
        previous = set((REPO / '.build').glob('preview.*'))
        result = subprocess.run(['bash', str(REPO / 'rice/build-preview.sh')])
        if result.returncode:
            parser.exit(1, 'Temabyggingen feilet. Eksisterende tema er beholdt; se feilmeldingen over.\n')
        created = set((REPO / '.build').glob('preview.*')) - previous
        if len(created) != 1:
            raise RuntimeError('Forventet nøyaktig ett nytt forhåndsbygg.')
        build = created.pop() / 'share'
    install(build.resolve(), root)
    # Never treat an uncommitted development build as the published revision.
    marker.write_text(revision if clean else revision.strip() + '-dirty\n')
    install_shell_integrations(root)
    install_boot()
    install_login()
    print(f'WhiteSur Rice er aktivert. Sikkerhetskopi: {root}')


if __name__ == '__main__':
    main()
