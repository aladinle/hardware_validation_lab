"""Settings boundaries and actual PostgreSQL pool failure/reuse contracts."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import urllib.error
import urllib.request
from unittest import skipUnless
import uuid

from django.conf import settings
from django.db import DatabaseError, connection, connections, transaction
from django.test import Client, LiveServerTestCase, SimpleTestCase, TransactionTestCase
from django.urls import reverse

from .models import Membership, Role, User
from .test_m2a import Fixture


class PoolSettingsTests(SimpleTestCase):
    def probe(self, module, database='postgres', normal='0', load='0'):
        root = Path(__file__).resolve().parents[2]
        env = {**os.environ, 'PYTHONPATH': str(root/'web'), 'LAB_LOCAL_DEV': '1',
               'LAB_SECRET_KEY': 'settings-probe-only-not-a-runtime-secret-'*2,
               'LAB_DB': database, 'LAB_DB_POOL': normal, 'LAB_LOAD_DB_POOL': load,
               'PGDATABASE': 'hvl_load_012345abcdef', 'PGUSER': 'config-only',
               'PGPASSWORD': 'config-only-not-used', 'PGHOST': '127.0.0.1', 'PGPORT': '55449',
               'LAB_LOAD_TEST': '1', 'LAB_LOAD_RUN': 'config-only',
               'LAB_LOAD_RUNTIME': str(root/'.local/pool-settings-probe')}
        code = '''import importlib,json,sys
from config import settings as base
before=json.dumps(base.DATABASES,sort_keys=True)
module=importlib.import_module(sys.argv[1]); db=module.DATABASES['default']
print(json.dumps({'pool':db.get('OPTIONS',{}).get('pool'),
 'health':db['CONN_HEALTH_CHECKS'],'age':db['CONN_MAX_AGE'],
 'base_unchanged':before==json.dumps(base.DATABASES,sort_keys=True)}))'''
        return subprocess.run([sys.executable, '-c', code, module], env=env, cwd=root,
                              capture_output=True, text=True, timeout=15)

    def test_normal_defaults_and_load_override_are_independent(self):
        cases = [('config.settings', 'postgres', '0', '0', False),
                 ('config.settings', 'sqlite', '0', '0', False),
                 ('config.settings', 'postgres', '1', '0', True),
                 ('config.load_settings', 'postgres', '1', '0', False),
                 ('config.load_settings', 'postgres', '0', '1', True),
                 ('config.load_settings', 'postgres', '1', '1', True)]
        for module, database, normal, load, enabled in cases:
            with self.subTest(module=module, database=database, normal=normal, load=load):
                result = self.probe(module, database, normal, load)
                self.assertEqual(result.returncode, 0, result.stderr)
                config = json.loads(result.stdout)
                self.assertEqual(bool(config['pool']), enabled)
                if enabled:
                    self.assertEqual(config['pool'], {'min_size': 1, 'max_size': 8, 'timeout': 5})
                self.assertEqual(config['health'], enabled)
                self.assertEqual(config['age'], 0)
                self.assertTrue(config['base_unchanged'])

    def test_invalid_flags_and_sqlite_pool_fail_at_settings_load(self):
        for module, database, normal, load in [
            ('config.settings', 'postgres', 'yes', '0'),
            ('config.settings', 'sqlite', '1', '0'),
            ('config.load_settings', 'postgres', '0', 'yes'),
        ]:
            with self.subTest(module=module, database=database, normal=normal, load=load):
                result = self.probe(module, database, normal, load)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn('ImproperlyConfigured', result.stderr)


@skipUnless(connection.vendor == 'postgresql' and connection.settings_dict.get('OPTIONS', {}).get('pool'),
            'Requires explicitly enabled PostgreSQL pool, not SQLite or pool-off evidence.')
class PostgreSQLPoolTests(TransactionTestCase):
    def test_concurrent_rollback_returns_clean_connections(self):
        def worker(_):
            database = connections['default']
            pids = set()
            try:
                for _ in range(5):
                    with database.cursor() as cursor:
                        cursor.execute('SHOW statement_timeout')
                        original = cursor.fetchone()[0]
                    with self.assertRaises(DatabaseError), transaction.atomic():
                        with database.cursor() as cursor:
                            cursor.execute("SET LOCAL statement_timeout = '123ms'")
                            cursor.execute('SELECT 1/0')
                    database.close()
                    with database.cursor() as cursor:
                        cursor.execute("SELECT pg_backend_pid(), current_setting('statement_timeout'), 1")
                        pid, timeout, value = cursor.fetchone()
                        self.assertEqual((timeout, value), (original, 1))
                        self.assertEqual(database.connection.info.transaction_status.name, 'IDLE')
                        pids.add(pid)
                    database.close()
                return pids
            finally:
                database.close()
        connection.close()
        with ThreadPoolExecutor(max_workers=4) as workers:
            pids = set().union(*workers.map(worker, range(4)))
        self.assertLessEqual(len(pids), 8)
        self.assertLessEqual(connection.pool.get_stats()['pool_size'], 8)
        self.assertEqual(connection.pool.get_stats()['requests_waiting'], 0)

    def single_connection_pool(self):
        from django.db.backends.postgresql.base import DatabaseWrapper
        config = deepcopy(connection.settings_dict)
        config['OPTIONS']['pool'] = {'min_size': 1, 'max_size': 1, 'timeout': 1}
        alias = 'pool-fault-' + uuid.uuid4().hex
        first = DatabaseWrapper(config, alias=alias)
        second = DatabaseWrapper(deepcopy(config), alias=alias)
        def cleanup():
            first.close()
            second.close()
            first.close_pool()
        self.addCleanup(cleanup)
        return first, second

    def test_dead_idle_backend_is_replaced_before_checkout(self):
        database, _ = self.single_connection_pool()
        with database.cursor() as cursor:
            cursor.execute('SELECT pg_backend_pid()')
            owned_pid = cursor.fetchone()[0]
        database.close()
        # Terminate only this test's dedicated pool connection, never the server/fixture.
        with connection.cursor() as cursor:
            cursor.execute('SELECT pg_terminate_backend(%s)', [owned_pid])
            self.assertTrue(cursor.fetchone()[0])
        with database.cursor() as cursor:
            cursor.execute('SELECT pg_backend_pid(), 1')
            new_pid, value = cursor.fetchone()
            self.assertNotEqual(new_pid, owned_pid)
            self.assertEqual(value, 1)

    def test_exhaustion_fails_within_timeout_then_recovers(self):
        held, waiting = self.single_connection_pool()
        with held.cursor() as cursor:
            cursor.execute('SELECT 1')
        started = time.monotonic()
        with self.assertRaises(DatabaseError):
            with waiting.cursor():
                self.fail('A second borrower cannot exceed the dedicated one-connection cap.')
        self.assertGreaterEqual(time.monotonic()-started, .8)
        self.assertLess(time.monotonic()-started, 4)
        held.close()
        with waiting.cursor() as cursor:
            cursor.execute('SELECT 1')
            self.assertEqual(cursor.fetchone(), (1,))


@skipUnless(connection.vendor == 'postgresql' and connection.settings_dict.get('OPTIONS', {}).get('pool'),
            'Requires an explicitly enabled PostgreSQL pool.')
class PostgreSQLPoolHTTPTests(Fixture, LiveServerTestCase):
    host = '127.0.0.1'

    def test_fresh_http_threads_reuse_pool_without_crossing_user_or_project_scope(self):
        self.prepare()
        manager = User.objects.create_user(username='pool-http-admin@test.invalid', email='pool-http-admin@test.invalid')
        Membership.objects.create(project=self.project, user=manager, role=Role.ADMIN)
        accounts = []
        for user in [manager, self.engineer, self.operator, self.viewer]:
            client = Client()
            client.force_login(user)
            accounts.append((user.email, client.cookies[settings.SESSION_COOKIE_NAME].value))
        allowed = reverse('section', args=[self.project.pk, 'overview'])
        denied = reverse('section', args=[self.other.pk, 'overview'])
        before = connection.pool.get_stats().get('requests_num', 0)
        connection.close()

        def browse(account):
            email, cookie = account
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            for _ in range(5):
                headers = {'Cookie': settings.SESSION_COOKIE_NAME+'='+cookie, 'Connection': 'close'}
                with opener.open(urllib.request.Request(self.live_server_url+allowed, headers=headers), timeout=5) as response:
                    self.assertEqual(response.status, 200)
                    self.assertIn(f'class="email">{email}</span>', response.read().decode())
                with self.assertRaises(urllib.error.HTTPError) as failed:
                    opener.open(urllib.request.Request(self.live_server_url+denied, headers=headers), timeout=5)
                self.assertEqual(failed.exception.code, 404)
                failed.exception.close()
            return 10

        with ThreadPoolExecutor(max_workers=4) as workers:
            self.assertEqual(sum(workers.map(browse, accounts)), 40)
        stats = connection.pool.get_stats()
        self.assertGreaterEqual(stats['requests_num']-before, 40)
        self.assertLessEqual(stats['pool_size'], 8)
        self.assertEqual(stats['requests_waiting'], 0)
