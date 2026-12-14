#!/usr/bin/env python3
"""flash.py file.hex   -  write the clock's firmware through the ESP32 used as a
plain USB-UART (jumper EN-GND, clock TxD->TX0, RxD->RX0, + -> 3V3).
stcgal is started only after the clock has been switched off, so that no screen
noise is queued in front of the bootloader's reply."""
import glob, hashlib, os, sys, time
import serial

here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # repository root
path = sys.argv[1]
ports = glob.glob('/dev/ttyUSB*')
if not ports:
    sys.exit('no USB serial adapter found (/dev/ttyUSB*)')
print('file:', path, ' SHA-256', hashlib.sha256(open(path, 'rb').read()).hexdigest()[:12])
port = serial.Serial(ports[0], 2400, parity=serial.PARITY_EVEN, timeout=0.1)
print('\n>>> DISCONNECT the clock from the programmer: black (GND) first, then red (+)', flush=True)
quiet = time.time()
while time.time() - quiet < 1.5:
    if port.read(4096):
        quiet = time.time()
port.close()
print('>>> count to 5 and RECONNECT: red (3V3) first, then black (GND)\n', flush=True)
python = os.path.join(here, '.venv', 'bin', 'python')
os.execv(python, [python, os.path.join(here, '.venv', 'bin', 'stcgal'), '-P', 'stc15', '-p', ports[0],
                  '-t', '18432', '-b', '19200', path])
