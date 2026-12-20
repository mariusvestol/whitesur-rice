// SPDX-License-Identifier: GPL-2.0-or-later
// Run with GIO_USE_VFS=local dbus-run-session -- gjs -m rice/check-music.js
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';

import {MusicSession} from './extensions/music@whitesur-rice/player.js';

const bus = Gio.DBus.session;
const name = 'org.mpris.MediaPlayer2.org.gnome.Music.Mod';
const path = '/org/mpris/MediaPlayer2';
const track = '/org/gnome/GnomeMusic/TrackList/test';
const iface = 'org.mpris.MediaPlayer2.Player';
const dbus = 'org.freedesktop.DBus';
const calls = [];
const player = {
    PlaybackStatus: 'Paused',
    Rate: 1,
    Volume: 0.4,
    Position: 12e6,
    CanSeek: true,
    Metadata: {
        'mpris:trackid': new GLib.Variant('o', track),
        'xesam:title': new GLib.Variant('s', 'Test'),
    },
    PlayPause() {
        calls.push('PlayPause');
    },
    SetPosition(id, position) {
        calls.push([id, position]);
    },
};
const object = Gio.DBusExportedObject.wrapJSObject(`
    <node><interface name="${iface}">
        <property name="Metadata" type="a{sv}" access="read"/>
        <property name="PlaybackStatus" type="s" access="read"/>
        <property name="Rate" type="d" access="readwrite"/>
        <property name="Position" type="x" access="read"/>
        <property name="Volume" type="d" access="readwrite"/>
        <property name="CanSeek" type="b" access="read"/>
        <method name="PlayPause"/>
        <method name="SetPosition"><arg type="o" direction="in"/><arg type="x" direction="in"/></method>
        <signal name="Seeked"><arg type="x"/></signal>
    </interface></node>`, player);

function check(value, message) {
    if (!value)
        throw new Error(message);
}

function waitFor(predicate) {
    return new Promise((resolve, reject) => {
        const deadline = GLib.get_monotonic_time() + 2000000;
        GLib.timeout_add(GLib.PRIORITY_DEFAULT, 10, () => {
            if (predicate())
                resolve();
            else if (GLib.get_monotonic_time() < deadline)
                return GLib.SOURCE_CONTINUE;
            else
                reject(new Error('Timed out waiting for ' + predicate));
            return GLib.SOURCE_REMOVE;
        });
    });
}

const [running] = bus.call_sync(dbus, '/org/freedesktop/DBus', dbus, 'NameHasOwner',
    new GLib.Variant('(s)', [name]), null, Gio.DBusCallFlags.NONE, 1000, null).deepUnpack();
check(!running, 'Use dbus-run-session to avoid controlling a running Music instance');
let state;
let changes = 0;
const session = new MusicSession(value => {
    state = value;
    changes++;
});
await waitFor(() => state === null);
object.export(bus, path);
const ownName = () => Gio.bus_own_name_on_connection(bus, name,
    Gio.BusNameOwnerFlags.DO_NOT_QUEUE, null, null);
let owner = ownName();
await waitFor(() => state?.Metadata?.['xesam:title'] === 'Test');
check(session.track === track && session.position === 12e6, 'Bad initial track');
session.transport('PlayPause');
session.set('Volume', 0.7);
session.seek(2420000.1);
await waitFor(() => calls.length === 2 && player.Volume === 0.7);
check(calls[0] === 'PlayPause' && calls[1][0] === track && calls[1][1] === 2420000,
    'Play or seek was misdirected');
object.emit_signal('Seeked', new GLib.Variant('(x)', [9e6]));
await waitFor(() => session.position === 9e6);
player.Position = 9e6;
object.emit_property_changed('PlaybackStatus', new GLib.Variant('s', 'Playing'));
await waitFor(() => session.position > 9e6);
Gio.bus_unown_name(owner);
await waitFor(() => state === null);
owner = ownName();
await waitFor(() => session.track === track);
session.close();
const closed = changes;
object.emit_signal('Seeked', new GLib.Variant('(x)', [3e6]));
Gio.bus_unown_name(owner);
object.unexport();
await new Promise(resolve => GLib.timeout_add(GLib.PRIORITY_DEFAULT, 50, () => {
    resolve();
    return GLib.SOURCE_REMOVE;
}));
check(state === null && closed === changes, 'Callbacks outlived the menu');
print('Music session passed');
