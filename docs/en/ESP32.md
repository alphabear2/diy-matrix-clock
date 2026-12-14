# ESP32 app

MicroPython 1.29 on an ESP32 (verified on a DevKit with ESP32-D0WD-V3, 4 MB). Everything is in `esp32app/`.

## Installation

1. Download the MicroPython firmware for `ESP32_GENERIC` from micropython.org and save it as `micropython.bin` in
   the repository root.
2. `python3 -m venv .venv && .venv/bin/pip install esptool mpremote pyserial`
3. Connect the ESP32 to the computer over USB (the `EN`–`GND` jumper **removed**) and run:
   `tools/install-esp32.sh --micropython` (erases the board and installs MicroPython; without the option it
   only copies the files). Console: `tools/esp32-console.sh`.
4. Connect it to the clock as in [HARDWARE.md](HARDWARE.md) and power on.

## First start and Wi-Fi

If there are no saved network credentials (or the network was not found within 25 s), the ESP32 creates the
access point `DIYClock-XXXX` (WPA2, password **`clock-setup`**) and works as a captive portal: any address leads
to the setup page. Choose a 2.4 GHz network, enter its password and **your PIN** (the default is also
`clock-setup`: you must change it). After that the page is available at `http://diyclock.local` (mDNS) or at the
IP from your router (we recommend reserving the address by MAC in DHCP).

The access point comes back if the home network has been gone for more than 25 s, and switches off 2 min after
it returns.

## Web page

* readings: temperature, humidity, pressure, the clock's time;
* messages for the display (up to 40 characters, Cyrillic and `і ї є ґ` supported; no emoji);
* **own holidays**: four types (every year on a date; Nth weekday of a month; last weekday of a month; day of
  year no. N), stored on the ESP32 itself and taking precedence over the built-in ones;
* brightness, exchange interval (1–60 s; longer = fewer "blinks", but commands wait longer);
* internet time (NTP): Kyiv time, UTC+2, +3 in summer by the EU rule; the clock is corrected when the difference
  is over 3 s, and only on the main screen;
* **flashing the clock's chip** (see [FLASHING.md](FLASHING.md)) and **updating the ESP32 app itself**.

## HTTP API

All `POST`s require the header `X-Clock: 1` (cross-site request protection). Operations marked PIN also require
`Authorization: Basic base64(admin:PIN)`.

| Request | Purpose |
|---|---|
| `GET /api/state` | everything: readings, queue, flashing state, holidays, network, version |
| `GET /api/public` | only `online, temperature, humidity, pressure, brightness`, with `Access-Control-Allow-Origin: *` (for the wallpaper) |
| `GET /api/scan` | nearby Wi-Fi networks |
| `POST /api/message` `{"kind":2,"text":"..."}` | show a text once |
| `POST /api/bright` `{"value":0..6}` | brightness |
| `POST /api/settings` `{"interval":5,"ntp":true}` | interval and internet time |
| `POST /api/holidays` `[ {...} ]` | replace the list of own holidays |
| `POST /api/wifi` `{ssid,password,pin}` | network and new PIN (**PIN**, except the first setup in the access point) |
| `POST /api/firmware` (body: `.hex`) | store the chip firmware (**PIN**) |
| `POST /api/flash` `{"manual":false}` | flash the chip with the stored firmware (**PIN**) |
| `POST /api/update` (body: update bundle) | update the ESP32 app (**PIN**) |

Large bodies (`/api/firmware`, `/api/update`) are written to a file in chunks and **only after the PIN is
checked**: the ESP32 has little RAM, and a whole file in memory hangs it.

## Updating the app over Wi-Fi

```sh
python3 make_update.py v6          # creates diyclock-update.bin
```

On the page: "Програма ESP32" → choose the file → "Оновити по Wi-Fi" (PIN). The bundle is verified (checksums,
`.py` syntax, only allowed file names), old files are kept as `bak_*`, and the board reboots. **Rollback**:
`boot.py` (an update never changes it) turns on a watchdog after the update; the new app has 30 s to prove it
works (serves the page, has a network, no errors), otherwise the board reboots and restores the old files. The
version is shown on the page (`VERSION` in `app.py`).

## Files on the ESP32

| File | What |
|---|---|
| `boot.py` | rollback of a failed update |
| `main.py` | loop: link, web, Wi-Fi; survives exceptions, 120 s watchdog |
| `app.py` | logic: holidays, time, API, flashing |
| `link.py`, `stcisp.py` | link to the clock; STC15 protocol (from `stcgal`) |
| `web.py`, `wifi.py`, `store.py`, `update.py` | non-blocking web server, Wi-Fi and captive portal, JSON files, updates |
| `holidays.py`, `clocktime.py` | holidays; Kyiv time |
| `index.html`, `setup.html` | pages |
| `config.json`, `holidays.json` | created on the board itself (network, PIN, holidays); never part of the repository |
