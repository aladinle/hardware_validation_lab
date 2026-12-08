"""Durable native launch intents/completions. Unknown restart state never relaunches."""
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import uuid

from agent.runner import safe_path, bounded_read
from agent.process_identity import identity, inspect
from contracts.v1 import ContractError
from scripts.storage_protocol import canonical, execution_assignment, validate_completion


class NativeJournal:
    def __init__(self, root, binding, *, parse_assignment=execution_assignment, check_completion=validate_completion):
        self.parse_assignment, self.check_completion = parse_assignment, check_completion
        self.root = safe_path(root)
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        safe_path(self.root)
        self.db = safe_path(self.root / 'native.sqlite3')
        with self.connect() as db:
            db.executescript('''CREATE TABLE IF NOT EXISTS meta (id INTEGER PRIMARY KEY CHECK(id=1), binding TEXT NOT NULL, journal_id TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS executions (id TEXT PRIMARY KEY, packet TEXT NOT NULL, packet_sha TEXT NOT NULL,
                state TEXT NOT NULL, intents INTEGER NOT NULL DEFAULT 0, owner TEXT, child TEXT, completion TEXT, completion_sha TEXT, ack INTEGER NOT NULL DEFAULT 0, released INTEGER NOT NULL DEFAULT 0);''')
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT * FROM meta WHERE id=1').fetchone()
            if row is None:
                db.execute('INSERT INTO meta VALUES (1,?,?)', (canonical(binding).decode(), str(uuid.uuid4())))
            elif row['binding'] != canonical(binding).decode():
                raise ContractError('Preserve original backend, agent, registration and local directory binding.')
            self.journal_id = db.execute('SELECT journal_id FROM meta WHERE id=1').fetchone()[0]

    @contextmanager
    def connect(self):
        safe_path(self.db)
        db = sqlite3.connect(self.db, timeout=5)
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA synchronous=FULL')
        db.execute('PRAGMA journal_mode=WAL')
        try:
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    @contextmanager
    def locked(self):
        path = safe_path(self.root / 'controller.lock')
        with path.open('a+b') as file:
            if not path.stat().st_size:
                file.write(b'0'); file.flush()
            file.seek(0)
            if os.name == 'nt':
                import msvcrt
                msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
            try:
                yield
            finally:
                file.seek(0)
                if os.name == 'nt':
                    msvcrt.locking(file.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    fcntl.flock(file, fcntl.LOCK_UN)

    def pending(self):
        with self.connect() as db:
            row = db.execute('SELECT * FROM executions WHERE released=0 ORDER BY rowid LIMIT 1').fetchone()
            if row and hashlib.sha256(row['packet'].encode()).hexdigest() != row['packet_sha']:
                raise ContractError('Durable packet checksum changed; do not launch.')
            return row

    def accept(self, packet):
        parsed = self.parse_assignment(packet)
        if parsed.journal_id != self.journal_id:
            raise ContractError('Assignment belongs to another durable journal.')
        raw = canonical(packet).decode()
        sha = hashlib.sha256(raw.encode()).hexdigest()
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            existing = db.execute('SELECT * FROM executions WHERE id=?', (parsed.request.execution_id,)).fetchone()
            if existing:
                if existing['packet_sha'] != sha:
                    raise ContractError('Conflicting assignment replay.')
                return existing
            if db.execute('SELECT count(*) FROM executions').fetchone()[0] >= 1000 or db.execute('SELECT 1 FROM executions WHERE released=0').fetchone():
                raise ContractError('Journal quota or unresolved execution blocks another launch.')
            db.execute('INSERT INTO executions(id,packet,packet_sha,state) VALUES (?,?,?,?)', (parsed.request.execution_id, raw, sha, 'ACCEPTED'))
            return db.execute('SELECT * FROM executions WHERE id=?', (parsed.request.execution_id,)).fetchone()

    def take(self, execution_id):
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT * FROM executions WHERE id=?', (execution_id,)).fetchone()
            if row['completion']:
                return 'COMPLETE'
            me = identity()
            if row['owner'] and json.loads(row['owner']) != me and inspect(json.loads(row['owner'])) in ('ALIVE', 'UNKNOWN'):
                raise ContractError('Original controller is alive or cannot be inspected.')
            if row['intents']:
                return 'UNCERTAIN'
            db.execute('UPDATE executions SET owner=? WHERE id=?', (canonical(me).decode(), execution_id))
            return 'ACCEPTED'

    def intent(self, execution_id):
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT * FROM executions WHERE id=?', (execution_id,)).fetchone()
            if row['intents'] or row['completion']:
                raise ContractError('A recorded launch intent can never be repeated.')
            db.execute("UPDATE executions SET intents=1,state='STARTING' WHERE id=?", (execution_id,))

    def spawned(self, execution_id, process):
        with self.connect() as db:
            db.execute("UPDATE executions SET child=?,state='RUNNING' WHERE id=? AND state='STARTING'", (canonical(identity(process.pid)).decode(), execution_id))

    def complete(self, packet, completion):
        self.check_completion(completion, packet)
        raw = canonical(completion).decode()
        sha = hashlib.sha256(raw.encode()).hexdigest()
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT * FROM executions WHERE id=?', (packet['execution_id'],)).fetchone()
            if row['completion'] and row['completion'] != raw:
                raise ContractError('Original completion is immutable.')
            db.execute("UPDATE executions SET completion=?,completion_sha=?,state='COMPLETE' WHERE id=?", (raw, sha, packet['execution_id']))
        return completion

    def acknowledge(self, execution_id, sha, *, released=False):
        with self.connect() as db:
            row = db.execute('SELECT * FROM executions WHERE id=?', (execution_id,)).fetchone()
            if row['completion_sha'] != sha:
                raise ContractError('Acknowledgement differs from the durable completion.')
            db.execute('UPDATE executions SET ack=1,released=? WHERE id=?', (int(released or row['released']), execution_id))
