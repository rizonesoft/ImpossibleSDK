# Guard of the real pointer

## Round 1: astra (`gpt-6.3-astra` via `codex`)

- Writer: claude
- Writer model: claude-opus-5-6
- Run: 2026-12-22T20:42:15Z
- Candidate: d81df8b9d04694ea0020345e0243b9b48d591abc
- Effort: medium
- Lenses: adversarial, integration, source-defect, consistency, quality, optimization
- Lines: 81
- Digest: 87447728a1d0e4c4

## adversarial: needs-attention

1. **P1.** The guard detects pointer movement too late to prevent it. `tools/private_desktop.py:486-496` installs an asynchronous, out-of-context event hook. Windows can already have moved the pointer before the launcher terminates the job. Even successful restoration leaves an interval during which the operator can click the wrong target.

   Path: A test window enters the native move loop through its window procedure or system menu while the operator is working.

   Evidence: traced `tools/private_desktop.py:477-496`. [Microsoft's SetWinEventHook documentation](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-setwineventhook) confirms asynchronous delivery. Reproduce on a hosted Windows runner by recording cursor positions continuously throughout the existing `move` fixture.

2. **P1.** Restoration can overwrite genuine operator movement. `tools/private_desktop.py:470-489` samples every 20 milliseconds and restores a historical position without checking whether the operator has subsequently moved the pointer. Concurrent guards independently maintain and replay their own histories.

   Path: The operator moves the mouse while one or more test windows enter the move loop.

   Evidence: traced `tools/private_desktop.py:456-458,470-489`. Reproduce with two concurrent launchers and continuous mouse movement during event delivery.

3. **P1.** Ordinary command spellings bypass the static refusal. `tools/pointer_rules.py:21-22` misses decimal `WM_SYSCOMMAND` (`274`), decimal move values `61460` through `61471`, and C integer suffixes.

   Path: An SDK consumer writes a Windows test using decimal constants or unsigned C literals.

   Evidence: ran `git show d81df8b9:tools/pointer_rules.py | python3 -B -c 'import sys;exec(sys.stdin.read().split("if __name__")[0]);print([faults(s) for s in ["PostMessageW(h,274,61456,0)","PostMessageW(h,0x112,61460,0)","PostMessageW(h,0x112,0xF010u,0)"]])'`. All three returned `[]`.

4. **P2.** A queued violation can escape the exit-code check. `tools/private_desktop.py:833-854` reads `guard.refused` before stopping or synchronizing with the listener. The listener can subsequently process the event or exit with it still queued.

   Path: A child starts a move loop immediately before another thread ends its process, or a descendant starts one as the root exits.

   Evidence: traced `tools/private_desktop.py:503-507,827-854,867-870`. Reproduce with a fixture that reports the event and immediately exits successfully under repeated concurrent launches.

## integration: needs-attention

5. **P2.** The scanner rejects unrelated numeric constants throughout a test file. `tools/pointer_rules.py:30-33` treats any system-command reference anywhere in the file as evidence that every matching number is a move command.

   Path: An application test combines ordinary window minimization with an unrelated bitmask.

   Evidence: ran the candidate's `faults("PostMessageW(h,0x112,0xf020,0)\nmask = x & 0xf000")`. It returned `[2]`. `tools/build.py:150-153` and `tools/prove.py:338-341` consequently refuse the entire run.

6. **P2.** A hosted annotation exempts an adjacent unmarked command. `tools/pointer_rules.py:33` accepts a marker anywhere on the preceding line, including a trailing comment belonging to an entirely different statement.

   Path: A developer adds a local move test immediately below an annotated hosted command.

   Evidence: ran the candidate's `faults("post(0x112,0xf010) # real pointer: hosted\npost(0x112,0xf010)")`. It returned `[]`. The second command has no annotation of its own.

## source-defect: needs-attention

7. **P1.** The restoration call violates the Windows input-desktop requirement. `tools/private_desktop.py:489-496` switches the listener to the private desktop, then invokes `SetCursorPos` from that same listener. Its return value is discarded.

   Path: Every ordinary private-desktop move event while the operator's desktop remains active.

   Evidence: traced `tools/private_desktop.py:477-496`. [Microsoft's SetCursorPos documentation](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-setcursorpos) requires the calling thread's current desktop to be the input desktop. Reproduce on Windows by observing the callback's `SetCursorPos` return value and last error. The restoration guarantee in `docs/guide/testing.md:45` is unsupported.

## consistency: needs-attention

8. **P3.** Three existing executable scripts lose their executable permissions. `tools/build.py:1`, `tools/private_desktop.py:1` and `tools/prove.py:1` retain their shebangs but change from mode `100755` to `100644`. Reproduce with `git diff --summary 42c1a546..d81df8b9`. Direct WSL invocation now fails with permission denied.

## quality: needs-attention

9. **P1.** The real-pointer regression accepts a temporary pointer displacement. `tests/test_private_desktop.py:324-331` reads only the final coordinates after the launcher returns. A test that visibly moves the pointer for the duration of the callback and restores it afterwards passes.

   Path: The existing hosted regression exercises the exact native move operation that the safety requirement prohibits.

   Evidence: traced `tests/test_private_desktop.py:297-311,324-331`. Reproduce by inserting a delay before successful restoration in an isolated Windows mutation run. The final-coordinate assertion cannot detect the intervening displacement.

10. **P2.** The build and proof refusal test checks source text instead of execution. `tests/test_private_desktop.py:236-245` calls the scanner independently and then searches both tools for `pointer_rules.check(`.

    Path: Either launcher stops enforcing the scanner's result during subsequent maintenance.

    Evidence: traced `tests/test_private_desktop.py:244-245`. Reproduce by retaining the scanner call but removing its `SystemExit` branch in either tool. The test still passes while prohibited tests execute.

## optimization: advisory

No measured performance target was supplied or established by the candidate. No optimization finding.

Windows runtime behaviour was reviewed statically. The scanner reproductions ran against the pinned candidate. No files were modified.

LENS adversarial: findings  
LENS integration: findings  
LENS source-defect: findings  
LENS consistency: findings  
LENS quality: findings  
LENS optimization: clean

HIGHEST: P1  
OVERALL: needs-attention


### Disposition of round 1

- 1 and 9: true, and a limit that stays. The first jump comes from Windows inside the program, and nothing outside it can forbid that: only a hook library loaded into every program under test could, and it would change the programs that the limits of memory and time measure. The refusal before the run is `tools/pointer_rules.py`; the run is ended and the pointer put back when that is passed by. `tools/private_desktop.py` and `docs/guide/testing.md` now say so, and the hosted test proves the end of the run and the place of the pointer, not that it never moved.
- 2: taken. The pointer goes back only while it is on the window that took it; anywhere else the person has moved it since. `test_the_pointer_goes_back_only_from_the_window_that_took_it`.
- 3: taken. Every number of a line is read by its value, with any suffix and in either base, and 274 counts as `WM_SYSCOMMAND`.
- 4: taken. The guard is stopped, with one last look for events, before its answer is read. The test ends a program at the moment of its event; it passed with the old order too, in 6 runs of 6, so the race itself was not reproduced here.
- 5: taken. A number counts on the line of its message, or where it is passed on or named in a file that sends the message. A mask does not.
- 6: taken. A mark on the line above counts only when that line is a comment.
- 7: taken, and the most serious one: the pointer is now put back by a thread that stays on the desktop of the person. The hosted test asserts the place.
- 8: taken. The five modes are back.
- 10: taken. The test runs `build.build` and `prove.main` on a repository with such a line and sees that nothing was started.
