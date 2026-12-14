"""STC15W (BSL 7.2) in-system programming, ported from stcgal 1.10 (MIT licence,
(c) Grigori Goronzy), class Stc15Protocol. Only what this clock needs: internal
RC clock, options kept exactly as the chip reports them, EEPROM not erased.

`port` must offer: write(bytes), read(n) -> bytes (short on timeout), any(),
set_baud(baud, timeout_seconds), drain(). `sleep(seconds)` is passed in too.
Works on MicroPython and CPython."""
import struct

HANDSHAKE_BAUD = 2400
TRANSFER_BAUD = 19200
BLOCK = 64
CODE_SIZE = 24576
MAGIC = 0xF517                      # STC15W1K24S


class FrameError(Exception):
    pass


class ProtocolError(Exception):
    pass


def parse_hex(text):
    """Intel HEX (a string or an open file) -> bytes (gaps 0xFF). Raises
    ValueError on anything suspicious."""
    mem = bytearray(b'\xff' * CODE_SIZE)
    top, ended = 0, False
    for line in (text.split('\n') if isinstance(text, str) else text):
        line = line.strip()
        if not line:
            continue
        if line[0] != ':' or ended:
            raise ValueError('not an Intel HEX file')
        d = bytes(int(line[i:i + 2], 16) for i in range(1, len(line), 2))
        if len(d) != d[0] + 5 or sum(d) & 255:
            raise ValueError('bad HEX record')
        if d[3] == 1:
            ended = True
        elif d[3] == 0:
            a = d[1] << 8 | d[2]
            if a + d[0] > CODE_SIZE:
                raise ValueError('image larger than the chip (24 KB)')
            mem[a:a + d[0]] = d[4:4 + d[0]]
            top = max(top, a + d[0])
        else:
            raise ValueError('unsupported HEX record')
    if not ended or top < 2048 or mem[0] != 0x02:
        raise ValueError('file is incomplete or not a firmware for this clock')
    return memoryview(mem)[:top]          # no second copy: RAM is scarce


