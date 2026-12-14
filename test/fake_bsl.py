"""Simulated STC15 bootloader used by the programmer tests."""
import struct

def reply(payload):
    p = b'\x46\xb9\x68' + struct.pack('>H', len(payload) + 6) + payload
    return p + struct.pack('>H', sum(p[2:]) & 0xffff) + b'\x16'

class BSL:
    """Enough of the bootloader: the trim counter rises linearly with the value."""
    def __init__(self, fail_at=None):
        self.rx, self.tx, self.log, self.connected, self.fail_at = bytearray(), bytearray(), [], False, fail_at
        self.baud = 2400
    def status(self):
        s = bytearray(48)
        s[0] = 0x50
        s[1:3] = struct.pack('>H', 35925)
        s[4] = 0x7a
        s[5:8] = bytes((0x5f, 0x94, 0xfd))
        s[7] |= 1
        s[8:12] = struct.pack('>I', 18419000)
        s[12] = 0x8b
        s[17], s[18] = 0x72, ord('T')
        s[20:22] = b'\xf5\x17'
        s[22] = 0x05
        s[37] = 0xbf
        return bytes(s)
    def feed(self, data):
        for b in data:
            if not self.rx and b in (0x7f, 0xfe):
                if not self.connected and b == 0x7f:
                    self.connected = True
                    self.tx += reply(self.status())
                elif self.pending:
                    self.tx += reply(self.pending); self.pending = None
                continue
            if not self.rx and b != 0x46:
                continue
            self.rx.append(b)
            if len(self.rx) >= 5 and len(self.rx) == struct.unpack('>H', self.rx[3:5])[0] + 2:
                self.packet(bytes(self.rx[5:-3])); self.log.append(bytes(self.rx)); self.rx = bytearray()
    pending = None
    def packet(self, p):
        cmd = p[0]
        if self.fail_at == cmd:
            return
        if cmd == 0x00:
            base = {0x00: 9000, 0x40: 11500, 0x80: 14200, 0xc0: 17000}
            pairs = [(p[2 + 2 * i], p[3 + 2 * i]) for i in range(p[1])]
            counts = [base[r] + t * 21 for t, r in pairs]
            self.pending = bytes((0x00, len(pairs))) + b''.join(struct.pack('>H', c) for c in counts)
        elif cmd == 0x03:
            self.tx += reply(b'\x03' + bytes(range(1, 8)))
        elif cmd in (0x22, 0x02):
            self.tx += reply(b'\x02\x54')
        elif cmd in (0x07, 0x04):
            self.tx += reply(bytes((cmd, 0x54)))
        elif cmd in (0x01, 0x05):
            self.tx += reply(bytes((cmd,)))

class Port:
    def __init__(self, bsl): self.bsl = bsl; self.bauds = []
    def write(self, d): self.bsl.feed(d)
    def read(self, n):
        d = bytes(self.bsl.tx[:n]); del self.bsl.tx[:n]; return d
    def any(self): return len(self.bsl.tx)
    def drain(self): self.bsl.tx.clear()
    def set_baud(self, b, t): self.bauds.append(b)

