# sb300-linux

Keeps a Philips SB300 Bluetooth speaker paired and awake on Linux with BlueZ, PipeWire and
WirePlumber. Unofficial, not affiliated with Philips.

On my laptop the speaker kept switching itself off, sometimes came back as an 8 kHz mono headset, and
from time to time could only be reconnected after I removed it and paired it from scratch. This
repository has the small tools I used to find out why, the notes, and the fixes.

## What was wrong

| Symptom | Cause | Fix |
|---|---|---|
| The speaker powers off while nothing is playing | PipeWire suspends the A2DP stream after 5 s of silence. The speaker sees the stream close and starts its own auto-off timer. | `config/wireplumber/51-sb300.conf` sets the suspend timeout of this sink to 0 |
| The speaker has to be forgotten and paired again | When the speaker asks for a new link key and no pairing agent is registered, BlueZ rejects it with "Authentication attempt without agent". | `sb300_agent.py`, a persistent agent that accepts only this speaker |
| Sound comes back as 8 kHz mono | After a WirePlumber restart A2DP can drop and the card stays in the HFP profile. | the A2DP lock in `sb300d.py` switches the card back to A2DP and reconnects A2DP if it is missing |
| The Bluetooth adapter goes to sleep | TLP autosuspends the USB Bluetooth adapter. | `USB_EXCLUDE_BTUSB=1` in `/etc/tlp.d/50-btusb.conf` |

[NOTES.md](NOTES.md) has what I found out about the device itself: the CSR chip, its services, the
HFP AT traffic that carries the battery level, and why the auto-off time cannot be changed over the
air.

## Install

You need BlueZ, PipeWire with WirePlumber 0.5 or newer, `pactl`, and Python 3 with dbus-python and
PyGObject (`python-dbus python-gobject` on Arch, `python3-dbus python3-gi` on Debian and Ubuntu).

```sh
git clone https://github.com/denizegememetoglu/sb300-linux ~/sb300-linux
cd ~/sb300-linux
ADDR=AA:BB:CC:DD:EE:FF        # your speaker, see `bluetoothctl devices`

# 1. keep the A2DP stream open
mkdir -p ~/.config/wireplumber/wireplumber.conf.d
sed "s/AA_BB_CC_DD_EE_FF/$(echo "$ADDR" | tr : _)/" config/wireplumber/51-sb300.conf \
  > ~/.config/wireplumber/wireplumber.conf.d/51-sb300.conf
systemctl --user restart wireplumber

# 2. pairing agent and A2DP lock
mkdir -p ~/.config/systemd/user
sed "s/AA:BB:CC:DD:EE:FF/$ADDR/" systemd/sb300d.service > ~/.config/systemd/user/sb300d.service
systemctl --user daemon-reload
systemctl --user enable --now sb300d.service
journalctl --user -u sb300d -f
```

The unit expects the repository at `~/sb300-linux`. Change `ExecStart` if it is somewhere else.

If you use TLP, also stop it from suspending the Bluetooth adapter:

```sh
echo 'USB_EXCLUDE_BTUSB=1' | sudo tee /etc/tlp.d/50-btusb.conf
sudo tlp start
```

## What the service does

`sb300d.py` runs two things in one process:

- The pairing agent. It registers as the default BlueZ agent, accepts pairing and link-key requests
  only from the address in `SB300_ADDRESS`, marks that device as trusted, and registers again when
  `bluetoothd` restarts. Requests from any other device are rejected.
- The A2DP lock. Every 10 s it looks at the card profile. If the speaker is connected and the card
  is in HFP or off, it switches back to A2DP. If the A2DP profile is missing altogether, it asks BlueZ
  to connect it again. The HFP connection stays open, because the battery level arrives over it.

## Tools for looking at the device

All of them read `SB300_ADDRESS` and write nothing to the device or to any setting.

| Tool | What it does |
|---|---|
| `python3 sb300_monitor.py [seconds]` | logs BlueZ events and a status line every 30 s (connection, battery, adapter power state, A2DP transport state) to `sb300_events.log` |
| `sudo ./hci_capture.sh <seconds> <file>` | passive `btmon` capture that drops the audio packets and keeps the events |
| `python3 sdp_decode.py` | prints the decoded SDP records of the speaker |

## Scope

Tested with one Philips SB300 on Arch Linux (BlueZ 5.88, PipeWire 1.6, WirePlumber 0.5) on a ThinkPad
T490s with an Intel 9560 adapter. The WirePlumber rule and the agent are not specific to this model,
so they may help with other speakers that switch themselves off in the same way.

## Licence

MIT, see [LICENSE](LICENSE).
