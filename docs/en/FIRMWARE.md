# Clock firmware

## Build

Needs **SDCC 4.2** (Debian/Ubuntu: `sudo apt install sdcc`; or point `$SDCC_BIN` at the folder containing `sdcc`).

```sh
python3 build.py                                                     # clock.hex (no link)
python3 build.py -DWITH_LINK -DONLY_BME280 src build-link clock-link.hex   # with the ESP32 link
python3 build.py [-DNAME] <source_dir> <build_dir> <file.hex>              # general form
```

`build.py` copies the sources into the build folder, **recoding them from UTF-8 to CP1251** (the clock's font
uses this code page), compiles every `.c` separately and links. Parameters: `--model-small --opt-code-size
--iram-size 256 --xram-size 768 --code-size 24576`. Size: ≈22.3 KB without the link, ≈21.9 KB with the link and
BME280 only (out of 24 KB).

Flags: `WITH_LINK` enables the ESP32 link; `ONLY_BME280` drops the BMP180 and Si7021 code (frees RAM and
≈2.5 KB of code; required when the link is enabled).

## Modules (`src/`)

| File | Purpose |
|---|---|
| `main.c` | main loop, buttons, screen sequence |
| `display.c` | dynamic display (interrupt), all screens, digit fonts, scrolling text |
| `rtc.c`, `i2c.c` | DS3231 and software I²C |
| `bmxx80.c`, `si7021.c` | sensors |
| `holidays.c` | built-in holidays (a table; UTF-8 strings that become CP1251 in the build) |
| `alarm.c`, `settings.c`, `eeprom.c` | alarm, settings, EEPROM (IAP) |
| `key.c`, `timer.c` | buttons, buzzer, second timers, timer 0 (125 µs) |
| `comm.c` | link to the ESP32 (only with `-DWITH_LINK`) |
| `fonts.c`, `weekpicture.h`, `menupicture.h` | bitmap fonts and pictures |
| `stc15.h` | STC15 registers (replaces Keil's `STC15.H`) |

## Differences from the original project

Based on OldDIYClock (HOMEZ, public domain, for Keil). What changed:

* **SDCC instead of Keil**: syntax, registers, interrupts, `__xdata`/`__idata`.
* **Ukrainian weekday names** and menu, **Ukrainian holidays** (see `src/holidays.c`); the font has the letters
  `і ї є ґ` at their standard CP1251 places.
* **Screen order**: time → date → time → weekday → time → temperature → pressure → time → humidity → holiday.
* **Fixes**: the length of February was inverted (29 days in a common year, 28 in a leap year); a negative
  temperature picked a font at a negative index (now shown as `-5` / `-15`); in the BME280 temperature
  compensation a shift was done unsigned (a latent bug with a negative `dig_T3`); floating-point calculations were
  replaced by integers (pressure in 0.1 mmHg, humidity in 0.01 %).
* **I²C delays** slightly longer than the original (with margin over the DS3231 and BME280 requirements).
* **ESP32 link** (`comm.c`).
* Auto-brightness (mode "auto", level 6) by hour of day: 23:00–03:59 level 1; hours 04, 05, 06, 07 levels 2, 3,
  4, 5; 08:00–18:59 level 6 (brightest); hours 19, 20, 21, 22 levels 5, 4, 3, 2.

## SDCC/STC15 pitfalls already worked around

Details in [LESSONS.md](LESSONS.md). In short: no **initialised `__xdata`** variables (SDCC's startup code writes
to XRAM with `movx @r0` paged through `P2`, and `P2` carries the display columns; so `main.c` clears XRAM itself
and initial values are set in code), functions called from interrupts have `#pragma nooverlay`, and shared
variables are `volatile`.

## Verification

Without hardware: the emulator with tests (see [TESTING.md](TESTING.md)). Before flashing a real chip it is
worth running `test/timing.py`: it counts clock cycles, and the display interrupt must take far less than 125 µs.
