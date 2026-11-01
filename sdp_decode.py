#!/usr/bin/env python3
"""Reads the SDP records of the SB300 from BlueZ and decodes them (read-only).

Usage: SB300_ADDRESS=AA:BB:CC:DD:EE:FF python3 sdp_decode.py
"""
import json
import subprocess
import sys

from sb300_config import speaker_address

UUIDS = {
    0x0100: "L2CAP", 0x0003: "RFCOMM", 0x0017: "AVCTP", 0x0019: "AVDTP",
    0x1108: "Headset (HSP)", 0x1112: "Headset AG", 0x110B: "A2DP Sink",
    0x110C: "AVRCP Target", 0x110D: "A2DP (Advanced Audio)", 0x110E: "AVRCP",
    0x110F: "AVRCP Controller", 0x111E: "Handsfree (HFP)", 0x1131: "Headset HS",
    0x1200: "PnP Information", 0x1002: "PublicBrowseRoot",
}
ATTRS = {
    0x0000: "ServiceRecordHandle", 0x0001: "ServiceClassIDList",
    0x0004: "ProtocolDescriptorList", 0x0005: "BrowseGroupList",
    0x0006: "LanguageBaseAttributeIDList", 0x0009: "BluetoothProfileDescriptorList",
    0x0100: "ServiceName", 0x0311: "SupportedFeatures",
    0x0301: "RemoteAudioVolumeControl", 0x0302: "SupportedRepositories",
}


def parse(data, pos=0):
    """Decode one SDP data element at `pos`; returns (value, position after it)."""
    header = data[pos]
    kind, size_index = header >> 3, header & 7
    pos += 1
    if kind == 0:
        return None, pos
    if size_index <= 4:
        length = 1 << size_index
    else:
        extra = {5: 1, 6: 2, 7: 4}[size_index]
        length = int.from_bytes(data[pos:pos + extra], "big")
        pos += extra
    body = data[pos:pos + length]
    end = pos + length
    if kind in (1, 2):
        return int.from_bytes(body, "big", signed=(kind == 2)), end
    if kind == 3:
        value = int.from_bytes(body, "big")
        return ("uuid", value if length <= 4 else body.hex()), end
    if kind in (4, 8):
        return body.decode("utf-8", "replace"), end
    if kind == 5:
        return bool(body[0]), end
    items, cursor = [], 0
    while cursor < len(body):
        item, cursor = parse(body, cursor)
        items.append(item)
    return items, end


def render(value):
    if isinstance(value, tuple) and value[0] == "uuid":
        number = value[1]
        label = UUIDS.get(number, "")
        return f"UUID 0x{number:04X}" + (f" ({label})" if label else "") \
            if isinstance(number, int) else f"UUID {number}"
    if isinstance(value, list):
        return "[" + ", ".join(render(item) for item in value) + "]"
    if isinstance(value, int):
        return f"0x{value:X}"
    return repr(value)


def main():
    path = "/org/bluez/hci0/dev_" + speaker_address().replace(":", "_")
    raw = subprocess.run(
        ["busctl", "--system", "--json=short", "call", "org.bluez", path,
         "org.bluez.Device1", "GetServiceRecords"],
        capture_output=True, text=True, check=True,
    ).stdout
    records = json.loads(raw)["data"][0]
    print(f"{len(records)} SDP records found\n")
    for index, record in enumerate(records, 1):
        data = bytes(record)
        sequence, _ = parse(data)
        print(f"--- Record {index} ({len(data)} bytes)")
        for position in range(0, len(sequence) - 1, 2):
            attribute = sequence[position]
            value = sequence[position + 1]
            name = ATTRS.get(attribute, f"0x{attribute:04X}")
            print(f"  {name}: {render(value)}")
        print()


if __name__ == "__main__":
    sys.exit(main())
