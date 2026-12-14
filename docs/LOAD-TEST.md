# Portal load review

## Native-send isolation profile, 2026-12-13

Separate continuation authorizes isolating the native Windows send/hub stall and rerunning25/50after stability; no commit. `LAB_LOAD_HTTP_CLIENT=native-thread` uses a small Requests transport adapter, keeping the actual Locust HttpSession, cookie/identity checks and statistics. Each native worker owns one original stdlib socket from creation through response read and close; no gevent socket is transferred across threads. Up to50native workers, five-second socket timeout, fresh TCP, bounded4MiB body, no retry, direct GET only to127.0.0.1:8766. Worker wait and slow operations remain in Locust response time. This is a distinct local measurement profile; it does not prove the underlying Windows driver/filter/runtime cause or browser keep-alive capacity.

After the controlled synthetic transport regression and real isolated-portal smoke/stability checks pass, the upper stages are selected explicitly:

```powershell
$env:LAB_LOAD_HTTP_CLIENT='native-thread'
$env:LAB_LOAD_CLOSE_CONNECTIONS='1'
& .\.local\load-client-venv\Scripts\python tests/load/run_stages.py --upper-only
```

Use the existing preserved isolated database, valid sessions, pooled load server and fresh app birth receipt. The new flag selects25/spawn2/hold600s then50/spawn2/hold600s; all original stop, capacity, latency and hold/gap guards remain. Do not infer completion from plan or change thresholds to qualify a failed stage. Exact evidence and preservation hashes: runtime `send-isolation-current.json`; STATUS records actual outcomes. A new per-request native timing trace includes only connect/send/total timings, while the existing cooperative socket trace/monitor remain enabled. Different transport timings should be reported separately from the earlier Requests profile.

Synthetic regression command, **only while the portal is stopped and8766is free**: `.local/load-client-venv/Scripts/python tests/load/test_native_transport.py <new-private-output.json>`. It temporarily serves synthetic responses on8766without connecting to any database, compares a deliberately blocked hub with native-worker isolation, verifies Locust latency includes the injected delay, checks cookies/fresh connections/parallel users, and confirms disconnect/timeout/other-origin behavior. Default Requests behavior is retained by unsetting LAB_LOAD_HTTP_CLIENT. No additional dependency is needed.

**Completed, uncommitted:** `auto-20261214T055941Z` qualified25/50with7,480/14,991reportedrequests,0failures,604/605s holds,p9579/150ms,p99110/250ms,max214.111/480.969ms,gap2s each. No hub-block reports or native sends over1s (max7.881/12.541ms). Native traces include four in-flight completions after final statistics; reported total22,471=22,396pages+75guards. Final controlled regression passed50parallel users/200requests,20cookie-preserving distinct connections, blocked-send isolation with full slow-request latency, disconnect/timeout failures and target rejection.111prior CSV/HTMLfiles preserved, portal/dependencies unchanged,fixture190jobs/zeroAttempts/zeroleases. Owned app/sampler stopped,8766/8089closed,zero leftover fixture DB connections; PostgreSQL retained. See STATUS/combined report and closeout receipts. No new load or normal-portal rollout without user continuation. Specific Windows driver/filter cause remains unproven.

The isolation follows gevent's [native thread-pool guidance](https://docs.gevent.org/api/gevent.threadpool.html); each worker owns its original socket, obtained through the documented [get_original API](https://docs.gevent.org/api/gevent.monkey.html#gevent.monkey.get_original). No cooperative socket is passed across threads.

## Query/history, metadata batching and optional DB pool, 2026-12-13

User authorized implementing the measured history-query, connection-lifecycle and metadata N+1 improvements. See STATUS for exact source scope, correctness checks and measurements. The current implementation evidence pointer is `.local/load-review-d05a3f4f31cf/optimization-current.json`; before/query-only/pool profiles are separate, and the full uninstrumented sequential run is `auto-20261214T054120Z`. Read actual status before claiming completion. No commit or next milestone is authorized.

The optional database pool is distinct from the load client's HTTP adapter pool. Install its pinned dependency in the **app** virtual environment and opt into the existing isolated server profile:

```powershell
& .\.venv\Scripts\python -m pip install -r requirements-db-pool.txt
$env:LAB_LOAD_DB_POOL='1'
& .\scripts\load-local.ps1 serve
```

