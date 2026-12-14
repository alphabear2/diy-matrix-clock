#!/bin/sh
# Copy the application to the ESP32 over USB (jumper EN-GND must be OFF).
#   tools/install-esp32.sh                  -> only the files
#   tools/install-esp32.sh --micropython    -> first erase and install MicroPython (micropython.bin)
cd "$(dirname "$0")/.." || exit 1
PORT=$(ls /dev/ttyUSB* /dev/ttyACM* 2>/dev/null | head -1)
[ -n "$PORT" ] || { echo "ESP32 is not visible on USB"; exit 1; }
if [ "$1" = "--micropython" ]; then
    # download ESP32_GENERIC from https://micropython.org/download/ESP32_GENERIC/ as micropython.bin
    .venv/bin/esptool --port "$PORT" erase-flash || exit 1
    .venv/bin/esptool --port "$PORT" --baud 460800 write-flash 0x1000 micropython.bin || exit 1
    sleep 3
fi
cp_() { for i in 1 2 3; do .venv/bin/mpremote connect "$PORT" sleep 3 cp "$1" ":$2" && return 0; done; return 1; }
for f in esp32app/boot.py esp32app/update.py esp32app/store.py esp32app/link.py esp32app/holidays.py \
         esp32app/clocktime.py esp32app/stcisp.py esp32app/web.py esp32app/wifi.py esp32app/app.py \
         esp32app/index.html esp32app/setup.html esp32app/main.py; do
    cp_ "$f" "$(basename "$f")" || { echo "could not copy $f"; exit 1; }
done
.venv/bin/mpremote connect "$PORT" reset
echo "Done. Console: tools/esp32-console.sh"
