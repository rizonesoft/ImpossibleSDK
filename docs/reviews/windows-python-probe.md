## Round 1: astra (`gpt-6.3-astra` via `codex`)

- Writer: claude
- Writer model: claude-opus-5-6
- Run: 2026-12-22T03:11:15Z
- Candidate: d482dfefa3c5a7c7aa65ff39b797e3279b983466
- Effort: medium
- Lenses: adversarial, integration, source-defect, consistency, quality, optimization
- Lines: 34
- Digest: 1c842fa107a5262c

### Adversarial: needs-attention

1. **P2.** Echoed probe arguments are cached as a valid interpreter. `tools/private_desktop.py:834` accepts marker substrings anywhere in stdout. The probe command itself contains both markers, so a launcher that echoes its arguments and exits successfully passes validation without executing Python.

   Path: A user-configured `WINDOWS_PYTHON` executable or diagnostic launcher.

   Evidence: ran `PYTHONPATH=tools python3 -B -c 'import private_desktop as p; print(p.find_windows_python({"WINDOWS_PYTHON":"/bin/echo"}),p._VERIFIED_WIN_PY)'`. Output was `['/bin/echo'] {('/bin/echo',): True}`. Require an unambiguous marker line with its corresponding exit status.

### Integration: needs-attention

2. **P2.** Successful retries can leave the Windows child unable to verify its owner. `tools/private_desktop.py:1511` starts the owner server before interpreter discovery. Its only accept attempt expires after 10 seconds, while the revised probe permits three 15-second attempts plus backoff.

   Path: A WSL caller of `private_desktop.popen()` encounters the loaded-machine startup timeout this change targets, followed by a successful retry.

   Evidence: traced `tools/private_desktop.py:1401-1413`, `1511-1517`, `817-831` and `627-641`. Reproduce with a first probe timing out after 15 seconds and a successful second probe. The accept thread has already exited. The Windows wrapper cannot receive its token and terminates the job with exit code 137. Start the owner server after interpreter discovery.

### Source-defect: approve

### Consistency: approve

### Quality: needs-attention

3. **P3.** The regression misses the distinction between an interpreter answer and echoed probe source. `tests/test_windows_capture.py:485-505` supplies only clean markers or empty stdout. The test passes with the false acceptance demonstrated in finding 1. Add a case containing the echoed probe command and verify that it remains uncached.

### Optimization: approve

LENS adversarial: findings
LENS integration: findings
LENS source-defect: clean
LENS consistency: clean
LENS quality: findings
LENS optimization: clean
HIGHEST: P2
OVERALL: needs-attention

## Round 2: none

- Writer: claude
- Writer model: claude-opus-5-6
- Run: 2026-12-22T03:14:18Z
- Candidate: 0bfab4fa0f2225b810db63322bbfa5f9a65a60b9
- Effort: medium
- Lenses: adversarial, integration, source-defect, consistency, quality, optimization
- Skipped: astra (exited 1)
- Lines: 1
- Digest: 0555d87060386853

No reviewer returned a review. This round is not an approval.

## Round 3: astra (`gpt-6.3-astra` via `codex`)

- Writer: claude
- Writer model: claude-opus-5-6
- Run: 2026-12-22T03:17:44Z
- Candidate: 0bfab4fa0f2225b810db63322bbfa5f9a65a60b9
- Effort: medium
- Lenses: adversarial, integration, source-defect, consistency, quality, optimization
- Lines: 34
- Digest: 8f6329c374eaaff7

### Adversarial: needs-attention

1. **P2.** Non-UTF-8 launcher diagnostics abort discovery without retrying. `tools/private_desktop.py:825` uses strict text decoding for both captured streams. A decoding failure escapes the exception handlers at lines 829-832.

   Path: A Windows launcher emits a localized startup error using its Windows code page while WSL expects UTF-8.

   Evidence: ran `PYTHONPATH=tools python3 -B -c 'import private_desktop as p,sys; p._probe_windows_python([sys.executable,"-c",r"import sys;sys.stderr.buffer.write(bytes([233]));sys.exit(1)"])'`. The probe raised `UnicodeDecodeError` instead of retrying. Capture bytes and compare the ASCII markers directly.

### Integration: needs-attention

