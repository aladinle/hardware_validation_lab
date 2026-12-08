"""Bounded health checks of one preconfigured literal loopback HTTP endpoint."""
import argparse
from datetime import datetime, timezone
import hashlib
import http.client
import io
import json
from pathlib import Path
import platform
import re
import socket
import sys
import time
from types import SimpleNamespace

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agent.runner import bounded_read, safe_path
from contracts.runner_v1 import strict_json
from contracts.v1 import ContractError, exact_keys


def policy(value):
    exact_keys(value, {'schema_version', 'endpoint_id', 'host', 'port', 'path', 'expected_status',
                       'expected_sha256', 'requests', 'timeout_seconds', 'response_limit_bytes'})
    integers = {'schema_version': (1, 1), 'port': (1, 65535), 'expected_status': (200, 599),
                'requests': (1, 3), 'timeout_seconds': (1, 10), 'response_limit_bytes': (256, 8192)}
    for key, (low, high) in integers.items():
        if type(value[key]) is not int or not low <= value[key] <= high:
            raise ContractError('Network policy exceeds the supported bounds.')
    patterns = {'endpoint_id': r'[a-z0-9][a-z0-9_-]{0,63}', 'path': r'/(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_-]*',
                'expected_sha256': r'[0-9a-f]{64}'}
    for key, pattern in patterns.items():
        if not isinstance(value[key], str) or not re.fullmatch(pattern, value[key]):
            raise ContractError('Network policy contains an unsupported field.')
    if len(value['path']) > 128 or value['host'] not in ('127.0.0.1', '::1'):
        raise ContractError('Only a configured literal loopback HTTP endpoint is supported.')
    return dict(value)


def parse_response(raw):
    header, separator, body = raw.partition(b'\r\n\r\n')
    lines = header.split(b'\r\n')
    if (not separator or not re.fullmatch(rb'HTTP/1\.[01] [2-5][0-9]{2}(?: [\x20-\x7e]*)?', lines[0])
            or any(not re.fullmatch(rb"[!#$%&'*+.^_`|~0-9A-Za-z-]+:[\x09\x20-\x7e]*", line) for line in lines[1:])):
        raise ValueError('Unsupported HTTP framing.')
    # Feed only the bounded capture to the standard HTTP parser. No parser read
    # can reach the socket, decompress content or exceed the receive cap.
    response = http.client.HTTPResponse(SimpleNamespace(makefile=lambda *_: io.BytesIO(raw)), method='GET')
    with response:
        response.begin()
        lengths = response.headers.get_all('Content-Length', [])
        encodings = response.headers.get_all('Content-Encoding', [])
        if (len(lengths) != 1 or not re.fullmatch(r'[0-9]{1,9}', lengths[0])
                or int(lengths[0]) != len(body) or response.headers.get_all('Transfer-Encoding')
                or any(value.lower() != 'identity' for value in encodings)):
            raise ValueError('Require one complete unencoded Content-Length response.')
        content = response.read()
        if len(content) != len(body):
            raise ValueError('Unexpected body on a bodyless response.')
        return response.status, content


