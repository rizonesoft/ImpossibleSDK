## Round 1: astra (`gpt-6.3-astra` via `codex`)

- Writer: claude
- Writer model: claude-opus-5-6
- Run: 2026-12-22T07:37:36Z
- Effort: medium
- Lenses: adversarial, integration, source-defect, consistency, quality, optimization
- Lines: 28
- Digest: b2ab2fc547cffebf

1. **P1.** The site can regenerate and validate the figure against another checkout's binaries. `tools/contribute.py:132-136`  
   Path: A contributor runs `finish` with `IMPOSSIBLE_BUILD` set to an existing SDK build.  
   Evidence: traced. `tools/build.py:178-186` builds into the temporary checkout, but `tools/site/build.py:763-768` prefers the inherited `IMPOSSIBLE_BUILD`. Both `--sync` and `--check` therefore agree on the wrong binaries. A stale figure can reach GitHub or main.

2. **P2.** The merge driver can silently discard handwritten content outside the generated regions. `tools/readme_merge.py:14-22`, `tools/contribute.py:177`  
   Path: A contributor adds a `site:` marker pair for an example or another documentation purpose, and another contribution edits the same README. The attribute also matches nested README files.  
   Evidence: traced. The driver replaces every matching region in the incoming version with the current version. The actual generator at `tools/site/build.py:675-695` owns only six named regions in the root README. Content discarded from any other region is never regenerated or checked.

3. **P2.** A records-only advance of main can invalidate the generated README without a landing check. `tools/contribute.py:152-153,182-184,199`  
   Path: A TODO stamp reaches main while GitHub proves a contribution, completing the final section of an area listed in `site/status.json`.  
   Evidence: traced. `changed()` returns `None`, so `placed()` skips regeneration and the site check. `tools/site/build.py:173-181,675-683` derives the generated status table from those TODO sections. The combined commit can therefore carry an obsolete status.

4. **P3.** Quick-test selection misses the README change made by regeneration. `tools/contribute.py:183-184`  
   `changed(commit, main, records=True)` examines the original commit even after `refreshed()` creates a new commit. A contribution changing only a C file can consequently omit quick modules selected by `README.md`, including `test_build_scope`.

5. **P3.** The refusal test does not establish that a failing site check or quick test prevents the branch push. `tests/test_contribute.py:302-307`  
   The fixture refuses through the hook alone and replaces the quick-test callback with a no-op. Removing the explicit site check would leave both new tests passing because `size_is_right()` independently checks the already synchronized README.

The review was static. The read-only workspace prevented running the temporary-repository tests.

LENS adversarial: findings
LENS integration: findings
LENS source-defect: findings
LENS consistency: findings
LENS quality: findings
LENS optimization: clean
HIGHEST: P1
OVERALL: needs-attention

### Disposition of round 1

- Finding 1 (P1): fixed. `stage` gives every step the folder's own build and SDK, whatever the caller has set; `test_the_figure_is_of_its_own_build`.
- Finding 2 (P2): fixed. The driver knows the six names that `tools/site/build.py` makes, a test keeps the two lists equal, and it applies to the README.md at the root only; `test_only_generated_parts_of_the_readme_are_merged_that_way`.
- Finding 3 (P2): fixed. New records count for a contribution that changes `todo/` or `site/`, the two that the table is made from; `test_new_records_count_for_a_change_of_the_plan_or_the_site`. A stamp that leaves main's own README.md stale is main's fault and its own Build says so.
- Finding 4 (P3): fixed; `test_a_generated_figure_brings_the_tests_that_name_it`.
- Finding 5 (P3): fixed: the hook, the site's check and a quick test each have a case that must stop it.


## Round 2: astra (`gpt-6.3-astra` via `codex`)

- Writer: claude
- Writer model: claude-opus-5-6
- Run: 2026-12-22T07:44:19Z
- Effort: medium
- Lenses: adversarial, integration, source-defect, consistency, quality, optimization
- Lines: 21
- Digest: 01b77518cd79dc62

1. **P2.** A records-only advance can still leave the generated status stale. `tools/contribute.py:155-156,185-187,202`  
   Path: A contribution changes the library while a TODO stamp on main completes the last section of an area in `site/status.json`.  
   Evidence: traced. `changed()` returns `None` for the library contribution, so `placed()` skips regeneration and the site check. `tools/site/build.py:173-181,675-683` derives the status from those sections. The combined commit retains the obsolete status. Round 1 finding 3 remains unresolved. `tests/test_contribute.py:337-350` explicitly expects this check to be skipped.

