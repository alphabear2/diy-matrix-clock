#!/bin/sh
# Show what the ESP32 prints (leave with Ctrl-]). Opening the port restarts the board.
cd "$(dirname "$0")/.." && exec .venv/bin/mpremote connect "$(ls /dev/ttyUSB* /dev/ttyACM* | head -1)" repl
