#!/usr/bin/env python3
"""Reconnect missing Bluetooth stereo profiles."""
import json
import subprocess
import time

from gi.repository import Gio, GLib

A2DP_SINK = '0000110b-0000-1000-8000-00805f9b34fb'
DEVICE = 'org.bluez.Device1'


def pipewire_snapshot():
    value = json.loads(subprocess.check_output(['pw-dump'], text=True, timeout=5))
    if not isinstance(value, list):
        raise ValueError('Uventet svar fra PipeWire.')
    return value


def bluez_devices():
    bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
    objects = bus.call_sync('org.bluez', '/', 'org.freedesktop.DBus.ObjectManager', 'GetManagedObjects',
                            None, GLib.VariantType.new('(a{oa{sa{sv}}})'),
                            Gio.DBusCallFlags.NO_AUTO_START, 3000, None).unpack()[0]
    return {path: interfaces[DEVICE] for path, interfaces in objects.items() if DEVICE in interfaces}


def connect_a2dp(path):
    bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
    bus.call_sync('org.bluez', path, DEVICE, 'ConnectProfile', GLib.Variant('(s)', (A2DP_SINK,)),
                  None, Gio.DBusCallFlags.NO_AUTO_START, 8000, None)


def capturing(snapshot):
    # A recording app may need HFP. Defer repairs until it has stopped capturing,
    # even if the graph cannot tell us which physical microphone it currently uses.
    return any(item.get('type') == 'PipeWire:Interface:Node'
               and item.get('info', {}).get('props', {}).get('media.class') == 'Stream/Input/Audio'
               and item.get('info', {}).get('state') == 'running' for item in snapshot)


def cards(snapshot):
    return {item['info']['props']['api.bluez5.path']: item['info'] for item in snapshot
            if item.get('type') == 'PipeWire:Interface:Device'
            and item.get('info', {}).get('props', {}).get('device.api') == 'bluez5'
            and item['info']['props'].get('api.bluez5.path')}


def has_stereo(card):
    return any(profile.get('name', '').startswith('a2dp-sink') and profile.get('available') != 'no'
               for profile in card.get('params', {}).get('EnumProfile', []))


def needs_stereo(device, card):
    return (device.get('Connected') is True and device.get('Paired') is True
            and device.get('ServicesResolved') is True
            and A2DP_SINK in device.get('UUIDs', [])
            and bool(card.get('params', {}).get('Profile'))
            and all(profile.get('name') != 'off' for profile in card['params']['Profile'])
            and not has_stereo(card))


def repair_bluetooth():
    try:
        snapshot = pipewire_snapshot()
        available = cards(snapshot)
        if not available:
            print('Bluetooth: ingen lydkort å reparere nå.')
            return
        if capturing(snapshot):
            print('Bluetooth: mikrofonen er i bruk; eventuell stereoreparasjon venter til neste oppdatering.')
            return
        devices = bluez_devices()
        candidates = [path for path, card in available.items() if needs_stereo(devices.get(path, {}), card)]
    except (OSError, ValueError, GLib.Error, subprocess.SubprocessError) as error:
        print(f'Bluetooth-sjekken kunne ikke kjøres nå: {error}')
        return
    if not candidates:
        print('Bluetooth: ingen manglende stereoprofiler på tilkoblede lydkort.')
    for path in candidates:
        try:
            # Recheck immediately before touching the device; a call or disconnect
            # may have begun while querying BlueZ. Never select a card profile,
            # disconnect devices, restart audio services or change default nodes.
            snapshot = pipewire_snapshot()
            if capturing(snapshot):
                print('Bluetooth: ny mikrofonbruk oppdaget; reparasjonen utsettes.')
                return
            if not needs_stereo(bluez_devices().get(path, {}), cards(snapshot).get(path, {})):
                continue
            label = devices[path].get('Alias', 'Bluetooth-lydenheten')
            print(f'Bluetooth: kobler til manglende A2DP-stereo for {label}.')
            connect_a2dp(path)
            # A successful D-Bus call alone does not prove that PipeWire has stereo.
            for _ in range(4):
                if has_stereo(cards(pipewire_snapshot()).get(path, {})):
                    print(f'Bluetooth: stereoprofilen er tilgjengelig for {label}.')
                    break
                time.sleep(0.5)
            else:
                print(f'Bluetooth: A2DP ble forespurt, men stereo er ennå ikke tilgjengelig for {label}.')
        except (OSError, ValueError, GLib.Error, subprocess.SubprocessError) as error:
            print(f'Bluetooth: stereoprofilen kunne ikke gjenopprettes nå: {error}')
