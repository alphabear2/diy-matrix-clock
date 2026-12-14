#!/usr/bin/env python3
"""make_update.py [version]  ->  diyclock-update.bin, to upload on the clock's page."""
import binascii, os, sys, time
root = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(root, 'esp32app'))
src = os.path.join(root, 'esp32app')
names = ('app.py', 'link.py', 'holidays.py', 'clocktime.py', 'stcisp.py', 'store.py',
         'update.py', 'web.py', 'wifi.py', 'index.html', 'setup.html', 'main.py')
version = sys.argv[1] if len(sys.argv) > 1 else time.strftime('%Y%m%d-%H%M')
out = b'DIYCLOCK %s\n' % version.encode()
for name in names:
    data = open(os.path.join(src, name), 'rb').read()
    out += b'FILE %s %d %d\n' % (name.encode(), len(data), binascii.crc32(data) & 0xFFFFFFFF) + data + b'\n'
out += b'END\n'
target = os.path.join(root, 'diyclock-update.bin')
open(target, 'wb').write(out)
print(target, len(out), 'bytes, version', version)