2. **P2.** The merge driver can still discard handwritten README content. `tools/readme_merge.py:15,20-23`  
   Path: A contributor includes a literal example of an existing generated marker pair in the README while another contribution changes the README.  
   Evidence: ran `python3 -B` with an in-memory invocation of `readme_merge.main()` using a second `site:small` block containing `handwritten`. The incoming text passed to `git merge-file` contained `size` in both blocks. `tools/site/build.py:688-695` owns only the first matching block and will never restore the example. Round 1 finding 2 is only partially resolved.

3. **P3.** The merge-driver test treats a region the generator rejects as generated. `tests/test_contribute.py:358-363`  
   The fixture omits the blank lines required by `tools/site/build.py:688`. It consequently rewards the driver's broader matching rule and would reject a driver corrected to follow the generator's actual syntax.

Round 1 findings 1, 4 and 5 are addressed. The read-only workspace prevented running the temporary-repository integration tests.

LENS adversarial: findings
LENS integration: findings
LENS source-defect: findings
LENS consistency: findings
LENS quality: findings
LENS optimization: clean
HIGHEST: P2
OVERALL: needs-attention

### Disposition of round 2

- Finding 1 (P2): declined, it cannot happen. `Site.state` makes the table from `site/status.json` and the plan in `todo/` alone. A contribution that touches neither lands with main's own table, because the merge driver keeps main's part, so it is stale only where main's own README.md already is, and main's Build says that. One that touches either is checked.
- Finding 2 (P2): fixed. The driver finds a part exactly as the generator does, the first of each name with its blank lines, so an example of a marker pair is merged as text.
- Finding 3 (P3): fixed. The test's page has the generator's syntax and a second pair of a generated name that has to survive.

Real run (nothing pushed): `placed()` on `978c5ec6`, which GitHub refused for its stale figure, built it on the main of the day, committed 641 KB in place of 640 KB and passed the site's check and the hook.

## Round 3: astra (`gpt-6.3-astra` via `codex`)

- Writer: claude
- Writer model: claude-opus-5-6
- Run: 2026-12-22T07:48:11Z
- Effort: medium
- Lenses: adversarial, integration, source-defect, consistency, quality, optimization
- Lines: 23
- Digest: e52125960fc7197b

1. **P2.** A records-only advance still bypasses the landing site check. `tools/contribute.py:155-156,185-187,202`  
   Path: A TODO stamp verifies the first section of a planned area while GitHub proves a library contribution.  
   Evidence: ran `python3 -B` probes against `changed()` and `Site.state()`. The former returned `None` for a library and README contribution against a network TODO change. The latter changed from `Planned` to `1 of 2`, which changes the README icon at `tools/site/build.py:676-678`. The declined finding correctly identifies where the stale table originates, but `finish` still pushes and pins it without the requested landing site check. `tests/test_contribute.py:337-350` explicitly expects that check to be skipped.

2. **P2.** The temporary rebase can move unrelated local branch references. `tools/contribute.py:182`  
   Path: A contributor enables Git's `rebase.updateRefs` setting and keeps a backup branch pointing to an intermediate contribution commit.  
   Evidence: traced. The detached worktree shares local branch references with the SDK checkout. The rebase inherits `rebase.updateRefs`, which automatically moves branches pointing to replayed commits unless checked out elsewhere. Removing the temporary worktree does not undo those updates, even if the subsequent build refuses the contribution. Override `rebase.updateRefs=false` for this invocation.

3. **P3.** The quick-test refusal fixture bypasses the actual test runner. `tests/test_contribute.py:306-313`  
   The injected `fails()` raises unconditionally, even with an empty module list. Replacing `checked()` with a no-op would leave this test green. A failing fixture module exercised through the default callback would establish the intended behaviour.

The other earlier fixes hold on inspection, including build isolation, first-marker matching, preservation of handwritten examples and selection of tests affected by README regeneration.

The read-only workspace prevented running the temporary-repository integration suite.

LENS adversarial: findings
LENS integration: findings
LENS source-defect: findings
LENS consistency: clean
LENS quality: findings
LENS optimization: clean
HIGHEST: P2
OVERALL: needs-attention

### Disposition of round 3

- Finding 1 (P2): declined for the same reason. The table is stale on main before the contribution lands, whoever made it so, and the contribution neither causes nor worsens it. A check there would build the whole SDK under the lock for every stamp, which is the wait that this tool was changed to end. The stamp is what has to bring README.md with it, and one that does is no longer only a record, so it is checked.
- Finding 2 (P2): fixed, `rebase.updateRefs=false`; `test_no_branch_of_the_author_moves`.
- Finding 3 (P3): fixed: the case runs a real failing module through `checked`.
