// SPDX-License-Identifier: GPL-2.0-or-later
import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Pango from 'gi://Pango';
import St from 'gi://St';

import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {Slider} from 'resource:///org/gnome/shell/ui/slider.js';

import {Cover} from './cover.js';
import {MusicSession} from './player.js';

const CENTER = Clutter.ActorAlign.CENTER;

function add(parent, child) {
    parent.add_child(child);
    return child;
}

function button(parent, name, clicked, style = '') {
    const actor = add(parent, new St.Button({accessible_name: name, can_focus: true,
        style_class: ('control ' + style).trim(), y_align: CENTER}));
    actor.connect('clicked', clicked);
    return actor;
}

function slider(parent, name, style, change) {
    const actor = add(parent, new Slider(0));
    actor.add_style_class_name(style);
    actor.accessible_name = name;
    actor.y_align = CENTER;
    actor.track_hover = true;
    let syncing = false;
    let dragging = false;
    actor.connect('drag-begin', () => dragging = true);
    actor.connect('drag-end', () => {
        dragging = false;
        change(actor.value);
    });
    actor.connect('notify::value', () => {
        if (!syncing && !dragging)
            change(actor.value);
    });
    actor.sync = value => {
        if (!dragging) {
            syncing = true;
            actor.value = value;
            syncing = false;
        }
    };
    return actor;
}

class Card {
    constructor(extension, menu, player) {
        this._compact = menu._grid.has_style_class_name('cc-compact');
        this._player = player;
        this._dir = extension.dir;
        this._settings = extension.getSettings();
        this._desktop = new Gio.Settings({schema_id: 'org.gnome.desktop.interface'});
        this.actor = new St.BoxLayout({style_class: 'rice-music', vertical: true});
        const row = add(this.actor, new St.BoxLayout({style_class: 'row'}));
        this._cover = new Cover(this._dir);
        row.add_child(this._cover.actor);
        const info = add(row, new St.BoxLayout({vertical: true, x_expand: true, y_align: CENTER}));
        const heading = add(info, new St.BoxLayout({style_class: 'heading'}));
        const labels = add(heading, new St.BoxLayout({vertical: true, x_expand: true}));
        this._title = add(labels, new St.Label({style_class: 'title'}));
        this._artist = add(labels, new St.Label({style_class: 'artist', opacity: 170}));
        this._text = button(heading, 'Show current passage', () => {
            extension.showText = this._text.checked;
            this._showPassage();
        });
        this._text.toggle_mode = true;
        this._text.checked = extension.showText ?? false;
        this._text.child = new St.Icon({icon_name: 'media-view-subtitles-symbolic', icon_size: 16});
        const expand = button(heading, 'Open Music', () => {
            player.raise();
            menu.close();
        });
        this._icon(expand, 'expand', 16);
        expand.opacity = 165;
        this._timeline = slider(info, 'Playback position', 'timeline',
            value => this._seek(value * this._length));
        const controls = add(this._compact ? this.actor : info, new St.BoxLayout({style_class: 'controls'}));
        // Balance both ends so revealing the volume slider doesn't move Play.
        const leading = add(controls, new St.BoxLayout({style_class: 'side', x_expand: true}));
        this._star = button(leading, 'Favorite', () => player.favorite());
        this._speed = button(leading, 'Change playback speed', () => {
            this._rates.visible = !this._rates.visible;
        }, 'speed');
        this._live = add(leading, new St.Label({style_class: 'live', text: 'LIVE', y_align: CENTER}));
        const transport = add(controls, new St.BoxLayout({style_class: 'transport'}));
        this._previous = button(transport, 'Previous', () => player.transport('Previous'));
        this._play = button(transport, 'Play', () => player.transport(
            this._radio && this._playing ? 'Stop' : 'PlayPause'), 'play');
        this._next = button(transport, 'Next', () => player.transport('Next'));
        this._volumeControls(controls);
        this._rates = add(this.actor, new St.BoxLayout({style_class: 'rates', visible: false}));
        this._choices = new Map();
        for (const rate of [.5, .75, 1, 1.25, 1.5, 1.75, 2]) {
            const choice = button(this._rates, rate + '×', () => {
                this._rates.hide();
                this._speed.grab_key_focus();
                player.set('Rate', rate);
            }, 'speed');
            choice.label = rate + '×';
            choice.x_expand = true;
            this._choices.set(rate, choice);
        }
        this._passage = add(this.actor, new St.Label({style_class: 'passage', visible: false,
            x_align: CENTER}));
        this._passage.clutter_text.set_line_alignment(Pango.Alignment.CENTER);
        this._passage.clutter_text.line_wrap = true;
        this._passage.clutter_text.line_wrap_mode = Pango.WrapMode.WORD_CHAR;
        this._passage.clutter_text.single_line_mode = false;
        this._passage.clutter_text.ellipsize = Pango.EllipsizeMode.END;
        this._settings.connectObject('changed::accent-color-light', () => this._theme(),
            'changed::accent-color-dark', () => this._theme(), this.actor);
        this._desktop.connectObject('changed::color-scheme', () => this._theme(), this.actor);
        this._theme();
        menu.addItem(this.actor, 2);
    }

