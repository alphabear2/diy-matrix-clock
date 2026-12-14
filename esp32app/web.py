"""A very small non-blocking HTTP server: the main loop keeps serving the clock
while browsers connect."""
import json
import select
import socket
import time

LIMIT_BODY = 150000
IN_MEMORY = 3000            # larger bodies go to a file, never into RAM


class Request:
    def __init__(self, method, path, headers, length):
        self.method, self.path, self.headers, self.length = method, path, headers, length
        self.body = b''
        self.upload = None          # file holding a large body, if it was kept

    def json(self):
        return json.loads(self.body.decode('utf-8'))


class Client:
    def __init__(self, conn):
        self.conn = conn
        self.data = bytearray()
        self.since = time.time()
        self.poller = select.poll()
        self.poller.register(conn, select.POLLIN)
        self.request = None
        self.file = None
        self.left = 0               # body bytes still to come (large bodies)


class Server:
    def __init__(self, handler, port=80, keep=None, upload_path='upload.tmp'):
        """keep(request) -> True if a large body may be stored (checked from
        the headers alone); otherwise it is read and thrown away."""
        self.handler, self.keep, self.upload_path = handler, keep, upload_path
        self.sock = socket.socket()
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(socket.getaddrinfo('0.0.0.0', port)[0][-1])
        self.sock.listen(4)
        self.sock.setblocking(False)
        self.clients = []

    def poll(self):
        try:
            conn, _ = self.sock.accept()
            conn.setblocking(False)
            self.clients.append(Client(conn))
        except OSError:
            pass
        for client in list(self.clients):
            if client.poller.poll(0):
                try:
                    chunk = client.conn.recv(512)
                except OSError:
                    chunk = b''
                if not chunk:
                    self._drop(client)
                    continue
                client.since = time.time()
                self._take(client, chunk)
            elif time.time() - client.since > 8 or len(self.clients) > 5:
                self._drop(client)

    def _take(self, client, chunk):
        if client.left:                             # a large body is arriving
            chunk = chunk[:client.left]
            if client.file:
                client.file.write(chunk)
            client.left -= len(chunk)
            if not client.left:
                self._finish_upload(client)
            return
        client.data += chunk
        if client.request is None:
            end = bytes(client.data).find(b'\r\n\r\n')
            if end < 0:
                if len(client.data) > 2000:
                    self._drop(client)
                return
            request = self._head(bytes(client.data[:end]))
            if request is None:
                self._drop(client)
                return
            client.request = request
            client.data = bytearray(client.data[end + 4:])
            if request.length > IN_MEMORY:
                busy = any(c.file for c in self.clients)
                if not busy and self.keep and self.keep(request):
                    client.file = open(self.upload_path, 'wb')
                    request.upload = self.upload_path
                client.left = request.length
                first, client.data = bytes(client.data), bytearray()
                if first:
                    self._take(client, first)
                return
        request = client.request
        if len(client.data) >= request.length:
            request.body = bytes(client.data[:request.length])
            self._answer(client, request)

    def _finish_upload(self, client):
        if client.file:
            client.file.close()
            client.file = None
        self._answer(client, client.request)

    def _head(self, head):
        try:
            lines = head.decode('utf-8').split('\r\n')
            method, path = lines[0].split(' ')[:2]
            headers = {}
            for line in lines[1:]:
                key, _, value = line.partition(':')
                headers[key.strip().lower()] = value.strip()
            length = int(headers.get('content-length', '0'))
        except (ValueError, UnicodeError):
            return None
        if not 0 <= length <= LIMIT_BODY:
            return None
        return Request(method, path.split('?')[0], headers, length)

    def _answer(self, client, request):
        try:
            status, kind, body, extra = self.handler(request)
        except Exception as e:                      # keep the clock served
            print('web:', request.path, repr(e))
            status, kind, body, extra = 400, 'text/plain', 'bad request', {}
        if isinstance(body, str):
            body = body.encode('utf-8')
        head = 'HTTP/1.1 %d X\r\nContent-Type: %s\r\nContent-Length: %d\r\nConnection: close\r\nCache-Control: no-store\r\n' % (
            status, kind, len(body))
        for key in extra:
            head += '%s: %s\r\n' % (key, extra[key])
        conn = client.conn
        try:
            conn.settimeout(3)
            conn.sendall((head + '\r\n').encode())
            view = memoryview(body)
            for i in range(0, len(body), 1024):
                conn.sendall(view[i:i + 1024])
        except OSError:
            pass
        self._drop(client)

    def _drop(self, client):
        if client.file:
            client.file.close()
            client.file = None
        try:
            client.conn.close()
        except OSError:
            pass
        if client in self.clients:
            self.clients.remove(client)
