#!/usr/bin/env python3
"""Follow GNOME appearance with the installed WhiteSur Rice theme pair."""
import argparse
import ast
import os
from pathlib import Path
import subprocess

INTERFACE = 'org.gnome.desktop.interface'
MARKER = '/* Managed by WhiteSur Rice */\n'


def get(key):
    return ast.literal_eval(subprocess.check_output(['gsettings', 'get', INTERFACE, key], text=True).strip())


def sync():
    variant = 'Dark' if get('color-scheme') == 'prefer-dark' else 'Light'
    name = f'WhiteSur-Rice-{variant}'
    data = Path(os.environ.get('XDG_DATA_HOME') or Path.home() / '.local/share')
    config = Path(os.environ.get('XDG_CONFIG_HOME') or Path.home() / '.config')
    css = data / 'themes' / name / 'gtk-4.0/gtk.css'
    if not css.is_file():
        raise RuntimeError(f'Mangler installert tema: {css}')
    target = config / 'gtk-4.0/gtk.css'
    desired = MARKER + f'@import url("{css.as_uri()}");\n'
    if not target.is_file() or target.read_text() != desired:
        # The installer backs up pre-existing overrides before enabling us.
        if target.exists() and (target.is_symlink() or not target.read_text().startswith(MARKER)):
            raise RuntimeError(f'{target} er endret manuelt. Kjør rice/install.sh for sikkerhetskopiering.')
        pending = target.with_name('.whitesur-rice.css')
        pending.unlink(missing_ok=True)
        pending.write_text(desired)
        pending.replace(target)
    if get('gtk-theme') != name:
        subprocess.run(['gsettings', 'set', INTERFACE, 'gtk-theme', name], check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--watch', action='store_true')
    args = parser.parse_args()
    if not args.watch:
        sync()
        return
    with subprocess.Popen(['gsettings', 'monitor', INTERFACE, 'color-scheme'],
                          stdout=subprocess.PIPE, text=True) as monitor:
        sync()
        for _ in monitor.stdout:
            sync()
        raise SystemExit(monitor.wait() or 1)


if __name__ == '__main__':
    main()
