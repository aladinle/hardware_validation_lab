# PostgreSQL pool for the normal portal

The portal can use Django's native psycopg connection pool with `LAB_DB_POOL=1`.
The default is `0`. SQLite remains a quick-start option with pooling off; enabling
the pool with SQLite or setting either pool flag to anything except `0`/`1`
raises a settings error. No migration or authentication change is needed.

The configuration is shared with the isolated load profile: minimum one,
maximum eight physical PostgreSQL connections **per process**, five-second
acquisition timeout, health checks at checkout and `CONN_MAX_AGE=0`. Closing
a Django request connection returns its physical connection to the pool.
An exhausted pool reports an error after its acquisition timeout; work is not
silently retried. This timeout bounds waiting for a pool slot, not SQL execution
or the complete HTTP request.

The pool is lazy: importing settings does not open connections. Install the
already pinned optional dependency in the **app** virtual environment:

```powershell
& .\.venv\Scripts\python -m pip install -r requirements-db-pool.txt
& .\.venv\Scripts\python -m pip check
```

Use the same existing PostgreSQL credentials and `LAB_SECRET_KEY` as your portal.
Do not generate a new secret, prepare another load fixture, or run bootstrap to
enable pooling. `.env.example` is documentation; helpers do not load it.

```powershell
# Set the existing PG* credentials privately, as in the normal PostgreSQL setup.
$env:LAB_DB='postgres'
$env:LAB_DB_POOL='1'
& .\scripts\lab.ps1 -Action check
& .\scripts\lab.ps1 -Action run
```

For this workstation's existing private PostgreSQL wrapper, the equivalent is
`$env:LAB_DB_POOL='1'; & .\.local\lab-local.ps1 serve`. Restart only the owned
portal after recording/checking its process identity; keep PostgreSQL, agents,
secrets, existing sessions and evidence. Do not alter Windows machine/user
environment settings. Setting an environment variable in a shell cannot change
the environment of a process that is already running.

The isolated profile always applies `LAB_LOAD_DB_POOL` independently: normal
portal flag `1` with load flag `0` leaves the load pool off, and normal flag `0`
with load flag `1` enables it. Importing load settings does not mutate base settings.

## Connection budget and verification

Each process has its own pool. Two portal processes can use up to sixteen DB
connections, in addition to scheduler/agent/migration/monitoring connections.
Keep the pool flag scoped to the intended portal process and check PostgreSQL's
connection limit before increasing process counts. The eight-connection ceiling
is inherited from the measured local profile; it is not a production sizing claim.

Check `/ready/` for DB readiness and `/login/` for the normal portal. The pool
changes connection lifecycle; hardware readiness and successful execution still
require their existing independent checks. Inspect pool statistics in a private
same-process probe with `connection.pool.get_stats()`: `pool_size` must stay at
or below eight, `requests_waiting` indicates current borrowers waiting, and
`requests_errors` records acquisition failures. A separate management command
has its own pool and cannot report the running portal's pool statistics.

On a dedicated test database with the optional dependency installed, run:

```powershell
$env:LAB_DB_POOL='1'
& .\.venv\Scripts\python web/manage.py test lab.test_database_pool
```

Never use production as a test target. The recorded review additionally guards
every application connection by its freshly created test-database name, checks
system/migration consistency, and removes only its owned test database afterward.
Tests cover settings boundaries, concurrent rollback/reborrow, terminating only
a test-owned idle backend, pool exhaustion/recovery, and real fresh-connection
IPv4 HTTP requests for four users/projects. Live HTTP uses `127.0.0.1` explicitly;
the review retained an initial localhost timeout and diagnostic thread stacks
showing native socket I/O while pool slots remained free. No specific host
driver/filter cause is claimed or changed.

## Rollback

Stop only the owned portal, set `$env:LAB_DB_POOL='0'` and start that portal again
with its existing credentials/secret. No dependency uninstall, migration, data
restore or PostgreSQL restart is needed. Recheck `/ready/` and `/login/`.

This is a local portal configuration and failure-recovery gate. Earlier native
load-generator 25/50-user results remain evidence for their original isolated
profile, not a newly measured capacity result for this portal configuration.
Hosting, TLS/public exposure, MFA/OIDC, production process counts, large histories,
password-login load and hardware workload capacity require separate review.

The implementation follows [Django's PostgreSQL pool configuration](https://docs.djangoproject.com/en/5.2/ref/databases/#connection-pool)
and [psycopg's pool lifecycle documentation](https://www.psycopg.org/psycopg3/docs/advanced/pool.html).

Five-minute demo: show the normal flag and independent load flag, run the pool
regressions on a dedicated database, inspect the recorded HTTP/rollback/dead-backend
and timeout receipts, then demonstrate pool-off rollback without changing data.
Three exercises: explain why request close returns a physical connection; calculate
the budget for multiple portal processes; distinguish a pool acquisition timeout
from a SQL timeout or native socket stall.
