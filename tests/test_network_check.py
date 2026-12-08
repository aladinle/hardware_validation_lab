"""Actual loopback sockets: bounded traffic, framing, failure and cancellation."""
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import socket
import socketserver
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

from contracts.v1 import ContractError
from scripts.network_check import check_network

BODY = b'local endpoint healthy'


def response(body=BODY, status=200, headers=b''):
    return (f'HTTP/1.1 {status} Test\r\nContent-Length: {len(body)}\r\n'.encode()
            + headers + b'Connection: close\r\n\r\n' + body)


@contextmanager
def endpoint(send, host='127.0.0.1'):
    requests = []
    finished = threading.Event()

    class Handler(socketserver.BaseRequestHandler):
        def handle(self):
            self.request.settimeout(2)
            wire = b''
            try:
                while b'\r\n\r\n' not in wire and len(wire) < 1024:
                    data = self.request.recv(1024 - len(wire))
                    if not data:
                        return
                    wire += data
                requests.append(wire)
                send(self.request, wire, finished)
            except (OSError, TimeoutError):
                pass

    class Server(socketserver.ThreadingTCPServer):
        address_family = socket.AF_INET6 if host == '::1' else socket.AF_INET
        daemon_threads = True
        block_on_close = False

    with Server((host, 0), Handler) as server:
        thread = threading.Thread(target=server.serve_forever, kwargs={'poll_interval': .02}, daemon=True)
        thread.start()
        try:
            yield server.server_address[1], requests
        finally:
            finished.set()
            server.shutdown()
            thread.join(timeout=2)


def configuration(selected_port, **changes):
    return {'schema_version': 1, 'endpoint_id': 'isolated-local-health', 'host': '127.0.0.1', 'port': selected_port,
        'path': '/health/', 'expected_status': 200, 'expected_sha256': hashlib.sha256(BODY).hexdigest(),
        'requests': 3, 'timeout_seconds': 3, 'response_limit_bytes': 4096, **changes}


