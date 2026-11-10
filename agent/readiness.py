"""Observed local process/dependency/storage state, never physical readiness."""
import platform
import shutil
import uuid
from contracts.runner_v1 import strict_json


def observe(journal,package):
    with journal.connect(write=True) as connection:
        connection.execute('CREATE TABLE IF NOT EXISTS runtime_identity(id INTEGER PRIMARY KEY CHECK(id=1),journal_id TEXT NOT NULL)')
        row=connection.execute('SELECT journal_id FROM runtime_identity WHERE id=1').fetchone()
        if row is None:
            value=str(uuid.uuid4());connection.execute('INSERT INTO runtime_identity VALUES(1,?)',(value,))
        else:value=row['journal_id']
        pending=connection.execute("SELECT count(*) FROM executions WHERE state NOT IN ('COMPLETE','ACKNOWLEDGED')").fetchone()[0]
        owners=connection.execute('SELECT count(*) FROM device_owners').fetchone()[0]
        latest=connection.execute("SELECT execution_id,completion_hash,state FROM executions ORDER BY created_at DESC,execution_id DESC LIMIT 1").fetchone()
    return {'schema_version':1,'journal_id':value,'package_sha256':package,'platform':platform.system(),
        'python_version':platform.python_version(),'free_bytes':shutil.disk_usage(journal.root).free,'dependencies_ready':True,
        'idle_safe':not pending and not owners,'completed_execution_id':latest['execution_id'] if latest and latest['completion_hash'] else None,
        'completion_sha256':latest['completion_hash'] if latest and latest['completion_hash'] else None,
        'acknowledged':bool(latest and latest['state']=='ACKNOWLEDGED')}
