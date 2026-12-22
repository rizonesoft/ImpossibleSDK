## Round 1: none

- Writer: claude
- Writer model: claude-opus-5-6
- Run: 2026-12-22T05:55:37Z
- Effort: medium
- Lenses: adversarial, integration, source-defect, consistency, quality, optimization
- Skipped: astra (incomplete: no final round verdict line)
- Lines: 56
- Digest: bb62824e099d038d

1. **P1.** A late commit can reach main without GitHub proof. `tools/contribute.py:126-139,176-180`  
   Path: A contributor commits another change while `finish` waits for the landing lock and another program advances main.  
   Evidence: traced. The HEAD check precedes lock acquisition. `land()` then rebases the folder's current HEAD and replaces the proven SHA with that result. If main added only records, even the local check is skipped. The late commit is pushed and pinned.  
   Fix: Rebase the exact proven SHA in an isolated worktree. Refuse cleanup if the contributor's original HEAD changed.

2. **P1.** A stopped rebase can be mistaken for a successful push. `tools/contribute.py:160-166,181-189`  
   Path: A rebase conflicts on its first commit and the contributor resolves it by retaining main's version, leaving a clean index before running `finish` again. An interruption between replayed commits can also leave a clean tree.  
   Evidence: traced. No check detects an active rebase. HEAD can equal the newer main, differ from `STARTED`, and have an empty `origin/main..HEAD`. `finish` then pins that foreign commit and removes the worktree with outstanding commits still to replay.  
   Fix: Detect both Git rebase state directories before interpreting HEAD. Preserve the folder and require the rebase to be continued or aborted. Persist the actual landing receipt for recovery.

