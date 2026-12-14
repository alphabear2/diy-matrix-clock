"""Cycle-based run: timer 0 fires every 2304 clocks (125 us at 18.432 MHz).
Instruction costs are the STC15 1T core's, from memory of its datasheet table,
so treat absolute numbers as approximate and compare old against new."""
import os as _os
_os.chdir(_os.path.dirname(_os.path.abspath(__file__)))   # tests use paths relative to test/

import multiprocessing as mp, os
from show import *

def table():
    t = [0] * 256
    def row(hi, i4, d, ind, rn):          # opcodes x4, x5, x6-7, x8-F
        t[hi << 4 | 4] = i4; t[hi << 4 | 5] = d
        t[hi << 4 | 6] = t[hi << 4 | 7] = ind
        for k in range(8, 16): t[hi << 4 | k] = rn
    row(0x0, 1, 3, 3, 2); row(0x1, 1, 3, 3, 2)              # INC, DEC
    for h in (0x2, 0x3, 0x4, 0x5, 0x6, 0x9, 0xE): row(h, 2, 2, 2, 1)
    row(0x7, 2, 3, 2, 2); row(0x8, 6, 3, 3, 2); row(0xA, 2, 1, 3, 3)
    row(0xB, 4, 5, 5, 4); row(0xC, 1, 3, 3, 2); row(0xD, 3, 5, 3, 4); row(0xF, 1, 2, 2, 1)
    for op in range(1, 256, 32): t[op] = 3                   # AJMP
    for op in range(0x11, 256, 32): t[op] = 4                # ACALL
    t.__class__
    for op, c in {0x00: 1, 0x02: 4, 0x12: 4, 0x22: 4, 0x32: 4, 0x03: 1, 0x13: 1, 0x23: 1, 0x33: 1,
                  0x10: 5, 0x20: 5, 0x30: 5, 0x40: 3, 0x50: 3, 0x60: 4, 0x70: 4, 0x80: 3,
                  0x42: 3, 0x43: 3, 0x52: 3, 0x53: 3, 0x62: 3, 0x63: 3, 0x72: 2, 0x82: 2, 0xA0: 2, 0xB0: 2,
                  0x73: 5, 0x83: 4, 0x93: 5, 0x90: 3, 0x92: 3, 0xA2: 2, 0xA3: 1, 0xA4: 2, 0xA5: 1,
                  0xB2: 3, 0xB3: 1, 0xC2: 3, 0xC3: 1, 0xD2: 3, 0xD3: 1, 0xC0: 3, 0xD0: 2,
                  0xE0: 2, 0xF0: 3, 0xE2: 3, 0xE3: 3, 0xF2: 4, 0xF3: 4, 0xD4: 3}.items():
        t[op] = c
    return t
COST = table()
PERIOD = 2304

class Timed(emu.CPU):
    def measure(self, frames):
        if not hasattr(self, 'cyc'):
            self.cyc, self.start = 0, None
        nxt = self.cyc + PERIOD
        self.isr, self.lost = [], 0
        scl, edge, self.high, self.low = 1, 0, [], []
        pending = False
        goal = len(self.frames) + frames
        while len(self.frames) < goal:
            if self.cyc >= nxt:
                nxt += PERIOD
                if pending: self.lost += 1
                pending = True
            if (pending and not self.in_isr and self.sfr[0xA8] & 0x82 == 0x82 and self.sfr[0x88] & 0x10):
                pending = False
                self.start = self.cyc
                self.push(self.pc & 255); self.push(self.pc >> 8)
                self.pc, self.in_isr = 0x0B, True
                self.cyc += 4
            was = self.in_isr
            op = self.code[self.pc]
            self.step()
            self.cyc += COST[op]
            if was and not self.in_isr:
                self.isr.append(self.cyc - self.start)
            now = self.sfr[emu.P4] >> 1 & 1
            if now != scl:
                if not self.in_isr:
                    (self.high if scl else self.low).append(self.cyc - edge)
                scl, edge = now, self.cyc

def run(task):
    name, hexfile, tilt = task
    c = Timed(hexfile, {0x68: emu.ds3231(26, 12, 6, 7), 0x76: emu.bme280()})
    c.tilt = tilt
    c.measure(60)                      # boot, sensor set-up
    c.measure(1000)                    # all screens up to the pressure screen, two sensor polls
    isr = sorted(c.isr)
    us = lambda n: n / 18.432
    return '%-4s tilt=%d  interrupt: mean %.1f us, worst %.1f us of 125 (%.0f%%), ticks lost %d | CPU in interrupt %.0f%% | I2C SCL shortest high %.2f us, low %.2f us' % (
        name, tilt, us(sum(isr) / len(isr)), us(isr[-1]), isr[-1] / PERIOD * 100, c.lost,
        sum(isr) / (len(isr) * PERIOD) * 100, us(min(c.high)), us(min(c.low)))

def delays():
    """Length of one millisecond of delay_ms in the new build."""
    import re
    m = open('../build/clock.map').read()
    addr = int(re.search(r'([0-9A-F]{8})\s+_delay_ms\b', m)[1], 16)
    for ms in (1, 5, 20, 149):
        c = Timed(NEW, {})
        c.pc, c.sfr[emu.DPL] = addr, ms
        c.push(0xFF); c.push(0xFF)
        n = 0
        while c.pc != 0xFFFF:
            op = c.code[c.pc]; c.step(); n += COST[op]
        print('new delay_ms(%d) = %.2f ms' % (ms, n / 18432))

if __name__ == '__main__':
    delays()
    tasks = [(n, h, t) for n, h in (('new', NEW),) for t in (False, True)]
    with mp.Pool(os.cpu_count()) as pool:
        for line in pool.map(run, tasks):
            print(line)
