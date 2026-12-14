# Flashing the clock's chip

Chip: STC15W1K24S. Parameters read by the programmer (do not change): internal RC, RESET pin as I/O,
low-voltage reset enabled (threshold ≈2.6 V), EEPROM is **not erased** when flashing, so settings and the
alarm are kept. The RC frequency is trimmed to **18.432 MHz**.

## 1. Through a USB-UART (always works)

Wiring: [HARDWARE.md](HARDWARE.md), section "Flashing through a USB-UART".

```sh
python3 -m venv .venv && .venv/bin/pip install stcgal pyserial
tools/flash-clock.sh clock-link.hex
```

`tools/flash_clock.py` asks you to remove the power, **waits until the line is quiet**, and only then starts
`stcgal -P stc15 -t 18432 -b 19200`. This matters: while `stcgal` waits for a powered clock, the TxD line (a
display row) fills the input buffer with garbage and the bootloader's reply is lost.

Procedure: start the script, remove **GND and `+`** from the adapter, wait 5 s, connect **`+`, then GND**.
Writing takes ≈20 s, the display stays dark meanwhile.

Windows alternative: **STC-ISP** (the vendor's program, not part of this repository): MCU `STC15W1K24S`,
"Input IRC frequency" **18.432 MHz**, other options unchanged, load the `.hex`, then power-cycle the clock.

If it fails at "Trimming frequency: Protocol error" (before the erase), just retry.

## 2. Over Wi-Fi through the ESP32

A clock built with `-DWITH_LINK` accepts the `ISP!` command and reboots into the bootloader; the ESP32 stays on
the same `D16`/`D17` wires and speaks the STC15 protocol (`esp32app/stcisp.py`, ported from `stcgal`).

Requirement: a **47 kΩ + 100 kΩ** divider on the TxD line ([HARDWARE.md](HARDWARE.md)); without it the ESP32
cannot hear the bootloader.

On the ESP32 page: choose a `.hex` and press "Прошити" (flash); the PIN is required. If the reboot command is
lost, the ESP32 retries twice. Erasing starts only after the frequency trimming succeeded; if writing is
interrupted after the erase, the saved file can be flashed again with the "manual flash" button while
power-cycling the clock; the ESP32 also tries it by itself on the next start (`recover.json`).

The old firmware stays intact until the very moment of the erase: any earlier error leaves the clock as it was.

## Check without erasing

`test/hw_isp_probe.py` (on the ESP32, `mpremote run`): sends `ISP!`, connects to the bootloader, trims the
frequency and exits **writing nothing**.
