#!/usr/bin/env python3
"""Publish the user's selected desktop background for the shared login screen."""
import argparse
import os
from pathlib import Path
import sys
import tempfile

import gi
gi.require_version('Gdk', '3.0')
gi.require_version('GdkPixbuf', '2.0')
gi.require_version('GnomeDesktop', '3.0')
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, GnomeDesktop


def destination():
    return Path('/var/lib/whitesur-rice/login-backgrounds') / str(os.getuid()) / 'background.png'


def screen_size():
    initialized, _ = Gdk.init_check([])
    display = Gdk.Display.get_default() if initialized else None
    monitor = (display.get_primary_monitor() or display.get_monitor(0)) if display else None
    if not monitor:
        return 1920, 1080
    area = monitor.get_geometry()
    scale = min(monitor.get_scale_factor(), 4096 / max(area.width, area.height))
    return round(area.width * scale), round(area.height * scale)


def render(background, interface, size):
    uri = background.get_string('picture-uri')
    if interface.get_string('color-scheme') == 'prefer-dark':
        uri = background.get_string('picture-uri-dark') or uri
    theme = GnomeDesktop.BG()
    theme.load_from_preferences(background)
    if background.get_string('picture-options') != 'none' and uri:
        filename = Gio.File.new_for_uri(uri).get_path()
        if not filename:
            raise ValueError('Bakgrunnen må være en lokal fil.')
        source = Path(filename)
        # Validate before exporting so a missing/invalid image keeps the last
        # working login background. XML slideshows export the current frame.
        if source.suffix.lower() == '.xml':
            slideshow = GnomeDesktop.BGSlideShow.new(str(source))
            slideshow.load()
            source = Path(slideshow.get_current_slide(*size).file1)
        info, _, _ = GdkPixbuf.Pixbuf.get_file_info(str(source))
        if info is None:
            raise ValueError('Kunne ikke lese bildet som er valgt som bakgrunn.')
        theme.set_filename(filename)
    else:
        theme.set_filename('')
    pixels = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, False, 8, *size)
    theme.draw(pixels)
    _, content = pixels.save_to_bufferv('png', ['compression'], ['6'])
    return content


def sync(target, background, interface, size):
    # Provisioned once by the root installer; this process never invokes sudo.
    if not target.parent.is_dir():
        raise ValueError('Bakgrunnsdeling er ikke aktivert. Kjør ./update.sh --only rice med sudo-passord.')
    content = render(background, interface, size)
    if target.is_file() and not target.is_symlink() and target.read_bytes() == content:
        if target.stat().st_mode & 0o777 != 0o644:
            target.chmod(0o644)
        return False
    descriptor, name = tempfile.mkstemp(prefix='.background-', dir=target.parent)
    pending = Path(name)
    try:
        with os.fdopen(descriptor, 'wb') as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        pending.chmod(0o644)
        pending.replace(target)
    finally:
        pending.unlink(missing_ok=True)
    print('Innloggingsbakgrunnen følger nå valgt skrivebordsbakgrunn.', flush=True)
    return True


def watch(target, background, interface, size):
    pending = None

    def update():
        nonlocal pending
        pending = None
        try:
            sync(target, background, interface, size)
        except (OSError, ValueError, TypeError, GLib.Error) as error:
            print(f'Innloggingsbakgrunn: {error}', file=sys.stderr, flush=True)
        return GLib.SOURCE_REMOVE

    def changed(*_):
        nonlocal pending
        if pending is not None:
            GLib.source_remove(pending)
        pending = GLib.timeout_add(300, update)

    # Keep the settings objects alive so GSettings continues emitting signals.
    background.connect('changed', changed)
    interface.connect('changed::color-scheme', changed)
    update()
    GLib.MainLoop().run()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--watch', action='store_true')
    args = parser.parse_args()
    if os.geteuid() == 0:
        parser.error('Kjør som skrivebordsbrukeren, uten sudo.')
    background = Gio.Settings.new('org.gnome.desktop.background')
    interface = Gio.Settings.new('org.gnome.desktop.interface')
    if args.watch:
        watch(destination(), background, interface, screen_size())
    else:
        try:
            sync(destination(), background, interface, screen_size())
        except (OSError, ValueError, TypeError, GLib.Error) as error:
            parser.exit(1, f'Innloggingsbakgrunn: {error}\n')


if __name__ == '__main__':
    main()
