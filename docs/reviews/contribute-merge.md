## Round 1: astra (`gpt-6.3-astra` via `codex`)

- Writer: claude
- Writer model: claude-opus-5-6
- Run: 2026-12-23T06:33:53Z
- Candidate: cd9ff2195b87450500a4d475e4fcc925bbe53ce5
- Effort: medium
- Lenses: adversarial, integration, source-defect, consistency, quality, optimization
- Lines: 32
- Digest: 8a87500ee54c0868

## adversarial: needs-attention

1. **P2.** A commit subject can silently discard reviewed changes. `tools/contribute.py:201-202` treats any matching subject prefix as proof that the tool created the merge and replaces it with its second parent. Path: An author reuses the generated merge subject while resolving a conflict in their contribution folder. Evidence: traced. Create an author merge with that subject, add a resolution unique to the merge, then run `finish`. `placed()` discards the resolution and the first parent's contribution before proof. A matching ordinary commit instead fails resolving `^2`.

## integration: needs-attention

2. **P1.** A records-only advance can discard the README that passed proof. `tools/contribute.py:201-202,220-221,238-245`. Path: Main advances before placement, a library contribution changes the measured sample size, and another run pushes a review record during GitHub proof. Evidence: traced. Use `tests/test_contribute.py:361-382`'s size fixture, advance main before finishing an unrefreshed contribution, then push `docs/reviews/another.md` from the proof callback. The first placement amends the merge with the correct README. The second placement unwraps that merge to its original second parent and skips `refreshed()` because `fresh=False`. The stale README reaches main without another check.

3. **P2.** Two generated README regions can still cause merge conflicts. `tools/contribute.py:209-214`. Path: Two program runs independently update the generated family or programs list. Evidence: traced against `tools/site/build.py:614-624` and `tools/readme_merge.py:14,27`. Change the same generated `site:family` line differently on both sides and run `finish`. The selected driver leaves that region to ordinary Git merging, which can refuse the contribution before regeneration.

## source-defect: approve

## consistency: needs-attention

4. **P2.** The generated plan path bypasses the repository's configured layout. `tools/contribute.py:193,209,217-219`. Path: A maintainer changes `layout.plan` in the supported `todo/plan.json` configuration. Evidence: traced. Move the generated plan to the configured location and change it on both branches. The custom merge driver still targets the old filename, and regeneration depends on that old file existing. The repository hook resolves the configured path instead at `scripts/hooks/pre-commit:103-116`.

## quality: needs-attention

5. **P2.** The README coverage test passes while two generated regions are unprotected. `tests/test_contribute.py:457-458`. Path: The current site generator already emits `family` and `programs`. Evidence: ran `python3 -B -c` using `git show cd9ff2195:<path>` to compare the test's regex, the generator's returned keys and the driver's `PARTS`. Observed `True {'family', 'programs'}`. The regex restricts discovery to four expression names, excluding both missing regions and allowing finding 3 to ship.

## optimization: advisory

6. **P3.** Plan regeneration now runs inside the shared landing lock. `tools/contribute.py:217-219,233-240`. Reproduce by delaying the plan generator during a records-only advance and starting another landing. The second contributor waits for the first contributor's regeneration and commit. No measured latency threshold is specified.

LENS adversarial: findings
LENS integration: findings
LENS source-defect: clean
LENS consistency: findings
LENS quality: findings
LENS optimization: findings
HIGHEST: P1
OVERALL: needs-attention

### Disposition of round 1

All in a94de3a35b809f79879003c1d6812373dfd47863, each with a test that failed before.

- 1: taken. What an author hands in is always taken as it is; the tool no longer looks for its own words in a commit.
- 2: taken. Where only records came meanwhile, README.md is the one that GitHub proved.
- 3: taken. `tools/readme_merge.py` knows `family` and `programs` too.
- 4: taken. The plan is where `todo/plan.json` has it.
- 5: taken. The test reads every part that the site makes.
- 6: gone with 2: nothing is made again while the lock is held.
