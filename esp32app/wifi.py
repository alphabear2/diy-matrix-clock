"""Station mode with a fall-back access point and a captive portal: if the home
network cannot be joined, the ESP32 offers its own and shows the setup page."""
import socket
import time

import network

AP_IP = '192.168.4.1'
AP_PASSWORD = 'clock-setup'
HOSTNAME = 'diyclock'
GIVE_UP_AFTER = 25000          # ms without a connection before the AP appears
AP_LINGERS = 120000            # ms the AP stays after the home network works


class Wifi:
    def __init__(self, config):
        self.config = config
        try:
            network.hostname(HOSTNAME)
        except (AttributeError, ValueError):
            pass
        self.sta = network.WLAN(network.STA_IF)
        self.ap = network.WLAN(network.AP_IF)
        self.sta.active(True)
        mac = self.sta.config('mac')
        self.ap_name = 'DIYClock-%02X%02X' % (mac[-2], mac[-1])
        self.ap.active(False)
        self.dns = None
        now = time.ticks_ms()
        self.since_lost = now
        self.since_up = None
        self.last_try = now
        self.connect()

    def connect(self):
        if not self.config.get('ssid'):
            return
        try:
            self.sta.disconnect()
        except OSError:
            pass
        try:
            self.sta.connect(self.config['ssid'], self.config.get('password', ''))
        except OSError as e:
            print('wifi:', e)
        self.last_try = time.ticks_ms()

    def rejoin(self):
        self.since_lost, self.since_up = time.ticks_ms(), None
        self.connect()

    def start_ap(self):
        self.ap.active(True)
        self.ap.config(essid=self.ap_name, password=AP_PASSWORD, authmode=network.AUTH_WPA_WPA2_PSK)
        self.dns = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.dns.setblocking(False)
        self.dns.bind(('0.0.0.0', 53))
        print('wifi: access point', self.ap_name)

    def stop_ap(self):
        self.ap.active(False)
        if self.dns:
            self.dns.close()
            self.dns = None

    def connected(self):
        return self.sta.isconnected()

    def poll(self):
        now = time.ticks_ms()
        if self.sta.isconnected():
            if self.since_up is None:
                self.since_up = now
                print('wifi: connected', self.sta.ifconfig()[0])
            self.since_lost = now
            if self.ap.active() and time.ticks_diff(now, self.since_up) > AP_LINGERS:
                self.stop_ap()
            return
        self.since_up = None
        lost = time.ticks_diff(now, self.since_lost)
        if not self.ap.active() and (not self.config.get('ssid') or lost > GIVE_UP_AFTER):
            self.start_ap()
        # retry rarely while somebody may be using the access point
        if self.config.get('ssid') and time.ticks_diff(now, self.last_try) > (180000 if self.ap.active() else 20000):
            self.connect()

    def poll_dns(self):
        """Answer every name with our own address (captive portal)."""
        if not self.dns:
            return
        try:
            query, who = self.dns.recvfrom(256)
        except OSError:
            return
        if len(query) < 17:
            return
        end = 12
        while end < len(query) and query[end]:
            end += query[end] + 1
        question = query[12:end + 5]
        answer = query[:2] + b'\x81\x80\x00\x01\x00\x01\x00\x00\x00\x00' + question
        answer += b'\xc0\x0c\x00\x01\x00\x01\x00\x00\x00\x3c\x00\x04'
        answer += bytes(int(x) for x in AP_IP.split('.'))
        try:
            self.dns.sendto(answer, who)
        except OSError:
            pass

    def scan(self):
        names = {}
        for net in self.sta.scan():
            name = net[0].decode('utf-8', 'ignore')
            if name and (name not in names or net[3] > names[name]):
                names[name] = net[3]
        return sorted(names, key=lambda n: -names[n])[:20]

    def info(self):
        up = self.sta.isconnected()
        return {'connected': up, 'ssid': self.config.get('ssid', ''),
                'ip': self.sta.ifconfig()[0] if up else None,
                'ap': self.ap_name if self.ap.active() else None}
