"""Compare a reference firmware image with the new build in the emulator.
   OLD_HEX=reference.hex python3 compare.py     (uses all CPU cores, ~15 min)"""
import sys, os
if not os.environ.get("OLD_HEX"):
    sys.exit("set OLD_HEX to the reference .hex (for example the firmware that was on the clock before)")
import os as _os
_os.chdir(_os.path.dirname(_os.path.abspath(__file__)))   # tests use paths relative to test/

import itertools, multiprocessing as mp, os
from show import *
emu.TICK = 300
SET, INC, DEC, LONG = 1, 2, 4, 40

def boot(hexfile, rtc=(26, 12, 4, 5), raw_t=519888, sensor=True, temp=23):
    clk = emu.ds3231(*rtc, temp=temp)
    dev = {0x68: clk}
    if sensor:
        dev[0x76] = emu.bme280(raw_t=raw_t)
    return emu.CPU(hexfile, dev), clk

def stable(frames):
    return {k for k, g in itertools.groupby(frames) if len(list(g)) >= 3}

def press(c, mask, hold=8):
    c.buttons = mask; c.run(hold); c.buttons = 0; c.run(20)

def menu(hexfile):
    """Walk the menu, then change and save five settings."""
    c, _ = boot(hexfile); c.run(60)
    seen = []
    press(c, SET, LONG)
    for _ in range(10):
        seen.append(c.frames[-1]); press(c, INC)
    for _ in range(3):                      # from item 0 to "hour signal"
        press(c, INC)
    for _ in range(5):                      # hour signal, font, disp, dot, brightness
        press(c, SET); press(c, INC); seen.append(c.frames[-1]); press(c, SET); c.run(20)
        press(c, SET, LONG); press(c, INC)  # reopen the menu, next item
    return seen, bytes(c.eeprom[:19])

def feb(hexfile, year):
    c, clk = boot(hexfile, rtc=(year, 2, 28, 1)); c.run(60)
    press(c, SET, LONG); press(c, INC); press(c, SET)    # menu -> date -> year
    press(c, SET); press(c, SET)                         # month, day
    press(c, INC); press(c, SET); c.run(20)              # +1, save
    return '%02x.%02x' % (clk.regs[4], clk.regs[5])

def screens(hexfile, rtc, frames):
    c, _ = boot(hexfile, rtc=rtc); c.run(frames)
    return stable(c.frames)

def cold(hexfile, kw):
    c, _ = boot(hexfile, **kw); c.run(1530)
    return c.frames[-1]

RUNS = {'full cycle 6 Dec': ((26, 12, 6, 7), 7000), '10 May (2nd Sunday)': ((26, 5, 10, 7), 3500),
        '31 Jul (last Friday)': ((26, 7, 31, 5), 3500), '13 Sep (day 256)': ((26, 9, 13, 7), 3500),
        '4 Dec (no holiday)': ((26, 12, 4, 5), 3500)}
COLD = {'BME280 -5 C': dict(raw_t=424200), 'BME280 -15 C': dict(raw_t=392464),
        'DS3231 only, -5 C': dict(sensor=False, temp=-5)}

def job(task):
    kind, hexfile, arg = task
    if kind == 'menu': return task, menu(hexfile)
    if kind == 'feb': return task, feb(hexfile, arg)
    if kind == 'cold': return task, cold(hexfile, COLD[arg])
    return task, screens(hexfile, *RUNS[arg])

if __name__ == '__main__':
    kinds = [('menu', None), ('feb', 27), ('feb', 28)] + [('run', n) for n in RUNS]
    tasks = [(k, h, a) for k, a in kinds for h in (OLD, NEW)] + [('cold', NEW, n) for n in COLD]
    got = {}
    with mp.Pool(os.cpu_count()) as pool:
        for (kind, hexfile, arg), res in pool.imap_unordered(job, tasks):
            if kind == 'cold':
                print('%s, new build:' % arg); print(art(res), flush=True); continue
            got[kind, hexfile, arg] = res
            if (kind, OLD, arg) not in got or (kind, NEW, arg) not in got:
                continue
            a, b = got[kind, OLD, arg], got[kind, NEW, arg]
            if kind == 'menu':
                print('menu: %d of %d screens differ; saved settings %s\n  old %s\n  new %s' % (
                    sum(x != y for x, y in zip(a[0], b[0])), len(a[0]),
                    'SAME' if a[1] == b[1] else 'DIFFER', a[1].hex(' '), b[1].hex(' ')), flush=True)
            elif kind == 'feb':
                print('28.02.20%d +1 day: old %s, new %s' % (arg, a, b), flush=True)
            else:
                print('%-22s old=%d new=%d only_old=%d only_new=%d' % (
                    arg, len(a), len(b), len(a - b), len(b - a)), flush=True)
