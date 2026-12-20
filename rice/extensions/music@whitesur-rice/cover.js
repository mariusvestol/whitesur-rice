// SPDX-License-Identifier: GPL-2.0-or-later
import Clutter from 'gi://Clutter';
import Cogl from 'gi://Cogl';
import GdkPixbuf from 'gi://GdkPixbuf';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import St from 'gi://St';

function localFile(uri) {
    if (typeof uri !== 'string' || !uri.startsWith('file:///'))
        return null;
    const file = Gio.File.new_for_uri(uri);
    return file.is_native() ? file : null;
}

function candidates(meta, mode) {
    const files = [localFile(meta['mpris:artUrl'])];
    let folder;
    if (mode === 'book') {
        folder = localFile(meta['xesam:url'])?.get_parent();
    } else if (mode === 'radio') {
        // Music encodes its station ID as ASCII hex in the track object path.
        const hex = meta['mpris:trackid'].split('/').pop();
        if (/^(?:[0-9a-f]{2}){1,64}$/i.test(hex)) {
            const id = hex.replace(/../g, pair => String.fromCharCode(parseInt(pair, 16)));
            if (/^[\w-]+$/.test(id)) {
                folder = Gio.File.new_for_path(GLib.get_user_data_dir())
                    .resolve_relative_path('gnome-music-mod/radio-covers/' + id);
            }
        }
    }
    if (folder) {
        for (const name of ['cover.jpg', 'cover.png', 'cover.jpeg'])
            files.push(folder.get_child(name));
    }
    return files.filter(Boolean);
}

// Decode a small thumbnail off the Shell thread. St backgrounds can load
// full-resolution artwork and don't reliably clip images to rounded corners.
function load(file, cancel, done) {
    const priority = GLib.PRIORITY_DEFAULT;
    file.query_info_async('standard::size,standard::type', Gio.FileQueryInfoFlags.NONE,
        priority, cancel, (source, result) => {
            try {
                const info = source.query_info_finish(result);
                if (info.get_file_type() !== Gio.FileType.REGULAR ||
                    info.get_size() > 8 * 1024 * 1024) {
                    done(null);
                    return;
                }
            } catch {
                done(null);
                return;
            }
            source.read_async(priority, cancel, (f, res) => {
                let stream;
                try {
                    stream = f.read_finish(res);
                } catch {
                    done(null);
                    return;
                }
                done(stream);
            });
        });
}

export class Cover {
    constructor(dir) {
        this._radio = new Gio.FileIcon({file: dir.resolve_relative_path('icons/music-radio-symbolic.svg')});
        this._icon = new St.Icon({icon_size: 40, opacity: 135});
        this.actor = new St.Bin({style_class: 'art', child: this._icon,
            y_align: Clutter.ActorAlign.CENTER});
    }

    clear() {
        this._cancel?.cancel();
        this.actor.content = null;
        this.actor.style = null;
        this._icon.show();
    }

    show(meta, mode, player) {
        this.clear();
        this._icon.gicon = mode === 'radio' ? this._radio :
            new Gio.ThemedIcon({name: 'audio-x-generic-symbolic'});
        const cancel = this._cancel = new Gio.Cancellable();
        const files = candidates(meta, mode);
        const size = 96 * St.ThemeContext.get_for_stage(global.stage).scale_factor;
        const next = () => {
            if (!cancel.is_cancelled() && files.length)
                load(files.shift(), cancel, decode);
        };
        const decode = stream => {
            if (!stream) {
                next();
                return;
            }
            GdkPixbuf.Pixbuf.new_from_stream_at_scale_async(stream, size, size, true,
                cancel, (source, result) => {
                    stream.close_async(GLib.PRIORITY_DEFAULT, null, null);
                    try {
                        const pixbuf = GdkPixbuf.Pixbuf.new_from_stream_finish(result);
                        if (!cancel.is_cancelled())
                            this._paint(pixbuf);
                    } catch {
                        next();
                    }
                });
        };
        if (mode === 'radio' && meta['music:radioArt']) {
            player.radioArt(bytes => {
                if (cancel.is_cancelled())
                    return;
                if (bytes?.length && bytes.length <= 128 * 1024)
                    decode(Gio.MemoryInputStream.new_from_bytes(new GLib.Bytes(bytes)));
                else
                    next();
            });
        } else {
            next();
        }
    }

    _paint(pixbuf) {
        const rgba = pixbuf.add_alpha(false, 0, 0, 0);
        const {width, height, rowstride} = rgba;
        const pixels = rgba.get_pixels();
        const radius = Math.min(width, height) * 0.09;
        for (let y = 0; y < radius; y++) {
            for (let x = 0; x < radius; x++) {
                const opacity = Math.clamp(radius + .5 - Math.hypot(
                    radius - x - .5, radius - y - .5), 0, 1);
                for (const row of [y, height - 1 - y]) {
                    for (const col of [x, width - 1 - x])
                        pixels[row * rowstride + col * 4 + 3] *= opacity;
                }
            }
        }
        const image = new Clutter.Image();
        image.set_data(pixels, Cogl.PixelFormat.RGBA_8888, width, height, rowstride);
        const [r, g, b] = rgba.scale_simple(1, 1, GdkPixbuf.InterpType.BILINEAR).get_pixels();
        this.actor.style = `box-shadow: 0 2px 14px 0 rgba(${r},${g},${b},0.32);`;
        this.actor.content = image;
        this._icon.hide();
    }
}
