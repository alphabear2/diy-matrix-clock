"""Differential test of esp32app/stcisp.py against stcgal's own Stc15Protocol:
both talk to the same simulated bootloader and must send identical packets.
Needs stcgal:  pip install stcgal"""
import os as _os
_os.chdir(_os.path.dirname(_os.path.abspath(__file__)))   # tests use paths relative to test/

import io, struct, sys, contextlib
sys.path.insert(0, '../esp32app')
import stcisp
from stcgal import protocols

from fake_bsl import BSL, Port

class Serial(Port):                       # what stcgal expects from pyserial
    def inWaiting(self): return self.any()
    def flush(self): pass
    def flushInput(self): self.drain()
    def close(self): pass
    parity = None; timeout = 1; interCharTimeout = 1; baudrate = 2400

image = bytes(stcisp.parse_hex(open('../clock-link.hex').read()))

# --- original
a = BSL()
protocols.serial.Serial = lambda *args, **kw: Serial(a)
protocols.time.sleep = lambda s: None
g = protocols.Stc15Protocol('x', 2400, 19200, 18432000)
g.progress_cb = lambda *x: None
with contextlib.redirect_stdout(io.StringIO()):
    g.connect(); g.initialize(); g.handshake()
    data = image + b'\xff' * ((-len(image)) % 512)
    g.erase_flash(len(data), 24576); g.program_flash(data); g.program_options(); g.disconnect()

# --- port
b = BSL()
f = stcisp.Flasher(Port(b), lambda s: None)
stages = [s for s, _ in f.flash(image)]

print('packets: stcgal %d, port %d' % (len(a.log), len(b.log)))
bad = [i for i, (x, y) in enumerate(zip(a.log, b.log)) if x != y]
print('differences:', len(bad), 'identical' if not bad and len(a.log) == len(b.log) else '')
for i in bad[:3]:
    print(i, a.log[i].hex(' '), '\n', b.log[i].hex(' '))
print('stages:', sorted(set(stages), key=stages.index))
# failures must stop before erasing
for cmd, name in ((0x00, 'no trim answer'), (0x05, 'no prepare answer')):
    c = BSL(fail_at=cmd)
    try:
        list(stcisp.Flasher(Port(c), lambda s: None).flash(image))
        print(name, 'NOT DETECTED')
    except (stcisp.FrameError, stcisp.ProtocolError) as e:
        print('%s -> error, erase sent: %s' % (name, any(p[5] == 0x03 for p in c.log)))
for text, why in (('hello', 'not hex'), (':00000001FF\n', 'empty'), (open('../clock-link.hex').read()[:3000], 'truncated')):
    try:
        stcisp.parse_hex(text); print('accepted', why, '!')
    except ValueError:
        print('rejected:', why)
