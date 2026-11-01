#!/bin/sh
# Passive HCI capture (btmon). Writes nothing to the device or to any setting.
# Drops audio/ACL data packets and keeps events such as connect, disconnect
# reason and sniff/mode changes, with timestamps.
# Usage: sudo ./hci_capture.sh <duration_seconds> <output_file>
DURATION="${1:-10800}"
OUT="${2:-sb300_hci_events.txt}"

timeout "$DURATION" btmon -T 2>&1 | awk '
function flush() { if (keep && block != "") printf "%s", block; block = "" }
/^[<>@=] / { flush(); keep = ($0 !~ /ACL Data|SCO Data|ISO Data|Number of Completed/) }
{ block = block $0 "\n" }
END { flush() }
' > "$OUT"
