/* 8051 (STC15 subset) emulator with the clock's peripherals - JavaScript twin of
   test/emu.py. Runs both in the browser and under node (for the tests). */
(function (root) {
'use strict';
const ACC = 0xE0, B = 0xF0, PSW = 0xD0, SP = 0x81, DPL = 0x82, DPH = 0x83;
const P0 = 0x80, P1 = 0x90, P2 = 0xA0, P3 = 0xB0, P4 = 0xC0;
const TICK = 300;                       // instructions per 125 us timer tick

function loadHex(text) {
  const code = new Uint8Array(0x10000);
  for (let line of text.split('\n')) {
    line = line.trim();
    if (line[0] !== ':') continue;
    const d = [];
    for (let i = 1; i < line.length; i += 2) d.push(parseInt(line.substr(i, 2), 16));
    if (d[3] === 0) for (let i = 0; i < d[0]; i++) code[((d[1] << 8) | d[2]) + i] = d[4 + i];
  }
  return code;
}

const bcd = v => ((v / 10 | 0) << 4) | (v % 10);
const unbcd = v => (v >> 4) * 10 + (v & 15);
const device = () => ({ regs: new Uint8Array(256), ptr: 0 });

function ds3231(year, month, date, wday, hour = 12, minute = 30, sec = 5, temp = 23) {
  const d = device();
  [sec, minute, hour, wday, date, month, year].forEach((v, i) => d.regs[i] = bcd(v));
  d.regs[0x11] = temp & 255;
  return d;
}

function setRaw(d, rawT, rawP, rawH) {
  for (const [a, v] of [[0xF7, rawP], [0xFA, rawT]]) {
    d.regs[a] = (v >> 12) & 255; d.regs[a + 1] = (v >> 4) & 255; d.regs[a + 2] = (v & 15) << 4;
  }
  d.regs[0xFD] = rawH >> 8; d.regs[0xFE] = rawH & 255;
}

function bme280(rawT = 519888, rawP = 415148, rawH = 30000, t3 = 50) {
  const d = device(), r = d.regs;
  r[0xD0] = 0x60;
  const le = (a, v) => { r[a] = v & 255; r[a + 1] = (v >> 8) & 255; };
  [27504, 26435, t3, 36477, -10685, 3024, 2855, 140, -7, 15500, -14600, 6000]
    .forEach((v, i) => le(0x88 + 2 * i, v));
  r[0xA1] = 75; le(0xE1, 362);
  r[0xE3] = 0; r[0xE4] = 0x13; r[0xE5] = 0x29; r[0xE6] = 0x03; r[0xE7] = 30;
  setRaw(d, rawT, rawP, rawH);
  return d;
}

class I2C {
  constructor(devices) { this.dev = devices; this.scl = 1; this.sda = 1; this.reset(); }
  reset() { this.state = 'idle'; this.bits = 0; this.n = 0; this.cur = null; this.drive = 1; }
  update(scl, msda) {
    const sda = msda & this.drive;
    if (this.scl && scl && this.sda && !msda) { this.reset(); this.state = 'addr'; }
    else if (this.scl && scl && !this.sda && sda) this.reset();
    else if (!this.scl && scl) {
      if ((this.state === 'addr' || this.state === 'write') && this.n < 8)
        this.bits = ((this.bits << 1) | sda) & 255;
      else if (this.state === 'read' && this.n === 8) this.masterAck = !sda;
      this.n++;
    } else if (this.scl && !scl) this.fall();
    this.scl = scl; this.sda = msda & this.drive;
  }
  fall() {
    if (this.state === 'addr' || this.state === 'write') {
      if (this.n === 8) {
        if (this.state === 'addr') {
          this.cur = this.dev[this.bits >> 1] || null; this.rw = this.bits & 1; this.first = true;
        } else if (this.first) { this.cur.ptr = this.bits; this.first = false; }
        else { this.cur.regs[this.cur.ptr & 255] = this.bits; this.cur.ptr++; }
        this.drive = this.cur ? 0 : 1;
      } else if (this.n >= 9) {
        this.drive = 1; this.bits = 0; this.n = 0;
        if (!this.cur) this.state = 'idle';
        else if (this.state === 'addr') {
          if (this.rw) { this.state = 'read'; this.load(); } else this.state = 'write';
        }
      }
    } else if (this.state === 'read') {
      if (this.n < 8) this.drive = (this.out >> (7 - this.n)) & 1;
      else if (this.n === 8) this.drive = 1;
      else {
        this.n = 0;
        if (this.masterAck) this.load(); else { this.state = 'idle'; this.drive = 1; }
      }
    }
  }
  load() {
    this.out = this.cur.regs[this.cur.ptr & 255]; this.cur.ptr++;
    this.n = 0; this.drive = (this.out >> 7) & 1;
  }
}

class CPU {
  constructor(hexText, devices, eeprom) {
    this.code = loadHex(hexText);
    this.iram = new Uint8Array(256); this.sfr = new Uint8Array(256);
    this.xram = new Uint8Array(0x10000);
    this.sfr[SP] = 7;
    for (const p of [P0, P1, P2, P3, P4]) this.sfr[p] = 0xFF;
    this.pc = 0; this.i2c = new I2C(devices);
    this.eeprom = eeprom || new Uint8Array(0x1400).fill(0xFF);
    this.buttons = 0; this.inIsr = false; this.count = 0; this.nextTick = TICK;
    this.ticks = 0;
    this.frame = new Array(22).fill(0); this.lastCol = -1; this.nframes = 0;
    this.lastFrame = this.frame.slice(); this.onframe = null;
    this.glow = new Uint32Array(22 * 7); this.glowTicks = 0; this.beepTicks = 0;
  }
  pin(a) {
    let v = this.sfr[a];
    if (a === P4) {
      let ext = this.tilt ? 0xFF : 0x7F;   // P4.7: tilt switch
      if (this.buttons & 1) ext &= ~0x40;
      if (this.buttons & 2) ext &= ~0x20;
      if (this.buttons & 4) ext &= ~0x10;
      if (!this.i2c.drive) ext &= ~0x04;
      v &= ext;
    }
    return v;
  }
  column() {
    const s = this.sfr;
    const low = (~s[P1] & 255) | ((~s[P2] & 255) << 8) | ((~s[P0] & 63) << 16);
    if (!low || (low & (low - 1))) return -1;
    return 31 - Math.clz32(low);
  }
  writeSfr(a, v) {
    this.sfr[a] = v;
    if (a === P4) this.i2c.update((v >> 1) & 1, (v >> 2) & 1);
    else if (a === P3) {
      const c = this.column();
      if (c >= 0) {
        if (c !== this.lastCol) {
          if (Math.abs(c - this.lastCol) > 1) {
            this.lastFrame = this.frame.slice(); this.nframes++;
            if (this.onframe) this.onframe(this.lastFrame);
          }
          this.lastCol = c; this.frame[c] = 0;
        }
        this.frame[c] |= v & 0x7F;
      }
    } else if (a === 0xC6 && v === 0xA5) {
      const addr = (this.sfr[0xC3] << 8) | this.sfr[0xC4], cmd = this.sfr[0xC5];
      if (cmd === 1) this.sfr[0xC2] = this.eeprom[addr];
      else if (cmd === 2) this.eeprom[addr] &= this.sfr[0xC2];
      else if (cmd === 3) this.eeprom.fill(0xFF, addr & ~511, (addr & ~511) + 512);
    }
  }
  parity() { let v = this.sfr[ACC]; v ^= v >> 4; v ^= v >> 2; v ^= v >> 1; return v & 1; }
  rd(a) {
    if (a < 128) return this.iram[a];
    if (a === P4) return this.pin(a);
    if (a === PSW) return (this.sfr[PSW] & 0xFE) | this.parity();
    return this.sfr[a];
  }
  rl(a) { return a < 128 ? this.iram[a] : (a === PSW ? this.rd(a) : this.sfr[a]); }
  wr(a, v) { v &= 255; if (a < 128) this.iram[a] = v; else this.writeSfr(a, v); }
  rbit(b) {
    return b < 128 ? (this.iram[0x20 + (b >> 3)] >> (b & 7)) & 1 : (this.rd(b & 0xF8) >> (b & 7)) & 1;
  }
  lbit(b) {
    return b < 128 ? (this.iram[0x20 + (b >> 3)] >> (b & 7)) & 1 : (this.rl(b & 0xF8) >> (b & 7)) & 1;
  }
  wbit(b, v) {
    const a = b < 128 ? 0x20 + (b >> 3) : b & 0xF8, m = 1 << (b & 7), x = this.rl(a);
    this.wr(a, v ? x | m : x & ~m);
  }
  push(v) { this.sfr[SP]++; this.iram[this.sfr[SP]] = v; }
  pop() { const v = this.iram[this.sfr[SP]]; this.sfr[SP]--; return v; }
  get cy() { return this.sfr[PSW] >> 7; }
  setf(cy, ac, ov) {
    let p = this.sfr[PSW];
    if (cy !== null) p = cy ? p | 0x80 : p & ~0x80;
    if (ac !== null) p = ac ? p | 0x40 : p & ~0x40;
    if (ov !== null) p = ov ? p | 0x04 : p & ~0x04;
    this.sfr[PSW] = p;
  }
  add(v, c) {
    const a = this.sfr[ACC], r = a + v + c, s = ((a << 24) >> 24) + ((v << 24) >> 24) + c;
    this.setf(r > 255, (a & 15) + (v & 15) + c > 15, s < -128 || s > 127);
    this.sfr[ACC] = r;
  }
  sub(v) {
    const a = this.sfr[ACC], c = this.cy, r = a - v - c, s = ((a << 24) >> 24) - ((v << 24) >> 24) - c;
    this.setf(r < 0, (a & 15) - (v & 15) - c < 0, s < -128 || s > 127);
    this.sfr[ACC] = r;
  }
  fetch() { const v = this.code[this.pc]; this.pc = (this.pc + 1) & 0xFFFF; return v; }
  rel(take) { const o = this.fetch(); if (take) this.pc = (this.pc + ((o << 24) >> 24)) & 0xFFFF; }

  tick() {
    this.nextTick = this.count + TICK; this.ticks++;
    const c = this.column();
    if (c >= 0) { const v = this.sfr[P3]; for (let y = 0; y < 7; y++) if ((v >> y) & 1) this.glow[c * 7 + y]++; }
    this.glowTicks++;
    if (!(this.sfr[P4] & 0x08)) this.beepTicks++;
    if (!this.inIsr && (this.sfr[0xA8] & 0x82) === 0x82 && (this.sfr[0x88] & 0x10)) {
      this.push(this.pc & 255); this.push(this.pc >> 8); this.pc = 0x0B; this.inIsr = true;
    }
  }
  /* advance by n timer ticks (8000 ticks = 1 s of clock time) */
  runTicks(n) {
    const goal = this.ticks + n;
    while (this.ticks < goal) {
      if (this.count >= this.nextTick) this.tick();
      this.step(); this.count++;
    }
  }
  run(frames) {
    const goal = this.nframes + frames, limit = this.count + frames * 400000 + 40000000;
    while (this.nframes < goal) {
      if (this.count >= this.nextTick) this.tick();
      this.step();
      if (++this.count > limit) throw new Error('no frames, pc=' + this.pc.toString(16));
    }
  }

  step() {
    const op = this.fetch(), hi = op >> 4, lo = op & 15, s = this.sfr;
    if (lo >= 4 && op !== 0x85 && op !== 0xA5) { this.group(op, hi, lo); return; }
    if (op === 0x85) { const src = this.fetch(); this.wr(this.fetch(), this.rd(src)); return; }
    if (lo === 1) {
      const low = this.fetch(), target = (this.pc & 0xF800) | ((op >> 5) << 8) | low;
      if (op & 0x10) { this.push(this.pc & 255); this.push(this.pc >> 8); }
      this.pc = target; return;
    }
    const dptr = () => (s[DPH] << 8) | s[DPL];
    let a, b, c, t, v, x;
    switch (op) {
      case 0x00: break;
      case 0x02: case 0x12:
        t = this.fetch() << 8; t |= this.fetch();
        if (op === 0x12) { this.push(this.pc & 255); this.push(this.pc >> 8); }
        this.pc = t; break;
      case 0x22: case 0x32:
        t = this.pop(); this.pc = (t << 8) | this.pop(); if (op === 0x32) this.inIsr = false; break;
      case 0x03: s[ACC] = (s[ACC] >> 1) | (s[ACC] << 7); break;
      case 0x13: c = s[ACC] & 1; s[ACC] = (s[ACC] >> 1) | (this.cy << 7); this.setf(c, null, null); break;
      case 0x23: s[ACC] = (s[ACC] << 1) | (s[ACC] >> 7); break;
      case 0x33: c = s[ACC] >> 7; s[ACC] = (s[ACC] << 1) | this.cy; this.setf(c, null, null); break;
      case 0x10: b = this.fetch(); t = this.lbit(b); if (t) this.wbit(b, 0); this.rel(t); break;
      case 0x20: t = this.rbit(this.fetch()); this.rel(t); break;
      case 0x30: t = this.rbit(this.fetch()); this.rel(!t); break;
      case 0x40: this.rel(this.cy); break;
      case 0x50: this.rel(!this.cy); break;
      case 0x60: this.rel((this.sfr[ACC]) === 0); break;
      case 0x70: this.rel(s[ACC] !== 0); break;
      case 0x80: this.rel(true); break;
      case 0x42: case 0x52: case 0x62: case 0x43: case 0x53: case 0x63:
        a = this.fetch(); v = lo === 2 ? s[ACC] : this.fetch(); x = this.rl(a);
        this.wr(a, hi === 4 ? x | v : hi === 5 ? x & v : x ^ v); break;
      case 0x72: v = this.rbit(this.fetch()); this.setf(this.cy | v, null, null); break;
      case 0x82: v = this.rbit(this.fetch()); this.setf(this.cy & v, null, null); break;
      case 0xA0: v = this.rbit(this.fetch()); this.setf(this.cy | (v ^ 1), null, null); break;
      case 0xB0: v = this.rbit(this.fetch()); this.setf(this.cy & (v ^ 1), null, null); break;
      case 0x73: this.pc = (s[ACC] + dptr()) & 0xFFFF; break;
      case 0x83: s[ACC] = this.code[(s[ACC] + this.pc) & 0xFFFF]; break;
      case 0x93: s[ACC] = this.code[(s[ACC] + dptr()) & 0xFFFF]; break;
      case 0x90: s[DPH] = this.fetch(); s[DPL] = this.fetch(); break;
      case 0x92: this.wbit(this.fetch(), this.cy); break;
      case 0xA2: this.setf(this.rbit(this.fetch()), null, null); break;
      case 0xA3: t = (dptr() + 1) & 0xFFFF; s[DPH] = t >> 8; s[DPL] = t & 255; break;
      case 0xB2: b = this.fetch(); this.wbit(b, this.lbit(b) ^ 1); break;
      case 0xC2: this.wbit(this.fetch(), 0); break;
      case 0xD2: this.wbit(this.fetch(), 1); break;
      case 0xB3: this.setf(this.cy ^ 1, null, null); break;
      case 0xC3: this.setf(0, null, null); break;
      case 0xD3: this.setf(1, null, null); break;
      case 0xC0: this.push(this.rd(this.fetch())); break;
      case 0xD0: a = this.fetch(); this.wr(a, this.pop()); break;
      case 0xE0: s[ACC] = this.xram[dptr()]; break;
      case 0xF0: this.xram[dptr()] = s[ACC]; break;
      case 0xE2: case 0xE3: s[ACC] = this.xram[this.iram[(s[PSW] & 0x18) + (op & 1)]]; break;
      case 0xF2: case 0xF3: this.xram[this.iram[(s[PSW] & 0x18) + (op & 1)]] = s[ACC]; break;
      default: throw new Error('opcode ' + op.toString(16) + ' at ' + (this.pc - 1).toString(16));
    }
  }

  /* instructions whose low nibble selects #imm / direct / @Ri / Rn */
  group(op, hi, lo) {
    const s = this.sfr, bank = s[PSW] & 0x18;
    let a, c, r, v;
    switch (op) {
      case 0x84: {
        const d = s[B];
        if (d) { a = s[ACC]; s[ACC] = (a / d) | 0; s[B] = a % d; }
        this.setf(0, null, d === 0); return;
      }
      case 0xA4: r = s[ACC] * s[B]; s[ACC] = r & 255; s[B] = r >> 8; this.setf(0, null, r > 255); return;
      case 0xC4: s[ACC] = (s[ACC] << 4) | (s[ACC] >> 4); return;
      case 0xD4:
        a = s[ACC]; c = this.cy;
        if ((a & 15) > 9 || (s[PSW] & 0x40)) a += 6;
        c |= a > 255;
        if (((a >> 4) & 15) > 9 || c) a += 0x60;
        c |= a > 255;
        s[ACC] = a; this.setf(c, null, null); return;
      case 0xE4: s[ACC] = 0; return;
      case 0xF4: s[ACC] ^= 255; return;
      case 0x04: s[ACC]++; return;
      case 0x14: s[ACC]--; return;
    }
    // operand: imm (lo 4), direct (lo 5), @Ri (6,7) or Rn (8..15)
    const imm = lo === 4, dir = lo === 5;
    let loc = lo === 6 || lo === 7 ? this.iram[bank + (lo & 1)] : bank + (lo & 7);
    if (hi === 0x8) { v = this.iram[loc]; this.wr(this.fetch(), v); return; }
    if (hi === 0xA) { this.iram[loc] = this.rd(this.fetch()); return; }
    if (dir) loc = this.fetch();
    switch (hi) {
      case 0x0: case 0x1:
        v = dir ? this.rl(loc) : this.iram[loc]; v = (v + (hi === 0 ? 1 : -1)) & 255;
        if (dir) this.wr(loc, v); else this.iram[loc] = v;
        return;
      case 0x2: case 0x3: case 0x4: case 0x5: case 0x6: case 0x9: case 0xE:
        v = imm ? this.fetch() : dir ? this.rd(loc) : this.iram[loc];
        if (hi === 2) this.add(v, 0);
        else if (hi === 3) this.add(v, this.cy);
        else if (hi === 4) s[ACC] |= v;
        else if (hi === 5) s[ACC] &= v;
        else if (hi === 6) s[ACC] ^= v;
        else if (hi === 9) this.sub(v);
        else s[ACC] = v;
        return;
      case 0x7:
        if (imm) s[ACC] = this.fetch();
        else { v = this.fetch(); if (dir) this.wr(loc, v); else this.iram[loc] = v; }
        return;
      case 0xB:
        if (imm) { a = s[ACC]; v = this.fetch(); }
        else if (dir) { a = s[ACC]; v = this.rd(loc); }
        else { a = this.iram[loc]; v = this.fetch(); }
        this.setf(a < v, null, null); this.rel(a !== v); return;
      case 0xC:
        v = dir ? this.rd(loc) : this.iram[loc];
        if (dir) this.wr(loc, s[ACC]); else this.iram[loc] = s[ACC];
        s[ACC] = v; return;
      case 0xD:
        if (op === 0xD6 || op === 0xD7) {
          v = this.iram[loc]; a = s[ACC];
          this.iram[loc] = (v & 0xF0) | (a & 15); s[ACC] = (a & 0xF0) | (v & 15);
        } else {
          v = ((dir ? this.rl(loc) : this.iram[loc]) - 1) & 255;
          if (dir) this.wr(loc, v); else this.iram[loc] = v;
          this.rel(v !== 0);
        }
        return;
      case 0xF:
        if (dir) this.wr(loc, s[ACC]); else this.iram[loc] = s[ACC];
        return;
      default: throw new Error('opcode ' + op.toString(16));
    }
  }
}

const api = { CPU, ds3231, bme280, setRaw, bcd, unbcd };
if (typeof module !== 'undefined') module.exports = api; else root.Clock = api;
})(this);
