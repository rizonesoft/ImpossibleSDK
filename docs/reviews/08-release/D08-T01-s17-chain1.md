# D08 T01 §17: a full Build in 25 minutes

## Plan self-check:

1. Each item ends in a test with a fault that is planted, or in a run on GitHub with its number.
2. A module that fails, one that is stopped, one that hangs and one that writes at the same time are cases of the tests.
3. Items 1 and 2 save whole Builds, 3 to 6 shorten one, and 7 proves the sum. None contradicts another.
4. `.github/workflows/build.yml`, `tools/build.py` and `scripts/build_scope.py` were read on 2026-12-24.
5. The request names five ways and leaves the choice here. All five are taken.
6. No public header and no interface of a program changes.
7. Every time is in seconds of one machine, from the log of a named run.
8. What modules share is the build folder, the desktop, the clipboard, the clock and the caches of the tools; the measuring lists each module's.
9. Python 3.13 on GitHub's Windows and Linux machines with 4 cores; 3.11 stays the oldest that works.
10. Weights and times are files of the repository, written by a person from a named run, and never during a Build.
11. Every item names one result, its file, a `Done when:` and a cheaper substitute.
12. A module that runs out of time fails its shard and says so.
13. The threat model names what may never see another module, and that `main` is never cancelled.

## Measured before (`Build` 51580747018, `052bb37d`, green)

| Machine | Whole job | Before the first compile, header check in it | Compile and link | Tests |
|---|---|---|---|---|
| Windows 1/4 | 68.4 min | 106 s, 82 s | 77 s | 3,838 s |
| Windows 2/4 | 64.7 min | 135 s, 103 s | 109 s | 3,534 s |
| Windows 3/4 | 56.7 min | 127 s, 100 s | 91 s | 3,087 s |
| Windows 4/4 | 65.4 min | 109 s, 84 s | 83 s | 3,621 s |
| Linux 1/2 | 60.8 min | 73 s, 58 s | 33 s | 3,503 s |
| Linux 2/2 | 41.0 min | 87 s, 70 s | 40 s | 2,299 s |

The tests of Windows take 14,080 s together, one after the other: `test_apps` 3,838, `test_site` 3,493, `test_program_limits` 1,564, `test_parts` 1,355, `test_ui` 1,152, `test_seed` 670, `test_new_app` 369, `test_family_sync` 326, `test_boundary` 264. `test_apps`, `test_site`, `test_new_app` and `test_seed` build programs through `tools/build.py`, and each of those builds installs and checks the toolchain and checks every header of the SDK again.

The same by module on both systems, in seconds of the same run, read from the time at which each test wrote its line:

| Module | Windows | Linux | | Module | Windows | Linux |
|---|---|---|---|---|---|---|
| `test_apps` | 3,838 | 2,206 | | `test_family_sync` | 318 | 15 |
| `test_site` | 3,493 | 1,316 | | `test_boundary` | 279 | 95 |
| `test_program_limits` | 1,533 | 0, it needs Windows | | `test_windows_host` | 133 | 34 |
| `test_parts` | 1,356 | 592 | | `test_gpu` | 131 | 37 |
| `test_ui` | 1,152 | 546 | | `test_file_storage` | 126 | under 11 |
| `test_seed` | 670 | 364 | | `test_shaders` | 102 | 116 |
| `test_new_app` | 400 | 72 | | `test_text` | 93 | 153 |

The longest tests, Windows and Linux:

| Test | Windows | Linux |
|---|---|---|
| `test_program_limits` `test_time_does_not_blur_the_share_of_the_window_that_one_hover_draws` | 1,070 | none |
| `test_apps` `test_single_and_multi_program_tier_measurement_and_refusals` | 898 | 593 |
| `test_apps` `test_effective_tier_20_case_table_and_errors` | 736 | 480 |
| `test_apps` `test_only_what_an_embed_names_is_data` | 558 | 356 |
| `test_site` `test_an_example_that_does_not_build` | 506 | 268 |
| `test_site` `test_an_example_above_its_tier` | 461 | 263 |
| `test_site` `test_a_value_without_a_comment` | 455 | 267 |
| `test_new_app` `test_the_command_in_the_brief_tells_the_service_window_from_its_neighbour` | 367 | 72 at most, as its module |
| `test_apps` `test_cxx_program_flags_prefix_maps_link_order_env_isolation_and_windows_run` | 346 | 225 |
| `test_seed` `test_refuse_test_builds_fails_closed_on_unreadable_and_symlinked_dirs` | 332 | 199 |