2. **P2.** A Windows filesystem lookup still consumes the owner server's connection deadline. `tools/private_desktop.py:1556` evaluates `Path("/mnt/c/Windows/Temp").is_dir()` after starting the server.

   Path: A loaded Windows machine stalls a WSL-mounted filesystem metadata request for more than ten seconds before wrapper creation.

   Evidence: traced `tools/private_desktop.py:1401-1413`, `1518` and `1554-1556`. Delay that `is_dir()` call by eleven seconds. The sole accept thread expires before `Popen` launches the wrapper, leaving the child unable to authenticate its owner. Resolve the launch directory before starting the server.

### Source-defect: approve

### Consistency: approve

### Quality: needs-attention

3. **P3.** The startup-order regression overlooks the remaining Windows filesystem access. `tests/test_windows_capture.py:515-527` records path conversion, interpreter discovery, server creation and child creation, but leaves `Path.is_dir()` unobserved. The test passes with finding 2 present. Record that lookup in the ordering assertion too.

### Optimization: approve

LENS adversarial: findings
LENS integration: findings
LENS source-defect: clean
LENS consistency: clean
LENS quality: findings
LENS optimization: clean
HIGHEST: P2
OVERALL: needs-attention

## Round 4: none

- Writer: claude
- Writer model: claude-opus-5-6
- Run: 2026-12-22T03:24:24Z
- Candidate: df4067bd6da715a3e14e9c9738d56540a7f7931f
- Effort: medium
- Lenses: adversarial, integration, source-defect, consistency, quality, optimization
- Skipped: astra (exited 1)
- Lines: 1
- Digest: 0555d87060386853

No reviewer returned a review. This round is not an approval.

## Round 5: astra (`gpt-6.3-astra` via `codex`)

- Writer: claude
- Writer model: claude-opus-5-6
- Run: 2026-12-22T03:30:08Z
- Candidate: df4067bd6da715a3e14e9c9738d56540a7f7931f
- Effort: medium
- Lenses: adversarial, integration, source-defect, consistency, quality, optimization
- Lines: 34
- Digest: e23c46de731c9924

### Adversarial: approve

### Integration: needs-attention

1. **P2.** A valid interpreter that prints a startup message fails discovery. `tools/private_desktop.py:834-835` compares the entire stripped stdout with the marker, despite the comment specifying a whole line.

   Path: A configured Windows Python installation loads a `sitecustomize.py` that prints a startup notice before executing the probe. The interpreter returns the correct marker and exit code, but discovery rejects it after three attempts.

   Evidence: ran `PYTHONPATH=tools python3 -B -c 'import private_desktop as p,sys; print(p._probe_windows_python([sys.executable,"-c","print(\"launcher ready\"); print(\"IMPOSSIBLE_WIN_PY_OK\")"]))'` with sleep mocked. The result was `False`. Compare individual complete lines and require an unambiguous answer matching the exit code.

### Source-defect: approve

### Consistency: approve

### Quality: needs-attention

2. **P3.** The probe regression at `tests/test_windows_capture.py:485-514` misses valid marker lines accompanied by other stdout. Reproduce by adding a successful response containing `b"launcher ready\r\nIMPOSSIBLE_WIN_PY_OK\r\n"`. The current test passes while that response fails discovery.

### Optimization: needs-attention

3. **P3.** Duplicate launcher candidates double the retry budget. `tools/private_desktop.py:863-870` can append `/mnt/c/Windows/py.exe -3` twice, once through PATH and once through the fallback. Uncached failures now exhaust both retry loops.

   Path: WSL includes the Windows system directory on PATH and the launcher repeatedly fails to start.

   Evidence: ran a Python mock of `shutil.which` returning the fallback path, `Path.is_file` returning true and `subprocess.run` raising `OSError`. Observed six launches and backoffs of `[1, 2, 1, 2]` seconds. Three consecutive timeouts per occurrence could consume 96 seconds for the same launcher. Deduplicate candidates within each discovery call.

LENS adversarial: clean
LENS integration: findings
LENS source-defect: clean
LENS consistency: clean
LENS quality: findings
LENS optimization: findings
HIGHEST: P2
OVERALL: needs-attention

## Round 6: astra (`gpt-6.3-astra` via `codex`)