    _icon(buttonActor, name, size) {
        const file = this._dir.resolve_relative_path('icons/music-' + name + '-symbolic.svg');
        buttonActor.child = new St.Icon({gicon: new Gio.FileIcon({file}), icon_size: size});
    }

    _theme() {
        const dark = this._desktop.get_string('color-scheme') === 'prefer-dark';
        this.actor.style_class = 'rice-music' + (dark ? ' dark' : '') +
            (this._compact ? ' compact' : '');
        const value = this._settings.get_string(dark ? 'accent-color-dark' : 'accent-color-light');
        const color = /^#[0-9a-f]{6}$/i.test(value) ? value : '#0860f2';
        this._timeline.style = this._volume.style =
            `-barlevel-active-background-color: ${color}; color: ${color};`;
        const rgb = color.slice(1).match(/../g).map(c => parseInt(c, 16));
        const text = rgb.map(c => Math.round(c * 0.62 + (dark ? 85 : 12)));
        this._accent = 'color: rgb(' + text.join(',') + ');';
        this._live.style = this._accent + `background-color: rgba(${rgb.join(',')},0.15);`;
        this._passage.style = this._accent;
        this._star.style = this._favorite ? this._accent : null;
        this._text.style = this._text.checked ? this._accent : null;
        this._updateRate();
    }

    _updateRate() {
        for (const [rate, choice] of this._choices)
            choice.style = rate === this._state?.Rate ? this._accent : null;
    }

    _volumeControls(row) {
        const right = add(row, new St.BoxLayout({style_class: 'side', x_expand: true}));
        const box = add(right, new St.BoxLayout({track_hover: true, reactive: true,
            x_expand: true, x_align: Clutter.ActorAlign.END}));
        this._volume = slider(box, 'Music volume', 'volume', value => this._player.set('Volume', value));
        this._volume.x_expand = false;
        this._mute = button(box, 'Mute Music', () => this._player.set('Volume',
            this._state.Volume ? 0 : this._settings.get_double('volume') || 1));
        const reveal = () => {
            const focus = global.stage.get_key_focus();
            const show = box.hover || !!(focus && box.contains(focus));
            this._volume.visible = show;
        };
        box.connect('notify::hover', reveal);
        global.stage.connectObject('notify::key-focus', reveal, this.actor);
        this._volume.hide();
    }

    _seek(position) {
        if (!this._length)
            return;
        const target = Math.clamp(position, 0, this._length);
        this._player.seek(target);
        this._timeline.sync(target / this._length);
    }

