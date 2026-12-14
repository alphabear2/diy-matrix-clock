"""Minimal 8051 (STC15 subset) emulator with the clock's peripherals:
DS3231 and BME280 on bit-banged I2C, three buttons, EEPROM (IAP) and the
22x7 LED matrix. Used to compare what two firmware images put on screen.
Timing is approximate: timer 0 fires every TICK instructions."""

ACC, B, PSW, SP, DPL, DPH = 0xE0, 0xF0, 0xD0, 0x81, 0x82, 0x83
P0, P1, P2, P3, P4 = 0x80, 0x90, 0xA0, 0xB0, 0xC0
TICK = 400
SCON, SBUF, P3M0 = 0x98, 0x99, 0xB2


def load_hex(path):
    code = bytearray(0x10000)
    for line in open(path):
        line = line.strip()
        if line.startswith(':'):
            d = bytes.fromhex(line[1:])
            if d[3] == 0:
                a = d[1] << 8 | d[2]
                code[a:a + d[0]] = d[4:4 + d[0]]
    return code


def bcd(v):
    return (v // 10) << 4 | v % 10


class I2C:
    def __init__(self, devices):
        self.dev = devices
        self.scl = self.sda = 1
        self.drive = 1            # what the slave puts on SDA
        self.reset()

    def reset(self):
        self.state, self.bits, self.n, self.cur, self.drive = 'idle', 0, 0, None, 1

    def update(self, scl, msda):
        sda = msda & self.drive
        if self.scl and scl and self.sda and not msda:      # start
            self.reset()
            self.state = 'addr'
        elif self.scl and scl and not self.sda and sda:     # stop
            self.reset()
        elif not self.scl and scl:                          # rising: sample
            if self.state in ('addr', 'write') and self.n < 8:
                self.bits = self.bits << 1 | sda
            elif self.state == 'read' and self.n == 8:
                self.master_ack = not sda
            self.n += 1
        elif self.scl and not scl:                          # falling: drive
            self.fall()
        self.scl, self.sda = scl, msda & self.drive

    def fall(self):
        if self.state in ('addr', 'write'):
            if self.n == 8:
                if self.state == 'addr':
                    self.cur = self.dev.get(self.bits >> 1)
                    self.rw = self.bits & 1
                    self.first = True
                elif self.first:
                    self.cur.ptr, self.first = self.bits, False
                else:
                    self.cur.regs[self.cur.ptr & 255] = self.bits
                    self.cur.ptr += 1
                self.drive = 0 if self.cur else 1
            elif self.n >= 9:
                self.drive, self.bits, self.n = 1, 0, 0
                if not self.cur:
                    self.state = 'idle'
                elif self.state == 'addr':
                    if self.rw:
                        self.state = 'read'
                        self.load()
                    else:
                        self.state = 'write'
        elif self.state == 'read':
            if self.n < 8:
                self.drive = self.out >> (7 - self.n) & 1
            elif self.n == 8:
                self.drive = 1
            else:
                self.n = 0
                if self.master_ack:
                    self.load()
                else:
                    self.state, self.drive = 'idle', 1

    def load(self):
        self.out = self.cur.regs[self.cur.ptr & 255]
        self.cur.ptr += 1
        self.n = 0
        self.drive = self.out >> 7 & 1


class Device:
    def __init__(self):
        self.regs, self.ptr = bytearray(256), 0


def ds3231(year, month, date, wday, hour=12, minute=30, sec=5, temp=23):
    d = Device()
    d.regs[0:7] = bytes(map(bcd, (sec, minute, hour, wday, date, month, year)))
    d.regs[0x11] = temp & 255
    return d


def bme280(raw_t=519888, raw_p=415148, raw_h=30000, t3=50):
    """Datasheet example calibration; t3 is positive on typical BME280 parts."""
    d = Device()
    r = d.regs
    r[0xD0] = 0x60

    def le(a, v):
        r[a], r[a + 1] = v & 255, v >> 8 & 255
    for i, v in enumerate((27504, 26435, t3, 36477, -10685, 3024, 2855, 140,
                           -7, 15500, -14600, 6000)):
        le(0x88 + 2 * i, v)
    r[0xA1] = 75
    le(0xE1, 362)
    r[0xE3], r[0xE4], r[0xE5], r[0xE6], r[0xE7] = 0, 0x13, 0x29, 0x03, 30
    for a, v in ((0xF7, raw_p), (0xFA, raw_t)):
        r[a], r[a + 1], r[a + 2] = v >> 12 & 255, v >> 4 & 255, (v & 15) << 4
    r[0xFD], r[0xFE] = raw_h >> 8, raw_h & 255
    return d


class CPU:
    def __init__(self, hexfile, devices, eeprom=None):
        self.code = load_hex(hexfile)
        self.iram = bytearray(256)
        self.sfr = bytearray(256)
        self.xram = bytearray(0x10000)
        self.sfr[SP] = 7
        for p in (P0, P1, P2, P3, P4):
            self.sfr[p] = 0xFF
        self.pc = 0
        self.i2c = I2C(devices)
        self.eeprom = eeprom if eeprom is not None else bytearray([0xFF]) * 0x1400
        self.buttons = 0          # bit0 SET, bit1 +, bit2 -
        self.tilt = False
        self.reset_to_isp = False
        self.esp = None           # something on the programming header
        self.rxbyte, self.tx = 0, None
        self.wire = []            # bytes on their way to the clock: (when, byte)
        self.errors = {'sent with a column lit': 0, 'TxD latch low': 0, 'rx while P3.0 drives a row': 0,
                       'rx while receiver off': 0, 'rx overrun': 0}
        self.in_isr = False
        self.count = 0
        self.next_tick = TICK
        self.frame = [0] * 22
        self.last_col = -1
        self.frames = []

    # ---- pins -------------------------------------------------------------
    def pin(self, a):
        v = self.sfr[a]
        if a == P4:
            ext = 0xFF if self.tilt else 0x7F      # P4.7: tilt switch
            if self.buttons & 1:
                ext &= ~0x40
            if self.buttons & 2:
                ext &= ~0x20
            if self.buttons & 4:
                ext &= ~0x10
            if not self.i2c.drive:
                ext &= ~0x04
            v &= ext
        return v

    def column(self):
        low = []
        for base, port, n in ((0, P1, 8), (8, P2, 8), (16, P0, 6)):
            v = ~self.sfr[port] & ((1 << n) - 1)
            while v:
                b = v & -v
                low.append(base + b.bit_length() - 1)
                v ^= b
        return low[0] if len(low) == 1 else None

    @property
    def byte_time(self):          # one 8N1 byte at 57600 baud = 3200 clocks
        return 3200 * TICK // 2304

    def serial_step(self):
        if self.tx and self.count >= self.tx[0]:
            byte, self.tx = self.tx[1], None
            self.sfr[SCON] |= 2                   # TI
            self.esp.from_clock(byte, self)
        elif self.tx and not self.sfr[P3] & 2:
            self.errors['TxD latch low'] += 1
        if self.wire and self.count >= self.wire[0][0]:
            byte = self.wire.pop(0)[1]
            if not self.sfr[SCON] & 0x10:
                self.errors['rx while receiver off'] += 1
            elif self.sfr[P3M0] & 1:
                self.errors['rx while P3.0 drives a row'] += 1
            else:
                if self.sfr[SCON] & 1:
                    self.errors['rx overrun'] += 1
                self.rxbyte = byte
                self.sfr[SCON] |= 1               # RI
        if (not self.in_isr and self.sfr[0xA8] & 0x90 == 0x90 and self.sfr[SCON] & 3):
            self.push(self.pc & 255)
            self.push(self.pc >> 8)
            self.pc, self.in_isr = 0x23, True

    def write_sfr(self, a, v):
        if a == SBUF:
            if self.column() is not None and self.sfr[P3] & 0x7F:
                self.errors['sent with a column lit'] += 1
            self.tx = (self.count + self.byte_time, v)
            return
        self.sfr[a] = v
        if a == P4:
            self.i2c.update(v >> 1 & 1, v >> 2 & 1)
        elif a == P3:
            c = self.column()
            if c is not None:
                if c != self.last_col:
                    if abs(c - self.last_col) > 1:     # wrapped: frame done
                        self.frames.append(tuple(self.frame))
                    self.last_col = c
                    self.frame[c] = 0
                self.frame[c] |= v & 0x7F          # blanking writes 0
        elif a == 0xC7 and v & 0x60 == 0x60:   # software reset into ISP
            self.reset_to_isp = True
        elif a == 0xC6 and v == 0xA5:        # IAP trigger
            addr = self.sfr[0xC3] << 8 | self.sfr[0xC4]
            cmd = self.sfr[0xC5]
            if cmd == 1:
                self.sfr[0xC2] = self.eeprom[addr]
            elif cmd == 2:
                self.eeprom[addr] &= self.sfr[0xC2]
            elif cmd == 3:
                s = addr & ~511
                self.eeprom[s:s + 512] = b'\xff' * 512

    # ---- memory -----------------------------------------------------------
    def rd(self, a):                 # direct read (pins)
        if a < 128:
            return self.iram[a]
        if a == SBUF:
            return self.rxbyte
        if a == PSW:
            return self.sfr[PSW] & 0xFE | bin(self.sfr[ACC]).count('1') & 1
        return self.pin(a) if a == P4 else self.sfr[a]

    def rl(self, a):                 # direct read (latch, read-modify-write)
        if a == PSW:
            return self.rd(a)
        return self.iram[a] if a < 128 else self.sfr[a]

    def wr(self, a, v):
        v &= 255
        if a < 128:
            self.iram[a] = v
        else:
            self.write_sfr(a, v)

    @staticmethod
    def bitaddr(b):
        return (0x20 + (b >> 3), b & 7) if b < 128 else (b & 0xF8, b & 7)

    def rbit(self, b):
        a, n = self.bitaddr(b)
        return self.rd(a) >> n & 1

    def wbit(self, b, v):
        a, n = self.bitaddr(b)
        x = self.rl(a)
        self.wr(a, x | 1 << n if v else x & ~(1 << n))

    def push(self, v):
        self.sfr[SP] = (self.sfr[SP] + 1) & 255
        self.iram[self.sfr[SP]] = v

    def pop(self):
        v = self.iram[self.sfr[SP]]
        self.sfr[SP] = (self.sfr[SP] - 1) & 255
        return v

    @property
    def cy(self):
        return self.sfr[PSW] >> 7

    def setf(self, cy=None, ac=None, ov=None):
        p = self.sfr[PSW]
        for val, m in ((cy, 0x80), (ac, 0x40), (ov, 0x04)):
            if val is not None:
                p = p | m if val else p & ~m
        self.sfr[PSW] = p & 255

    def add(self, v, c):
        a = self.sfr[ACC]
        r = a + v + c
        s = ((a ^ 128) - 128) + ((v ^ 128) - 128) + c
        self.setf(r > 255, (a & 15) + (v & 15) + c > 15, not -128 <= s <= 127)
        self.sfr[ACC] = r & 255

    def sub(self, v):
        a, c = self.sfr[ACC], self.cy
        r = a - v - c
        s = ((a ^ 128) - 128) - ((v ^ 128) - 128) - c
        self.setf(r < 0, (a & 15) - (v & 15) - c < 0, not -128 <= s <= 127)
        self.sfr[ACC] = r & 255

    def fetch(self):
        v = self.code[self.pc]
        self.pc = (self.pc + 1) & 0xFFFF
        return v

    def rel(self, take):
        o = self.fetch()
        if take:
            self.pc = (self.pc + ((o ^ 128) - 128)) & 0xFFFF

    # ---- execution --------------------------------------------------------
    def run(self, frames):
        goal = len(self.frames) + frames
        limit = self.count + frames * 400000 + 40000000
        while len(self.frames) < goal:
            if self.reset_to_isp:          # the factory bootloader takes over
                return
            if self.count >= self.next_tick:
                self.next_tick = self.count + TICK
                if (not self.in_isr and self.sfr[0xA8] & 0x82 == 0x82
                        and self.sfr[0x88] & 0x10):
                    self.push(self.pc & 255)
                    self.push(self.pc >> 8)
                    self.pc, self.in_isr = 0x0B, True
            if self.esp:
                self.serial_step()
            self.step()
            self.count += 1
            if self.count > limit:
                raise RuntimeError('no frames, pc=%04x' % self.pc)

    def step(self):
        op = self.fetch()
        hi, lo = op >> 4, op & 15
        s = self.sfr
        if lo >= 4 and op not in (0x85, 0xA5):
            if self.operand_group(op, hi, lo):
                return
        if op == 0x85:                               # MOV direct, direct
            src = self.fetch()
            self.wr(self.fetch(), self.rd(src))
        elif lo == 1:                                # AJMP / ACALL
            low = self.fetch()
            target = (self.pc & 0xF800) | (op >> 5) << 8 | low
            if op & 0x10:
                self.push(self.pc & 255)
                self.push(self.pc >> 8)
            self.pc = target
        elif op == 0x00:
            pass
        elif op in (0x02, 0x12):
            t = self.fetch() << 8
            t |= self.fetch()
            if op == 0x12:
                self.push(self.pc & 255)
                self.push(self.pc >> 8)
            self.pc = t
        elif op in (0x22, 0x32):
            h = self.pop()
            self.pc = h << 8 | self.pop()
            if op == 0x32:
                self.in_isr = False
        elif op == 0x03:
            s[ACC] = (s[ACC] >> 1 | s[ACC] << 7) & 255
        elif op == 0x13:
            c = s[ACC] & 1
            s[ACC] = s[ACC] >> 1 | self.cy << 7
            self.setf(cy=c)
        elif op == 0x23:
            s[ACC] = (s[ACC] << 1 | s[ACC] >> 7) & 255
        elif op == 0x33:
            c = s[ACC] >> 7
            s[ACC] = (s[ACC] << 1 | self.cy) & 255
            self.setf(cy=c)
        elif op == 0x10:
            b = self.fetch()
            a, n = self.bitaddr(b)
            t = self.rl(a) >> n & 1
            if t:
                self.wbit(b, 0)
            self.rel(t)
        elif op in (0x20, 0x30):
            t = self.rbit(self.fetch())
            self.rel(t if op == 0x20 else not t)
        elif op == 0x40:
            self.rel(self.cy)
        elif op == 0x50:
            self.rel(not self.cy)
        elif op == 0x60:
            self.rel(s[ACC] == 0)
        elif op == 0x70:
            self.rel(s[ACC] != 0)
        elif op == 0x80:
            self.rel(True)
        elif op in (0x42, 0x52, 0x62, 0x43, 0x53, 0x63):
            a = self.fetch()
            v = s[ACC] if lo == 2 else self.fetch()
            x = self.rl(a)
            self.wr(a, x | v if hi == 4 else x & v if hi == 5 else x ^ v)
        elif op == 0x72:
            self.setf(cy=self.cy | self.rbit(self.fetch()))
        elif op == 0x82:
            self.setf(cy=self.cy & self.rbit(self.fetch()))
        elif op == 0xA0:
            self.setf(cy=self.cy | (self.rbit(self.fetch()) ^ 1))
        elif op == 0xB0:
            self.setf(cy=self.cy & (self.rbit(self.fetch()) ^ 1))
        elif op == 0x73:
            self.pc = (s[ACC] + (s[DPH] << 8 | s[DPL])) & 0xFFFF
        elif op == 0x83:
            s[ACC] = self.code[(s[ACC] + self.pc) & 0xFFFF]
        elif op == 0x93:
            s[ACC] = self.code[(s[ACC] + (s[DPH] << 8 | s[DPL])) & 0xFFFF]
        elif op == 0x90:
            s[DPH] = self.fetch()
            s[DPL] = self.fetch()
        elif op == 0x92:
            self.wbit(self.fetch(), self.cy)
        elif op == 0xA2:
            self.setf(cy=self.rbit(self.fetch()))
        elif op == 0xA3:
            d = ((s[DPH] << 8 | s[DPL]) + 1) & 0xFFFF
            s[DPH], s[DPL] = d >> 8, d & 255
        elif op in (0xB2, 0xC2, 0xD2):
            b = self.fetch()
            a, n = self.bitaddr(b)
            self.wbit(b, (self.rl(a) >> n & 1) ^ 1 if op == 0xB2 else op == 0xD2)
        elif op == 0xB3:
            self.setf(cy=self.cy ^ 1)
        elif op == 0xC3:
            self.setf(cy=0)
        elif op == 0xD3:
            self.setf(cy=1)
        elif op == 0xC0:
            self.push(self.rd(self.fetch()))
        elif op == 0xD0:
            a = self.fetch()
            self.wr(a, self.pop())
        elif op == 0xE0:
            s[ACC] = self.xram[s[DPH] << 8 | s[DPL]]
        elif op == 0xF0:
            self.xram[s[DPH] << 8 | s[DPL]] = s[ACC]
        elif op in (0xE2, 0xE3):
            s[ACC] = self.xram[self.iram[(s[PSW] & 0x18) + (op & 1)]]
        elif op in (0xF2, 0xF3):
            self.xram[self.iram[(s[PSW] & 0x18) + (op & 1)]] = s[ACC]
        else:
            raise RuntimeError('opcode %02x at %04x' % (op, self.pc - 1))

    def operand_group(self, op, hi, lo):
        """Instructions whose low nibble selects #imm / direct / @Ri / Rn."""
        s = self.sfr
        bank = s[PSW] & 0x18
        # special cases first
        if op == 0x84:
            d = s[B]
            if d:
                s[ACC], s[B] = divmod(s[ACC], d)
            self.setf(cy=0, ov=d == 0)
            return True
        if op == 0xA4:
            r = s[ACC] * s[B]
            s[ACC], s[B] = r & 255, r >> 8
            self.setf(cy=0, ov=r > 255)
            return True
        if op == 0xA5:
            return False
        if op == 0xC4:
            s[ACC] = (s[ACC] << 4 | s[ACC] >> 4) & 255
            return True
        if op == 0xD4:
            a, c = s[ACC], self.cy
            if (a & 15) > 9 or s[PSW] & 0x40:
                a += 6
            c |= a > 255
            if (a >> 4 & 15) > 9 or c:
                a += 0x60
            c |= a > 255
            s[ACC] = a & 255
            self.setf(cy=c)
            return True
        if op == 0xE4:
            s[ACC] = 0
            return True
        if op == 0xF4:
            s[ACC] ^= 255
            return True
        if op == 0x04:
            s[ACC] = (s[ACC] + 1) & 255
            return True
        if op == 0x14:
            s[ACC] = (s[ACC] - 1) & 255
            return True

        # locate the operand
        kind, loc = None, None
        if lo == 4:
            kind = 'imm'
        elif lo == 5:
            kind = 'dir'
        elif lo in (6, 7):
            kind, loc = 'ind', self.iram[bank + (lo & 1)]
        else:
            kind, loc = 'ind', bank + (lo & 7)

        def get(latch=False):
            if kind == 'ind':
                return self.iram[loc]
            return self.rl(loc) if latch else self.rd(loc)

        def put(v):
            if kind == 'ind':
                self.iram[loc] = v & 255
            else:
                self.wr(loc, v)

        if hi == 0x8:                                # MOV direct, @Ri/Rn
            v = self.iram[loc]
            self.wr(self.fetch(), v)
            return True
        if hi == 0xA:                                # MOV @Ri/Rn, direct
            self.iram[loc] = self.rd(self.fetch())
            return True
        if kind == 'dir':
            loc = self.fetch()
        if hi in (0x0, 0x1):
            put(get(True) + (1 if hi == 0 else -1))
        elif hi in (0x2, 0x3, 0x4, 0x5, 0x6, 0x9, 0xE):
            v = self.fetch() if kind == 'imm' else get()
            if hi == 2:
                self.add(v, 0)
            elif hi == 3:
                self.add(v, self.cy)
            elif hi == 4:
                s[ACC] |= v
            elif hi == 5:
                s[ACC] &= v
            elif hi == 6:
                s[ACC] ^= v
            elif hi == 9:
                self.sub(v)
            else:
                s[ACC] = v
        elif hi == 0x7:
            if kind == 'imm':
                s[ACC] = self.fetch()
            else:
                put(self.fetch())
        elif hi == 0xB:                              # CJNE
            if kind == 'imm':
                a, v = s[ACC], self.fetch()
            elif kind == 'dir':
                a, v = s[ACC], get()
            else:
                a, v = get(), self.fetch()
            self.setf(cy=a < v)
            self.rel(a != v)
        elif hi == 0xC:
            v = get()
            put(s[ACC])
            s[ACC] = v
        elif hi == 0xD:
            if op in (0xD6, 0xD7):                   # XCHD
                v, a = get(), s[ACC]
                put((v & 0xF0) | (a & 15))
                s[ACC] = (a & 0xF0) | (v & 15)
            else:                                    # DJNZ
                v = (get(True) - 1) & 255
                put(v)
                self.rel(v != 0)
        elif hi == 0xF:
            put(s[ACC])
        else:
            return False
        return True
