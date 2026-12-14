# Run on the ESP32 (mpremote run): everything up to, but not including, erasing.
import time, os
import main, link, stcisp
print('trial pending:', 'trial.json' in os.listdir())
clock = link.Link(main.link_uart())

def wait_status(seconds):
    end = time.time() + seconds
    while time.time() < end:
        if clock.poll():
            return True
        time.sleep_ms(1)
    return False

print('status before:', wait_status(15) and clock.status['temperature'])
clock.request_isp()
end = time.time() + 15
while not clock.isp_sent and time.time() < end:
    clock.poll()
    time.sleep_ms(1)
print('restart command sent:', clock.isp_sent)
time.sleep(0.01)
port = main.IspPort(clock)
f = stcisp.Flasher(port, time.sleep)
try:
    f.connect(3)
    print('bootloader answered: BSL %x, %d Hz' % (f.bsl, f.clock_hz))
    f.handshake()
    print('frequency trimmed to %d Hz, ready to erase (not doing it)' % f.trim_frequency)
    f.disconnect()
except Exception as e:
    print('FAILED:', repr(e))
port.close()
clock.buf = b''
print('clock firmware is back:', wait_status(30) and clock.status['temperature'])
