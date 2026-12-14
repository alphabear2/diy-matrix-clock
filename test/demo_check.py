"""Same tricks the web page uses, on the demo firmware: own holidays patched into
free table slots, and raw sensor readings computed from wanted values."""
import os as _os
_os.chdir(_os.path.dirname(_os.path.abspath(__file__)))   # tests use paths relative to test/

import re
from show import *
emu.TICK = 300
W = os.path.dirname(os.path.dirname(os.path.abspath(__file__))) + '/web/'
S = {n: int(a, 16) for a, n in re.findall(r'([0-9A-F]{8})\s+_(\w+)', open(W + 'demo-build/clock.map').read())}
def tfine(a): return ((((a >> 3) - (27504 << 1)) * 26435) >> 11) + (((((a >> 4) - 27504) ** 2 >> 12) * 50) >> 14)
def celsius(a): return ((tfine(a) * 5 + 128) >> 8) / 100
def mmhg(a, tf):
    v1 = tf / 2 - 64000; v2 = v1 * v1 * -7 / 32768; v2 += v1 * 140 * 2; v2 = v2 / 4 + 2855 * 65536
    v1 = (3024 * v1 * v1 / 524288 + -10685 * v1) / 524288; v1 = (1 + v1 / 32768) * 36477
    p = (1048576 - a - v2 / 4096) * 6250 / v1
    return (p + (6000 * p * p / 2147483648 + p * -14600 / 32768 + 15500) / 16) / 133.322
def humi(a, tf):
    h = tf - 76800
    h = (a - (313 * 64 + 50 / 16384 * h)) * (362 / 65536 * (1 + 30 / 67108864 * h))
    return h * (1 - 75 * h / 524288)
def solve(f, lo, hi, want):
    rising = f(hi) > f(lo)
    while lo < hi:
        m = (lo + hi) >> 1
        if (f(m) < want) == rising: lo = m + 1
        else: hi = m
    return lo
def s16(x, a): return int.from_bytes(x[a:a + 2], 'little', signed=True)
for t, h, p in ((22, 45, 750), (-12, 80, 770)):
    rt = solve(celsius, 250000, 750000, t + 0.2); tf = tfine(rt)
    c = emu.CPU(W + 'demo.hex', {0x68: emu.ds3231(26, 3, 3, 2), 0x76: emu.bme280(rt, solve(lambda a: mmhg(a, tf), 100000, 900000, p + .05), solve(lambda a: humi(a, tf), 0, 65535, h + .05))})
    c.run(200)
    print('wanted %d C %d %% %d mm -> firmware reads %.1f C %.1f %% %.1f mm' % (t, h, p,
          s16(c.xram, S['temperature']) / 10, s16(c.xram, S['humidity']) / 10, s16(c.xram, S['pressure']) / 10))
# own holiday on a day without one: 3 March 2026
text = "Проба: п'ять ї є".encode('cp1251')
c = emu.CPU(W + 'demo.hex', {0x68: emu.ds3231(26, 3, 3, 2)})
at = S['holidays']; ptr = c.code[at + 3] | c.code[at + 4] << 8
print('slot 0 record', list(c.code[at:at + 5]), 'string at %04x' % ptr, 'next slot string at %04x' % (c.code[at + 8] | c.code[at + 9] << 8))
c.run(60); print('before patch: rendered columns', c.xram[S['render_buffer_size']])
c.code[ptr:ptr + 48] = bytes(48); c.code[ptr:ptr + len(text)] = text
c.code[at:at + 3] = bytes((3, 3, len(text) + 1))
c.run(60); print('after patch: rendered columns', c.xram[S['render_buffer_size']])
x = c.xram; x[S['widgetNumber']] = 6; x[S['seqPos']] = 9; x[S['screenTime']] = 0; x[S['scroll_index']] = 0; x[S['scroll_index'] + 1] = 0
c.run(230); print('show-now, screen after 230 refreshes:'); print(art(c.frames[-1]))