def check_network(configuration, *, cancel=lambda: False):
    selected = policy(configuration)
    started = time.monotonic()
    deadline = started + selected['timeout_seconds']
    host = '[' + selected['host'] + ']' if selected['host'] == '::1' else selected['host']
    request = (f"GET {selected['path']} HTTP/1.1\r\nHost: {host}:{selected['port']}\r\n"
               'Connection: close\r\nAccept-Encoding: identity\r\nUser-Agent: HardwareValidationLab-Network/1\r\n\r\n').encode('ascii')
    report = {'schema_version': 1, 'source': 'actual_loopback_http', 'hardware_readiness': 'NOT_EVALUATED',
        'observed_at': datetime.now(timezone.utc).isoformat(), 'platform': platform.system(),
        'python_version': list(sys.version_info[:3]), 'policy': selected,
        'policy_sha256': hashlib.sha256(json.dumps(selected, sort_keys=True, separators=(',', ':')).encode()).hexdigest(),
        'outcome': 'ERROR', 'evaluation_status': 'NOT_EVALUATED', 'cleanup_status': 'COMPLETE',
        'reason': 'CONNECTION_OR_IO_ERROR', 'requests_started': 0, 'requests_completed': 0,
        'sent_bytes': 0, 'received_bytes': 0, 'samples': []}

    def remaining():
        if cancel():
            raise InterruptedError
        left = deadline - time.monotonic()
        if left <= 0:
            raise TimeoutError
        return min(.1, left)

    try:
        for _ in range(selected['requests']):
            remaining()
            report['requests_started'] += 1
            sample_started = time.monotonic()
            family = socket.AF_INET6 if selected['host'] == '::1' else socket.AF_INET
            # Literal addresses and direct sockets bypass DNS, proxies and redirects.
            with socket.socket(family, socket.SOCK_STREAM) as connection:
                connection.settimeout(remaining())
                connection.connect((selected['host'], selected['port']))
                sent = 0
                while sent < len(request):
                    connection.settimeout(remaining())
                    count = connection.send(request[sent:])
                    if count == 0:
                        raise OSError('Socket closed during request.')
                    sent += count
                    report['sent_bytes'] += count
                raw = bytearray()
                while True:
                    connection.settimeout(remaining())
                    capacity = selected['response_limit_bytes'] - len(raw)
                    if capacity == 0:
                        report['reason'] = 'RESPONSE_LIMIT_REACHED'
                        raise ValueError
                    try:
                        chunk = connection.recv(min(1024, capacity))
                    except socket.timeout:
                        continue  # Absolute deadline still advances during trickled replies.
                    if not chunk:
                        break
                    raw.extend(chunk)
                    report['received_bytes'] += len(chunk)
            status, body = parse_response(bytes(raw))
            body_sha = hashlib.sha256(body).hexdigest()
            report['samples'].append({'status': status, 'body_bytes': len(body), 'body_sha256': body_sha,
                'duration_seconds': round(time.monotonic() - sample_started, 6)})
            report['requests_completed'] += 1
            if status != selected['expected_status'] or body_sha != selected['expected_sha256']:
                report.update(outcome='FAIL', evaluation_status='EVALUATED', reason='RESPONSE_MISMATCH')
                break
        else:
            report.update(outcome='PASS', evaluation_status='EVALUATED', reason='RESPONSE_MATCH')
    except (InterruptedError, KeyboardInterrupt):
        report.update(outcome='CANCELLED', reason='CANCELLATION_REQUESTED')
    except TimeoutError:
        report.update(outcome='TIMEOUT', reason='NETWORK_TIMEOUT')
    except (ValueError, http.client.HTTPException):
        if report['reason'] != 'RESPONSE_LIMIT_REACHED':
            report['reason'] = 'UNSUPPORTED_OR_INCOMPLETE_HTTP'
    except OSError:
        pass
    report['duration_seconds'] = round(time.monotonic() - started, 6)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description='Check one configured loopback HTTP endpoint; at most three bounded GET requests.')
    parser.add_argument('--config', required=True)
    parser.add_argument('--cancel-file', help='Optional local signal: existence cancels the check.')
    args = parser.parse_args(argv)
    try:
        selected = strict_json(bounded_read(args.config, 8192))
        cancel_file = safe_path(args.cancel_file) if args.cancel_file else None
        result = check_network(selected, cancel=lambda: cancel_file is not None and cancel_file.exists())
    except (OSError, ValueError, ContractError):
        result = {'schema_version': 1, 'source': 'actual_loopback_http', 'outcome': 'ERROR',
                  'evaluation_status': 'NOT_EVALUATED', 'reason': 'CONFIGURATION_REJECTED'}
    print(json.dumps(result, indent=2))
    return {'PASS': 0, 'FAIL': 1}.get(result['outcome'], 2)


if __name__ == '__main__':
    raise SystemExit(main())
