#!/usr/bin/env python3
"""SB300 service: pairing agent + A2DP lock.

Every CHECK_SECONDS seconds the A2DP lock:
  - switches the card back to A2DP if it fell to HFP (8 kHz mono) or to "off",
  - reconnects A2DP if the speaker is connected but has no A2DP profile at all.
The HFP connection stays open, because the battery level arrives over it
(AT+IPHONEACCEV).

Usage: SB300_ADDRESS=AA:BB:CC:DD:EE:FF python3 sb300d.py   (run by systemd/sb300d.service)
"""
import json
import subprocess

import dbus
from dbus.mainloop.glib import DBusGMainLoop
from gi.repository import GLib

from sb300_agent import ADDRESS, BLUEZ, DEVICE, Agent, log, register

DEVICE_PATH = "/org/bluez/hci0/dev_" + ADDRESS.replace(":", "_")
CARD = "bluez_card." + ADDRESS.replace(":", "_")
A2DP_SINK_UUID = "0000110b-0000-1000-8000-00805f9b34fb"
A2DP_PROFILES = ("a2dp-sink", "a2dp-sink-sbc_xq")
CHECK_SECONDS = 10
MISSES_BEFORE_RECONNECT = 2  # leaves time for A2DP to come up while a connection is being set up


class A2dpLock:
    def __init__(self, bus):
        self.bus = bus
        self.misses = 0
        self.reconnecting = False

    def device(self, interface):
        return dbus.Interface(self.bus.get_object(BLUEZ, DEVICE_PATH), interface)

    def connected(self):
        try:
            return bool(self.device("org.freedesktop.DBus.Properties").Get(DEVICE, "Connected"))
        except dbus.DBusException:
            return False

    def card(self):
        output = subprocess.run(["pactl", "--format=json", "list", "cards"],
                                capture_output=True, text=True, timeout=5).stdout
        return next((card for card in json.loads(output or "[]") if card["name"] == CARD), None)

    def check(self):
        try:
            self.enforce()
        except Exception as error:  # the lock must never die
            log(f"ERROR {error!r}")
        return True  # keep the GLib timer running

    def enforce(self):
        if not self.connected():
            self.misses = 0
            return
        card = self.card()
        if card is None or card["active_profile"] in A2DP_PROFILES:
            self.misses = 0
            return
        profiles = card["profiles"]
        available = [name for name in A2DP_PROFILES
                     if profiles.get(name, {}).get("available")]
        if available:
            log(f"profile {card['active_profile']} -> {available[0]}")
            subprocess.run(["pactl", "set-card-profile", CARD, available[0]], timeout=5)
            self.misses = 0
            return
        self.misses += 1
        if self.misses >= MISSES_BEFORE_RECONNECT and not self.reconnecting:
            log(f"no A2DP (profile {card['active_profile']}), reconnecting")
            self.reconnecting = True
            self.misses = 0
            self.device(DEVICE).ConnectProfile(
                A2DP_SINK_UUID, reply_handler=self.reconnected,
                error_handler=self.reconnect_failed)

    def reconnected(self):
        self.reconnecting = False
        log("A2DP reconnected")

    def reconnect_failed(self, error):
        self.reconnecting = False
        log(f"A2DP reconnect failed: {error.get_dbus_name()}")


def main():
    DBusGMainLoop(set_as_default=True)
    bus = dbus.SystemBus()
    Agent(bus)
    bus.watch_name_owner(BLUEZ, lambda owner: register(bus, owner))
    lock = A2dpLock(bus)
    lock.check()
    GLib.timeout_add_seconds(CHECK_SECONDS, lock.check)
    log(f"A2DP lock active (every {CHECK_SECONDS} s)")
    GLib.MainLoop().run()


if __name__ == "__main__":
    main()