- Writer: claude
- Writer model: claude-opus-5-6
- Run: 2026-12-22T03:34:10Z
- Candidate: 29c9663a0a97155680428821766e0f3af5b5312d
- Effort: medium
- Lenses: adversarial, integration, source-defect, consistency, quality, optimization
- Lines: 29
- Digest: 249c7035c020774c

### Adversarial: approve

### Integration: needs-attention

1. **P2.** A valid interpreter is rejected when a launcher prints a completion message. `tools/private_desktop.py:835` examines only the final stdout line, discarding a genuine interpreter answer followed by diagnostics.

   **Path:** A configured `WINDOWS_PYTHON` launcher prints a completion notice after Python exits successfully, or a Python startup extension registers an `atexit` handler that writes to stdout.

   **Evidence:** ran `python3 -B -c 'from tools import private_desktop as p; from unittest.mock import patch; import subprocess as s; r=s.CompletedProcess([],0,b"IMPOSSIBLE_WIN_PY_OK\r\nlauncher finished\r\n"); run=patch.object(s,"run",return_value=r).start(); print(p._probe_windows_python(["py.exe"]),run.call_count,p._VERIFIED_WIN_PY)'`. Observed `False 3 {}`. All three attempts reject the valid answer, and configured discovery raises `FileNotFoundError`.

### Source-defect: approve

### Consistency: approve

### Quality: needs-attention

2. **P3.** The regression covers preceding diagnostics only. `tests/test_windows_capture.py:506-509` verifies a notice before the marker. Reverse those two output lines and the assertion fails, exposing finding 1. Both targeted regression tests currently pass.

### Optimization: approve

LENS adversarial: clean
LENS integration: findings
LENS source-defect: clean
LENS consistency: clean
LENS quality: findings
LENS optimization: clean

HIGHEST: P2
OVERALL: needs-attention

## Round 7: astra (`gpt-6.3-astra` via `codex`)

- Writer: claude
- Writer model: claude-opus-5-6
- Run: 2026-12-22T03:43:00Z
- Candidate: 8285ac426bea2e58982478a1b28891766e159726
- Effort: medium
- Lenses: adversarial, integration, source-defect, consistency, quality, optimization
- Lines: 31
- Digest: 7e70435cb8170c31

## Adversarial: needs-attention

1. **P2.** Timed-out probes can leave descendants running across retries. `tools/private_desktop.py:821-831` uses `subprocess.run(timeout=15)`, which kills only the immediate process. The retry loop can start another launcher while its predecessor's interpreter remains alive, contrary to the governing process-tree cleanup rule.

   Path: A configured `WINDOWS_PYTHON` launcher starts an interpreter that stalls during startup.

   Evidence: Traced `tools/private_desktop.py:851-854` through `821-831`. Inspected `subprocess.run` with `python3 -B -c 'import subprocess, inspect; print(inspect.getsource(subprocess.run))'`. Its timeout handler calls `process.kill()` without terminating descendants. Reproduce with a launcher that spawns a sleeping child and waits for it, then inspect surviving children after the first timeout.

## Integration: approve

## Source-defect: approve

## Consistency: approve

## Quality: needs-attention

2. **P3.** The regression does not enforce matching exit codes and interpreter answers. `tests/test_windows_capture.py:485-531` supplies matching codes for every unambiguous marker. A broken implementation accepting `OK` with exit code 1 or `BAD` with exit code 0 passes.

   Evidence: Ran an in-memory mutation using `python3 -B` that derived the expected exit code entirely from the marker and ignored the actual return code. `test_a_failed_start_does_not_condemn_the_interpreter` still reported `Ran 1 test ... OK`. Add mismatched responses followed by a valid answer and verify retry and cache behavior.

## Optimization: approve

LENS adversarial: findings
LENS integration: clean
LENS source-defect: clean
LENS consistency: clean
LENS quality: findings
LENS optimization: clean

HIGHEST: P2
OVERALL: needs-attention

## Round 8: astra (`gpt-6.3-astra` via `codex`)

- Writer: claude
- Writer model: claude-opus-5-6
- Run: 2026-12-22T03:49:23Z
- Candidate: 4db3208470ce2a4fa74971b23aaf390c918b2cdd
- Effort: medium
- Lenses: adversarial, integration, source-defect, consistency, quality, optimization
- Lines: 34
- Digest: 3e31f8f2d1e343c9