Run only with the existing preserved load fixture and valid private sessions. The load settings reject normal databases/remote targets and disable simulator/native dispatch. Record fresh PID birth receipts before invoking the original driver from the client virtual environment with `LAB_LOAD_CLOSE_CONNECTIONS=1`. Do not prepare/recreate the database, reuse old receipts or overwrite earlier stage outputs. This profile sets min1/max8 PostgreSQL connections, acquisition timeout5s, health checks and CONN_MAX_AGE=0; normal portal settings are unchanged. Clear `LAB_LOAD_DB_POOL` and restart the owned isolated app to compare without the pool. Do not blindly reset Git: all earlier uncommitted load-review work must remain.

History fetches now use the canonical live permitted-job IDs as a database subquery, retaining grant revocation semantics without the unused fetch graph. Device policy/version-definition and registered-directory metadata is batched; safety/readiness/lease/quarantine checks remain live.90PostgreSQL regressions and20multithreaded pool rollback/reuse cases passed. The normal server has no diagnostic profiling middleware; detailed SQL instrumentation is confined to ignored private probes. A five-second PostgreSQL activity sampler observes backend counts/waiters during the full run without recording query parameters or session cookies.

Same-day short50-user diagnostics improved p95 from200ms to44ms with zero errors, but only the completed full-user hold/gap evidence can qualify the longer10/25/50stages. These results describe bounded local preauthenticated page reads on a small warm fixture, not normal deployment/browser/login/hardware capacity. Redis, global planner settings, indexes and host security were not changed.

**Actual closeout:** full10qualified1,534requests/0failures,304s hold,p9541ms/p9956ms/max74.452ms/gap2s. The25-user ramp stopped after26.2s on the unchanged latency guard; the gevent monitor captured native socket.send blocked during the identity guard and the existing socket tracer measured10.016s/10.000s despite native timeout0.0. Only five requests flushed to CSV; sustained25is unqualified and50was not started. No retry. PostgreSQL samples showed only3idle connections/no blockers; the recurring older Windows client/runtime stall is separate from measured SQL/connection improvements. Its underlying driver/filter/runtime cause is unproven. All104prior evidence files and fixture190jobs/zeroAttempts/zeroleases were preserved, full-run source hashes unchanged. Owned app and sampler stopped,8766/8089closed,zero leftover fixture connections. Review the combined report before authorizing any new generator diagnosis or rollout of pooling to normal portal settings. No commit.

## Explicit pool closure, 2026-12-11

The user authorized the minimal client change and sequential10/25/50 rerun, without committing. `PortalReader._get` closes the requests adapter pool before each GET when `LAB_LOAD_CLOSE_CONNECTIONS=1`, including the identity-guard-to-first-page transition. Header-only close did not ensure a discarded client socket; the preceding25-user attempt stopped during ramp with RemoteDisconnected. The Session and cookies are retained; permission/study markers, think times and all driver stop/hold/gap rules remain unchanged. No retry hides transport failures. The optional FastHttpUser diagnostic branch is not the profile being validated.

The actual helper passed16timing-controlled synthetic requests over16distinct TCP connections with the same cookie preserved. Controlled timing exposes a mechanism; it does not establish that every earlier error had the same cause. The older Windows native-send stalls remain separately monitored. The full rerun uses:

```powershell
$env:LAB_LOAD_CLOSE_CONNECTIONS='1'
& .\.local\load-client-venv\Scripts\python tests/load/run_stages.py
```

Use the preserved fixture, valid sessions and a freshly recorded loopback app process. Keep `LAB_LOAD_HTTP_CLIENT`, `LAB_LOAD_FORCE_NONBLOCK` and `GEVENT_LOOP` comparison overrides unset. Ten users must qualify for300s before25users/600s and50users/600s start. STATUS records actual outcomes; do not infer completed stages from the plan. Source/regression/preservation receipts are under the runtime's `pool-fix-current.json` pointer. No commit, publication or later milestone is authorized.

