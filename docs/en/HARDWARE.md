# Hardware and wiring

## The clock

| Component | What |
|---|---|
| Microcontroller | **STC15W1K24S** (LQFP44): 24 KB flash, 5 KB EEPROM, 256 B RAM + 768 B XRAM, internal RC 18.432 MHz |
| Real-time clock | DS3231 (I²C `0x68`), CR2032 battery |
| Sensor (optional) | BME280 (I²C `0x76` or `0x77`): temperature, pressure, humidity. A "5V" module with a regulator and level shifting |
| Display | 22 columns × 7 rows, LED matrix, dynamic (multiplexed) drive |
| Other | three buttons SET / + / −, buzzer, mercury tilt switch (flips the picture) |

A very similar ready-made clock is listed in the main [README](../../README.en.md). Check the marking of the
chip on your board before flashing.

Pins (from `src/pinout.h`):

| Function | Pins |
|---|---|
| Rows 1…7 | `P3.0` … `P3.6` (high = lit) |
| Columns 1…22 | `P1.0`…`P1.7`, `P2.0`…`P2.7`, `P0.0`…`P0.5` (low = selected) |
| I²C (software) | `SCL = P4.1`, `SDA = P4.2` |
| Buttons | `P4.6` SET, `P4.5` +, `P4.4` − |
| Tilt switch | `P4.7` |
| Buzzer | `P4.3` (low = sound) |
| Free | `P3.7`, `P0.6`, `P0.7`, `P5.4`, `P5.5` |

### The four pads on the board

The pads sit next to each other. Counting from the **"−"** pad:

| # | Pad | Microcontroller |
|---|---|---|
| 1 | GND | |
| 2 | **TxD** | `P3.1` (also display row 2) |
| 3 | **RxD** | `P3.0` (also display row 1) |
| 4 | `+` | microcontroller supply |

This is the standard programming header, but these pins **also drive display rows**, so the link to the ESP32
runs in a short gap with the display blanked (see [PROTOCOL.md](PROTOCOL.md)).

Voltage on `+` when the clock is powered from its mini-USB: **5 V**. So the clock's logic levels are 5 V.
For flashing through a USB-UART it is powered from a 3.3 V adapter.

## Flashing through a USB-UART

A separate 3.3 V adapter (CH340, CP2102…), or an ESP32 board used as an adapter (jumper `EN`–`GND`, then its
`TX0`/`RX0` pins go straight to the USB chip). **No crossing** on the ESP32 board (its `TX0` receives the
clock's TxD).

| Clock | Adapter |
|---|---|
| `−` | GND |
| TxD | adapter RX input (on an ESP32 used as an adapter: pin `TX0`) |
| RxD | adapter TX output (`RX0`) |
| `+` | 3V3 |

**Unplug** the clock's mini-USB while flashing.

The chip enters the bootloader only after a "cold" start. It can be back-powered through the RxD line even when
`+` is removed, so to switch it off completely remove **both `+` and GND**; connect in the reverse order: `+`,
then GND. The script `tools/flash_clock.py` starts flashing only when the line is quiet (the clock is off);
see [FLASHING.md](FLASHING.md).

## ESP32 for the link

```
clock TxD ──[R1]──┬──────────────> GPIO16 (RX2)
                  └──[R2]── GND
clock RxD <─[R3]──────────────────  GPIO17 (TX2)
clock GND ───────────────────────── GND
clock +  (5 V) ──────────────────── VIN      (NOT 3V3!)
```

Powering the ESP32 from the clock: the clock's `+` (5 V) goes to the **`VIN`** pin, not to `3V3`. Do not connect
the ESP32's own USB at the same time: two sources must never meet. The clock's power supply should give at least 1 A.

### Resistor values

| Resistor | Recommended | Worked in practice |
|---|---|---|
| R1 (TxD → D16) | **47 kΩ** | 1.5 kΩ |
| R2 (D16 → GND) | **100 kΩ** | 2.2 kΩ |
| R3 (D17 → RxD) | 2.2 kΩ | 2.2 kΩ |

The R1/R2 divider is needed because the ESP32's D16 pin is rated for 3.3 V while the clock outputs 5 V. **Why
these values:**

- In normal operation the clock firmware drives TxD hard, so any divider works, and the link runs even
  on 1.5 kΩ / 2.2 kΩ.
- But the **factory STC bootloader, after a software reset, holds TxD only with a weak pull-up**
  (quasi-bidirectional port). A low-resistance divider pulls the line to ground and the ESP32 hears only
  zeros. **Flashing over Wi-Fi** needs a high-resistance divider: 47 kΩ + 100 kΩ gives 3.4 V with a strong
  driver and ≈2.8 V with a weak one.
- R3 protects the clock's pin from a conflict with the ESP32 output.

How to spot the problem: if during a Wi-Fi flashing attempt the ESP32 hears only `0x00`, the divider is too
low-resistance. Check scripts: `test/hw_isp_probe.py`, `test/hw_isp_probe2.py` (run on the ESP32 with
`mpremote run`).

### What else to check before the first power-up

* With a multimeter (power off): the resistance between `VIN` and `GND` is not zero; between TxD and RxD is not zero.
* The `VIN` pin on an ESP32 DevKit board: the end nearest the USB connector, in the row **opposite** `D16`/`D17`.
  Do not confuse it with `VN` at the other end of the row. You can find it by feeding 5 V over USB to the ESP32
  alone: `VIN` then shows about 4.5 V.
