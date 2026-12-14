#!/usr/bin/env python3
"""Build the firmware for the PUBLIC web demo: personal holidays are removed from
the source before compiling, and empty slots are added that the web page fills
with the visitor's own holidays."""
import os, re, shutil, subprocess, sys
web = os.path.dirname(os.path.abspath(__file__))
root = os.path.dirname(web)
src, demo = os.path.join(root, 'src'), os.path.join(web, 'demo-src')
SLOTS, SLOT_SIZE = 12, 48

# allow-list: anything not named here is dropped
PUBLIC = '''01_01 01_22 02_14 02_16 04_01 04_26 04_30 05_15 06_01 06_28 07_15 08_12 08_23
08_24 09_01 09_21 10_01 10_27 10_28 12_06 12_25 12_31 256_day 05_02_SUN_matherday
05_03_THU_vishivankaday 06_03_SUN_fatherday 07_lastfriday 08_02_SUM_buildersday
08_beerday 10_01_SUN_educatorday 11_04_SAT_holodomorsday'''.split()
REWORD = {'06_28': 'День конституції', '256_day': 'День програміста'}

shutil.rmtree(demo, ignore_errors=True)
shutil.copytree(src, demo)
path = os.path.join(demo, 'holidays.c')
text = open(path, encoding='utf-8').read()

head, rest = text.split('__code char hd_', 1)
body, tail = ('__code char hd_' + rest).split('HOLIDAY __code holidays[] = {', 1)
table, tail = tail.split('\n};', 1)
strings = dict(re.findall(r'__code char hd_(\w+)\[\] = "([^"]*)";', body))
records = {m[1]: m[0] for m in re.findall(r'(hA\w+\([^)]*\bhd_(\w+)\s*\))', table)}
missing = [k for k in PUBLIC if k not in strings or k not in records]
assert not missing, missing

new = head
new += ''.join('__code char hd_%s[] = "%s";\n' % (k, REWORD.get(k, strings[k])) for k in PUBLIC)
new += ''.join('__code char user_%02d[%d] = "";\n' % (i, SLOT_SIZE) for i in range(SLOTS))
new += '\nHOLIDAY __code holidays[] = {\n'
# visitor's slots come first so they win over built-in entries of the same day
new += ''.join('\t{ 0, 0, %d, (__code uint8_t *)user_%02d },\n' % (SLOT_SIZE, i) for i in range(SLOTS))
new += ''.join('\t%s,\n' % records[k] for k in PUBLIC)
new += '};' + tail
open(path, 'w', encoding='utf-8').write(new)
subprocess.run([sys.executable, os.path.join(root, 'build.py'), 'web/demo-src', 'web/demo-build', 'web/demo.hex'], check=True,
               stdout=subprocess.DEVNULL)
mapfile = open(os.path.join(web, 'demo-build', 'clock.map')).read()
print('demo firmware built; public holidays:', len(PUBLIC), 'holidays table at',
      re.search(r'([0-9A-F]{8})\s+_holidays\b', mapfile)[1])
