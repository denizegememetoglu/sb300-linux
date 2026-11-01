# Philips SB300: investigation notes

## Device identity
- Address `FC:58:FA:xx:xx:xx`. The OUI belongs to Shen Zhen Shi Xin Zhong Xin Technology, the OEM manufacturer.
- Chip: **Cambridge Silicon Radio (CSR / Qualcomm)**, LMP 4.1, subversion `0x21c8`
- Dual mode (BR/EDR, LE supported by controller and host), Secure Simple Pairing yes, Secure Connections no (E0 encryption)
- L2CAP fixed channels: ATT, LE signaling, LE SMP

## Services (SDP, `sdptool records`)
| Handle | Service | Channel |
|---|---|---|
| 0x10001 | Headset (HSP) | RFCOMM 2 |
| 0x10002 | A2DP Sink | AVDTP |
| 0x10003 | AVRCP Controller | AVCTP |
| 0x10004 | AVRCP Target | AVCTP |
| 0x10008 | Hands-Free (HFP) | RFCOMM 1 |

- 0x10005 to 0x10007 are empty. There is no SPP (0x1101), no PnP record (0x1200) and no CSR GAIA.
- No BLE advertising (12 s scan while connected over BR/EDR).
- Conclusion: there is no wireless vendor control channel. Firmware settings such as the auto-off
  time cannot be changed over the air.

## HFP AT traffic
- `AT+BRSF=63`: HF features (EC/NR, three-way calling, CLI, voice recognition, remote volume control)
- `AT+XAPL=0000-0000-0100,7`: Apple extension, battery and dock reporting
- `AT+IPHONEACCEV=2,1,9,2,0`: **battery level 9, which is 100%** (the battery percentage arrives over HFP)
- `AT+CSRSF=0,0,0,1,0,0,0`: CSR-specific HFP extension (confirms the chip)
- `AT+VGS=12`: speaker volume

## Root causes
1. PipeWire suspends A2DP after 5 s of silence, and the speaker's auto-off timer starts.
   Fix: `config/wireplumber/51-sb300.conf` (verified: the stream stays `active`).
2. There is no persistent agent, so the request for a new link key is rejected and the device has to
   be forgotten. Fix: `sb300_agent.py` (runs inside `sb300d.py`, `systemd/sb300d.service`).
3. TLP autosuspends the Intel 9560 btusb adapter (`Exclude bluetooth = disabled`).
   Fix: `/etc/tlp.d/50-btusb.conf` with `USB_EXCLUDE_BTUSB=1`.
4. After a WirePlumber restart A2DP can drop and the card stays in HFP (8 kHz mono).
   Fix: the A2DP lock in `sb300d.py` (HFP stays open, for the battery level). Test: the switch from
   HFP back to A2DP was immediate, and an A2DP link that was torn down by force came back within 10 s.

## The hardware route (if the case is opened)
The settings of a CSR BlueCore chip (PS keys) can be read and written through its SPI debug pins
(CSR USB-SPI, or the FTDI-based open-source `csr-spi-ftdi`). Settings such as the auto-off time live
there. Opening the case risks the warranty and the device.