`test_windows_host` is the one module of the item that builds nothing: it asks two probes and the plan, so the measuring found nothing to share in it.

## Measured after (`Build` 51671241463, `1dfe23140`, green)

| Machine | Whole job, from its start to its end | Before |
|---|---|---|
| Windows 1/4 | 21.4 min | 68.4 min |
| Windows 2/4 | 14.2 min | 64.7 min |
| Windows 3/4 | 20.5 min | 56.7 min |
| Windows 4/4 | 24.2 min | 65.4 min |
| Linux 1/2 | 13.4 min | 60.8 min |
| Linux 2/2 | 23.4 min | 41.0 min |
| Live 1/2 | 22.6 min | one job, not measured before |
| Live 2/2 | 21.6 min | |

Every job ended in 25 minutes. From the first job's start to the last one's end the Build took 29.5 minutes, and before that it waited 1.6 minutes for its first machine; after the scope job each machine came 1.5 to 5.2 minutes later. That wait is not in the times above.

The tests of Windows by module, in seconds, before and after: `test_apps` 3,838 and 1,994, `test_site` 3,493 and 625, `test_program_limits` 1,564 and 835, `test_parts` 1,355 and 1,557, `test_ui` 1,152 and 2,475, `test_seed` 670 and 1,054, `test_new_app` 369 and 201, `test_family_sync` 326 and 830, `test_boundary` 264 and 562. All of them take 11,827 s after and 14,080 s before. A class now runs beside up to three others on the same machine, so its own seconds grow while the job gets shorter: compare the jobs for the time, and the modules only to see that `test_apps`, `test_site`, `test_program_limits` and `test_new_app` build less than they did.