## Adversarial: needs-attention

1. **P2.** Thread exhaustion bypasses the retry loop. `tools/private_desktop.py:834` catches `OSError` and `TimeoutExpired`, but the new probe runner starts two reader threads at `tools/private_desktop.py:1094-1095`. Failure to start either raises `RuntimeError` and aborts discovery immediately.

   Path: A loaded WSL machine transiently reaches its thread or process limit while starting the probe.

   Evidence: ran `PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=tools python3` with `threading.Thread.start` mocked to raise `RuntimeError("can't start new thread")`, then called `find_windows_python` with a configured executable. Observed `RuntimeError can't start new thread 1`. Only one attempt occurred.

## Integration: needs-attention

2. **P2.** The WSL probe cannot guarantee termination of Windows descendants. `tools/private_desktop.py:811` selects the Linux process-group supervisor when probing Windows executables from WSL. Its cleanup at `tools/private_desktop.py:976` and `tools/private_desktop.py:1120` targets Linux process groups. The Windows Job Object used on native Windows is absent from this path.

   Path: WSL discovers `py.exe -3`, which starts a Windows Python interpreter that stalls during startup. A timeout can leave the Windows descendant running while another probe starts.

   Evidence: traced `tools/private_desktop.py:871` through lines 831, 811, 1003 and 976. The supervisor establishes Linux process ownership without establishing Windows descendant ownership. The regression uses a POSIX shell and `sleep`, so it cannot establish Windows cleanup.

## Source-defect: approve

## Consistency: approve

## Quality: needs-attention

3. **P3.** The timeout regression does not verify that every retry actually launches. `tests/test_windows_capture.py:546-557` accepts any nonempty PID list. A runner that starts one launcher and fails before launching either subsequent attempt still passes. Reproduce by making the second and third `_run_probe` calls raise `OSError` before spawning. Assert that three launcher PIDs were recorded before checking their termination.

## Optimization: approve

LENS adversarial: findings
LENS integration: findings
LENS source-defect: clean
LENS consistency: clean
LENS quality: findings
LENS optimization: clean
HIGHEST: P2
OVERALL: needs-attention

## Round 9: astra (`gpt-6.3-astra` via `codex`)

- Writer: claude
- Writer model: claude-opus-5-6
- Run: 2026-12-22T03:52:11Z
- Candidate: b05a2f5174933a28d4119eafc6385dab4c8e33fc
- Effort: medium
- Lenses: adversarial, integration, source-defect, consistency, quality, optimization
- Lines: 29
- Digest: 1f12a450869b8d9d

## Adversarial: needs-attention

1. **P2.** A timed-out WSL probe can still leave Windows descendants running. `tools/private_desktop.py:811-812` selects the Linux process-group supervisor for Windows executables launched from WSL. Returning immediately on timeout prevents another attempt against that candidate but leaves the original Windows process tree outside the supervisor's control.
   - Path: WSL launches `py.exe -3` and its Windows interpreter stalls during startup.
   - Evidence: traced `tools/private_desktop.py:832-834,973-979,1114-1124`. Both termination paths target Linux process groups. Reproduce with a Windows launcher that starts a long-running Windows child and exceeds the probe deadline. Check the Windows child after discovery returns.

## Integration: approve

## Source-defect: approve

## Consistency: approve

## Quality: needs-attention

2. **P3.** The timeout regression claims broader coverage than it provides. `tests/test_windows_capture.py:539-551` uses a POSIX shell and `sleep` exclusively. It cannot detect finding 1 because both processes belong to the Linux process group. Reproduce by running the test under WSL with Windows descendant containment absent. The test still passes.

## Optimization: needs-attention

3. **P3.** The timeout regression turns subprocess waiting into busy polling. `tests/test_windows_capture.py:546-547` mocks the shared `time.sleep` function, including the sleep used by Python's subprocess timeout implementation. The timeout path no longer retries, so this mock is unnecessary.
   - Evidence: ran `PYTHONDONTWRITEBYTECODE=1 python3 -B` with the same sleep patch, a 350 ms probe deadline and a shell running `sleep 2`. The mock recorded 8,324 calls during one timed-out probe.

LENS adversarial: findings
LENS integration: clean
LENS source-defect: clean
LENS consistency: clean
LENS quality: findings
LENS optimization: findings
HIGHEST: P2
OVERALL: needs-attention

