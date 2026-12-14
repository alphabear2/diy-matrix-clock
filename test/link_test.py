import os as _os
_os.chdir(_os.path.dirname(_os.path.abspath(__file__)))   # tests use paths relative to test/
import os
"""Exercise the ESP32 link of clock-link.hex in the emulator."""
import re
from show import *
import esp
emu.TICK = 300
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))) + '/'
S = {n: int(a, 16) for a, n in re.findall(r'([0-9A-F]{8})\s+_(\w+)', open(R + 'build-link/clock.map').read())}
SECOND = 8000 * emu.TICK

def make(latency=0.5, tilt=False, attach=True):
    clk = emu.ds3231(26, 3, 3, 2, temp=23)
    c = emu.CPU(R + 'clock-link.hex', {0x68: clk, 0x76: emu.bme280()})
    c.tilt = tilt
    c.esp = esp.Esp(latency) if attach else esp.Esp()
    if not attach:
        c.esp.from_clock = lambda byte, cpu: c.esp.buf.append(byte)
    return c, clk

def run_seconds(c, s):
    end = c.count + int(s * SECOND)
    while c.count < end:
        c.run(10)

def bad(c):
    return {k: v for k, v in c.errors.items() if v}

c, clk = make()
run_seconds(c, 14)
got = c.esp.got
print('1. status frames in 14 s:', len(got), ' last:', got[-1][1] if got else None)
gaps = [(b[0] - a[0]) / SECOND for a, b in zip(got, got[1:])]
print('   interval %.2f..%.2f s, line errors: %s' % (min(gaps), max(gaps), bad(c) or 'none'))

def text(kind, t):
    return esp.frame(esp.TEXT, bytes((kind,)) + t.encode('cp1251'))

message = "Привіт з ESP32! Їжак є"
c.esp.queue = [text(1, message)]
run_seconds(c, 2)
x = c.xram
print('2. holiday text stored:', bytes(x[S['commText']:S['commText'] + x[S['commTextLen']]]).decode('cp1251') == message,
      ' rendered columns:', x[S['render_buffer_size']])
c.esp.queue = [text(0, '')]
run_seconds(c, 2)
print('   cleared: columns now', x[S['render_buffer_size']])

c.esp.queue = [text(2, 'Чайник готовий')]
run_seconds(c, 2)
print('3. one-off message: screen =', x[S['widgetNumber']], '(6 = scrolling), scroll position', x[S['scroll_index']])
run_seconds(c, 11)
print('   after the scroll: screen =', x[S['widgetNumber']], ' text kind', x[S['commTextKind']], '(0 = dropped)')

c.esp.queue = [esp.frame(esp.TIME, (7, 45, 21, 28, 2, 28)), esp.frame(esp.BRIGHT, (2,))]
run_seconds(c, 2)
print('4. time + brightness: DS3231 = %02x:%02x %02x.%02x.%02x wday %x, brightness %d' % (
      clk.regs[2], clk.regs[1], clk.regs[4], clk.regs[5], clk.regs[6], clk.regs[3], c.esp.got[-1][1]['bright']))

c.esp.queue = [bytes((0xA5, 0x5A, 3, esp.TEXT, 1, 65, 66, 0)), esp.frame(esp.TIME, (99, 99, 99, 99, 99, 99))]
run_seconds(c, 2)
print('5. broken CRC and nonsense time ignored: kind', x[S['commTextKind']], ' DS3231 hour %02x' % clk.regs[2])

longest = 'Щ' * 40
c.esp.queue = [text(1, longest)]
run_seconds(c, 2)
print('6. 40 character text arrived whole:', x[S['commTextLen']] == 40, ' line errors:', bad(c) or 'none')

for latency, tilt in ((2.0, False), (0.5, True), (4.5, False), (8.0, False)):
    c, _ = make(latency, tilt)
    c.esp.queue = [text(1, 'тест')]
    run_seconds(c, 8)
    print('7. ESP32 answers after %.1f ms, tilt=%d: text %s, errors %s' % (
          latency, tilt, 'received' if c.xram[S['commTextKind']] == 1 else 'NOT received', bad(c) or 'none'))

c, _ = make(attach=False)
run_seconds(c, 40)
n = c.esp.buf.count(b'\xa5\x5a'[0])
print('8. nobody connected: %d frames in 40 s (backs off to one per 5 s)' % len(esp.parse(c.esp.buf)))

c, _ = make()
c.esp.keepalive = esp.frame(esp.INTERVAL, (4,))
run_seconds(c, 20)
gaps = [(b[0] - a[0]) / SECOND for a, b in zip(c.esp.got, c.esp.got[1:])]
print('9. interval 4 s asked: gaps', ' '.join('%.1f' % g for g in gaps))
c.esp.keepalive = esp.frame(esp.INTERVAL, (99,))
n = len(c.esp.got); run_seconds(c, 9)
print('   99 s refused, still', ' '.join('%.1f' % ((b[0] - a[0]) / SECOND) for a, b in zip(c.esp.got[n - 1:], c.esp.got[n:])))
c.esp.keepalive = esp.frame(esp.INTERVAL, (2,))
run_seconds(c, 6); c.esp.silent = True
n = len(c.esp.got); run_seconds(c, 25)
print('   ESP32 goes silent at 2 s: gaps', ' '.join('%.1f' % ((b[0] - a[0]) / SECOND) for a, b in zip(c.esp.got[n - 1:], c.esp.got[n:])))

c, _ = make()
run_seconds(c, 6)
before = c.esp.got[-1][1]['accepted']
c.esp.queue = [esp.frame(esp.BRIGHT, (4,))]
run_seconds(c, 3)
print('10. command counter %d -> %d' % (before, c.esp.got[-1][1]['accepted']))
c.esp.queue = [esp.frame(esp.ISP, b'nope')]
run_seconds(c, 2)
print('11. wrong magic ignored:', not c.reset_to_isp)
c.esp.queue = [esp.frame(esp.ISP, b'ISP!')]
end = c.count + 3 * SECOND
try:
    while not c.reset_to_isp and c.count < end:
        c.run(2)
except RuntimeError:
    pass        # in the real chip the bootloader takes over here
print('    "ISP!" restarts into the bootloader:', c.reset_to_isp)
