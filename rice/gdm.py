#!/usr/bin/env python3
"""Build and select a separate WhiteSur Rice login theme on Ubuntu GNOME."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET

SOURCE = Path(__file__).resolve().parent
PREFIX = '/org/gnome/shell/theme/'
TARGET = Path('/usr/local/share/whitesur-rice/gdm/gnome-shell-theme.gresource')
STATE = Path('/var/lib/whitesur-rice/gdm.json')
LOCK = Path('/run/whitesur-rice-gdm.lock')
ALIASES = ('gdm.css', 'gdm3.css', 'Yaru/gnome-shell.css', 'Yaru-dark/gnome-shell.css')
URL = re.compile(r'url\([\"\']?([^\)\"\']+)[\"\']?\)')


def atomic_write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, name = tempfile.mkstemp(prefix='.rice-', dir=path.parent)
    temporary = Path(name)
    try:
        with os.fdopen(descriptor, 'wb') as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        temporary.chmod(0o644)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def validate(resource):
    names = set(subprocess.check_output(['gresource', 'list', str(resource)], text=True).splitlines())
    required = {PREFIX + name for name in ('gnome-shell.css', 'assets/background.png', *ALIASES)}
    if not required.issubset(names):
        raise ValueError('Ufullstendig GDM-ressurs: CSS eller bakgrunn mangler.')
    css = subprocess.check_output(['gresource', 'extract', str(resource), PREFIX + 'gdm.css'], text=True)
    if '#lockDialogGroup' not in css or '.login-dialog' not in css:
        raise ValueError('GDM-ressursen mangler innloggingsstiler.')
    for url in URL.findall(css):
        if not url.startswith('resource://' + PREFIX) or url.removeprefix('resource://') not in names:
            raise ValueError(f'GDM-temaet refererer til en ressurs som ikke er pakket: {url}')


def build(shell_theme, output):
    if not (shell_theme / 'gnome-shell.css').is_file():
        raise ValueError(f'Mangler bygget GNOME Shell-tema: {shell_theme}')
    if any(path.is_symlink() for path in shell_theme.rglob('*')):
        raise ValueError('GDM-bygget krever et selvstendig Shell-tema uten symlenker.')
    with tempfile.TemporaryDirectory(prefix='rice-gdm-build-') as temporary:
        stage = Path(temporary) / 'theme'
        shutil.copytree(shell_theme, stage)
        (stage / 'assets').mkdir(exist_ok=True)
        shutil.copy2(SOURCE / 'wallpapers/WhiteSur-nord-dark.png', stage / 'assets/background.png')
        shutil.copy2(SOURCE.parent / 'other/gdm/theme/gnome-shell-start.svg', stage / 'gnome-shell-start.svg')
        css = (stage / 'gnome-shell.css').read_text()
        css = URL.sub(lambda match: 'url("resource://' + PREFIX + match.group(1) + '")'
                      if not match.group(1).startswith('resource://') else match.group(0), css)
        # The greeter is shared by all users, so it uses the dark Nord variant.
        # GDM supplies the distro logo independently of the shell stylesheet.
        css += '\n/* WhiteSur Rice login screen */\n' + (SOURCE / 'gdm.css').read_text()
        (stage / 'gnome-shell.css').write_text(css)
        document = ET.Element('gresources')
        resources = ET.SubElement(document, 'gresource', prefix=PREFIX.rstrip('/'))
        for path in sorted(stage.rglob('*')):
            if path.is_file():
                ET.SubElement(resources, 'file').text = path.relative_to(stage).as_posix()
        for alias in ALIASES:
            ET.SubElement(resources, 'file', alias=alias).text = 'gnome-shell.css'
        manifest = Path(temporary) / 'theme.xml'
        ET.ElementTree(document).write(manifest, encoding='utf-8', xml_declaration=True)
        compiled = Path(temporary) / 'theme.gresource'
        subprocess.run(['glib-compile-resources', '--sourcedir=' + str(stage),
                        '--target=' + str(compiled), str(manifest)], check=True)
        validate(compiled)
        content = compiled.read_bytes()
        if not output.is_file() or output.read_bytes() != content:
            atomic_write(output, content)
    return output


def alternatives():
    # Ubuntu 24.04 uses gdm-theme; older Ubuntu versions used gdm3-theme.
    for name in ('gdm-theme.gresource', 'gdm3-theme.gresource'):
        result = subprocess.run(['update-alternatives', '--query', name], capture_output=True, text=True)
        if result.returncode:
            continue
        values = {}
        for line in result.stdout.splitlines():
            if ': ' in line:
                key, value = line.split(': ', 1)
                values.setdefault(key, []).append(value)
        return {'name': name, 'link': values['Link'][0], 'value': values['Value'][0],
                'mode': values['Status'][0], 'registered': values.get('Alternative', [])}
    raise ValueError('Fant ikke Ubuntus GDM-temavalg i update-alternatives.')


def current(resource, choice=None):
    choice = choice or alternatives()
    return (STATE.is_file() and not TARGET.is_symlink() and TARGET.is_file()
            and TARGET.stat().st_mode & 0o004
            and TARGET.parent.stat().st_mode & 0o001
            and TARGET.parent.parent.stat().st_mode & 0o001
            and TARGET.read_bytes() == resource.read_bytes()
            and choice['value'] == str(TARGET) and choice['mode'] == 'manual'
            and str(TARGET) in choice['registered'])


def select(choice):
    args = ['update-alternatives', '--auto', choice['name']] if choice['mode'] == 'auto' else [
        'update-alternatives', '--set', choice['name'], choice['value']]
    subprocess.run(args, check=True)


def install(resource):
    if os.geteuid() != 0:
        raise PermissionError('Aktivering av innloggingsskjermen krever sudo.')
    validate(resource)
    with LOCK.open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        choice = alternatives()
        if current(resource, choice):
            print('GDM bruker allerede siste WhiteSur Rice-tema.')
            return
        if TARGET.is_symlink() or (TARGET.exists() and not STATE.is_file()):
            raise ValueError(f'Vil ikke erstatte en uadministrert fil: {TARGET}')
        old_resource = TARGET.read_bytes() if TARGET.is_file() else None
        old_state = STATE.read_bytes() if STATE.is_file() else None
        state = json.loads(old_state) if old_state is not None else {'previous': choice}
        # GDM runs as a different user. Its resources must remain readable even
        # when sudo inherits a restrictive umask from the installing user.
        for directory in (TARGET.parent.parent, TARGET.parent, STATE.parent):
            directory.mkdir(parents=True, exist_ok=True)
            directory.chmod(0o755)
        atomic_write(TARGET, resource.read_bytes())
        try:
            subprocess.run(['update-alternatives', '--install', choice['link'], choice['name'],
                            str(TARGET), '20'], check=True)
            subprocess.run(['update-alternatives', '--set', choice['name'], str(TARGET)], check=True)
            atomic_write(STATE, json.dumps(state, indent=2).encode())
        except BaseException:
            if old_resource is None:
                TARGET.unlink(missing_ok=True)
            else:
                atomic_write(TARGET, old_resource)
            if str(TARGET) not in choice['registered']:
                subprocess.run(['update-alternatives', '--remove', choice['name'], str(TARGET)], check=True)
            select(choice)
            raise
    print('WhiteSur Rice er valgt for GDM. Det vises neste gang innloggingsskjermen starter.')


def restore():
    if os.geteuid() != 0:
        raise PermissionError('Tilbakeføring krever sudo.')
    with LOCK.open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if not STATE.is_file():
            raise ValueError('Fant ikke et lagret GDM-temavalg å gjenopprette.')
        previous = json.loads(STATE.read_text())['previous']
        choice = alternatives()
        if previous['value'] not in choice['registered'] or not Path(previous['value']).is_file():
            raise ValueError('Det tidligere temaet mangler. Velg et tema med update-alternatives --config ' + choice['name'])
        subprocess.run(['update-alternatives', '--set', previous['name'], previous['value']], check=True)
        subprocess.run(['update-alternatives', '--remove', choice['name'], str(TARGET)], check=True)
        select(previous)
        TARGET.unlink(missing_ok=True)
        STATE.unlink()
    print('Tidligere GDM-temavalg er gjenopprettet.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--build', type=Path, metavar='SHELL_THEME', help='bygg fra WhiteSur-Rice-Dark/gnome-shell')
    action.add_argument('--check', type=Path, metavar='RESOURCE', help='sjekk valgt tema uten sudo; 1 betyr oppdatering trengs')
    action.add_argument('--install', type=Path, metavar='RESOURCE', help='installer ferdig validert tema med sudo')
    action.add_argument('--restore', action='store_true', help='gjenopprett tidligere temavalg med sudo')
    parser.add_argument('--output', type=Path, help='utfil ved --build')
    args = parser.parse_args()
    try:
        if args.build:
            if args.output is None:
                parser.error('--build krever --output')
            build(args.build, args.output)
            print(f'GDM-tema bygget: {args.output}')
        elif args.check:
            validate(args.check)
            if not current(args.check):
                parser.exit(1, 'GDM-temaet trenger aktivering eller oppdatering.\n')
            print('GDM bruker allerede siste WhiteSur Rice-tema.')
        elif args.install:
            install(args.install)
        else:
            restore()
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as error:
        parser.exit(1, f'GDM: {error}\n')


if __name__ == '__main__':
    main()
