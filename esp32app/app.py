"""The clock bridge application: link, holidays, time, web API, firmware."""
import binascii
import gc
import json
import os
import time

import clocktime
import holidays
import stcisp
import store
import update
import web
from link import BRIGHT, TIME

VERSION = '5'
DEFAULTS = {'ssid': '', 'password': '', 'pin': 'clock-setup', 'interval': 5, 'ntp': True}
JSON = 'application/json'


class App:
    def __init__(self, link, port_factory, wifi_factory, utc, ntp_sync, directory='', http_port=80):
        """link: link.Link; port_factory() -> serial port for stcisp (and
        restores the link afterwards via port.close()); utc() -> time tuple."""
        self.dir = directory
        self.config = store.load(self.dir + 'config.json', {})
        for key in DEFAULTS:
            self.config.setdefault(key, DEFAULTS[key])
        self.items = store.load(self.dir + 'holidays.json', [])
        self.link = link
        self.link.interval = self.config['interval']
        self.port_factory = port_factory
        self.wifi = wifi_factory(self.config)
        self.utc, self.ntp_sync = utc, ntp_sync
        self.server = web.Server(self.handle, http_port, self._may_upload, directory + 'upload.tmp')
        self.error = ''
        self.restart_at = None
        self.synced_at = None
        self.last_seen = None
        self.sent_text = None
        self.last_time_set = 0
        self.flash = {'state': 'idle', 'percent': 0, 'message': ''}
        self.job = None

    # ------------------------------------------------------------ main loop --
    def step(self):
        if self.job:
            self._flash_step()
        elif self.link.poll():
            self.last_seen = time.time()
            self._on_status(self.link.status)
        self.server.poll()
        self.wifi.poll_dns()

    def slow(self):
        """Once a second or so."""
        self.wifi.poll()
        if self.config['ntp'] and self.wifi.connected() and not self.job:
            if self.synced_at is None or time.time() - self.synced_at > 6 * 3600:
                if self.ntp_sync():
                    self.synced_at = time.time()
                else:
                    self.synced_at = time.time() - 6 * 3600 + 60    # retry in a minute

    def _on_status(self, s):
        text = holidays.today(self.items, s['year'], s['month'], s['day'])
        if text:
            # resend after a change, or if the clock restarted and forgot it
            if text != self.sent_text or not s['text_active']:
                if not any(q[0] == 0x81 for q in self.link.queue):
                    self.link.text(1, text)
                    self.sent_text = text
        elif self.sent_text:
            self.link.text(0, '')
            self.sent_text = None
        if self.synced_at and self.config['ntp'] and s['mode'] == 0 and time.time() - self.last_time_set > 30:
            self._check_time(s)

    def local_now(self):
        t = self.utc()
        offset = 2 + clocktime.is_summer(t[0], t[1], t[2], t[3])
        return clocktime.seconds_of(*t[:6]) + offset * 3600

    def _check_time(self, s):
        shown = clocktime.seconds_of(s['year'], s['month'], s['day'], s['hour'], s['minute'], s['second'])
        wanted = self.local_now()
        if abs(shown - wanted) > 3:
            t = self.utc()
            offset = 2 + clocktime.is_summer(t[0], t[1], t[2], t[3])
            self.link.command(TIME, _fields(t, offset))
            self.last_time_set = time.time()

    def healthy(self):
        """Used to accept a freshly updated program."""
        status = self.handle(web.Request('GET', '/api/state', {}, 0))[0]
        net = self.wifi.info()
        return status == 200 and bool(net['connected'] or net['ap']) and not self.error

    # ------------------------------------------------------------- firmware --
    def _start_flash(self, manual):
        with open(self.dir + 'firmware.hex') as f:
            image = stcisp.parse_hex(f)
        gc.collect()
        self.job = {'image': image, 'manual': manual, 'run': None, 'port': None, 'since': time.time(), 'attempt': 1}
        self.flash = {'state': 'waiting', 'percent': 0,
                      'message': 'вимкни й увімкни годинник' if manual else 'чекаю на паузу годинника'}
        if not manual:
            self.link.request_isp()

    def _flash_step(self):
        job = self.job
        try:
            if job['run'] is None:
                if not job['manual']:
                    self.link.poll()
                    if not self.link.isp_sent:
                        if time.time() - job['since'] > 75:
                            raise stcisp.ProtocolError('годинник не відповідає по зв\'язку')
                        return
                    time.sleep(0.01)                    # let the frame leave
                job['port'] = self.port_factory()
                flasher = stcisp.Flasher(job['port'], time.sleep)
                job['run'] = flasher.flash(job['image'], 60 if job['manual'] else 3)
            stage, percent = next(job['run'])
            if stage == 'erase':
                store.save(self.dir + 'recover.json', {'pending': True})
            self.flash = {'state': stage, 'percent': percent, 'message': ''}
            if stage == 'done':
                store.remove(self.dir + 'recover.json')
                self._end_flash()
        except Exception as e:
            if self.flash['state'] == 'connect' and not job['manual'] and job['attempt'] < 3:
                # the restart command may have been lost: ask again
                if job['port']:
                    job['port'].close()
                job.update(run=None, port=None, since=time.time(), attempt=job['attempt'] + 1)
                self.flash = {'state': 'waiting', 'percent': 0, 'message': 'спроба %d' % job['attempt']}
                self.link.request_isp()
                return
            erased = self.flash['state'] in ('erase', 'write', 'options')
            self.flash = {'state': 'error', 'percent': self.flash['percent'],
                          'message': str(e) + (' (прошивку стерто: повтори вручну)' if erased else
                                               ' (на годиннику лишилася попередня прошивка)')}
            self._end_flash()

    def _end_flash(self):
        if self.job and self.job['port']:
            self.job['port'].close()
        self.link.isp_wanted = self.link.isp_sent = False
        self.job = None
        self.sent_text = None
        gc.collect()

    # ------------------------------------------------------------------ web --
    def _authorized(self, request):
        header = request.headers.get('authorization', '')
        if not header.startswith('Basic '):
            return False
        try:
            user, _, pin = binascii.a2b_base64(header[6:]).decode('utf-8').partition(':')
        except (ValueError, UnicodeError):
            return False
        return user == 'admin' and pin == self.config['pin']

    def _may_upload(self, request):
        return (request.path in ('/api/firmware', '/api/update') and request.method == 'POST' and
                request.headers.get('x-clock') == '1' and self._authorized(request) and not self.job)

    def state(self):
        c = self.config
        age = None if self.last_seen is None else int(time.time() - self.last_seen)
        return {'clock': self.link.status, 'age': age, 'pending': len(self.link.queue), 'lost': self.link.lost,
                'wifi': self.wifi.info(), 'interval': c['interval'], 'ntp': c['ntp'],
                'ntp_ok': self.synced_at is not None, 'holidays': self.items, 'flash': self.flash,
                'has_firmware': store.exists(self.dir + 'firmware.hex'),
                'recover': store.exists(self.dir + 'recover.json'), 'error': self.error, 'version': VERSION,
                'rolled_back': store.exists(self.dir + 'rolled_back')}

    def handle(self, r):
        def ok(value=None):
            return 200, JSON, json.dumps(value if value is not None else {'ok': True}), {}

        def fail(status, why):
            return status, JSON, json.dumps({'error': why}), {}

        if r.method == 'GET':
            if r.path in ('/', '/index.html', '/setup'):
                if r.path != '/setup' and self.wifi.info()['ap'] and not self.wifi.connected():
                    return 302, 'text/plain', '', {'Location': '/setup'}
                name = 'setup.html' if r.path == '/setup' else 'index.html'
                with open(self.dir + name, 'rb') as f:
                    return 200, 'text/html; charset=utf-8', f.read(), {}
            if r.path == '/api/state':
                return ok(self.state())
            if r.path == '/api/scan':
                return ok(self.wifi.scan())
            if r.path == '/api/public':
                # sensor values only, readable from any web page (desktop wallpaper)
                c = self.link.status
                fresh = c is not None and self.last_seen is not None and time.time() - self.last_seen < 60
                data = {'online': bool(fresh)}
                if fresh:
                    data['temperature'], data['humidity'] = c['temperature'], c['humidity']
                    data['pressure'], data['brightness'] = c['pressure'], c['bright']
                return 200, JSON, json.dumps(data), {'Access-Control-Allow-Origin': '*'}
            if self.wifi.info()['ap']:                  # captive portal checks
                return 302, 'text/plain', '', {'Location': 'http://192.168.4.1/setup'}
            return fail(404, 'not found')

        if r.method != 'POST' or r.headers.get('x-clock') != '1':
            return fail(403, 'forbidden')              # no cross-site forms
        if self.job:
            return fail(409, 'триває прошивання')

        if r.path == '/api/message':
            d = r.json()
            kind = int(d.get('kind', 2))
            self.link.text(2 if kind == 2 else 0, str(d.get('text', '')))
            return ok()
        if r.path == '/api/bright':
            value = int(r.json()['value'])
            if not 0 <= value <= 6:
                return fail(400, 'value')
            self.link.command(BRIGHT, bytes((value,)))
            return ok()
        if r.path == '/api/settings':
            d = r.json()
            interval = int(d['interval'])
            if not 1 <= interval <= 60:
                return fail(400, 'interval')
            self.config['interval'] = self.link.interval = interval
            self.config['ntp'] = bool(d['ntp'])
            store.save(self.dir + 'config.json', self.config)
            return ok()
        if r.path == '/api/holidays':
            items = [holidays.clean(x) for x in r.json()]
            if len(items) > 100:
                return fail(400, 'too many')
            self.items = items
            store.save(self.dir + 'holidays.json', items)
            self.sent_text = self.sent_text or ' '       # re-evaluate today
            return ok()

        # from here on the PIN is required (except first-time setup on our own AP)
        first_setup = r.path == '/api/wifi' and self.wifi.info()['ap'] and not self.config['ssid']
        if not first_setup and not self._authorized(r):
            return fail(401, 'pin')

        if r.path == '/api/wifi':
            d = r.json()
            ssid, password = str(d['ssid'])[:32], str(d.get('password', ''))[:63]
            if not ssid:
                return fail(400, 'ssid')
            self.config['ssid'], self.config['password'] = ssid, password
            if d.get('pin'):
                self.config['pin'] = str(d['pin'])[:32]
            store.save(self.dir + 'config.json', self.config)
            self.wifi.rejoin()
            return ok()
        if r.path == '/api/firmware':
            if r.upload is None:
                if not r.body:
                    return fail(409, 'зайнято, спробуй ще раз')
                with open(self.dir + 'upload.tmp', 'wb') as f:
                    f.write(r.body)
            gc.collect()
            try:
                with open(self.dir + 'upload.tmp') as f:
                    size = len(stcisp.parse_hex(f))
            except (ValueError, UnicodeError) as e:
                store.remove(self.dir + 'upload.tmp')
                return fail(400, str(e))
            store.remove(self.dir + 'firmware.hex')
            os.rename(self.dir + 'upload.tmp', self.dir + 'firmware.hex')
            gc.collect()
            return ok({'size': size})
        if r.path == '/api/update':
            if r.upload is None:
                if not r.body:
                    return fail(409, 'зайнято, спробуй ще раз')
                with open(self.dir + 'upload.tmp', 'wb') as f:
                    f.write(r.body)
            gc.collect()
            try:
                version = update.apply(self.dir + 'upload.tmp', self.dir)
            except ValueError as e:
                return fail(400, str(e))
            finally:
                store.remove(self.dir + 'upload.tmp')
            self.restart_at = time.time() + 2
            return ok({'version': version})
        if r.path == '/api/flash':
            if not store.exists(self.dir + 'firmware.hex'):
                return fail(400, 'спершу вибери файл прошивки')
            self._start_flash(bool(r.json().get('manual')))
            return ok()
        return fail(404, 'not found')


def _fields(utc, offset):
    """sec, min, hour, day, month, year of local time from a UTC tuple."""
    from holidays import month_days
    year, month, day, hour, minute, second = utc[:6]
    hour += offset
    if hour >= 24:
        hour -= 24
        day += 1
        if day > month_days(year, month):
            day, month = 1, month + 1
            if month > 12:
                month, year = 1, year + 1
    return bytes((second, minute, hour, day, month, year % 100))
