# M3C coordinated simulator reservations

M3C is implemented for review on `features/m3c-coordinated-reservations`, based on the M3.4–M3.7 local merge `93c4bab`. See [STATUS.md](STATUS.md) for the measured evidence.

A coordinated job runs one approved simulator workload and reserves 2–20 configured devices on the same enrolled agent. The primary device selects the test item and its inputs. Every device needs an explicit grant, the approved version's capability and an enabled policy for the same agent and version. All devices must be attached with the same simulator profile before dispatch. The existing 0.8.0 agent records the entire device set in one journal execution.

The scheduler uses one worker slot, the agent, every device and the union of configured shared resources. It checks the whole set under PostgreSQL locks in stable order. It commits one attempt and all leases together. When a ready group is waiting on an active lease, younger overlapping work also waits during that scan. Disjoint work can proceed. The job detail shows the requested devices and its queue state.

Current access to every device is checked at submission, dispatch and scoped reads. A grant revoked during a run requests a safe stop. Detaching any member of a running set also requests a stop. Detach and uncertain execution retain the entire reservation. A clean result keeps the leases held until explicit administrator release verifies the original assignment, confirmed termination and fresh acknowledged idle readiness. Release applies to the complete set in one transaction.

## Submit a coordinated job

In **Test Catalog**, open **Prepare simulator run** on the approved version. Select the primary **Device** and the **Additional devices for a coordinated reservation**, then choose inputs and queue the job. The form requires the normal signed-in session and CSRF token.

The v1 API accepts an explicit `coordinated_device_ids` array on `POST /api/v1/jobs`. Include the primary device in the set and send one test item. Reordering the array replays the same request with the same idempotency key. Choosing a different primary device changes the request.

```json
{
  "project_id": "PROJECT_ID",
  "coordinated_device_ids": ["DEVICE_A", "DEVICE_B"],
  "items": [{
    "version_id": "VERSION_ID",
    "device_id": "DEVICE_A",
    "expected_artifact_id": "EXPECTED_ID",
    "actual_artifact_id": "ACTUAL_ID",
    "parameters": {"header_bytes": 2}
  }]
}
```

## Five-minute walkthrough

Prepare an isolated PostgreSQL simulator scope using [the M2B.7 setup](M2B_7.md#setup-before-the-five-minute-demo). Apply migration 0014. Enroll one native agent with both devices in its inventory scope. Configure both policies for the same approved version and wheel, and attach both with the `normal` profile. Use two worker slots to distinguish resource exclusion from global capacity. The same shared key on both policies produces five leases, and distinct shared keys produce six.

1. **Minute 0–1.** Queue A as the primary device with B as an additional device. Queue a second request with B primary and A additional.
2. **Minute 1–2.** Poll the agent for fresh readiness. Run `python web/manage.py scheduler --confirm-simulated` in two backend shells. The older request should reserve the whole set. The second should stay queued with zero leases.
3. **Minute 2–3.** Poll the installed agent twice. Confirm that the same execution ID appears both times and only the first poll records a new launch. Check the job's PASS and the full assignment device list in the versioned report.
4. **Minute 3–4.** With fresh acknowledged idle readiness, run `python web/manage.py simulator release --actor ADMIN_EMAIL --job FIRST_JOB_ID --confirm-simulated`. The first reservation releases together. Run the scheduler and poll to complete the second job, then release it.
5. **Minute 4–5.** In the isolated scope, attach both devices with `cooperative_wait` and run a third coordinated job. While the worker runs, detach the secondary device using `python web/manage.py simulator detach --actor ADMIN_EMAIL --project PROJECT_ID --device DEVICE_B --confirm-simulated`. Verify confirmed cancellation and that every lease stays held in quarantine.

## Three optional exercises

1. Why do sorted row locks and a single transaction matter when two schedulers see the same devices in reversed order?
2. How can unrelated work advance while an older coordinated job waits without acquiring any lease?
3. Why must detaching the secondary device stop the whole execution and preserve the full reservation?
