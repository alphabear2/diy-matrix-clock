"""The ESP32 side of the link, as a reference implementation and a test double.
Frame: A5 5A LEN TYPE DATA[LEN] CRC8(poly 07 over LEN, TYPE, DATA)"""
PING, STATUS, TEXT, TIME, BRIGHT, INTERVAL, ISP = 0x80, 0x01, 0x81, 0x82, 0x83, 0x84, 0x85

def crc8(data):
    c = 0
    for b in data:
        c ^= b
        for _ in range(8):
            c = (c << 1 ^ 0x07 if c & 0x80 else c << 1) & 255
    return c

def frame(kind, data=b''):
    body = bytes((len(data), kind)) + bytes(data)
    return b'\xa5\x5a' + body + bytes((crc8(body),))

def parse(buf):
    """Take complete frames out of a noisy byte stream (buf is a bytearray)."""
    out = []
    while True:
        i = buf.find(b'\xa5\x5a')
        if i < 0:
            del buf[:max(0, len(buf) - 1)]
            return out
        del buf[:i]
        if len(buf) < 3:
            return out
        if buf[2] > 48:
            del buf[:2]
            continue
        end = buf[2] + 5
        if len(buf) < end:
            return out
        if crc8(buf[2:end - 1]) == buf[end - 1]:
            out.append((buf[3], bytes(buf[4:end - 1])))
            del buf[:end]
        else:
            del buf[:2]

def status(d):
    s16 = lambda i: int.from_bytes(d[i:i + 2], 'big', signed=True)
    return {'temperature': s16(2) / 10, 'humidity': int.from_bytes(d[4:6], 'big') / 100,
            'pressure': s16(6) / 10, 'time': '%02d:%02d:%02d' % tuple(d[8:11]),
            'date': '%02d.%02d.20%02d' % tuple(d[11:14]), 'flags': d[1], 'seq': d[16], 'bright': d[17], 'accepted': d[18] if len(d) > 18 else None}

class Esp:
    def __init__(self, latency_ms=0.5):
        self.buf, self.got, self.queue, self.latency = bytearray(), [], [], latency_ms
        self.keepalive, self.silent = frame(PING), False

    def from_clock(self, byte, cpu):
        self.buf.append(byte)
        for kind, data in parse(self.buf):
            if kind != STATUS:
                continue
            self.got.append((cpu.count, status(data)))
            if self.silent:
                continue
            reply = b''.join(self.queue) or self.keepalive
            self.queue = []
            per_ms = 8 * cpu.byte_time * 2304 // 3200   # instructions per millisecond
            start = cpu.count + int(self.latency * per_ms)
            cpu.wire = [(start + (i + 1) * cpu.byte_time, b) for i, b in enumerate(reply)]
