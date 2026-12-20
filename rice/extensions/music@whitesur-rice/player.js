// SPDX-License-Identifier: GPL-2.0-or-later
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';

const ROOT = 'org.mpris.MediaPlayer2';
const PLAYER = ROOT + '.Player';
const PROPERTIES = 'org.freedesktop.DBus.Properties';
const EXTRA = 'org.gnome.Music.MiniPlayer';
const NAME = ROOT + '.org.gnome.Music.Mod';
const PATH = '/org/mpris/MediaPlayer2';

// A session exists only while Quick Settings is open. A unique destination
// prevents a late request from ever reaching a replacement Music process.
export class MusicSession {
    constructor(update) {
        this._update = update;
        this._watch = Gio.bus_watch_name(Gio.BusType.SESSION, NAME,
            Gio.BusNameWatcherFlags.NONE,
            (bus, name, owner) => this._connect(bus, owner),
            () => this._reset());
    }

    close() {
        Gio.bus_unwatch_name(this._watch);
        this._watch = 0;
        this._reset();
    }

    _reset() {
        this._cancel?.cancel();
        for (const id of this._subscriptions ?? [])
            this._bus.signal_unsubscribe(id);
        this._subscriptions = [];
        this._bus = null;
        this._state = null;
        this._update(null);
    }

    _connect(bus, owner) {
        if (!this._watch)
            return;
        this._reset();
        this._owner = owner;
        this._bus = bus;
        this._cancel = new Gio.Cancellable();
        const listen = (iface, signal, arg, fn) => bus.signal_subscribe(
            owner, iface, signal, PATH, arg, Gio.DBusSignalFlags.NONE,
            (conn, sender, path, i, s, args) => {
                if (this._state && sender === this._owner)
                    fn(...args.recursiveUnpack());
            });
        this._subscriptions = [
            listen(PROPERTIES, 'PropertiesChanged', PLAYER, (_, changes) => {
                const moved = 'PlaybackStatus' in changes || 'Rate' in changes ||
                    (changes.Metadata && this.track !== changes.Metadata['mpris:trackid']);
                this._merge(changes);
                if (moved && !('Position' in changes) && this._state.CanSeek &&
                    this._state.Metadata?.['xesam:title']) {
                    const revision = this._revision;
                    this._call(PROPERTIES, 'Get', '(ss)', [PLAYER, 'Position'], position => {
                        if (revision === this._revision)
                            this._merge({Position: position});
                    });
                }
            }),
            listen(PLAYER, 'Seeked', null, position => this._merge({Position: position})),
        ];
        this._call(PROPERTIES, 'GetAll', '(s)', [PLAYER], state => {
            this._state = {};
            this._revision = 0;
            this._merge(state);
        });
    }

    _merge(changes) {
        const newTrack = changes.Metadata && this.track !== changes.Metadata['mpris:trackid'];
        const position = changes.Position ?? (newTrack ? 0 : this.position);
        if ('Position' in changes || 'PlaybackStatus' in changes ||
            'Rate' in changes || newTrack) {
            this._start = GLib.get_monotonic_time();
            this._position = Math.max(0, position);
            this._revision++;
        }
        Object.assign(this._state, changes);
        this._update(this._state, changes);
    }

    get track() {
        return this._state?.Metadata?.['mpris:trackid'];
    }

    get position() {
        if (this._state?.PlaybackStatus !== 'Playing')
            return this._position ?? 0;
        return this._position + (GLib.get_monotonic_time() - this._start) *
            (this._state.Rate ?? 1);
    }

    _call(iface, method, signature = null, args = [], done = null, fallback = null) {
        const cancel = this._cancel;
        this._bus?.call(this._owner, PATH, iface, method,
            signature ? new GLib.Variant(signature, args) : null, null,
            Gio.DBusCallFlags.NO_AUTO_START, 2500, cancel, (bus, result) => {
                let reply;
                try {
                    reply = bus.call_finish(result);
                } catch (error) {
                    // Music may exit between any two events.
                    if (!cancel.is_cancelled() &&
                        !error.matches(Gio.DBusError, Gio.DBusError.NAME_HAS_NO_OWNER))
                        console.debug('WhiteSur Music', method, error.message);
                    if (!cancel.is_cancelled())
                        fallback?.();
                    return;
                }
                if (done && !cancel.is_cancelled())
                    done(...reply.recursiveUnpack());
            });
    }

    transport(method) {
        this._call(PLAYER, method);
    }

    raise() {
        this._call(ROOT, 'Raise');
    }

    set(property, value) {
        this._call(PROPERTIES, 'Set', '(ssv)', [PLAYER, property, new GLib.Variant('d', value)]);
    }

    seek(position) {
        if (this.track && this._state.CanSeek)
            this._call(PLAYER, 'SetPosition', '(ox)', [this.track, Math.round(position)]);
    }

    favorite() {
        this._call(EXTRA, 'ToggleFavorite', '(o)', [this.track]);
    }

    radioArt(done) {
        this._call(EXTRA, 'GetRadioArt', '(o)', [this.track], done, () => done(null));
    }

    passage(done) {
        this._call(EXTRA, 'GetPassage', '(o)', [this.track], done, () => done(['', '', 0]));
    }
}
