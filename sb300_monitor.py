#!/usr/bin/env python3
"""Connection logger for the Philips SB300 (read-only).

Writes BlueZ events (connect, disconnect reason, audio stream state) and, every
30 seconds, the state of the connection and of the USB adapter to
sb300_events.log with a timestamp. It writes nothing to the device or to any
setting.

Usage: SB300_ADDRESS=AA:BB:CC:DD:EE:FF python3 sb300_monitor.py [duration_seconds]
       (default 10800 = 3 hours)
"""
import os
import re
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

from sb300_config import speaker_address

ADDR = speaker_address()
DBUS_ID = ADDR.replace(":", "_")
LOG = Path(__file__).with_name("sb300_events.log")
# USB device of the Bluetooth adapter. 1-10 is the Intel 9560 in a ThinkPad T490s; see `lsusb -t`.
USB_ADAPTER = Path(os.environ.get("SB300_USB_DEVICE", "/sys/bus/usb/devices/1-10")) / "power/runtime_status"
DURATION = int(sys.argv[1]) if len(sys.argv) > 1 else 10800
HEARTBEAT_SECONDS = 30
ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]|\r")
KEYWORDS = (ADDR, DBUS_ID, "Reason", "SIGNAL", "Transport", "Player")

lock = threading.Lock()
stop = threading.Event()


def log(kind, message):
    stamp = datetime.now().isoformat(timespec="seconds")
    with lock, LOG.open("a") as handle:
        handle.write(f"{stamp} [{kind}] {message}\n")


def device_state():
    result = subprocess.run(
        ["bluetoothctl", "info", ADDR], capture_output=True, text=True, timeout=10
    )
    fields = {}
    for line in result.stdout.splitlines():
        key, _, value = line.strip().partition(":")
        if key in ("Connected", "Paired", "Trusted", "Battery Percentage"):
            fields[key] = value.strip()
    return fields


def transport_state():
    result = subprocess.run(
        ["busctl", "get-property", "org.bluez", f"/org/bluez/hci0/dev_{DBUS_ID}/sep1/fd0",
         "org.bluez.MediaTransport1", "State"], capture_output=True, text=True, timeout=10
    )
    return result.stdout.split()[-1].strip('"') if result.returncode == 0 else "none"


def heartbeat():
    while not stop.is_set():
        try:
            state = device_state()
            usb = USB_ADAPTER.read_text().strip() if USB_ADAPTER.exists() else "?"
            log("STATE", f"connected={state.get('Connected', '?')} "
                         f"battery={state.get('Battery Percentage', '?')} usb_adapter={usb} "
                         f"a2dp={transport_state()}")
        except Exception as error:  # the logger must never die
            log("ERROR", repr(error))
        stop.wait(HEARTBEAT_SECONDS)


def main():
    log("START", f"duration={DURATION}s device={ADDR}")
    threading.Thread(target=heartbeat, daemon=True).start()
    process = subprocess.Popen(
        ["bluetoothctl"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT, text=True, bufsize=1,
    )
    threading.Timer(DURATION, process.terminate).start()
    try:
        for raw in process.stdout:
            line = ANSI.sub("", raw).strip()
            if line and any(word in line for word in KEYWORDS):
                log("EVENT", line)
    finally:
        stop.set()
        log("END", "logger stopped")


if __name__ == "__main__":
    main()
