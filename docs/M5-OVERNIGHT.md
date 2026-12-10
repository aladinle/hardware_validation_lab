# Task 6: declared eight-hour workload

Acceptance note, 2026-12-09: the user accepted the partial 114-check / 1h 53m result, waived the full-duration rerun for progression, and authorized task 6 merge then task 7. This is an explicit user acceptance, not evidence of an eight-hour PASS. Original stale RUNNING status, worker reports and incomplete audit remain unchanged. The procedures below retain their original declared-duration criteria for any future actual full-duration run.

This is a **standalone Windows filesystem measurement**, using the existing bounded directory adapter and Windows Job Object supervisor. It does not create portal Jobs/Attempts or prove PostgreSQL scheduling/end-to-end portal endurance. Task 4's physical USB evidence and Task 5's Linux service evidence remain separate.

## Declared run and bounds

The authorized run lasts 28,800 seconds, with one 1 MiB write/read/checksum operation at each one-minute boundary: 480 checks, at most 480 MiB written and read. It uses a new owned directory under the D: workspace `.local` folder, separate from USB E:. Existing files are preserved. Each temporary file is deleted through its owned handle; the original directory marker and measured reports remain. This is not whole-drive stress, raw IO or physical media certification.

Each worker starts suspended, is attached to the existing kill-on-close Windows Job Object, then resumes. Two processes accommodate the Windows venv launcher plus interpreter; committed memory is limited to 128 MiB and aggregate CPU time to 20 seconds. The storage operation has a 10-second cooperative deadline and the supervisor a 15-second observation deadline. Unknown stop/cleanup, failed checks or mismatched identity stop the run without retry. No hardware lease is created or forcibly released.

The runner caps its observed peak working set at 128 MiB, retained report footprint at 32 MiB, duration at eight hours and total checks at 600 for any configured smoke/run. It retains bounded per-check JSON/error files, append-only samples and an atomically replaced status checkpoint. The operator selects a new output directory; an existing directory is rejected. No automatic resume/reinitialization occurs after a crash.

## Measurements and interpretation

`status.json` contains actual monotonic elapsed duration, UTC start/deadline/update/end timestamps, successful check count, source/volume/directory/marker identity, memory peaks, retained-file byte counts/growth and final outcome. `samples.jsonl` retains each actual checksum, byte count, confirmed-empty Job Object and resource sample. The worker JSON files retain comparison/cleanup evidence.

Runner memory is the OS-reported **peak working set** from GetProcessMemoryInfo. Worker memory is the maximum **Job Object committed-memory peak** measured across checks. These are different metrics; they are neither summed nor labeled total machine RAM. Retained disk sizes are sampled logical file sizes in the owned output tree, not allocated clusters or whole-volume growth. The transient 1 MiB file is measured by each actual storage report; it is not necessarily present at a retained-disk sample. There are no invented CPU/SSD temperature, power or GPU readings. The initial Win32_TemperatureProbe inventory is retained separately; an unverified sensor mapping is not a CPU/SSD temperature claim.

Source identity is frozen from the existing adapter/native packages plus the overnight runner itself. Do not edit these source files while a run is active. A mismatch stops the run. Absolute scheduling refuses a missed check more than thirty seconds late, worker observation exceeding fifteen seconds or excessive final duration; it does not issue a burst of catch-up IO or treat sleep time as continuous workload coverage. No power/sleep settings are changed. Keep the machine powered and awake for the declared duration. Reboot, suspension or killing the runner may leave a stale RUNNING checkpoint; that is incomplete evidence, never PASS.

Only the completed full-duration run may set `overnight_gate_passed=true`. A two/three-second smoke PASS leaves that flag false. CANCELLED/ERROR never closes the gate. A Python interrupt conservatively marks cleanup REVIEW_REQUIRED; a cooperative STOP after confirmed complete cleanup can report cancellation without uncertainty. Status and elapsed duration alone do not prove hardware readiness.

Reference metric definitions: [process memory counters](https://learn.microsoft.com/en-us/windows/win32/api/psapi/ns-psapi-process_memory_counters), [Job Object memory peaks](https://learn.microsoft.com/en-us/windows/win32/api/winnt/ns-winnt-jobobject_extended_limit_information).

## Start, inspect and stop

Use the project virtual environment and a new output name:

```powershell
& .\.venv\Scripts\python scripts/overnight_review.py `
  --output '.local\overnight-new' --duration-seconds 28800 --interval-seconds 60
```

This foreground example is for a new separately intended run. **Do not rerun it while the current authorized run is active.** Its exact PID, output directory, start/deadline and source digest are in STATUS and the private launcher receipt. The actual run was launched hidden with separate stdout/stderr files and verified at its first real checkpoint.

For the current run:

```powershell
Get-Content -LiteralPath '.local\m5-task6-8h-20261208-final\status.json'
Get-Content -LiteralPath '.local\m5-task6-8h-20261208-final\samples.jsonl' -Tail 2
# Only when an operator actually wants cancellation:
Set-Content -LiteralPath '.local\m5-task6-8h-20261208-final\STOP' -Value 'operator stop'
```

STOP is checked during idle waits and by the contained worker between IO chunks. Wait for CANCELLED/ERROR and confirmed process termination before changing runner sources. Do not delete output or create a replacement run to conceal a failure. Source edits, commits/checkouts that change pinned files, reboots and forced process termination invalidate continued-run assumptions.

After the deadline, inspect status and retained reports, confirm the exact runner has stopped, verify all 480 checks/cleanup and source identity, and reconcile actual duration, cadence, memory and disk growth. A stale RUNNING file needs process/last-update investigation. Keep any incomplete result labeled incomplete. No overnight PASS is claimed at launch, and no next milestone starts automatically.

## Validation and five-minute review

Inspection on 2026-12-09 found the original run **INCOMPLETE_STALE_RUNNING**: last checkpoint 114/480 checks at 1h 53m; PID 8328 and all matching runner/worker processes are absent, with no final report. All 114 completed reports, source/identity/checksums, cleanup and Job Object-empty samples were independently verified. Separate ignored audit/process receipts preserve this finding without changing the original stale status. These partial metrics cannot close the eight-hour gate. Do not run the original example/output again or append/merge samples into a replacement run; report the incomplete result and obtain user continuation for a new full-duration run.

`python -m unittest discover -s tests -p test_overnight_review.py -v` covers invalid bounds, actual short contained IO/memory, operator STOP and conservative interrupt cleanup. All short checks remain explicitly insufficient for overnight evidence. Ruff/whitespace checks cover the added script/tests; application runtime and approved native source are unchanged.

For five minutes, inspect the declaration/deadline and current samples, compare a retained worker hash/write/read/cleanup report, explain the two memory metrics and sampled disk scope, then compare short-smoke versus full-duration gate flags. Do not launch a second run or stop the active run just to demo it.

Three exercises:

1. Explain why eight hours of wall time or an asleep machine is not eight hours of sampled workload coverage.
2. Distinguish runner working-set peak, worker committed-memory peak, transient IO bytes and retained logical disk growth.
3. Explain why interruption or stale RUNNING state cannot be converted to PASS by restarting under a new identity/output path.