class Flasher:
    def __init__(self, port, sleep, trim_khz=18432):
        self.port, self.sleep = port, sleep
        self.trim_frequency = trim_khz * 1000
        self.uid = None

    # ---- framing ------------------------------------------------------------
    def _read(self, n):
        data = b''
        while len(data) < n:
            chunk = self.port.read(n - len(data))
            if not chunk:
                raise FrameError('timeout')
            data += chunk
        return data

    def read_packet(self):
        packet = self._read(1)
        if packet[0] == 0x68:       # some BSLs omit the start of the status packet
            packet = b'\x46\xb9\x68'
        else:
            if packet[0] != 0x46 or self._read(1)[0] != 0xB9:
                raise FrameError('incorrect frame start')
            if self._read(1)[0] != 0x68:
                raise FrameError('incorrect packet direction')
            packet = b'\x46\xb9\x68'
        packet += self._read(2)
        length = struct.unpack('>H', packet[3:5])[0]
        if not 3 < length < 200:
            raise FrameError('bad length')
        packet += self._read(length - 3)
        if packet[-1] != 0x16:
            raise FrameError('incorrect frame end')
        if struct.unpack('>H', packet[-3:-1])[0] != sum(packet[2:-3]) & 0xFFFF:
            raise FrameError('checksum mismatch')
        return packet[5:-3]

    def write_packet(self, data):
        packet = b'\x46\xb9\x6a' + struct.pack('>H', len(data) + 6) + data
        packet += struct.pack('>H', sum(packet[2:]) & 0xFFFF) + b'\x16'
        self.port.write(packet)

    def _expect(self, what, *head):
        response = self.read_packet()
        if len(response) < len(head) or tuple(response[:len(head)]) != head:
            raise ProtocolError('unexpected answer to ' + what)
        return response

    def pulse(self, character=b'\x7f', tries=None):
        n = 0
        while True:
            self.port.write(character)
            self.sleep(0.030)
            if self.port.any():
                return
            n += 1
            if tries is not None and n >= tries:
                raise FrameError('no answer')

    # ---- connect ------------------------------------------------------------
    def connect(self, seconds=3):
        """Send sync pulses until the bootloader answers with its status."""
        self.port.set_baud(HANDSHAKE_BAUD, 0.5)
        self.port.drain()
        for _ in range(int(seconds / 0.04) + 1):
            try:
                self.pulse(tries=1)
                status = self.read_packet()
                if status[0] == 0x80:
                    self.write_packet(b'\x80')
                    self.pulse(tries=30)
                    status = self.read_packet()
                if status[0] != 0x50 or len(status) < 38:
                    continue
                self._decode(status)
                return
            except FrameError:
                pass
        raise ProtocolError('the bootloader did not answer')

    def _decode(self, s):
        if struct.unpack('>H', s[20:22])[0] != MAGIC:
            raise ProtocolError('not an STC15W1K24S')
        if not s[7] & 0x01:
            raise ProtocolError('chip set to external clock')
        self.clock_hz = struct.unpack('>I', s[8:12])[0]
        self.bsl = s[17]
        self.msr = bytes(s[5:8]) + bytes(s[12:13]) + bytes(s[37:38])
        self.port.set_baud(HANDSHAKE_BAUD, 15)

    # ---- frequency trim and baud switch ---------------------------------------
    @staticmethod
    def _choose_range(packet, response, target):
        counts, challenges, n = response[2:], packet[2:], response[1]
        if len(counts) < 2 * n:
            raise ProtocolError('calibration data missing')
        for i in range(n - 1):
            a, b = struct.unpack('>HH', counts[2 * i:2 * i + 4])
            ta, tb, rng = challenges[2 * i], challenges[2 * i + 2], challenges[2 * i + 3]
            if a <= target <= b or b <= target <= a:
                m = (tb - ta) / (b - a)
                trim = round(m * target + (ta - m * a))
                if trim > 65536 or trim < 0:
                    raise ProtocolError('frequency trimming failed')
                return trim, rng
        return None

    @staticmethod
    def _choose_trim(packet, response, target):
        counts, challenges, n = response[2:], packet[2:], response[1]
        if len(counts) < 2 * n:
            raise ProtocolError('calibration data missing')
        best, best_diff = None, 1 << 30
        for i in range(n):
            count = struct.unpack('>H', counts[2 * i:2 * i + 2])[0]
            if abs(count - target) < best_diff:
                best_diff = abs(count - target)
                best = (challenges[2 * i], challenges[2 * i + 1]), count
        if not best:
            raise ProtocolError('frequency trimming failed')
        return best

    def _round(self, packet):
        self.write_packet(packet)
        self.pulse(b'\xfe', tries=34)
        response = self.read_packet()
        if len(response) < 2 or response[0] != 0x00:
            raise ProtocolError('unexpected answer while trimming')
        return response

    def calibrate(self):
        user_speed = self.trim_frequency if self.trim_frequency > 0 else self.clock_hz
        program_speed = 22118400
        half = HANDSHAKE_BAUD / 2
        user_target = round(user_speed / half)
        prog_target = round(program_speed / half)

        packet = bytes((0x00, 12,
                        0x00, 0xc0, 0x80, 0xc0, 0xff, 0xc0,
                        0x00, 0x80, 0x80, 0x80, 0xff, 0x80,
                        0x00, 0x40, 0x80, 0x40, 0xff, 0x40,
                        0x00, 0x00, 0x80, 0x00, 0xc0, 0x00))
        response = self._round(packet)
        user = self._choose_range(packet, response, user_target)
        prog = self._choose_range(packet, response, prog_target)
        if user is None or prog is None:
            raise ProtocolError('frequency trimming unsuccessful')

        values = [0x00, 12]
        for i in range(user[0] - 3, user[0] + 3):
            values += [i & 0xff, user[1]]
        for i in range(prog[0] - 3, prog[0] + 3):
            values += [i & 0xff, prog[1]]
        packet = bytes(values)
        response = self._round(packet)
        user, count = self._choose_trim(packet, response, user_target)
        prog, _ = self._choose_trim(packet, response, prog_target)
        self.trim_value = user
        self.trim_frequency = round(count * half)

        wait = 0x81                   # IAP wait states at 22.1184 MHz
        packet = b'\x01' + bytes(prog) + struct.pack('>H', int(65536 - program_speed / (TRANSFER_BAUD * 4)))
        packet += bytes((user[1], user[0], wait))
        self.write_packet(packet)
        self._expect('baud switch', 0x01)
        self.sleep(0.1)
        self.port.set_baud(TRANSFER_BAUD, 15)

    # ---- erase, write, options ------------------------------------------------
    def _key(self, with_zero=False):
        if self.bsl < 0x72:
            return b''
        return b'\x00\x5a\xa5' if with_zero else b'\x5a\xa5'

    def handshake(self):
        self.calibrate()
        self.write_packet(b'\x05' + (b'\x00\x00\x5a\xa5' if self.bsl >= 0x72 else b''))
        self._expect('prepare', 0x05)

    def erase(self):
        self.write_packet(b'\x03\x00' + self._key(True))
        response = self._expect('erase', 0x03)
        if len(response) >= 8:
            self.uid = response[1:8]
        if not self.uid:
            raise ProtocolError('chip id missing')

    def program(self, data):
        """Generator: yields percent done."""
        total = (len(data) + 511) // 512 * 512
        for i in range(0, total, BLOCK):
            block = bytes(data[i:i + BLOCK])
            block += b'\xff' * (BLOCK - len(block))
            packet = (b'\x22' if i == 0 else b'\x02') + struct.pack('>H', i) + self._key() + block
            while len(packet) < BLOCK + 3:
                packet += b'\x00'
            self.write_packet(packet)
            self._expect('write', 0x02, 0x54)
            yield (i + BLOCK) * 100 // total
        if self.bsl >= 0x72:
            self.write_packet(b'\x07\x00\x00\x5a\xa5')
            self._expect('finish', 0x07, 0x54)

    def options(self):
        msr, f = self.msr, self.trim_frequency
        packet = b'\xff' * 23
        packet += bytes(((f >> 24) & 255, 255, (f >> 16) & 255, 255, (f >> 8) & 255, 255, f & 255, 255))
        packet += bytes((msr[3],)) + b'\xff' * 23
        packet += bytes((msr[4],)) if len(msr) > 4 else b'\xff'
        packet += b'\xff' * 3 + bytes((self.trim_value[0], self.trim_value[1] + 0x3f)) + msr[0:3]
        self.write_packet(b'\x04\x00\x00' + self._key() + packet)
        self._expect('options', 0x04, 0x54)

    def disconnect(self):
        self.write_packet(b'\x82')

    def flash(self, image, wait_seconds=3):
        """Generator of (stage, percent). Nothing is erased before 'erase'."""
        yield 'connect', 0
        self.connect(wait_seconds)
        yield 'trim', 0
        self.handshake()
        yield 'erase', 0
        self.erase()
        for percent in self.program(image):
            yield 'write', percent
        yield 'options', 100
        self.options()
        self.disconnect()
        yield 'done', 100
