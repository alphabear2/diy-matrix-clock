"""Wi-Fi update of the ESP32 program: unpacking, refusal of bad files, rollback."""
import os as _os
_os.chdir(_os.path.dirname(_os.path.abspath(__file__)))   # tests use paths relative to test/

import json, os, shutil, subprocess, sys, tempfile, types
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))) + '/'
sys.path.insert(0, R + 'esp32app')
import update

def fresh():
    d = tempfile.mkdtemp() + '/'
    for n in update.ALLOWED:
        open(d + n, 'w').write('old = %r\n' % n if n.endswith('.py') else '<old>')
    return d

subprocess.run([R + 'make_update.py', 'v9'], check=True, stdout=subprocess.DEVNULL)
good = open(R + 'diyclock-update.bin', 'rb').read()
ok = []
def say(name, value): ok.append(value); print(('ok   ' if value else 'FAIL ') + name)

def attempt(data):
    d = fresh(); open(d + 'b', 'wb').write(data)
    try:
        return d, update.apply(d + 'b', d)
    except ValueError as e:
        return d, e

d, v = attempt(good)
say('good bundle accepted', v == 'v9')
say('files replaced, old ones kept', all(open(d + n, 'rb').read() == open(R + 'esp32app/' + n, 'rb').read() and os.path.exists(d + 'bak_' + n) for n in update.ALLOWED))
say('marked as on trial', json.load(open(d + 'trial.json'))['boots'] == 0)

def untouched(d):
    return all(not os.path.exists(d + 'bak_' + n) and not os.path.exists(d + 'new_' + n) for n in update.ALLOWED) and not os.path.exists(d + 'trial.json')
def bundle(name, data, crc=None):
    import binascii
    return b'DIYCLOCK x\nFILE %s %d %d\n' % (name, len(data), binascii.crc32(data) if crc is None else crc) + data + b'\nEND\n'
for label, data in (('junk', b'hello'), ('truncated', good[:len(good) // 2]), ('corrupted byte', good[:200] + b'#' + good[201:]),
                    ('boot.py cannot be replaced', bundle(b'boot.py', b'x=1\n')), ('path tricks', bundle(b'../x.py', b'x=1\n')),
                    ('syntax error', bundle(b'app.py', b'def (:\n')), ('wrong checksum', bundle(b'app.py', b'x=1\n', 5))):
    d, r = attempt(data)
    say('refused, nothing changed: ' + label, isinstance(r, ValueError) and untouched(d))

# boot.py: first start after an update arms the watchdog, the second one rolls back
d, _ = attempt(good)
wdt = []
sys.modules['machine'] = types.SimpleNamespace(WDT=lambda timeout: wdt.append(timeout))
code = open(R + 'esp32app/boot.py').read()
cwd = os.getcwd(); os.chdir(d)
exec(compile(code, 'boot.py', 'exec'), {})
say('first boot: watchdog armed, new files stay', wdt == [90000] and open('app.py').read().startswith('"""'))
exec(compile(code, 'boot.py', 'exec'), {})
say('not confirmed: old files are back', all(open(n).read() in ('old = %r\n' % n, '<old>') for n in update.ALLOWED) and not os.path.exists('trial.json') and os.path.exists('rolled_back'))
os.chdir(cwd)
print('%d of %d passed' % (sum(ok), len(ok)))