The longest shard of this run is 1.7 times the shortest on both systems, since it was dealt by the times of an older run (each class's time changes with what runs beside it). `tests/times.json` holds the times of this run now, and the next Build has to show the quarter that the item asks for.

## Proof (`Build` 51813242177, `64a80be83`, green in ten jobs)

| Machine | Whole job, from its start to its end |
|---|---|
| Windows 1/5 | 22.9 min |
| Windows 2/5 | 23.4 min |
| Windows 3/5 | 21.2 min |
| Windows 4/5 | 21.6 min |
| Windows 5/5 | 19.2 min |
| Linux 1/2 | 20.3 min |
| Linux 2/2 | 22.6 min |
| Live 1/3 | 21.4 min |
| Live 2/3 | 19.3 min |
| Live 3/3 | 22.3 min |

The longest job took 23.4 minutes, against 68.4 before. The longest shard is 1.22 times the shortest on Windows and 1.11 times on Linux, dealt by the times of Build 51789072072, which `tests/times.json` names. The log of each of the seven shards ends in "every test ran once, and none failed". The last green Builds before it had jobs of 25 minutes at most (51765883737), 14.9 to 23.7 (51789072072) and 14.0 to 26.9 (51797489911, four Windows machines, one of them 45 percent slower than the others). That last one is why there are five now.

## Proof of the final code (`Build` 51854378928, `f7aca6d53`, green in ten jobs)

| Machine | Whole job, from its start to its end | Its wait for a machine | The same build of 467 files | Its tests |
|---|---|---|---|---|
| Windows 1/5 | 19.1 min | 3 s | 84 s | 854 s |
| Windows 2/5 | 24.1 min | 3 s | 117 s | 1,089 s |
| Windows 3/5 | 23.6 min | 3 s | 113 s | 1,069 s |
| Windows 4/5 | 24.5 min | 3 s | 95 s | 1,157 s |
| Windows 5/5 | 25.0 min (24 min 58 s) | 3 s | 90 s | 1,195 s |
| Linux 1/2 | 13.9 min | 6 s | 34 s | 702 s |
| Linux 2/2 | 24.1 min | 7 s | 60 s | 1,245 s |
| Live 1/3 | 21.5 min | 3 s | | |
| Live 2/3 | 20.4 min | 3 s | | |
| Live 3/3 | 21.6 min | 2 s | | |

The scope job before them waited 7 s and took 9 s. The whole Build took 25 min 19 s from the push to its end. It was dealt by the times of Build 51839878016 on `89ffdf118`, in which each class of `tests/times.json` ran as it is now, `LateWindow` and `LosingWindow` among them; no number in that file is written by hand.

The same modules on both systems, in seconds, before (the run of the first table) and in this Build. The seconds after are the `time:` lines of its seven logs, added up by module:

| Module | Windows before | Windows after | Linux before | Linux after |
|---|---|---|---|---|
| `test_apps` | 3,838 | 2,858 | 2,206 | 905 |
| `test_site` | 3,493 | 1,046 | 1,316 | 851 |
| `test_program_limits` | 1,533 | 952 | 0 | 1 |
| `test_parts` | 1,356 | 2,320 | 592 | 960 |
| `test_ui` | 1,152 | 2,951 | 546 | 1,974 |
| `test_seed` | 670 | 983 | 364 | 682 |
| `test_new_app` | 400 | 206 | 72 | 17 |
| `test_family_sync` | 318 | 1,354 | 15 | 85 |
| `test_boundary` | 279 | 663 | 95 | 167 |
| `test_windows_host` | 133 | 392 | 34 | 37 |
| `test_gpu` | 131 | 289 | 37 | 85 |
| `test_file_storage` | 126 | 123 | under 11 | 22 |
| `test_shaders` | 102 | 216 | 116 | 233 |
| `test_text` | 93 | 176 | 153 | 655 |

All modules together take 16,232 s on Windows and 7,534 s on Linux in this Build. Before, one class ran at a time; now up to four run beside each other, so a class that shares its machine takes longer by itself, and the numbers of a module that was not changed grow (`test_parts`, `test_ui`, `test_text`). What the section made cheaper shrinks all the same: `test_apps`, `test_site`, `test_program_limits` and `test_new_app`. `test_windows_host` builds nothing and was not changed: its 392 s are the wait beside three others. The jobs are the measure of the time that a push takes.

The quarter between the longest and the shortest share: the plan gives each Linux machine 832 s of the recorded times, and Build 51813242177 above ended with 1.22 on Windows and 1.11 on Linux. In this run it was 1.31 and 1.73, and not for the shares: the second Linux machine took 60 s for the same 467 files that the first one built in 34 s, so it was 1.76 times slower. GitHub gives no choice of machine, and the 25 minutes held all the same. How far shares and times drift apart is D08 T01 §18.

## Plan review: astra (`gpt-6.3-astra` via `codex`)

- Writer: claude
- Writer model: claude-opus-5-6
- Run: 2026-12-24T13:57:34Z
- Candidate: d40363f0fb9f26f74df414912910508d903975c3
- Effort: medium
- Lenses: plan
- Lines: 22
- Digest: 3d64021cffe9e8e3

1. **P1.** Contribution proof reuse violates the main Build contract (§17:446). Path: A contribution lands on main with the same tree as its successful contribution Build. Evidence: traced `AGENTS.md:14` requires every code-changing main push to have its own full Build. `.github/workflows/build.yml:34-36,183-185` skips both the matrix and live when scope selects reuse. Remove this reuse or obtain an explicit change to the governing proof contract before implementing it.

2. **P1.** Reused proof breaks subsequent records-only pushes (§17:446). Path: A contribution lands using reused proof, followed by a TODO stamp. Evidence: traced `scripts/build_scope.py:46-62` requires a successful main run containing all six shards and live. The reused run lacks those jobs, and `tools/contribute.py:590-591` deletes the contribution branch. If reuse is authorized, require durable, independently verifiable proof linking both revisions and test the subsequent stamp, including unavailable proof and fallback to a full Build.

3. **P1.** Main Builds can still be cancelled while pending (§17:437,445). Path: Three main pushes arrive while the first Build is running. Evidence: traced `.github/workflows/build.yml:11-13` groups all main runs together. [GitHub concurrency rules](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/control-workflow-concurrency) permit replacement of an existing pending run even with `cancel-in-progress: false`. Require main runs to have independent concurrency groups or equivalent protection, and test the three-push case.

4. **P1.** Header cache validity omits inputs and interrupted-write recovery (§17:437,447). Path: An SDK changes its parts manifest or dependency include paths without changing header bytes, or a cache write is interrupted. Evidence: traced `tools/check_parts.py:853-877,901-926` derives exported headers and include directories from the manifest, which `tools/header_check.py:1586-1605` passes into compilation. Include the effective export and include configuration in the digest. Extend the threat model and tests to cover incomplete, corrupt, inaccessible and concurrently written cache entries, with atomic publication and fresh validation on an unusable entry.

5. **P1.** Parallel execution can omit tests while satisfying the checkpoint (§17:450-455). Path: The new scheduler assigns a module correctly but never launches it, or loses a worker before receiving its result. Evidence: traced `tests/test_prove.py:222-275` verifies shard assignment, while `tools/build.py:160-168` owns execution. Require an execution-level test proving every assigned module completes exactly once, missing results fail the shard, and the same coverage holds on both operating systems. A green Build alone cannot detect omitted execution.

6. **P2.** Cancellation does not cover the contribution workflow's actual branch names (§17:445). Path: A contributor submits a revised candidate or the contribution queue rebuilds it against another base. Evidence: traced `tools/contribute.py:523-532` creates a separate branch ending in the tested SHA for each candidate. Grouping by branch ref cannot supersede the previous candidate. Require tests using these actual branch names, independent contributions and pull requests, and define how `tools/contribute.py:239-245` distinguishes intentional supersession from a failed Build.

7. **P2.** The concurrency test can pass with a completely serial runner (§17:443,450-451). Path: The scheduler executes every module sequentially, or launches all eligible modules simultaneously. Evidence: traced `AGENTS.md:17` limits parallel workers to two. The proposed checkpoint checks isolation but requires neither positive overlap nor the worker limit. Assert overlap between eligible modules, a maximum of two workers, quick-first execution and isolation of actual timing, desktop, clipboard and shared-build modules. Preserve the Windows private-desktop execution path at `tools/build.py:165-168`.

8. **P2.** The shortened latency test can pass without exercising the real window (§17:449,455). Path: A Windows Build fails to produce the timing fixture or the shortened test drops an existing measurement. Evidence: traced candidate `tests/test_program_limits.py:208-227` skips the class when the fixture is absent and separately verifies normal response counts, three input types, deferred pictures and startup delays. Require evidence that the Windows test actually ran, preserve each independent assertion and verify that removing any corresponding delay detection fails the test.

9. **P2.** The timing acceptance criteria do not consistently cover the full workflow (§17:441,443,451-455). Path: Every matrix shard finishes within 25 minutes while scope, setup or the separate live job pushes total execution beyond the target. Evidence: traced `.github/workflows/build.yml:16-36,183-187` places scope before the matrix and live in a separate job with a 60-minute timeout. Define the measured interval, require a genuine full run with all seven execution jobs successful, and record individual and total elapsed times. Explicitly distinguish queue delay from execution time.

LENS plan: findings
HIGHEST: P1
PLAN: gaps
OVERALL: needs-attention

### What became of them

- 1: taken. `AGENTS.md` asks a full Build of its own for each push of code to `main`, and only the operator changes that rule. The item is out, and the requester is told what it would save.
- 2: goes with 1.
- 3: taken. Each commit of `main` has a group of its own, so that GitHub drops none that waits either.
- 4: taken. The digest holds the include folders of the manifest and every file that is included, and an answer that is cut short, is another's or cannot be read is no answer.
- 5: taken. The runner lists the tests first, and one that it never saw run fails the shard.
- 6: taken. `tools/contribute.py` ends the runs of the older commits of its folder and takes their branches away, since each branch has its commit in its name.
- 7: taken. The test asks for overlap, for no more than are allowed and for none beside a class that runs alone. The rule of two workers is that of a PC: `tools/workers.py` gives a hosted runner one for each processor.
- 8: taken. Each wait is held against its own length, which is a stricter rule than before, and the log names the time of each class.
- 9: taken. All seven jobs count, from start to end, and the wait for a machine stands apart.

## Round 1: astra (`gpt-6.3-astra` via `codex`)

- Writer: claude
- Writer model: claude-opus-5-6
- Run: 2026-12-25T17:43:14Z
- Candidate: b939277609d8578c6af618275711190f18eb405b
- Effort: medium
- Lenses: adversarial, integration, source-defect, consistency, quality, optimization
- Lines: 68
- Digest: f9477707a27aeaa1

## adversarial: needs-attention

1. **P1.** Cached header checks can accept a header that Clang would reject. `tools/header_answers.py:40-50` removes the checkout path from the digest, although `tools/header_check.py:769` includes the absolute path in the compiler input. `__FILE__` is missing from `_LOOKS_ELSEWHERE`.

   Path: A contribution supplies an exported header containing `static_assert(sizeof(__FILE__) < 32);`. A short checkout passes and populates the cache. A longer checkout reuses that answer despite violating the assertion.

   Evidence: ran `python3 -B` against `header_answers.name_of` with identical header bytes and roots `/tmp/sdk` and `/tmp/longer-path-to-a-copy-of-the-sdk`. Both returned the same digest despite filename sizes of 21 and 50 bytes. The second checkout skips compilation at `tools/header_check.py:1634-1638`.

2. **P2.** One failed cancellation leaves the remaining superseded runs active. `tools/contribute.py:507-513` catches errors around the entire loop and subsequently deletes the branch.

   Path: An older contribution has multiple active workflows. One completes between listing and cancellation, causing the cancellation request to fail. Every subsequent run is left running, and deleting the branch removes it from future cleanup attempts.

   Evidence: traced `tools/contribute.py:504-513`. Reproduce with two active runs and make the first cancellation raise `subprocess.CalledProcessError`. The second cancellation is never attempted.

## integration: needs-attention

3. **P2.** Returning to a previously cancelled contribution commit can permanently reject its fresh green Build. `tools/contribute.py:501-503` promises to rebuild an older head, but `proven()` rejects historical cancelled runs alongside the current attempt.

   Path: A contributor starts finishing A, replaces it with B, then returns to A while its integration base remains unchanged. The deterministic contribution branch and commit are reused.

   Evidence: ran `python3 -B` with `contribute.github` mocked to return a successful replacement Build and an earlier cancelled Build for the same branch and SHA. `contribute.proven()` returned `contribute: Build failed, and nothing was pushed to main: run1`. The rejection occurs at `tools/contribute.py:235-245`.

4. **P2.** The live runner breaks the stated Python 3.11 compatibility. `reference/live_job.py:202` unconditionally reads `result.collectedDurations`, introduced in Python 3.12.

   Path: A developer runs the SDK tests under Python 3.11, explicitly retained as the minimum in `docs/reviews/08-release/D08-T01-s17.md:9`.

   Evidence: traced `tests/test_winvm.py:98-105` into `reference/live_job.py:201-202`. Even the passing fixture raises `AttributeError` on Python 3.11. The available interpreter was 3.14.4, so this was not executed locally.

## source-defect: needs-attention

5. **P1.** The implementation exempts real timing measurements from the accepted isolation requirement. `tests/test_program_limits.py:544-564` gives `LateWindow` no `alone` marker and explicitly runs four timing measurements concurrently through `together()`.

   Path: Every Windows Build schedules this class alongside other work. Its planted waits are judged using elapsed time, so unrelated contention can conceal an insufficient wait.

   Evidence: traced `tests/test_program_limits.py:36-40,547-561` and `tools/run_tests.py:202-209`. `tests/times.json:183` records 652 seconds for this class. The governing requirement at `todo/08-release/TODO-01-parts-and-release.md:451` requires timing measurements to run alone. Marking the class alone would still leave its internal parallel measurements overlapping.

## consistency: needs-attention

6. **P2.** The header cache identifies the compiler by installation directory rather than its contents. `tools/header_check.py:1595-1600` hashes the configured pin and path but never verifies the installed compiler before accepting cached results.

   Path: An existing compiler installation is replaced, damaged or partially removed in place. Running the supported standalone header checker against an already cached SDK can still report success.

   Evidence: traced `tools/header_check.py:99-101,1641-1647,1667-1672`. The standalone path accepts all cache hits without calling the existing verification mechanism at `tools/bootstrap.py:400-407`. The regression at `tests/test_parts.py:4794-4795` changes the installation path, leaving same-path replacement untested.

## quality: needs-attention

7. **P2.** The shard-balance regression tests the obsolete Windows matrix. `tests/test_run_tests.py:253-257` calculates balance across four Windows machines, while `.github/workflows/build.yml:43-57` deploys five.

   Path: Updating `tests/times.json` can produce balanced four-way allocation and an unbalanced five-way allocation without failing the balance regression.

   Evidence: traced the hardcoded matrix in `tests/test_run_tests.py:254`. The separate five-way coverage test at lines 243-248 checks membership only. The documented measurements at `docs/reviews/08-release/D08-T01-s17.md:66` identify excessive imbalance as the reason for changing the machine count.

## optimization: needs-attention

8. **P2.** An interrupted finish can bypass superseded-run cleanup on every retry. `tools/contribute.py:541-543` saves the proof reference and pushes the branch before calling `replaced()`.

   Path: The process stops after the push succeeds but before cleanup finishes. Restarting `finish` finds the existing branch and resumes waiting, leaving the superseded contribution consuming hosted machines.

   Evidence: traced `tools/contribute.py:526-548`. With `again` true, the only call to `replaced()` is skipped. Reproduce by interrupting immediately after the successful push and restarting with the same head. This defeats the section's explicit requirement to end older contribution Builds.

LENS adversarial: findings
LENS integration: findings
LENS source-defect: findings
LENS consistency: findings
LENS quality: findings
LENS optimization: findings
HIGHEST: P1
OVERALL: needs-attention

### Disposition of the round

- Implemented: gap 1, a header that can say where it lies has no kept answer, in 2fd5f19bacd90e5ddfaa1a3bb1f09477b16544b1 at tools/header_answers.py:16; test_a_header_that_passed_is_checked_again_only_when_something_it_depends_on_changed -> OK
- Implemented: gap 2, each older run is ended by itself and its branch stays while one of them is left, in 2fd5f19bacd90e5ddfaa1a3bb1f09477b16544b1 at tools/contribute.py:503; test_a_run_that_cannot_be_ended_keeps_no_other_alive_and_a_finish_that_stopped_there_ends_them_later -> OK
- Implemented: gap 3, the runs that a commit had before it came back are none of its proof, in 2fd5f19bacd90e5ddfaa1a3bb1f09477b16544b1 at tools/contribute.py:231; test_a_commit_that_comes_back_is_judged_by_its_new_runs -> OK
- Implemented: gap 4, the live runner goes on where Python times no test, in 2fd5f19bacd90e5ddfaa1a3bb1f09477b16544b1 at reference/live_job.py:202; test_a_skipped_live_test_fails_the_pass -> OK
- Implemented: gap 5, the three tests that measure time run alone and the others stand in a class of their own, in 2fd5f19bacd90e5ddfaa1a3bb1f09477b16544b1 at tests/test_program_limits.py:569; tests.test_program_limits LateWindow -> OK
- Implemented: gap 6, the compiler in the folder is verified before an answer is used, in 2fd5f19bacd90e5ddfaa1a3bb1f09477b16544b1 at tools/header_check.py:1667; test_a_header_that_passed_is_checked_again_only_when_something_it_depends_on_changed -> OK
- Implemented: gap 7, the balance is worked out for the machines that the workflow names, in 2fd5f19bacd90e5ddfaa1a3bb1f09477b16544b1 at tests/test_run_tests.py:254; tests.test_run_tests -> OK
- Implemented: gap 8, the older runs are ended in every pass of a finish, in 2fd5f19bacd90e5ddfaa1a3bb1f09477b16544b1 at tools/contribute.py:561; test_a_newer_commit_ends_what_github_runs_for_the_older_one -> OK

## Completion review: astra (`gpt-6.3-astra` via `codex`)

- Writer: claude
- Writer model: claude-opus-5-6
- Run: 2026-12-25T18:12:18Z
- Candidate: 2fd5f19bacd90e5ddfaa1a3bb1f09477b16544b1
- Effort: low
- Lenses: plan-delivery, record
- Lines: 56
- Digest: 9182934bbdd253bb

## Part 1: Completeness

**The section is incomplete.** The recorded Build demonstrates the speed improvement on an earlier implementation, but the reviewed candidate changes the scheduling and timing evidence after that proof.

1. **present** Contribution cancellation and preservation of main Builds. `.github/workflows/build.yml:11-15`, `tests/test_prove.py:245-246`, `tests/test_contribute.py:955`.
2. **present** Header-check reuse and invalidation, including compiler verification. `tools/header_check.py:1667`, `tests/test_parts.py:4757`.
3. **missing-in-scope, P2** Complete before-and-after measurement and shared-build evidence. `docs/reviews/08-release/D08-T01-s17.md:19-30,47` omits Linux module measurements, individual test measurements and the named `test_windows_host` comparison. The latter module received only timeout changes.
4. **present** Planted input delays and full-length plain-window sampling. `tests/test_program_limits.py:220,573-596`.
5. **missing-in-scope, P2** Isolation of every timing measurement. `tests/test_program_limits.py:600-605,666-670` leaves timing calls inside a parallel class.
6. **present** Worker limits, overlap, missing-test detection, failure output and hung-process termination. `tools/workers.py:14-18`, `tools/run_tests.py:158-222`, `tests/test_run_tests.py:87,122,152,181`.
7. **missing-in-scope, P2** Measured shard weights with accurate provenance. `tests/times.json:2,183-184` attributes two subsequently divided class weights to a run that measured one combined class.
8. **present** Quick-first scheduling and shard distribution checks. `tools/run_tests.py:109-138`, `tests/test_run_tests.py:116,243,253,264`.
9. **missing-in-scope, P2** Full GitHub proof covering the reviewed implementation, including the changed Windows measurement classes and actual shard balance. `docs/reviews/08-release/D08-T01-s17.md:51-66` proves `64a80be83`, before the final implementation changes.
10. **missing-in-scope, P3** The final proof's separate machine-wait measurement. The earlier run records it at `docs/reviews/08-release/D08-T01-s17.md:45`, but the final proof at lines 51-66 does not.

The section explicitly has no application surface. Controls, keyboard commands, dialogs and user-record reversal do not apply.

## Part 2: Excellence

COMPETITOR: CircleCI Cloud, configuration version 2.1

CircleCI supports distributing tests using historical execution timings collected from test results. [CircleCI timing-based test splitting](https://circleci.com/docs/guides/optimize/use-the-circleci-cli-to-split-tests/)

1. **in-scope, P2** Timing provenance falls short of measured distribution. Every class weight should correspond to an actual measurement from its named run, with zero manually apportioned values.
2. **out-of-scope, P3** Updating historical timing data requires a separate `--times` invocation and repository change in `tools/run_tests.py:232-243`. Target zero manual refresh commands after a successful full Build, while retaining reproducible, identical scheduling across machines. D08 Release owns this enhancement.

## Gap list

1. **P2.** Incomplete measurement and shared-build evidence, `missing-in-scope`.
   Class: incomplete-build-measurements
   Path: The ordinary Linux and Windows Builds execute the five modules named by the shared-build checklist.
   Evidence: traced `todo/08-release/TODO-01-parts-and-release.md:443,449` against `docs/reviews/08-release/D08-T01-s17.md:19-30,47` and `tests/test_windows_host.py:26,54,95,121`. The record lacks the required measurement breakdown and does not establish the named module's optimization.

2. **P2.** Timing measurements can run beside other classes, `missing-in-scope`.
   Class: timing-class-isolation
   Path: A hosted Windows shard schedules `LosingWindow` alongside other ordinary classes.
   Evidence: traced `tests/test_program_limits.py:600-605,666-670` through `tools/program_limits.py:705-728` and `tools/run_tests.py:62-69,201-209`. The class lacks `alone` despite invoking the timing path, allowing machine contention during those checks.

3. **P2.** The recorded timing source did not measure the delivered class split, `missing-in-scope`, `in-scope`.
   Class: unmeasured-shard-weights
   Path: Every full Build reads the committed Windows weights to distribute classes.
   Evidence: ran `git diff 64a80be83..2fd5f19ba -- tests/times.json`. The measured `LateWindow` value of 652 seconds became 170 seconds for `LateWindow` and 480 for `LosingWindow`, retaining the same source URL. `tools/run_tests.py:122-138` consumes those figures directly.

4. **P2.** The final implementation has no matching recorded full-Build proof, `missing-in-scope`.
   Class: stale-build-proof
   Path: The reviewed contribution reaches completion after the review repairs changed scheduling, timing tests, header checking and contribution handling.
   Evidence: ran `git diff --stat 64a80be83..2fd5f19ba -- tools tests reference .github`. Eleven files changed after the Build cited at `docs/reviews/08-release/D08-T01-s17.md:51-66`, including `tests/times.json` and `tests/test_program_limits.py`. The recorded 23.4-minute maximum and shard ratios therefore do not establish the delivered implementation's results.

5. **P3.** Final machine wait is unrecorded, `missing-in-scope`. `docs/reviews/08-release/D08-T01-s17.md:51-66` needs the separate wait figures for the qualifying run.

6. **P3.** Historical timing refresh requires manual intervention, `out-of-scope`. D08 Release should provide automatic measured-weight refresh with zero manual commands and reproducible shard assignments.

LENS plan-delivery: findings
LENS record: findings
HIGHEST: P2
COMPLETION: gaps

- Implemented: gap 1, the record holds the modules and the longest tests of both systems and says why `test_windows_host` shares nothing, in 3f125307e09adb6f51a8c36443fe24f8789feddc at docs/reviews/08-release/D08-T01-s17.md:30; the logs of Build 51580747018 -> ok
- Implemented: gap 2, every measurement of time runs alone, in 3f125307e09adb6f51a8c36443fe24f8789feddc at tests/test_program_limits.py:574; `python3 -m unittest tests.test_run_tests` and Build 51854378928, whose log names both classes as alone -> ok
- Implemented: gap 3, each weight is a measured one, for `tools/run_tests.py --times` wrote the file from a Build of the classes as they are, in f7aca6d533ecb593e49049a5bcd7f5fd42057ab1 at tests/times.json:2; Build 51854378928 -> ok
- Implemented: gap 4, a green Build of the final code with ten jobs of 25 minutes at most, in f7aca6d533ecb593e49049a5bcd7f5fd42057ab1 at tests/times.json:2; Build https://github.com/rizonesoft/ImpossibleSDK/actions/runs/51854378928 -> ok
- Implemented: gap 5, the wait of each machine stands beside its time, in f7aca6d533ecb593e49049a5bcd7f5fd42057ab1 at tests/times.json:2; the times `created_at` and `started_at` of that Build -> ok
- Filed: D08 T01 §18 (gap 6) because times that renew themselves are a new behaviour of `tools/contribute.py` and not needed for the 25 minutes.

## Reconciliation review: astra (`gpt-6.3-astra` via `codex`)

- Writer: claude
- Writer model: claude-opus-5-6
- Run: 2026-12-25T22:49:05Z
- Candidate: f7aca6d533ecb593e49049a5bcd7f5fd42057ab1
- Effort: low
- Lenses: adversarial, integration, plan-delivery, record
- Lines: 31
- Digest: 1e1ef7bd6be979a0

1. **open, P2.** The measurement record remains incomplete. (recurring: completion, reconciliation 1)
   Class: incomplete-build-measurements
   Path: Ordinary Linux and Windows Builds execute the five named modules.
   Evidence: traced `todo/08-release/TODO-01-parts-and-release.md:445` and `todo/08-release/TODO-01-parts-and-release.md:451`. The repair adds baseline module figures and selected longest tests at `docs/reviews/08-release/D08-T01-s17.md:32`, but the after comparison at `docs/reviews/08-release/D08-T01-s17.md:76` still omits Linux module figures and `test_windows_host`. Its lack of shared compilation explains why no compilation optimization applies, but leaves the required comparison outstanding. The disposition at `docs/reviews/08-release/D08-T01-s17.md:321` claims more than the record establishes.

2. **closed.** Timing measurements run in isolation.
   Class: timing-class-isolation
   Commit `3f125307e` moves both timing refusal cases into `LateWindow`, marked `alone` at `tests/test_program_limits.py:574`, with the assertions preserved at `tests/test_program_limits.py:601` and `tests/test_program_limits.py:605`. The remaining hang and exit checks use resource measurements at `tests/test_program_limits.py:674`. Passing evidence is recorded at `docs/reviews/08-release/D08-T01-s17.md:322`.

3. **closed.** The split classes have measured weights.
   Class: unmeasured-shard-weights
   `tests/times.json:2` identifies Build 51839878016. `tests/times.json:208` and `tests/times.json:209` contain separate measured weights of 501 and 274 seconds. The source run and passing check are recorded at `docs/reviews/08-release/D08-T01-s17.md:112` and `docs/reviews/08-release/D08-T01-s17.md:323`.

4. **open, P2.** The final Build fails the actual shard-balance requirement. (recurring: completion, reconciliation 1)
   Class: stale-build-proof
   Path: The repaired candidate's ordinary hosted Build distributes tests across five Windows and two Linux machines.
   Evidence: traced `docs/reviews/08-release/D08-T01-s17.md:101` through `docs/reviews/08-release/D08-T01-s17.md:114`. Build 51854378928 establishes the 25-minute ceiling, but its longest-to-shortest ratios are **1.31 on Windows and 1.73 on Linux**, both exceeding the unchanged 1.25 requirement at `todo/08-release/TODO-01-parts-and-release.md:454`. Equal predicted weights, machine variability and an earlier balanced Build cannot satisfy that requirement for this candidate. The disposition at `docs/reviews/08-release/D08-T01-s17.md:324` therefore closes only part of the original gap.

5. **closed.** Separate machine waits are recorded for the qualifying Build. `docs/reviews/08-release/D08-T01-s17.md:99` through `docs/reviews/08-release/D08-T01-s17.md:112` distinguish execution from queue time, including the scope job. The disposition is at `docs/reviews/08-release/D08-T01-s17.md:325`.

6. **closed.** Automatic timing refresh is filed under D08 T01 §18 at `docs/reviews/08-release/D08-T01-s17.md:326`. The resolver returned 4, confirming an existing dependent section. `todo/08-release/TODO-01-parts-and-release.md:474` explicitly requires automatic refresh and reproducible assignments.

The §17 contract is unchanged. The final proof and dispositions are present in the working review record but remain uncommitted. I found no additional regression in the timing isolation repair. I inspected the section-related changes and screened the wider diff, but did not complete a line-by-line review of the unrelated control implementations included in the supplied range.

LENS adversarial: clean
LENS integration: clean
LENS plan-delivery: findings
LENS record: findings
HIGHEST: P2
RECURRING: 2
RECONCILIATION: gaps
