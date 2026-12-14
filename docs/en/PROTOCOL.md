# Clock ↔ ESP32 protocol

Implementation: `src/comm.c`, `src/comm.h` (clock), `esp32app/link.py` (ESP32). Enabled by the compile flag
`-DWITH_LINK`.

## Physical layer

The STC15's UART1 on `P3.0` (RxD) and `P3.1` (TxD), **57600 8N1**, baud rate from timer 2
(18 432 000 / 4 / 80 = 57 600, no error). These pins also drive display rows, so the clock works as the
**master**: every `period` seconds (default 1), at the end of a frame, it

1. turns off all columns (the display is dark), raises both lines and switches `P3.0` to input mode;
2. waits 3 ticks of 125 µs of silence (the "lead-in": the other UART needs time to synchronise after the row
   noise);
3. sends a **STATUS** frame;
4. listens for the ESP32's reply: **it must start within 6 ms** after the end of the frame, otherwise the slot
   ends;
5. ends the slot when, after the last reply byte, there is ≥ 0.5 ms of silence (hard slot limit 25 ms);
6. gives the display rows back.

Between slots the ESP32 sees row noise on its RX and must discard everything that does not look like a frame
(search for `A5 5A`, length, CRC). If there is no reply five times in a row, the clock stops waiting and polls
once every 5 s.

Because of the 6 ms window an ordinary ESPHome loop (≈16 ms) is not suitable; the reply is written in
MicroPython's own fast loop.

## Frame

```
A5 5A  LEN  TYPE  DATA[LEN]  CRC8
```

`CRC8`: polynomial `0x07`, initial value 0, computed over the bytes `LEN, TYPE, DATA`.

## Types

| TYPE | Direction | Content |
|---|---|---|
| `0x01` STATUS | clock → ESP32 | see below, `LEN = 19` (version 2; version 1 had 18, without the counter) |
| `0x80` PING | ESP32 → clock | empty, just "I'm here" (a frame without a command) |
| `0x81` TEXT | ESP32 → clock | a `kind` byte + CP1251 text, up to 40 characters. `kind`: 0 clear, 1 "holiday of the day" (shown until cleared), 2 show once right now |
| `0x82` TIME | ESP32 → clock | `sec, min, hour, day, month, year (2 digits)`, binary; accepted only while the clock shows the main screen |
| `0x83` BRIGHT | ESP32 → clock | `0…5` level, `6` auto (lasts until power-off, not written to EEPROM) |
| `0x84` INTERVAL | ESP32 → clock | `1…60` seconds between slots (in RAM; resets after five slots without a reply) |
| `0x85` ISP | ESP32 → clock | the four bytes `"ISP!"`: the clock reboots into the factory bootloader (`IAP_CONTR = 0x60`), after which it can be flashed |

### STATUS (`DATA`, version 2)

| Bytes | Field |
|---|---|
| 0 | protocol version (2) |
| 1 | flags: bit0 has BMx280, bit1 has humidity (BME280), bit2 has Si7021, bit3 text from the ESP32 is active |
| 2–3 | temperature, 0.1 °C, int16, big-endian |
| 4–5 | humidity, 0.01 %, `0xFFFF` = none |
| 6–7 | pressure, 0.1 mmHg, int16, `0x8000` = none |
| 8–10 | hour, minute, second |
| 11–13 | day, month, year (2 digits) |
| 14 | weekday 1…7 |
| 15 | screen mode (0 main) |
| 16 | frame counter |
| 17 | current brightness |
| 18 | **accepted commands counter** (TEXT, TIME, BRIGHT) |

## Command acknowledgement

The ESP32's reply can be lost (noise, busy). So in one slot the ESP32 sends **one** command and remembers the
current value of the `accepted` counter; if in the next STATUS it has changed, the command was accepted and is
removed from the queue, otherwise it is repeated (up to 8 times). A command of the same type replaces an older
one. INTERVAL and PING do not increase the counter, so the ESP32 simply repeats INTERVAL in every empty reply
(after a restart the clock learns it again).

## Holidays

Kept by the ESP32 (`esp32app/holidays.py`): on the right day it sends TEXT `kind=1`, the next day TEXT
`kind=0`. The clock shows such a text instead of the built-in one, and after an ESP32 restart it sees from the
flag that the text is gone and sends it again.
