"""50 distinct preauthenticated sessions; loopback isolated portal reads only."""
import json
import os
from pathlib import Path
import time

from gevent.queue import Empty, Queue
from locust import FastHttpUser, HttpUser, between, task
from locust.exception import StopUser

runtime = Path(os.environ['LAB_LOAD_RUNTIME'])
if os.environ.get('LAB_LOAD_SOCKET_TRACE'):
    from gevent.socket import socket as CooperativeSocket
    original_send = CooperativeSocket.send

    def traced_send(self, data, *args, **kwargs):
        if os.environ.get('LAB_LOAD_FORCE_NONBLOCK') == '1':
            self._sock.setblocking(False)
        native_timeout = self._sock.gettimeout()
        started = time.monotonic()
        try:
            return original_send(self, data, *args, **kwargs)
        finally:
            elapsed = time.monotonic()-started
            if elapsed > 1 or native_timeout != 0.0:
                with open(os.environ['LAB_LOAD_SOCKET_TRACE'], 'a') as stream:
                    stream.write(json.dumps({'elapsed_seconds':elapsed,'native_timeout':native_timeout,'bytes':len(data)})+'\n')

    CooperativeSocket.send = traced_send
metadata = json.loads((runtime / 'study.json').read_text(encoding='utf-8'))
sessions = json.loads((runtime / 'sessions.json').read_text(encoding='utf-8'))
pool = Queue()
for account in sessions:
    pool.put(account)


UserBase = FastHttpUser if os.environ.get('LAB_LOAD_HTTP_CLIENT') == 'fast' else HttpUser
if os.environ.get('LAB_LOAD_HTTP_CLIENT') == 'native-thread':
    from native_transport import NativeThreadAdapter


class PortalReader(UserBase):
    host = 'http://127.0.0.1:8766'
    wait_time = between(1, 3)

    def _get(self, path, **kwargs):
        if isinstance(self, HttpUser) and os.environ.get('LAB_LOAD_CLOSE_CONNECTIONS') == '1':
            # Keep this user's session/cookies, but never reuse a closing socket.
            self.client.get_adapter(self.host).close()
        return self.client.get(path, **kwargs)

    def on_start(self):
        self.account = None
        self.page_index = 0
        self.request_headers = {}
        if isinstance(self, HttpUser):
            self.client.trust_env = False
            if os.environ.get('LAB_LOAD_HTTP_CLIENT') == 'native-thread':
                self.client.mount('http://', NativeThreadAdapter())
                self.client.mount('https://', NativeThreadAdapter())
            if os.environ.get('LAB_LOAD_CLOSE_CONNECTIONS') == '1':
                self.client.headers['Connection'] = 'close'
        if self.host != metadata['origin'] or self.host != 'http://127.0.0.1:8766':
            self.environment.events.request.fire(request_type='GUARD', name='target guard', response_time=0,
                response_length=0, exception=RuntimeError('Only the isolated loopback target is permitted.'), context={})
            raise StopUser('Target must be the isolated loopback portal.')
        with self._get('/__load_identity__', name='target guard', catch_response=True, allow_redirects=False) as response:
            try:
                data = response.json()
                valid = (response.status_code == 200 and data['run_id'] == metadata['run_id']
                         and data['database'] == metadata['database'] and data['dispatch_enabled'] is False)
            except (ValueError, KeyError):
                valid = False
            if not valid:
                response.failure('Wrong/missing isolated load environment.')
                raise StopUser()
        try:
            self.account = pool.get_nowait()
        except Empty:
            self.environment.events.request.fire(request_type='GUARD', name='session pool', response_time=0,
                response_length=0, exception=RuntimeError('At most 50 concurrent users.'), context={})
            raise StopUser('Pool permits at most 50 distinct simultaneous sessions.')
        self.request_headers = {'Cookie': 'hvl_load_session='+self.account['session']}

    @task
    def browse(self):
        section = ('overview', 'devices', 'catalog', 'runs', 'results')[self.page_index % 5]
        self.page_index += 1
        path = f"/projects/{metadata['project_id']}/view/{section}/"
        with self._get(path, name=section, headers=self.request_headers, catch_response=True, allow_redirects=False) as response:
            if (response.status_code != 200 or response.headers.get('X-HVL-Load-Run') != metadata['run_id']
                    or response.headers.get('X-HVL-Load-User') != str(self.account['user_id'])):
                response.failure(f'Invalid portal response: status={response.status_code}, '
                    f'study_match={response.headers.get("X-HVL-Load-Run")==metadata["run_id"]}, '
                    f'user_match={response.headers.get("X-HVL-Load-User")==str(self.account["user_id"])}, '
                    f'transport_error={getattr(response,"error",None)!r}')

    def on_stop(self):
        if self.account is not None:
            pool.put(self.account)
            self.account = None
