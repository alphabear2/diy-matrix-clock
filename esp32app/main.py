# Entry point on the ESP32. UART2: RX = GPIO16 (from clock TxD through a divider),
# TX = GPIO17 (to clock RxD). USB stays a normal MicroPython console.
import gc
import sys
import time

import machine

import app
import link
import stcisp
import store
import wifi

machine.freq(240000000)


def link_uart():
    return machine.UART(2, baudrate=57600, bits=8, parity=None, stop=1, rx=16, tx=17,
                        rxbuf=1024, timeout=0)


class IspPort:
    """UART2 in the bootloader's format (8E1) for the duration of a flash.

    MicroPython refuses to change parity or pins of an open UART, so it is
    opened anew once; later only speed and timeout change."""

    def __init__(self, owner):
        self.owner = owner
        owner.uart.flush()
        owner.uart.deinit()
        self.uart = machine.UART(2, baudrate=stcisp.HANDSHAKE_BAUD, bits=8, parity=0, stop=1,
                                 rx=16, tx=17, rxbuf=1024, timeout=500, timeout_char=200)

    def set_baud(self, baud, seconds):
        self.uart.init(baudrate=baud, timeout=int(seconds * 1000))

    def write(self, data):
        self.uart.write(data)
        self.uart.flush()

    def read(self, n):
        return self.uart.read(n) or b''

    def any(self):
        return self.uart.any()

    def drain(self):
        while self.uart.any():
            self.uart.read(self.uart.any())

    def close(self):
        self.uart.deinit()
        self.owner.uart = link_uart()
        self.owner.buf = b''


def utc():
    return time.gmtime()


def ntp_sync():
    try:
        import ntptime
        ntptime.timeout = 1
        ntptime.settime()
        return True
    except Exception as e:
        print('ntp:', e)
        return False


def recover(clock):
    """A flash was interrupted after erasing: right after power-on the factory
    bootloader still listens for a moment, so try the stored image at once."""
    try:
        with open('firmware.hex') as f:
            image = stcisp.parse_hex(f)
        port = IspPort(clock)
        for stage, percent in stcisp.Flasher(port, time.sleep).flash(image, 8):
            print('recover:', stage, percent)
        store.remove('recover.json')
        port.close()
    except Exception as e:
        print('recover failed:', e)
        clock.uart = link_uart()


def run():
    clock = link.Link(link_uart())
    if store.exists('recover.json'):
        recover(clock)
    bridge = app.App(clock, lambda: IspPort(clock), wifi.Wifi, utc, ntp_sync)
    print('diyclock: running')
    watchdog = machine.WDT(timeout=120000)      # restart if the loop ever hangs
    last = started = time.ticks_ms()
    failures = 0
    on_trial = store.exists('trial.json')
    while True:
        try:
            bridge.step()
            if time.ticks_diff(time.ticks_ms(), last) > 1000:
                last = time.ticks_ms()
                bridge.slow()
                gc.collect()
                if failures:
                    failures -= 1
                if on_trial:
                    age = time.ticks_diff(time.ticks_ms(), started)
                    if age > 30000 and bridge.healthy():
                        store.remove('trial.json')
                        on_trial = False
                        print('diyclock: update accepted')
                    elif age > 80000:
                        machine.reset()                 # boot.py restores the old files
                if bridge.restart_at and time.time() >= bridge.restart_at:
                    machine.reset()
        except Exception as e:                  # Ctrl-C still stops the program
            gc.collect()
            sys.print_exception(e)
            bridge.error = '%s: %s' % (type(e).__name__, e)
            failures += 5
            if failures > 40:
                machine.reset()
        watchdog.feed()
        time.sleep_ms(1)


if __name__ == '__main__':          # importable by hardware tests
    run()