## Writer note: Windows descendants of a stopped probe

The finding that a timed-out probe from WSL leaves its Windows processes running was tried on Windows: `py.exe` and its interpreter are both gone as soon as the process group with their relay is killed. `test_a_probe_that_takes_too_long_leaves_nothing_running_in_windows` holds it, and first sees both alive with the same check. The needless mock of `time.sleep` is gone.

## Round 10: astra (`gpt-6.3-astra` via `codex`)

- Writer: claude
- Writer model: claude-opus-5-6
- Run: 2026-12-22T03:58:05Z
- Candidate: e83e32e3f2a7d13101406010120aee731248cc4c
- Effort: medium
- Lenses: adversarial, integration, source-defect, consistency, quality, optimization
- Lines: 38
- Digest: 36a02941b6f43f95

## Adversarial: approve

## Integration: approve

## Source-defect: approve

## Consistency: approve

## Quality: needs-attention

1. **P2.** The Windows timeout regression mistakes a failed liveness check for a dead process. `tests/test_windows_capture.py:579-582` relies on `_win_pid_alive`, which treats exit code 1 as proof of termination without verifying that the checking interpreter ran. The candidate itself identifies exit code 1 as a transient WSL launch failure.

   Path: A loaded WSL machine fails to launch the checking interpreter during successive post-timeout checks.

   Evidence: ran `PYTHONPATH=tools:tests python3 -B` with `subprocess.run` mocked to return `CompletedProcess([], 1, '', 'UtilAcceptVsock: accept4 failed')`. `_win_pid_alive(['py.exe'], 123)` returned `False`. Require an explicit liveness answer before accepting termination.

2. **P2.** The native regression assumes the interpreter's parent belongs to the probe. `tests/test_windows_capture.py:554-558,576-582` records `os.getppid()` and requires that process to die, even when discovery returns `python.exe` directly.

   Path: A WSL installation with `python.exe` on PATH ahead of `py.exe`, or a directly configured Windows interpreter.

   Evidence: traced `tools/private_desktop.py:858-870,877-879`. Direct interpreter discovery creates no Python launcher whose lifetime the test owns. Reproduce with `WINDOWS_PYTHON` pointing directly to `python.exe`. The test can inspect an unrelated Windows parent and cannot establish descendant containment. Have the interpreter spawn a known child and record its PID.

## Optimization: needs-attention

3. **P3.** The retry regression still busy-polls real subprocesses. `tests/test_windows_capture.py:496,521-522` patches the shared `time.sleep` throughout the test, including the real subprocess timeout implementation.

   Evidence: ran the same code-page probe under `mock.patch.object(private_desktop.time, 'sleep')`. It returned `False` after **53,640 mocked sleep calls**. Restrict the mock to simulated probes or isolate the retry delay.

The read-only sandbox prevented the temporary-directory timeout test from running. Windows process termination was assessed by tracing the candidate.

LENS adversarial: clean
LENS integration: clean
LENS source-defect: clean
LENS consistency: clean
LENS quality: findings
LENS optimization: findings
HIGHEST: P2
OVERALL: needs-attention

## Writer note: correction to the note on Windows descendants

The note above says too much. What was tried and holds is `py.exe` with the interpreter that it starts: both end with the killed group, and `test_a_probe_that_takes_too_long_ends_launcher_and_interpreter_in_windows` checks that. A process that the interpreter itself starts was tried after round 10 and does live on. The probe starts none, but a launcher of another make that holds its interpreter in no job could leave it running. That was so before this change, is written at `_run_probe`, and is limited to one process for each try, since a stalled probe is not started again.

## Round 11: none

- Writer: claude
- Writer model: claude-opus-5-6
- Run: 2026-12-22T04:03:27Z
- Candidate: e83e32e3f2a7d13101406010120aee731248cc4c
- Effort: medium
- Lenses: adversarial, integration, source-defect, consistency, quality, optimization
- Skipped: astra (exited 1)
- Lines: 1
- Digest: 0555d87060386853

No reviewer returned a review. This round is not an approval.

## Round 12: none

