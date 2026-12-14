"""Opt-in loopback GET adapter: own native socket entirely inside a worker."""
import http.client
import json
import os
import time
from urllib.parse import urlsplit

from gevent import get_hub
from gevent.monkey import get_original
from requests import Response
from requests.adapters import BaseAdapter
from requests.exceptions import ConnectionError, InvalidURL, Timeout
from requests.structures import CaseInsensitiveDict

NativeSocket = get_original('socket', 'socket')
NativeTimeout = get_original('socket', 'timeout')
TraceLock = get_original('_thread', 'allocate_lock')()
ORIGIN = 'http://127.0.0.1:8766'
MAX_BODY = 4 * 1024 * 1024


def native_get(url, headers):
    """No gevent objects or shared sockets enter this native worker."""
    target = urlsplit(url)
    if (target.scheme != 'http' or target.hostname != '127.0.0.1' or target.port != 8766
            or target.username or target.password or target.fragment):
        raise InvalidURL('Native load transport only permits the isolated loopback origin.')
    started = time.perf_counter()
    timings = {}
    connection = http.client.HTTPConnection('127.0.0.1', 8766, timeout=5)
    try:
        # Construct and close the original socket in this same native thread.
        # Avoid patched create_connection/getaddrinfo and any cross-thread gevent socket.
        connection.sock = NativeSocket()
        connection.sock.settimeout(5)
        connection.sock.connect(('127.0.0.1', 8766))
        timings['connect_ms'] = (time.perf_counter() - started) * 1000
        sent = time.perf_counter()
        connection.request('GET', target.path + ('?' + target.query if target.query else ''),
                           headers={**headers, 'Connection': 'close', 'Accept-Encoding': 'identity'})
        timings['send_ms'] = (time.perf_counter() - sent) * 1000
        received = connection.getresponse()
        body = received.read(MAX_BODY + 1)
        if len(body) > MAX_BODY:
            raise ConnectionError('Load response exceeded the bounded read limit.')
        if received.length:
            raise ConnectionError('Load response ended before its declared length.')
        return received.status, dict(received.getheaders()), body
    finally:
        connection.close()
        timings['total_ms'] = (time.perf_counter() - started) * 1000
        trace = os.environ.get('LAB_LOAD_NATIVE_TRACE')
        if trace:
            # Only timings; never cookies, identity, URL parameters or response content.
            with TraceLock, open(trace, 'a', encoding='utf-8') as stream:
                stream.write(json.dumps(timings) + '\n')


class NativeThreadAdapter(BaseAdapter):
    """Keep Locust/Requests sessions, validation and timing; replace only transport."""

    def send(self, request, stream=False, timeout=None, verify=True, cert=None, proxies=None):
        if request.method != 'GET' or stream or request.body or proxies:
            raise InvalidURL('Native load adapter permits bounded direct GET requests only.')
        if not request.url.startswith(ORIGIN + '/'):
            raise InvalidURL('Native load adapter rejects other origins.')
        hub_pool = get_hub().threadpool
        # One worker per possible fixture user; no hidden ten-worker bottleneck.
        hub_pool.maxsize = 50
        try:
            status, headers, body = hub_pool.spawn(native_get, request.url, dict(request.headers)).get()
        except NativeTimeout as exc:
            raise Timeout('Native load transport timed out; no retry.') from exc
        except (OSError, http.client.HTTPException) as exc:
            raise ConnectionError(f'Native load transport failed: {type(exc).__name__}; no retry.') from exc
        response = Response()
        response.status_code = status
        response.headers = CaseInsensitiveDict(headers)
        response._content = body
        response._content_consumed = True
        response.url = request.url
        response.request = request
        response.encoding = 'utf-8'
        return response

    def close(self):
        # Each request already closed its own physical TCP connection in the worker.
        pass
