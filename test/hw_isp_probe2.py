# Run on the ESP32: does the clock restart, and do we hear its bootloader?
import time
import main, link, stcisp
clock = link.Link(main.link_uart())
seqs = []
raw_poll = clock.poll

def status(seconds):
    end = time.time() + seconds
    while time.time() < end:
        n = clock.uart.any()
        if n:
            data = clock.uart.read(n)
            i = data.find(b'\xa5\x5a\x13\x01')
            clock.uart.write(b'') if False else None
            clock.buf = b''
        time.sleep_ms(1)

def next_seq():
    end = time.time() + 20
    while time.time() < end:
        if clock.poll():
            return seqs_of()
        time.sleep_ms(1)

_decode = link.decode
def decode(d):
    seqs.append(d[16])
    return _decode(d)
link.decode = decode

def wait(n):
    end = time.time() + 30
    have = len(seqs)
    while len(seqs) < have + n and time.time() < end:
        clock.poll()
        time.sleep_ms(1)

wait(3)
print('counter before:', seqs)
clock.request_isp()
while not clock.isp_sent:
    clock.poll()
    time.sleep_ms(1)
time.sleep(0.01)
port = main.IspPort(clock)
got = bytearray()
t = time.ticks_ms()
while time.ticks_diff(time.ticks_ms(), t) < 3000:
    port.uart.write(b'\x7f')
    time.sleep_ms(30)
    n = port.uart.any()
    if n:
        got += port.uart.read(n)
print('bytes heard in bootloader mode:', len(got), bytes(got[:24]))
port.close()
clock.buf = b''
del seqs[:]
wait(3)
print('counter after:', seqs)
