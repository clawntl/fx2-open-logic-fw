# Host protocol, version 1

Device: 0925:3881, bcdDevice 0A01, one interface, one endpoint: EP 0x82 bulk IN (512 B high speed, 64 B full speed).
Each stream byte is one sample: bit n = PBn (channel n, 0-based). No framing, no encoding.
Triggers and decimation are done on the host.

## Upload
Vendor OUT request 0xA0 (handled by FX2 silicon), wValue = address, wIndex = 0:
write 01 to E600; write each data record of `build/fx2la.ihx`; write 00 to E600.
The last write may report an error because the device disconnects. It returns in about 0.8 s.
Recognise the firmware by GET_INFO starting with `FXLA`. Do not use A0 to write E6xx registers while it runs
(a GPIFABORT write that way appeared to have no effect). Odd-address A0 reads are shifted on this chip.

## Vendor requests (EP0, recipient device; OUT requests have no data stage)
| Req | Dir | wValue | Data |
|---|---|---|---|
| C0 GET_INFO | IN | - | `F X L A`, protocol, fw major, fw minor, REVID, min clocks u16 LE, max clocks u16 LE |
| C1 START | OUT | sample period in 48 MHz clocks, 2..1537 | - |
| C2 STOP | OUT | bit 0: 0 = end normally, 1 = discard | - |
| C3 GET_STATUS | IN | - | state, end reason, start counter (wraps), EP2 flags (bit 0 empty, bit 1 full) |
| C4 READ_EEPROM | IN | address 0..255, wLength 1..64 | bytes. Device ID = bytes 08..0F, LE u64 |

Anything else, or out of range, is stalled. There is no EEPROM write.
State: 0 idle, 1 running, 2 draining. End reason: 0 none yet, 1 stopped, 2 overrun, 3 reset/discard.
Rate = 48 MHz / period: 24M = 2, 16M = 3, 12M = 4, 8M = 6, 1M = 48, 100k = 480, 50k = 960. Below 31.2 kHz decimate on the host.

## Capture sequence
1. STOP with wValue = 1. Clears anything left by an earlier or crashed session. **Required before queueing reads.**
2. Queue bulk reads (multiples of 512 B, several MB in total at 24 MS/s).
3. START.
4. Read until a transfer is shorter than requested: that is the end packet (possibly zero length).
   Its bytes are valid samples. Every capture ended by STOP or overrun has exactly one.
5. To finish, send STOP and keep reading until the end packet. Then GET_STATUS gives the reason.

On overrun the GPIF stops and what is in EP2 (up to 2048 B) is still delivered, then the end packet.
A discard, bus reset or SET_CONFIGURATION/SET_INTERFACE gives no end packet.
