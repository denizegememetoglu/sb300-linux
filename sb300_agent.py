#!/usr/bin/env python3
"""Persistent BlueZ pairing agent for the Philips SB300.

Without an agent on the system, the speaker's request to pair again or to renew
its link key is rejected with "Authentication attempt without agent", and the
only way out was to forget the device and pair it from scratch. This agent:
  - accepts pairing requests only from the devices in ALLOWED,
  - authorises services for devices that are already paired,
  - marks a device it accepted as Trusted,
  - registers itself again when bluetoothd restarts.

Usage: SB300_ADDRESS=AA:BB:CC:DD:EE:FF python3 sb300_agent.py
"""
import dbus
import dbus.service
from dbus.mainloop.glib import DBusGMainLoop
from gi.repository import GLib

from sb300_config import speaker_address

ADDRESS = speaker_address()
ALLOWED = {ADDRESS}
AGENT_PATH = "/org/bluez/sb300_agent"
BLUEZ = "org.bluez"
DEVICE = "org.bluez.Device1"
CAPABILITY = "NoInputNoOutput"


class Rejected(dbus.DBusException):
    _dbus_error_name = "org.bluez.Error.Rejected"


def log(message):
    print(message, flush=True)


class Agent(dbus.service.Object):
    def __init__(self, bus):
        super().__init__(bus, AGENT_PATH)
        self.bus = bus

    def properties(self, device):
        return dbus.Interface(self.bus.get_object(BLUEZ, device),
                              "org.freedesktop.DBus.Properties")

    def address(self, device):
        return str(self.properties(device).Get(DEVICE, "Address"))

    def allow_pairing(self, device, request):
        address = self.address(device)
        if address not in ALLOWED:
            log(f"REJECT {request} {address}")
            raise Rejected(f"{address} is not on the allow list")
        log(f"ACCEPT {request} {address}")
        self.properties(device).Set(DEVICE, "Trusted", dbus.Boolean(True))

    @dbus.service.method("org.bluez.Agent1", in_signature="", out_signature="")
    def Release(self):
        log("agent released by BlueZ")

    @dbus.service.method("org.bluez.Agent1", in_signature="os", out_signature="")
    def AuthorizeService(self, device, uuid):
        address = self.address(device)
        if address in ALLOWED or self.properties(device).Get(DEVICE, "Paired"):
            log(f"ACCEPT AuthorizeService {address} {uuid}")
            return
        log(f"REJECT AuthorizeService {address} {uuid}")
        raise Rejected("device is not paired")

    @dbus.service.method("org.bluez.Agent1", in_signature="o", out_signature="")
    def RequestAuthorization(self, device):
        self.allow_pairing(device, "RequestAuthorization")

    @dbus.service.method("org.bluez.Agent1", in_signature="ou", out_signature="")
    def RequestConfirmation(self, device, passkey):
        self.allow_pairing(device, f"RequestConfirmation {passkey:06d}")

    @dbus.service.method("org.bluez.Agent1", in_signature="o", out_signature="s")
    def RequestPinCode(self, device):
        self.allow_pairing(device, "RequestPinCode")
        return "0000"

    @dbus.service.method("org.bluez.Agent1", in_signature="o", out_signature="u")
    def RequestPasskey(self, device):
        self.allow_pairing(device, "RequestPasskey")
        return dbus.UInt32(0)

    @dbus.service.method("org.bluez.Agent1", in_signature="os", out_signature="")
    def DisplayPinCode(self, device, pincode):
        log(f"PIN {self.address(device)} {pincode}")

    @dbus.service.method("org.bluez.Agent1", in_signature="ouq", out_signature="")
    def DisplayPasskey(self, device, passkey, entered):
        log(f"PASSKEY {self.address(device)} {passkey:06d}")

    @dbus.service.method("org.bluez.Agent1", in_signature="", out_signature="")
    def Cancel(self):
        log("request cancelled")


def register(bus, owner):
    if not owner:
        log("bluetoothd is not running, waiting")
        return
    manager = dbus.Interface(bus.get_object(BLUEZ, "/org/bluez"),
                             "org.bluez.AgentManager1")
    manager.RegisterAgent(AGENT_PATH, CAPABILITY)
    manager.RequestDefaultAgent(AGENT_PATH)
    log(f"agent registered ({CAPABILITY}), allowed: {', '.join(sorted(ALLOWED))}")


def main():
    DBusGMainLoop(set_as_default=True)
    bus = dbus.SystemBus()
    Agent(bus)
    bus.watch_name_owner(BLUEZ, lambda owner: register(bus, owner))
    GLib.MainLoop().run()


if __name__ == "__main__":
    main()
