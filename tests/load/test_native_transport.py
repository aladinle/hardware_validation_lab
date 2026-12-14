"""Controlled transport isolation; synthetic HTTP only, no lab database."""
import json
from pathlib import Path
import sys


def serve():
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    class Handler(BaseHTTPRequestHandler):
        protocol_version = 'HTTP/1.1'

        def do_GET(self):
            if self.path == '/disconnect':
                self.connection.close()
                self.close_connection = True
                return
            body = json.dumps({'cookie_ok': self.headers.get('Cookie') == 'fixture=retained',
                               'peer_port': self.client_address[1]}).encode()
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Connection', 'close')
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass
    class Server(ThreadingHTTPServer):
        request_queue_size = 128
    Server(('127.0.0.1', 8766), Handler).serve_forever()


def check():
    from gevent import monkey
    monkey.patch_all()
    import subprocess
    import time
    import gevent
    import native_transport as transport
    import requests
    from locust.clients import HttpSession
    from locust.event import EventHook

    output = Path(sys.argv[1])
    server = subprocess.Popen([sys.executable, __file__, '--server'],
                              creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    client = requests.Session()
    client.trust_env = False
    try:
        for _ in range(100):
            try:
                if client.get(transport.ORIGIN, timeout=.2).status_code == 200:
                    break
            except requests.RequestException:
                gevent.sleep(.05)
        else:
            raise AssertionError('Synthetic server did not start.')
        original = transport.NativeSocket
        native_sleep = monkey.get_original('time', 'sleep')

        class DelayedSocket(original):
            def sendall(self, data, *args, **kwargs):
                native_sleep(1.2)  # deliberate blocking native call; never deployed
                return super().sendall(data, *args, **kwargs)

        transport.NativeSocket = DelayedSocket
        results = {}
        for name, offload in [('direct_native_on_hub', False), ('native_worker', True)]:
            ticks = []
            running = True
            def heartbeat():
                while running:
                    ticks.append(time.perf_counter())
                    gevent.sleep(.01)
            pulse = gevent.spawn(heartbeat)
            gevent.sleep(.03)
            start = time.perf_counter()
            if offload:
                client.mount('http://', transport.NativeThreadAdapter())
                response = client.get(transport.ORIGIN, timeout=5)
                assert response.status_code == 200
            else:
                assert transport.native_get(transport.ORIGIN, {})[0] == 200
            elapsed = time.perf_counter()-start
            gevent.sleep(.03)
            running = False
            pulse.join()
            gap = max(b-a for a,b in zip(ticks,ticks[1:]))
            results[name] = {'request_seconds': elapsed, 'max_heartbeat_gap_seconds': gap}
        assert results['direct_native_on_hub']['max_heartbeat_gap_seconds'] >= 1
        assert results['native_worker']['max_heartbeat_gap_seconds'] < .2
        assert results['native_worker']['request_seconds'] >= 1.2

        # Actual Locust HttpSession must include the slow native call in its metric.
        events = []
        event = EventHook()
        event.add_listener(lambda **kwargs: events.append(kwargs))
        session = HttpSession(transport.ORIGIN, event, None)
        session.trust_env = False
        session.mount('http://', transport.NativeThreadAdapter())
        session.cookies.set('fixture', 'retained')
        with session.get('/', catch_response=True, allow_redirects=False) as response:
            assert response.json()['cookie_ok']
        assert events[-1]['response_time'] >= 1200 and events[-1]['exception'] is None
        results['locust_delay_metric_ms'] = events[-1]['response_time']
        transport.NativeSocket = original
        ports = set()
        def one():
            with session.get('/', catch_response=True, allow_redirects=False) as response:
                data = response.json()
                assert data['cookie_ok']
                ports.add(data['peer_port'])
        # Separate sessions are used by real users; serial same-session check verifies retention.
        for _ in range(20):
            one()
        assert len(ports) == 20
        def parallel_user():
            local = requests.Session()
            local.trust_env = False
            local.mount('http://', transport.NativeThreadAdapter())
            local.cookies.set('fixture', 'retained')
            try:
                for _ in range(4):
                    assert local.get(transport.ORIGIN, timeout=5).json()['cookie_ok']
            finally:
                local.close()
        tasks = [gevent.spawn(parallel_user) for _ in range(50)]
        gevent.joinall(tasks, raise_error=True, timeout=30)
        assert all(task.ready() for task in tasks)
        before = len(events)
        with session.get('/disconnect', catch_response=True, allow_redirects=False) as response:
            assert response.status_code == 0
        assert len(events) == before+1 and events[-1]['exception'] is not None
        class TimeoutSocket(original):
            def sendall(self, data, *args, **kwargs):
                raise transport.NativeTimeout('controlled native timeout')
        transport.NativeSocket = TimeoutSocket
        before = len(events)
        with session.get('/', catch_response=True) as response:
            assert response.status_code == 0
        assert len(events) == before+1 and events[-1]['exception'] is not None
        transport.NativeSocket = original
        try:
            session.get('http://127.0.0.1:8765/', catch_response=True)
        except requests.exceptions.InvalidURL:
            pass
        else:
            raise AssertionError('Unexpected transport target accepted')
        results.update(cookie_requests=20, distinct_tcp_connections=len(ports),
                       parallel_users=50, parallel_requests=200, native_timeout_reported=True,
                       disconnect_reported=True, other_origin_rejected=True)
        output.write_text(json.dumps(results, indent=2), encoding='utf-8')
        print(json.dumps(results))
    finally:
        transport.NativeSocket = original
        client.close()
        server.terminate()
        server.wait(timeout=10)


if __name__ == '__main__':
    serve() if sys.argv[1] == '--server' else check()
