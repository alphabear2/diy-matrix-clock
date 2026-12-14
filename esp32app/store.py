"""Small JSON files in the ESP32's flash, written so that a power cut cannot
leave a half-written one."""
import json
import os


def load(path, default):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def save(path, value):
    with open(path + '.tmp', 'w') as f:
        json.dump(value, f)
    try:
        os.remove(path)
    except OSError:
        pass
    os.rename(path + '.tmp', path)


def exists(path):
    try:
        os.stat(path)
        return True
    except OSError:
        return False


def remove(path):
    try:
        os.remove(path)
    except OSError:
        pass