class NetworkChecks(unittest.TestCase):
    def cli(self, config, *, cancel=False):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'endpoint.json'
            path.write_text(json.dumps(config))
            command = [sys.executable, 'scripts/network_check.py', '--config', str(path)]
            if cancel:
                signal = Path(directory) / 'cancel'
                signal.write_text('cancel')
                command.extend(['--cancel-file', str(signal)])
            process = subprocess.run(command, capture_output=True, timeout=6, cwd=Path(__file__).resolve().parents[1])
            self.assertEqual(process.stderr, b'')
            return process.returncode, json.loads(process.stdout)

    def test_remote_dns_credentials_injection_and_excess_limits_rejected_before_socket(self):
        invalid = [{'host': value} for value in ('localhost', 'example.com', '8.8.8.8', '192.168.1.1',
            '169.254.169.254', '0.0.0.0', '127.0.0.2', '::', '::ffff:127.0.0.1', 'user@127.0.0.1')]
        invalid += [{'path': value} for value in ('//other/', '/health/?token=secret', '/a/../b', '/a\r\nInjected: yes', 'http://127.0.0.1/')]
        invalid += [{'requests': 4}, {'requests': True}, {'timeout_seconds': 11}, {'response_limit_bytes': 8193},
                    {'port': 0}, {'port': True}, {'expected_sha256': 'g' * 64}, {'token': 'secret'}]
        with patch('scripts.network_check.socket.socket') as connect:
            for changes in invalid:
                with self.subTest(changes=changes), self.assertRaises(ContractError):
                    check_network(configuration(8765, **changes))
            connect.assert_not_called()

    def test_three_actual_gets_use_no_dns_proxies_credentials_or_response_body_logging(self):
        with endpoint(lambda connection, *_: connection.sendall(response())) as (port, requests):
            with patch('socket.getaddrinfo', side_effect=AssertionError('DNS must not be used')):
                result = check_network(configuration(port))
        self.assertEqual(result['outcome'], 'PASS')
        self.assertEqual(result['requests_started'], 3)
        self.assertEqual(result['requests_completed'], 3)
        self.assertEqual(result['sent_bytes'], sum(len(wire) for wire in requests))
        self.assertEqual(result['received_bytes'], 3 * len(response()))
        self.assertEqual(len(requests), 3)
        for wire in requests:
            self.assertTrue(wire.startswith(b'GET /health/ HTTP/1.1\r\n'))
            self.assertNotIn(b'Authorization:', wire)
            self.assertNotIn(b'Cookie:', wire)
        self.assertNotIn(BODY.decode(), json.dumps(result))
        self.assertEqual(result['hardware_readiness'], 'NOT_EVALUATED')

    def test_assertion_failure_preserved_as_fail_exit_one_and_stops_remaining_requests(self):
        with endpoint(lambda connection, *_: connection.sendall(response(b'changed'))) as (port, requests):
            code, result = self.cli(configuration(port))
        self.assertEqual((code, result['outcome'], result['evaluation_status']), (1, 'FAIL', 'EVALUATED'))
        self.assertEqual(len(requests), 1)

    @unittest.skipUnless(socket.has_ipv6, 'IPv6 sockets unavailable.')
    def test_actual_ipv6_loopback_uses_bracketed_host_header(self):
        try:
            with socket.socket(socket.AF_INET6) as probe:
                probe.bind(('::1', 0))
        except OSError:
            self.skipTest('IPv6 loopback unavailable on this host.')
        with endpoint(lambda connection, *_: connection.sendall(response()), host='::1') as (port, requests):
            result = check_network(configuration(port, host='::1', requests=1))
        self.assertEqual(result['outcome'], 'PASS')
        self.assertIn(f'Host: [::1]:{port}\r\n'.encode(), requests[0])

    def test_redirect_is_measured_failure_and_never_followed(self):
        with endpoint(lambda connection, *_: connection.sendall(response(b'', 302, b'Location: http://8.8.8.8/\r\n'))) as (port, requests):
            result = check_network(configuration(port))
        self.assertEqual(result['outcome'], 'FAIL')
        self.assertEqual(result['samples'][0]['status'], 302)
        self.assertEqual(len(requests), 1)

    def test_oversized_headers_or_body_close_at_receive_bound(self):
        for data in (response(headers=b'Large: ' + b'x' * 500 + b'\r\n'), response(b'x' * 500)):
            with self.subTest(data=data[:20]):
                with endpoint(lambda connection, *_: connection.sendall(data)) as (port, _):
                    result = check_network(configuration(port, response_limit_bytes=256))
                self.assertEqual(result['outcome'], 'ERROR')
                self.assertEqual(result['reason'], 'RESPONSE_LIMIT_REACHED')
                self.assertEqual(result['received_bytes'], 256)

    def test_incomplete_ambiguous_encoded_or_malformed_http_never_passes(self):
        invalid = [b'HTTP/1.1 200 OK\r\nContent-Length: 30\r\n\r\nshort',
            response(headers=b'Content-Length: 22\r\n'), response(headers=b'Transfer-Encoding: chunked\r\n'),
            response(headers=b'Content-Encoding: gzip\r\n'), response(headers=b' folded header\r\n'),
            b'not HTTP\r\n\r\n', b'HTTP/1.1 200 OK\r\n\r\n' + BODY, response(status=204), response(status=304)]
        for data in invalid:
            with self.subTest(data=data[:55]):
                with endpoint(lambda connection, *_: connection.sendall(data)) as (port, _):
                    result = check_network(configuration(port))
                self.assertEqual((result['outcome'], result['evaluation_status']), ('ERROR', 'NOT_EVALUATED'))

    def test_trickled_response_obeys_absolute_deadline(self):
        def trickle(connection, wire, finished):
            while not finished.wait(.04):
                connection.sendall(b'x')
        with endpoint(trickle) as (port, _):
            result = check_network(configuration(port, timeout_seconds=1))
        self.assertEqual(result['outcome'], 'TIMEOUT')
        self.assertLess(result['duration_seconds'], 1.8)
        self.assertLess(result['received_bytes'], 256)

    def test_actual_inflight_cancellation_closes_socket(self):
        requested, peer_closed = threading.Event(), threading.Event()

        def wait_for_cancel(connection, wire, finished):
            requested.set()
            if connection.recv(1) == b'':
                peer_closed.set()
        with endpoint(wait_for_cancel) as (port, _):
            result = check_network(configuration(port), cancel=requested.is_set)
            self.assertTrue(peer_closed.wait(1))
        self.assertEqual((result['outcome'], result['cleanup_status']), ('CANCELLED', 'COMPLETE'))
        self.assertLess(result['duration_seconds'], 1)

    def test_cancel_file_before_start_sends_no_request_and_exits_two(self):
        with endpoint(lambda connection, *_: connection.sendall(response())) as (port, requests):
            code, result = self.cli(configuration(port), cancel=True)
        self.assertEqual((code, result['outcome'], result['requests_started']), (2, 'CANCELLED', 0))
        self.assertEqual(requests, [])

    def test_connection_refusal_and_invalid_config_are_errors_not_assertion_failures(self):
        with socket.socket() as reserved:
            reserved.bind(('127.0.0.1', 0))  # No listener; retain the port to prevent reuse.
            result = check_network(configuration(reserved.getsockname()[1]))
        self.assertIn(result['outcome'], ('ERROR', 'TIMEOUT'))
        self.assertEqual(result['evaluation_status'], 'NOT_EVALUATED')
        self.assertEqual(result['sent_bytes'], 0)
        code, rejected = self.cli(configuration(8765, host='example.com'))
        self.assertEqual((code, rejected['reason']), (2, 'CONFIGURATION_REJECTED'))


if __name__ == '__main__':
    unittest.main()
