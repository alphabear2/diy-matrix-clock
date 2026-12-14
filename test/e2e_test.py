"""The real ESP32 code (esp32app/) against the emulated clock, driven over HTTP."""
import os as _os
_os.chdir(_os.path.dirname(_os.path.abspath(__file__)))   # tests use paths relative to test/

import subprocess, base64, json, random, sys, threading, time, urllib.request, urllib.error, tempfile, shutil, re, os
sys.path.insert(0, '../esp32app'); sys.path.insert(0, '.')
from show import emu
import app, link, stcisp
from fake_bsl import BSL, Port
emu.TICK = 300
random.seed(1)
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))) + '/'
S = {n: int(a, 16) for a, n in re.findall(r'([0-9A-F]{8})\s+_(\w+)', open(R + 'build-link/clock.map').read())}
PORT = 8791

clk = emu.ds3231(26, 3, 3, 2, 12, 30, 5)
cpu = emu.CPU(R + 'clock-link.hex', {0x68: clk, 0x76: emu.bme280()})

class Uart:
    """ESP32 UART2 wired to the emulated clock; loses 30 % of the replies."""
    def __init__(self): self.rx, self.dropped = bytearray(), 0
    def from_clock(self, byte, c):
        self.rx.append(byte)
        # a real ESP32 answers as soon as the status frame is complete
        if (not bridge.link.isp_sent or self.lost_flag) and len(self.rx) >= 24 and self.rx[-24:-22] == b'\xa5\x5a':
            bridge.step()
    def any(self): return len(self.rx)
    def read(self, n):
        d = bytes(self.rx[:n]); del self.rx[:n]; return d
    lose_isp = 0
    lost_flag = False
    def write(self, data):
        if b'ISP!' in data and self.lose_isp:
            self.lose_isp -= 1
            self.lost_flag = True              # the clock never hears it
            return
        if b'ISP!' in data:
            self.lost_flag = False
        if random.random() < 0.3 and b'ISP!' not in data:
            self.dropped += 1; return
        start = cpu.count + 1200
        cpu.wire = [(start + (i + 1) * cpu.byte_time, b) for i, b in enumerate(data)]
uart = Uart(); cpu.esp = uart

class Wifi:
    def __init__(self, config): self.config = config
    def poll(self): pass
    def poll_dns(self): pass
    def connected(self): return True
    def info(self): return {'connected': True, 'ssid': 'test', 'ip': '127.0.0.1', 'ap': None}
    def scan(self): return ['test']
    def rejoin(self): pass

bsl = BSL()
class BslPort(Port):
    def write(self, d):
        if cpu.reset_to_isp: self.bsl.feed(d)          # only the bootloader answers
    def close(self): pass

work = tempfile.mkdtemp() + '/'
for f in ('index.html', 'setup.html'): shutil.copy('../esp32app/' + f, work)
utc_now = [(2026, 3, 3, 10, 30, 5, 1, 62)]            # 12:30:05 in Kyiv
bridge = app.App(link.Link(uart), lambda: BslPort(bsl), Wifi, lambda: utc_now[0], lambda: True, work, PORT)
bridge.link.interval = bridge.config['interval'] = 1
bridge.config['ntp'] = False

def call(path, body=None, pin=None, header=True, raw=False):
    h = {}
    if body is not None and header: h['X-Clock'] = '1'
    if pin: h['Authorization'] = 'Basic ' + base64.b64encode(('admin:' + pin).encode()).decode()
    data = None if body is None else (body if isinstance(body, bytes) else (body if raw else json.dumps(body)).encode())
    try:
        with urllib.request.urlopen(urllib.request.Request('http://127.0.0.1:%d%s' % (PORT, path), data, h), timeout=60) as r:
            b = r.read()
            return r.status, json.loads(b) if r.headers['Content-Type'].startswith('application/json') else b
    except urllib.error.HTTPError as e:
        return e.code, None

def wait(cond, seconds=200):
    end = time.time() + seconds
    while time.time() < end:
        if cond(): return True
        time.sleep(0.3)
    return False

def text_in_clock():
    x = cpu.xram
    return x[S['commTextKind']], bytes(x[S['commText']:S['commText'] + x[S['commTextLen']]]).decode('cp1251')

results = []
def say(name, ok): results.append(ok); print(('ok   ' if ok else 'FAIL ') + name, flush=True)

