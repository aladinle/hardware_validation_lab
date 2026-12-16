# Normal portal DB pool — pushed and activated locally

**2026-12-15 (America/Los_Angeles), user-authorized push and activation.** Normal-pool commit `e964658` was pushed to GitHub `origin/main` and its remote hash verified. The existing workspace PostgreSQL cluster was stopped; it was started on127.0.0.1:55449 using the existing data directory. No database creation/reset, bootstrap or migration was performed. The normal portal is now running on [local login](http://127.0.0.1:8765/login/) with `LAB_DB_POOL=1`, `hardware_lab_local` and its existing credentials/secret. This supersedes older inactive/no-activation checkpoints below.

**Actual live verification:** `/ready/` returned200/ready across20serial fresh-HTTP-connection GETs; `/login/` returned200with the CSRF form. Responses had no isolated-load marker. PostgreSQL activity filtered by this portal's unique application tag showed the same physical backend IDs reused across requests, with two observed connections under the configured maximum8. Normal database job/attempt/lease/audit/session counts were identical before and after verification. These anonymous readiness/form reads do not constitute a password-login test, authenticated user review, load test or hardware execution. Native dispatch flags are off and no agent/scheduler was started. The prior99pool-on and95executed/4skipped pool-off regressions remain their original evidence, not rerun during activation.

**Runtime handoff:** `.local/pool-activation-current.json` points to `pool-activation-20261216T062412Z` (UTC name). It retains original private helper backup/hash, normal DB baseline, launcher/portal/PostgreSQL PID birth receipts, stdout/stderr logs, tagged-backend observations, activation result and final Git/preservation receipt. The owned loopback portal and PostgreSQL are intentionally left running for the user. Old stopped test-process receipts must not be reused. No global environment, firewall, TLS, service-install or privileged host configuration was changed.

**Startup/rollback:** the private `.local/lab-local.ps1` now defaults `LAB_DB_POOL=1` for `serve` only when no explicit value exists. Setting an explicit0still disables pooling on the next owned portal startup. Existing manage/test/poll actions are not given a new implicit pool default. The reviewed source helper and optional dependency pin are unchanged. Stop only the recorded live portal after matching birth identity before restarting; use [DB-POOL.md](DB-POOL.md), existing secrets and existing PG data, without bootstrap or restore.

**Scope/next exact action:** published code plus activation bookkeeping; runtime changes are confined to the private helper and two existing local services. The next separately chosen step is deployment preparation (hosting/TLS/secrets/backup/monitoring), not automatic public exposure or M6A. Five-minute demo: open login, inspect ready responses and tagged physical-connection reuse, compare before/after normal DB counts, then explain the explicit0rollback. Three exercises: distinguish a fresh HTTP socket from a reused PostgreSQL backend; explain the per-process eight-connection budget; explain why readiness/form checks cannot establish authenticated production or hardware capacity.

---

# Normal-portal PostgreSQL pool — reviewed for local merge

**Local merge authorization, 2026-12-13:** user requested committing and merging the reviewed `features/portal-db-pool` snapshot into local `main`. The10files comprise normal/shared/load pool settings, pool regressions, optional dependency comment, environment example, README and three workflow/setup documents. Repository Ruff, dependency consistency and whitespace checks were rechecked. The99pool-on and95executed/4skipped pool-off PostgreSQL results below remain prior verified evidence; no unnecessary test rerun or new capacity claim. The final commit/tree and clean-main check are recorded in private `merge-git-receipt.json` under `.local/portal-pool-review-current.json`. The authorization covers local Git only; no push, portal activation/restart, load test, hosting or next milestone is included. Next is user choice to push and/or activate the reviewed pool flag using DB-POOL.md. Earlier uncommitted/review-stop statements below describe the implementation checkpoint before this authorization.

**2026-12-13 (America/Los_Angeles).** After the user-requested local merge and GitHub push of `bd9d21d`, the user asked to proceed to the next recommended step. Scope is normal-portal pool configuration and verification before deployment preparation, not M6A or public hosting. Work is on `features/portal-db-pool`, uncommitted. `main`/the prior published commit remain unchanged. This section supersedes earlier statements that pool support exists only in the isolated load settings.

**Implementation:** normal `config.settings` applies opt-in `LAB_DB_POOL=1`; default `0` keeps pooling off. A shared `config.database_pool.configure_pool` deep-copies settings, retains the measured min1/max8 connections per process, five-second acquisition timeout, health checks and CONN_MAX_AGE0. Invalid flag values and SQLite+pool fail at settings load. `config.load_settings` independently applies `LAB_LOAD_DB_POOL`, so a normal flag does not accidentally enable the load pool, and importing load settings cannot mutate normal settings. Optional requirements-db-pool.txt is reused without a version/install change. `.env.example`, README and [DB-POOL.md](DB-POOL.md) explain opt-in, per-process budgeting, same-process metrics, setup and rollback. No models/migrations/auth/dispatch behavior was changed.

**Actual checks:** final pool-on suite passed99tests in41.712s, including the new40real HTTP requests over127.0.0.1 across four distinct roles/sessions, user identity assertions, foreign-project404denials and pooled request-thread reuse. The pool-off suite had99total cases:95executed successfully and4pool-specific cases explicitly skipped. Both runs passed Django system checks and migration drift. Repository Ruff, pip check and whitespace checks passed. Other new contracts: nine settings-boundary scenarios in subprocesses;20intentional failed transactions across four threads followed by clean reborrow/original SET LOCAL timeout; replacement of only a test-owned terminated idle backend; a dedicated max-one pool that reports acquisition timeout and recovers after the held slot is released. Native pool health/timeout behavior was exercised against actual PostgreSQL, not mocks/SQLite.

**Isolation and receipts:** `.local/portal-pool-review-current.json` points to `portal-pool-review-20261214T070326Z`. The private runner creates uniquely named `hvl_pool_tests_*` databases and rejects every ordinary Django application connection whose physical database name differs from the fresh test name. Control connections only inspect/create/remove the dedicated test DB. Final on/off databases `hvl_pool_tests_29ed24bf2b08` / `hvl_pool_tests_6f13ade62495` were verified removed. Earlier targeted/failed diagnostic databases were also removed and their logs retained. Exact labels include `lab.test_database_pool`, `lab.test_portal_performance`, `lab.test_portal_simulator`, `lab.test_m2a.M2ATests`, `lab.test_evidence.EvidenceTests`, `lab.tests`, `lab.test_load_review`. The normal user database and preserved load fixture were not test targets; no sessions were refreshed or real jobs executed.

**HTTP diagnostic limitation:** the initial LiveServer default `localhost` trial timed out. An unchanged diagnostic repeat passed but was slow; snapshots captured native client/server socket I/O while the pool had free connections and zero waiting borrowers. The test now binds/requests the project's explicitIPv4loopback127.0.0.1without changing the five-second HTTP timeout. Standalone IPv4 validation passed in2.213s and final combined validation passed. This is an endpoint/test-fixture adjustment, not proof of a DNS/driver/filter cause or a fix for the older host-native socket fault. No Windows/network/security settings changed, no retry or relaxed failure criteria were added.

**Current runtime/limits:** no normal portal, agent or PostgreSQL service was started/restarted by this step, and the flag has not been injected into an already running process. Real HTTP verification used temporary owned test servers and fresh test databases. This completes reviewable configuration and recovery correctness; earlier25/50load results remain the earlier isolated-profile evidence. No new capacity, browser/password-login load, large-history, hardware or production claim. Pool waiting timeout is not a SQL/request timeout. A future deployment must budget eight connections per enabled portal process plus other clients; the current fixed ceiling is not production sizing.

**Final preservation:**137preexisting CSV/HTMLreports match their before hashes. All seven dedicated test/diagnostic databases are removed, with zero remaining backends. Preserved load fixture remains190jobs/zeroAttempts/zeroleases.8765/8766/8089are closed, matching the observed inactive portal state; PostgreSQL/data retained. HEAD remainsbd9d21d and no commit/push occurred. `closeout.json` retains the failed initial HTTP receipt alongside all passing final receipts instead of replacing it.

**Changed files/next exact action:** `.env.example`, README, requirements-db-pool.txt, normal/load settings, new database_pool.py and test_database_pool.py, DB-POOL.md, AGENTS and STATUS. Review this feature, then authorize commit/merge and activation for an owned normal portal process; use the same existing secret/PG credentials and no bootstrap/reset. Hosting/TLS/secrets/backup/monitoring preparation is the next separate step. Five-minute demo: show normal/load flag independence, inspect final99/95+4receipts and40HTTP assertions, demonstrate dedicated rollback/dead-backend/timeout tests and the pool-off restart instructions. Three exercises: distinguish request close from physical DB close; calculate a multi-process connection budget; distinguish pool acquisition timeout, SQL latency and native socket I/O stalls.

---

# Local merge review — portal performance and isolated load tooling

**2026-12-13 (America/Los_Angeles).** User requested committing and merging the current `features/portal-load-review` snapshot into local `main`. Earlier no-commit instructions remain historical; this authorization covers the existing load fixture/client/driver, history and metadata N+1 improvements, optional isolated PostgreSQL pool, native-thread transport, tests and documentation. No remote push, deployment, new load stage or milestone advance is included.

**Merge validation:**93tests passed on real PostgreSQL in the newly named `hvl_merge_tests_9f6ba3a83d71` database, then that test database was verified removed. Test labels: `lab.test_portal_performance`, `lab.test_portal_simulator`, `lab.test_m2a.M2ATests`, `lab.test_evidence.EvidenceTests`, `lab.tests`, `lab.test_load_review`. Django system checks and migration drift passed; repository Ruff, whitespace checks and pip dependency consistency in both app/client virtual environments passed. The final synthetic native-transport regression passed50parallel users/200requests,20cookie-preserving distinct TCP connections, disconnect/timeout reporting and other-origin rejection. Injected1.2s send produced1.228s direct-hub gap versus26.9ms worker gap, while Locust still reported1,214ms. These synthetic checks used no lab database. Sustained25/50results below are preserved prior evidence, not relabelled as rerun during merge.

**Receipts and scope:** `.local/merge-review-current.json` points to `merge-review-20261214T062842Z`, with exact regression logs/results, native regression receipt and final Git receipt. Source changes are the three portal query/metadata modules, opt-in load settings/URLs/boundary, preparation/session/PowerShell helpers, pinned optional load/pool dependencies, four load client/driver/regression files, three Django regression modules, and AGENTS/STATUS/LOAD-TEST. Runtime databases, passwords, sessions, reports, artifacts, private probes and virtual environments remain ignored/outside the commit. The local merge uses fast-forward because feature/main began at8b1681d. Exact resulting commit/tree are recorded after Git verification in the private merge receipt.

**Next exact action/limits:** review the resulting local main commit. No additional benchmark or rollout starts automatically. Normal portal DB pooling remains off; production hosting/browser/login/write/hardware capacity is unmeasured, and the original native Windows driver/filter cause is not proven. Deployment preparation or M6A requires a separate continuation. Five-minute demo: inspect the merged files,93-test receipt and native transport regression, then compare original25/50HTML/CSV hold/gap evidence. Three exercises: explain live permission subqueries, distinguish HTTP connections from DB pooling, and explain why native-worker isolation must retain slow-request latency/failures.

---

# Native-send isolation and 25/50 rerun — qualified before merge

**2026-12-13 (America/Los_Angeles).** User authorized isolating the recurring load-client native socket.send interruption, then rerunning25and50users only after stability validation; no commit. Portal/application/query/auth/pool/dependency/host settings remain as at the preceding closeout. Current private evidence pointer `.local/load-review-d05a3f4f31cf/send-isolation-current.json` → `send-isolation-20261214T055219Z`. All111existing CSV/HTML reports and279project source/doc files were hashed before work.

**Established boundary:** prior gevent monitor stacks show the single cooperative hub thread blocked in native socket.send while sending the identity guard, with10s native-send timings despite native timeout0.0. PostgreSQL samples were idle/no blockers. This identifies the blocking call and its effect on the generator, not a specific Windows filter/driver/runtime defect. Prior forced nonblocking, loop backend and fast HTTP diagnostics did not resolve it. Do not repeat those experiments or treat SQL/cache changes as a fix for this separate client interruption.

**Minimal opt-in isolation:** `tests/load/native_transport.py` provides a Requests BaseAdapter mounted only when `LAB_LOAD_HTTP_CLIENT=native-thread`. It sends the complete HTTP operation in the existing gevent native thread pool (maximum50workers), with an original stdlib socket created/read/closed in that same worker. No gevent socket crosses threads. It permits only direct bounded GETs to127.0.0.1:8766, requests identity encoding, closes every TCP connection and sets a five-second socket-operation timeout. No retry. Requests/Locust sessions, preauthenticated cookies, original guard/page sequence, per-user markers, wait times and metrics remain; acquisition/worker/HTTP time is included in the Locust response metric. This is a separately named measurement profile, not an assertion that Requests keep-alive or every host issue is repaired. The default Requests profile remains available and unchanged.

**Controlled proof:** synthetic server only, no lab database. An injected1.2s blocking native send on the hub initially caused1.232s maximum heartbeat gap; moving the same complete request to a worker reduced the gap to24ms while Locust still recorded1,214ms response latency. Final expanded regression after the portal stopped passed: direct gap1.207s, worker gap23.675ms, Locust response metric1,215ms;20serial requests retained the cookie over20distinct TCP connections;50parallel users completed200requests. Disconnect and native timeout were each reported as failed Locust requests, and other-origin access was rejected before transport. The controlled negative cases intentionally emit exception traces in the retained log; they are expected assertions, not portal load failures. This demonstrates isolation without suppressing latency/errors; the injected stall is not a captured natural Windows fault. `tests/load/test_native_transport.py` records the reproducible regression. No database was used by this synthetic server.

**Real fixture qualification:** PostgreSQL was already accepting55449; a redundant start attempt was refused by the existing process/log lock, with no restart/data reset. All50existing sessions were privately verified valid for at least5,223s; no session refresh was needed. Started only the isolated pooled portal, captured fresh listener and launcher PID births. First smoke failed before requests due to lazy sibling-module import after Locust restored sys.path; moved the optional import to locustfile import time. Failed output is retained in `auto-20261214T055553Z`. Corrected smoke `auto-20261214T055656Z` qualified14requests/0errors/8s full-user hold.10-user stability `auto-20261214T055757Z`:366requests/0errors/65s full-user hold,p9571ms/p9993ms,max103.043ms,gap2s. It is a one-minute diagnostic, not a five-minute ten-user qualification.

**Sustained plan:** `tests/load/run_stages.py --upper-only` explicitly selects25/spawn2/hold600s then50/spawn2/hold600s for this separately validated native profile. All existing error/resource/p95/CSV-gap/full-user hold/deadline/PID-birth guards remain unchanged. Command: `$env:LAB_LOAD_HTTP_CLIENT='native-thread'; $env:LAB_LOAD_CLOSE_CONNECTIONS='1'; & .local/load-client-venv/Scripts/python tests/load/run_stages.py --upper-only`. Output `auto-20261214T055941Z` is COMPLETE. `native-timings.jsonl` records connect/send/total duration only, never cookies, query parameters or response bodies. The five-second PostgreSQL sampler used its own fresh receipt. Exact source hashes and the prerequisite stability receipt are in `launch.json`.

**Actual sustained results, local21:59–22:20:**

| Users | Full-user hold | Locust requests | Failures | p95 / p99 | Maximum response | RPS |
| --- | --- | --- | --- | --- | --- | --- |
| 25 | 604s | 7,480 | 0 | 79 / 110ms | 214.111ms | 12.131 |
| 50 | 605s | 14,991 | 0 | 150 / 250ms | 480.969ms | 23.837 |

Both qualified the original <=5s history-gap criterion (actual maximum2s each), no user-count dips during the measured holds and zero request/status/study/user errors. Total22,471reportedrequests=22,396pages+75guards. Native traces have7,481/14,994entries, four extra in-flight completions beyond final Locust statistics; do not mix trace counts with reported request totals. Native-send maxima7.881/12.541ms, no sends over1s and no hub-block reports. This supports the bounded opt-in transport mitigation without claiming the old runtime's specific defect is repaired.25/50peak app working set73,818,112/75,030,528bytes; peak sampled hostCPU28.2%/24.4%; minimum available RAM54,134,190,080bytes. The271PostgreSQL samples saw at most8connections excluding the sampler and no blockers; these snapshots do not prove absence of every transient pool wait. Report SHA256s25/50: `6d261ba83a83afce41aac69c53e9d0257853b181bd3ead95ba56d0d7864bd231`, `07c9f008213ef5ffc733fb6cc66c59bf22d713236523c0f06adcbab217e2fdf4`.

**Preservation/cleanup:** all111prior CSV/HTML evidence files match before hashes;274of279preexisting project files unchanged. Five changed existing files: locustfile.py, run_stages.py, AGENTS, STATUS, LOAD-TEST. Two new files: native_transport.py and test_native_transport.py. Portal/query/auth/pool settings and all dependencies are unchanged this continuation; prior90PostgreSQL app tests were not rerun/relabelled. Full-run source hashes match launch. HEAD remains8b1681d, no commit/push. Owned portal was stopped only after birth verification; the sampler observed zero app connections, then closed itself.8766/8089closed; PostgreSQL/data retained; fixture190jobs/zeroAttempts/zeroleases and no leftover fixture backends. Ruff/whitespace checks passed. Combined `report.html`, `summary.json`, `closeout.json` and controlled-final receipt/log are under the send-isolation pointer.

**Next exact action/limits:** user review of the uncommitted native transport and actual reports; no further benchmark, normal-portal rollout, host/dependency change, commit or milestone starts automatically. Process receipts now describe stopped processes and must be refreshed on restart. These results validate a distinct native-thread/fresh-TCP, preauthenticated, small warm read-only local development fixture. They do not measure browser rendering/keep-alive, password login, writes, large completed histories/downloads, production hosting or hardware capacity; raw timings are not interchangeable with the old Requests transport. The specific older Windows driver/filter/runtime fault remains unproven. Five-minute demo: compare blocked-send/heartbeat evidence, inspect adapter boundaries and preserved Locust timings, then check qualified stage history/guards. Three interview exercises: distinguish a blocked cooperative hub from slow SQL; explain why complete socket ownership stays within one worker; explain how injected latency and reported failures prevent a mitigation from hiding errors.

---

# History queries, connection lifecycle and metadata N+1 — implemented, sustained load partly qualified

**2026-12-13 (America/Los_Angeles).** The user authorized proceeding with these three measured optimizations. No commit, push, Redis, host security change or milestone advance. Existing uncommitted load tooling and all earlier evidence are preserved. The prior read-only profiling report remains in `.local/load-review-d05a3f4f31cf/profile-review-20261211T190511Z`; this implementation's pointer is `.local/load-review-d05a3f4f31cf/optimization-current.json` → `optimization-20261214T052250Z` (UTC directory names).

**Changes and rationale:** `reporting.history_jobs` wraps the unchanged `api.visible_jobs` permission queryset in a live database ID subquery, then fetches only the history/cancellation fields needed by the portal. `views.project` and report/history queries use this boundary. This separates permission joins from presentation fetch joins without storing authorized IDs in Python or caching grant decisions. Same-day controlled EXPLAIN comparisons retained the same ordered IDs for all four roles; engineer/operator planning fell from about53–55ms to2ms. No global planner settings or indexes changed. `portal_jobs.station_rows` batches dispatch policy/version-definition and registered-directory metadata for the supplied devices; global and per-device lease/quarantine/readiness checks stay live. The preserved offline fixture's1/5/10device subsets now use3/3/3queries, compared with3/7/12 before. This is a metadata query budget, not a claim that all safety paths have constant query counts.

**Connection lifecycle:** the opt-in isolated profile `LAB_LOAD_DB_POOL=1` uses Django's native psycopg pool: min1/max8, five-second acquisition timeout, health checks and `CONN_MAX_AGE=0`. Returning a per-thread Django connection now returns the physical connection to the process pool. `DATABASES` is deep-copied so importing this profile cannot mutate base settings. Normal `config.settings` remains unchanged and pooling is not enabled for the ordinary portal. Optional dependency `psycopg-pool==3.3.4` is pinned in `requirements-db-pool.txt`, installed only in the project app virtual environment; dependency consistency passed. The separate load-client HTTP pool-closure fix remains unchanged and enabled; HTTP TCP reuse and PostgreSQL pooling are different lifecycles.

**Correctness:**90 tests passed against a fresh dedicated PostgreSQL test database, then that test database was verified removed. Labels: `lab.test_portal_performance`, `lab.test_portal_simulator`, `lab.test_m2a.M2ATests`, `lab.test_evidence.EvidenceTests`, `lab.tests`. Coverage includes role/ownership/project scope, device/version/membership and required-device grant revocation, history/comparison/evidence paths, cancellation and live quarantine labels, policy/directory metadata query budgets. Django system checks and migration drift passed. An additional20multithreaded native-pool cases deliberately failed a SQL statement inside a transaction, rolled back and reborrowed a clean connection with the original statement timeout;40checkouts used two physical connections with no pending borrowers. First test-run setup and new-fixture mistakes were corrected and are retained in private logs; the final run has no failures.

**Measured attribution:** same-day warmed serial profiles,24requests/page each, followed original → query-only → query+pool. Overview mean server wall122.21→57.47→23.27ms; SQL74.26→17.57→10.93ms; connection acquisition29.45→25.87→0.24ms. Devices59.20→45.83→8.44ms; Runs72.98→48.71→12.42ms; Results76.21→42.81→14.62ms. Shared-machine serial timing is noisy; query plans, query counts and physical backend IDs corroborate the cause. Render wall contains SQL and is not added again to SQL; this is wall attribution, not a claim of pure Python CPU time.

**Short concurrent diagnostic:** unchanged fresh-HTTP client,50users,64s full-user hold: baseline1,884requests/0failures/p95200ms/p99260ms; optimized/pool1,967requests/0failures/p9544ms/p9954ms. These one-minute diagnostics are not the sustained stage gate. Instrumented pool diagnostics used six physical PostgreSQL connections for over2,000checkouts, maximum eight configured; no pending borrowers at the end.

**Sustained result, local21:41–21:47:** the ordinary uninstrumented load server, same fixture/sessions, original guarded driver and unchanged client source ran `auto-20261214T054120Z`. Ten users qualified:1,534requests/zero failures,304s uninterrupted full-user hold, maximum historygap2s, p9541ms/p9956ms, average23.478ms, maximum74.452ms; peak app working set71,675,904bytes and sampled CPU37.1%. The25-user ramp then stopped on the unchanged sustained latency guard after26.2s. Only five requests had flushed to CSV (zero recorded HTTP failures, p9510,000ms); that partial CSV is not a full accounting or sustained25-user result. Fifty users were not started. No automatic retry or guard relaxation.

**Interruption evidence:** the existing gevent monitor captured the identity-guard request blocked in `requests/urllib3/http.client → gevent socket.send → native socket.send`. `users-25/socket-delays.jsonl` records10.016s and10.000s sends with native timeout0.0. This is the older separate native-send/hub stall recurring despite explicit HTTP pool closure, not another observed RemoteDisconnected. The sampler saw three idle PostgreSQL backends and no blockers during the interruption; it does not implicate SQL saturation or DB pool exhaustion. Specific Windows driver/filter/runtime cause remains unproven, and shared-machine sampling cannot rule out every host effect. Short50 diagnostic and ten-user sustained improvement remain valid bounded evidence; sustained25/50 are unqualified for this new application configuration. Earlier Dec11 results describe the earlier source only.

**Scope/commands:** install optional dependencies with `.venv/Scripts/python -m pip install -r requirements-db-pool.txt`; set `LAB_LOAD_DB_POOL=1` before `scripts/load-local.ps1 serve` in the existing isolated runtime, record fresh app birth receipts, then set `LAB_LOAD_CLOSE_CONNECTIONS=1` for `.local/load-client-venv/Scripts/python tests/load/run_stages.py`. Never rerun prepare or reset the preserved database. Private `optimization-20261214T052250Z/run_tests.py` records the exact isolated test invocation; `summarize.py` regenerates combined JSON/HTML. Application changes: reporting.py, views.py, portal_jobs.py; optional profile/dependency: load_settings.py, requirements-db-pool.txt; regressions: test_portal_performance.py, test_portal_simulator.py; documentation: AGENTS/STATUS/LOAD-TEST. No migrations, auth rules or normal server settings changed.

**Cleanup/preservation:** stopped the newly owned app after verifying recorded PID birth; the sampler observed zero app backends afterward and closed its own connection.8766/8089 are closed, PostgreSQL/data retained. All104old evidence files match their before hashes;269of277preexisting project files are unchanged. The eight changed existing files are the three application modules, load settings, simulator tests and three workflow/docs files; two new files are requirements-db-pool.txt and test_portal_performance.py. Source hashes at full-load launch match closeout; HEAD remains8b1681d. Private `closeout.json` records190jobs/zeroAttempts/zeroleases and zero remaining fixture backends. `report.html` and `summary.json` combine the evidence. Final changed-source Ruff and whitespace checks passed.

**Next exact action/limits:** user review of the uncommitted patch and report. If sustained25/50 qualification is requested, first isolate the recurring native Windows load-generator stall with an independently controlled generator/runtime; do not use Redis or change portal SQL to treat that separate send blockage. No further benchmark, source change, commit or milestone starts automatically. This remains a small warm PostgreSQL fixture with queued jobs, preauthenticated page reads and a local development server. Password login, browser rendering/keep-alive, large completed-result histories, downloads, writes, production deployment and hardware capacity are not measured. No claim that the older native Windows send fault is permanently fixed. Redis remains deferred because the measured application costs were avoidable query planning and repeated physical connections.

**Five-minute demo:** inspect canonical permission subquery and grant-revocation regression, compare three serial profiles and1/5/10device query budgets, then inspect pool backend IDs and sustained CSV hold/gap evidence. **Three interview exercises:** explain why authorization remains live inside the subquery; explain why thread-local persistent connections differ from a process-wide pool under short-lived HTTP threads; explain how query-only and pool-only increments, plans and backend IDs distinguish correlation from mechanism.

---

# Explicit load-client pool closure — 10/25/50 qualified, uncommitted

**2026-12-11 (America/Los_Angeles).** User authorized only the minimal load-client fix, a ten-user rerun followed by25/50 if earlier stages qualify, and a results report; no commit. Prior25-user attempt (`auto-20261211T164426Z`) stopped during ramp on `RemoteDisconnected`, before sustained25-user evidence;50 was not started. Its eight-request/one-failure CSV is a partial flush, not final capacity. The prior header-only ten-user pass remains historical evidence, not a guarantee of explicit fresh TCP connections.

**Change:** `tests/load/locustfile.py` adds `PortalReader._get`. In the existing requests / `LAB_LOAD_CLOSE_CONNECTIONS=1` profile it closes that user's HTTP adapter pool before calling GET. Both the environment guard and page reads use it; the Session/cookies, identity/project checks, think time and original driver guards are unchanged. No transparent retry, application/auth/server configuration/dependency/security changes. The earlier native Windows send stall remains a separate concern; this fix is validated against socket reuse, not claimed to cure every underlying host issue.

**Regression:** ran the actual patched helper against an isolated synthetic Django server with controlled close/check-out timing. All16requests succeeded over16distinct client TCP connections; the same Session cookie remained present. This diagnostic touched no lab database. Prior controlled mechanism probe failed5/5 with pooled reuse and succeeded5/5 after pool closure; natural short Requests probes did not spontaneously reproduce the race. Do not treat artificial timing as a captured natural failed lab stream. Ruff and diff whitespace checks passed.

**Launch:** same preserved PostgreSQL fixture190jobs/0Attempts/0leases; all50distinct sessions remained valid for at least5291seconds at launch, so no refresh/auth mutation was needed. Started only127.0.0.1:8766 and recorded fresh PID birth receipts. Source/old-report hashes and exact stage plan are in `.local/load-review-d05a3f4f31cf/pool-fix-20261211T171438795551Z`; current results use `auto-current.json`. Command: `$env:LAB_LOAD_CLOSE_CONNECTIONS='1'; & .\.local\load-client-venv\Scripts\python tests/load/run_stages.py`. Plan10/spawn1/hold300s, then25/spawn2/600s, then50/spawn2/600s. No guard/threshold edits or stage skips.

**Actual full run, 09:16–09:42 local:** `.local/load-review-d05a3f4f31cf/auto-20261211T171605Z`, original runner unchanged. Each stage exited zero and qualified its requested user count, uninterrupted hold and <=5s history-gap guard before the next stage began.

| Users | Verified full-user hold | Requests | Failures | p95 / p99 | Maximum response | RPS |
| --- | --- | --- | --- | --- | --- | --- |
| 10 | 305s (required300s) | 1,485 | 0 | 160 / 250ms | 272.413ms | 4.744 |
| 25 | 604s (required600s) | 7,340 | 0 | 180 / 250ms | 1,593.019ms | 11.901 |
| 50 | 605s (required600s) | 14,699 | 0 | 190 / 260ms | 477.095ms | 23.375 |

Total23,524requests =23,439pages +85target guards, zero HTTP/status/user/study failures. Maximum history gap2s in each stage. No loop-block warnings or socket-send-over-one-second entries occurred; the25-user1.59s maximum response is retained, not hidden by p95. Peak sampled hostCPU10/25/50:30.6%/28.8%/35.8%; peak app working set82,993,152 /136,527,872 /241,192,960bytes. Minimum available RAM across the stages52,777,377,792bytes. These are observed shared-machine samples, not isolation or production guarantees.

HTML report SHA-256s (10/25/50 respectively): `25b1d45f5eb101f824547d28c1c892b140a7f7ae3a7464b57ae84f4639922b6a`, `6f3f347039e8a01a58daea1353d0f84546cf5aff7c19e480ada9037217ca4f96`, `81ff73649ea286dae5625d33ec527a25d38a5522c4dac6760d7d6619b50fedd7`. Each stage retains HTML/CSV/history/resources and summary; combined `closeout.json` and private pool-fix `result.json` record preservation/source checks. Client source SHA-256 `8efdec86b7e921c0d5258685131cd75e5c710a2e89ad00ccfec8786ee197ecfb`; runner SHA-256 `652eb43cf0782f356989431f081aaf9491e2d6b863f6fdea497e2d2075cebb11` matches launch and was not edited.

**Cleanup/preservation:**80old evidence files verified unchanged, including stage5, the earlier ten-user reports and failed25 attempt. Only `tests/load/locustfile.py`, AGENTS, STATUS and LOAD-TEST changed in this continuation;273other project files match their before hashes. PostgreSQL remains190jobs/zeroAttempts/zeroleases. Stopped only the freshly recorded app after verifying birth ticks; independently confirmed8766/8089 closed. PostgreSQL/database/reports retained. No commit, push, dependency/host security change or milestone advance. Existing application tests are not relabeled as rerun; the new evidence is the controlled helper regression plus actual isolated HTTP load stages. Final Ruff and whitespace checks passed.

**Limitations/next exact action:** the result validates bounded post-login read-only page traffic on this local Django dev server with explicit fresh TCP connections. It does not measure password login, rendered browsers/keep-alive, large completed-result histories/downloads, job mutations or hardware execution, and does not prove the older native Windows send issue permanently fixed. Next is user review of the minimal patch and reports; do not commit or start another benchmark/milestone automatically. Process receipts now describe stopped processes and must be refreshed before a future startup. Five-minute demo: inspect the minimal helper and16-distinct-TCP/cookie receipt, compare the three stage summaries/history to hold/gap criteria, and verify the preserved fixture/cleanup receipt. Three exercises: explain why a close header alone does not clear a pool; explain why the Session can retain cookies while TCP sockets change; distinguish a controlled-race regression from a sustained load/capacity measurement.

---

# Ten-user diagnosis and repeat — qualified with fresh connections

**2026-12-10 (America/Los_Angeles).** User specifically requested interruption diagnosis and a ten-user rerun. Preserved the same fixture/database and all earlier evidence. Refreshed fifty fixture sessions with audit events; normal auth/throttle settings are unchanged. No 25/50-user stage was started.

**Failure location established:** gevent's supported monitor captured `PortalReader.browse -> requests/urllib3 -> http.client -> gevent socket.send -> native socket.send` while the generator hub and CSV history stalled. The full keep-alive repeat `auto-20261211T071406Z` again failed continuity (11s history gap, zero HTTP failures). A test-only socket timing wrapper measured sends around ten seconds despite native timeout `0.0`. FastHttpUser, reasserting native nonblocking mode and the installed libev backend did not remove the problem. Eight short standard-Python socket controls were fast; they do not establish the cause of an intermittent fault. The underlying Windows driver/filter/runtime cause is **not proven**; no antivirus/firewall/trust configuration was changed. This is not evidence of a PostgreSQL query or portal-capacity bottleneck.

**Tested mitigation and actual result:** `Connection: close` with the original requests client qualified the bounded ten-user repeat in `.local/load-review-d05a3f4f31cf/auto-20261211T072721Z`. Per-user fixture cookies, role/page sequence, think time and study/user checks remain. Do not represent this fresh-connection profile as browser keep-alive capacity.

| Measurement | Actual result |
| --- | --- |
| Concurrent users / spawn rate | 10 / 1 per second |
| Verified full-user hold / total elapsed | 304s / 314.906s |
| Requests | 1,476 = 1,466 pages + 10 target guards |
| HTTP/identity/study failures | 0 |
| Aggregate p95 / p99 / maximum | 200ms / 270ms / 382.087ms |
| Average / throughput | 100.124ms / 4.706 RPS |
| Maximum full-user history gap | 2s, within unchanged 5s bound |
| Peak sampled host CPU / app working set | 38.9% / 84,029,440 bytes |
| Minimum available RAM | 52,782,202,880 bytes |
| HTML report SHA-256 | `a0017bf523db4a5f2366aedf9c0f7624ead29cacfc921420b7dbd61f6d149d17` |

No event-loop-block report or socket-send-over-one-second entry occurred in the qualified run. CSV/history/HTML/resources, `summary.json`, `status.json` and `closeout.json` are retained. This is one bounded local preauthenticated read-only dev-server result, not a production SLA, login, browser-rendering, result-download or job-execution benchmark.

**Diagnostic limitations retained:** the initial native faulthandler timer experiment crashed the diagnostic client (`0xC0000005`) and was removed. A trace import error and one early fresh-connection response failure are preserved as failed attempts. The one-minute clean diagnostic is not promoted into a five-minute result. Details, comparison run IDs and exact repeat command are in [LOAD-TEST](LOAD-TEST.md). No dependency installation/version change or app runtime/auth code edit was required in this continuation.

**Verification/cleanup:** stage5's four hashes and the original failed ten-user HTML hash are unchanged. PostgreSQL remains 190 fixture jobs / zero Attempts / zero leases. Stopped only the newly recorded app after checking birth ticks; independently confirmed 8766/8089 closed. PostgreSQL/database/reports remain preserved. Ruff for `scripts/refresh_load_sessions.py`, `tests/load/locustfile.py`, `tests/load/run_stages.py` and `git diff --check` passed; earlier application tests are not relabeled as rerun. Changed files this continuation: the two load scripts, AGENTS, STATUS and LOAD-TEST. No commit/push or milestone advance.

**Next exact action, on separate user continuation:** decide whether to proceed with the explicitly labeled fresh-connection profile at 25 users / spawn2 / hold600s, or diagnose keep-alive further. Do not restart the all-stage runner automatically. Refresh sessions if expired, start only the isolated server and capture fresh PID birth receipts before any new run; the current receipts now describe stopped processes. Five-minute demo: inspect the captured blocked stack and compare its history gap to the qualified CSV/HTML, then verify closeout/database markers. Three exercises: explain why one blocked cooperative socket stalls every virtual user; explain why p95 can hide a 40s maximum; explain why a fresh-connection local run does not establish browser/production capacity.

---

# Automatic load continuation — stopped after unqualified 10-user hold

**2026-12-10 (America/Los_Angeles).** User asked to continue load testing automatically. This supersedes the prior pause for the bounded load review only. Started the existing workspace PostgreSQL cluster, renewed the fifty expired sessions in the same `hvl_load_d05a3f4f31cf` database, and retained 190 jobs / zero Attempts / zero leases. Session renewal uses fixture-only local `force_login` with audit events; normal auth/throttle code is unchanged. The initial audit helper argument error rolled back its transaction; the corrected refresh completed successfully.

Started only the loopback load portal, recorded fresh process birth receipts and retained the old pause receipts. The two-user automation smoke completed with 13 requests / zero failures, p95 149ms and measured full-user hold 9s. This validates the runner only. The full run is preserved in `.local/load-review-d05a3f4f31cf/auto-20261211T070129Z`; UTC filenames correspond to local December 10. No production capacity claim, commit/push, milestone progression or host security change is authorized.

**Actual result:** 10 users, 1,273 requests / zero HTTP failures, aggregate p95 180ms / p99 280ms, average 345.82ms, 4.06 RPS. Maximum response 40,155.64ms is material despite the low p95. Locust exited zero, but its full-user history has gaps up to **30 seconds**; a 304-second first-to-last full-user span does not establish a continuous five-minute hold. The runner stopped before 25/50 users. CPU samples peaked at 32.1%, app working set at 73,052,160 bytes; the independent monitor sampled at intervals no greater than 1.016s. This does not establish machine saturation or identify the cause of the generator gaps/latency spikes. The original status records `STOPPED_INCOMPLETE` with an empty AssertionError message; new `review.json` supplies the measured reason without rewriting original evidence. Assertion messages in the runner are now explicit for future runs.

**Preservation/cleanup:** all four stage5 report/snapshot hashes match their before-run values. PostgreSQL still contains 190 fixture jobs / zero Attempts / zero leases. Stopped only the freshly recorded app after verifying its birth ticks; ports 8766/8089 were independently confirmed closed. PostgreSQL/database/reports remain intact. Higher stages are unmeasured and no automatic retry is running.

Changed implementation: `scripts/refresh_load_sessions.py`, `tests/load/run_stages.py`; runbook [LOAD-TEST](LOAD-TEST.md) and AGENTS updated. Ruff for both new Python files and `git diff --check` passed. Existing load-boundary application tests are not relabeled as rerun. Next exact action: diagnose the load-generator event-loop/history pauses and long-tail requests with a bounded diagnostic run (for example gevent's event-loop blocking monitor); then repeat a separate ten-user stage before considering 25/50. Do not weaken the continuity check or promote the first-to-last span into a PASS. Five-minute demo and three interview exercises remain in the [load runbook](LOAD-TEST.md).

---

# Manual load review — paused at user request; resume with 10 users

**2026-12-09.** User said to continue testing tomorrow. UI already stopped with zero active users. Stopped only the two recorded load server/UI processes after PID birth-time verification; independently confirmed ports **8766/8089 closed**. Kept PostgreSQL, isolated database `hvl_load_d05a3f4f31cf`, queued fixture data and all stage5 report/API/CSV/HTML snapshots. Private study `pause.json` records the user-requested pause. No new load stage, code implementation, commit/push, scheduler or reminder was started.

Next exact action **only when user resumes**: refresh the fifty isolated test sessions (two-hour TTL expires before tomorrow) in the same preserved test database, keep normal auth/throttle unchanged, restart the loopback app/UI and capture fresh process birth receipts, then user runs **10 users / spawn1/sec / hold5min**. Do not rerun `prepare`, recreate/drop the database or overwrite stage5 evidence. All later 25/50-user stages remain unmeasured; no additional capacity claim. Existing [load runbook/demo/exercises](LOAD-TEST.md) remain the handoff. This pause updates documentation/private receipt only.

---

# Manual load review — 5-user stage recorded; next 10 users

**2026-12-09.** User reported 679 requests, zero failures, p95 180ms and provided the Locust HTML report. Independently read stopped UI/API statistics and preserved `stage-5-observed.json`, `stage-5-stats.csv`, `stage-5-report.html` and `stage-5-summary.json` in `.local/load-review-d05a3f4f31cf/`. Locust log confirms ramp to five users at 1/sec, all five spawned. Report period **22:35:58–22:40:42 PST**, reported **4m43s** (~284 seconds), not the proposed full five-minute hold.

Observed **679 total requests = 674 portal-page reads + 5 target guards**, **0 failures**, average **81.41ms**, aggregate approximate p95 **180ms**, p99 **250ms**, throughput **2.39 req/s**. Overview is the slowest page at p95 **250ms**; other page p95 values range 150–200ms. This is an observed error-free five-user preauthenticated read-only sample on the isolated local dev server, not login, browser rendering, report-download, execution throughput or production capacity. No app change/new test run occurred while recording it.

Next exact action: user starts a separate **10-user / spawn1/sec** stage, holds **five minutes after ten active users** and saves/reports actual metrics. Preserve stage5 snapshots before resetting UI stats; do not silently combine stages. Larger stages still unmeasured. Sessions retain the original two-hour test TTL. No commit/push or M6A progression. Five-minute demo/exercises and environment limits remain in [LOAD-TEST](LOAD-TEST.md).

---

# Manual load review — isolated environment ready; no sustained capacity claim

**2026-12-09.** User installed Locust and asked for the next manual-test step after agreeing to isolated database/project testing. Found global Locust **2.48.0**, absent from app venv. Created a separate project-local `.local/load-client-venv`, installed the same version and froze optional `requirements-load.lock`; pip check PASS. App dependencies/global installation unchanged. Work is on `features/portal-load-review`, uncommitted/unpublished; M6A not started.

Added explicit isolated load settings/URLs/read-only boundary, fixture preparation, Locust scenario, PowerShell wrapper and [manual runbook](LOAD-TEST.md). Normal lab launcher is not used for this target. Load settings require opt-in, PostgreSQL `hvl_load_<12 hex>` on **127.0.0.1:55449**, loopback Host and private workspace runtime; all simulator/native dispatch off. HTTP mutations/non-loopback peers denied. Each virtual user has a separate authenticated session and every page checks exact study and user markers; changing Host to the normal portal is refused before HTTP traffic. The scenario reads five portal sections with 1–3 second think time; no browser rendering, login-endpoint, download, submit/cancel or hardware throughput claim.

Created database **`hvl_load_d05a3f4f31cf`**, project **`0d7d63fa-2ea6-4c71-bd4c-ba6d870b6eed`**, runtime `.local/load-review-d05a3f4f31cf/`; manifest `.local/load-review-current.json`. **50 distinct invited fixture-user sessions**, four roles, ten simulated offline device records and **190 actual queued submissions** through existing services; zero workers/Attempts/leases or fabricated completed results. Sessions were prepared with Django password authentication outside HTTP login/throttling and have **7200-second test-only TTL**, unlike normal 1800-second sessions. Normal throttle code unchanged. Setup therefore measures preauthenticated portal reads, not fifty simultaneous logins. Initial cluster was not listening; first connection timed out before database creation, old failed runtime preserved. Started only the existing workspace cluster, added a five-second connect timeout and successfully prepared a new study; no database reset/drop or normal lab data mutation.

Verification: **3 PostgreSQL boundary tests PASS in 0.025s** via `lab-local.ps1 manage -ManageArgs @('test','lab.test_load_review','--noinput')`; log `.local/load-boundary-tests.log`. Actual target identity matched the new database/run/disabled-dispatch marker. Bounded **5-user / 15-second smoke**, 1 user/sec ramp, completed **39 requests / 0 failures**, aggregate approximate p95 **190ms**; this includes target guards and is a setup smoke, not a sustained five-user or fifty-user capacity result. Wrong-target headless attempt against port8765 correctly failed via a GUARD event without normal-portal requests. Smoke/wrong-target logs and CSV retained in the study folder. Ruff and whitespace PASS.

**Ready for manual testing:** app **http://127.0.0.1:8766**, server PID **23208**; Locust UI **http://127.0.0.1:8089**, PID **13452**. Verified both bind loopback only, UI state **ready / 0 users**. Exact PID birth times retained in study `processes.json` for safe stop. User starts 5/rate1/hold5min, then separate 10/rate1/hold5min, 25/rate2/hold10min, 50/rate2/hold10min stages and saves per-stage CSV. No larger stage auto-started. Use UI Stop, then `scripts/load-local.ps1 stop` for the recorded background services; database/reports preserved. Sessions expire two hours after preparation; request refresh if delayed. Shared machine/PostgreSQL cluster and local dev-server configuration constrain interpretation; server CPU/RAM must be recorded separately from Locust CSV.

Changed files: optional requirements-load txt/lock, new prepare/wrapper/scenario/load-settings/load-URLs/load-boundary/tests/runbook plus AGENTS/STATUS. Next exact action: user starts the five-user manual stage and reports actual p95/failures/request counts or saved CSV; do not infer capacity from confirmation alone. No commit/push, privileged installation, firewall/trust change or reactivation of completed phone access. Five-minute demo and three exercises are in [LOAD-TEST](LOAD-TEST.md#verification-and-handoff).

---

# Tasks 1/2/3 closeout — Task 7 published, hosted M4 verified, M5 reconciled

**2026-12-09.** Completed the user-authorized closeout scope. Task 7 committed/fast-forward merged/pushed as **`0e1f08c`**; [normal main CI 48457814024 PASS](https://github.com/aladinle/hardware_validation_lab/actions/runs/48457814024). The only runtime follow-up is the tested canonical phone-route redirect, with 6 PostgreSQL checks and separate loopback TLS proof; closed LAN listeners/accounts and removed phone trust were not reactivated. No migrations/dependency/auth framework changes. Original physical phone evidence remains distinct from the later desktop-only redirect check.

**Hosted M4 remaining evidence verified:** feature commit **`458cb8d`**, [deliberate-red 48457847562](https://github.com/aladinle/hardware_validation_lab/actions/runs/48457847562), failed only Demonstrate evaluated failure with **exit 1**; build/schema, **302 PostgreSQL-suite cases (278 executed, 24 platform-skipped)**, installed CLI HTTP and always-upload steps succeeded. Normal suite (302 total, 278 executed, 24 platform-skipped) completed successfully in **60.961s**, red in **61.878s**. Actual job steps/logs independently verified, not inferred from the red badge.

Downloaded both real ZIPs via connected GitHub, verified advertised SHA-256/CRC/safe relative paths and inspected all 29 entries without extraction. Normal artifact **16358908761 / 142169 bytes / `39eeb13547b5829096bdf486e11dc9ba300bebe42ba45286976df896e3d05112`**; red artifact **16359986662 / 142156 bytes / `19104fff9f0b3fa00e37938660894d1160fbfc588d752e9a1bd18ecbc6769e95`**. Independently confirmed missing-byte FAIL/EVALUATED/1 at offset3, linked fixed PASS/EVALUATED/0, JUnit counts, distinct jobs/attempts, exact commit/pipeline snapshots and rerun lineage, complete collection and 10 output hashes per archive against collection/backend inventories. Lost-reply count1, held deadline leases4, scope/rotation denial and outage ERROR2 also verified from actual run receipts. Wheel/sdist present, private runtimes excluded. Files/inspection manifest/script retained in `.local/m4-hosted-closeout-20261209/` and `.local/inspect-m4-archives.py`. This closes the remaining hosted **simulator** CI/reporting gate, not physical-runner deployment or a promise that runner death always uploads evidence.

**M5 reconciliation:** [bounded-baseline closeout](M5-CLOSEOUT.md) maps selected Windows storage/USB reconnect, loopback network, Ubuntu idle user-systemd and actual trusted-LAN iPhone evidence to their limitations. User explicitly accepted Task 6 partial 114/480 checks / 1h53m and waived full-duration rerun for progression; original incomplete status/audit is preserved and no measured eight-hour PASS is claimed. Conditional equipment/platform/production services and public release remain outside measured coverage. No M6A work, privilege/security setting changes or temporary access reactivation occurred.

Changed final reconciliation files: AGENTS, STATUS, PLAN, REQUIREMENTS, M4, M5 and new M5-CLOSEOUT. Runtime tests above are measured runs; documentation-only reconciliation uses link/coverage/whitespace checks, not relabeled application reruns. Final normal merge/CI/archive receipts are retained in `.local/m4-hosted-closeout-20261209/publication-proof.json` after execution. All resulting code/docs merges and publication are explicitly authorized; next separate implementation gate is M6A only upon a new continuation. Five-minute demo and three interview exercises: [M4 artifact review](M4.md#hosted-gate-closed-2026-12-09), [M5 evidence/limits](M5-CLOSEOUT.md). Do not rerun old physical phase harnesses to replay these demos.

---

# Authorized closeout — Task 7 publication, M4 remaining evidence and M5 reconciliation

**2026-12-09.** User explicitly requested steps 1/2/3 and all resulting merges: publish Task 7, complete hosted M4 deliberate-red/archive inspection, then reconcile M5. No M6A or further hardware/network gate is included. Final Task 7 review fixed the reproduced slashless-login rejection: only GET/HEAD for already allowlisted UI routes redirect to canonical slash paths; management/recovery routes and slashless POST remain denied. Explicit URLconf resolution avoids ambient resolver state. **6 PostgreSQL tests PASS in 1.542s**, full repository Ruff and whitespace PASS. Separate CA-verified loopback TLS proof confirms `/login` 301, `/login/` 200, `/recovery` 403; diagnostic listeners closed afterward, accounts never reactivated and LAN never reopened. Prior physical iPhone proofs retain their original attribution. Logs `.local/m5-task7-final-review-20261209.log`, private `canonical-redirect-proof.json`.

Publishing Task 7 then using a separate feature-branch `[m4-fail]` commit for the deliberate-red demonstration. Inspect actual job/step conclusions and downloaded archives before closing M4; expected failure alone does not qualify. Retain original partial task 6 evidence and explicit user waiver while summarizing the selected M5 baseline. Final exact commits/runs and evidence will be recorded after execution.

---

# Task 7 — bounded physical-phone review and cleanup complete; ready for review

**2026-12-09.** User confirmed removal of the temporary iPhone certificate/profile (“removed”). Record this cleanup as **user-confirmed**, not remotely inspected. Final read-only checks independently verify all four review accounts remain inactive with session_epoch 1, both staged jobs remain Cancelled, and ports 8443/8081 have no listeners. Updated private `closed-proof.json` records user-confirmed phone trust removal and complete cleanup; original request/SQL/TLS proofs remain preserved.

Task 7's bounded trusted-LAN phone review is complete and ready for user code review: physical UI/FAIL/download/Viewer outcomes user-confirmed; actual queued cancellation independently matched to iPhone traffic and SQL; temporary access closed. No in-flight hardware cancellation, public deployment, independently captured phone screenshots or full eight-hour endurance result is claimed. Known canonical-route limitation remains documented. No runtime/source changes or application-test rerun in this documentation/private-receipt closeout. Changed closeout files: AGENTS, STATUS, M5, REQUIREMENTS, M5-PHONE; whitespace checks passed. Five-minute demo and three interview exercises remain in the [phone runbook](M5-PHONE.md), using retained evidence rather than reactivating closed access. **Next exact action: user review of the Task 7 patch/evidence. No commit/merge/push or later milestone is authorized.**

---

# Task 7 — iPhone cancellation verified; session closed; phone-profile removal pending

**2026-12-09.** User confirmed “cancelled on phone.” Independently verified fresh job **`ee7e448c-dc70-466c-a39a-a2829dfbb88a`** is **Cancelled, zero Attempts**, Cancellation by Operator user **5** at **18:28:18 PST**, with termination confirmed for an unallocated queued job. The matching HTTPS POST 302 at **18:28:18.287 PST** came from **10.0.0.100**, iPhone/Safari flags true, followed by GET 200; it correlates with the SQL request at 18:28:18.275. This is actual physical-iPhone **queued cancellation** evidence, not in-flight hardware termination. Prior original case remains separately labeled computer-origin cancellation.

User-reported login/UI/retained FAIL/download/Viewer-denial checks are PASS; server request/audit evidence corroborates actual iPhone traffic and Administrator/Engineer/Operator login/cancel activity. Earlier desktop four-role/download proofs remain separately attributed. No screenshots, direct phone automation or independently instrumented download bytes on the phone are claimed.

Completed host/account cleanup using existing audited services: all four dedicated review users **3/4/5/6** deactivated, session_epoch incremented once and account.deactivate audits verified; original administrator and unrelated accounts untouched. Both staged jobs are cancelled with zero Attempts. STOP signalled only the temporary review server; verified ports **8443 and 8081 closed**. No firewall/Windows trust changes were made or reverted. Proof `.local/m5-phone-20261209/closed-proof.json`, original private links/role metadata and sanitized request logs retained; signing key was already deleted. No session restart or native execution. **Remaining manual cleanup:** user removes the **HVL Phone Review 2026-12-09** certificate/profile/trust from iPhone; cannot be verified remotely until user confirmation.

The bounded Task 7 functional review is PASS with the stated evidence sources; full cleanup awaits phone-profile removal. Next exact action: user removes that profile, then task 7 patch/evidence is ready for review. No commit/merge/push or subsequent M6A/public hosting. Known temporary-view limitation: canonical `/login/` works; slashless `/login` is denied rather than redirected. Runtime sources were unchanged during physical testing. This closeout changes AGENTS, STATUS, M5, REQUIREMENTS and the phone runbook/private receipt only; prior five PostgreSQL tests, actual TLS checks and Ruff results are not relabeled as rerun. [Five-minute demo and three exercises](M5-PHONE.md) remain available from retained proofs; do not reactivate accounts/listeners just to replay the completed review.

---

# Task 7 — Operator cancellation verified; iPhone-origin check still pending

**2026-12-09.** User confirmed the exact job is Cancelled. PostgreSQL verifies original staged job `4d0ab25f-c320-4c96-8531-1cb3d274d64c` is **cancelled, zero Attempts**, Cancellation by Operator user 5 at **18:23:43 PST**, termination-confirmed for an unallocated job. The matching HTTP POST 302 came from **computer 10.0.0.176, iPhone-UA false**, not phone 10.0.0.100. Therefore record a real verified cancellation, but not physical-iPhone cancellation evidence. The cleanup helper failed its phone-correlation assertion **before** any account deactivation or STOP signal; no access was prematurely revoked.

Prepared one fresh Operator-owned queued job **`ee7e448c-dc70-466c-a39a-a2829dfbb88a`**, zero Attempts, same approved synthetic inputs/version/device, through the existing audited submission service; no scheduler/worker/hardware execution. Private `.local/m5-phone-20261209/iphone-cancel-case.json` preserves original cancellation and identifies the new exact phone check. Next user cancels this fresh job in Safari **on the iPhone itself** while logged in as Operator; match SQL cancellation actor/time to the phone-IP request, then cleanup. Other phone UI/FAIL/download/Viewer outcomes remain user-reported PASS. Original bounded session deadline/control boundaries unchanged. No commit/push/next milestone; runbook/demo/exercises remain applicable.

---

# Task 7 — functional PASS reported; cancellation verification discrepancy

**2026-12-09.** User reported “confirm passed” for the three phone functional checks. Record that as user-reported, with an unresolved backend discrepancy: the exact staged Operator job `4d0ab25f-c320-4c96-8531-1cb3d274d64c` is still **queued**, zero Attempts and **no Cancellation record**. Latest observed physical-phone role audits remain Administrator/Engineer login/logout; Operator/Viewer desktop diagnostics are not relabeled as new physical sessions. This is not a verified cancellation PASS. Do not cancel the job through a local helper and attribute it to the phone.

Leave the existing bounded listener/accounts available for the user's correction until its original deadline. Next exact action: user signs into Operator on the actual iPhone, opens the exact staged link, taps Cancel and confirms Cancelled; recheck the actual job/cancellation actor/time before closing/revoking access. Other UI/download/denial outcomes remain user-reported PASS. No cleanup/deactivation or source changes were applied in this discrepancy check. Task 7 remains pending reconciliation; no commit/push or later gate. Existing runbook/demo/exercises still apply.

---

# Task 7 — iPhone login checks user-reported PASS; functional review pending

**2026-12-09.** User installed/enabled the test certificate trust on iPhone, initially reported a route denial, then confirmed the login page works and reported **“all login passed.”** Record this as user-reported login-check PASS, not completion of every physical-phone acceptance item. Real server traffic from **10.0.0.100**, iPhone/Safari user-agent flags, now includes HTTPS GET 200 and login POST 302 followed by authenticated GET 200. SQL session.login audits correlated with physical request times independently confirm Administrator and Engineer review identities; earlier four-role logins were desktop diagnostics, so Operator/Viewer phone use is not inferred from those earlier records.

Read-only diagnostics reproduced canonical `/login/` → 200 and slashless `/login` → route-gate 403. Exact original iPhone URL was not logged; no route-source change was applied before the user's success confirmation. Use canonical links during the review. Remaining functional checks: Administrator opens retained genuine FAIL and downloads evidence; Operator opens its staged queued job and cancels it; Viewer confirms queue/submission and another user's FAIL/output are denied. Staged cancellation job remains **queued**, no physical cancellation PASS yet. Native flags and source/Host boundaries unchanged; bounded LAN session remains the original one-hour session.

Next exact action: user performs the remaining three role-specific checks on Safari and reports outcomes, then verify actual queued-job transition/audit and request evidence. Do not mark all task 7 PASS or shut down/deactivate accounts while the user is still testing. After accepted completion, stop listeners, cancel any outstanding staged job, audit-deactivate temporary accounts/sessions and ask user to remove phone test trust. No commit/push/merge, new application test run or later milestone in this checkpoint. This update changes documentation/private checkpoint only; original proofs and logs remain preserved. Five-minute demo and exercises remain in [M5-PHONE](M5-PHONE.md).

---

# Task 7 — secure phone session prepared; awaiting actual iPhone trust/login

**2026-12-09.** Committed/merged/pushed accepted task 6 as **`b356306`**, [hosted run 48451728649 PASS](https://github.com/aladinle/hardware_validation_lab/actions/runs/48451728649). Acceptance explicitly waives full-duration evidence for progression; original 114/480 / 1h 53m run remains incomplete, untouched. Main/origin are `b356306`; task 7 work is on `features/m5-secure-phone-review`, not committed/pushed.

User confirmed iPhone/Safari, same trusted private network, phone **10.0.0.100**; read-only Windows checks show Wi-Fi Private, computer **10.0.0.176/24**. Added opt-in phone settings/URLs/boundary, bounded direct-TLS review server and five permission/security checks. Normal settings/auth/ORM/migrations remain unchanged. Phone server restricts source before TLS plus middleware, exact Host/origin/port, Secure phone-specific session/CSRF cookies, no forwarded trust and no agent/service-management or invitation/recovery routes. Native paths off. Existing Private-profile Python TCP allow rule was inspected/reused, **no firewall or host trust changes**. PostgreSQL remains 127.0.0.1:55449; restarted only the existing workspace cluster after reboot.

Generated a two-day test CA/leaf with existing Ubuntu OpenSSL, SANs for computer IP and loopback; CA signing key deleted after issuance, no automatic trust install. Public CA fingerprint and manual trust/removal steps are in [M5-PHONE](M5-PHONE.md). Private inherited runtime ACL is user/SYSTEM/Administrators. Four distinct invited non-platform role accounts created with existing invite/accept, password validation and explicit audited device/version grants; private credentials remain `.local/m5-phone-20261209/accounts.*`. Historical accounts/roles/results unchanged. Staged one operator-owned queued synthetic job with zero Attempts for phone cancellation; links reference an existing genuine synthetic FAIL/output, with no fabricated result or worker launch. Cleanup procedure covers queued job, temporary identities/sessions, listeners and phone trust.

Validation command `lab-local.ps1 manage -ManageArgs @('test','lab.test_phone_review','--noinput')`: **5 PostgreSQL tests PASS in 1.569s**, log `.local/m5-task7-phone-checks-20261209.log`. Actual desktop CA-verified HTTPS proof on loopback then LAN: all four role logins/scoping, secure cookies, management rejection, genuine FAIL download SHA-256; untrusted CA refused. Proofs `.local/m5-phone-20261209/tls-proof.json` / `tls-proof-lan.json`. Certificate-only HTTP verified against exact DER SHA-256; `/accounts.txt` returns 404. `check --deploy --settings=config.phone_settings`: only W004 HSTS warning, retained as a temporary local-IP/certificate limitation, not production approval. Ruff/whitespace passed. No new browser/phone rendering PASS claimed.

**Live session:** HTTPS **https://10.0.0.176:8443/login/**, public certificate only **http://10.0.0.176:8081/review-ca.cer**; exact address bind, phone/host/loopback peers only. Server PID **13620**, launcher **22564**, one-hour deadline about **19:01 PST on 2026-12-09**, receipt `.local/m5-phone-20261209/session.json`; minimal logs `lan.stdout.log` / `lan.stderr.log`. No credentials on the HTTP endpoint. **Next exact action:** user verifies/installs/enables temporary CA trust on actual iPhone, opens verified HTTPS login and reports the checkpoint. Then perform four role sessions, retained FAIL/download and staged queued cancel on the real phone. Record actual evidence; after testing stop session, cancel any unconsumed queue, deactivate temporary accounts with audit and remove iPhone test trust. If expired, verify state before a bounded restart; do not broaden network/Host/firewall/trust controls. Task 7 PENDING, no commit/merge/push or later gate.

Changed task 7 files: AGENTS, STATUS, M5, REQUIREMENTS, SECURITY; new `config/phone_settings.py`, `config/phone_urls.py`, `lab/phone_review.py`, `lab/test_phone_review.py`, `scripts/phone_review_server.py`, `docs/M5-PHONE.md`. Five-minute demo and three interview exercises are in the linked runbook. No phone-control tool is available; manual user interaction is necessary and remains explicitly unverified.

---

# Task 6 — partial evidence accepted by user; merge authorized

**2026-12-09.** After reviewing the incomplete-run finding, the user explicitly said to pass task 6 and then requested merge and task 7. Record this as **USER-ACCEPTED PARTIAL EVIDENCE / full-duration requirement waived for progression**, not a measured eight-hour PASS: original evidence stays INCOMPLETE_STALE_RUNNING, 114/480 checks, 1h 53m, with no final result. Preserve all original reports/status and separate read-only audit. User authorized commit/merge/publication of the current task 6 patch; no rerun is needed for this acceptance. Fresh Ruff and whitespace checks passed; origin fetched before merge.

Task 7 is the separately requested secure physical-phone gate. Prepare concrete local HTTPS/test-role/checklist artifacts and inspect existing network/tooling before exposure. Asked the user which phone/browser and whether phone/computer share a trusted private network; those facts cannot be inferred from a desktop viewport. No phone PASS, public hosting, firewall/phone trust installation or later M6A claim follows from this acceptance.

---

# Task 6 — original run INCOMPLETE; 114/480 checks verified

**2026-12-09, user requested a result check.** Inspected the original run without restarting it, editing pinned sources or changing any original report/status file. **No eight-hour PASS:** `status.json` remains a stale RUNNING checkpoint at **114/480 checks / 6,780.234 seconds (1h 53m 0.234s)**, last update **2026-12-08 17:31:53 PST**, before the declared 23:38:52 PST deadline. Original PID 8328 is absent; CIM enumeration found **no overnight_review.py runner/worker process**. Stdout/stderr are empty and no final result exists. Windows last boot is 2026-12-09 17:36:15 PST, after the last checkpoint; the exact earlier termination time/cause remains UNKNOWN. Do not infer continued running, a clean eight-hour finish or a specific kill/sleep cause from the stale status or reboot observation.

Independent read-only audit `.local/m5-task6-audit-20261209.py` verified **all 114** contiguous samples and worker reports: PASS, matching 1 MiB write/read SHA-256, original volume/directory/marker identity, cleanup COMPLETE and WINDOWS_JOB_EMPTY for every completed worker. Maximum completed-sample gap **60.297s**. Original source digest still matches. No worker stderr; only the original marker remains in the owned storage directory. Observed peaks through the last checkpoint: runner working set **32,976,896 bytes (31.45 MiB)**, worker job committed memory **21,745,664 bytes (20.74 MiB)**. Current retained logical report footprint **171,060 bytes**, growth from initial footprint **169,591 bytes**. These are partial-run measurements, not eight-hour peaks; temperature/power remain unmeasured.

Retained separate audit `.local/m5-task6-audit-20261209.json` with all 114 report checksums and original status SHA-256 `62ef5b7a45d4a37c79ee903ca285ab5674ecd4117ddcdcd6c16fffbffbe71bcc`; separate actual process/boot receipt `.local/m5-task6-process-audit-20261209.json`. Original run `.local/m5-task6-8h-20261208-final/` is untouched and classified **INCOMPLETE_STALE_RUNNING** in the audit, not rewritten to PASS/FAIL. No application tests or workload rerun; this check used report/hash/identity/cadence validation and actual process inventory. Updated AGENTS, STATUS, M5, REQUIREMENTS and the overnight runbook; no source modification, commit/push/merge, host setting change or next gate.

**Next exact action:** report the incomplete run for user decision. Completing task 6 needs a separately started full declared-duration run with a new owned output directory after ensuring uninterrupted machine availability; do not resume, overwrite or combine these partial samples into an eight-hour PASS. No replacement run started from this status-check request. The [five-minute review and three exercises](M5-OVERNIGHT.md#validation-and-five-minute-review) apply to the partial evidence and explain stale RUNNING versus actual process state. Task 6 remains open; task 7/phone/M6A have not started.

---

# Task 6 — declared eight-hour run RUNNING; not yet an overnight PASS

**2026-12-08.** User accepted task 5 and requested merge then task 6. Committed task 5 as **`c278215`**, fast-forward merged accepted task 4/5 into main and pushed origin/main. [Hosted run 48187750697 PASSED](https://github.com/aladinle/hardware_validation_lab/actions/runs/48187750697). Main/origin are `c278215`; active task 6 branch `features/m5-overnight-review`. No task 6 publication or later phone/M6A gate is authorized.

Implemented [declared-duration runner/runbook](M5-OVERNIGHT.md), reusing the actual existing Windows directory check, Job Object supervisor and project venv. Standalone owned D: filesystem workload, **not portal allocation/end-to-end scheduling**. Declaration: **28,800 seconds / 480 checks / 1 MiB write+read every 60 seconds**, 128 MiB worker job-memory and observed runner working-set caps, 32 MiB retained report cap, fixed cooperative/observation deadlines, stop without retry on error/uncertainty/source/cadence mismatch. Source and original volume/directory/marker identity are frozen. No raw IO, USB E: IO, existing-file overwrite, service installation, sleep-setting change or native dispatch enablement. D: rechecked Healthy with about 365.9 GB free. Win32_TemperatureProbe inventory `.local/m5-task6-sensor-inventory-20261208.json`; no verified temperature/power metrics are invented.

Validation: final `python -m unittest discover -s tests -p test_overnight_review.py -v`: **4 PASS in 3.417s**, with actual contained short IO/memory, clean STOP, bounded policy and conservative interrupt cleanup. Log `.local/m5-task6-checks-20261208-final.log`; Ruff/whitespace passed. Initial smoke exposed the Windows venv launcher's second process and failed closed; corrected the job process bound to two. A three-second/three-check smoke passed with overnight flag false. An initial long-run preparation was cooperatively stopped after one check before refining suspend/interrupt safeguards; preserved `.local/m5-task6-8h-20261208/` as CANCELLED, cleanup COMPLETE. It is not overnight evidence. Final runner was tested before the final launch; do not edit it while active.

**Active final run:** `.local/m5-task6-8h-20261208-final/`, runner PID **8328** (launcher **22688**), actual start **2026-12-08 15:38:52 PST**, expected finish **2026-12-08 23:38:52 PST** (UTC 2026-12-09 07:38:52). Launcher receipt `.local/m5-task6-launch-final-20261208.json`; frozen source digest `a46ae1484f82bd6ea2550947be53c5c53e01da2a125bb22776a8d12f39f0ed55`. Verified actual process command and first successful IO checkpoint: **RUNNING, 1 check PASS, overnight_gate_passed=false**. Live `status.json`, `samples.jsonl`, bounded check JSON/error files; launcher stdout/stderr are the same directory name with `.stdout.log` / `.stderr.log` suffixes beside it. Keep the computer awake; no scheduled automation or automatic follow-on work was created.

**Next exact action:** inspect this original run's live checkpoint/PID without rerunning or changing sources. After the declared deadline, verify stopped process, final outcome, all 480 checks, actual duration/cadence, identity, cleanup and measured memory/disk; only then decide whether the overnight gate passed and present for user review. Stale RUNNING, interrupted/suspended/crashed or short runs are not PASS. If cancellation is requested, create this run's STOP file and preserve the resulting evidence. No task 6 commit/merge/push; no physical phone/LAN exposure. Changed task 6 files: AGENTS, STATUS, M5, REQUIREMENTS, new `scripts/overnight_review.py`, `tests/test_overnight_review.py`, `docs/M5-OVERNIGHT.md`. Five-minute demo and three exercises are in the [runbook](M5-OVERNIGHT.md#validation-and-five-minute-review).

---

# Task 5 — review accepted; merge authorized

**2026-12-08.** User accepted task 5 review and explicitly requested merge followed by task 6. Commit the accepted unit/review/runbook and fast-forward main, including its already accepted/published task 4 ancestor. Task 6 is the separate declared-duration overnight measurement gate, not M6A or phone exposure. Existing task 5 final service proof remains PASS; fresh Ruff/whitespace checks passed, origin fetched and main has no remote divergence. No repeat of completed physical phases or privileged service installation is needed.

---

# Task 5 — user-systemd recovery/logging PASS; ready for review

**2026-12-08.** At the user's explicit request, committed/pushed accepted task 4 as **`0e0e141`** on `features/m5-physical-reconnect-review`. [Hosted run 48186496309 PASSED](https://github.com/aladinle/hardware_validation_lab/actions/runs/48186496309). Origin feature branch matches this commit; no merge requested/performed, main/origin remain `e290422`. Publication receipt `.local/m5-task4-publication-proof-20261208.json`. Native source/physical proof and old immutable approvals remain preserved.

Then started the separately authorized task 5 on `features/m5-linux-service-review`, based on that published task 4 commit. Added [user-unit template](../deploy/systemd/hvl-heartbeat.service.in), opt-in actual review `tests/m5_systemd_review.py` and [service runbook](M5-SERVICES.md). Reused the existing identity/heartbeat client with no runtime/agent/protocol change or dependency. Existing Ubuntu WSL reports systemd PID 1, user manager running, systemd **255 (255.4-1ubuntu8.18)**, Python **3.12.3**. Ubuntu could not reach the Windows portal's loopback listener; kept all host/network settings unchanged and tested the real agent against a disposable **Ubuntu loopback protocol fixture**, not a fabricated hardware result or normal-portal integration.

Final command (from Windows, existing Linux project venv): `wsl -d Ubuntu -- '<repo-linux-path>/.local/m4-ci-linux-cli/bin/python' '<repo-linux-path>/tests/m5_systemd_review.py' --output '<repo-linux-path>/.local/m5-task5-systemd-20261208-verified'`: **PASS**, about 9.7 seconds including WSL command overhead. A real temporary user systemd unit first received HTTP 503, exited 2, restarted and sent an accepted heartbeat with PID **1665 / NRestarts 1**. Killed only its main process with actual SIGKILL; systemd restarted it with PID **1708 / NRestarts 2**, and it sent a second accepted heartbeat with the same agent identity and unchanged private state hash. Explicit stop left **inactive/dead, MainPID 0** and no further contacts over two seconds. Real journal includes rejection, exit, restart, SIGKILL and accepted-contact lines; fixture token absent. Private credentials were on native Linux temp storage, then deleted. Runtime unit unlinked/unloaded; follow-up `systemctl --user list-units --all 'hvl-review-*'` returned none. No root service/install/enable/linger, background hardware worker, normal database mutation or LAN exposure.

Retained `.local/m5-task5-systemd-20261208-verified/proof.json`, rendered unit and `journal.log`. Initial attempts found surrounding quotes invalid in WorkingDirectory, then corrected an assertion to the actual existing client's rejection text; both failed runs unloaded their units. Final source also records PASS only after successful unload and was rerun successfully. Ruff and `git diff --check` passed. The unit uses bounded 1,000 one-second idle contacts, Restart=on-failure, start-rate limiting and group termination; the actual review proves crash/outage recovery and stop, not exhaustion of every configured rate limit. No broad application regression rerun was necessary because runtime application code is unchanged; task 4's earlier physical/Windows/PostgreSQL evidence stays separately attributed.

Scope/limits: Linux **user service** recovery/logging verified; boot/system service persistence, Linux-to-normal-portal networking, Linux hardware execution and Windows SCM service installation are **unverified/unimplemented**. Windows foreground native execution was actually verified in task 4, not rerun here. Both normal-portal native switches remain off. Overnight and secure phone are separate future gates. Changed task 5 files: AGENTS, STATUS, M5, REQUIREMENTS, new M5-SERVICES runbook, unit template and review script. **No task 5 commit/push/merge. Next exact action: user review of this bounded task 5 patch and proof.** [Five-minute demo and three exercises](M5-SERVICES.md#five-minute-demo-and-exercises) cover actual outage/crash recovery, stop versus restart, and user/system/Windows service distinctions.

---

# Task 4 — review accepted; publication authorized

**2026-12-08.** User confirmed review PASS and requested commit/push, then task 5. Publishing the accepted FAT32 adapter/test and physical-evidence documentation on `features/m5-physical-reconnect-review`; no merge was requested. Fresh lightweight checks: Ruff and `git diff --check` passed; origin fetched with verified schannel TLS. Prior 20 storage/5 PostgreSQL live tests and actual USB proof remain the recorded validation, not rerun. Task 5 is the next bounded Linux service recovery/logging and documented Windows operation gate; overnight/phone remain separate.

---

# Task 4 — actual USB physical reconnect PASS; ready for review

**2026-12-08, user confirmed the same USB reconnected at E:.** Read-only health check confirms Kingston DT 101 II / disk 1 / USB / FAT32, non-boot/non-system/writable, **Healthy / OK / NOT Dirty**. Receipt `.local/m5-task4-usb-health-replug-20261208.json`. Ran the existing harness with `PHASE='resume'` through `.local/lab-local.ps1 manage` using PostgreSQL. Actual inventory and the existing directory marker match the original volume/registration. Replayed the sealed original completion, obtained fresh matching readiness and released the **same execution** `1dfd045a-b57d-4d14-964d-e52e2d367857`: one launch intent/Attempt, unchanged completion and all three downloaded output hashes, one NativeRelease, **0 held leases**, no duplicate registration. The queued allocation probe was cancelled through authenticated CSRF-protected HTTP with **0 Attempts**. Resume log `.local/m5-task4-resume-20261208.log`; proof `.local/m5-task4-physical-proof-20261208.json` is `COMPLETED_PHYSICAL_RECONNECT`.

Closed the controlled session: independently checked PostgreSQL has 0 active jobs/held leases and the probe is cancelled without an Attempt; restarted only the verified idle workspace portal with both native flags off. `.local/m5-task4-close-check.py` authenticated against the restarted portal and confirmed **storage dispatch OFF / network dispatch OFF**, login HTTP 200; final session receipt saved in the proof. No background native agent/scheduler is running. Kept the original marker in `E:\HVL_task4_20261208_9ccb7b35` and the original state/journal/evidence on D:. No further IO launch, reinitialization, forced release, repair, format or other-file write occurred during absence/reconnect.

Task 4's **bounded quiescent physical unplug/replug gate PASSED**. This does not establish power-loss-during-write safety, whole-device integrity, serial/CAN support, other USB devices, Linux service recovery, overnight or phone operation. Prior validation remains 20 storage tests + 5 PostgreSQL native live tests, Ruff and whitespace checks; these were not rerun or relabeled during the physical phases. Changed tracked files: AGENTS, STATUS, M5, REQUIREMENTS, `scripts/windows_storage.py`, `tests/test_storage_check.py`. No commit/merge/push, no hosted CI for this patch, no later gate started. **Next exact action: user review of task 4 patch and retained physical evidence.**

Five-minute review: open the [retained job](http://127.0.0.1:8765/projects/404a5474-2d19-465b-899c-94f0c1bc9dbf/jobs/f7c49b6c-4421-4af9-8005-0306fd1c3c50/), inspect actual 1 MiB hashes and stopped/cleanup evidence, compare attached/absent/replug snapshots in the private proof, inspect the one-launch/one-release receipt and cancelled probe, and confirm both native portal paths are off. Do not rerun phase commands against a completed proof. Three interview exercises remain in [M5's physical procedure](M5.md#physical-unplugreplug-review): physical disk versus drive letters, availability leases versus termination proof, and same-volume/marker plus fresh readiness versus trusting a drive letter.

---

# Task 4 — physical absence verified; awaiting same-device replug

**2026-12-08, user confirmed actual USB unplug.** Ran the existing phase harness with `PHASE='absent'` through the configured PostgreSQL launcher. Actual inventory no longer contains the original USB volume or E: mount, and E: path is absent. Replaying the original acknowledged result did not relaunch IO: original completion/download checksums remain unchanged, one launch intent, four original leases still held and no NativeRelease. Real local preflight returned BLOCKED / LOCAL_PROBE_FAILED (also OBSERVATION_CHANGED / RESOURCE_HELD). A scheduler scan refused another allocation; the queued same-device probe still has zero Attempts. Command log `.local/m5-task4-absent-20261208.log`; original proof now `AWAITING_PHYSICAL_REPLUG`. No application source changed in this phase; no commit/push or later task.

Next exact action: user reconnects the **same Kingston USB**, reports its drive letter; recheck health/bus/volume identity and original marker before `PHASE='resume'`. Preserve original journal/result/leases and do not initialize a new directory or execution. Then cancel the unallocated probe and restore native dispatch off after safe reconciliation. Physical reconnect remains pending. The five-minute demo and three interview exercises are in [M5's procedure](M5.md#physical-unplugreplug-review); this checkpoint verifies absence/blocking only. This phase changes AGENTS, STATUS and M5 documentation; prior application tests are not relabeled as rerun.

---

# Task 4 — actual USB IO PASS; awaiting physical unplug

**2026-12-08, after user repair.** Rechecked E: Kingston DT 101 II / disk 1 / USB / non-boot/non-system: **Healthy / OK, NOT Dirty**, same original volume identity. Proof `.local/m5-task4-usb-health-after-repair-20261208.json`. The first preparation attempt failed closed at root-handle verification with WinError 87 before creating an E: directory/marker or registration. FAT32 does not support the adapter's FileAttributeTagInfo query; replaced it with GetFileInformationByHandle using the same pinned handle. Reparse/type rejection, final-path verification, ancestor pinning and owned-file cleanup are retained. [Microsoft's corresponding FAT limitation](https://github.com/microsoft/STL/blob/main/stl/src/filesystem.cpp), [handle information API](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-getfileinformationbyhandle).

Validation: `python -m unittest discover -s tests -p test_storage_check.py -v`: **20 PASS in 2.222s**, including actual junction rejection and a new failed-query/reparse/type check. The first sandboxed run could not create its junction; the authorized rerun passed all 20. `lab-local.ps1 manage -ManageArgs @('test','lab.test_native_live','--noinput')`: **5 PostgreSQL tests PASS in 14.348s**, including real contained IO, cancellation, lost replies, restoration and controller death. Ruff passed. Logs `.local/m5-task4-storage-tests-20261208.log` and `.local/m5-task4-native-live-tests-20261208.log`. This source is **unpublished**; fresh explicit approvals pin worker SHA-256 `483856e7fd393446d716373762c95cb1bd3332e53e497bc51c428cc0a490cd5d`, without relabeling earlier approvals/results.

Actual normal-portal USB run: new owned directory `E:\HVL_task4_20261208_9ccb7b35`, registration `c96aecb0-c487-442c-b0c9-d0f32e8d6174`, job `f7c49b6c-4421-4af9-8005-0306fd1c3c50`, execution `1dfd045a-b57d-4d14-964d-e52e2d367857`. **1,048,576 bytes written/read, matching SHA-256, PASS, Windows Job Object empty, termination confirmed, cleanup COMPLETE, three authenticated downloads verified**. Only the original marker remains in the owned USB directory. Private journal, credentials and evidence are on D: under `.local/m5-task4-usb-20261208-9ccb7b35/`. The reviewed private phase harness `.local/m5-task4-physical-review.py` deliberately pauses only post-result readiness after the real result is acknowledged; it does not fake hardware absence. Four original leases remain held, no release recorded, one launch intent. A second same-device job `8ddb9ab0-12a4-46ac-aafd-3cb9b7ef24c2` is queued for the blocked-allocation check. No background scheduler/agent is running. Portal storage is enabled for this bounded session; network remains off.

**Next exact action:** user safely ejects and physically removes E:, confirms unplug; run harness `PHASE='absent'` in the same configured PostgreSQL shell. Require actual inventory/path absence, blocked preflight, unchanged evidence/one launch/four held leases and no allocation of the queued probe. Then ask same-device replug, recheck health/volume/marker, run `PHASE='resume'` to reconcile the same execution without IO relaunch, cancel the unallocated probe and restore both native flags off. Preserve the proof `.local/m5-task4-physical-proof-20261208.json`; do not rerun preparation or discard the journal. **Physical task 4 is pending, not PASS**; no power-loss-during-write coverage, whole-USB data validation or later M5 work is claimed. Changed tracked files: AGENTS, STATUS, M5, `scripts/windows_storage.py`, `tests/test_storage_check.py`; no commit/push. Five-minute demo and three interview exercises remain in [M5's physical procedure](M5.md#physical-unplugreplug-review).

---

# Task 4 — E: USB identified; awaiting healthy test target

**2026-12-08.** The user connected a USB at E:. Read-only disk/partition inspection confirms **disk 1, Kingston DT 101 II, USB, IsBoot=False, IsSystem=False**; C:/D: remain on the separate system/workspace NVMe disk 0. The first sandboxed volume probe could not access E:; the authorized unsandboxed read-only probe succeeded and reported the removable volume identity `win-volume-d61602f0a13309b160fdbc6b579557d30bc60129e627d3571981c1da1c98db9a`, capacity 1,999,257,600 bytes and 947,036,160 bytes available. Inventory `.local/m5-task4-usb-inventory-20261208.json`.

However, `Get-Volume -DriveLetter E` reports **FAT32 / HealthStatus Warning / OperationalStatus Full Repair Needed**. `fsutil.exe dirty query E:` confirms **Volume E: is Dirty**. Health/bus/boot metadata is retained in `.local/m5-task4-usb-health-20261208.json`. These checks did not change the USB. No test directory, marker, file, storage registration or execution was created on/for this target; no disk repair, dirty-bit clearing or formatting was performed.

Physical task 4 is still **NOT TESTED**. Asked the user to supply a different healthy USB or back up/repair E: and report when ready; do not perform the write/unplug sequence against the currently repair-needed filesystem. Native dispatch remains off. Next exact action: recheck the selected device's health and original bus/mount identity after the user's response, then continue the controlled reconnect procedure. This update changes documentation only; prior application/IO results are not relabeled as rerun. [Microsoft dirty-bit semantics](https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/fsutil-dirty), [filesystem-check/repair behavior](https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/chkdsk).

---

# Task 4 — physical reconnect preparation; awaiting equipment

**2026-12-08.** The user explicitly requested task 4 (physical unplug/replug). Inspected the clean Git state, instructions, canonical M5 gate and existing native stopped/evidence/release path; created `features/m5-physical-reconnect-review`. Main/origin remain `e290422`. No commit/push, native execution, device-state change or physical PASS is claimed.

Actual read-only checks: `python scripts/windows_inventory.py` observed only fixed C: and D: volumes; snapshot `.local/m5-task4-inventory-before-20261208.json`. `Get-Disk` and `Get-Partition` confirmed both are partitions on disk 0, **Samsung SSD 970 EVO Plus 1TB, NVMe, IsBoot=True, IsSystem=True**. No detachable USB storage target was identified. The first sandboxed CIM query lacked access; the same read-only metadata query succeeded through normal elevated approval, without changing host settings. The existing approved native pipeline can prepare bounded directory IO, preserve immutable evidence and retain leases while post-result readiness is unavailable; this code inspection is not physical unplug evidence.

Prepared the [physical reconnect procedure](M5.md#physical-unplugreplug-review). A missing required input remains: an owned detachable USB/SSD target, its mount letter, and the user's physical unplug/replug actions. Asked the user whether such equipment is available now. Do not choose C: or D:, disconnect the system/workspace disk, format/unmount a drive, initialize an existing directory, discard an original journal or release unknown ownership to manufacture a pass.

This follow-up changes AGENTS, M5 and STATUS only. Whitespace and procedure/roadmap consistency are its checks; no application tests or physical workload were rerun. Previous controller-death/directory-rename/simulator tests stay separately labeled and do not close task 4. The five-minute demo and three interview exercises are in the linked procedure.

Next exact action: after the user identifies and attaches an owned detachable device, re-inventory its bus/boot/system/mount identity, select a new dedicated directory, prepare the currently reviewed native release/explicit approvals/grants, and coordinate actual unplug/replug. Task 4 remains **NOT TESTED**, awaiting equipment and physical interaction. No later task was started.

---

# Task 2 — publication of task 3 integration

**2026-12-08.** At the user's explicit request to complete task 2 for the current code, verified the native source digest and all 18 retained output checksums, fetched origin with verified schannel TLS, committed task 3 as **`22c8060`**, fast-forward merged `features/m5-network-portal-agent` into main and pushed successfully. No force push or conflict resolution was needed. The [hosted run 48133713238](https://github.com/aladinle/hardware_validation_lab/actions/runs/48133713238) completed **successfully**, including package/schema/dependency/lint checks, portable network contracts, PostgreSQL regression, installed CLI HTTP verification and artifact upload. The explicit failure-demonstration step was skipped; archive-content inspection and deliberate-red M4 evidence remain open.

Post-merge source verification exposed Windows checkout newline conversion changing the byte-based native release digest. Added `scripts/*.py text eol=lf` alongside the existing agent/contracts/workloads rules and normalized tracked script bytes to LF. `git diff --ignore-space-at-eol -- scripts` confirms this follow-up changes no functional Python code. No existing report, approval or journal was relabeled. Measured the normalized release again: **10 actual Windows storage/network IO tests PASS in 31.524s**, `manage test lab.test_native_live lab.test_network_live --noinput`, log `.local/m5-task3-publish-lf-native-20261208.log`; **4 network contract tests PASS in 0.071s**. The six new normalized network executions retain 18 verified downloads, separately from older proofs. Native network release SHA-256 is `3c8c58c5547da5287310bbdd4b02db73310c401361a6ecb028266b6f38431c96`.

Publication receipt, normalized source digests and exact final hosted-run status are recorded in ignored `.local/m5-task3-publication-proof-20261208.json`. The LF/final handoff follow-up is checked with Ruff and whitespace validation and published under the same task 2 authorization. Changes in this follow-up are `.gitattributes`, script newline normalization and AGENTS/M4/M5/REQUIREMENTS/STATUS documentation. Hosted Ubuntu success is not Windows IO evidence; the actual Windows proof remains separate. Native execution stays default-off and task 4 has not started. [Five-minute demo and three exercises](M5.md#native-network-portal-and-agent) still apply; next exact action is separate continuation for task 4 with actual equipment.

---

# Task 3 — native network portal/agent integration

**2026-12-08.** Implemented the explicitly requested task 3 on `features/m5-network-portal-agent`, based on main `a3b07ab`. The user subsequently requested task 2 publication of this current code on 2026-12-08, authorizing commit/merge/push and hosted verification. Task 4 remains separate. Scope is a configured **loopback software endpoint on a Windows native agent**, not LAN/NIC qualification or physical hardware discovery.

Added project-scoped NetworkEndpoint, immutable NetworkPolicy and NetworkReadiness records; registration, enable/disable, separate endpoint/source approval, version publication/approval, explicit existing device/version grants and scoped CI requests. The Devices page links to **Loopback network endpoints**. Queue forms accept a granted approved version and deadline, never a new target. The local JSON must match the frozen approved configuration before poll and again inside the contained child before IO. New schema-3 assignments pin endpoint/configuration, policy/version, native source, journal, readiness, claim/epoch and four resources (agent/device/endpoint/shared worker capacity). Requests reuse Batch/Job/Run/Attempt with no fabricated CAN inputs. New PostgreSQL migration `0019_native_network` guards immutable identities/policy/receipts and their scoped pointers, and preserves required simulator inputs while allowing exactly one actual native kind with explicit `device_source`.

Reused the existing native journal, suspended Windows Job Object supervisor and PostgreSQL fencing/evidence/release path through explicit protocol hooks. Storage wire schemas remain unchanged. Lost result/release responses replay the sealed original execution; missing-ledger/recorded-intent recovery never relaunches. Result ingestion checks bounded metrics and samples, stores three immutable outputs plus versioned JSON, and releases only with confirmed stopped child, complete cleanup/evidence and a newer matching local-configuration attestation. Authority changes request stop; an unknown process/cleanup retains all four quarantined leases, including against administrator release. No heartbeat/receipt alone proves stopped hardware. Separate default-off `LAB_NATIVE_NETWORK_DISPATCH=1` controls this path; storage remains separately gated.

Actual verification (separate runs, not a combined final count):

- **296 PostgreSQL tests PASS in 107.623s**, including all existing real Windows storage tests and the new native network tests: `& .\.local\lab-local.ps1 test`. Log `.local/m5-task3-full-regression-final-20261208.log`. Native switches were off in the normal environment; integration test classes explicitly enabled their own paths in the isolated test DB.
- After the final dedicated typed envelope and database-portable device-choice adjustment, **18 focused network tests PASS in 18.635s**: `manage test lab.test_native_network lab.test_network_live --noinput`. Log `.local/m5-task3-final-network-20261208.log`. Includes role/project/list/direct/CI denial, approval/grant changes, CSRF form queue/cancel, idempotency, claim/fence/protocol separation, stale/replayed configuration receipts, immutable SQL evidence, two competing allocators, private bootstrap and actual contained IO.
- Final retained-evidence run: **5 actual network LiveServer tests PASS in 16.173s**, six real executions (PASS, assertion FAIL, in-flight portal cancellation/socket closure, lost committed result reply, lost committed release reply, actual controller-tree death/recovery) plus local-configuration drift rejection before endpoint traffic. Log `.local/m5-task3-network-evidence-final-20261208.log`. Each execution has one launch intent. Safe cases released all four leases; controller recovery recorded ERROR / UNKNOWN / unconfirmed termination, retained four leases and denied another allocation. These are controlled real loopback socket/process tests, not physical unplug tests.
- Sanitized versioned reports and all **18 checksum/size-verified downloads** from those six executions remain under `.local/m5-task3-evidence-20261208/<execution-id>/`; summaries/source digests are in `.local/m5-task3-network-live-proofs-20261208.json`. The test database/identities were destroyed normally, so these test IDs do not resolve in the normal portal. SQL-only fixtures use truthful unstarted CANCELLED/ERROR; no evaluated PASS is fabricated.
- **4 network contract/journal tests PASS on Windows (0.068s) and Ubuntu WSL (0.116s)** on the final envelope. Logs `.local/m5-task3-protocol-windows-final-20261208.log` and `.local/m5-task3-protocol-linux-final-20261208.log`. Existing **6 portable storage-journal tests PASS** in 0.375s. Linux contract tests do not establish Linux process containment or PostgreSQL scheduling correctness.
- Bootstrap rollback/private-file cleanup after a database failure: **1 focused test PASS in 0.123s**, `.local/m5-task3-bootstrap-final-20261208.log`. Bootstrap exports a new invitation in ignored private storage; it creates no grants, policy/version approval or execution. Existing agent identities/journals are preserved.
- Applied migration 0019 to the normal idle database after confirming both native switches off and no active jobs/held leases. Migration drift/applied-state, Django system checks, pip consistency, Ruff and whitespace checks passed. Reloaded only the verified workspace portal. Real login/CSRF HTTP verified the new page and scoped API (200, network disabled, zero normal network endpoints), cookie-only agent denial (401), ready (200), and **all five historical normal-portal storage results unchanged**. Proof `.local/m5-task3-portal-http-proof-20261208.json`.

Corrections found during validation: the first backend regression exposed PostgreSQL CHECK/NULL semantics for missing `device_source`; the guard now explicitly requires key presence and rejects ambiguous dual-native snapshots, with regression tests. A report test exposed impossible aggregate receive counts; completion validation now rejects them. Initial live-test delays were traced to the HTTP harness connection path; it now pins numeric loopback and disables proxies (the storage LiveServer host was similarly pinned). An interrupted isolated test DB was recreated using Django's normal test runner. No normal database was dropped or test failure relabeled as PASS.

Changed files: network protocol/agent; scoped network service/API/portal/template; native scheduler/bootstrap commands; models/migration/settings/routes; shared native dispatcher, evidence, journal and supervisor hooks; result metadata/templates; PostgreSQL/real-IO/portable tests; workflow contract-test command; AGENTS, M5, REQUIREMENTS and STATUS. No shipped `agent/`, `contracts/`, `workloads/` or simulator wheel source was changed. Shared native helper source did change, so **future native storage execution requires a fresh reviewed native source release/approval**; old versions/results/journals are not rewritten or silently rebound. Preserve the original worker release to reconcile any older outstanding execution. The normal portal currently has none held.

Limitations: native network execution is Windows-only; Ubuntu verified contracts only. No LAN target, TLS deployment, NIC/throughput/unplug, services, overnight or physical-phone work was performed. Signed-in browser viewport review was not performed; signed-in behavior/permissions/CSRF/downloads used real HTTP. The new source and workflow line have not run hosted CI. Normal portal leaves both native execution switches off and creates no actual network job outside the isolated test DB.

Publication requested on 2026-12-08: confirmed the native source digest still matches final real-IO evidence and all 18 retained output checksums; Ruff/whitespace and main/origin ancestry checks passed. Next exact action: complete the authorized commit/merge/push and hosted verification. Do not advance to task 4 (physical unplug/replug) without continuation and actual equipment. [Five-minute demo, local setup and three exercises](M5.md#native-network-portal-and-agent).

---

# Task 2 — network checkpoint publication

**2026-12-08.** Completed the user's explicit task 2 request. Confirmed the runtime/test/example/workflow hashes still match the task 1 review proof, Ruff and whitespace checks passed, and fetched origin with verified Windows schannel TLS. Local main and origin/main matched before publication. Committed the accepted network checkpoint as **`1238323`**, then `git switch main`, `git merge --ff-only features/m5-local-network-health` and `git -c http.sslBackend=schannel push origin main` all succeeded. This fast-forward includes the previously accepted portal opt-in ancestor `118d6d6`; neither accepted checkpoint remains outside main. No force push or conflict resolution was needed.

The [hosted run 48122391751](https://github.com/aladinle/hardware_validation_lab/actions/runs/48122391751) for `1238323` completed **successfully**: build, schema/dependency/lint and portable checks including the new network command, PostgreSQL regression, installed CLI real HTTP verification and artifact publication. The deliberate-failure demonstration was skipped; artifact contents were not independently inspected, so those earlier M4 evidence gaps remain open. Hosted Ubuntu checks do not replace the recorded Windows native IO evidence or establish LAN/hardware correctness.

Task 2's final follow-up updates AGENTS, STATUS, M5, M4 and REQUIREMENTS to record publication and actual CI evidence; it changes no runtime source. The earlier five-minute demo and interview exercises remain in [M5](M5.md#configured-loopback-network-health). Native dispatch remains default-off; this task launched no workload and made no host security/service change. Next exact action: separately authorized **task 3**, explicit endpoint policy/approval and native network portal/agent integration. No task 3 implementation was started.

---

# M5 configured loopback network health checkpoint

**2026-12-08.** Continued the authorized bounded local-network gate on `features/m5-local-network-health`. The previously accepted portal opt-in/label patch was committed as `118d6d6` and pushed to `origin/features/m5-native-portal-verification`; its [hosted run 47965301454](https://github.com/aladinle/hardware_validation_lab/actions/runs/47965301454) passed. It has not been merged into main; main/origin-main remain `4b249fd`. Task 1 technical review was completed on 2026-12-08 with no blocking findings in the declared standalone loopback scope. The user explicitly authorized task 2 commit/merge/push and hosted verification on 2026-12-08.

Added `scripts/network_check.py`, strict local configuration `examples/network/portal-loopback.json`, real socket tests and an unpublished CI test command. One configured literal `127.0.0.1` or `::1` endpoint is allowed: at most three sequential GETs, 1–10 second total IO budget, 100 ms socket slices, and a 256–8192 byte application receive cap per connection, including headers. Configuration rejects DNS names, non-loopback targets, URLs/credentials, query strings and path/header injection. The checker uses direct sockets, with no proxy, redirect, cookie/auth, decompression or retry. It accepts a deliberately narrow complete unencoded Content-Length HTTP profile. Only hashes, counts, timing and fixed reasons are reported; response bodies are not logged. Exit 0 is PASS, assertion mismatch is FAIL/1, and configuration/IO/timeout/cancellation is exit 2. Cancellation closes the socket and never manipulates hardware leases.

Actual verification:

- `.\.venv\Scripts\python -m unittest discover -s tests -p test_network_check.py -v`: **11 Windows tests PASS in 2.317s**, including actual IPv4/IPv6 loopback, three bounded GETs without DNS, wrong-body CLI FAIL/1, redirects not followed, oversized headers/body, malformed/truncated/ambiguous/encoded framing, a trickled response deadline, actual in-flight cancellation/socket close, pre-start cancellation and unavailable targets/configuration errors. Log `.local/m5-network-windows-tests-20261208-final.log`.
- `wsl.exe -d Ubuntu --cd '/mnt/d/Self Projects/Hardware Validation Lab' --exec python3 -m unittest discover -s tests -p test_network_check.py -v`: **11 Ubuntu WSL tests PASS in 1.976s**, including IPv6. Log `.local/m5-network-linux-tests-20261208.log`. These are loopback socket tests, not PostgreSQL scheduling evidence.
- Earlier tests exposed fixture issues (duplicate `port` argument and an incomplete oversized-header fixture) and Windows treating an unavailable port as a timeout rather than immediate refusal; these were corrected. Added a framing guard for invalid bodies on bodyless HTTP statuses before the final 11-test runs. The previous turn's rerun was not executed because approval review hit a usage limit; this continuation resumed through the same approval path successfully.
- `.\.venv\Scripts\python scripts/network_check.py --config examples/network/portal-loopback.json`: **actual local portal PASS/0**, three HTTP 200 responses with matching expected body SHA-256; **411 bytes sent / 1113 bytes read**, 0.125s total. Report `.local/m5-network-portal-20261208-final.json`. The first attempt correctly returned TIMEOUT/2 with zero bytes sent because the portal was stopped; its report is retained separately at `.local/m5-network-portal-20261208.json`.
- Both the D: workspace PostgreSQL cluster and portal were stopped. Started only the existing `.local/m2a-pg` PostgreSQL 18 cluster using `scripts/postgres-local.ps1 -Action start -Port 55449`, then the existing loopback portal with native dispatch off. No init/drop, host service installation, firewall or trust changes. Final normal database: native dispatch false, **0 held leases / 0 active jobs**; proof `.local/m5-network-runtime-20261208.json`. Django system check, Ruff and whitespace checks passed. The simulator wheel SHA-256 remains `261d88f8d5462654c091a10187270c0c9fac602e920257d3793597ed8ce27e47`.

Changed files: network checker, example endpoint policy, real socket tests, `.github/workflows/m4.yml`, AGENTS and M5/REQUIREMENTS/STATUS documentation. No ORM/model/migration or shipped simulator/native-storage package-source changes. Database/security/application regression tests were not rerun for this separate local CLI; the published portal patch's hosted regression is separate evidence.

Limitations: loopback health is not LAN connectivity, NIC performance, bandwidth qualification or physical unplug validation. Receive counts cap application reads, not all bytes an uncooperative peer might send on the wire. The trusted local JSON is configuration, not portal approval or a remotely submitted target. No network plugin was dispatched through the portal/agent; no Job/Attempt/result was fabricated for these CLI reports. No new browser/phone review, services, overnight work or subsequent milestone is included. The new CI line has not run hosted. PostgreSQL and the login portal are left running on loopback; native execution remains off.

Task 1 review completed on 2026-12-08: inspected strict configuration/target validation, actual socket request and receive counts, absolute receive deadline, cancellation/closure, HTTP framing and exit semantics, example configuration and CI invocation. No blocking defect was found within the trusted-local-config/loopback CLI scope; no runtime source change was needed. Re-ran `python -m unittest discover -s tests -p test_network_check.py -v`: **11 Windows PASS in 2.269s** and **11 Ubuntu WSL PASS in 1.933s**. Logs `.local/m5-network-review-windows-20261208.log` and `.local/m5-network-review-linux-20261208.log`. Re-ran the example against the real portal: **PASS/0, 3 requests, 411 sent / 1113 read bytes, 0.250s**; `.local/m5-network-review-portal-20261208.json`. Ruff and whitespace checks passed. `.local/m5-network-review-proof-20261208.json` pins the reviewed source/test/example/workflow hashes. Review follow-up changes AGENTS, M5 and STATUS only; original five-minute demo/exercises and broader limitations remain applicable. This is technical review completion, not a claim of hosted execution of the new network patch or authorization to publish it.

Task 2 publication was explicitly requested on 2026-12-08. Pre-publication validation confirmed all reviewed runtime/test/example/workflow hashes still match the review proof, Ruff passed and origin/main matches local main. Next exact action: complete the authorized commit/merge/push and verify hosted CI. Separate portal/agent network integration remains task 3. [Five-minute demo and three exercises](M5.md#configured-loopback-network-health).

---

# M5 controlled native portal verification

**2026-12-07.** The user authorized the four proposed portal tests. On `features/m5-native-portal-verification`, added explicit `LAB_NATIVE_STORAGE_DISPATCH=1` opt-in (default remains off), truthful enabled/disabled directory labels and `NATIVE_AWAITING_ALLOCATION` for executable queued work. Metadata-only versions remain non-executable. Replaced the login footer's obsolete no-execution claim with invite-only wording. The user confirmed review PASS and authorized commit/push and the next M5 gate on 2026-12-07. This checkpoint follows main `4b249fd`.

Used the normal loopback portal and PostgreSQL database, a newly enrolled dedicated agent and a new initialized directory: `.local/m5-portal-20261207-0ff77218/storage`. Registration `0d43ea42-d696-4a5e-8ae8-e908bde72ec1`, executable version `0a40c166-7f6c-40f2-9bfa-2aace71f2d0c`. Administrator approval of the adapter/version and explicit device/version grants were separate audited actions. Scope was 1 MiB / 10 seconds; no raw volume writes. Original registration/agent/journal were preserved.

Actual results:

- **Five normal-portal cases PASS** via real HTTP login/CSRF and storage-request forms: 1 MiB checksum check, cooperative cancellation after a contained child was durably recorded, lost result response, lost release response, and directory disappearance/restoration. Fault injection drops actual committed HTTP replies; it does not fabricate results. Each case has one Attempt and one launch intent, immutable evidence and confirmed cleanup/process termination; all four leases were released. The unchanged marker is the only remaining file in the dedicated storage directory.
- **15 authenticated output downloads verified** against stored sizes/SHA-256 and retained locally. All five versioned result APIs remain readable after dispatch is disabled, with actual Windows environment provenance. Final normal-database checks: **0 held leases, no reserved/running jobs**; assignment, claim, result and release audit events verified.
- `& .\.local\lab-local.ps1 manage -ManageArgs @('test','lab.test_native_storage','lab.test_native_dispatch','--noinput')` with native environment off: **28 PostgreSQL tests PASS in 4.413s**. Includes enabled portal labeling while metadata versions remain non-executable. Log `.local/m5-portal-focused-20261207.log`.
- `& .\.local\lab-local.ps1 manage -ManageArgs @('test','lab.test_native_live.NativeLiveTests.test_real_controller_death_before_completion_restart_quarantines_without_relaunch','--noinput')`: **1 actual Windows/PostgreSQL test PASS in 25.290s**. Real controller-tree death followed by journal recovery recorded ERROR / UNKNOWN cleanup / termination unconfirmed, retained all four leases and denied another allocation. This ran in an isolated test database so it did not quarantine the normal portal's shared D: volume. Log `.local/m5-portal-uncertain-controller-20261207.log`.
- `& .\.local\lab-local.ps1 manage -ManageArgs @('shell','-c',"exec(open('.local/m5-portal-review.py').read())")` ran the five real portal cases during the explicitly enabled session. Log `.local/m5-portal-review-20261207.log`; proof `.local/m5-portal-review-proof-20261207.json`. Private enrollment, journal and verified downloads remain under `.local/m5-portal-20261207-0ff77218`; credentials were not logged or committed.
- Final private database assertions and `python .local/m5-portal-after-http.py` passed. The assertion helper initially used the wrong AuditEvent field name, corrected to `target`; product execution was unaffected. After restoring the default-off portal, authenticated native poll returned **409 NATIVE_DISPATCH_DISABLED** and `/ready/` returned 200. Ruff and whitespace checks passed. A real in-app browser login screenshot was reviewed; signed-in viewport and physical phone review were not performed. Signed-in functional checks used real HTTP.

The native test session is **ended and disabled**. No native scheduler/agent service was installed or left polling. Results remain in the normal portal: [1 MiB PASS](http://127.0.0.1:8765/projects/404a5474-2d19-465b-899c-94f0c1bc9dbf/jobs/59bca5b9-4104-4841-80ee-bae42379b46c/) and [contained cancellation](http://127.0.0.1:8765/projects/404a5474-2d19-465b-899c-94f0c1bc9dbf/jobs/ff001c21-9ddc-4f62-a49c-4155e12d9f3d/).

Changed files: `web/config/settings.py`, `web/lab/native_storage.py`, `web/lab/storage_portal.py`, `web/lab/test_native_storage.py`, directory/login templates, AGENTS, M5 and STATUS. No migration or native package-source change. This closes the four requested controlled-test steps, not the wider M5 gate: physical unplug/replug, other adapters/network, services, overnight and physical phone checks remain unverified. Hosted verification of this accepted opt-in patch is the publication check.

Review accepted; commit/push and continuation explicitly authorized on 2026-12-07. Next exact action after publication: configured local endpoint health with bounded traffic/cancellation. Physical unplug, services, overnight and phone remain separate gates. [Five-minute demo and three exercises](M5.md#controlled-native-portal-review).

---

# M5.1/M5.2 native worker and recovery checkpoint

**2026-12-07.** At the user's request, pushed reviewed main `664de18`, then corrected the GitHub Actions service-port context and pushed `439ef29`. At that earlier checkpoint local main and origin/main were `439ef29`. The [normal hosted run](https://github.com/aladinle/hardware_validation_lab/actions/runs/47951338080) passed its PostgreSQL regression, installed CLI HTTP harness and artifact upload. Artifact ID 16119226057 was downloaded through the connector; archive contents were not independently inspected. Deliberate-red hosted execution remains open. This hosted run predates the new worker code.

Implemented the authorized M5.1/M5.2 portions on `features/m5-native-worker-recovery`; the user confirmed review PASS on 2026-12-07. The user explicitly authorized commit, merge and push on 2026-12-07. M5.1 adds durable native launch intent, suspended contained Windows execution, fixed bounded storage IO, immutable native evidence and proof-bound release. M5.2 adds same-journal recovery, exact lost-result/release response replay and directory disappearance/restoration. Unknown termination or cleanup retains all four quarantined leases and never relaunches. A backend claim receipt also prevents launching already claimed work after local journal loss. Post-result readiness uses a frozen observation-ID barrier, including equal Windows clock ticks.

`NATIVE_STORAGE_DISPATCH` remains hard-coded false in the ordinary portal. Actual IO tests explicitly enable it only in an isolated PostgreSQL LiveServer test environment with new dedicated directories. Applied migration `0018_native_release`; existing simulator package sources remain unchanged.

Actual verification (separate runs, not one combined count):

- Final backend: `& .\.local\lab-local.ps1 test -ManageArgs @('--exclude-tag','native_io')`: **272 PostgreSQL tests PASS in 75.736s**. Log `.local/m5-worker-recovery-backend-verified-20261207.log`. The private test wrapper forwards arguments while retaining its normal simulator-disabled setting; an earlier invocation through the manage action used the wrong simulator setting and failed an existing identity assertion.
- Real Windows integration: all **5 native LiveServer tests PASS in 267.524s**, covering 1/16 MiB IO, lost result/release responses, cooperative cancellation, actual controller termination, and directory disappearance/restoration. Log `.local/m5-native-live-tests-20261207-final.log`. Earlier attempts exposed a pre-launch cancellation race and leaked SQLite test-reader handles; both were fixed.
- After the final claim-receipt and observation-barrier changes, **33 focused PostgreSQL tests PASS in 5.777s**, then **2 final real IO/replay tests PASS in 159.432s**. Final IO log `.local/m5-worker-recovery-io-final-20261207.log`; actual proof summaries `.local/m5-native-actual-proofs-20261207.json`.
- Durable journal: **6 portable tests PASS on Windows and Ubuntu WSL**; protocol: **5 PASS on each**. Linux log `.local/m5-worker-recovery-portable-linux-20261207.log`. Windows bounded-storage regression: **19 PASS in 2.213s**, `.local/m5-1-storage-regression-20261207.log`.
- Ruff, Django system checks, migration drift/applied-state checks and dependency consistency passed. Simulator wheel SHA-256 remains `261d88f8d5462654c091a10187270c0c9fac602e920257d3793597ed8ce27e47`.
- Reloaded only the verified workspace portal after confirming no reserved/running jobs. `/ready/` and `/login/` returned HTTP 200. The normal database still refuses native scheduling, with **0 native Attempts and 0 held leases before/after**; proof `.local/m5-native-worker-runtime-proof-20261207.json`.

Changed files: native journal/agent and portable tests; storage checker/protocol; native dispatch/evidence/publication services and command; models/migration/routes; API/readiness/result views and templates; native PostgreSQL/Windows tests; workflow portable-test command; AGENTS, PLAN, REQUIREMENTS, M4/M5 and this status. The workflow adds the portable journal tests; hosted results for this checkpoint must be distinguished from the earlier 439ef29 run.

Limitations: no physical unplug/replug, raw-disk IO, network adapter, Linux service recovery, overnight measurement, physical phone or new browser viewport review. Cancellation/restart evidence is real Windows process/filesystem evidence, not hardware power-state proof. No normal-portal native job was launched. Checkout-based native source approval must be refreshed after source changes; the simulator wheel is not relabeled as a native release.

Review acceptance: the user confirmed M5.1/M5.2 PASS on 2026-12-07. This documentation-only update changes AGENTS.md, M5.md and STATUS.md, preserves earlier test evidence and does not rerun application tests or enable dispatch. Whitespace/consistency checks are the validation for this update. Publication was explicitly authorized on 2026-12-07. Committed the reviewed implementation as `216285a`, fast-forward merged into main and pushed to origin. The [hosted worker-checkpoint run 47955810966](https://github.com/aladinle/hardware_validation_lab/actions/runs/47955810966) passed build, schema/dependency/lint/portable checks, PostgreSQL regression, installed CLI HTTP verification and artifact publication. Windows-only native IO tests are skipped on the Ubuntu runner; their earlier real Windows evidence remains separate. Deliberate-red execution was skipped and archive contents were not independently inspected. This publication follow-up changes documentation only, checked with `git diff --check`; application tests were not rerun locally. Next exact action: separately authorized controlled native activation, keeping the remaining M4/M5 evidence gaps open. Remaining M5 subgates require their own continuation. [Five-minute demo and three interview exercises](M5.md#m51-and-m52--native-execution-and-conservative-recovery).

---

# M5 native allocation protocol checkpoint

**2026-12-07.** The user confirmed the request tests passed, authorized a code merge and asked for the next step. Committed the reviewed native request unit as `7442927` and fast-forward merged `features/m5-native-storage-requests` into **local main**, including its reviewed ancestors. Implemented the next unit on `features/m5-native-storage-allocation`. The user subsequently confirmed this allocation review passed and authorized its commit and fast-forward merge into local main. No push or publication was performed; hosted M4 verification remains open. The validation below records the actual earlier runs; merge acceptance did not rerun application tests or enable native dispatch.

Added gated native allocator/poll/claim/control and a one-scan management command using existing Attempt/Lease/Resource rows. Native allocations atomically lock/reserve agent, device, shared volume and the same global worker capacity used by simulation, with a monotonic common fencing clock. Added a schema-v2 execution envelope pinning journal, release, readiness, version and worker identity while retaining v1 preview parsing. Allocation/claim recheck current authority/approval/grants, policy/context, fresh contact/preflight and resource availability. Dedicated agent credentials are required; journal/package changes, simulator identity reuse and stale fences are rejected. Claim replay/redelivery reuse identity. Revocation or timeout requests stop/quarantine; acknowledgement never confirms termination or releases leases.

`NATIVE_STORAGE_DISPATCH` is hard-coded false with no environment opt-in. No executable release publisher, local native journal/worker, result ingestion or release path is enabled. Existing metadata versions never become executable by flipping a flag. Protocol tests use an explicit executable-version fixture only inside the test database; no physical process or native storage IO is launched.

Actual verification:

- `& .\.local\lab-local.ps1 test`: **264 PostgreSQL tests passed in 71.285 seconds**, with fresh test-database migrations. Log `.local/m5-native-allocation-regression-20261207.log`.
- Focused `test lab.test_native_dispatch lab.test_native_storage --noinput`: **25 passed in 4.188 seconds**. Sixteen allocation tests cover default refusal, atomic rollback after a third-lease fault, concurrent connections, exact redelivery/claim replay, source/credential/journal separation, stale preflight/contact, revocation/cancellation, timeout/fence quarantine, shared-volume contention, monotonic epochs and shared native/simulator capacity. Fixtures create no execution results.
- `unittest discover -s tests -p test_storage_protocol.py -v`: **5 passed on Windows and 5 passed in Ubuntu WSL**, each 0.001 seconds, including strict v2 parsing and separately versioned executable manifests. Linux log `.local/m5-native-allocation-protocol-linux-20261207.log`.
- Real local database protection check: the command refused while disabled, with **0 native Attempts / 0 unreleased leases before and after**. Proof `.local/m5-native-allocation-runtime-proof-20261207.json`. This proves the default gate, not physical execution.
- Reloaded the local portal after confirming no reserved/running production jobs. `/ready/` returned HTTP 200 and an anonymous POST to the new native-poll route returned HTTP 401. No native credential rotation or device execution was performed.
- Migration drift/applied-state checks, Django checks, dependency consistency, Ruff and whitespace checks passed. No migration was added. The original simulator wheel still verifies with SHA-256 `261d88f8d5462654c091a10187270c0c9fac602e920257d3793597ed8ce27e47`; its shipped modules were not changed.

Changed native ownership service/command/tests, protocol/parser/tests, settings/routes, native project-scope guard, owned-attempt readiness evaluation and workflow/coverage/M5 documentation. New functionality is backend protocol only. No real storage execution, process cancellation/termination proof, immutable native result, cleanup/release, reconnect/unplug, network, Linux service recovery, overnight or phone/browser viewport validation is claimed.

Next exact action after review: durable native journal and bounded child worker, pinning the real implementation in a new reviewed release, followed by immutable completion/evidence ingestion and conservative release, tested together before enabling dispatch. [Five-minute allocation review and three exercises](M5.md#sixth-checkpoint--gated-native-allocation-poll-claim-and-control)

---

# M5 native publication and pending request checkpoint

**2026-12-07.** Completed the reviewed readiness task as commit `205be52`, then started `features/m5-native-storage-requests`. Added native publication and durable pending requests, independent TestApproval/TestGrant/DeviceGrant checks, scoped CI requests, a typed native assignment contract and truthful portal status/cancellation. Current new changes remain uncommitted for review; no push or merge was performed.

Applied migration `0017_native_storage_inputs`: both input references can be absent for explicitly marked actual native requests, with a database check preserving required simulator inputs. Native requests use existing Batch/Job/Run identities and frozen snapshots, without fake CAN artifacts or results. They remain queued with `NATIVE_DISPATCH_DISABLED`; the simulator scheduler cannot allocate them. Readiness, resource fencing, physical cancellation/evidence and safe release are required at the upcoming native allocation/worker integration gate.

Actual checks run:

- `& .\.local\lab-local.ps1 test`: **248 PostgreSQL tests passed**, final run 71.619 seconds after scheduler deadline integration, with fresh migration application. Final log `.local/m5-native-requests-regression-20261207-final.log`; initial passing run `.local/m5-native-requests-regression-20261207.log` (72.010 seconds).
- `manage test lab.test_native_storage --noinput`: **9 tests passed**, final run 0.924 seconds after membership/binding guards. Includes publication/approval separation, all human roles and CI scopes, CSRF, policy bounds, replay/conflict and concurrent connections, snapshot/input constraints, simulator isolation and standard pending-request cancellation. An initial UUID-object normalization error was fixed before the passing runs.
- `python -m unittest discover -s tests -p test_storage_protocol.py -v`: **3 passed on Windows and 3 passed in Ubuntu WSL**, each 0.001 seconds, covering native/simulator separation, path/command rejection, fencing/resource identities, strict numeric/schema types and byte/time bounds. Linux log `.local/m5-native-protocol-linux-20261207.log`.
- Actual signed-in HTTP login/CSRF, native publication, separate admin approval, explicit audited admin device/version grants, portal pending request, API replay/conflict and portal cancellation passed. Review Job `685f061d-0b9f-4249-b8cc-f32cf5ed316e` is cancelled with no Attempt/outcome. Proof `.local/m5-native-http-proof-20261207.json`.
- Migration drift checks, Ruff, dependency consistency and whitespace checks passed. The simulator wheel still verified against the unchanged `contracts/`, `agent/` and `workloads/` modules (SHA-256 `261d88f8d5462654c091a10187270c0c9fac602e920257d3793597ed8ce27e47`). No physical IO checks were rerun or relabeled as new evidence.

Changed native protocol/service/tests, models/migration, storage API/routes/portal/forms/templates, native Job display, audited pending-request deadline handling in the scheduler, prepared CI command and workflow/coverage documentation. Reloaded the local portal only after confirming no reserved/running production jobs. A native version and explicit grants for the local review administrator remain available. Native agent credentials were not rotated or used to claim new physical evidence.

Next exact action after review: native resource allocation and claim/control contracts, durable journal/worker execution and result/evidence ingestion, verified together before enabling dispatch. Physical execution, browser viewport/phone, reconnect/unplug, network, Linux service recovery, overnight work and hosted M4 verification remain open. [Five-minute request demo and three interview exercises](M5.md#fifth-checkpoint--native-publication-and-durable-pending-requests)

---

# Readiness completion and native request continuation

**2026-12-07.** The user requested completion of the current readiness task and the next step. Restarted the existing D: PostgreSQL cluster, reran the 29 directory/readiness PostgreSQL tests (all passed in 2.037 seconds), four portable native readiness tests (passed in 0.039 seconds), Ruff, dependency consistency and whitespace checks. The 239-test full regression below remains historical evidence from November 24. Committed readiness as `205be52` and continued with native publication and durable request/assignment contracts; physical execution remains disabled until the worker and result path are verified together.

---

# M5 directory readiness checkpoint

**2026-11-24.** The user confirmed directory registration as PASS and requested its commit and continuation. Committed it as `b2b599a` and created `features/m5-storage-execution`. This new checkpoint implements the read-only readiness prerequisite. Physical assignment/journal/result integration remains separate because the existing execution contracts are explicitly synthetic. Current changes remain uncommitted for review; no push or merge was performed.

Added immutable adapter approval policies and native readiness attestations, scoped configuration/readiness routes, a fixed native CLI, dynamic thirty-second expiry and resource quarantine/held-lease checks. The portal supports CSRF-protected approval/revocation and displays reasons/expiry. Adapter approval identifies the five fixed native script contents and records bounded size/time parameters. No caller-supplied host path or command enters the backend. Applied PostgreSQL migration `0016_storage_readiness` with immutable policy/evidence and cross-registration pointer/credential guards.

The D: PostgreSQL cluster and portal were stopped when testing began. Started the existing workspace cluster on 127.0.0.1:55449 and the portal on 127.0.0.1:8765. The first migration command was cancelled while waiting on the stopped database, then rerun with a five-second connection timeout after startup. No schema drift remained.

Actual checks:

- `& .\.local\lab-local.ps1 test`: **239 tests passed on PostgreSQL**, 115.848 seconds, including fresh test-database migrations. Log `.local/m5-readiness-regression.log`.
- `manage test lab.test_storage_readiness --noinput`: **15 passed**, 1.215 seconds, after final CI/cross-project assertions. Coverage includes all human roles/CI mutation denial, CSRF, bounds, adapter changes, policy revocation, replay expiry, stale/new observations, free space, platform, credential/binding revocation, quarantine, an expired unreleased lease, and immutable SQL pointers/evidence.
- `python -m unittest discover -s tests -p test_storage_readiness.py -v`: **4 passed on Windows**, 0.043 seconds, and **4 passed in the existing Ubuntu WSL environment**, 0.174 seconds, covering approval mismatch before probing, negative reporting, lost acknowledgement and source digest changes. The initial test file had a multiline `with` syntax error, fixed before the passing run. Linux log `.local/m5-readiness-linux-tests.log`; this does not claim native Windows probing on Linux or Linux service verification.
- Actual signed-in portal/API/native checks: approved local adapter, observed PRECHECK_READY, failed missing-directory probe immediately blocked readiness, revocation denied the agent, reapproval created a new policy, and a fresh actual probe restored it. A later request verified natural expiration as BLOCKED/OBSERVATION_STALE. No directory file/marker changed. Proof `.local/m5-readiness-http-proof.json`.
- Migration drift/applied-state checks, Django system checks, dependency consistency and Ruff passed. The previous nineteen storage IO/four inventory tests are historical for this checkpoint; their implementation was not changed and they were not relabeled as rerun.

Changed models/migration, readiness service/API/agent routes, directory data and enable-reset behavior, portal/template, the native preflight CLI and its tests, prepared CI command and workflow/coverage/M5 documentation. No physical job/lease is allocated, no result is synthesized, and no quarantine or lease is cleared. PRECHECK_READY expires in thirty seconds; execution remains unavailable and hardware readiness stays NOT_EVALUATED. Browser viewport/phone, unplug/replug, overnight operation, Linux services, network and hosted M4 evidence remain open.

Next exact action after review: approved native workload and durable assignment/worker contracts using Job/Run/Attempt, resource fencing and cancellation/evidence, while preserving existing simulator package approvals and history. [Five-minute preflight demo and three exercises](M5.md#fourth-checkpoint--approved-expiring-directory-preflight)

---

# M5 directory registration checkpoint

**2026-11-24.** The user confirmed verification passed and requested a commit followed by the next unit. Committed bounded native storage checks as `1a60b39`, then started `features/m5-directory-registration`. No push, merge or hosted CI run was performed. The current registration unit remains uncommitted for review.

Implemented actual-device directory registration, scoped read access, audited administrator controls, a shared volume resource identity, immutable observations and a separate native-agent observation endpoint. Added migration `0015_storage_directory_registration` and applied it to the local PostgreSQL database. Added the Devices link and directory page, a read-only Windows CLI and a trusted local enrollment/bootstrap command. The bootstrap's private-export failure test verifies database rollback. Existing approved simulator package modules were left unchanged.

Registered the actual D: directory `.local/m5-storage` as **D directory review**, registration `a978e590-d7af-4fcb-a5f2-74c61a6272a1`, using a separate enrolled native agent. Private state is `.local/m5-directory-enrollment/`. An actual native marker/volume probe was accepted by the backend. Signed-in HTTP checks verified portal OBSERVED, idempotent registration, cookie-only agent rejection, disabled observation rejection and fresh observation after re-enable. Evidence is `.local/m5-directory-http-proof.json`. Restarted the local portal to load the new code after checking there were no reserved/running jobs.

Validation actually run:

- `& .\.local\lab-local.ps1 test`: **224 PostgreSQL tests passed**, 67.998 seconds, including a freshly migrated test database, concurrent registration, permissions, CSRF, immutable identity and replay checks. Log `.local/m5-directory-regression.log`.
- `manage test lab.test_storage_directories --noinput`: **14 passed**, 0.705 seconds, after the final Devices label assertion.
- Native `unittest` discovery: **19 storage tests passed**, 2.201 seconds, and **4 inventory tests passed**. Logs `.local/m5-directory-storage-tests.log` and `.local/m5-directory-inventory-tests.log`. Junction test ran outside the executor filesystem sandbox.
- `makemigrations --check --dry-run`, `migrate --check`, Django system checks, `pip check`, Ruff over web/scripts/tests and Git whitespace checks passed.

Changed the storage marker helper, added the observation script, backend models/services/API/portal/migration/bootstrap/tests, updated URLs, Devices labels/navigation, CSS and the storage template, and reconciled workflow/coverage/M5 documentation. This is registration and read-only observation only: `hardware_readiness=NOT_EVALUATED`, `execution_available=false`. No physical scheduler assignment, readiness/reconnect proof, unplug test, Linux service recovery, overnight measurement or browser/phone viewport check is claimed. Hosted M4 verification remains open.

Next exact action after review is to integrate a bounded native workload with explicit readiness policy, durable attempts, volume leases, cancellation and evidence, retaining quarantine on uncertain termination. [Five-minute directory demo and three interview exercises](M5.md#third-checkpoint--directory-registration-and-agent-observation)

---

# M5 bounded directory storage checkpoint

**2026-11-24.** At the user's request, committed all then-current project changes as `251299d` and started `features/m5-bounded-storage`. Implemented `scripts/storage_check.py` and `scripts/windows_storage.py` for the next M5 task. Selected and initialized a new dedicated `.local/m5-storage` directory on D: for the local review.

Actual CLI runs wrote, flushed, read and verified 1 MiB and 16 MiB files. Both reported PASS, matching SHA-256 and complete owned-file cleanup. A 17 MiB request returned exit 2. The directory retained only its original initialization marker. Proof is `.local/m5-storage-proof-20261124/`.

The nineteen focused Windows tests passed in 2.205 seconds. They cover native checksums, cancellation/deadline cleanup, collisions, low/changing free space, copied marker rejection, corrupt-read and cleanup fault injections, parallel runs, actual worker termination, directory rename prevention and a real junction. The initial metadata-only directory handle allowed rename; the final implementation pins every ancestor with read access and denies write/delete sharing. Junction creation required running the tests outside the executor filesystem sandbox. Linux passed four policy tests and explicitly skipped fifteen Windows tests. Logs are `.local/m5-storage-tests.log` and `.local/m5-storage-linux-tests.log`. Ruff and whitespace checks passed. Django regressions were not rerun for these standalone scripts.

Changed the two storage scripts, `tests/test_storage_check.py`, the prepared CI test command, workflow context and M5/coverage documentation. The next task is to register the selected directory with explicit grants and native-agent resource ownership before portal execution. Physical unplug/replug, other drivers/filesystems, Linux services, overnight measurements, network and phone operation remain unverified. Hosted M4 verification remains open. [Five-minute storage review and three exercises](M5.md#second-checkpoint--bounded-directory-storage)

---

# M5 native inventory checkpoint

**2026-11-24.** Committed the reviewed M4 changes as `1a1ad76` on `features/m4-github-verification` and started `features/m5-native-inventory`. M4 hosted workflow execution and artifact download verification remain open. M5 begins with the read-only native Windows inventory in `scripts/windows_inventory.py`.

Two actual probes observed fixed C: and D: volumes with stable GUID-derived identities, filesystem capacity and available space. Both returned `hardware_readiness=NOT_EVALUATED`. Four focused tests passed on Windows and Ubuntu WSL, covering identity normalization, invalid identity inputs, unsupported platforms and the ten-second deadline. The Linux CLI returned `UNSUPPORTED`. Ruff and Git whitespace checks passed. Snapshot evidence is `.local/m5-inventory-first.json`, `.local/m5-inventory-second.json` and `.local/m5-linux-inventory.json`. Django regressions were not rerun for this standalone tool.

Changed the inventory script and its focused tests, added `docs/M5.md`, linked it from PLAN, updated T09 coverage and active workflow context, and added the focused tests to the prepared CI workflow. The existing approved workload modules retain their M4 identities. The next task is to select the volume and dedicated directory for a bounded storage adapter. Registration, physical readiness, unplug/replug, real network checks, services, overnight measurements and secure physical phone review remain to be implemented and verified. [Five-minute M5 review and three exercises](M5.md#five-minute-review)

---

# M4 commit and M5 continuation authorization

**2026-11-24.** The user confirmed that the repaired paired demo and the full isolated M4 HTTP review passed, then requested a local M4 commit and the start of M5. The local verification evidence below remains current. Hosted GitHub workflow execution and artifact publication are still open. The M5 continuation request starts equipment inventory and adapter preparation while retaining that M4 limitation.

---

# Local M4 demo recovery

**2026-11-24.** The paired demo was blocked by an abandoned queued request and a completed PASS with four held reservations. The enrolled simulator credential had expired on November 17. Rotated it through the audited administrator service, retained the same agent and journal, sent fresh readiness, and released the acknowledged completed attempt through the normal simulator release service. Cancelled only the identified unallocated demo request. Earlier results remain available in history.

Updated the private `.local/local-demo.py` helper to check connectivity before submission, report blocking job IDs including completed jobs with held leases, and refresh readiness immediately before release. `& .\.local\lab-local.ps1 demo` then passed the missing-byte FAIL, linked PASS, verified report/JUnit collection and HTTP portal checks. The final project check found zero held leases and zero pending jobs. Reports are in `.local/demo/f2be130c301d/` and the log is `.local/demo-recovery-20261124.log`.

For a five-minute review, rerun the demo, open its printed comparison URL and inspect both downloaded reports. Three exercises are to explain why a completed result can retain reservations, why expired credentials require audited rotation, and why fresh journal proof is needed for release. The next action is the user's local demo review. Hosted M4 verification is still awaiting publication approval as described below.

---

# M4 GitHub verification branch

**2026-11-24.** Prepared `features/m4-github-verification` for the existing GitHub repository. The manual workflow in `.github/workflows/m4.yml` builds the wheel, runs PostgreSQL regressions and invokes `tests/m4_ci_review.py` with the API, scheduler, installed CLI and simulator on the runner. It uploads reports and packages after failures. Private credentials and journals stay outside the artifact directory. Existing uncommitted Audit Log and GitLab preparation changes are preserved on this branch.

The Windows PostgreSQL regression passed 210 tests in 100.103 seconds. Ubuntu WSL with Python 3.12 and PostgreSQL 16.15 ran 210 tests in 93.005 seconds, with 14 Windows-specific tests skipped. The initial Linux run exposed Windows platform and CPU throttle assumptions in the native evidence fixtures. Fixed those assumptions in `web/lab/test_dispatch.py`, `web/lab/test_evidence.py` and `web/lab/test_simulation.py`. The final retry fixture change also passed its focused Windows regression.

The installed-wheel HTTP harness passed on Windows and Linux. It checked missing-byte FAIL at offset 3 and linked PASS, digest/JUnit collection, lost submit reply, deadline with four leases held, service isolation, token rotation and API outage behavior. Workflow YAML structure, Bash syntax, package builds, dependency checks and Ruff passed. The Linux test cluster was stopped cleanly after verification. Logs are `.local/m4-final-regression-20261124.log`, `.local/m4-ci-review-20261124c.log` and `.local/m4-linux-check.log`. The final Linux reports are in `.local/m4-linux-ci-reports/`.

The branch is awaiting approval to commit and publish its current changes and run the hosted workflow. The repository instruction requires explicit authorization for commits and pushes. Hosted artifact publication and download verification remain the final M4 gate. The [GitHub run instructions](M4.md#github-actions-verification) describe the deliberate red workflow and subsequent green workflow, with independent FAIL/PASS report pairs. The [five-minute demo](M4.md#five-minute-walkthrough) and [three interview exercises](M4.md#three-optional-exercises) cover the expected outcomes and ownership checks.

---

# M4 hosted CI preparation

**2026-11-10.** Connected the GitLab simulator job to the root pipeline in `.gitlab-ci.yml` and `examples/ci/gitlab-simulator.yml`. The package stage supplies the wheel to PostgreSQL platform verification and the protected manual simulator job. The simulator job installs the wheel and requests artifact upload even when the CLI exits 1. [Hosted verification instructions](M4.md#hosted-verification)

Local checks passed for YAML structure, all three Bash scripts, package build, wheel installation and `hvl-ci --help` in an Ubuntu WSL virtual environment. The first PostgreSQL test launch timed out while the workspace cluster was offline. After restarting it, `& .\.local\lab-local.ps1 test` passed all 210 tests in 86.363 seconds. See `.local/m4-ci-postgres-2026-11-10.txt`.

The next step is to select an authorized CI project and runner with access to an isolated simulator API. The configured origin is GitHub. Hosted pipeline execution and artifact publication are pending. Use the [five-minute M4 walkthrough](M4.md#five-minute-walkthrough) and [three review exercises](M4.md#three-optional-exercises) for the local demonstration.

---

# Audit Log paging

**2026-11-10.** The project Audit Log shows 25 events per page and lets administrators browse beyond the former 100-event limit. The view sorts by newest timestamp and uses the event ID to break ties. Project administrators see events for their own project. Platform administrators can also see platform events. New events can shift the page boundaries as they arrive.

Changed `web/lab/views.py`, `web/templates/portal.html` and `web/lab/tests.py`. The PostgreSQL portal test suite passed all 39 tests, including an event beyond the old limit, tied timestamps and access checks. Django system checks and Ruff passed. After restarting the local portal, signed-in HTTP requests verified the forward and back links and row counts against 75 visible events. No browser viewport check was run.

For a five-minute walkthrough, refresh **Audit Log**, note the event range, select **Next page**, then use **Previous page** to return. Try an invalid page number and confirm it returns to page 1. Three interview exercises are to explain why scope is applied before counting, why event ID breaks timestamp ties, and how new entries can shift offset page boundaries. The next action is to review the paging in the local portal.

---

# D: checkout — PostgreSQL and local simulator handoff

**2026-11-09.** Provisioned a fresh PostgreSQL 18.1 database `hardware_lab_local` in the D: checkout's dedicated `.local/m2a-pg` cluster. PostgreSQL listens on `127.0.0.1:55449` with SCRAM; the Django portal listens on `127.0.0.1:8765`. The earlier checkout and its databases were left intact. Local runtime files are Git-ignored; the workspace's `.local` directory grants access to the Windows account, SYSTEM and administrators only.

| Check | Actual result |
| --- | --- |
| Setup and schema | Verified the authenticated PostgreSQL connection and loopback address; applied all migrations through lab 0014. Migration drift, pending migration and Django checks passed. |
| Regression | `& .\.local\lab-local.ps1 test` passed 209 tests in 89.202 seconds against PostgreSQL in a separate Django test database. The first run inherited dispatch enabled and failed the dispatch-off assertion; the launcher now sets dispatch off for tests. See `.local/postgres-tests-final.txt`. |
| Dependencies | Created a fresh project venv, reused the exact locked dependencies from the earlier local checkout after PyPI TLS verification failed, built and installed the 0.8.0 wheel and passed `pip check` and Ruff. TLS verification and system trust were unchanged. |
| Live simulator | The installed CLI, scheduler and Windows agent produced missing-byte FAIL (exit 1, normalized offset 3) and linked PASS (exit 0). Collection verified report sizes and digests; both runs produced JSON, JUnit and human summaries. Audited release freed the leases after acknowledged idle proof. Private results are under `.local/demo/04150ff71e5d/`. |
| Portal | Live same-origin sign-in, authenticated comparison, static CSS, private cache headers and POST logout passed; null-Origin logout was rejected. No new browser viewport or phone review was performed. |

Only this status document changed in Git. The machine setup added `.venv`, the local cluster, wheel, logs, simulator state, login and evidence under `.local`, and the private helpers `.local/lab-local.ps1` and `.local/local-demo.py`. The initial CI principal owned by the platform superuser could submit but received 404 on job read; its completed evidence was preserved, its allocation released through the normal workflow, and its token revoked. The working CI principal belongs to a separate project Operator with explicit grants and no interactive password.

## Five-minute local walkthrough

1. Open the [local portal](http://127.0.0.1:8765/login/) in a regular browser and sign in using `.local/demo/login.json`. Open **Local CAN Simulator → Results**. The exact comparison URL for the measured pair is in `.local/demo/04150ff71e5d/links.json`.
2. Open the failure and download its JSON report. Compare it with the linked PASS. The same run's `missing/junit.xml` and `fixed/junit.xml` are in the local evidence directory.
3. From the project root, run `& .\.local\lab-local.ps1 demo` for a fresh pair. It starts the bounded CLI, scheduler and agent operations, checks both reports and prints a new comparison URL. Run it when there are no pending jobs. A continuous scheduler or poller is not left running.
4. To queue a portal job yourself, choose the approved synthetic CAN version, the CAN fixture simulator, `expected-header.hex`, and either `actual-missing.hex` or `actual-pass.hex`. After queuing one job, run:

   ```powershell
   & .\.local\lab-local.ps1 poll
   & .\.local\lab-local.ps1 manage -ManageArgs @('scheduler', '--confirm-simulated')
   & .\.local\lab-local.ps1 poll
   ```

   After a clean, acknowledged run, release it before reusing the station. Replace `JOB_ID` with the ID in the job URL:

   ```powershell
   & .\.local\lab-local.ps1 poll
   & .\.local\lab-local.ps1 manage -ManageArgs @('simulator', 'release', '--actor', 'lab-admin@localhost.test', '--job', 'JOB_ID', '--confirm-simulated')
   ```

To restart after a reboot, run `& .\scripts\postgres-local.ps1 -Action start -Port 55449` if the workspace cluster is stopped, then `& .\.local\lab-local.ps1 serve` in a separate PowerShell window. [Readiness](http://127.0.0.1:8765/ready/) checks the connection and migration state.

Three interview exercises: explain why the fix gets a new key and links to the original job; show how JUnit distinguishes a measured missing byte from an infrastructure error; explain why simulator reuse requires acknowledged completion and fresh idle proof.

## Next gate

Hosted M4 verification still needs an explicitly authorized CI runner/environment to run the FAIL/fix PASS pipeline and publish its artifacts. M5 has not started. Ubuntu on WSL2 is available and reports systemd as PID 1, which is a prerequisite check only. Windows listed no removable volume in the read-only check; no physical adapter or writable test target was verified. After the hosted gate is resolved and M5 is explicitly requested, identify one owned device and a dedicated test directory for the first bounded adapter, then verify actual Linux service recovery. Secure LAN and physical phone testing remain separately authorized.

---

# M4 local CI and reporting review

**2026-11-09.** M3C was merged into local main as `2d53455` from feature commit `12056ad`. The user approved merging the local M4 implementation from `features/m4-ci-reporting` and cloning the repository to drive D. The checks below are from the implementation review.

| Check | Actual evidence |
| --- | --- |
| PostgreSQL regression | `manage.py test lab -v 1 --noinput` passed 209 tests in 84.635 seconds on PostgreSQL 18.1. The tests cover scoped report queries, deliberate rerun identity, corrupt-download handling and distinct JUnit failure, error and skipped cases. Fresh schema, migration drift and system checks passed. M4 adds no migration. |
| Installed CI command | Built with `python -m build --wheel --no-isolation` and installed the wheel in a separate CLI environment. Ran `hvl-ci` over loopback HTTP against PostgreSQL, the scheduler and an installed Windows simulator agent. The missing-byte fixture returned exit 1 with offset 3 in its downloaded report. The linked fixed run returned exit 0 and retained the earlier FAIL. Both produced JSON, human details, JUnit and digest-verified evidence. |
| Lost reply and deadline | Dropped the first successful submit reply at the test client's transport boundary. The actual HTTP retry returned the same job and PostgreSQL contained one request for that key. A one-second CLI wait on a reserved job requested cancellation, reported uncertainty and left all four leases held. |
| Permission and outage | A different service principal could read neither the job nor its output. Rotating the original principal's token denied the old token and let the replacement read the earlier result. Stopping the isolated API produced ERROR with exit 2. |
| Portal | Compared real FAIL and PASS records in the in-app browser with a 390×844 override. The document width was 375 px with no horizontal overflow. The failed job displayed report download links. The CLI exercised the actual download, and the deadline test exercised cancellation over HTTP. |

Changed the installable `lab_ci` command, accepted job provenance, scoped history API and Results page, and the optional GitLab simulator example and overnight manifest. Ruff, dependency and documentation checks passed. Private evidence is in `.local/m4-pg.txt`, `.local/m4-native-final.txt`, `.local/m4-native-final-proof` and `.local/m4-phone-comparison.jpg`. Review credentials were retired and the isolated servers stopped.

The evidence covers local Windows simulation and a browser viewport. Hosted GitLab runner execution and artifact publication remain open parts of the M4 gate. Hosted verification requires an explicitly authorized CI environment before moving to M5. [Five-minute walkthrough and exercises](M4.md)

---

# M3C coordinated reservations review

**2026-11-09.** M3.4–M3.7 were merged into local main as `93c4bab` from feature commit `a6ec7c3`. M3C is implemented for review on `features/m3c-coordinated-reservations`.

| Check | Actual evidence |
| --- | --- |
| PostgreSQL regression | `manage.py test lab -v 1 --noinput` passed 205 tests in 83.763 seconds with the actual 0.8.0 wheel. The final M3C-focused run also passed, including the additional CSRF-protected portal form test. |
| Contention and fairness | Two actual scheduler processes competed for the same two devices in opposite orders with two worker slots. The older job received the whole set. The other job held no leases. A blocked group's younger overlapping job stayed queued while an unrelated station advanced. |
| Full rollback | A PostgreSQL trigger in the isolated test injected an error after the second lease insert. The attempt and both inserted leases rolled back, and the job stayed queued. Removing the test trigger let the complete six-lease set reserve normally. |
| Native loopback execution | The installed Windows agent handled both devices under one execution ID. Two polls produced one native launch and one replay. A shared station key was reserved once, for five total leases. Explicit clean release freed all five before the reversed request reserved them. Detach of the secondary device during a later run produced confirmed CANCELLED and kept all five leases held in quarantine. |
| Permissions and schema | API idempotency survived device-list reordering. Revoking the secondary grant denied current reads and blocked queued dispatch. The browser form required CSRF. Migration 0014 applied on fresh PostgreSQL, with no drift. System checks, Ruff, both dependency checks and documentation checks passed. |

Changed submission and read authorization, PostgreSQL coordinated device membership and migration 0014, allocator and release/control checks, and the portal form and job status. Private logs are `.local/m3c-pg.txt`, `.local/m3c-focused.txt` and `.local/m3c-native.txt`. The native review used its own loopback server and retired only its own credentials, with leases, SQL results and journals retained.

The implementation reserves 2–20 configured simulator devices on one agent for one approved workload. The live review exercised a two-device set. Portal verification used Django HTTP tests. Cross-agent coordination, physical execution and external deployment are outside this evidence.

Review M3C before approving a merge or starting M4. [Five-minute walkthrough and three exercises](M3C.md)

---

# M3.4–M3.7 review

**2026-11-09.** The approved M3.1–M3.3 merge is local main `065ae56`, from feature commit `ab49e65`. M3.4–M3.7 are implemented on `features/m3.4-m3.7-batches-schedules` for review.

| Task | Actual evidence |
| --- | --- |
| M3.4 | An installed agent ran the worker-crash profile and stored ERROR. Explicit release with acknowledged idle proof queued the retry after backoff. The retry stored PASS under a new execution ID and retained the original ERROR. Replaying the old release left the new attempt's four leases held. A live grant revocation produced a confirmed native CANCELLED result. |
| M3.5 | Django portal and v1 batch checks exposed queued and cancelled items independently and filtered a revoked item's row. The native load review submitted five 20-item batches. Job snapshots and batch identity are protected by PostgreSQL, and attempt-specific report URLs preserve access to earlier results under current grants. |
| M3.6 | Daily occurrence tests covered the spring gap, fall fold, idempotent create, missed runs and grant revocation. Two real scheduler processes competed for a due occurrence in local PostgreSQL and produced one batch. Restarting the API and running the schedulers again left one occurrence. |
| M3.7 load | Final harness recorded 100 jobs, 100 attempts and 100 native launches. There were zero observed duplicate launches or conflicting active leases. Outcomes were 80 PASS and 20 missing-byte FAIL. Peak queue depth was 100 and peak held leases was eight. The 50 paired assignment rounds took 0.929 s median, 1.203 s p95 and 1.500 s maximum, including scheduler process startup. The review repeated three uploads and replayed one lost assignment reply and one lost result acknowledgement across two API restarts. |
| M3.7 faults | Real native workers overlapped on independent stations. An agent exit after launch left its journal uncertain with one launch and no result. It retained all four leases across API and agent restart, and the next job on that device stayed queued. In a separate case a late sealed PASS replayed after an API restart and was safely reconciled. Cleanup failure preserved PASS while quarantine denied release. |
| PostgreSQL regression | `manage.py test lab -v 1 --noinput` with the actual 0.8.0 wheel passed all 200 tests in 82.039 seconds on PostgreSQL 18.1. Fresh migration, migration drift, Django system, Ruff and both environment dependency checks passed. Applying 0013 to the earlier isolated stress database preserved its 100 results and scheduled occurrence. |

Changed PostgreSQL migrations 0012–0013, the allocator and retry release path, historical reports, scoped batch page and API, schedule services and API, settings and focused regressions. The native package and wire protocol remain compatible with 0.8.0. The review uses simulation on Windows, local PostgreSQL and loopback HTTP. Batch rendering was checked through Django HTTP tests. Docker, physical hardware and cross-host load are outside this evidence.

The repeatable `tests/m3_stress.py` harness uses two independent Windows agents and two scheduler processes per round. Private review output is in `.local/m3-stress-final.txt` and `.local/m3-stress-final/metrics.json`. Fault review logs are `.local/m3-fault-final.txt` and `.local/m3-uncertain-final.txt`. The review scopes retire their own credentials and retain SQL records and journals.

The next action is to review M3.4–M3.7 and approve its merge if satisfied. M3C coordinated multi-device reservation is the next separate gate. [Five-minute demo, commands and exercises](M3_4_7.md)

---

# M3.1–M3.3 scheduler review

**2026-11-09.** M3.1 safe assignment, M3.2 parallel scheduling and M3.3 recovery are implemented on `features/m3.1-m3.3-scheduler-recovery`, based on local main `3a23a0f`. The branch is ready for review.

| Task | Evidence |
| --- | --- |
| M3.1 | Two scheduler processes on PostgreSQL competed for one queued job with two slots available. SQL retained one attempt and four held leases. Regression tests also cover immutable lease identity/release, stable claims and stale ownership rejection. |
| M3.2 | Two scheduler processes allocated independent stations while 21 same-device jobs and a shared-station job remained queued. Two installed Windows agents then ran at the same time through live loopback HTTP. The first journal still recorded RUNNING after the second worker had sealed its result. |
| M3.3 | The second agent exited before sending its completion receipt. Injected lease expiry in the isolated database kept all four leases held. After restarting the review API, the same installed agent replayed the original PASS with one recorded launch, then an administrator released it using fresh acknowledged idle proof. Unclaimed reservations and stale execution contact are covered by PostgreSQL regressions. |
| Regression and schema | `manage.py test lab -v 1 --noinput` passed 193 tests in 76.833 seconds on PostgreSQL 18.1 with the actual installed 0.8.0 wheel. The additional stale execution contact regression passed separately in 1.263 seconds. Fresh migrations, migration drift and Django checks passed in the final native review database. Ruff and both environment dependency checks passed. |

Results are retained in ignored `.local/m3-pg-final.txt`, `.local/m3-contact.txt`, `.local/m3-native-final.txt` and `.local/m3-native-final-proof`. The live review used `scheduler --confirm-simulated`, the installed `agent.poller`, and the existing audited simulated release service. It retired only the isolated review agents and stopped only the API processes it launched.

Changed the scheduler, recovery and evidence services, station status, simulator capacity setting and Compose environment, PostgreSQL lease identity migration 0011, and focused tests. Native agent source and protocol are compatible with the existing 0.8.0 package. The default remains one slot. Parallel review used two slots. Uncertain journals and legacy/detach/cleanup quarantine stay held. Evidence is local PostgreSQL and native Windows simulation. Browser, Docker, physical hardware, the 100-job M3 gate and comprehensive distributed failure coverage were outside this review.

Review the branch using the [five-minute demo and three exercises](M3_1_3.md). M3.4 cancellation and retry is the next task after review and explicit continuation.

---

# M2B.8 simulator portal review

**2026-11-09.** The user authorized the M2B.7 merge and M2B.8 implementation. Committed M2B.7 as `420817b` and merged it into local `main` at `8b6d767`. The user subsequently approved the M2B.8 merge into local `main` from `features/m2b.8-simulator-portal`. The integration checks below are from the implementation review.

| Check | Actual evidence |
| --- | --- |
| Django/PostgreSQL | `manage.py test lab -v 1 --noinput`, with `LAB_B2_REVIEW_WHEEL` set to the fresh 0.8.0 artifact. All 188 tests passed in 58.972 seconds with no skips. Includes compatibility tampering, queue replay, CSRF, scoped status/cancel and revocation. See private `.local/b8-pg-final.txt`. |
| Schema and tooling | Fresh migrations applied in isolated review databases. `makemigrations --check --dry-run`, `migrate --check`, Django checks, both environment dependency checks, Ruff and JavaScript syntax checks passed. M2B.8 adds no migration. |
| Installed native matrix | 21 isolated cases completed with real loopback HTTP, PostgreSQL and an installed Windows 0.8.0 agent. CAN substitution, missing, extra and leading insertion stored FAIL. Invalid hex and empty normalized payload stored ERROR. Inherited cases covered cancel, timeout, malformed output, crash, disconnect, detach, revocation, cleanup, replay, and the other simulated IO models. Private logs in `.local/b8-matrix.txt` and case proof JSON. |
| Live browser | Signed in and queued two jobs through the approved version form. Native execution stored PASS and missing-byte FAIL. The open request updated automatically from Queued to Completed with the respective outcomes. An explicit safe release separated the first and second assignment epochs. The browser opened the authorized versioned JSON report. The desktop capture is `.local/b8-browser-fail.jpg`. A 390×844 browser override showed PASS at 375 px content width with no horizontal overflow. |
| Download and cancellation | Browser download capture timed out. The authenticated Django artifact request returned attachment HTTP 200 with the stored digest, one missing byte at normalized offset 3 and zero overlap mismatches. The anonymous request returned 401. Queued cancellation and CSRF were checked in Django tests. Running cancellation was checked with a native worker in the matrix. |

The previous wheel failed byte verification against the current checkout. Built a fresh 0.8.0 wheel with `python -m build --wheel --no-isolation --outdir .local/dist-b8-review`, installed it in a clean native virtual environment and used it for the isolated review. The package source is unchanged from the M2B.7 merge. The two incomplete preparation databases were archived before fresh setup. Review credentials were retired while retaining SQL evidence and journals.

Changed Django routes/forms/views and job status/cancellation integration, portal/queue/job templates, responsive CSS and the polling script. Added the focused PostgreSQL portal tests and extended the guarded native matrix helpers. The test harness stops only the Windows review server process tree it launches.

Desktop and phone-width checks were browser viewport checks. Physical phone testing, a full keyboard audit, physical execution, Docker, hosted CI and distributed recovery remain outside the measured evidence. The user can review [the five-minute walkthrough and exercises](M2B_8.md). The next action is to review the M3 task breakdown and authorize the first task.

---

# M2B.7 checkpoint - 2026-11-06 (America/Los_Angeles)

## Outcome and approval boundary

**M2B.7 is implemented locally for review on `features/m2b.7-simulator-cancellation-readiness`.** User explicitly requested features/ instead of codex/. Initial checkout was clean main at 946eebb0ba67ba6d70b9afad89eb0d08765f1541, matching local origin/main: user feature commit 67090ea and merge 946eebb completed .6. Created the requested branch without changing main. No .7 commit/push/merge, no .8 implementation or full simulator-MVP claim. Older checkpoint authorization statements below are historical.

Added explicit simulated attach/detach/fixed fault profiles, actual host/journal readiness observations, distinct cancellation request/ACK/confirmed stop, a narrowly scoped stop/evidence path after requester revocation, and audited proof-bound administrator release of safe simulated allocations. Old attempts and outcomes remain immutable; new jobs receive new IDs/epochs after safe serial reuse. Added file, network-trace and communication-trace models through the fixed registry, without plugin-specific scheduler cases or arbitrary host/network access. Physical readiness is always unknown/not evaluated; legacy/uncertain/quarantined allocations are not force-released.

## Actual commands and results

| Check | Actual result |
| --- | --- |
| Full `manage.py test lab --noinput -v 2`, real PostgreSQL, LAB_B2_REVIEW_WHEEL = final 0.8.0 wheel | **185 tests passed in 49.595s, no skips**, `.local/b7-pg-final.txt`. Baseline 170 plus 15 new simulator/cancel/readiness/release/plugin/publication tests, including actual concurrent PostgreSQL release connections |
| Initial focused safety group | 38 dispatch/evidence/simulation tests passed in 12.526s, `.local/b7-safety-initial.txt`. Follow-up tightened package/journal readiness proof, redacted private execution references from device observations and added concurrency/publication coverage before final full run |
| Build and clean native environment | Actual 0.8.0 sdist/wheel, `python -m build --no-isolation --sdist-extract-dir .local/build-b7-final --outdir .local/dist-b7-final`, `.local/b7-build-final.txt`; fresh `.local/b7-agent-venv` offline/no-deps installation. SHA-256 `b04f136632bb7eaad73003ef2b8e2b2af7fa6f98973c6cde3aa7726be95d316a`; CAN remains 0.3.0, new models 0.1.0, identity heartbeat 0.2.0 |
| Actual PostgreSQL + HTTP/native matrix | **15 isolated cases**: CAN, file, network trace, communication trace, timeout, malformed output, worker crash, cleanup failure, cancellation, detach, agent crash, API disconnect, lost assignment reply, partial upload and grant revocation. `.local/b7-matrix.txt`, `.local/b7-revocation-matrix.txt`, per-case `.local/b7-CASE-proof.json`/command/server/native logs. Only named review databases/loopback owned API processes were used |
| Native cancellation/detach/revocation | Wait-profile worker actually launched, then authorized request/detach/revoked grant caused native stop; SQL cancellation remained unconfirmed until valid terminated evidence. CANCELLED stored; detach remained quarantined. One Agent and Device record per scope, no duplicate identity; each execution had one persisted spawn |
| Safe release and subsequent jobs | Real administrator CLI released only matching clean acknowledged simulator proof; new queued jobs got higher epochs and new Attempt IDs. Initial CAN epochs 1->2; installed cold verification reached CAN epoch 3, file/network/communication epoch 2. Earlier PASS/FAIL results and release records retained. Two simultaneous PostgreSQL release connections returned one immutable release proof, without partial lease release |
| Native failure distinctions | Worker crash/malformed -> ERROR; deadline -> TIMEOUT; cleanup failure retained original PASS with cleanup ERROR/quarantine and fixed diagnostic file. Actual agent abrupt exit after launch -> UNCERTAIN/no SQL outcome/no relaunch; test-only lease expiry in that isolated scope led to SQL quarantine. Missing PID did not authorize reuse |
| Actual API disconnect/reply/upload failure | Stopped/restarted only owned API child during wait-profile execution: local control loss stopped the worker, retained ERROR/quarantine and spool, then retry uploaded same execution. Lost assignment reply and partial-upload abrupt exits replayed original ID with one start. No user web server or security settings changed |
| Installed-module cold/replay verification | `.local/b7-installed-recheck.txt`: verified site-packages imports from an outside-checkout working directory; all 15 cases retained their original outcome/one spawn on replay or correct denial. Fresh installed CAN/file/network/communication executions used the same artifact and preserved prior failures. Initial parent-module invocations ran from the checkout with byte-for-byte wheel/source verification; workers always used the fixed staged wheel. The later checks resolve import-path ambiguity |
| Windows new plugin/profile processes | Installed package outside checkout: three models plus timeout/malformed/worker-crash/cleanup/cancel, **eight groups passed**, termination observed; `.local/b7-windows-local.txt`, evidence `.local/b7-local-installed-dyih1neo/` |
| Existing Ubuntu new plugin/profile processes | Same eight groups passed in explicit source mode, actual Linux processes; `.local/b7-linux-local.txt`, evidence `.local/b7-local-source-fu_mtzqo/`. Not a clean Linux service/package or HTTP matrix claim |
| Journal crash/replay regression | Windows installed eight groups passed: `.local/b7-windows-journal.txt`, `.local/b4-installed-5qq3q5qw/`. Ubuntu source eight groups passed: `.local/b7-linux-journal.txt`, `.local/b4-source-vp4364h5/`. Covers actual six abrupt journal checkpoints; not OS power cuts |
| Schema/static/dependencies | Fresh review/test migrations 0009/0010 applied; repeat migrate/no pending migrations/no model drift and Django check passed on isolated review DB. Ruff, compileall and backend/native pip consistency passed. User live hardware_lab_m2a was not migrated for .7 |
| Desktop review | Computer-use browser screenshot/DOM of the actual template rendered as clearly labeled read-only synthetic cancellation snapshot: CANCELLED, requested/acknowledged/termination confirmed and held-resource wording; no horizontal overflow at 1265/1265. No real browser auth, mobile viewport, phone or full .8 portal review claimed |
| Documentation/hygiene | 18 Markdown files/106 resolving local links/73 unique requirement IDs/11 gate markers passed. All 46 changed files passed whitespace/bounded credential scan; no tracked .local/.venv, old user ledger/state retained, review state files retired. Canonical roadmap/workflow/requirements/architecture/security/decisions/README and historical .6 note updated, plus [M2B_7.md](M2B_7.md) |

An early full 182-test run passed before final hardening. Tightening package-bound readiness changed a prior package-mismatch error to a generic not-ready reason; restored the specific package check first while retaining both checks, then final full suite passed. Preflight identified that cleanup-failure evidence includes a retained fixed diagnostic file: added a 64-byte, profile-bound logical artifact rather than deleting it or declaring cleanup successful. Candidate wheel/source was preserved under dist-b7-review; helper published new immutable artifact-bound versions/jobs for the final wheel rather than changing queued history. The older source/candidate runs are not final release evidence. A helper assertion assumed the earlier network result was PASS; corrected it to preserve/assert its original FAIL. No security checks were disabled to make tests pass.

## Changed files and safety limits

New agent/readiness.py, contracts/simulation_v1.py, workloads/simulated_io.py, lab/simulation.py and simulation_api.py, simulator and publish_simulated_workload commands, migrations 0009/0010, test_simulation.py, guarded b7_review/b7_matrix/b7_fault_poll/b7_local_smoke helpers and [M2B_7.md](M2B_7.md). Updated registry/plugin/delivery/evidence contracts, native runner/worker/journal/poller, package metadata/verifier, allocator/evidence/job APIs/models, input/job templates, extended synthetic seed, publication service, fixture metadata and documents. No dependency/broker/privileged component or SQL-to-broker boundary added.

Stop-only control/evidence authority after revocation cannot download inputs, create a new assignment or release ownership. Human reads still use current scope. Release requires current human manager, simulated source, enabled agent/valid key, fresh same-package/journal idle observation, same acknowledged completion, complete stored stopped evidence/cleanup, four matching nonquarantined leases and confirmed cancellation where applicable. Release proof is immutable; old claims cannot affect a later epoch. Device readiness redacts private journal/completion references. All observations remain self-reported, not hostile-host attestation. Journal admission/bytea caps remain bounded prototypes, not throughput/storage benchmarks.

There is still one global worker; comprehensive distributed reconciliation, fairness/parallel scheduling, general recovery/legacy release and physical hardware remain later gates. Safe simulated reuse was tested, not physical readiness. Controller/PID/lease disappearance never establishes safe hardware reuse. Windows containment and weaker Linux process-group/rlimit assumptions remain as recorded earlier. No Docker integration, hosted CI, macOS, physical phone or complete responsive browser workflow was run. Basic status/readiness/report surfaces are present; full UI integration belongs to .8.

All 15 isolated review accounts/agent keys/tickets were retired transactionally with audit; user accounts/session epochs disabled/advanced and held resources quarantined. Immutable results/events/artifacts/release proofs, journals, earlier failures and held leases remain. Removed only exact helper metadata/enrollment/runtime-state files. Owned matrix API processes and preview were stopped; sockets 8775/8776 confirmed closed, existing PostgreSQL 55439 reachable. Existing user web/WSL/security configuration and old .5/.6 reservations were preserved. Final source/wheel verification still matched the recorded SHA. No .7 live migration, commit, push or merge.

Five-minute preparation/demo, expected states/commands/failure matrix and three optional exercises are in M2B_7.md. Next exact action: user reviews/tests M2B.7 and requests changes or explicitly approves merge. Stop before M2B.8.

---

# Historical M2B.6 checkpoint - 2026-11-06 (America/Los_Angeles)

## Outcome and approval boundary

**M2B.6 results/evidence is implemented locally for review on `codex/m2b.6-results-and-evidence`.** Initial checkout was clean main at b53dd3b902ac78b3faf0a3304da591c908892ff2 (same local origin/main). User committed e6eae41 and merged/pushed M2B.5 as b53dd3b. Earlier review guides saying .5 was uncommitted are historical. Created the new .6 branch without changing main. No .6 commit/push/merge or M2B.7 work. Existing user Agent ID label edit and other merged work preserved.

Assignment-bound ordered events, bounded immutable SQL output bytes and final outcomes now bridge native journal to backend. Agent receives a verified completion ACK and durably records ACKNOWLEDGED; retained local/SQL evidence is not deleted. Identical replay handles partial uploads and lost final replies without a second worker. Minimal job detail shows stored outcome, independent cleanup/evidence and authorized downloads. Physical readiness remains NOT_EVALUATED, all four leases remain held, old .5 quarantine is untouched. Full simulator MVP is not complete.

## Actual checks and evidence

| Check | Actual result |
| --- | --- |
| Full `manage.py test lab -v 2`, real PostgreSQL, LAB_B2_REVIEW_WHEEL=actual 0.7.0 release | **170 tests passed in 46.795s, no skips**, `.local/b6-pg-final.txt`. Baseline 158 including .5 review regressions plus 12 new evidence/native-fixture/concurrency tests |
| Upload/result/security checks | Complete immutable outcome, ordered event replay, missing output refusal, second-content/checksum/MIME/path/size/UTF-8 denial, current user/project/service/agent scope and revoked grants/tokens, stale claims/epochs/leases. Two actual PostgreSQL upload connections commit one artifact. Cleanup-failure fixture preserves PASS with cleanup ERROR and resource quarantine. PostgreSQL triggers reject deletion of original events/outputs/results; no SQLite concurrency claims |
| Build/installation | Actual sdist/wheel 0.7.0 from `python -m build --no-isolation --sdist-extract-dir .local/build-b6-release --outdir .local/dist-b6-release`, `.local/b6-build.txt`; fresh `.local/b6-agent-venv` offline/no-deps install, no Django dependency. SHA-256 `db5059d688d6f47e5391e2471792848d108bb4c2488a08999a6a40438e44bd61`. CAN algorithm stays 0.3.0, identity heartbeat 0.2.0 |
| Real HTTP/native PASS with lost final reply | Fresh hardware_lab_b6_pass_review, web 8771, actual package publication/CLI policy configuration/enrollment/input download. Fault helper abrupt exit 86 after SQL finalization but before local ACK. Local COMPLETE spool persisted; SQL result already present. New native process -> same execution ed7e1512-3fc6-4f08-bb9a-0d1a68fd0089, PASS/ACKNOWLEDGED, one spawn, two events, five artifacts, four held leases. `.local/b6-pass-verification.json` |
| Real HTTP/native FAIL with partial-upload interruption | Fresh hardware_lab_b6_fail_review, web 8772, actual-missing.hex. Abrupt exit 87 after two uploads: SQL result absent, local COMPLETE spool and four leases retained. Restart -> same execution ec13978a-7a37-4e4e-afad-59ff7a7fdeab, original FAIL/ACKNOWLEDGED, one spawn/two events/five artifacts/four leases. `.local/b6-fail-verification.json`; this is a simulated missing-byte assertion failure, not hardware capture |
| Authorized real HTTP reads/API restart | Session-authorized JSON and all five byte-for-byte downloads matched native retained files in both scopes. Restarted only the isolated PASS web process; completed-result polling after the original deadline, original output replay and downloads still succeeded without another spawn. No new finalization/release of stale work permitted |
| Clean-installed Windows journal matrix | `tests/b4_package_smoke.py` using 0.7.0 clean native environment: eight groups passed, including six actual abrupt launch/seal/commit crashes. `.local/b6-windows-journal.txt`, evidence `.local/b4-installed-c0znkw0l/` |
| Existing Ubuntu source regression | Same eight journal groups passed; `.local/b6-linux-journal.txt`, evidence `.local/b4-source-7gp3ao4r/`. Not Linux live HTTP, clean package/service deployment or power-cut evidence |
| Schema/static/dependencies | Fresh isolated/test migrations 0007/0008, repeat migrate/no pending migrations and no model drift; Django check, Ruff, compileall and backend/native pip check passed. User live hardware_lab_m2a not migrated for .6 |
| Desktop QA | Actual job template rendered as a labeled read-only isolated result snapshot. Browser screenshot/DOM verified Completed/PASS, separate evidence/cleanup and held-resource wording plus report links; no horizontal overflow at 1265/1265. HTTP auth/download behavior tested independently. No new browser login/mobile/physical-phone claim |
| Documentation/hygiene | 17 Markdown files/93 resolving local links/73 unique requirement IDs/11 gate markers passed; 33 changed files passed whitespace/bounded credential scan, no tracked .local/.venv. Updated canonical roadmap/workflow/architecture/security/decisions/README, historical .5 note and new .6 guide. Documentation changes do not relabel old tests as rerun |

The workspace PostgreSQL cluster initially refused connections; restarted that existing cluster with postgres-local.ps1, no installation or host security changes. An interrupted test setup was stopped before rerun. Early output tests exposed Django's test client omitting MIME headers for an empty binary body; fixed the fixture to send the same explicit application/octet-stream as the real client, keeping strict MIME validation. Initial service read fixture tried to submit human-owned inputs; corrected it to upload inputs under its own principal, preserving deny-by-default behavior. A template snapshot test used testserver outside the Django runner; changed that helper to localhost. Failed intermediate runs are not final evidence.

## Changed files, storage and limits

New contracts/evidence_v1.py; lab/evidence.py and evidence_api.py; ExecutionEvent/OutputArtifact/ExecutionResult models; migrations 0007/0008; test_evidence.py; guarded tests/b6_review.py and b6_fault_poll.py; [M2B_6.md](M2B_6.md). Updated native poller/transport/journal ACK, package/verifier/fixture metadata, agent endpoint binary handling, routes, job API/detail/template and allocator's already-finalized replay/deadline handling. Existing authoring/security behavior and old source/version/result snapshots preserved. No new dependencies, broker, privileged component or SQL-to-broker boundary.

Output bytea is bounded to five fixed logical names/18 MiB per Attempt; original bytes/checksums and result commit in SQL, with no object-store dual-write claim. Artifact names never become server paths. Exact output inventory/assignment/input/package/runner/CAN report and human text agreement is verified before finalization. Report envelope records original IDs/snapshot/source, measured duration seconds, received timestamps and unknown hardware fields explicitly. Host owner/SQL administrator remain trusted; no remote attestation or durability under OS/storage power loss is proven.

Current scheduler remains one worker/one assignment per agent/job. A finalized exact replay can recover an ACK after deadline only under current authority and unchanged fences; it cannot add evidence or modify outcome/ownership. Unfinished expired claims stay unavailable. Cleanup/evidence uncertainty preserves original outcome and quarantine. Evidence ACK means retained bytes were stored, not that physical readiness is known. No resource release endpoint; all leases remain held. Existing user .5 execution 08656d14-f297-4972-bf51-fe8c29152acf, local PASS and quarantine were not reset/backfilled. Fresh demo database/scope required; do not delete a journal or edit SQL leases to repeat.

No Docker services/hosted CI/macOS/physical hardware/secure phone/large-scale blob throughput or complete M3 recovery evidence. Results dashboard/full responsive flow/cancellation/readiness remain .7/.8/later gates. Real PostgreSQL process and native HTTP evidence here do not establish physical termination/readiness guarantees.

Both isolated review scopes were retired transactionally with audit: users disabled/session epochs advanced, agent keys/tickets revoked and resources quarantined. Original immutable outcomes/artifacts/events, native journals and four leases per scope remain. Removed only each helper's exact private metadata/enrollment/runtime-state files. Stopped owned review servers/preview on 8771/8772/8773; socket checks confirmed those closed, existing PostgreSQL 55439 reachable. The existing workspace cluster was left running; no other user server/WSL/security/service configuration changed. Final source/wheel verification still matched the recorded release digest. No live .6 migration, credential reset or change to the user's .5 reservation was performed.

Five-minute demo, preparation/environment commands, expected outputs, interrupted-upload/ACK behavior and three optional exercises: [M2B_6.md](M2B_6.md). Next exact action: user reviews/tests .6, requests changes or explicitly approves merge. Stop before M2B.7. Earlier checkpoints below retain their original historical evidence.

---

# Historical M2B.5 checkpoint - 2026-11-05 (America/Los_Angeles)

## Outcome and approval boundary

**M2B.4 was approved, merged and pushed. M2B.5 is implemented locally for review, uncommitted/unmerged on `codex/m2b.5-postgres-assignment-polling`.** M2B.4 feature b847781, merge feea7de and documentation aaad8d8 are on main; local main and origin/main both resolve to aaad8d805469ec055f0bf68eb1c961d9850f766c. No conflicts/force pushes or persistent TLS changes. Per-command Windows schannel verified GitHub TLS. M2B.5 has not been committed, pushed or merged. Stop before M2B.6.

Explicit default-off PostgreSQL synthetic policy now connects queued approved package-bound jobs to one durable Attempt and four exclusive leases before outbound authenticated polling. Native polling downloads authorized bounded inputs, verifies checksums and uses the existing contained runner/journal. Redelivery retains the same ID/epoch and cannot rerun it. Only a local completion digest/control receipt is stored in SQL: awaiting_evidence. Actual report/outcome remains local; evidence is unacknowledged and leases remain held. No physical execution/readiness or backend PASS/FAIL result is claimed.

## Actual checks and evidence

### Review fix: simulator configuration command option

User CLI testing exposed `argparse.ArgumentError`: configure_simulator_dispatch reused Django's built-in --version flag for the test-version UUID. Renamed the custom flag and handler key to --test-version/test_version; updated M2B_5.md. Python/Django library files were not changed. Prior native HTTP proof configured policy through the guarded helper/service, so it did not cover this management-command parser; the earlier gate evidence must not be interpreted as that CLI having passed.

Added an actual `call_command` regression with CLI-style options, verifying the intended policy/version/shared station and no Attempt created. `configure_simulator_dispatch --help` now succeeds (`.local/b5-configure-help.txt`). `manage.py test lab.test_dispatch -v 1` on a separate real PostgreSQL test database passed **14 tests in 3.387s**, `.local/b5-command-fix-tests.txt`; no skips. No live policy/agent mutation or full-suite rerun for this fix. Changed command, test_dispatch.py, M2B_5.md and STATUS.md; native wheel source is unaffected. Next exact action: rerun the configuration command using --test-version, then resume the documented demo. Existing three optional exercises and remaining limits apply; M2B.5 is still uncommitted/unmerged.

### Review fix: independent authoring forms

User reported successful Approve also displayed required Name/Header bytes errors in Save a draft. Root cause: workbench bound DraftForm to every POST; rendering form.as_p validated missing draft fields even for approval/publication/grant actions. Changed portal_jobs.py to bind the draft form only for action=save. Validation, CSRF, authorization and audited approval services remain in place. No live approval/account/data mutation was performed for this fix.

Regression in test_m2a.py first reproduced failures for approve/revoke/grant/ungrant/publish (`.local/b5-workbench-before.txt`); after the fix, `manage.py test lab.test_m2a.M2ATests -v 1` against a separate PostgreSQL test database passed **27 tests in 1.660s**, `.local/b5-workbench-after.txt`. It verifies successful non-draft actions without draft errors and missing draft fields rejected on Save. The earlier full 156-test result below is historical; the full suite was not rerun for this scoped fix. Changed files: portal_jobs.py, test_m2a.py, STATUS.md and M2B_5.md. No new browser QA claimed. Restart the no-reload web process, reload the workbench, verify Approve with an empty draft has no field errors, then Save an empty draft and verify required fields. M2B.5 remains uncommitted/unmerged; review gate unchanged.

| Check | Actual result |
| --- | --- |
| `scripts/postgres-local.ps1 -Action test`, LAB_B2_REVIEW_WHEEL = final actual 0.6.0 wheel | **156 tests passed in 65.398s, no skips**; `.local/b5-pg-final.txt`. Includes baseline 143 plus 11 PostgreSQL allocation/security tests and two binary transport tests |
| PostgreSQL authority | Two real competing allocator connections -> one Attempt; shared station conflict -> no partial allocation; revoked grants/approval/account/membership/service token, stale contact, queue expiry, metadata/package mismatch, cookie/CI/wrong-agent denial, stale claim/epoch/fence and immutable assignment trigger covered. Lease expiry quarantines without release. Not full M3 parallel scheduling/recovery evidence |
| Actual release build | `python -m build --no-isolation --sdist-extract-dir .local/build-b5-final --outdir .local/dist-b5-final`; actual sdist/wheel 0.6.0 built, `.local/b5-build-final.txt`. SHA-256 `c580246aab5426dec42f2dbd11174f972f4e2b63ae81909deb425c5cb32924ab`; CAN algorithm remains 0.3.0 |
| Clean native installation | Fresh `.local/b5-agent-venv`, offline/no-deps wheel install/reinstall, actual module poller and contained native child |
| Real HTTP + native agent | Isolated PostgreSQL `hardware_lab_b5_final_review`, web port 8769, real package publication and input storage. Idle poll -> separate committed assignment -> claim/input download/native comparison -> repeated receipt/poll with one spawn. Attempt `13389e46-fcd1-41c9-ab98-5a11bad7396e`, epoch 1; local COMPLETE/PASS; SQL awaiting_evidence; four held leases; legacy metadata job still queued/no Attempt. Nonsecret evidence `.local/b5-final-live-verification.json` |
| Revocation and acknowledgement boundary | Explicit requester device-grant revocation -> real poller exit 2. Existing authenticated machine heartbeat still 200, hardware readiness false. Fake local-demo ACK of server assignment rejected; SQL evidence acknowledgement/release never asserted |
| Installed Windows journal/crash regression | `tests/b4_package_smoke.py` using clean 0.6.0 interpreter/wheel: all eight groups passed, including six actual abrupt crash checkpoints. `.local/b5-journal-regression.txt`, evidence `.local/b4-installed-cq_gda1c/` |
| Existing Ubuntu source-mode journal regression | Same eight groups passed, `.local/b5-linux-regression.txt`, evidence `.local/b4-source-_bawfj5e/`. Not Linux live HTTP or a clean Linux service/package deployment |
| Configuration/schema checks | Ruff, compileall, backend and clean native pip check passed. Django check passed; migration drift check found none; isolated review database migration check and repeat migrate passed. Fresh test databases applied migrations 0005/0006. User live hardware_lab_m2a was not upgraded |
| Docker | Compose simulator profile configuration parsed with nonsecret dummy environment. Docker engine unavailable (missing engine pipe), so no container integration run |
| Desktop review | Real agent template rendered as clearly labeled inactive-form isolated snapshot; actual browser screenshot reviewed, no horizontal overflow (1265/1265). Verified Physical execution: Disabled wording. No new interactive browser login/mobile/physical phone QA claimed |
| Documentation/hygiene | 16 Markdown files, 81 resolving local links, 73 unique requirement IDs and 11 gate markers; whitespace and bounded secret/runtime-file checks. Documentation-only edits do not count as new application tests |

An early full run exposed an old test expecting the now-implemented claim route to return 404; it now asserts disabled dispatch returns 409 while unimplemented routes remain 404. Fixture setup/token-order issues were corrected before the final run. A cold console enrollment consumed a ticket without persisting its state; exact cause unproven. Explicit administrator reissue revoked the lost runtime key; fresh module-entry enrollment succeeded. Failed intermediate attempts are not pass evidence. No TLS, browser or monitoring security was disabled.

## Changed files and limits

New dispatch_v1 contract, agent/poller.py, lab/dispatch.py, configure_simulator_dispatch/scheduler commands, PostgreSQL migrations 0005/0006, dispatch tests, guarded isolated review helper and [M2B_5.md](M2B_5.md). Updated Job/Agent and Attempt/Resource/Lease/DispatchPolicy models, submission authority snapshots, agent endpoints/transport/journal origin and ACK boundaries, route/settings/policy invalidation, package/verifier/test metadata, Docker/config/templates and workflow/roadmap/security/architecture/decision/requirements/README/status documents. No new dependencies or privileged components.

One global worker and one assignment per agent/job are intentional bounds. All leases stay held after local completion. Fixed 90-second lease, no automatic renewal/release; 30-second authenticated execution-poll freshness only for new allocation. Expiry/revocation never establishes stopped hardware. No broker/outbox boundary yet. Claim HMAC is bound to server secret/execution/receiver/epoch; rotating server secret requires outstanding allocation reconciliation. Package self-report is not hostile-host attestation. Local journal/storage assumptions and power-loss limits from .4 remain.

Retired both isolated review scopes: account disabled, keys/tickets revoked, allocation/resources quarantined, held leases and evidence preserved. Final retirement is transactional and audited. Removed only those helpers' exact private metadata/enrollment/state files. Stopped owned web/snapshot processes on 8768/8769/8770; socket checks confirmed all three closed and PostgreSQL 55439 reachable. Existing user PostgreSQL and web processes were not stopped. No results, old versions, journals or user credentials deleted. Real hardware, macOS, hosted CI, Docker services, backend result/evidence ingestion and full M3 recovery remain unverified or future work.

Five-minute demo, preparation, expected outputs/exit codes, limits and three optional review exercises: [M2B_5.md](M2B_5.md). Next exact action: user reviews/tests and approves M2B.5 merge or requests changes. A new continuation is required for M2B.6. Earlier checkpoint sections below are historical evidence, not current authorization or rerun claims.

---

# Historical M2B.4 checkpoint - 2026-11-05 (America/Los_Angeles)

## Outcome and approval boundary

**M2B.4 local durable journal/spool/reconciliation is implemented for review on `codex/m2b.4-durable-agent-journal`.** User has explicitly approved merging M2B.4 and starting M2B.5 on a separate branch afterward. Completed feature commit b847781 and merge commit feea7de; both feature and main were pushed without conflicts/force. Merge started from main/origin main b6ba0b3. Source still matches the reviewed artifact; final remote verification is in the Git/chat handoff. Preserve the reviewed implementation. Stop before M2B.5; backend assignment/dispatch, SQL Attempt/resource models and real upload acknowledgements are not enabled. Full M2B is not complete.

The private local SQLite ledger commits canonical execution/epoch/context and local overlapping-scope ownership before launch, then durable launch intent and observed worker birth identity before the plugin gate. Repeat delivery never starts again. Bounded staged sources/evidence are retained per execution, flushed and sealed with checksums before SQL completion. A valid seal recovers the completion-commit gap; incomplete/ambiguous launch state stays UNCERTAIN with local scope held. A matching explicit local-demo ACK is idempotent and removes neither files nor dedup records. No backend upload is claimed. Original outcomes/history remain unchanged.

## Actual checks and commands

| Check | Actual result |
| --- | --- |
| Initial git status and branch creation | Clean main at b6ba0b3; created codex/m2b.4-durable-agent-journal; main unchanged |
| Final `scripts/postgres-local.ps1 -Action test` with LAB_B2_REVIEW_WHEEL pointing to actual 0.5.0 artifact | **143 tests passed in 43.507s, no skips**, `.local/b4-pg-final.txt`; includes all 130 baseline tests and 13 local journal/contract/process tests. PostgreSQL authority retained; local SQLite tests are not PostgreSQL scheduling evidence |
| Targeted local journal tests after race/preflight fixes | 13 tests passed in 6.590s with no database setup/use by Django. `.local/b4-journal-preflight.txt`. Uses actual local SQLite journal/native children, not backend SQLite as a PostgreSQL substitute |
| `python -m build --no-isolation --sdist-extract-dir .local/build-b4-final --outdir .local/dist-b4-final` | Actual 0.5.0 source distribution/wheel built; `.local/b4-build-final.txt` |
| Review artifact SHA-256 | `75fb0ac62ccc54b65881111ca17d8bc614891c81888bef7117fc5788e4e38d37` |
| Fresh `.local/b4-journal-venv` offline/no-deps installation and final reinstall | Clean Django-free Windows package; actual installed CLI/API and contained worker used |
| `tests/b4_package_smoke.py --python .local/b4-journal-venv/Scripts/python.exe --wheel .local/dist-b4-final/hardware_validation_lab_contracts-0.5.0-py3-none-any.whl` | Eight scenario groups passed: completed delivery/restart replay with one observed spawn, repeated manual local ACK/stale-epoch refusal, six real abrupt crash checkpoints. `.local/b4-installed-final.txt`; evidence `.local/b4-installed-8_yclgd4/` |
| `wsl -d Ubuntu --exec python3 tests/b4_package_smoke.py --python /usr/bin/python3 --wheel .local/dist-b4-final/hardware_validation_lab_contracts-0.5.0-py3-none-any.whl --source` | Same eight source-mode groups passed in existing Ubuntu, including real process exits and local WAL/seal recovery. `.local/b4-linux-final.txt`; evidence `.local/b4-source-ct_lhws7/`. Not a clean Linux package/service installation |
| Native local tests | Two competing deliveries -> one accepted record/observed process creation; new-process replay after original source-file deletion -> same result/digest/no new spawn; epoch/body/identity conflict denied; invalid source hash takes no local ownership; no timeout takeover; PID reuse distinguished; overlapping uncertain scope blocked; quota/record cap, missing/corrupt DB and evidence conflict fail closed; repeated local ACK preserves spool and original PASS |
| Actual crash checkpoints | After accept, launch intent, contained spawn-before-PID-record and post-gate launch -> UNCERTAIN/no relaunch. After flushed seal before SQL commit -> recover COMPLETE; after SQL commit before reply -> stable COMPLETE. Tests do not prove every instruction-level crash/physical action |
| Static/configuration/document checks | Passed: lint/compileall/pip consistency; Django check, no migration drift/pending migrations; 15 Markdown files/68 resolving local links/73 unique requirement IDs/11 gates; changed-file whitespace and bounded credential-pattern checks, no private/runtime files included; reviewed source still matches the artifact digest. No browser flow changed; no new browser QA claimed |

Initial native completion exposed Windows fsync on read-only-open file descriptors; changed flushing to read/write handles without changing file contents. Concurrent deliveries caught normal SQLite WAL/SHM disappearance between exists/lstat; fixed safe_path to tolerate genuine missing entries while still rejecting links/reparse points. Crash-matrix tests initially exhausted conservative default reservations across multiple uncertain test executions; raised only that test journal's configured budget, preserving production admission refusal. Added preflight size/hash/package validation before taking local scope. Failed intermediate runs are not final evidence.

## Changed files, storage and limits

Added contracts/journal_v1.py; agent/journal.py, journal_cli.py and process_identity.py; native crash/installed/source helpers in tests; lab/test_journal.py; and [M2B_4.md](M2B_4.md). Updated runner observation/launch hooks and safe path checks, package/entry point to 0.5.0, wheel verifier/test metadata and workflow/roadmap/requirements/architecture/security/decisions/README/status. No dependencies, Django models/migrations, live account/project/agent credential changes or new HTTP endpoints. CAN algorithm remains 0.3.0; old installed wheels/results are preserved, not silently upgraded.

Local database uses WAL/FULL, mode=rw open, short BEGIN IMMEDIATE transactions, identity/platform/schema checks and bounded capacity. Accepted tombstones are never deleted. Default spool admission budget 256 MiB and 1,000 records; limits pause new acceptance instead of evicting evidence. One authoritative journal root per agent/runtime is required; do not erase/recreate, clone/share across instances or restore a stale root to bypass dedup. File checksums detect replay conflicts under trusted local storage, not a malicious OS owner. OS power cuts, controller behavior and portable Windows directory durability remain unproven; actual process restart was tested. SQLite is not backend reservation authority.

UNCERTAIN never automatically reruns or clears scope. PID absence/age/ACK does not establish stopped descendants/readiness. Windows failure before containment may leave an unassigned suspended child in the earliest launch gap; record remains blocked rather than inventing termination. Actual fault injection was after containment before PID record and after gate, not every machine instruction. Local ACK explicitly records ack_source=local_demo and cannot stand in for authenticated backend upload/receipt handling. ACK never releases an uncertain/quarantined local scope. Hardware remains NOT_EVALUATED; no physical execution occurred.

All normal smoke executions were stopped/cleaned by the runner. Ambiguous test states and sealed/raw evidence remain under ignored .local; no cleanup deleted user credentials or prior results. User webserver/PostgreSQL and existing WSL configuration were left under their control; no new background service, privileged component or host security change. Docker/hosted CI, macOS, Linux package/service deployment, real uploads/backend dispatch and hardware remain unverified/out of scope.

Five-minute demo, complete test steps, expected status/exit codes and three optional review questions: [M2B_4.md](M2B_4.md). Next exact action: user reviews/tests and explicitly approves merge or requests changes. M2B.5 requires a new continuation after review.

---

# Current M2B.3 checkpoint - 2026-11-05 (America/Los_Angeles)

## Outcome and approval boundary

**M2B.3 standalone bounded runner was approved by the user and merged into main.** Feature commit `351af80` on codex/m2b.3-bounded-local-runner was pushed, merged without conflicts/force into main with merge commit `2677d36`, and main was pushed. Merge started from unchanged main/origin main `74a67ed`. Post-merge source verification still matches the reviewed wheel. This documentation follow-up records completion; final remote SHA verification is in the Git/chat handoff. Stop before M2B.4; approval to merge does not automatically authorize journal/dispatch work. The full M2B milestone is not complete.

Scope: controlled prepare/execute/collect/owned cleanup; fixed installed CAN worker in a separate supervised process; validated resource policy, capped stdout/stderr, cooperative stop then escalation, observed process-tree termination, strict report/evidence checks and separate primary outcome/cleanup/evidence/uncertainty. Windows uses suspended launch and Job Objects; existing Ubuntu WSL uses process groups/per-process resource limits with explicitly weaker scopes. No SQL scheduler, Attempt/result ingestion, lease/quarantine allocator, durable journal, network dispatch, readiness or real hardware execution was added. Heartbeats remain idle.

## Actual commands and results

| Check | Actual result |
| --- | --- |
| Initial git status/branches; branch creation | Clean main at 74a67ed; created codex/m2b.3-bounded-local-runner from it; main not modified |
| `scripts/postgres-local.ps1 -Action test` with LAB_B2_REVIEW_WHEEL pointing at actual 0.4.0 review wheel | **130 tests passed in 34.465s, no skips**, `.local/b3-pg-review.txt`. Includes all 112 baseline tests plus 18 runner contract/native Windows tests. No PostgreSQL claim derived from SQLite |
| Early targeted `manage.py test lab.test_runner` | 16 tests passed in 12.456s, explicitly no database setup/use. This was process/contract evidence, not SQLite lock evidence. Two later regressions were included in final 130-test suite |
| `python -m build --no-isolation --sdist-extract-dir .local/build-b3-review --outdir .local/dist-b3-review` | Actual 0.4.0 source distribution and wheel built; `.local/b3-build-review.txt` |
| Actual review wheel SHA-256 | `77fbfc99810bfda965ae7c95f23a2b89b1d04a55b18b7b1c7dca8e2777dc937a` |
| Fresh `.local/b3-runner-venv` offline/no-deps installation, final reinstall | Django-free installed package; base interpreter launches fixed installed worker behind containment/gate |
| `tests/b3_package_smoke.py --python .local/b3-runner-venv/Scripts/python.exe --wheel .local/dist-b3-review/hardware_validation_lab_contracts-0.4.0-py3-none-any.whl` | **16 real installed Windows matrix cases passed**: CAN PASS/FAIL/ERROR; cooperative/forced timeout; descendants; crash/malformed/stdout+stderr overflow; memory/CPU exits; disk workload timeout; partial preparation; retained PASS with cleanup failure; explicit cooperative cancellation. Exit mapping and stop confirmation checked. `.local/b3-package-review.txt`; evidence `.local/b3-installed-ao0wegsu/` |
| Existing `tests/b2_package_smoke.py` with new clean installation/review wheel | All seven comparator fixtures, stable report replay, existing-output preservation and header-override rejection passed. `.local/b3-comparator-regression.txt`; evidence `.local/b2-evidence-9ofgcahx/` |
| Existing Ubuntu discovery/run check | WSL lists Ubuntu and existing Docker distributions; actual Ubuntu Python reports 3.12.3. No OS/WSL/Docker package installation or security change |
| `wsl -d Ubuntu --exec python3 tests/b3_linux_smoke.py .local/dist-b3-review/hardware_validation_lab_contracts-0.4.0-py3-none-any.whl` | **15 actual Linux source/wheel smoke checks passed**: three CAN outcomes, nine process/failure/resource probes, cooperative cancel, monitored process count and actual symlink denial before launch. `.local/b3-linux-review.txt`; evidence `.local/b3-linux-91bp7_2j/`. This is source execution against the actual matching wheel, not a clean pip-installed Linux package/service |
| `ruff check web contracts agent workloads tests`; compileall; `pip check` | Passed; no new runtime dependencies or broken requirements |
| PostgreSQL Django check, makemigrations --check --dry-run, migrate --check | No system issues, no drift or pending migrations. No schema change |
| Documentation/source checks | Passed: 14 Markdown files, 61 resolving local links, clean fences/whitespace, all 73 requirement IDs/11 gate markers. Changed-file text/credential-pattern scan (including new files) and git diff --check passed; no ignored runtime/secret files included. No browser review claimed; browser flow is unchanged |

Native tests confirm actual root/descendant termination for the owned synthetic probes. Separate injected tests verify policy when stop confirmation is unavailable and when human-report persistence fails: defer cleanup/require reconciliation and preserve the primary outcome. Those injected failures are not physical termination/disk-outage evidence. Windows read-only owned fixture produces actual cleanup failure; evaluated PASS and report survive while CLI returns 2.

Initial checks caught antivirus-created `_avast_` entries when child TEMP was redirected into the owned work directory. Preserved OS temp/monitoring behavior instead of disabling security or deleting unknown entries; early diagnostic leftovers stay private and are not passed evidence. Hardened launch with CREATE_SUSPENDED/Job Object association before any worker code, direct base-interpreter startup, and a separate plugin gate. Added raw bounded pipe reads to avoid buffered-read lock stalls, safe broken-pipe handling and independent incomplete-evidence status. Earlier intermediate builds/results are superseded by the review artifact/suite above.

## Changed files and boundaries

Added agent/process_tree.py, runner.py, runner_cli.py, worker.py, contracts/runner_v1.py, lab/test_runner.py, tests/b3_package_smoke.py, tests/b3_linux_smoke.py and [M2B_3.md](M2B_3.md). Updated pyproject to distribution 0.4.0/hvl-runner, workload verifier/test ZIP metadata for the new distribution and workflow/README/PLAN/M2B/REQUIREMENTS/architecture/security/decisions/status. CAN algorithm/report version remains 0.3.0; old installed environments/wheels remain intact, with no silent historical manifest upgrade. No UI, auth, model, migration or live project/account/agent credential changes.

Windows hard controls cover job-wide committed memory, aggregate user CPU time, active count and CPU rate. Linux controls are per-process RLIMIT_AS/CPU/FSIZE, group monitoring/SIGKILL and /proc observations; CPU time rounds to whole seconds, no CPU-rate throttle/cgroup/aggregate hard process/memory control or hostile session-escape isolation is claimed. Working-disk total is a monitored soft budget with polling overshoot; parent staging is bounded before writes, Linux has a per-file hard cap. OS temp/monitoring activity is outside that directory budget. These are trusted installed-plugin controls, not an untrusted-code sandbox. CLI validates only explicit local paths; backend clients cannot select host paths/commands.

`quarantine_required` is a local report flag preventing a clean CLI exit, not SQL quarantine or release. Zero observed processes does not establish hardware readiness. Root exit alone is insufficient. Unknown termination defers cleanup, retains the work directory and never authorizes reuse. Unknown files/reparse changes are preserved rather than recursively deleted. Comparison outcome remains separate from evidence/cleanup status.

All observed native smoke trees were confirmed stopped. Normal acquired work files were cleaned. Intentionally read-only cleanup-failure evidence and early unknown host-temp entries remain under ignored .local; no secret files were staged or deleted. User webserver/PostgreSQL were left under their control; no new long-running service/worker was installed. Ubuntu was used through its existing WSL configuration, not terminated/reconfigured. Docker/hosted CI, macOS, Linux pip-install/service behavior, crash/restart journaling and real hardware remain unverified/out of scope.

Five-minute demo, full manual test steps/expected exits, platform limits and three optional exercises are in [M2B_3.md](M2B_3.md). Next exact action: review the merged checkpoint/demo if desired; implementation of M2B.4 awaits a new continuation. M2B.4 requires its own continuation.

---

# Current M2B.2 checkpoint - 2026-11-05 (America/Los_Angeles)

## Outcome, authorization and next gate

**M2B.2 is implemented locally and its checks passed.** User explicitly authorized feature/m2b.2_synthetic-CAN-file-comparison work and merge into main after completion. GitHub origin is https://github.com/aladinle/hardware_validation_lab.git; baseline main/feature were 219b798 with a clean tree. Completed feature commit 8788be8, pushed the feature branch, merged it into main with merge commit b891d49, and pushed main. No conflicts, force push or history replacement. Post-merge installed-source/wheel verification retained the final digest. This status record is a documentation follow-up; final remote SHA verification is reported in the chat/Git history. Stop before M2B.3, which requires a new continuation. The entire M2B milestone has not passed.

The installed pure comparator handles explicit synthetic expected/actual files, fixed reference-header policy, strict byte-pair grammar/nonempty payloads, positional overlap/length differences, raw+normalized checksummed evidence and deterministic schema-versioned JSON/human reports. A fixed plugin registry rejects unknown code/fields/policy/package identity. New immutable SQL versions can bind to the real wheel, with separate approval and grants. Historical M2A versions and queued snapshots remain unchanged; new submissions remain queued. Native agent contact is still idle only. No runner, journal, scheduler/dispatch, backend result ingestion, physical capture or hardware readiness was implemented.

## Actual checks and commands

| Check | Actual result |
| --- | --- |
| Initial git status/branches and verified-TLS fetch | Clean feature/main at 219b798; no concurrent remote changes at inspection |
| Final `scripts/postgres-local.ps1 -Action test` with LAB_B2_REVIEW_WHEEL pointing at the final actual wheel | **112 tests passed in 27.837s, no skips**, `.local/b2-tests-release.txt`; all 93 baseline regressions plus 19 new comparator/registry/publication cases |
| PostgreSQL publication using the actual built artifact | New immutable package-bound version; approval and version grant each required separately; old metadata manifest and old queued job snapshot retained; new job remains queued; unauthorized authors and missing wheel denied |
| `python -m build --no-isolation --sdist-extract-dir .local/build-b2-release --outdir .local/dist-b2-release` | Source distribution and 0.3.0 wheel built; `.local/b2-build-release.txt` |
| Actual final wheel SHA-256 | `d7a9ac9d3b54603c443fa8ac8aea50c7892b3876a38f9e01d73e009ab329b87b` |
| Fresh `.local/b2-plugin-venv` offline no-deps installation and final reinstall | Installed contracts/agent/workloads; no Django dependency |
| `tests/b2_package_smoke.py --python .local/b2-plugin-venv/Scripts/python.exe --wheel .local/dist-b2-release/hardware_validation_lab_contracts-0.3.0-py3-none-any.whl` | All seven real CLI fixtures passed: match -> PASS/0; substitution/missing/extra/insertion -> FAIL/1; invalid/empty -> ERROR/2. Imports checked from outside checkout with Django absent. Matching real digest, deterministic report replay, existing-output preservation and header-override rejection passed. `.local/b2-package-smoke-release.txt`; evidence retained in `.local/b2-evidence-a8owkzv9/` |
| `ruff check web contracts agent workloads tests`, compileall, `pip check` | Passed; no broken requirements or new runtime dependencies |
| Django check, makemigrations --check --dry-run, migrate --check on PostgreSQL | No system issues, no model drift, no pending migrations; no schema migration needed |
| Documentation checks | 13 Markdown files, 53 resolving local links, clean fences/whitespace, all 73 requirement IDs and 11 gates present |

Initial actual-wheel verification exposed CRLF metadata handling that the unit ZIP fixture did not cover. Fixed metadata parsing to handle either line ending and updated the fixture before the final build/suite. Prior 110-test pass did not count as final wheel evidence. Test-only ZIP fixtures are labeled as such; final publication checks used the actual distribution. Earlier source artifact digests are superseded by the final digest above, not silently reused.

## Scope, changed files and limitations

Added contracts/plugins.py, workloads package (pure comparator, registry, explicit local CLI), tests/b2_package_smoke.py, lab/test_can_plugin.py, publish_can_workload management command, six synthetic fixtures and M2B_2 guide. Added .gitattributes to preserve LF Python/fixture bytes across checkout/merge for artifact verification. Updated contracts/v1.py parameter validation, submissions.py publication/manifest contract checks, pyproject package/entry point, GitLab lint scope, README/AGENTS and roadmap/requirements/architecture/security/decisions/status. No application UI or auth changes, migration or dependency additions. No user live test version/approval/grant, account or agent credential was mutated by this task. PostgreSQL checks used dedicated test records/databases; the user's webserver/cluster were left running under their control.

The wheel identity check is a local installed-code/artifact consistency check, not signing, isolation or remote attestation. The CLI trusts operator-supplied local files/manifest; its candidate manifest is not SQL approval. Raw input bound is 1 MiB per role; only 100 difference details are emitted but counts cover all positions. Reports are synthetic local analysis, not persisted platform attempts or real hardware outcomes. Runtime supervision/cancel/resource limits, output delivery/retention, second plugins, JUnit, Linux/macOS, Docker and hosted CI remain future/unverified. No new browser review is claimed because this task changes no browser flow.

Five-minute demo, commands, expected exits and three optional exercises: [M2B_2.md](M2B_2.md). Next exact implementation action after review and a new continuation: M2B.3 bounded local subprocess runner only. Do not enable queued job dispatch.

---

# M2B.1 user demo review and GitHub preparation - 2026-11-05

User confirmed administrator browser login and the guided M2B.1 demo: enrollment, authenticated idle contact, rotation/credential replacement, revocation, disable/reenroll, and single-use enrollment replay rejection followed by successful contact with the valid state. These are user-reported manual outcomes, separate from the recorded 93-test PostgreSQL suite. Hardware execution/readiness remain unavailable; stop before M2B.2.

User requested a GitHub push. Repository initially has no commits or remote, on codex/m0-m1-portal. Prepared the initial source/documentation snapshot; 103 candidate files, 919,799 bytes before this status entry. Credential-pattern scan found no matches for actual-shaped agent/GitHub tokens, private keys or password-bearing PostgreSQL URLs. Verified .local credential/database/runtime files and .venv are ignored. This bounded scan is not a claim of exhaustive secret detection. Documentation checks passed (12 Markdown files, 44 local links, 73 unique requirement IDs). GitHub destination remains pending; no remote publication is claimed in this entry. Five-minute demo and three optional exercises are in M2B_1.md; next action is push to the user-selected repository, then remain at M2B.1 review.

---

# Demo inventory setup correction - 2026-11-05

User's enrollment selector was empty because their PostgreSQL project had zero Device records, confirmed read-only. Bootstrap does not seed inventory. Ran existing audited seed_simulated_catalog for their specified project/admin with --confirm-simulated; added offline synthetic device/catalog/version/approval/grants only, no agents/jobs/execution. Verified the actual AgentForm queryset now contains Simulated CAN file station (offline). No application-code change or server restart needed; refresh the page. Added the missing prerequisite to M2B_1.md. Project/enabled access filtering remains intact. User server/database left running; no credentials changed. Historical 93-test result below was not rerun for data/documentation setup. Documentation link/coverage checks passed; existing demo/three optional exercises remain in M2B_1.md. Next action: refresh enrollment page and continue M2B.1 demo; no M2B.2 authorization inferred.

---

# Login CSRF correction - 2026-11-05

The user reported persistent browser login 403s. Fixed an application-wide response policy bug in `web/lab/middleware.py`: `Referrer-Policy: no-referrer` can cause native browser form submissions to send Origin:null. Changed to `same-origin`, retaining cross-origin referrer suppression and all Django cookie/token/origin checks. No null/foreign origins were trusted; no passwords, account permissions or host settings changed. Earlier attribution to the in-app browser alone was incomplete, and the claim that no-referrer cannot affect Origin was incorrect. This correction supersedes that diagnosis and earlier snapshot-only browser limitation explanations; historical checks remain dated evidence.

Actual verification: browser-native form submission with invented credentials reproduced 403 on the user's old server (8765); the same browser on a temporary corrected loopback server (8767) reached the ordinary invalid-credentials form instead. No actual administrator password was accessed. Full PostgreSQL suite: **93 tests passed in 22.086s, no skips**, `.local/csrf-pg-tests.txt`. Added regression verifies current referrer policy, successful valid session login and continued rejection of null/foreign origins and missing tokens. Existing no-cache/HttpOnly checks remain. Lint and document structure checks passed. No migration/dependency change or milestone advancement.

Changed files: middleware.py, lab/tests.py, SECURITY.md, M2A.md, this STATUS. Temporary verification web server stopped; user's existing 8765 server and running PostgreSQL left under their control. Since lab.ps1 uses --noreload, user must restart their server with Ctrl+C then `.\scripts\lab.ps1 -Action run` in the same configured PowerShell window, refresh the login form and sign in with their bootstrap credentials. Existing M2B.1 demo/exercises remain in M2B_1.md. Five-minute fix demo: restart, refresh, sign in, view project and sign out; optional exercises: why no-referrer affects form Origin, why same-origin retains cross-site privacy, why origin checks alone do not replace CSRF tokens. Real administrator browser login awaits the user's retry; browser form CSRF and test-account authentication were verified separately.

---

# Current M2B.1 checkpoint - 2026-11-05 (America/Los_Angeles)

## Outcome and review gate

**M2B.1 is implemented locally and ready for review. Stop before M2B.2.** Administrator-controlled enrollment, scoped expiring agent credentials, revocation/rotation and authenticated idle contact work through a separately installed native Windows process. No CAN plugin, scheduler, dispatch, execution journal/spool, hardware discovery/readiness or workload execution is implemented. Existing M2A submissions remain queued. The full M2B milestone has not passed.

See [M2B_1.md](M2B_1.md) for setup, exact contracts, recovery, five-minute demo and three optional interview exercises. [M2B.md](M2B.md) defines the remaining seven tasks. The next exact action after review and a new continuation is **M2B.2: pure synthetic CAN payload file comparison plugin**, not hardware capture or assignment.

## Scope and changed files

- Added `contracts/agents_v1.py`, native `agent/` package/CLI and strict bounded identity/idle DTOs. Future execution DTOs are definitions only.
- Added Agent/AgentDevice/enrollment/runtime credential/heartbeat models and migration 0004; Device.enabled now gates new submission and contact. Active device identity bindings are unique, distinct from execution leases.
- Added `web/lab/agent_services.py`, `agent_api.py`, `agent_portal.py`, routes, admin-only template and device-list navigation. Manager actions require current human administrator authority; browser mutations retain CSRF. SQL stores secret hashes; returned secrets download once with no-store.
- Added `web/lab/test_agent_identity.py`, `tests/b1_review.py` and `tests/b1_http_smoke.py`. Updated package metadata to 0.2.0 with hvl-agent entry point and CI lint scope. No runtime dependency additions.
- Updated AGENTS, README, PLAN, REQUIREMENTS, ARCHITECTURE, SECURITY, DECISIONS, M2B and this STATUS; added M2B_1 guide and desktop/mobile screenshots.

## Actual commands and results

| Command/check | Actual result |
| --- | --- |
| `git status --short --branch` | Unborn codex/m0-m1-portal; existing untracked project preserved; no commit/push/merge/remote creation |
| `scripts/postgres-local.ps1 -Action migrate` and isolated review migrations | Additive 0004 applied on actual PostgreSQL 18.1; no user database replaced |
| `scripts/postgres-local.ps1 -Action test` final substantive suite | **92 tests passed in 21.154 seconds, no skips**; `.local/b1-pg-tests-final.txt`; includes the existing 67 tests and identity/client/transport regressions |
| PostgreSQL concurrent enrollment test | Two independent connections race one ticket: one successful enrollment/runtime credential; other denied |
| Django check; migration drift and repeat migrate | No system issues; no changes detected; no migrations to apply |
| `ruff check web contracts agent tests`; compileall; `pip check` | Passed |
| `python -m build --no-isolation --sdist-extract-dir .local/build-b1-final --outdir .local/dist-b1-final` | Source distribution and 0.2.0 wheel built; `.local/b1-build-final.txt` |
| Fresh `.local/b1-agent-venv` offline wheel installation; command from outside checkout root | Installed CLI reports 0.2.0 and imports without Django; final rebuilt wheel reinstalled and checked |
| `tests/b1_http_smoke.py` against real PostgreSQL-backed loopback HTTP | Actual administrator session/CSRF enrollment, separate installed Windows process, repeated idle heartbeat, rotation, old-key rejection, credential replacement, new-key acceptance, revocation and logout passed; captured output contained no credential values |
| Final rebuilt installed package live check | Actual successful heartbeat and revoked-key exit 2 passed after final TLS error handling change |
| Desktop/mobile template snapshots | Actual admin template rendered with labeled isolated data and inactive forms, inspected at 1440x1000 and 390x844; no horizontal overflow (1425/1425 and 375/375 content/client widths) |
| Documentation consistency | Passed: 12 Markdown files, 44 resolving local links, clean fences/whitespace, all 73 unique requirement IDs and 11 gate labels. Git diff --check returned zero, but excludes untracked files; not application tests |

Errors found during implementation were fixed before the final suite: local transport/test handling and CLI state recovery were exercised, with invalid expiry/scope inputs denied. A sandbox-only TLS probe encountered an existing monitoring-hook permission denial during default TLS context creation; added a safe generic failure, preserved verified TLS and all host security settings, then ran the full approved PostgreSQL suite and actual installed client successfully. No sandbox failure is counted as passing evidence. Credential state is not an execution journal, and last-contact time is not hardware readiness or termination proof. Heartbeat dedup retains only the latest 1,000 IDs per identity; audits are not pruned.

## Review environment, cleanup and limits

Used only the existing workspace cluster at 127.0.0.1:55439 and a new isolated `hardware_lab_b1_review` database, with a temporary non-superuser project administrator and synthetic offline inventory. No real lab account was pre-created. Retired that account (inactive, unusable password, session epoch advanced), disabled review agents and revoked their enrollment/runtime keys. Removed only the exact owned private review credential files. Preserved database records, cluster, logs, built wheels and labeled screenshots.

Stopped loopback Django (8765) and snapshot server (8766), then cleanly stopped the workspace PostgreSQL cluster. `pg_ctl status` confirmed **no server running** (its expected nonzero exit status is not a stop failure). No host service, other cluster, existing SQLite data, firewall, monitoring hook or external account was changed.

Layout evidence: [desktop screenshot](screenshots/b1-desktop-agents.jpg) and [mobile-width screenshot](screenshots/b1-mobile-agents.jpg). These are labeled actual-template snapshots, not browser authentication evidence. The in-app browser Origin:null limitation remains; actual same-origin session HTTP was verified separately. Physical phone, real HTTPS deployment, Linux/macOS native runtime/services, Docker/Compose, hosted CI and hardware remain unverified. No application result or hardware measurement is fabricated. Review questions are optional and do not authorize the next task.

---

# Historical planning checkpoint - 2026-11-05 (America/Los_Angeles)

## M2B task decomposition

The user requested smaller M2B tasks. Added [M2B.md](M2B.md) with **eight ordered, separately reviewed tasks**: .1 agent identity/protocol; .2 CAN comparison plugin; .3 bounded local runner; .4 agent journal/spool/restart; .5 PostgreSQL assignment/polling; .6 results/evidence; .7 simulator failures/cancel/second plugins; .8 portal integration/final milestone review. Each includes dependencies, actual future checks, safety boundaries and a mapping back to the full M2B acceptance gate. One task can span several two-hour sessions; this is not an eight-session completion promise.

Updated PLAN/AGENTS/REQUIREMENTS to reference this decomposition. **Planning only: all eight tasks remain unimplemented and no M2B execution was authorized or started.** M2A's implementation/evidence below is unchanged. A future request to continue with M2B starts M2B.1 only; each task stops for review and all parent checks remain required before the M2B milestone passes.

Checks this session: inspected Git status, AGENTS/STATUS/PLAN, the existing CAN-only typed contract and immutable version model; reviewed task coverage/dependencies against the parent gate. Documentation link/fence/whitespace/requirement-ID checks and Git diff whitespace check are recorded for this planning change. Application tests are not rerun for documentation-only edits; the historical 67-test PostgreSQL result is not a new result today. No application/database/dependency changes, servers, privileged installs, extra agents, commits or external actions.

Actual validation: `.venv\Scripts\python .local/check_reconciled_docs.py` passed for 11 Markdown files, 29 local links and all 73 requirement IDs; an additional read-only section check confirmed exactly M2B.1 through M2B.8 in order. `git diff --check` returned zero, with the existing untracked-content limitation. These checks validate documentation structure, not runnable M2B behavior.

Changed files: new docs/M2B.md; updated docs/PLAN.md, REQUIREMENTS.md, STATUS.md and AGENTS.md. Current branch remains unborn codex/m0-m1-portal with existing untracked work preserved. Five-minute planning walkthrough and three optional exercises are in M2B.md. Next action is review of the task split; implementation awaits explicit continuation. Proposed commit message after review: `docs: split M2B simulator milestone into eight reviewable tasks`.

---

# Historical M2A checkpoint - 2026-11-03 (America/Los_Angeles)

The implementation evidence below remains valid for its date; current M2B task order and next-step wording are defined above and in M2B.md.

## Outcome and review gate

**M2A is implemented locally and ready for review. Stop here; M2B execution is not authorized.** Actual PostgreSQL 18.1 evidence now covers fresh migrations, immutable version/input metadata, durable queued submission, competing identical requests and a real database-server restart. Docker/Compose/Linux/hosted GitLab and physical phone remain unverified. No agent, scheduler, CAN comparison runtime, hardware reservation, attempt or test outcome has been implemented. Queued synthetic requests are not PASS/FAIL results or simulated execution.

Working features: Engineer/Admin draft authoring; immutable published manifests with separate audited approval/revocation; explicit version versus catalog grants; private bounded/checksummed input upload/download; typed strict v1 APIs; service principal/token scope/expiry/rotation/revocation; account/invitation/global-session revocation; atomic whole-batch permission validation; requester-scoped idempotency/hash and stable Batch/Job/Run IDs; immutable queued context; health/readiness; responsive queue/catalog/history/detail forms. Admin submission still requires active membership and explicit version/device grants. See [M2A.md](M2A.md) for API contracts, setup, safety limits and five-minute demo.

## Prerequisites resolved without host changes

Docker engine remains unavailable. A broader read-only search found existing PostgreSQL 18.1 binaries at `C:\Program Files\PostgreSQL\18\bin`, despite psql not being on PATH. Initialized a **new workspace-only** `.local/m2a-pg` cluster, SCRAM-authenticated with a private generated password, bound to 127.0.0.1:55439. No Windows service, installed component, firewall, other cluster or original SQLite data was changed. The earlier async Docker question became unnecessary once this native path worked.

The dedicated integration database is hardware_lab_m2a; Django created/destroyed only its dedicated test database during tests. Cold-restart/live/browser evidence used a separate hardware_lab_m2a_review database with random temporary credentials and offline synthetic metadata. At handoff temporary credentials are retired and owned review/web/database processes stopped; records/cluster are preserved. Normal human lab accounts have not been pre-created in PostgreSQL; use interactive bootstrap after starting/migrating the database. SQLite accounts/data remain separate and preserved.

## Actual commands and results

| Command/check | Actual result |
| --- | --- |
| `git status --short --branch` | Still unborn codex/m0-m1-portal with untracked project files; no commits/remote/push/merge |
| `docker version/info`, PATH check, then search Program Files/PostgreSQL | Engine unavailable; psql not on PATH; installed postgres reports 18.1 |
| `scripts/postgres-local.ps1 -Action init/start/migrate` | New isolated native cluster started with SCRAM; all 0001/0002/0003/auth/session migrations applied on PostgreSQL |
| `scripts/postgres-local.ps1 -Action test` (final substantive suite, `.local/m2a-pg-tests-final.txt`) | **67 tests passed in 18.808 seconds, no skips**; includes all 39 original portal tests plus M2A regression/integration cases |
| PostgreSQL-only competing connections test | Same concurrent key/body -> one Batch, Job, Run; one created response and one replay; different connections both succeed without duplicate creation |
| `tests/m2a_review.py prepare`, actual `pg_ctl stop/start`, then `check` | PASS: real server restart retained user, offline simulated device, queued job and immutable snapshot hash |
| `tests/m2a_http_smoke.py` against running PostgreSQL-backed loopback server | PASS: same-origin session login/queue form, scoped bearer queue, identical replay, changed-content 409, health/readiness and POST logout |
| `scripts/lab.ps1 -Action migrate` twice with actual PostgreSQL configured | Both repeat runs: `No migrations to apply` |
| `manage.py makemigrations --check --dry-run` with authorized PostgreSQL connectivity | `No changes detected` |
| `scripts/lab.ps1 -Action check`, `ruff check web contracts tests`, `pip check`, compileall | Passed; no Django system issues or broken requirements |
| `python -m build --no-isolation --sdist-extract-dir .local/build-source --outdir .local/dist` | Built source distribution and installable contracts wheel successfully |
| Earlier quick-start SQLite test run | 63 tests ran: 61 passed, 2 PostgreSQL-only tests correctly skipped. Four later regressions were verified on PostgreSQL; do not call this a current full SQLite-suite result |
| Browser layout snapshots | Desktop jobs 1440x1000, phone queue/details 390x844 inspected; no horizontal overflow (width/content 1440/1440 desktop, 375/375 with phone scrollbar) |
| `.local/check_reconciled_docs.py`, `git diff --check` | Documentation structure/links/73 requirement IDs pass; Git's whitespace check covers no untracked content, so not claimed as a complete added-code diff review |

The first implementation run exposed a local import shadowing Membership; the review run caught denial handling in legacy member/grant forms. Both were fixed and the full original+M2A suite passed. A package build initially failed on a sandbox temporary-directory rename; keeping its extraction directory inside the workspace fixed it. An un-escalated PostgreSQL consistency probe was denied by executor socket permissions, then rerun successfully with authorized local access. None is hidden as a passed check. Cosmetic device labels/status alignment were refined after the suite and re-rendered; no new execution behavior was introduced.

Cleanup: the web process-group interrupt also ended its child PostgreSQL process, so the first subsequent explicit stop reported no such process. Verified no server running, restarted only the workspace cluster, confirmed both queued review jobs survived recovery, then stopped it cleanly with pg_ctl. Temporary review account/tokens were retired and their private credential file removed; the dedicated cluster password/data remain ignored and preserved for local reuse.

Tests cover strict schemas/duplicate fields/bounds, authoring ownership, separate approval/version grants, whole-batch rollback, wrong header/capability denial, foreign/private inputs, upload size/hash/name/replay, SQL immutability, historical snapshots, service scope/expiry/rotation/revocation/no-session-fallback, browser CSRF, global session epoch/reactivation, project-versus-platform account authority, invitation revocation, own job/direct-ID access and original portal behavior. Test helpers explicitly label PostgreSQL-only assertions; no mocks/SQLite are used as submission-lock proof. These are not M3 scheduling/physical recovery tests.

## Changed files in M2A

New: contracts/__init__.py and v1.py; lab/submissions.py, api.py, portal_jobs.py, apps.py, signals.py, test_m2a.py; migrations 0002 and 0003; seed_simulated_catalog management command; queue/job/input_upload/workbench templates; examples/can synthetic fixtures; pyproject.toml; deploy/Dockerfile and Compose web configuration; .gitlab-ci.yml/.dockerignore; scripts/postgres-local.ps1; tests/m2a_review.py and m2a_http_smoke.py; docs/M2A.md; m2a screenshot evidence.

Updated: existing models/access/forms/views/middleware/settings/URLs, portal/static styles, requirements source/lock, .gitignore, AGENTS, README and architecture/security/decisions/plan/requirements/status docs. No existing user data was reset, no remote created and no automatic commit/push/publish performed. No additional agents were used.

## Limits and next exact action

- Actual platform evidence is native Windows/Python 3.11.4/PostgreSQL 18.1. PostgreSQL 16 Compose/CI, Docker image build, Linux deployment and hosted CI are **unverified**. CI configuration requires masked LAB_CI_POSTGRES_PASSWORD/LAB_CI_SECRET_KEY supplied outside Git; no personal hardware runner or credentials are configured.
- In-app browser Origin:null remains rejected; do not disable CSRF. Live same-origin HTTP tests passed. Screenshots are clearly labeled actual-template snapshots with inactive forms, not browser-authentication proof or hardware results. Physical phone/normal-browser interactive walkthrough remain review items.
- Version package digest, firmware, host environment and unavailable measurements remain null/unknown. Manifest checksum is real, but no executable CAN plugin exists. Queue expiry is stored/exposed, not processed without a scheduler. Cancellation/result/agent APIs are not enabled.
- Input store is bounded/path/checksum protected but trusts the local OS owner; a crash can leave private unreferenced blobs. No unsafe automatic orphan deletion/retention job exists. SQLite update-only snapshot protection is not equal to PostgreSQL update/delete triggers. Database/OS owner remains trusted, not tamper-proof.
- Existing development Python patch is old; update before release. No internet/MFA/production release is implemented. All services were local and temporary credentials retired. No unattended continuation is promised.

Review docs/M2A.md's run instructions/five-minute demo/three optional exercises. **Next authorized action after this handoff is review, not M2B implementation.** When explicitly asked to continue, read AGENTS/STATUS/PLAN and current code, then begin M2B with native agent enrollment/journal and bounded simulator execution. Preserve queued/history schema and approval/grant checks; add dispatch-time recheck and actual package digest rather than enabling execution of metadata-only versions.

Suggested commit message after review: `feat: add approved catalog and PostgreSQL-backed idempotent queued submissions`. Do not commit automatically.

---

# Historical reconciliation checkpoint - 2026-11-03 (America/Los_Angeles)

The reconciliation report below is retained as history; its next-action/current-status wording is superseded by the M2A checkpoint above.

## Reconciliation outcome and authorization

The user requested one plan covering the original Hardware Validation Lab ideas and the LabFlow Detailed Implementation Plan PDF. **Documentation reconciliation is complete and ready for review. No new implementation gate was started.** [PLAN.md](PLAN.md) is the single current roadmap; [REQUIREMENTS.md](REQUIREMENTS.md) maps 73 requirement groups, every original brief section and all PDF page groups to acceptance evidence/status. Supporting architecture/security/decisions/workflow/demo documents now use the same future gate names. Historical evidence below is preserved rather than relabeled.

Keep the existing Django application and four project-scoped human roles. Add the PDF's CAN comparison, typed APIs, durable idempotent jobs, scoped service identities, native journaled agent, reconciliation, provider-independent CLI, CI reports, schedules and measurable failure injection. Preserve every original later technology and safety restriction. Do not claim FastAPI-specific experience from the Django substitution.

New order: preserved M0/M1 -> M2A PostgreSQL/approved catalog/durable queued submission -> M2B native agent/CAN simulator MVP -> M3 parallel ownership/recovery/schedules -> separate M3C coordinated reservations -> M4 core CI/reporting -> M5 real adapters/Unix/secure phone -> M6A Celery/RabbitMQ/outbox -> M6B InfluxDB/MongoDB/C++ -> M7 Kafka/Kubernetes/Snowflake. Every individual gate stops for review. Original/PDF numbers are historical and map through PLAN's crosswalk. No source prompt or planning request authorizes automatic implementation, remote creation, CI connection, host exposure, purchases or commits.

## Changed files in this documentation session

- Updated README.md and AGENTS.md to point at the canonical plan and preserve scope/stop rules.
- Replaced docs/PLAN.md with the merged roadmap, common contracts, acceptance gates, source crosswalk and learning workflow.
- Added docs/REQUIREMENTS.md with 73 uniquely identified requirement groups, source coverage, current skills evidence and a five-minute planning review/three exercises.
- Updated docs/ARCHITECTURE.md, SECURITY.md, DECISIONS.md and DEMO.md for consistent naming/contracts/security boundaries. Added a clearly planned architecture diagram.
- Prepended this checkpoint to docs/STATUS.md, preserving the 2026-11-02 implementation evidence below.

No application source, dependency lock, runtime configuration, database schema or existing tests changed. Private ignored PDF render/check helpers under .local are inspection intermediates, not application features. No agents, servers or external services were started for this documentation session. No commits/pushes/publication or host security changes.

## Actual checks this session

- Read original user brief, all 18 PDF pages during reconciliation/review, current AGENTS/STATUS/PLAN and relevant code/docs; compared implementation claims with models/routes and the historical test log.
- `git status --short --branch`: still unborn `codex/m0-m1-portal`, existing new project files untracked; preserve them. No remote/commit operation performed.
- `.venv\Scripts\python .local/check_reconciled_docs.py`: passed across nine Markdown files; local Markdown links resolve, code fences/whitespace clean, all 73 unique IDs present and all 11 gate labels/topic markers found. This is a structural check, not proof of implemented requirements. Source coverage and consistency were reviewed separately.
- `git diff --check`: exit 0, with the same caveat that Git does not inspect untracked file content; the documentation checker did inspect the Markdown content directly.
- Application tests were **not rerun**, because changes are documentation-only. The 39 passing tests and live HTTP evidence below remain dated 2026-11-02. No new PostgreSQL/simulator/CI/hardware/integration result is claimed.

## Remaining limits and next exact action

M0/M1 remain implemented locally with the prior regular-browser/physical-phone/PostgreSQL evidence limits. The last environment inspection found the Docker engine stopped and psql absent; those prerequisites were not rechecked today. All later features and additional skills remain planned. The PDF's proposed timings and core 90-130-hour estimate are not measured results or a commitment for the expanded roadmap.

Review the merged PLAN and REQUIREMENTS five-minute walkthrough and the existing M0/M1 demonstration. **Only after explicit continuation, begin M2A**: inspect Git/current files and prerequisites, establish actual PostgreSQL integration without privileged installation/security changes, then implement approved immutable catalog, input artifacts, service identity and idempotent queued submission. If PostgreSQL remains unavailable, accurately record the blocker; never pass that gate using SQLite. Do not skip directly to simulator, physical tests or later services.

Three review exercises are in REQUIREMENTS. Proposed documentation commit message after review: `docs: reconcile hardware validation and LabFlow requirements into one gated roadmap`. No automatic commit.

---

# Historical session checkpoint — 2026-11-02 (America/Los_Angeles)

The implementation facts below are preserved from that session. Its future-milestone references and next-action wording are superseded by the current checkpoint and unified PLAN above.

## Outcome and active gate

**M0 foundation and M1 secure portal are implemented locally and ready for milestone review. Stop here; M2 has not started.** Local HTTP/security checks passed. Layout was inspected in desktop and phone-sized browser viewports using labeled Django-rendered snapshots. Interactive sign-in in a regular browser remains a user review item because the available in-app browser sends Origin:null, which CSRF correctly rejects. No PostgreSQL integration, simulator testing, real-device testing or external integration is claimed.

Current branch: `codex/m0-m1-portal`, unborn (no commits). Workspace initially contained only `.git`; no existing application files were overwritten. No remote exists. Nothing committed, pushed, merged, published or purchased. No extra agents were spawned. No host security settings or privileged components were changed.

Working features: local admin bootstrap; invite-only single-use expiring codes; email/password sign-in and POST sign-out; local-sink recovery; active-account checks; project Administrator/Test Engineer/Operator/Viewer roles; explicit catalog/device visibility grants; membership/role/grant mutation and immediate request-level revocation; security audit; responsive dashboard/catalog/devices/runs/results/access/audit pages. Unauthorized lists and direct URLs are filtered. Catalog records are non-executable, and empty states explicitly explain no discovery/execution/results.

## Actual commands and results

| Command/check | Observed result |
| --- | --- |
| `git status --short --branch`, `git log -1 --oneline`, `git remote -v` at inspection | Empty unborn master, no history, no remote; feature branch subsequently created |
| `python --version`, `py -0p` | Python 3.11.4 executable works; py launcher reports no registered installations |
| `docker version`, `docker info` | Docker CLI 20.10.23 present; engine pipe unavailable/stopped |
| `Get-Command psql` | No psql executable found |
| `.venv\Scripts\python -m pip install Django==5.2.18 psycopg[binary]==3.2.13` | Installed successfully after upgrading project-local pip to 26.3 with Windows HTTPS and SHA-256 verification; no TLS bypass |
| Initial migration generation and `manage.py migrate` | Initial schema created and migrations applied successfully on SQLite |
| `scripts/lab.ps1 -Action test` (final run, full output `.local/test-results.txt`) | **39 tests passed in 12.872 seconds**, no system-check issues; test DB destroyed automatically |
| Fresh SQLite file selected via LAB_SQLITE_PATH, `scripts/lab.ps1 -Action migrate` twice | All initial migrations applied; second run: `No migrations to apply` |
| `manage.py makemigrations --check --dry-run` | `No changes detected` |
| `scripts/lab.ps1 -Action check` / system check during tests | `System check identified no issues (0 silenced)` |
| `.venv\Scripts\python -m pip check` | `No broken requirements found` |
| `.venv\Scripts\python -m compileall -q web tests` | Exit 0 |
| `.venv\Scripts\python tests/http_smoke.py` against isolated QA DB/server on 127.0.0.1:8765 | PASS: real same-origin HTTP login, session-backed dashboard, no-store headers, CSS, rejection of null Origin, POST logout |
| Django loopback startup | Port 8000 denied by Windows; port 8765 served real HTTP successfully; no firewall/security changes |
| Browser login POST | Rejected 403: `Origin checking failed - null does not match any trusted origins`; protection retained and regression-tested |
| `tests/render_browser_review.py` + loopback snapshot server | Seven real template-rendered pages exported; forms disabled, CSRF values removed, review-only label visible |
| Browser desktop overview at 1440×1000 | Inspected; content width equaled viewport width (1425 CSS px after scrollbar), no horizontal overflow |
| Browser mobile overview at 390×844; users at 320×740 | Inspected; no horizontal overflow (375/375 and 305/305 CSS px respectively, scrollbar-dependent) |
| Browser keyboard navigation | Tab from skip link moved focus to the brand anchor; native links/forms/details and focus-visible styling retained. Full screen-reader audit not performed |
| `git diff --check` | Exit 0; repository has only untracked new files, so this is not a full content review of added files |

Tests cover distinct projects/users/devices/tests, four dashboards, direct foreign/ungranted URLs, Viewer/Engineer/Operator mutation denial, platform-versus-project authority, payload escalation attempts, grant and membership revocation, inactive sessions/users, generic invalid login, CSRF, null Origin, account/IP throttling/expiry, external redirect rejection, invitation use/expiry/weak-password/revoked-inviter/existing-account safety, recovery/expiry/session invalidation, audit isolation, headers and validated bootstrap. The first suite exposed a class-method decorator error and a test cookie shortcut issue; both were fixed before the passing runs. No placeholder test is counted as execution evidence.

## Changed files

All are new: README.md, AGENTS.md, .gitignore, .env.example, requirements.txt, requirements.lock; scripts/lab.ps1; deploy/compose.yaml; docs/PLAN.md, ARCHITECTURE.md, SECURITY.md, DECISIONS.md, STATUS.md, DEMO.md; docs/screenshots/desktop-overview.jpg and mobile-overview.jpg; web/manage.py and config settings/URLs/WSGI; lab models/migration/access/services/forms/views/middleware/logging/management commands/tests; responsive templates and static CSS; three isolated review/HTTP helpers under tests/.

Ignored `.local/` contains private runtime secret/database/mail locations, temporary review data and test logs. These are not deliverables or shared credentials. The normal quick-start lab database has no pre-created human account; run interactive bootstrap. Temporary browser review credentials are retired during handoff; review server processes are stopped. The retained snapshots are explicitly labeled and contain no real hardware/results.

## Limits and risks

- PostgreSQL setup is supplied but **not run**: Docker engine stopped, psql absent. Row-lock behavior, PostgreSQL migrations and concurrency remain unverified. No SQLite result proves distributed ownership.
- No simulator/agent/runner/jobs/leases/test versions/approvals/artifact downloads/real hardware exist. Run submissions cannot execute anything. M2+ technologies remain planned.
- Local-only HTTP, no admin MFA/OIDC, external mail or production settings. Secure cookies/HTTPS/MFA and deployment review are mandatory before any internet access. Do not bind the server beyond loopback.
- Regular-browser interactive login and physical phone access were not checked. In-app authentication is blocked by its null Origin; direct HTTP login is proven. Layout screenshots are rendering evidence only.
- Tests ran on Windows/Python 3.11.4/SQLite. Linux/WSL2 and PostgreSQL need their own runs. The interpreter patch is old; update before deployment. WSL USB visibility is not assumed.
- No role impersonation/preview, invitation revocation UI, all-session revocation UI, public registration, or platform account-edit UI. Trusted local OS/database operators are outside application-user restrictions. See SECURITY.md for reactivation/session behavior and release work.

## How to review and next exact action

Run `scripts/lab.ps1 -Action bootstrap` (after migrate) to choose your own account/password, then `scripts/lab.ps1 -Action run`. Open http://127.0.0.1:8765 in a regular local browser. Follow docs/DEMO.md for separate five-minute M0 and M1 demonstrations and the three interview exercises. Screenshot references are layout snapshots, not hardware evidence.

**Next action is your M0/M1 review, not automatic M2 implementation.** If you ask to continue, first read AGENTS.md, PLAN.md and this file; inspect current Git/files; then begin M2's immutable versions/approval and simulator design. If you want PostgreSQL checks first, start an already installed engine yourself or supply a local PostgreSQL endpoint; no privileged installation is assumed.

Suggested commit message after your review: `feat: add local Django foundation and project-scoped secure portal`. Do not commit automatically.
