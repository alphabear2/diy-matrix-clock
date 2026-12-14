# Tests and emulator

Most things need no hardware to check: `test/emu.py` is an 8051 emulator (STC15 instruction set) with the
clock's peripherals, and the code in `esp32app/` is written in plain Python compatible with MicroPython.

## What is emulated

* the CPU, SFRs, internal and external memory, timer 0, UART1 (57600 8N1, byte transfer time), IAP/EEPROM;
* DS3231 and BME280 on software I²C (the real protocol with start, stop and acknowledge);
* the 22×7 matrix (frames are assembled from columns), buttons, tilt switch, buzzer;
* a "virtual ESP32" (`test/esp.py`) and a simulated STC bootloader (`test/fake_bsl.py`);
* line error counters: transmit while a column is lit, `TxD` pulled down, receive while `P3.0` still drives a
  row, receive with the receiver off, overflow.

Time in `emu.py` is only approximate (timer 0 fires every N instructions). For more accurate cycle timing there
is `test/timing.py` (the STC15 cycle table is from memory, so absolute numbers are approximate).

## Running

Build the firmware first (see [FIRMWARE.md](FIRMWARE.md)): `clock.hex` and `clock-link.hex` in the root.

| Command (from `test/`) | What it checks | Time |
|---|---|---|
| `python3 update_test.py` | the ESP32 update bundle: unpacking, rejections, rollback in `boot.py` | seconds |
| `python3 isp_test.py` | the STC15 programmer in `esp32app/stcisp.py` against `stcgal` (needs `pip install stcgal`): **packets must match byte for byte** | seconds |
| `python3 link_test.py` | the link: status, holiday, message, time, brightness, interval, ISP, reply window | ≈6 min |
| `python3 e2e_test.py` | **the real ESP32 code against the emulated clock** over HTTP: nearly everything, including flashing, updating, lost replies | ≈8 min |
| `python3 timing.py` | display interrupt time, delays, I²C timing | minutes |
| `OLD_HEX=reference.hex python3 compare.py` | regression: compares screens with a reference firmware (cycle, holidays of different kinds, menu, settings, February, negative temperature) | ≈15 min |

`demo_check.py` checks the web demo's tricks (placing your own holidays into free slots and computing the sensor
readings); it needs `python3 web/make_demo.py`.

## In-browser emulator

```sh
python3 web/make_demo.py      # firmware for the demo: public holidays only + 12 free slots
python3 web/build_web.py      # web/public.html: one self-contained file
```

The page shows the display, buttons (SET/+/−, long press), settings, sensors, own holidays. The "Самоперевірка
емулятора" (emulator self-check) button compares the JavaScript version with the Python version on a reference
scenario. `web/deploy/serve.py` serves it from a small separate server.

## Checks on hardware

`test/hw_isp_probe.py` and `hw_isp_probe2.py` run on the ESP32 itself (`mpremote run`): the path to the
bootloader without erasing.

## What the tests do not cover

The real execution time of commands (flicker, brightness), a real Wi-Fi network, browsers, the ESP32's RAM
limits (test large requests on the board itself!), the behaviour of the STC bootloader under a real load on the
lines.
