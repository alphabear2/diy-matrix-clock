#!/usr/bin/env python3
"""Build the firmware with SDCC. Sources are UTF-8; the clock's font is CP1251,
so every file is converted into build/ before compiling.
Usage: ./build.py [-DNAME] [source_dir build_dir output.hex]   (default: src build clock.hex)
  ./build.py -DWITH_LINK -DONLY_BME280 src build-link clock-link.hex    (ESP32 link)"""
import os, shutil, subprocess, sys
root = os.path.dirname(os.path.abspath(__file__))
defines = [a for a in sys.argv[1:] if a.startswith('-D')]
args = [a for a in sys.argv[1:] if a not in defines] or ['src', 'build', 'clock.hex']
src, out, target = (os.path.join(root, a) for a in args)
# SDCC is taken from PATH, or from the bin directory named in $SDCC_BIN
env = dict(os.environ)
if os.environ.get('SDCC_BIN'):
    env['PATH'] = os.environ['SDCC_BIN'] + os.pathsep + env['PATH']
shutil.rmtree(out, ignore_errors=True)
os.makedirs(out)
for name in os.listdir(src):
    with open(os.path.join(src, name), encoding='utf-8') as f:
        text = f.read()
    # comments may hold characters CP1251 lacks; string literals must not
    with open(os.path.join(out, name), 'wb') as f:
        f.write(text.encode('cp1251', errors='replace'))
flags = ['-mmcs51', '--model-small', '--opt-code-size',
         '--iram-size', '256', '--xram-size', '768', '--code-size', '24576']
units = ['main'] + sorted(n[:-2] for n in os.listdir(out) if n.endswith('.c') and n != 'main.c')
def run(args):
    p = subprocess.run(['sdcc'] + flags + defines + args, cwd=out, env=env, text=True,
                       capture_output=True, errors='replace')
    if p.stdout or p.stderr:
        print(p.stdout + p.stderr, end='')
    if p.returncode:
        sys.exit('build failed: ' + ' '.join(args))
for u in units:
    run(['-c', u + '.c'])
run([u + '.rel' for u in units] + ['-o', 'clock.ihx'])
with open(os.path.join(out, 'clock.ihx')) as f, open(target, 'w') as g:
    g.write(f.read())
