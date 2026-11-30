## Round 1: none

- Writer: claude
- Run: 2026-11-30T05:06:39Z
- Candidate: 8a86733d2b86e21628beeb72c27070ea8d8b7b0a
- Effort: medium
- Lenses: adversarial, integration, source-defect, consistency, quality, optimization
- Skipped: astra (incomplete: no final round verdict line)
- Lines: 24
- Digest: fab9a8dc9743db19

The read retry preserves the accumulated bytes and reuses the same synchronous handle. I found one deadline discrepancy on the non-replacing write path and several gaps in what the Windows tests prove.

| Severity | Finding | Path | Evidence |
|---|---|---|---|
| P2 | `src/file.c:125` starts the write deadline late. | A publisher using `replace=false` gets a sharing refusal during the rename, then queries the destination on a slow or remote volume. | **traced** `MoveFileExW` fails at line 120. `GetFileAttributesW` runs at line 125 before `passing` records the first refusal at line 34. If the lookup takes two seconds and finds no destination, the code can still sleep and issue another rename. Capture the refusal time before the lookup while preserving the immediate `IM_EXISTS` branch. |
| P2 | `tests/test_seed.py:124` uses elapsed time as proof that the operation encountered a refusal. | On a busy Windows host, the fixture thread can be descheduled before its first open, the write can spend the hold flushing its temporary file, or the reader can reach the locked range after the Python timer releases it. | **traced** The release thread starts at `tests/fixtures/held_file.c:54`, and the range timer starts before launching the reader at `tests/test_seed.py:160`. A successful first attempt can satisfy the 450 or 500 ms lower bound. The opposite timing error is possible too: an ordinary slow launch can shorten the measured range wait below 500 ms. Also, the 500 ms sharing test can pass the old loop on the writer’s reported host: 50 tries lasted 753 to 807 ms there. |
| P2 | `tests/test_seed.py:146` cannot distinguish neighboring read chunks. | A regression after a range refusal substitutes the previous 4 KiB chunk for the refused chunk while preserving the total length. An archive with distinct records would be corrupted. | **ran** a `python3 -B` probe using `HeldFiles.fnv` and the exact fixture bytes. Replacing the chunk containing offset 600,000 with its predecessor yielded `True` for both byte equality and digest equality. Give each chunk distinct deterministic content. |
| P2 | `tests/test_seed.py:134` does not detect a retry after the final sleep crosses the deadline. | A Windows reader or publisher wakes just after two seconds and the target becomes available before its next attempt. | **traced** Changing `src/file.c:37` to `return true` permits that late attempt. In the test the target stays held for three seconds, so the extra attempt fails, the next deadline check stops the loop, and all assertions at lines 135 to 139 still pass. The range test likewise keeps its long lock until the reader returns. A controlled clock and attempt count would distinguish the two implementations. |
| P3 | `tests/fixtures/held_file.c:64` cannot establish whether release preceded return. | Windows schedules either fixture thread between closing the held handle, returning from the SDK call, and sampling `released`. | **traced** Lines 16 and 17 close the handle and then set the flag. Lines 62 to 64 sample the flag after the call. Either gap can reverse the reported ordering. `volatile` cannot make those events coincide. For the long-hold assertion, retaining the handle until the call returns would establish the ordering directly. |
| P3 | `include/impossible/file.h:13` and `docs/guide/text-and-files.md:51` overpromise “at once.” | A caller publishes a large payload to an already-taken name, or fills the disk while staging that payload. | **traced** `src/file.c:104` creates the temporary file and lines 111 to 117 write, flush, and close it before the destination collision is checked. Staging can take time or return `IM_FAILED`. The guarantee the code provides is that a detected collision returns `IM_EXISTS` without a retry sleep. |

For `im_read`, the open loop passes its existing deadline into `take_all` at `src/file.c:84`. A range refusal retries before the append at line 59, with the handle and accumulated prefix intact. `im_read_input` has its own deadline and retains the broken-pipe EOF behavior. This agrees with Windows’ synchronous read and byte-range locking semantics. [Microsoft ReadFile documentation](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-readfile)

**Verification.** HEAD and its parent matched the requested commits. `python3 -B tools/check_imports.py --tier 0 build/linux/held-file.exe` exited 0 for the available binary. WSL blocked Windows Python startup with `UtilBindVsockAnyPort: socket failed 1`, and the site checker could not acquire its reference lock on the read-only filesystem. I could not independently reproduce the writer’s four native test results, mutation results, or full site check.

LENS adversarial: findings  
LENS integration: findings  
LENS source-defect: findings  
LENS consistency: clean  
LENS quality: findings  
LENS optimization: clean  
HIGHEST: P2

**Verdict: changes requested.**

## Writer note: the first reply

- The reply above was recorded as no review: the prompt did not ask for its final `OVERALL:` line. Its findings were verified against the code and acted on in the next commit, and the round is run again on that commit.
- P2 write deadline: fixed, the wait starts at the refusal (`refused`) before the destination lookup.
- P2 elapsed time as proof: fixed, the fixture's thread releases the hold a set time after the call began (an event set at the call's start), so `IM_OK` in at least that long means every try until the release was refused; the short hold is 1 s, past the old count's 750 to 830 ms on this host; the range lock is released 1.5 s after the reader starts and the read must take at least 1 s (a slow start fails the test, never passes it).
- P2 neighbouring chunks: fixed, every 4 bytes of the 1 MiB file are distinct.
- P2 a retry after the deadline: answered. With no clock seam in the SDK, a black-box test cannot place a release between the last sleep's wake and a late try; the upper bound of 2.5 s and the code's check after the sleep are what holds it. A controlled clock would be a test hook the SDK does not have.
- P3 the `released` ordering: fixed, the flag is set before the handle is closed, so a 0 read after the call proves it returned while held.
- P3 "at once": fixed, "without waiting" in the comment and the guide.
- Windows' Python, HeldFiles: Ran 4 tests in 17.262s, OK. Control (50 tries, rebuilt): all five cases failed, the short hold `(4, 0)` and the timing ones at 775 to 827 ms.
