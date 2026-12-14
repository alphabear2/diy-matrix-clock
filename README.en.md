# DIY Matrix Clock: firmware, ESP32 bridge and everything around it

🇺🇦 **Українська версія: [README.md](README.md)** (docs in Ukrainian: [docs/](docs/))

A 22×7 LED matrix clock (the "DS3231 + STC15W1K24S" kit) with custom firmware built by the free **SDCC**
compiler, plus an **ESP32** that gives it Wi-Fi: sensor readings in Home Assistant, messages and holidays on
the display, internet time, and over-the-air updates and flashing.

```
 ┌───────────── clock (STC15W1K24S) ────────────────┐         ┌──────── ESP32 (MicroPython) ────────┐
 │ 22×7 matrix, DS3231, BME280, buttons, buzzer     │  UART   │ Wi-Fi + web page + HTTP API         │
 │ blanks the display for ~6 ms once a second and   │◄───────►│ NTP time, own holidays, updates,    │
 │ "talks" over the same two pins as the rows       │ 57600   │ flashing of the clock's chip        │
 └───────────────────────────────────────────────────┘ 8N1    └───────┬───────────────────┬─────────┘
                                                                      │ HTTP              │ HTTP
                                                              Home Assistant        wallpaper / browser
```

> Note: the on-screen texts of the clock, the web page of the ESP32 and the built-in holiday names are in
> Ukrainian (the clock's font is CP1251).

## What is in here

| Folder | Contents |
|---|---|
| `src/` | clock firmware in C (SDCC, 8051). Build: `python3 build.py` |
| `esp32app/` | ESP32 MicroPython app: link, web, Wi-Fi, NTP, holidays, updates, STC15 programmer |
| `tools/` | scripts: flash the clock through a USB-UART, install the ESP32 app, console |
| `test/` | 8051 emulator with the clock's peripherals and a test suite (all the code is verified without hardware) |
| `web/` | in-browser emulator (a single HTML file) |
| `wallpaper/` | Wallpaper Engine wallpaper: time as a JS object + the clock's readings |
| `home-assistant/` | Home Assistant configuration examples |
| `docs/` | documentation in Ukrainian; `docs/en/` the same in English |

## Where to get a clock like this

The project was built on a ready-made Chinese DIY clock kit with a 22×7 matrix and a DS3231. A very similar
clock can be bought here: [amazon.co.uk/dp/B08R6B4NZD](https://www.amazon.co.uk/dp/B08R6B4NZD) (this is a link
to a similar product; I have not verified that its internals are identical). Kits from different batches may
carry different microcontrollers, so **check the chip marking before flashing**: the firmware is made for
exactly `STC15W1K24S` + DS3231 (see [docs/en/HARDWARE.md](docs/en/HARDWARE.md)). Do not flash another board
with this firmware.

## Documentation

1. [Hardware and wiring](docs/en/HARDWARE.md): pins, power, ESP32 schematic, **resistor values and why**
2. [Clock firmware](docs/en/FIRMWARE.md): build, differences from the original, SDCC/STC15 pitfalls
3. [Clock ↔ ESP32 protocol](docs/en/PROTOCOL.md)
4. [ESP32 app](docs/en/ESP32.md): installation, Wi-Fi, web page, API, updates over Wi-Fi
5. [Flashing the clock's chip](docs/en/FLASHING.md): through a USB-UART and over Wi-Fi
6. [Home Assistant](docs/en/HOME_ASSISTANT.md)
7. [Tests and emulator](docs/en/TESTING.md)
8. [Wallpaper](docs/en/WALLPAPER.md)
9. [Lessons learned](docs/en/LESSONS.md): read before changing anything

## Quick start

```sh
# 1. tools (Debian/Ubuntu): compiler and Python packages
sudo apt install sdcc python3-venv
python3 -m venv .venv && .venv/bin/pip install esptool stcgal mpremote pyserial

# 2. build the firmware (with the ESP32 link, BME280 only)
python3 build.py -DWITH_LINK -DONLY_BME280 src build-link clock-link.hex

# 3. flash the clock (see docs/en/FLASHING.md for the wiring)
tools/flash-clock.sh clock-link.hex

# 4. put the app on the ESP32 (download MicroPython from micropython.org and save it as micropython.bin)
tools/install-esp32.sh --micropython
```

After that the ESP32 creates the Wi-Fi network `DIYClock-XXXX` (password `clock-setup`): connect from a phone,
pick your home network and set your own PIN. Details in [docs/en/ESP32.md](docs/en/ESP32.md).

## What is verified on real hardware and what is not

| | State |
|---|---|
| Clock firmware (screens, menu, alarm, sensors) | works on the real clock |
| Link to the ESP32, messages, holidays, time, brightness | works |
| Web page, Wi-Fi, access point, ESP32 app update over Wi-Fi | works |
| Home Assistant (sensors and notifications) | works |
| Flashing the chip through a USB-UART / ESP32 used as an adapter | works |
| **Flashing the chip over Wi-Fi** (through `D16`/`D17`) | verified up to the erase step; success needs the 47 kΩ + 100 kΩ divider, see HARDWARE.md |
| Wallpaper | checked in Chromium, not yet in Wallpaper Engine itself |

## Privacy

The repository contains **public** holidays only. Add your own dates (birthdays etc.) from the ESP32 page
("Own holidays"): they are stored only on the board. Do not commit built `.hex` files if you edited the
holiday table: the names end up inside.
