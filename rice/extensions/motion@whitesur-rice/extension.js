// SPDX-License-Identifier: GPL-2.0-or-later
import Clutter from 'gi://Clutter';
import Meta from 'gi://Meta';

import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';

function adjustMotion(_wm, actor) {
    if (actor.meta_window?.get_window_type() !== Meta.WindowType.NORMAL)
        return;

    // Adjust the transitions already created by GNOME Shell 46. Shell retains
    // the dock target, completion handlers and reduced-motion behaviour.
    for (const property of ['x', 'y', 'scale-x', 'scale-y', 'opacity']) {
        const transition = actor.get_transition(property);
        if (transition?.get_progress_mode() !== Clutter.AnimationMode.EASE_OUT_EXPO)
            continue;
        transition.set_progress_mode(Clutter.AnimationMode.EASE_IN_OUT_SINE);
        transition.set_duration(Math.max(1, Math.round(transition.get_duration() * 0.75)));
    }
}

export default class WindowMotion extends Extension {
    enable() {
        this._signals = ['minimize', 'unminimize'].map(signal =>
            global.window_manager.connect_after(signal, adjustMotion));
    }

    disable() {
        for (const id of this._signals)
            global.window_manager.disconnect(id);
        this._signals = [];
    }
}