def script():
    try:
        say('page is served', b'<title>' in call('/')[1])
        pub = call('/api/public')
        say('public sensor feed: values only', pub[0] == 200 and set(pub[1]) <= {'online', 'temperature', 'humidity', 'pressure', 'brightness'})
        with urllib.request.urlopen('http://127.0.0.1:%d/api/public' % PORT, timeout=10) as r:
            say('public feed allows other origins', r.headers['Access-Control-Allow-Origin'] == '*')
        with urllib.request.urlopen('http://127.0.0.1:%d/api/state' % PORT, timeout=10) as r:
            say('full state does not', r.headers['Access-Control-Allow-Origin'] is None)
        say('status from the clock reaches the page', wait(lambda: call('/api/state')[1]['clock'] is not None))
        c = call('/api/state')[1]['clock']
        print('     ', c['temperature'], 'C', c['humidity'], '%', c['pressure'], 'mm')
        call('/api/message', {'kind': 2, 'text': 'Привіт, годиннику!'})
        say('message arrives despite lost replies', wait(lambda: text_in_clock() == (2, 'Привіт, годиннику!')))
        say('queue empties after the clock counts it', wait(lambda: call('/api/state')[1]['pending'] == 0))
        call('/api/holidays', [{'type': 'date', 'day': 3, 'month': 3, 'text': 'Свято з ESP32'}])
        say("today's own holiday is on the clock", wait(lambda: text_in_clock() == (1, 'Свято з ESP32')))
        call('/api/bright', {'value': 2})
        say('brightness', wait(lambda: cpu.xram[S['eep'] + 6] == 2))
        call('/api/holidays', [])
        say('removed holiday disappears', wait(lambda: text_in_clock()[0] == 0))
        utc_now[0] = (2026, 6, 15, 20, 59, 30, 0, 166)     # 23:59:30 Kyiv summer time
        bridge.config['ntp'] = True; bridge.synced_at = time.time()
        say('clock is set from internet time', wait(lambda: (clk.regs[2], clk.regs[1], clk.regs[4], clk.regs[5]) == (0x23, 0x59, 0x15, 0x06)))
        bridge.config['ntp'] = False
        say('post without our header refused', call('/api/bright', {'value': 1}, header=False)[0] == 403)
        say('firmware upload needs the PIN', call('/api/firmware', ':00000001FF', raw=True)[0] == 401)
        say('wrong PIN refused', call('/api/flash', {}, pin='1234')[0] == 401)
        say('junk firmware refused', call('/api/firmware', 'hello', pin='clock-setup', raw=True)[0] == 400)
        hexfile = open(R + 'clock-link.hex').read()
        st = call('/api/firmware', hexfile, pin='clock-setup', raw=True)
        say('firmware accepted', st[0] == 200 and st[1]['size'] == len(stcisp.parse_hex(hexfile)))
        say('large upload without PIN is refused and not stored', call('/api/firmware', hexfile, raw=True)[0] == 401 and not os.path.exists(work + 'upload.tmp'))
        say('never more than a few KB of a request in RAM', peak[0] < 4000)
        call('/api/flash', {'manual': False}, pin='clock-setup')
        say('clock restarted into its bootloader', wait(lambda: cpu.reset_to_isp))
        say('flash finished', wait(lambda: call('/api/state')[1]['flash']['state'] in ('done', 'error')))
        print('     ', call('/api/state')[1]['flash'])
        image = stcisp.parse_hex(hexfile)
        written = b''.join(p[10:-3][:64] for p in bsl.log if p[5] in (0x22, 0x02))
        say('bytes written to the chip equal the file', written[:len(image)] == image)
        say('no recovery flag left', call('/api/state')[1]['recover'] is False)
        subprocess.run([R + 'make_update.py', 'e2e'], check=True, stdout=subprocess.DEVNULL)
        data = open(R + 'diyclock-update.bin', 'rb').read()
        say('update needs the PIN', call('/api/update', data, raw=True)[0] == 401)
        st = call('/api/update', data, pin='clock-setup', raw=True)
        say('update over HTTP: accepted and restart scheduled', st == (200, {'version': 'e2e'}) and bridge.restart_at is not None)
        say('bad update refused', call('/api/update', b'rubbish', pin='clock-setup', raw=True)[0] == 400)
        say('new program counts as healthy', bridge.healthy())
        reboot.set()
        say('clock is back after the restart', wait(lambda: call('/api/state')[1]['age'] == 0))
        uart.lose_isp = 1
        bsl.__init__(); bsl.log.clear()
        call('/api/flash', {'manual': False}, pin='clock-setup')
        say('lost restart command: tried again and flashed', wait(lambda: call('/api/state')[1]['flash']['state'] in ('done', 'error'), 300) and call('/api/state')[1]['flash']['state'] == 'done')
        written = b''.join(p[10:-3][:64] for p in bsl.log if p[5] in (0x22, 0x02))
        say('and the chip got the right bytes', written[:len(image)] == image)
    except Exception as e:
        say('script crashed: %r' % e, False)
    finally:
        done.set()

done = threading.Event()
peak = [0]
import web as _web
_take = _web.Server._take
def _watch(self, client, chunk):
    _take(self, client, chunk)
    peak[0] = max(peak[0], len(client.data))
_web.Server._take = _watch
reboot = threading.Event()
threading.Thread(target=script, daemon=True).start()
real_sleep = time.sleep
last = time.time()
while not done.is_set():
    if reboot.is_set():                       # power the emulated clock up again
        reboot.clear()
        cpu.__init__(R + 'clock-link.hex', {0x68: clk, 0x76: emu.bme280()})
        cpu.esp = uart
        uart.rx.clear()
        bridge.link.buf = b''
    if not cpu.reset_to_isp:
        try:
            cpu.run(1)
        except RuntimeError:
            if not cpu.reset_to_isp:   # otherwise: the bootloader took over
                raise
    if cpu.reset_to_isp or not bridge.link.isp_sent or uart.lost_flag:
        bridge.step()
    if cpu.reset_to_isp: real_sleep(0.0005)
    if time.time() - last > 1:
        last = time.time(); bridge.slow()
print('%d of %d checks passed; replies deliberately lost: %d' % (sum(results), len(results), uart.dropped))
