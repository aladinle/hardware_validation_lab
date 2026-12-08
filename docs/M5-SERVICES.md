# Task 5: operating-system service recovery

This gate operates the existing **idle identity/heartbeat agent**, which cannot accept assignments, report a connected device or release hardware. Linux hardware workers remain unsupported by this unit. No new daemon, broker, credential format or runtime dependency is introduced.

## Linux user service

The [unit template](../deploy/systemd/hvl-heartbeat.service.in) uses the current user's systemd manager, `Restart=on-failure`, a one-second retry delay and at most three starts within thirty seconds. `KillMode=control-group` stops the service's process group; it does not establish hardware termination or authorize lease release. Output goes to the user journal; credentials stay in the selected private state file and never in the command line. The example is bounded to 1,000 one-second heartbeats, then exits successfully. It is not an overnight workload or an always-running production service.

The existing user manager must already be available. This procedure does not install system components, enable linger, configure startup at boot, change firewall/TLS settings or expose the portal. A user session/WSL shutdown can stop the user manager. A system-wide service and boot recovery require separate deployment decisions.

For a real deployment, enroll a dedicated identity against the intended backend using the existing enrollment flow. Keep Linux state on a private native Linux filesystem with directory mode 0700/file mode 0600. Preserve the original enrollment identity; do not copy a Windows native worker's credentials or journal into this heartbeat service. Non-loopback origins require verified HTTPS. User-service recovery does not bypass backend authorization, approval or readiness.

Render `@ROOT@`, `@PYTHON@` and `@STATE@` with absolute checkout, project-venv Python and credential paths. ExecStart values are quoted, and systemd's percent/backslash escaping still applies. WorkingDirectory accepts the whole path without surrounding quotes; the actual review covers the checkout path containing spaces. Keep real credentials out of unit files. Validate the rendered file before loading it:

```sh
systemd-analyze --user verify /absolute/private/hvl-heartbeat.service
systemctl --user link --runtime /absolute/private/hvl-heartbeat.service
systemctl --user daemon-reload
systemctl --user start hvl-heartbeat.service
systemctl --user show hvl-heartbeat.service -p MainPID -p NRestarts -p ActiveState
journalctl --user -u hvl-heartbeat.service --no-pager -n 50
systemctl --user stop hvl-heartbeat.service
systemctl --user disable --runtime hvl-heartbeat.service
systemctl --user daemon-reload
```

Do not automatically retry a physical workload after a service crash. The existing Windows native journal's recorded intent/unknown-completion rules and PostgreSQL fencing/quarantine remain authoritative.

## Actual bounded review

From the repository root in Ubuntu, using an existing project virtual environment:

```sh
.local/m4-ci-linux-cli/bin/python tests/m5_systemd_review.py \
  --output .local/m5-systemd-review-new
```

The output directory must be new. This explicit review is not auto-discovered by unit tests or CI. It creates an ephemeral user runtime unit with a unique name and a loopback-only HTTP protocol fixture. Fixture identities/tokens are disposable and unregistered in the real portal. Private credential/unit files use a native Linux temporary directory; only non-secret proof, rendered unit and journal output are retained in the requested output directory. The service runs the existing agent from the project virtual environment.

The review returns HTTP 503 first and observes the actual agent exit/restart. It then accepts a real heartbeat, kills only this unit's main process with SIGKILL and observes a new PID, increased restart count and a successful heartbeat with the same identity/state hash. It stops the service, verifies PID zero/inactive and no additional contacts, checks journal status/error messages and absence of the token, removes the runtime unit and deletes private fixture state. PASS is recorded only after the unit is unloaded. No system unit, persistent enablement, hardware workload, normal-portal account or database job is created.

Actual Ubuntu WSL/systemd version, PIDs, restart counts and receipts are in [STATUS](STATUS.md). This proves user-systemd recovery/logging with the real agent and a protocol fixture. Ubuntu could not reach the existing Windows portal's loopback listener; no networking settings were changed. Therefore this review does not establish Linux-to-normal-portal integration, PostgreSQL scheduling, Windows-host reboot recovery, Linux hardware containment or physical-device readiness.

## Windows foreground and service status

The supported tested path remains a project-venv **foreground native agent**. Task 4 used the actual Windows native worker, original durable journal, Job Object containment, stored evidence and same-device post-result readiness/release. A bounded idle contact can be run separately for an enrolled idle identity:

```powershell
& .\.venv\Scripts\python -m agent heartbeat `
  --state-file '<private-idle-agent-state>' --count 3 --interval 1
```

For native storage, use the already approved directory, identity/state and original journal with `scripts/native_storage_agent.py`; never initialize a replacement journal to recover an outstanding execution. The service review does not rerun Task 4's completed phase harness or automatically enable native dispatch.

A Windows Service wrapper/SCM installation is **not implemented, installed or tested**. It is not necessary to add a privileged wrapper for this gate. Future service deployment must preserve account/file permissions, original journal and process-tree termination semantics; failure to prove stop/cleanup must still quarantine the allocation. macOS launchd remains unverified.

## Five-minute demo and exercises

Run the bounded review above and inspect `proof.json`: outage recovery, different PID after SIGKILL, increased restart count, same identity/state hash, inactive PID zero, unloaded unit. Inspect `journal.log` for the real rejection/restart/contact lines. Confirm the normal portal still has both native dispatch switches off. The test finishes in seconds; no overnight measurement is claimed.

Three exercises:

1. Explain why a restarted service and new PID do not prove that an earlier physical operation stopped.
2. Explain why explicit `systemctl stop` should stay stopped while a failed main process restarts, including start-rate limits.
3. Distinguish a user runtime service from a boot-enabled system service and a Windows foreground worker from an installed Windows Service.

Reference semantics: [systemd service restart and start limits](https://www.freedesktop.org/software/systemd/man/255/systemd.service.html), [user-manager operation](https://www.freedesktop.org/software/systemd/man/255/systemd-run.html). These links explain configuration; actual review receipts provide the execution evidence.