**Completed result:** `auto-20261211T171605Z` qualified all three levels with the explicit pool-discard helper.10users:305s hold,1,485requests,0failures,p95160ms/p99250ms;25users:604s,7,340requests,0failures,p95180ms/p99250ms;50users:605s,14,699requests,0failures,p95190ms/p99260ms. Maximum responses272.413/1,593.019/477.095ms; maximum historygap2s each. Total23,524requests, including85guards. No event-loop block warnings or socket sends over1s were recorded in this run. All80old evidence files and fixture190jobs/zeroAttempts/zeroleases were verified unchanged. The owned app was stopped after birth checking and8766/8089 confirmed closed; PostgreSQL/reports retained. No commit was made. Review STATUS and the combined `closeout.json` for exact resource samples, checksums and limits; this does not establish production/browser/login/hardware capacity or a permanent host-runtime fix.

## Automatic continuation, 2026-12-10

### Ten-user interruption diagnosis and bounded repeat

On the user's separate request to diagnose and repeat ten users, the supported gevent loop-blocking monitor captured a reader stopped in `requests -> urllib3 -> http.client -> gevent.socket.send -> native socket.send`. That pauses the generator hub and its CSV history together. `auto-20261211T071406Z` reproduced an 11-second history gap and long-tail requests with zero HTTP errors. Timing the socket wrapper recorded native timeout `0.0` yet send calls around ten seconds. The bundled FastHttpUser comparison (`auto-20261211T072126Z`) also stalled and stopped on the latency guard; reasserting nonblocking mode (`auto-20261211T072302Z`) and the installed libev backend (`auto-20261211T072426Z`) did not remove the gaps. These are failed diagnostics, not additional capacity passes.

Eight short controls using standard Python sockets outside gevent, with/without fixture cookies and portal/identity paths, completed their sends immediately; `native-socket-control.json` records them. They do not rule out intermittent Windows transport/filter behavior. No specific antivirus, Windows driver or gevent defect has been established. No security configuration, dependency or app authentication changes were made. A native faulthandler timer experiment crashed the diagnostic client (exit `0xC0000005`) and was removed; its partial logs are retained, never used as application evidence. An initial trace import error and an early fresh-connection response failure are also preserved as failed setup/diagnostic attempts.

The bounded repeat uses the original requests client with explicit per-user fixture Cookie headers and `Connection: close`. This changes connection reuse only; roles, requested pages, 1–3 second think time, target/user markers and the full-user hold/gap guards remain. Target reads ignore ambient proxies. The profile is recorded as `close_connections: true`, so it must not be presented as a keep-alive browser benchmark. The previous nonblocking-mode diagnostic already used explicit Cookie headers and still stalled; Cookie attachment alone is not the observed mitigation.

```powershell
# After verifying the preserved study, valid sessions, isolated server and fresh birth receipts:
$env:LAB_LOAD_CLOSE_CONNECTIONS='1'
& .\.local\load-client-venv\Scripts\python tests/load/run_stages.py --ten-only
```

