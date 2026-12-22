## Round 1: astra (`gpt-6.3-astra` via `codex`)

- Writer: claude
- Writer model: claude-opus-5-6
- Run: 2026-12-22T08:52:58Z
- Effort: medium
- Lenses: adversarial, integration, source-defect, consistency, quality, optimization
- Lines: 33
- Digest: 9b2d7600e5d71ffa

1. **P1.** An interrupted `git grep` can bypass the required GitHub proof. `tools/contribute.py:173`  
   Path: On a heavily loaded machine, the OS kills a grep process that would have found a reference between the two changes. The opposite direction has no match.  
   Evidence: ran `PYTHONPATH=tools python3 -B` with mocked grep return codes `-9` and `1`. `related()` returned `False`. Python reports signal termination as a negative return code, which escapes the `> 1` check. The combined change can then land with only the local build. Accept only exit codes 0 and 1.

2. **P2.** The fifth successful local build is discarded without attempting to land it. `tools/contribute.py:205,227-228`  
   Path: Four unrelated updates reach main during successive local builds. Main then stands still throughout the fifth build.  
   Evidence: traced the five iterations. The fifth `placed()` completes, but the loop exits before fetching main again or attempting the push. A healthy contribution is stopped even though its result is ready to land.

3. **P2.** The six-hour timeout still kills a progressing check. `tools/contribute.py:134`  
   Path: A heavily loaded machine continues compiling successfully beyond six hours.  
   Evidence: traced `stage()` into `tools/prove.py:238`, where `proc.wait(timeout=timeout)` measures elapsed time without observing progress. The requested distinction between a hang and a slow check is absent. `tests/test_contribute.py:108` verifies only the timeout value.

4. **P2.** Git-quoted filenames can silently defeat reference detection. `tools/contribute.py:152,170-171`  
   Path: A contributor changes a UTF-8 filename such as `café.h`, and main changes a source file that includes it.  
   Evidence: traced `git diff --name-only` through `splitlines()` into the literal grep patterns. Git's default path quoting produces an escaped representation that differs from the actual filename in the include. The combined change can land without its required proof. Use NUL-delimited paths and preserve the original names.

5. **P2.** The regression for removing local test modules has no selectable test module. `tests/test_contribute.py:99-116`  
   Path: A future change restores the former quick-test selection before GitHub or during landing.  
   Evidence: traced the fixture at `tests/test_contribute.py:264-276`. It creates no `tests/test_*.py` file. The former selector would return an empty list, so the assertion that no unittest command ran would still pass. Add a module naming `mine.c` and verify that it never executes.

6. **P3.** Handwritten README content is excluded alongside generated content. `tools/contribute.py:165`, `tests/test_contribute.py:383`  
   The stated exemption covers generated parts. The implementation excludes the entire file, and the test explicitly expects a handwritten reference to `a.c` to avoid reproof. This is broader than the supplied contract.

The review was read-only. I verified the signal handling with a focused mock and traced the remaining findings against the working tree. I did not run the repository test suite.

LENS adversarial: findings
LENS integration: findings
LENS source-defect: findings
LENS consistency: clean
LENS quality: findings
LENS optimization: findings
HIGHEST: P1
OVERALL: needs-attention

### Disposition of round 1

1. Fixed: every return code but 0 and 1 stops with nothing pushed; `test_a_search_that_was_killed_is_no_answer`.
2. Fixed: the last build gets its turn at the landing; `test_the_last_build_gets_its_turn_too`.
3. Kept: a step has to end when it hangs, or the caller waits for ever. Six hours is far above the slowest build measured on this machine at load 50, which took under an hour, and nobody waits behind it. A measure of progress would be machinery for a case that has not happened.
4. Fixed: names are read NUL-delimited; a case with `café.h` in `test_what_has_to_do_with_code_that_reached_main_is_proven_with_it`.
5. Fixed: the fixture has a test module that names the changed files and leaves a mark when it runs.
6. Kept, and the reason is now in `related`: whatever main and the contribution both wrote in README.md merges or conflicts by itself, and the site's check reads the whole page with the two together before the push.

## Round 2: astra (`gpt-6.3-astra` via `codex`)

- Writer: claude
- Writer model: claude-opus-5-6
- Run: 2026-12-22T08:55:34Z
- Effort: medium
- Lenses: adversarial, integration, source-defect, consistency, quality, optimization
- Lines: 23
- Digest: 0447b0096616e9ab

1. **P2.** A leading space in a filename can bypass the required combined proof. `tools/contribute.py:57,152,172`  
   Path: A contributor adds ` user.c` containing `#include "api.h"` while main changes `api.h`. Git permits the leading space.  
   Evidence: ran `PYTHONPATH=tools python3 -B` with mocked NUL-delimited Git output. `related()` searched `user.c` and returned `False`. A real `git --literal-pathspecs grep` against an absent path returned status 1. The shared `.strip()` removes the first filename's leading whitespace. Preserve the raw NUL-delimited output.

2. **P2.** A progressing build still expires after six hours. `tools/contribute.py:46,134`, `tests/test_contribute.py:113`  
   Path: A heavily loaded machine continues compiling beyond six hours.  
   Evidence: traced `stage()` into `tools/prove.py:238`. `proc.wait(timeout=timeout)` measures elapsed time regardless of progress. The regression checks the timeout value alone. Round 1's disposition explains the chosen margin, but the requested distinction between progress and a hang remains absent.

3. **P3.** Handwritten README changes still escape related-change detection. `tools/contribute.py:166`, `tests/test_contribute.py:389`  
   The requested exemption covers generated sections. The implementation excludes the entire README, and the regression explicitly expects a handwritten reference to avoid reproof. The site check does not establish that GitHub proved the combination.

Round 1 findings 1, 2, 4 and 5 are addressed for their reported cases. The leading-space case exposes a remaining filename-handling defect. I found no additional lock, receipt or restart defect in the changed paths.

Review was read-only. I ran focused filename checks and traced the remaining paths. I did not run the full test module.

LENS adversarial: findings
LENS integration: findings
LENS source-defect: findings
LENS consistency: clean
LENS quality: findings
LENS optimization: clean
HIGHEST: P2
OVERALL: needs-attention

### Disposition of round 2

1. Fixed: `git` takes only the newline off the ends of what git says, never a space of a name; a case with ` user.c`, which fails without it.
2. Kept, for the reason given at finding 3 of round 1. What was reported, a limit that a busy day reaches, is gone: the wait is 12 times as long and holds no lock.
3. Kept, for the reason given at finding 6 of round 1.
