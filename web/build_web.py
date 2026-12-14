#!/usr/bin/env python3
"""Assemble the web emulator (self-contained HTML files).
  public.html - the demo firmware (public holidays + free slots for the visitor's own)
Run make_demo.py first. The Python emulator's result of a scripted run is stored
in each page; the page's self-test must reproduce it."""
import json, multiprocessing as mp, os, re, sys
here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(here, '..', 'test'))
import emu
emu.TICK = 300

def reference(path):
    c = emu.CPU(path, {0x68: emu.ds3231(26, 12, 4, 5), 0x76: emu.bme280()})
    c.run(60)
    for mask, hold in ((1, 40), (2, 8), (2, 8), (1, 8), (2, 8), (1, 8), (4, 8)):
        c.buttons = mask; c.run(hold); c.buttons = 0; c.run(20)
    h = 0x811c9dc5
    for f in c.frames:
        for v in f:
            h = (h ^ v) * 0x01000193 & 0xFFFFFFFF
    return [c.count, len(c.frames), h, c.eeprom[:19].hex()]

read = lambda p: open(p, encoding='utf-8').read()

def demo_symbols():
    m = {n: int(a, 16) for a, n in re.findall(r'([0-9A-F]{8})\s+_(\w+)', read(os.path.join(here, 'demo-build', 'clock.map')))}
    return {'holidays': m['holidays'], 'slots': 12, 'slotSize': 48, 'widgetNumber': m['widgetNumber'],
            'seqPos': m['seqPos'], 'screenTime': m['screenTime'], 'scrollIndex': m['scroll_index'],
            'renderSize': m['render_buffer_size']}

PAGES = {
    'public': [('Нова прошивка (SDCC), демо', os.path.join(here, 'demo.hex'), demo_symbols())],
}

if __name__ == '__main__':
    paths = [p for fw in PAGES.values() for _, p, _ in fw]
    with mp.Pool(os.cpu_count()) as pool:
        refs = dict(zip(paths, pool.map(reference, paths)))
    for variant, firmware in PAGES.items():
        config = {'variant': variant, 'selftest': [refs[p] for _, p, _ in firmware],
                  'firmware': [{'title': t, 'hex': read(p), 'symbols': s} for t, p, s in firmware]}
        page = read(os.path.join(here, 'page.html'))
        for mark, text in (('/*EMU*/', read(os.path.join(here, 'emu.js'))),
                           ('/*CONFIG*/', json.dumps(config, ensure_ascii=False).replace('</', '<\\/'))):
            assert page.count(mark) == 1, mark
            page = page.replace(mark, text)
        out = os.path.join(here, variant + '.html')
        open(out, 'w', encoding='utf-8').write(page)
        print(variant, os.path.getsize(out), 'bytes')
