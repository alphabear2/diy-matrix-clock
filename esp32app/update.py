"""Program update over Wi-Fi. A bundle is one file:

    DIYCLOCK <version>\n
    FILE <name> <size> <crc32>\n<size bytes>\n      (repeated)
    END\n

Files are unpacked piece by piece (RAM is scarce), checked, and only then
swapped in; boot.py restores the old ones if the new program does not start."""
import binascii
import gc
import os

import store

ALLOWED = ('app.py', 'link.py', 'holidays.py', 'clocktime.py', 'stcisp.py', 'store.py',
           'update.py', 'web.py', 'wifi.py', 'main.py', 'index.html', 'setup.html')


def apply(bundle, directory=''):
    """Returns the version; raises ValueError and changes nothing if unsure."""
    names = []
    try:
        with open(bundle, 'rb') as f:
            head = f.readline().split()
            if len(head) != 2 or head[0] != b'DIYCLOCK':
                raise ValueError('це не файл оновлення')
            version = head[1].decode()
            while True:
                line = f.readline().split()
                if line == [b'END']:
                    break
                if len(line) != 4 or line[0] != b'FILE':
                    raise ValueError('файл пошкоджений')
                name, size, want = line[1].decode(), int(line[2]), int(line[3])
                if name not in ALLOWED or name in names or not 0 < size < 40000:
                    raise ValueError('неочікуваний файл ' + name)
                names.append(name)
                crc, left = 0, size
                with open(directory + 'new_' + name, 'wb') as out:
                    while left:
                        piece = f.read(min(left, 512))
                        if not piece:
                            raise ValueError('файл обірваний')
                        out.write(piece)
                        crc = binascii.crc32(piece, crc)
                        left -= len(piece)
                if crc & 0xFFFFFFFF != want or f.read(1) != b'\n':
                    raise ValueError('контрольна сума не збігається: ' + name)
        if not names:
            raise ValueError('порожнє оновлення')
        for name in names:
            if name.endswith('.py'):
                gc.collect()
                with open(directory + 'new_' + name) as src:
                    try:
                        compile(src.read(), name, 'exec')
                    except SyntaxError:
                        raise ValueError('помилка в коді ' + name)
    except (OSError, UnicodeError):
        _discard(names, directory)
        raise ValueError('не вдалося прочитати оновлення')
    except ValueError:
        _discard(names, directory)
        raise
    for name in names:
        store.remove(directory + 'bak_' + name)
        if store.exists(directory + name):
            os.rename(directory + name, directory + 'bak_' + name)
        os.rename(directory + 'new_' + name, directory + name)
    store.save(directory + 'trial.json', {'files': names, 'boots': 0})
    store.remove(directory + 'rolled_back')
    return version


def _discard(names, directory):
    for name in names:
        store.remove(directory + 'new_' + name)