3. **P2.** An incomplete GitHub result can authorize landing. `tools/contribute.py:80-96`  
   Path: GitHub returns Build before another applicable workflow appears, or a workflow change leaves a required Build job skipped.  
   Evidence: ran the committed `proven()` through `git show eb841701:tools/contribute.py | python3 -B -c ...` with injected API responses. A successful Build alone returned normally with an empty jobs list, skipped `live`, and even an in-progress `live`. The existing `scripts/build_scope.py:33-56` explicitly requires all six shards and live.  
   Fix: Require the expected workflow identities, including pre-commit and applicable Icons, and verify the complete successful Build job set. Handle reruns using the latest execution and retain successful evidence from unaffected jobs where necessary. [GitHub workflow jobs API](https://docs.github.com/en/rest/actions/workflow-jobs).

4. **P2.** The combined check misses test modules introduced by the other program. `tools/contribute.py:115-117,127-135`  
   Path: Another contribution reaches main during the wait and adds a quick regression module covering a file this contribution changes.  
   Evidence: traced. `touched()` searches the original contribution folder before rebasing. The new module is absent there, so `checked()` never receives it. The same problem affects existing modules newly referencing a touched file.  
   Fix: Collect changed filenames from the two original tips, then select modules from the rebased test worktree.

5. **P2.** Every fresh contribution branch replays the repository's historical pre-commit checks. `tools/contribute.py:169-175`, `.github/workflows/pre-commit-commits.yml:99-106`, `scripts/hooks/pre-commit:541-545,512-515`  
   Path: Every first push to a `contribute/<folder>/<sha>` branch supplies an all-zero previous SHA.  
   Evidence: ran `git rev-list --count eb841701` and `git rev-list --count eb841701 -- todo`, yielding 1,762 commits and 546 TODO-touching commits. The hook enumerates the entire history and creates validation worktrees for qualifying commits under a 15-minute job limit. Historical failures or a timeout block an otherwise valid contribution. The actual CI duration remains unmeasured.  
   Fix: For new contribution branches, use the trusted merge base with main as the range start. Continue checking every introduced commit.

6. **P2.** An interrupted pin write prevents recovery. `tools/contribute.py:181-184`  
   Path: WSL stops or the disk fills while `sdk.json` is being rewritten after main accepts the push.  
   Evidence: traced. `write_text()` truncates the existing file before completing the replacement. The next `finish` calls `json.loads()` on the damaged file and cannot resume. Other program settings can also be lost.  
   Fix: Write and flush a temporary sibling file, then atomically replace `sdk.json`.

7. **P2.** The landing lock can remain occupied for five separate 30-minute checks. `tools/contribute.py:105,123-145,178-180`  
   Path: An SDK writer outside the lock advances main during successive combined checks.  
   Evidence: traced. Each rejected push can restart the entire check with a fresh `CHECK_LIMIT` while retaining the same lock. Five attempts allow 150 minutes of checks alone, recreating the original queue obstruction.  
   Fix: Apply one overall landing deadline and release the lock before retrying a changed main.

8. **P2.** The concurrency test cannot establish serialization of competing checks. `tests/test_contribute.py:76-101`  
   Path: The two test contributions begin from the same main and finish proof together.  
   Evidence: traced. The first landing normally needs no combined check. Only the second enters `check()`, so the overlap assertion can pass without a landing lock.  
   Fix: Advance main independently after both proofs start, force both contributions to require a combined check, and verify that the second cannot enter while the first holds the lock.

9. **P3.** The GitHub test never exercises multiple workflows or a real rerun. `tests/test_contribute.py:203-234`  
   The fixture always returns one Build run with one job. Its green case would pass even if the implementation ignored every other workflow. Add delayed workflow discovery, multiple simultaneous runs, failed-job reruns, and incomplete job results.

10. **P3.** Module selection repeatedly reads the same files under the lock. `tools/contribute.py:117`  
    `p.read_text()` executes once per changed basename until a match is found. Read each module once and search its cached text. The current cost grows with both the number of files changed and the number of quick modules.

Reviewed committed `eb841701` only. The read-only environment prevented running the temporary-repository integration suite. No working-tree changes were made.

LENS adversarial: findings
LENS integration: findings
LENS source-defect: findings
LENS consistency: findings
LENS quality: findings
LENS optimization: findings
HIGHEST: P1
OVERALL: changes

## Round 2: astra (`gpt-6.3-astra` via `codex`)

- Writer: claude
- Writer model: claude-opus-5-6
- Run: 2026-12-22T06:00:16Z
- Effort: medium
- Lenses: adversarial, integration, source-defect, consistency, quality, optimization
- Lines: 46
- Digest: 652cda856f592d29

Reviewed `eb841701~1..c86850ec`, excluding uncommitted changes. Two P1 findings remain. The most serious can discard a contribution on resume while reporting success.

## Adversarial: needs-attention

1. **P1.** A previous landing receipt can authorize a different commit. `tools/contribute.py:189-191,221-225,232-236`. Path: A lands while the contributor commits B. The first finish preserves the folder. The next finish updates `SENT` to B but leaves `LANDED` pointing to A. If that finish stops during GitHub proof, another invocation accepts A as B's receipt, pins A and removes B's folder and remote branch. Evidence: ran `python3 -B` against the committed `landed()` with `SENT=B`, `LANDED=A` and A on main. It returned A for B. Fix by atomically invalidating the old receipt when changing the submitted head and binding each landing receipt to its original head. Add a regression combining a late commit with an interrupted second proof.

2. **P1.** Cleanup can remove a late committed change. `tools/contribute.py:232-236`. Path: a contributor commits after the final HEAD check while `ls-remote` or branch deletion is running. The detached worktree is clean again, so Git can remove it along with its newer commit's only local reference. Evidence: traced the HEAD check, intervening network operations and unconditional worktree removal. Fix by preserving the current head in a durable recovery ref before removal and coordinating cleanup with writers. Exercise a commit made during branch deletion.

3. **P2.** The predictable pin temporary file can overwrite another file. `tools/contribute.py:229-231`. Path: a program checkout contains an existing `sdk.json.new`, including a tracked symlink, or two finishes write the same program concurrently. `write_text()` follows the link or truncates the shared file before replacement. Evidence: traced the fixed pathname through `write_text()` and `os.replace()`. Fix by creating an exclusive, unique temporary file beside the pin, cleaning it on failure and serializing updates for the same program.

## Integration: needs-attention

4. **P2.** A foreign program can receive the contribution's pin. `tools/contribute.py:55-61,195-201,227-231`. Path: an operator resumes a background finish from another program's directory. Any existing `sdk.json` qualifies, even one naming another SDK. The original program remains unpinned and cleanup removes the contribution folder. Evidence: traced `start()` recording only the starting SHA and `main()` supplying the current directory at line 250. `tools/new_app.py:190` supplies the SDK identity that finish ignores. Fix by recording the originating program at start, validating it on resume and checking the pin's identity and structure before pushing.

5. **P2.** A same-repository worktree that `start` never created is accepted. `tools/contribute.py:199-209`. Path: another SDK worktree exists directly under the shared work directory. Its missing `STARTED` ref returns an empty string, so the HEAD comparison passes and finish can publish and remove that worktree. Evidence: traced `for-each-ref` at line 180 through the ownership check. The previous implementation required `rev-parse STARTED` to succeed. Fix by requiring a valid starting ref and matching ownership metadata before performing any publication or cleanup.

6. **P2.** An incomplete hook result can authorize landing. `tools/contribute.py:89-104`. Path: GitHub reports a successful workflow with the mandatory hook job skipped, or the jobs response temporarily omits it. Only Build receives a required-job check. Evidence: ran `python3 -B` with the committed GitHub test fixture. Missing, skipped and in-progress hook jobs were all accepted with a successful workflow envelope. Fix by requiring the successful `pre-commit checks on every commit` job from `.github/workflows/pre-commit-commits.yml:17`, and retrying incomplete responses within the deadline.

## Source-defect: approve

The new-branch merge-base range matches the intended contribution range. The Build and Icons triggers cover nested contribution branches. The combined check examines both sides of the divergence, and `--modules` uses the existing unittest execution path. The unfinished-rebase refusal and per-attempt landing lock also match the stated contract.

## Consistency: needs-attention

7. **P3.** The quick-test boundary includes exactly one minute. `tools/contribute.py:40,130`. The stated contract says under a minute, while `<= QUICK` includes 60 seconds. Use `< QUICK` or explicitly document an inclusive threshold. No current measured module has a weight of exactly 60.

## Quality: needs-attention

8. **P2.** The concurrency and resume tests miss the receipt transition that loses work. `tests/test_contribute.py:107-140,163-175`. Path: the supported late-commit recovery sequence in finding 1. Evidence: traced the separate tests. The late-commit test completes the second proof immediately, and the interrupted-proof test starts without an earlier landing receipt. Fix by interrupting proof of the second head, resuming and asserting that the second head receives its own proof, reaches main and becomes the pin.

9. **P3.** The workflow trigger test depends on the exact explanatory comment. `tests/test_build_scope.py:19`. Editing the comment alone fails the test. Assert the trigger and branch patterns independently of the comment.

## Optimization: approve

The lock is released between landing attempts and remains free during GitHub proof. I found no demonstrated performance regression against a measured target.

**Verification limit:** The three GitHub polling test methods passed when invoked directly against committed source. The read-only sandbox prevented the temporary-repository suite from running. Git race and cleanup findings therefore use static traces.

LENS adversarial: findings
LENS integration: findings
LENS source-defect: clean
LENS consistency: findings
LENS quality: findings
LENS optimization: clean
HIGHEST: P1
OVERALL: needs-attention