- Writer: claude
- Writer model: claude-opus-5-6
- Run: 2026-12-22T04:05:20Z
- Candidate: 128a963df4d9325d648c29e59a7e3087c1f4231e
- Effort: medium
- Lenses: adversarial, integration, source-defect, consistency, quality, optimization
- Skipped: astra (exited 1)
- Lines: 1
- Digest: 0555d87060386853

No reviewer returned a review. This round is not an approval.

## Round 13: astra (`gpt-6.3-astra` via `codex`)

- Writer: claude
- Writer model: claude-opus-5-6
- Run: 2026-12-22T04:09:20Z
- Candidate: 128a963df4d9325d648c29e59a7e3087c1f4231e
- Effort: medium
- Lenses: adversarial, integration, source-defect, consistency, quality, optimization
- Lines: 30
- Digest: 837c666266c74ca0

## adversarial: needs-attention

1. **P3.** A stale process-group descriptor corrupts the probe status. `tools/private_desktop.py:815,1049,1069-1073,1146` routes discovery through a supervisor that trusts `IMPOSSIBLE_TREE_PGID_FD`. If that descriptor has closed and the status pipe reuses its number, the supervisor mixes a PID with its JSON response. Reproduced with `python3 -B` by allocating and closing an `os.pipe()`, setting the environment variable to its former write descriptor and calling `_run_probe(["/bin/true"])`. The result was `JSONDecodeError: Extra data`, which escapes the retry loop. I could not establish a current caller that produces this stale descriptor.

## integration: approve

## source-defect: approve

## consistency: approve

## quality: needs-attention

2. **P2.** The Windows timeout regression can pass when termination is broken. `tests/test_windows_capture.py:562,580-586` gives the interpreter a 60-second natural lifetime and accepts its eventual disappearance without enforcing a cleanup deadline.

   **Path:** A loaded WSL machine takes several seconds per Windows Python launch, the condition this change explicitly addresses.

   **Evidence:** Traced `tests/test_windows_capture.py:63-73,562,572,581-586`. Each liveness check launches another interpreter and can retry four times. With three seconds per successful check, twenty polling iterations exceed the fixture's lifetime. Disable termination while preserving the timeout exception and delay each liveness check by three seconds. The sleeping interpreter exits naturally and the final assertion passes.

3. **P3.** The launcher regression can check the interpreter twice. `tests/test_windows_capture.py:560` uses a case-sensitive `endswith("py.exe")` to decide whether to record the parent. Configure `WINDOWS_PYTHON` with a valid Windows launcher path ending in `PY.EXE`. Both recorded PIDs then identify the interpreter, leaving launcher termination untested.

## optimization: approve

LENS adversarial: findings
LENS integration: clean
LENS source-defect: clean
LENS consistency: clean
LENS quality: findings
LENS optimization: clean
HIGHEST: P2
OVERALL: needs-attention

## Writer note: round 13

The test's process now sleeps for an hour and is ended by the test if it lives on, and the launcher's name is compared without case. The stale `IMPOSSIBLE_TREE_PGID_FD` descriptor (P3) is as it was before this change, in the shared supervisor, and no caller makes one: left as it is.

## Round 14: astra (`gpt-6.3-astra` via `codex`)

- Writer: claude
- Writer model: claude-opus-5-6
- Run: 2026-12-22T04:24:45Z
- Candidate: fe6f69a2593fa6d9f233df92bdbaad72cb50f891
- Effort: medium
- Lenses: adversarial, integration, source-defect, consistency, quality, optimization
- Lines: 30
- Digest: d4eafa6c29468c5a

## adversarial: needs-attention

1. **P3.** A stale process-group descriptor corrupts probe status. `tools/private_desktop.py:815,1049,1069-1073,1146` allows the supervisor’s status pipe to reuse a closed `IMPOSSIBLE_TREE_PGID_FD`. The resulting PID and JSON mixture escapes the retry handler. Reproduced with `python3 -B` by closing an `os.pipe()`, setting the variable to its former write descriptor and calling `_probe_windows_python(['/bin/true'])`. Observed `JSONDecodeError: Extra data`. No current caller was established that produces this stale descriptor.

## integration: approve

## source-defect: approve

## consistency: approve

## quality: needs-attention