    update(state, changes) {
        this._state = state;
        const meta = state.Metadata;
        const id = meta['mpris:trackid'];
        const changed = this._id !== id;
        this._id = id;
        this._playing = state.PlaybackStatus === 'Playing';
        this._book = id.includes('/Audiobook/');
        this._radio = id.includes('/Radio/');
        this._length = Math.max(0, meta['mpris:length'] ?? 0);
        if (changed || changes.Metadata) {
            this._title.text = meta['xesam:title'];
            const artist = meta['xesam:artist']?.join(', ');
            const station = meta['music:station'] ?? 'NRJ France';
            this._artist.text = this._book ? 'Audiobook' : artist ?? '';
            if (this._radio) {
                this._artist.text = [artist, meta['xesam:title'] === station ? '' : station]
                    .filter(Boolean).join(' · ');
            }
            this._artist.visible = !!this._artist.text;
            if (changed || this._radio || this._art !== meta['mpris:artUrl']) {
                this._art = meta['mpris:artUrl'];
                this._cover.show(meta, this._radio ? 'radio' : this._book ? 'book' : 'song', this._player);
            }
            this._favorite = meta['xesam:userRating'] === 1;
            this._star.visible = !!meta['music:canFavorite'];
            this._star.child = new St.Icon({icon_name: this._favorite ?
                'starred-symbolic' : 'non-starred-symbolic', icon_size: 16});
            this._star.opacity = this._favorite ? 255 : 105;
            this._star.style = this._favorite ? this._accent : null;
            this._star.accessible_name = this._favorite ? 'Remove favorite' : 'Favorite';
            this._previous.visible = this._next.visible = !this._radio;
            this._previous.accessible_name = this._book ? 'Back 15 seconds' : 'Previous';
            this._next.accessible_name = this._book ? 'Forward 15 seconds' : 'Next';
            this._icon(this._previous, this._book ? 'back15' : 'previous', 20);
            this._icon(this._next, this._book ? 'forward15' : 'next', 20);
        }
        for (const [actor, canSkip] of [[this._previous, state.CanGoPrevious],
            [this._next, state.CanGoNext]]) {
            actor.can_focus = actor.reactive = !!canSkip;
            actor.opacity = actor.reactive ? 255 : 80;
        }
        if (changed || 'PlaybackStatus' in changes) {
            const action = this._playing ? this._radio ? 'stop' : 'pause' : 'play';
            this._icon(this._play, action, 22);
            this._play.accessible_name = action;
        }
        this._live.visible = this._radio && this._playing;
        this._speed.visible = this._book;
        if (changed)
            this._rates.hide();
        if (this._book && (changed || 'Rate' in changes)) {
            this._speed.label = state.Rate + '×';
            this._updateRate();
        }
        if ('Volume' in changes) {
            const volume = state.Volume;
            const level = volume === 0 ? 'muted' : volume < .34 ? 'low' : volume < .67 ? 'medium' : 'high';
            this._mute.child = new St.Icon({icon_name: 'audio-volume-' + level + '-symbolic', icon_size: 16});
            this._mute.accessible_name = volume ? 'Mute Music' : 'Unmute Music';
            this._volume.sync(volume);
        }
        this._timeline.visible = !!(this._length && state.CanSeek && !this._radio);
        if (changed || changes.Metadata || 'Position' in changes || 'Rate' in changes ||
            'PlaybackStatus' in changes) {
            this._syncProgress();
            this._readPassage();
        }
    }

    _syncProgress() {
        const tick = () => {
            const position = this._player.position;
            this._timeline.sync(position / this._length);
            if (this._nextLine && position >= this._nextLine)
                this._readPassage();
            return GLib.SOURCE_CONTINUE;
        };
        if (this._timeline.visible)
            tick();
        if (this._playing && this._timeline.visible) {
            this._timer ??= GLib.timeout_add(GLib.PRIORITY_DEFAULT, 250, tick);
        } else {
            this._stopTimer();
        }
    }

    _stopTimer() {
        if (this._timer)
            GLib.Source.remove(this._timer);
        this._timer = null;
    }

    _readPassage() {
        this._passageRequest = null;
        this._nextLine = null;
        if (!this._book || !this._state.Metadata['music:passage']) {
            this._text.hide();
            this._passage.hide();
            return;
        }
        const request = this._passageRequest = {};
        this._player.passage(([chapter, line, until]) => {
            if (request !== this._passageRequest)
                return;
            this._artist.text = chapter || 'Audiobook';
            this._text.visible = !!(line || until);
            this._passage.text = line;
            // Quick Settings asks for row height before it assigns a width.
            // Measure at the card's content width so wrapped lines fit as well.
            const scale = St.ThemeContext.get_for_stage(global.stage).scale_factor;
            const [min, natural] = this._passage.clutter_text.get_preferred_height(
                (this._compact ? 244 : 338) * scale);
            this._lineHeight = Math.ceil(Math.min(natural, 3 * min) / scale);
            // A delayed seek can briefly leave the clock ahead of Music.
            this._nextLine = until && Math.max(until, this._player.position + 200000);
            this._showPassage();
        });
    }

    _showPassage() {
        this._text.style = this._text.checked ? this._accent : null;
        this._passage.visible = !!(this._text.visible && this._text.checked && this._passage.text);
        if (this._passage.visible)
            this._passage.style = this._accent + `height: ${this._lineHeight}px;`;
    }

    destroy() {
        this._stopTimer();
        this._passageRequest = null;
        this._cover.clear();
        this.actor.destroy();
    }
}

export default class Music extends Extension {
    enable() {
        this._menu = Main.panel.statusArea.quickSettings.menu;
        this._signal = this._menu.connect('open-state-changed', (_, open) => this._open(open));
        if (this._menu.isOpen)
            this._open(true);
    }

    _open(open) {
        if (!open) {
            this._session?.close();
            this._session = null;
        } else if (!this._session) {
            this._session = new MusicSession((state, changes) => {
                const meta = state?.Metadata;
                if (!meta?.['xesam:title'] || !meta['mpris:trackid']) {
                    this._card?.destroy();
                    this._card = null;
                    return;
                }
                this._card ??= new Card(this, this._menu, this._session);
                this._card.update(state, changes);
            });
        }
    }

    disable() {
        this._menu.disconnect(this._signal);
        this._open(false);
        this._menu = null;
    }
}
