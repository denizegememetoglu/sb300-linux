"""Shared setting: the Bluetooth address of the speaker.

Every tool in this repository reads it from the SB300_ADDRESS environment variable.
"""
import os
import re
import sys


def speaker_address():
    value = os.environ.get("SB300_ADDRESS", "").strip().upper()
    if not re.fullmatch(r"([0-9A-F]{2}:){5}[0-9A-F]{2}", value):
        sys.exit("Set SB300_ADDRESS to the Bluetooth address of the speaker, for example "
                 "SB300_ADDRESS=AA:BB:CC:DD:EE:FF (see `bluetoothctl devices`).")
    return value
