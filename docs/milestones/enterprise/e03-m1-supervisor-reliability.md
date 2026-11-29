# E03-M1: Forecasting Supervisor Reliability

Baseline `c7e3299`. Status: corrected locally, **uncommitted**, awaiting owner review. It has
not run in GitHub CI. Fixes [R-51](../../audits/implementation-risk-register.md).

## Failure

`test_the_supervisor_stops_a_tree_over_the_limit` raised `PermissionError` at
`scripts/run_energy_forecasting.py:83` on macOS: run `46223668771` (Python 3.12) and run
`46265376042` (Python 3.11). The owner reports that both targeted reruns passed.

## Root cause

After a memory-limit stop the supervisor called `killpg`, left the loop, and called `killpg`
again if `poll()` had not yet reaped the child. On macOS, `killpg` on a group whose only
members are exiting or zombies raises `PermissionError` (`EPERM`), not
`ProcessLookupError`. The second call raced the child's exit. The exception skipped
`wait()`, exit code 9 and the resource record.

Reproduced on macOS 15.6.1, Python 3.12.8, 14 CPUs:

| Probe | Result |
| --- | --- |
| Group holding one unreaped zombie | `PermissionError`; after reaping, `ProcessLookupError` |
| Kill, `poll`, kill (the old sequence), small child | Second kill refused in 48 of 150 |
| The same with a 300 MB child | Refused in 8 of 40 |
| Unmodified `supervise`, memory stop | 1 failure in 100 |

The explanation that XNU finds no signalable member and answers `EPERM` is an inference
from this behaviour; kernel source was not examined. The first `killpg` was exposed to the
same race if the child exited between the `ps` sample and the signal; that was not observed.

**Second defect, also reproduced:** when the stage exited by itself, no signal was sent, so
a descendant it had started kept running.

## Correction

Only `scripts/run_energy_forecasting.py` changed.

- One kill path, in the cleanup block, for memory stops, errors and normal exits.
- `stop_process_group` sends `SIGKILL`, then returns only when `ps` shows no non-zombie
  member of the group, waiting at most 5 s.
- `PermissionError` is not ignored: if a member is still live after the wait, the original
  error is raised. A survivor of a delivered signal raises `RuntimeError`.
  `ProcessLookupError` means the group no longer exists.
- Unchanged: the 4 GB limit, 2 GB target, 0.25 s sampling, tree memory sum, exit code 9,
  the stage's own exit code and the resource record fields.
- Changed: descendants left in the group after a normal exit are now killed.

## Review follow-up: inspection failures

The owner's review accepted E03-M1 conditionally, pending the behaviour when `ps` fails.
The first version of this record said the group could be left running. **That was wrong:**
`SIGKILL` is sent before cleanup calls `ps`. With every `ps` call failing, that version
killed the stage (wait status -9), but it did not reap it, raised the cleanup `ps` error in
place of the monitoring error (kept only as context) and did not say cleanup was
unverified. By its code, a refusal followed by a `ps` failure would also have surfaced as
the `ps` error.

| Case | Behaviour now |
| --- | --- |
| Monitoring fails, cleanup verified | The original error is raised |
| `ps` fails during cleanup verification | `CleanupError`: unverified, whether `SIGKILL` was sent or refused; the `ps` error and any refusal stay in the chain |
| Monitoring and cleanup both fail | An exception group holding the original error, then the cleanup error (`CleanupError`, or the `PermissionError` of a verified-live group) |
| Memory stop, cleanup fails | The cleanup error, with a note that the stage was over the limit; no record and no exit code 9 |
| Cleanup fails | The stage is reaped if it exits within 1 s; supervision does not block on a live one |

The limit, sampling, exit codes and successful resource record are unchanged.

## Verification

After the follow-up, targeted checks only, on 3.11.18 and 3.12.8: the supervisor and E03B
experiment tests (26 passed on each); 500 memory stops (all exit 9 on each); 4 selected
holdout supervisor and receipt tests passed on each; the 17 supervisor tests in reverse
order on each. Ruff lint and format and mypy (`src` and both supervisor scripts) passed.
Six new cases cover `ps` failing during monitoring, verification or both, with and without
a simulated refusal. No test process was left running.

The table and paragraphs below describe the **first version**, with 11 new tests. The full
suites were not repeated after the follow-up.

Local, in a disposable copy, using existing environments with the pinned packages. Nothing
was installed.

| Check | Python 3.11.18 | Python 3.12.8 |
| --- | --- | --- |
| Full suite with coverage | 554 passed, 89.64%, 921 s | 554 passed, 89.64%, 961 s |
| 500 repeated memory stops | 500 exit 9, about 17 s | 500 exit 9, about 17 s |

Ruff lint and format passed; mypy passed for `src` and for the changed script. The 11 new
tests also passed in reverse order and each alone (3.12.8). No test process or
`caffeinate` was left running after runs of the corrected script.

New file `tests/unit/test_process_supervisor.py` (standard library only, so every CI job
runs it) covers normal exit codes and resource values, repeated memory stops, descendant
cleanup after a memory stop and after exits 0 and 3, the real zombie-only race, a refusal
while the group exits, and genuine refusals through the helper and `supervise`.

Against the old script, 7 of the 11 failed. Only the two descendant-after-exit failures are
behavioural evidence from a real process; the other five use the new helper functions,
which the old script lacks. The repeated-stop test passed on the old script, as the race is
intermittent. The old script's failing tests left sleeping orphans, which ended by
themselves.

## Code version and E03 evidence

**The corrected supervisor belongs to a code version after E03.** The E03C-B1 receipt
records the old script, SHA-256 `cedea825…6ee222` (identical to `c7e3299`); the new one is
`f69bf1d5…a702c`. Receipt verification against this code will therefore fail on `code`.
This is intended: the frozen run belongs to the earlier version. E03 results were produced
by the old supervisor, and the E03C-B2 evaluation exited normally with code 0. Earlier
records are left as written.

The 2025 benchmark was not read or parsed, no model was refitted and no evaluation was run;
tests used invented data. Names, sizes and modification times under
`outputs/energy_forecasting/`, the attempt ledger and
`~/Desktop/energy-platform-evidence-backup/` matched before and after (1,939 entries, including
checksums of the ledger files and the receipt). Other file contents were not rehashed.

## Residual risks

- A descendant that starts its own session or process group is not killed. It is counted in
  memory only while its parent chain still leads to the stage.
- A group with both signalable and unsignalable members can accept `killpg`; the survivor
  check then raises `RuntimeError` rather than stopping it.
- A genuine refusal was simulated; no process owned by another user was created.
- A process that stays unkillable for more than 5 s raises, with no resource record.
- If `ps` fails, `SIGKILL` is still attempted but its effect is unverified, descendants
  included. If it is also refused, the group may keep running; the error says so.
- A second interrupt during cleanup can cut verification short. An error starting
  `caffeinate`, which happens before the protected block, would still skip cleanup
  (present before E03-M1; not changed).
- A refusal that clears within the 5 s wait is treated as stopped, because nothing is left
  running.
- Memory sampling can still miss short spikes; `caffeinate` is still not waited on.
- Linux and GitHub-hosted macOS are unverified until the owner pushes.