2. **P2.** The Windows timeout regression can leave its hour-long fixture running. `tests/test_windows_capture.py:562,580-592` performs cleanup only after successful liveness polling and targets only the interpreter PID.

   **Path:** A termination regression leaves the launcher or interpreter alive, and a subsequent Windows liveness probe fails under load.

   **Evidence:** Traced `tests/test_windows_capture.py:63-73,583-591`. Make `_win_pid_alive` raise during post-timeout polling. The exception bypasses cleanup entirely. If only the launcher survives, cleanup instead targets the already-dead interpreter. Both violate the governing test-process cleanup rule.

3. **P3.** The launcher regression can exercise only direct Python. `tests/test_windows_capture.py:556-560` uses the preferred discovered interpreter. With both `python.exe` and `py.exe` available, discovery selects `python.exe` and records its PID twice. Disable launcher-specific termination and run the test under that configuration. It can pass without exercising `py.exe`.

## optimization: approve

LENS adversarial: findings
LENS integration: clean
LENS source-defect: clean
LENS consistency: clean
LENS quality: findings
LENS optimization: clean
HIGHEST: P2
OVERALL: needs-attention

## Round 15: none

- Writer: claude
- Writer model: claude-opus-5-6
- Run: 2026-12-22T04:32:34Z
- Candidate: 5894876bdab06cab7064e4841b5a85b832606b33
- Effort: medium
- Lenses: adversarial, integration, source-defect, consistency, quality, optimization
- Skipped: astra (exited 1)
- Lines: 1
- Digest: 0555d87060386853

No reviewer returned a review. This round is not an approval.

## Round 16: astra (`gpt-6.3-astra` via `codex`)

- Writer: claude
- Writer model: claude-opus-5-6
- Run: 2026-12-22T04:35:10Z
- Candidate: 5894876bdab06cab7064e4841b5a85b832606b33
- Effort: medium
- Lenses: adversarial, integration, source-defect, consistency, quality, optimization
- Lines: 36
- Digest: 063c032ebaa9af40

## adversarial: needs-attention

1. **P2.** Timeout-test cleanup can terminate an unrelated Windows process. `tests/test_windows_capture.py:567,601-603` assumes any executable ending in `py.exe` owns the interpreter's parent.

   Path: A configured Python 3.10+ interpreter named `pypy.exe` matches that suffix. Its parent can belong to the WSL launch infrastructure.

   Evidence: Traced `tools/private_desktop.py:860-866` and `tests/test_windows_capture.py:567-570,601-603,76-83`. Configure `WINDOWS_PYTHON` to point to `pypy.exe` without the fallback launcher installed, then induce a liveness assertion failure. Cleanup calls `TerminateProcess` on the recorded parent without verifying ownership.

## integration: approve

## source-defect: approve

## consistency: needs-attention

2. **P2.** Cleanup stops after the first failed termination attempt. `tests/test_windows_capture.py:601-603` lets `_win_kill_pid` exceptions escape before processing the remaining PID.

   Path: A surviving launcher and interpreter require cleanup while Windows Python starts intermittently under load, the condition this candidate addresses.

   Evidence: Traced `tests/test_windows_capture.py:85-93,601-603`. Make the first cleanup invocation return exit code 1. Its `AssertionError` prevents the second invocation, violating the repository's process-tree cleanup rule.

## quality: needs-attention

3. **P3.** The launcher regression misses PATH-only launchers when direct Python is preferred. `tests/test_windows_capture.py:556-561` checks the fixed fallback path but never independently discovers `py.exe` on PATH. Install both executables on PATH with no `/mnt/c/Windows/py.exe`. Discovery selects direct Python, and the test can pass with launcher termination broken.

## optimization: approve

Verification was limited to read-only inspection and four targeted tests. The retry and owner-order tests passed. Windows interpreter discovery and unavailable writable temporary storage prevented the two timeout tests from completing.

LENS adversarial: findings
LENS integration: clean
LENS source-defect: clean
LENS consistency: findings
LENS quality: findings
LENS optimization: clean
HIGHEST: P2
OVERALL: needs-attention

## Writer note: round 15, and the end of the review

All three findings are about the cleanup and the choice of launcher in one native test, and are repaired: only a program named `py.exe` counts as a launcher, it is looked for on PATH first, and each process is ended on its own with four tries. Since round 11 the only finding in `tools/private_desktop.py` is the P3 about a stale descriptor, answered under round 13, so no further round was asked for.
