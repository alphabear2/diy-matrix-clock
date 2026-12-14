# Runs before main.py. Never replaced by a Wi-Fi update: it is the way back.
# After an update, trial.json exists until the new program proves itself. If it
# does not, the watchdog restarts the board and the old files return.
import json
import os

import machine


def _rollback():
    try:
        with open('trial.json') as f:
            trial = json.load(f)
    except (OSError, ValueError):
        return
    if trial.get('boots', 0) >= 1:
        for name in trial.get('files', ()):
            try:
                os.stat('bak_' + name)
            except OSError:
                continue
            try:
                os.remove(name)
            except OSError:
                pass
            os.rename('bak_' + name, name)
        os.remove('trial.json')
        with open('rolled_back', 'w') as f:
            f.write('1')
        print('boot: update rolled back')
    else:
        trial['boots'] = 1
        with open('trial.json', 'w') as f:
            json.dump(trial, f)
        machine.WDT(timeout=90000)


_rollback()