`--ten-only` cannot advance to 25/50 users. `--diagnostic` runs only a one-minute ten-user hold and is labeled separately; `--smoke` is two users. Modes are mutually exclusive. The runner enables gevent's [documented event-loop monitor](https://www.gevent.org/configuration.html#gevent._config.Config.monitor_thread), writes socket timing metadata without payload/session keys, and records transport/loop/connection settings plus maximum latency/history gap. Comparison flags `LAB_LOAD_HTTP_CLIENT=fast`, `LAB_LOAD_FORCE_NONBLOCK=1` and `GEVENT_LOOP=libev-cext` are diagnostic options, not proven fixes. Keep them unset for the repeat above. [Locust's HTTP client comparison](https://docs.locust.io/en/stable/increase-performance.html) explains the bundled client alternative; a client switch alone did not resolve this host's stall.

**Qualified repeat:** `auto-20261211T072721Z` completed the fresh-connection ten-user profile: 304s measured full-user hold, 314.906s total, 1,476 requests (1,466 pages + 10 guards), zero failures, p95 200ms / p99 270ms / maximum 382.087ms, average 100.124ms, 4.706 RPS. Maximum history gap was 2s; there were no event-loop block warnings or socket sends over one second. Peak sampled CPU was 38.9%, app working set 84,029,440 bytes. `closeout.json` verifies stage5/original failed10 report hashes and unchanged fixture counts. The recorded app was stopped and both load ports are closed. This is a tested mitigation for one bounded run, not proof that the underlying Windows issue is permanently fixed. 25/50 remain unmeasured and require separate continuation.

The user authorized automatic continuation. The same database and project are retained. `scripts/refresh_load_sessions.py` renews only the fifty fixture sessions, records audit events and checks the unchanged 190 jobs / zero Attempts / zero leases. Renewal uses trusted local `force_login`, so it is not an HTTP password-login measurement. Normal authentication and throttling remain unchanged.

`tests/load/run_stages.py` runs **10 users / spawn1 / hold300s**, then **25 / spawn2 / hold600s**, then **50 / spawn2 / hold600s**. The measured hold is checked from Locust history after reaching the requested user count. Each stage gets separate CSV/history/HTML/resource samples and a summary in a new `auto-<UTC timestamp>` directory; `auto-current.json` points to its status. `--smoke` checks only two users with a five-second required hold. No Locust UI is needed.

Before running, start the existing local PostgreSQL cluster, refresh expired sessions in the preserved database, and start `load-local.ps1 serve`. Capture fresh app PID/birth receipts: `processes-auto.json` has the PowerShell start ticks and `auto-server-process.json` has psutil's `pid` and `created_epoch`. The runner checks birth identity and the target's database/study marker. Never reuse the paused process receipts.

```powershell
& .\.venv\Scripts\python scripts/refresh_load_sessions.py
& .\.local\load-client-venv\Scripts\python tests/load/run_stages.py --smoke
& .\.local\load-client-venv\Scripts\python tests/load/run_stages.py
```

These runner commands require the isolated server and fresh birth receipts above. Any request failure stops progression. Sustained 15-second host CPU above 90%, available RAM below 512 MiB, app working set above 512 MiB or cumulative p95 above 2000ms stops the run, as does a process deadline. These are protective test bounds, not a production SLA. Creating an empty `STOP_AUTO` file in the study runtime requests a stop; remove it only for a separately authorized restart. Reports and data are retained. The runner stops its own Locust child on interruption; the assistant closes the recorded app after collecting evidence.

The manual procedure below remains available as an alternative. Its pause text records the prior checkpoint; STATUS gives the latest state.

**Continuation outcome:** the ten-user run stored in `auto-20261211T070129Z` completed 1,273 requests without HTTP errors (p95 180ms / p99 280ms), but maximum latency was 40.16s and Locust history had gaps up to 30s. The independent resource monitor continued sampling approximately every second; host CPU peaked at 32.1%. Root cause remains unproven. The continuous hold was not qualified and progression stopped before 25/50. `review.json` preserves the analysis; original CSV/HTML/status are unchanged. Stage5 hashes/data counts were verified and the fresh app was stopped; load ports are closed. Next is a bounded generator-blocking diagnostic and a separate ten-user rerun, not a capacity claim or automatic higher-stage retry.

This optional review measures **preauthenticated, read-only HTTP portal traffic** on local Django runserver. It does not measure password-login capacity, rendered-browser performance, uploads/downloads, submit/cancel throughput or hardware execution. Native/simulator dispatch are forced off. M6A is not involved.

The normal lab database is not used. `prepare_load_review.py` exclusively creates a random `hvl_load_<12 hex>` PostgreSQL database on the existing loopback cluster. Explicit load settings reject any other database/host/port and non-opt-in startup. Separate project/artifact/mail locations and cookie names are used. The database/fixtures are preserved; no reset/drop is automated.

Fifty distinct invited fixture users across the four roles have separate authenticated sessions, prepared locally using Django password authentication rather than HTTP login. This deliberately excludes the normal 30-login/IP/10-minute throttle from a post-login capacity test; normal login/throttle code is unchanged. Fixture sessions expire after two hours, unlike normal thirty-minute sessions. If expired, stop and request session refresh; do not treat redirects/login pages as successful reads.

The first dataset has ten simulated offline device records, one approved metadata-only test version and 190 real queued submissions admitted through the existing service for non-Viewer users. There are no fabricated completed results, running workers, Attempts or leases. Results pages are correspondingly limited; this fixture cannot establish large historical-report/download performance. Exact manifest is `.local/load-review-current.json`; private session keys remain in its runtime folder, never Git or logs.

## Current manual steps

The database is prepared; after recording stage5, the user paused until tomorrow. Both load services are now stopped and reports/data preserved. On user continuation, refresh the expired private test sessions in the same database, restart the loopback services and capture new process receipts, then open **http://127.0.0.1:8089/** on this computer. Do not rerun `prepare`, overwrite stage5 reports or start duplicate services.

1. Keep Host **http://127.0.0.1:8766**. Do not use the normal portal port 8765 or the completed phone session address.
2. Set **Number of users 5**, **Spawn rate 1** user/second; start the test.
3. After five active users are reached, hold for **five minutes**. Review Statistics/Charts/Failures. The test cycles Overview, Devices, Catalog, Runs and Results, with a 1–3 second wait between page requests.
4. Stop the test using the UI. Download its CSV data and label it `5-users`; the wrapper also saves `manual_*` CSV/history files in the private runtime folder.
5. Start separate stages **10 users / rate1 / hold5min**, **25 / rate2 / hold10min**, **50 / rate2 / hold10min**. Save each stage separately, resetting statistics between stages if continuing in the same UI. Maximum supported pool is 50 concurrent distinct sessions, not an asserted measured capacity.
6. Check response p95/p99, request rate and unexpected failures per page; ignore the separate target-guard endpoint when evaluating normal page latency. Stop if errors/timeouts increase or the machine saturates. Use Task Manager for app/PostgreSQL/Locust CPU and memory; Locust CSV alone does not contain those server metrics. Do not infer production capacity from this local dev-server/shared-machine run.
7. Tell the assistant the stage/result or share the locally saved report path for analysis. No load level beyond the smoke check has been certified yet.

Each virtual user gets a different session and verifies its own user ID plus study marker on every page. Redirects, wrong database/study markers or another user's identity fail the request. The script refuses other origins and reports configuration failures; it never sends test traffic to the normal portal when Host is changed. More than fifty users exhausts the distinct-session pool and is an invalid test configuration. HTTP mutation and non-loopback sources are denied by the isolated server boundary.

Locust HttpUser makes HTTP requests and maintains cookies; it does not render HTML or automatically load CSS/JavaScript like a real browser. [Locust user model](https://docs.locust.io/en/stable/writing-a-locustfile.html). The UI permits manual load control and CSV export. [Locust configuration](https://docs.locust.io/en/stable/configuration.html).

## Commands for later sessions

Dependencies are isolated from the app venv in `.local/load-client-venv`; `requirements-load.txt` references the frozen optional client lock. The user's existing global Locust installation is unchanged. App dependencies/lock are unchanged.

For the prepared fixture, use separate PowerShell windows if restarting manually:

```powershell
& .\scripts\load-local.ps1 serve
# In another window:
& .\scripts\load-local.ps1 ui
```

Do not run `prepare` again over this study; it refuses an existing pointer. Do not use `.local/lab-local.ps1` to launch the load target because that helper selects the normal database. The load wrapper alone sets isolated settings/database and binds 127.0.0.1:8766; Locust UI binds 127.0.0.1:8089. The UI initially waits, with no automatic 10/25/50-user stages.

After pressing Stop in the UI, end the assistant-launched background processes with:

```powershell
& .\scripts\load-local.ps1 stop
```

This checks the recorded process birth time before stopping only the two owned processes; it preserves PostgreSQL, fixture database and reports. For manually restarted foreground windows, Ctrl+C closes each corresponding process. An outdated PID receipt must not be used to kill unrelated processes. No firewall, trust or privileged service installation is performed.

## Verification and handoff

Recorded manual stage on 2026-12-09: five users, reported 4m43s, 679 requests (674 pages + five guards), zero failures, approximate aggregate p95 180ms/p99 250ms, average 81.41ms, 2.39 requests/sec; Overview p95 250ms. API/CSV/HTML snapshots are preserved in the study runtime. This is the measured duration, not a full five-minute hold. The later ten-user attempt above is measured but unqualified; twenty-five/fifty remain unmeasured. Next: diagnose the generator gaps, then repeat ten users, spawn1/sec, hold five continuous minutes with a separate report.

Actual checks are recorded in STATUS: PostgreSQL load-boundary tests, target identity, five-user/15-second smoke and refusal of the normal portal target. A short smoke validates setup, not sustained five-user or fifty-user capacity. Normal hardware leases/jobs are outside this test database.

Five-minute demo: inspect the study's isolated database and disabled-dispatch marker, run five users, inspect a per-user validated page response and its CSV, then stop. Three exercises: distinguish concurrent users from RPS; explain prepared sessions versus login/throttle testing; explain why a shared-machine dev-server result and an empty completed-results dataset limit production conclusions.
