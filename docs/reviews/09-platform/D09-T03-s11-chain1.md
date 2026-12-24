## Plan review: astra (`gpt-6.3-astra` via `codex`)

- Writer: claude
- Writer model: claude-opus-5-6
- Run: 2026-12-23T11:28:27Z
- Candidate: 85fc95d6c2cd05f8923f026533f9a501c7f9f795
- Effort: medium
- Lenses: plan
- Lines: 8
- Digest: 34972ae21b096027

1. **P2.** The packaging mutation is never exercised (§11 lines 364, 366, 371). Path: A developer declares Desktop for a program linking `gpu`. Evidence: traced `tests/test_boundary.py:189-211`. Packaging runs before the mutation loop, which reruns only the build and restores `parts.json` before returning. Require an independent packaging mutation that proves the Desktop rejection disappears when its enforcement is disabled, while retaining the genuine executable and link receipt. Account for the separate overdeclaration refusal at `tools/app_build.py:347-350`.
2. **P2.** The packaging entry point can bypass verification without failing the proposed checkpoint (§11 lines 366-367). Path: A developer runs `tools/app_build.py` with a valid GPU build and an understated tier in `app.json`. Evidence: traced `tests/test_boundary.py:189-196` and `tools/app_build.py:447-457`. The fixture calls `verify_app_manifest` directly. Require an invocation through the actual command that independently rejects the understated manifest and accepts the correct one, without executing planted code.
3. **P3.** The build order describes existing work as missing (§11 lines 363-368). `parts.json:242-249` already declares tier 6, `tests/fixtures/boundary/CMakeLists.txt:20,27-28` already registers all three cases, and `tests/test_boundary.py:148-211` already exercises them. Rewrite the steps to retain and strengthen those cases. Specify `tiers.load_parts()[1]["gpu"] == 6` as the declaration assertion, since `tools/tiers.py` has no reporting CLI.

LENS plan: findings
HIGHEST: P2
PLAN: gaps
OVERALL: needs-attention

### Disposition of the plan review

All three are taken, and the section says them.

1. The packaging gets the same Desktop program and its link receipt twice: with the tier of the part it refuses, and with a lower tier in `parts.json` it takes it. The program then measures what it declares, so the refusal of a tier that is too high has no part in it.
2. `tests/test_apps.py` runs `tools/app_build.py` as a command on a program that was built right and whose `app.json` says too little. It refuses, and takes the right one. Nothing that is planted is run.
3. The build order says what is kept and what is held, not that it is missing.

## Round 1: astra (`gpt-6.3-astra` via `codex`)

- Writer: claude
- Writer model: claude-opus-5-6
- Run: 2026-12-23T11:46:26Z
- Candidate: 81a9cfed5bbed2c5d98548d79d60140b24955a3b
- Effort: medium
- Lenses: adversarial, integration, source-defect, consistency, quality, optimization
- Lines: 34
- Digest: 6d8f3a8c67440d43

## adversarial: needs-attention

1. **P1.** Forced Windows headers escape the source check. `tools/source_check.py:144-145,178-179`. Path: An application author adds `-include windows.h` to compiler options and uses Windows types without an explicit include directive. Evidence: ran `python3 -B -c` calling `understood()` with the pinned Clang, `-include windows.h` and `tests/fixtures/boundary/no_fault.c`, then `check()` with the resolved toolchain header in `read`. The compiler reported `{'no_fault.c', 'windows.h'}`, but the checker returned `([], 1)`. The forced header is excluded from the files inspected, and its name alone never triggers refusal. This violates boundary rule 4.

## integration: needs-attention

2. **P2.** Valid C++ raw strings become source-check failures. `tools/source_check.py:199-201`. Path: An application or dependency embeds example source containing `#include HEADER` inside a multiline raw string. Evidence: ran `python3 -B -c` with `Path.read_bytes` mocked to supply `auto example = R"doc(\n#include HEADER\n)doc";` to `source_check.check()` on a `.cpp` fixture. It reported line 2 as a computed header. The C11 preprocessing pass exposes text that the C++23 pass correctly recognises as string content. Combining both interpretations introduces a false rejection.

