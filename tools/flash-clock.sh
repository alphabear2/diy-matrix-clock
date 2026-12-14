#!/bin/sh
# Flash the clock through a USB-UART (or an ESP32 acting as one), see docs/FLASHING.md.
#   tools/flash-clock.sh                       -> clock-link.hex (with the ESP32 link)
#   tools/flash-clock.sh clock.hex             -> without the link
cd "$(dirname "$0")/.." && exec .venv/bin/python tools/flash_clock.py "${1:-clock-link.hex}"
