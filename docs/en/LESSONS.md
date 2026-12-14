# Lessons learned

Each item once cost hours. Read before changing anything.

## Firmware (SDCC / STC15)

* **Initialised `__xdata` variables do not work.** SDCC's startup code fills XRAM with `movx @r0` paged through
  `P2`, and on this board `P2` drives the columns. Set initial values in code; `main.c` clears XRAM itself
  (`xramClear`). Symptom if forgotten: the menu starts at the wrong item.
* **Functions called from an interrupt** must not share overlaid memory with the main loop: `#pragma nooverlay`
  in `key.c`, `comm.c`; shared variables are `volatile`.
* **Internal RAM is scarce** (128 B in DATA): big arrays in `__xdata`, the display buffer in `__idata`, the
  sensor's 32-bit intermediates in `__xdata` too. Without `ONLY_BME280` there is not enough RAM with the link.
* **An unsigned shift** in the BME280 temperature compensation gives a 2¹⁸ offset when `dig_T3` is negative
  (usual on the BMP280; on a BME280 it is typically positive, so the bug stayed hidden).
* Encoding: sources are UTF-8, the font is CP1251; `build.py` recodes. Do not save `holidays.c` in CP1251.

## Link and ESP32

* **The clock's TxD and RxD are display rows**; transmission is possible only in a gap with the display blanked.
  Silence (3 ticks) is needed before the first byte, otherwise the other UART loses the start of the frame.
* **6 ms reply window**: an ordinary ESPHome loop (≈16 ms) cannot keep up.
* **MicroPython cannot change the parity or pins of an open UART** (`init` raises `ESP_ERR_INVALID_ARG`):
  create a new object once, afterwards change only the baud rate.
* **ESP32 RAM**: a whole 50 KB file in memory hangs the app. Large request bodies are written to a file in chunks
  and only after the PIN check; the loop survives exceptions; a watchdog reboots on a hang.
* **3V3 ≠ VIN**: 5 V on the `3V3` pin kills the board. Power from the clock goes to `VIN`.
* **The STC bootloader holds TxD weakly.** A 1.5/2.2 kΩ divider pulls the line to ground and the ESP32 hears
  only zeros. Flashing over Wi-Fi needs 47 kΩ + 100 kΩ.
* **`stcgal` started while the clock is on** fills the buffer with garbage and does not see the bootloader's
  reply. Start it only once the line is quiet (`tools/flash_clock.py`).
* RxD back-powers the chip even without `+`: for a "cold" start remove both `+` and GND.

## Home Assistant

* Calling `script.clock_notify` directly blocks the automation for tens of seconds: use `script.turn_on`.
* The script queue is limited (`max: 3`): otherwise repeated triggers pile up into a multi-minute stream of
  identical messages.

## Testing

* Tests on a computer do not see the microcontroller's RAM limits: check large requests, parallel connections
  and long loops on the board itself.
* The emulator counts instructions, not cycles: `test/timing.py` gives cycle timing (approximate).