## source-defect: approve

No additional findings.

## consistency: approve

No findings.

## quality: needs-attention

3. **P3.** The packaging command assertion does not verify the part diagnostic. `tests/test_apps.py:1963-1969`. Remove the part explanation from the command's error output while retaining the measured-tier summary and the underlying function's exception. The command assertion still passes. The section requires both the effective tier and the responsible part to be named.

## optimization: approve

No measured target violation established.

The build and packaging fixtures were inspected statically. The read-only environment prevented running their temporary build and mutation sequence.

LENS adversarial: findings
LENS integration: findings
LENS source-defect: clean
LENS consistency: clean
LENS quality: findings
LENS optimization: clean
HIGHEST: P1
OVERALL: needs-attention

### Disposition of round 1

- Implemented: gap 1, a header of Windows that only an option of the compiler takes in is a fault with the name of the file that was compiled, in 3e3a697aa47ce5dc76ecf809fde6915fc90fb9b5 at tools/source_check.py:226; python3 -m unittest tests.test_apps.SourceCheck.test_a_header_of_windows_that_only_the_command_names_is_a_fault -> OK
- Implemented: gap 2, a file of C++ is read as C++ with trigraphs and without, never as C, in 3e3a697aa47ce5dc76ecf809fde6915fc90fb9b5 at tools/source_check.py:204; python3 -m unittest tests.test_apps.SourceCheck.test_a_line_in_a_raw_string_is_no_directive -> OK
- Implemented: gap 3, the answer of the command is held with the tier and the part, in 3e3a697aa47ce5dc76ecf809fde6915fc90fb9b5 at tests/test_apps.py:1984; python3 scripts/todo-graph.py validate -> valid, passed, and the test itself runs in the Build that stands before the stamp

## Completion review: astra (`gpt-6.3-astra` via `codex`)

- Writer: claude
- Writer model: claude-opus-5-6
- Run: 2026-12-23T11:56:01Z
- Candidate: dbe076c1070baad36ca07907a1e77de1b2d298e9
- Effort: low
- Lenses: plan-delivery, record
- Lines: 26
- Digest: 9e9f918eaf6dae33

## Part 1: Completeness

1. **present**. Desktop-tier GPU rejection at build time, including the responsible part and tier diagnostic. `tests/test_boundary.py:178-187`.
2. **present**. Independent packaging rejection using the refused executable, followed by acceptance when the part tier is lowered. `tests/test_boundary.py:190-200`.
3. **present**. Packaging command acceptance and rejection with an understated manifest, including both diagnostic details. `tests/test_apps.py:1974-1988`.
4. **present**. Correctly declared GPU program builds, passes import enforcement and passes packaging. `tests/test_boundary.py:187-198`, `tests/test_apps.py:2002-2012`.
5. **present**. GPU-part private-symbol refusal and rule-removal regression. `tests/test_boundary.py:149-153,179-187,211-215`.
6. **present**. Independent rule-removal coverage for the planted cases. `tests/test_boundary.py:201-260`.
7. **present**. Review dispositions distinguish completed targeted checks from pending Build verification. `docs/reviews/09-platform/D09-T03-s11.md:75-79`.

The assessment is static. I could not rerun the temporary build fixtures in the read-only environment. The candidate explicitly reserves final Build verification for the stamp.

## Part 2: Excellence

The strongest alternative within the scheduled lenses is ordinary executable import checking. The governing design explains why it misses runtime-resolved GPU requirements at `docs/specs/2026-11-27-sdk-as-platform-design.md:79-80`.

No shortfalls established under the two assigned lenses.

## Gap list

None.

LENS plan-delivery: clean
LENS record: clean
HIGHEST: none
COMPLETION: complete
