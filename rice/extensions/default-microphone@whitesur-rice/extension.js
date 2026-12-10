import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import GObject from 'gi://GObject';
import Gvc from 'gi://Gvc';

import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';

export default class DefaultMicrophone extends Extension {
    enable() {
        const quick = Main.panel.statusArea.quickSettings;
        this._indicator = quick._volumeInput;
        this._input = this._indicator._input;
        this._control = this._indicator._control;
        this._menu = quick.menu;
        const sync = () => this._sync();
        const after = GObject.ConnectFlags.AFTER;
        this._control.connectObject(
            'default-source-changed', sync, after,
            'active-input-update', sync, after,
            'input-added', sync, after,
            'input-removed', sync, after,
            'stream-added', sync, after,
            'stream-removed', sync, after,
            'state-changed', () => this._startMonitor(), after, this);
        // Refresh the initial snapshot if WirePlumber replaced the metadata
        // object while PipeWire itself and the Pulse connection stayed alive.
        this._menu.connectObject('open-state-changed', (_menu, open) => {
            if (open)
                this._startMonitor();
        }, this);
        this._startMonitor();
    }

    _startMonitor() {
        this._stopMonitor();
        this._sync();
        if (this._control.get_state() !== Gvc.MixerControlState.READY)
            return;
        const cancel = new Gio.Cancellable();
        this._cancel = cancel;
        this._readDefault(cancel).catch(error => {
            if (!cancel.is_cancelled())
                console.error(error);
        });
    }

    async _readDefault(cancel) {
        try {
            // With no value argument pw-metadata only observes node metadata.
            const proc = Gio.Subprocess.new(
                ['stdbuf', '-oL', 'pw-metadata', '-m', '-n', 'default', '0'],
                Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_SILENCE);
            this._process = proc;
            const input = new Gio.DataInputStream({base_stream: proc.get_stdout_pipe()});
            while (!cancel.is_cancelled()) {
                const [line] = await input.read_line_async(GLib.PRIORITY_DEFAULT, cancel);
                if (line === null || cancel.is_cancelled())
                    break;
                const text = new TextDecoder().decode(line);
                const match = /^update: id:0 key:'default\.audio\.source' value:'(.*)' type:'[^']*'$/.exec(text);
                if (match)
                    this._name = JSON.parse(match[1]).name;
                else if (text === "remove: id:0 key:'default.audio.source'" || text === 'remove: id:0 all keys')
                    this._name = null;
                else
                    continue;
                this._sync();
            }
        } finally {
            if (!cancel.is_cancelled()) {
                this._name = null;
                this._sync();
                this._retry = GLib.timeout_add_seconds(GLib.PRIORITY_DEFAULT, 2, () => {
                    this._retry = 0;
                    this._startMonitor();
                    return GLib.SOURCE_REMOVE;
                });
            }
        }
    }

    _sync() {
        const source = this._name
            ? this._control.get_sources().find(s => s.get_name() === this._name) ?? null
            : null;
        if (this._input.stream !== source)
            this._input.stream = source;
        const device = source && this._control.lookup_device_from_stream(source);
        this._input._setActiveDevice(device?.get_id() ?? 0);
    }

    _stopMonitor() {
        if (this._retry)
            GLib.Source.remove(this._retry);
        this._retry = 0;
        this._cancel?.cancel();
        this._cancel = null;
        this._process?.force_exit();
        this._process = null;
        this._name = null;
    }

    disable() {
        this._menu.disconnectObject(this);
        this._control.disconnectObject(this);
        this._stopMonitor();
        this._indicator._readInput();
        const source = this._input.stream;
        const device = source && this._control.lookup_device_from_stream(source);
        this._input._setActiveDevice(device?.get_id() ?? 0);
        this._menu = this._indicator = this._input = this._control = null;
    }
}
