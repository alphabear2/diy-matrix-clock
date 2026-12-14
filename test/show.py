"""Common bits of the tests: the emulator, drawing a frame, and where the firmware is."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import emu                                           # noqa: F401  (re-exported)
NEW = os.environ.get('NEW_HEX', os.path.join(ROOT, 'clock-link.hex'))
OLD = os.environ.get('OLD_HEX')                       # optional reference build for compare.py

def art(f):
    """A frame as text, the way the clock shows it (rotated 180 degrees)."""
    return '\n'.join(''.join('#' if v >> b & 1 else '.' for v in f[::-1]) for b in range(6, -1, -1))
