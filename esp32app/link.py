"""ESP32 end of the clock link (see src/comm.h): answers every status frame
within a few milliseconds and repeats commands until the clock counts them."""

PING, STATUS, TEXT, TIME, BRIGHT, INTERVAL, ISP = 0x80, 0x01, 0x81, 0x82, 0x83, 0x84, 0x85

TABLE = bytearray(256)
for _i in range(256):
    _c = _i
    for _ in range(8):
        _c = (_c << 1 ^ 0x07 if _c & 0x80 else _c << 1) & 255
    TABLE[_i] = _c


def crc8(data):
    c = 0
    for b in data:
        c = TABLE[c ^ b]
    return c


def frame(kind, data=b''):
    body = bytes((len(data), kind)) + bytes(data)
    return b'\xa5\x5a' + body + bytes((crc8(body),))


SPECIAL = {'Є': 0xAA, 'є': 0xBA, 'І': 0xB2, 'і': 0xB3, 'Ї': 0xAF, 'ї': 0xBF,
           'Ґ': 0xA5, 'ґ': 0xB4, '’': 0x27, 'ʼ': 0x27, '‘': 0x27, '—': 0x2D,
           '–': 0x2D, '«': 0x22, '»': 0x22}


def cp1251(text):
    out = bytearray()
    for ch in text:
        u = ord(ch)
        if 0x20 <= u < 0x7F:
            out.append(u)
        elif 0x410 <= u <= 0x44F:
            out.append(u - 0x350)
        else:
            out.append(SPECIAL.get(ch, 0x3F))
    return bytes(out[:40])


def decode(d):
    def s16(i):
        v = d[i] << 8 | d[i + 1]
        return v - 65536 if v & 0x8000 else v
    humidity = d[4] << 8 | d[5]
    return {
        'version': d[0], 'flags': d[1],
        'temperature': s16(2) / 10,
        'humidity': None if humidity == 0xFFFF else humidity / 100,
        'pressure': None if s16(6) == -32768 else s16(6) / 10,
        'hour': d[8], 'minute': d[9], 'second': d[10],
        'day': d[11], 'month': d[12], 'year': 2000 + d[13],
        'mode': d[15], 'bright': d[17],
        'accepted': d[18] if len(d) > 18 else None,
        'text_active': bool(d[1] & 8),
    }


class Link:
    def __init__(self, uart):
        self.uart = uart
        self.buf = b''
        self.status = None
        self.count = 0              # status frames received
        self.queue = []             # [type, data, tries]
        self.inflight = None        # clock's counter when the head was sent
        self.interval = 1
        self.isp_wanted = False
        self.isp_sent = False
        self.lost = 0               # commands given up on

    def command(self, kind, data):
        for item in self.queue:
            if item[0] == kind:     # a newer value replaces the older one
                item[1], item[2] = bytes(data), 0
                self.inflight = None
                return
        self.queue.append([kind, bytes(data), 0])

    def text(self, kind, message):
        self.command(TEXT, bytes((kind,)) + cp1251(message))

    def request_isp(self):
        self.isp_wanted, self.isp_sent = True, False

    def poll(self):
        """Call often. Returns True when a status frame has just arrived."""
        n = self.uart.any()
        if not n:
            return False
        got = self.uart.read(n)
        if not got:
            return False
        self.buf += got
        while True:
            i = self.buf.find(b'\xa5\x5a')
            if i < 0:
                self.buf = self.buf[-1:]
                return False
            if len(self.buf) < i + 4:
                self.buf = self.buf[i:]
                return False
            length = self.buf[i + 2]
            if self.buf[i + 3] != STATUS or length not in (18, 19):
                self.buf = self.buf[i + 2:]         # display noise
                continue
            end = i + length + 5
            if len(self.buf) < end:
                self.buf = self.buf[i:]
                return False
            if crc8(self.buf[i + 2:end - 1]) != self.buf[end - 1]:
                self.buf = self.buf[i + 2:]
                continue
            data = self.buf[i + 4:end - 1]
            self.buf = b''
            self._reply(data[18] if length == 19 else None)
            self.status = decode(data)
            self.count += 1
            return True

    def _reply(self, accepted):
        """Answer at once: the clock listens only for a few milliseconds."""
        if self.queue and self.inflight is not None and accepted != self.inflight:
            self.queue.pop(0)                       # the clock counted it
            self.inflight = None
        if self.isp_wanted:
            self.uart.write(frame(ISP, b'ISP!'))
            self.isp_wanted, self.isp_sent = False, True
            return
        if not self.queue:
            self.uart.write(frame(INTERVAL, bytes((self.interval,))))
            return
        item = self.queue[0]
        self.uart.write(frame(item[0], item[1]))
        item[2] += 1
        if accepted is None:                        # old firmware: no counter
            self.queue.pop(0)
        else:
            self.inflight = accepted
            if item[2] > 8:
                self.queue.pop(0)
                self.inflight = None
                self.lost += 1
