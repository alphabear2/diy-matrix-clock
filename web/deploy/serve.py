#!/usr/bin/env python3
"""Serves exactly one page, the DIY Clock emulator, under /DIYClock_emulator."""
import http.server, pathlib

PAGE = pathlib.Path(__file__).with_name('index.html')
PATH = '/DIYClock_emulator'

class Handler(http.server.BaseHTTPRequestHandler):
    server_version = 'clock'
    sys_version = ''
    timeout = 20

    def do_GET(self, body=True):
        if self.path.split('?')[0].rstrip('/') != PATH:
            self.send_error(404)
            return
        data = PAGE.read_bytes()
        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-cache')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.end_headers()
        if body:
            self.wfile.write(data)

    def do_HEAD(self):
        self.do_GET(body=False)

http.server.ThreadingHTTPServer(('0.0.0.0', 8766), Handler).serve_forever()
