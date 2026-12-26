---
schema_version: 1
id: parts-and-release
domain: 08-release
status: active
title: "TODO-01 -- Parts, Packaging and Release"
---

# TODO-01 -- Parts, Packaging and Release

> **Goal:** Programs are packaged, installed, updated and removed on Windows, the SDK is documented and versioned, and a first release exists.

> **Current state:** **Corrected 2026-11-24:** §8 and §9 have a start: `tools/site/build.py` makes the API reference from the headers with the pinned clang, refuses a public name without a comment and a guide example that does not build, and publishes `docs/guide/` at sdk.impossibleos.co on every push (`.github/workflows/pages.yml`, `tests/test_site.py`). Open there: thread and failure for each function, and the guide's chapters for parts that do not exist yet. Measured 2026-11-23 at `e06ab3a`. `tools/new_app.py` makes a program repository and `tools/app_build.py` builds it. 41 repositories carry an `app.json` (Heliograph among them) and nothing reads `opens`. There is no version, installer, API reference or release.

## Inputs

- `docs/specs/2026-11-23-interface-and-apps-design.md`: parts, `app.json`, and that the installer tool reads it on Windows.
- `tools/new_app.py`, `tools/app_build.py`, `tools/contribute.py`.
- -> XREF: D09 T01 §5 -- the `cxx` part is one more entry in `parts.json`, checked the same way
- -> XREF: D09 T02 §13 -- the one effective-tier calculation that `tools/app_build.py` calls
- -> XREF: D09 T05 §1 -- the stable external interface of the `draw` and `text` parts this section publishes

## Outcome

- A program built with the SDK installs, opens its file types, updates and leaves nothing behind.
- A stranger can write, build and package a program from the guide alone.

**Adjacency:** all=not-applicable (build tools and documents hold no user records; the installer keeps only what it needs to remove a program)

**Adjacency rationale:** What an installed program keeps is its own; the installer records only its own files.

## Implementation Order

| Order | Section | Deliverable | Depends On | Status |
| ----- | ------- | ----------- | ---------- | ------ |
| 1 | §1 | Parts for drawing, text and controls | D02 T01 §1, D05 T02 §22, D06 T01 §1 | [ ] |
| 2 | §2 | The `app.json` format | -- | [x] |
| 3 | §3 | Package builder | §2, D06 T01 §2 | [ ] |
| 4 | §4 | Installer | §3, D06 T01 §2 | [ ] |
| 5 | §5 | File types | §4, D07 T01 §15 | [ ] |
| 6 | §6 | Update and removal | §4, §5 | [ ] |
| 7 | §7 | Program template on Impossible UI | D05 T01 §30, D05 T03 §5, D07 T01 §14 | [ ] |
| 8 | §8 | API reference | §1 | [ ] |
| 9 | §9 | Programming guide | §7, §8 | [ ] |
| 10 | §10 | Versions and compatibility | §8 | [ ] |
| 11 | §11 | Whole-program proof | §6, §7, D05 T02 §22, D07 T01 §5, D07 T01 §7, D07 T01 §9, D07 T01 §12, D07 T01 §16, D07 T02 §7 | [ ] |
| 12 | §12 | Release archive | §9, §10, §11 | [ ] |
| 13 | §13 | First public release | §12 | [ ] |
| 14 | §14 | Shared Windows capture helper for WSL test runners | -- | [x] |
| 15 | §15 | Bound serialized supervisor error payload to PIPE_BUF | §14 | [ ] |
| 16 | §16 | Contributions land in a line, one proof each | -- | [x] |
| 17 | §17 | A full Build in 25 minutes | -- | [x] |
| 18 | §18 | The shares of a Build follow its measured times | §17 | [ ] |
| 19 | §19 | The cache lets old copies of the SDK go | -- | [x] |

## 1. Parts for drawing, text and controls

The OS imports one part at a commit without the rest.

**Phase:** 6
**Needs:** none
**Surface:** no

**Build order:**

1. Write `tools/check_parts.py` with its first item. Done when: the first item below passes.
2. Cover it in `tests/test_parts.py`. Done when: the checks fail on a planted fault.

- [ ] List `base`, `draw`, `text`, `ui`, `controls`, `dialogs` and the Windows layer in `parts.json`. Done when: `tools/check_parts.py` refuses an undeclared include. Cheaper substitute: one part.
- [ ] Build each alone with its declared parts in `tests/test_parts.py`. Done when: removing any other folder still builds it. Cheaper substitute: together.
- [ ] Copy one part and its needs to a folder in `tools/copy_part.py`. Done when: the copy builds and its tests pass alone. Cheaper substitute: a manual copy.
- [ ] Record licence notices per part in `parts.json`. Done when: each copied part carries its own. Cheaper substitute: one notice.
- [ ] Commit: `parts: drawing, text and controls`

**Test checkpoint:** `python3 tools/build.py` exits 0 and the new tests fail when their production change is reverted.

## 2. The `app.json` format

> **Started:** 2026-12-08 (commit bfbcaac)

One checked format for what every program says about itself.

**Phase:** 1
**Needs:** none
**Surface:** no

**Build order:**

1. Write `tools/app_json.py` with its first item. Done when: the first item below passes.
2. Cover it in `tests/test_apps.py`. Done when: the checks fail on a planted fault.

- [x] Write the rules in `docs/app-json.md` and `tools/app_json.py`: name, label, version, tier, `opens`, `needs`, icon, publisher. Done when: a table of 60 good and bad files is judged right. Cheaper substitute: a sample.
- [x] Check fixed copies of every kind of `app.json` in `tests/fixtures/apps/`. Done when: they pass or fail as listed, in a clone with nothing beside it. Cheaper substitute: the sibling folders.
- [x] Measure that the tier equals the program's imports in `tools/app_build.py`. Done when: a program above or below its tier is named. Cheaper substitute: trusting it.
- [x] Read `needs` as `tools/new_app.py` documents it, `id` and `what`, with an optional `fallback`, in `tools/app_json.py`. Done when: an existing declaration passes `tools/app_json.py`'s public loader unchanged and a wrong id is refused; the end-to-end `tools/package.py` assertion lands in §3 when `tools/package.py` is created. Cheaper substitute: a new format.
- [x] Let one `app.json` declare more than one program, each with its own name, entry executable and tier, as Recto ships `Recto.exe` and `recto-cli.exe` from one package (design record `docs/specs/2026-11-27-sdk-as-platform-design.md`), in `tools/app_json.py`. Done when: a two-program fixture in `tests/fixtures/apps/` passes, each program's tier is measured from its own executable, and a declaration naming a missing executable is refused. Cheaper substitute: one `app.json` per program.
- [x] Report on the programs of a named folder by `tools/app_json.py --all <folder>`, as a tool and not a test. Done when: each fault is named with file and field, and none changes this repository's result. Cheaper substitute: a build step.
- [x] Commit: `tools: the app.json format`

**Test checkpoint:** `python3 tools/build.py` exits 0 and the new tests fail when their production change is reverted.

> **Verified:** 2026-12-08 | §2 | 732545eed894a15e095ac886b23d4bca5414feba
> **Review:** `docs/reviews/d08-t01-s2.json`

## 3. Package builder

One installable file from a built program.

**Phase:** 6
**Needs:** windows-host
**Surface:** no

**Build order:**

1. Write `tools/package.py` with its first item. Done when: the first item below passes.
2. Cover it in `tests/test_ui.py`. Done when: the checks fail on a planted fault.

- [ ] Collect the program, its icon, licences and `app.json` in `tools/package.py`, preserving existing `needs` declarations from §2 unchanged. Done when: the same inputs give the same bytes and a fixture carrying an existing `needs` declaration passes `tools/package.py` unchanged. Cheaper substitute: a folder.
- [ ] Compress through the SDK's own deflate in `tools/package.py`. Done when: the package opens in Windows as a ZIP after its header. Cheaper substitute: uncompressed.
- [ ] Refuse a program that fails its import check, tests or version in `tools/package.py`. Done when: each planted fault stops it. Cheaper substitute: a warning.
- [ ] Refuse a tier-valid executable marked as a test-only build (`.imtest` section, such as `test-host.exe` from `D09 T02 §1`) in `tools/package.py` using the shared `tools/check_imports.py` check. Done when: `tools/package.py` rejects it by filename and marker reason and produces no package. Cheaper substitute: relying on output directory names.
- [ ] Sign when a certificate is configured, and say so when none is, in `tools/package.py`. Done when: both paths are tested with a test certificate. Cheaper substitute: always unsigned and silent.
- [ ] Commit: `tools: the package builder`

**Test checkpoint:** `python3 tools/build.py` exits 0 and the new tests fail when their production change is reverted.

## 4. Installer

Installs for the current user without administrator rights.

**Phase:** 6
**Needs:** windows-host, display-session
**Surface:** yes
**Fidelity:** the content dialog of `todo/05-controls/TODO-01-controls.md` §15; its state matrix rows are the reference.
**Job:** the user installs a program in one step.
**Treatment:** WinUI's own states, sizes, timings and focus visual; Selawik or Segoe text in the same rectangle.
**Chrome:** a content dialog of its own.

**Build order:**

1. Write `tools/installer/main.c` with its first item. Done when: the first item below passes.
2. Cover it in `tests/test_ui.py`. Done when: the checks fail on a planted fault.

- [ ] Write the setup program in `tools/installer/main.c` with its own list `abi/installer.json`, since it is for Windows only. Done when: a function outside the list fails its build. Cheaper substitute: an unchecked program.
- [ ] Copy to a new version folder and switch in one step in `tools/installer/install.c`. Done when: killing it at any moment leaves the old or the new program whole. Cheaper substitute: overwriting.
- [ ] Refuse a damaged or changed package in `tools/installer/install.c`. Done when: every flipped byte is refused before anything is written. Cheaper substitute: at the first use.
- [ ] Check the signature and its publisher before anything is written in `tools/installer/trust.c`. Done when: a wrong, removed or foreign signature on a signed program is refused. Cheaper substitute: a checksum.
- [ ] Say plainly that an unsigned package has no known publisher, and refuse one as the update of a signed program, in `tools/installer/trust.c`. Done when: both are tested. Cheaper substitute: installing silently.
- [ ] Refuse paths that leave the program's folder in `tools/installer/install.c`. Done when: a table of 40 hostile names writes nothing. Cheaper substitute: trusting names.
- [ ] Add Start entries and the Windows list of installed programs in `tools/installer/register.c`. Done when: both show name, version, icon and publisher. Cheaper substitute: files only.
- [ ] Show progress and errors with Impossible UI, and run without a window on request, in `tools/installer/main.c`. Done when: both ways give the same result and code. Cheaper substitute: a console.
- [ ] Commit: `installer: install`

**Test checkpoint:** `python3 tools/build.py` exits 0 and the new tests fail when their production change is reverted.

## 5. File types

The types a program says it opens.

**Phase:** 6
**Needs:** windows-host, display-session
**Surface:** no

**Build order:**

1. Write `tools/installer/register.c` with its first item. Done when: the first item below passes.
2. Cover it in `tests/test_installer.py`. Done when: the checks fail on a planted fault.

- [ ] Register each type of `opens` for the user in `tools/installer/register.c`. Done when: the program is in Open With for each and no default is taken. Cheaper substitute: changing defaults.
- [ ] Give each type its icon and name in `tools/installer/register.c`. Done when: Explorer shows them. Cheaper substitute: the program's icon.
- [ ] Open the file through the running copy in `tests/test_installer.py`. Done when: a double click opens the file once. Cheaper substitute: a second copy.
- [ ] Leave other programs' entries as they were in `tools/installer/register.c`. Done when: a snapshot before and after differs only by ours. Cheaper substitute: a rewrite.
- [ ] Commit: `installer: file types`

**Test checkpoint:** `python3 tools/build.py` exits 0 and the new tests fail when their production change is reverted.

## 6. Update and removal

A newer version replaces the old; removal leaves nothing.

**Phase:** 6
**Needs:** windows-host, display-session
**Surface:** no

**Build order:**

1. Write `tools/installer/update.c` with its first item. Done when: the first item below passes.
2. Cover it in `tests/test_ui.py`. Done when: the checks fail on a planted fault.

- [ ] Replace a running program after it closes in `tools/installer/update.c`. Done when: the open window goes on and the next start is new. Cheaper substitute: a forced stop.
- [ ] Keep the user's files and settings in `tools/installer/update.c`. Done when: they are equal before and after. Cheaper substitute: a fresh start.
- [ ] Return to the old version when the new one does not start in `tools/installer/update.c`. Done when: a planted broken version is undone. Cheaper substitute: leaving it.
- [ ] Refuse an older version unless asked in `tools/installer/update.c`. Done when: the refusal is named. Cheaper substitute: installing it.
- [ ] Remove files, entries and types, and ask about the user's data, in `tools/installer/remove.c`. Done when: a snapshot before installing equals the one after removing. Cheaper substitute: leaving entries.
- [ ] Commit: `installer: update and removal`

**Test checkpoint:** `python3 tools/build.py` exits 0 and the new tests fail when their production change is reverted.

## 7. Program template on Impossible UI

`tools/new_app.py` starts a program with the look and parts of the others.

**Phase:** 6
**Needs:** windows-host, display-session
**Surface:** no
**Requested-by:** `impossible/main` (`1797448269324382-71e767`, operator permanent rule 2026-12-16: one owner for interface symbols in the guide, `tools/new_app.py`, and `tools/app_build.py`; Impossible repositories only)

**Build order:**

1. Write `tools/new_app.py` with its first item. Done when: the first item below passes.
2. Cover it in `tests/test_new_app.py`. Done when: the checks fail on a planted fault.

- [ ] Write a window with title bar, menu, settings page and about box in `tools/new_app.py`. Done when: a new program builds, passes its tests and follows the theme. Cheaper substitute: a blank window.
- [ ] Include open, save, recent files and unsaved-changes questions for document programs in `tools/new_app.py`. Done when: the template's script loses no text. Cheaper substitute: a note.
- [ ] Add tests that run without Windows through the fakes in `tools/new_app.py`. Done when: they run in WSL alone. Cheaper substitute: Windows only.
- [ ] Document the permanent one-owner interface-symbols rule (`1797448269324382-71e767`: Impossible SDK owns Impossible Symbols, Iodine carries approved glyphs, programs never ship own symbol drawings or PUA look-alikes, plus steps to request a missing symbol and hand over an operator design) in `docs/guide/own-program.md` (or `icons/README.md`), have `tools/new_app.py` emit the one-line rule in every new program's `AGENTS.md` and assign its own Heliograph lane `impossible/<name>` (not `apps`), and make `tools/app_build.py` refuse any program whose `src/` names a Private Use code point (`U+E000` to `U+F8FF`), `Segoe Fluent Icons`, or `Segoe MDL2 Assets` (telling the author to ask `impossible/apps`), tested both ways in `tests/test_new_app.py` / `tests/test_apps.py` (Impossible repos only, never Conclave SDK kits). Done when: the guide, template, and build refusal pass both positive and negative tests. Cheaper substitute: prose-only rule without build enforcement.
- [ ] Prove it in `tests/test_new_app.py`. Done when: each kind of program is made, built and run. Cheaper substitute: one kind.
- [ ] Commit: `tools: the program template`

**Test checkpoint:** `python3 tools/build.py` exits 0 and the new tests fail when their production change is reverted.

## 8. API reference

Every public name explained, from the headers.

**Phase:** 6
**Needs:** none
**Surface:** no

**Build order:**

1. Write `tools/api_docs.py` with its first item. Done when: the first item below passes.
2. Cover it in `tests/test_site.py`. Done when: the checks fail on a planted fault.

- [ ] Read the headers with the pinned clang in `tools/site/headers.py`. Done when: every public type, function and value is in the site's reference, new headers of `include/` and `ui/` included. Cheaper substitute: by hand.
- [ ] Refuse a public name without a comment in `tests/test_site.py`. Done when: a planted bare function fails. Cheaper substitute: a warning.
- [ ] State tier, thread and failure for each function in `include/impossible/`. Done when: the check names one that does not. Cheaper substitute: prose.
- [ ] Build each example in the reference in `tools/site/build.py`. Done when: a planted wrong example fails. Cheaper substitute: unbuilt text.
- [ ] Commit: `docs: API reference`

**Test checkpoint:** `python3 tools/build.py` exits 0 and the new tests fail when their production change is reverted.

## 9. Programming guide

From nothing to an installed program.

**Phase:** 6
**Needs:** windows-host
**Surface:** no

**Build order:**

1. Write `tools/guide_check.py` with its first item. Done when: the first item below passes.
2. Cover it in `tests/test_site.py`. Done when: the checks fail on a planted fault.

- [ ] Write the guide in `docs/guide/`: first window, layout, controls, commands, text, files, settings, threads, printing, packaging. Done when: each chapter's program builds and runs in `tests/test_site.py`. Cheaper substitute: an outline.
- [ ] Write the rules for keyboard, screen reader, contrast, scale and right-to-left in `docs/guide/`. Done when: each rule names its check. Cheaper substitute: advice.
- [ ] Refresh `README.md` and its status table from the stamped sections. Done when: the table test fails when it disagrees with the plan. Cheaper substitute: by memory.
- [ ] Follow the guide in a clean machine image in `tools/guide_check.py`. Done when: it ends with an installed program. Cheaper substitute: reading it.
- [ ] Commit: `docs: the programming guide`

**Test checkpoint:** `python3 tools/build.py` exits 0 and the new tests fail when their production change is reverted.

## 10. Versions and compatibility

A version that means something.

**Phase:** 6
**Needs:** none
**Surface:** no

**Build order:**

1. Write `tools/api_diff.py` with its first item. Done when: the first item below passes.
2. Cover it in `tests/test_ui.py`. Done when: the checks fail on a planted fault.

- [ ] Keep one version in `VERSION` and build it in. Done when: `im_version()` and the package agree. Cheaper substitute: several places.
- [ ] Compare the public API with the last release in `tools/api_diff.py`. Done when: a removed or changed name without a major version fails. Cheaper substitute: review.
- [ ] Build the fixture programs of `tests/fixtures/apps/`, and on request the programs named with their revisions in a file, by `tools/check_apps.py`. Done when: a clone with nothing beside it passes, and a program that breaks is named. Cheaper substitute: the folders beside it.
- [ ] Write `CHANGELOG.md` entries per change that a program can see. Done when: the check refuses an API change without one. Cheaper substitute: commit titles.
- [ ] Commit: `release: versions and compatibility`

**Test checkpoint:** `python3 tools/build.py` exits 0 and the new tests fail when their production change is reverted.

## 11. Whole-program proof

One program that uses everything, as a user would.

**Phase:** 6
**Needs:** windows-host, display-session
**Surface:** no

**Build order:**

1. Write `samples/notes/` with its first item. Done when: the first item below passes.
2. Cover it in `tests/test_whole.py`. Done when: the checks fail on a planted fault.

- [ ] Write a notes program with text, lists, tabs, settings, search, pictures and sound in `samples/notes/`. Done when: it works by pointer, keyboard, touch and screen reader alone. Cheaper substitute: the gallery.
- [ ] Run it for an hour of random use in `tools/soak.py`. Done when: memory, handles and windows return to the start. Cheaper substitute: a minute.
- [ ] Package, install, open a file, print, update and remove it in `tests/test_whole.py`. Done when: each step reads back its result. Cheaper substitute: by hand.
- [ ] Compile its portable part with the OS flags in `tests/test_whole.py`. Done when: no undefined symbol beyond the four memory routines. Cheaper substitute: Windows only.
- [ ] Find no item of any `docs/os-roadmap/` file without an answer by `tools/check_roadmap.py --all`. Done when: it exits 0. Cheaper substitute: the graphics files.
- [ ] Commit: `release: the whole-program proof`

**Test checkpoint:** `python3 tools/build.py` exits 0 and the new tests fail when their production change is reverted.

## 12. Release archive

Everything a release needs, built by one command.

**Phase:** 6
**Needs:** windows-host
**Surface:** no
**Requested-by:** `impossible/main` (`1796808598314900-26dcb5`, importable SDK release with finished interface engine ahead of Isotone and Office)

**Build order:**

1. Write `tools/release.py` with its first item. Done when: the first item below passes.
2. Cover it in `tests/test_release.py`. Done when: the checks fail on a planted fault.

- [ ] Build the archive of headers, sources, libraries, tools, guide and notices in `tools/release.py`. Done when: two machines give equal bytes. Cheaper substitute: a ZIP by hand.
- [ ] Refuse a dirty tree, a failing test or a wrong version in `tools/release.py`. Done when: each planted fault stops the build. Cheaper substitute: a warning.
- [ ] Refuse to mark an archive for publication while any section of phases 1 to 6 but this one is open, in `tools/release.py --publishable`. Done when: an open section is named, and building for the proof below still works. Cheaper substitute: one switch for both.
- [ ] Write hashes and a list of contents in `tools/release.py`. Done when: `tools/release.py --check` verifies them. Cheaper substitute: none.
- [ ] Build a program from the archive alone in `tests/test_release.py`. Done when: it runs on Windows. Cheaper substitute: from the repository.
- [ ] Commit: `release: the archive`

**Test checkpoint:** `python3 tools/build.py` exits 0 and the new tests fail when their production change is reverted.

## 13. First public release

The run publishes this release itself: "Yes, publish it" (operator, 2026-12-22 20:40, through the Watcher), on the condition they were shown, that every section before it is done and all checks pass. It stays the last row of the plan. Until that day publishing was the owner's step (2026-11-23).

**Phase:** 99
**Needs:** none
**Surface:** no

**Build order:**

1. Write `tools/release.py` with its first item. Done when: the first item below passes.
2. Cover it in `tests/test_ui.py`. Done when: the checks fail on a planted fault.

- [ ] Hold the condition of 2026-12-22 before publishing, with `python3 scripts/todo-graph.py query stats` and the Build of the released commit. Done when: every other row of the plan is verified or withdrawn, and all jobs of that Build are green, `live` included. Cheaper substitute: the rows of phases 1 to 6 alone.
- [ ] Publish the archive of `tools/release.py` with its notes on GitHub. Done when: the download's hash equals the archive's. Cheaper substitute: a draft.
- [ ] Build `samples/notes/` from the published archive on a clean machine. Done when: it runs, and `README.md` names the version. Cheaper substitute: trusting the upload.
- [ ] Tell the Watcher that the release is out, with its address, version and hash, in Heliograph. Done when: the message is sent. Cheaper substitute: a line in the run file.
- [ ] Commit: `release: first public release`

**Test checkpoint:** `python3 tools/build.py` exits 0 and the new tests fail when their production change is reverted.

## 14. Shared Windows capture helper for WSL test runners

> **Started:** 2026-12-19T13:32Z

**Corrected 2026-12-19:** re-planned with `todo-graph.py replan`; the build first began at 2026-12-19T12:22Z; its review chain is kept as `docs/reviews/08-release/D08-T01-s14-chain1.md`.

Provide a shared Python helper in `tools/windows_capture.py` for launching trusted Windows test executables from WSL (or directly on Windows) with Windows output path conversion, bounded timeouts, private-desktop isolation via `tools/private_desktop.py`, and full descendant process-tree teardown on normal exit, timeout, and cancellation, replacing duplicated helpers in `Calculator/tools/windows_capture.py` and `Minesweeper/tools/check_native.py`.

**Requested-by:** impossible/minesweeper 1797475040106357-87e490
**Phase:** 6
**Needs:** windows-host
**Surface:** no
**Threat model:** Platforms: WSL2 Linux (Python 3.10+) launching Windows 10/11 x64 executables via `tools/private_desktop.py` (`find_windows_python`: `WINDOWS_PYTHON` -> `python.exe` -> `py.exe -3` -> `/mnt/c/Windows/py.exe -3`, validated as Python 3.10+) and native Windows (Python 3.10+ on `windows-latest` CI and local PC), plus POSIX `run_tree` for Linux/native helper scripts; zero hardcoded user paths, zero `shell=True`, and private invisible desktop isolation by default via the single containment owner `tools/private_desktop.py` (`force_private=True`) so test windows never flash on the operator's screen or steal focus. Process-tree and cancellation hazards: orphaned grandchild processes that outlive a timed-out or abruptly cancelled (`SIGKILL`) test runner, handled on Windows by `tools/private_desktop.py`'s atomic `CREATE_SUSPENDED` + `AssignProcessToJobObject` (`JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`) before resuming the target plus stdin-EOF / owner-socket death teardown, and on Linux/POSIX by `start_new_session=True`, `os.killpg(pid, SIGKILL)` in `finally`, `PR_SET_PDEATHSIG`, and a per-run `--_linux-pgid-guard` guardian that `SIGKILL`s the entire child process group even if the runner itself receives `SIGKILL`; bounded output draining (`max_output_bytes`, default 4 MiB) prevents stderr floods from exhausting memory or hanging on inherited pipe EOF. Path, exit-code, and input hazards: WSL paths (including not-yet-existing output files inside an existing parent directory, spaces, and relative paths) converted via `wslpath -w` (passing already-Windows `C:\...` and UNC `\\...` paths through untouched), rejecting empty/NUL-containing paths and non-finite/non-positive timeouts cleanly with `ValueError`, lossless exit-code transport via `--exit-code-file` + `--timeout-marker` (with POSIX CLI mapping of non-zero `rc & 0xFF == 0` such as `256` to `1` and optional `--exit-code-file`), and override-only `env` forwarding across WSL interop via `WSLENV` without leaking unrelated host variables.

**Corrected 2026-12-19 (plan review):** Folds all 7 Astra plan-review findings (`docs/reviews/08-release/D08-T01-s14.md`) and all 6 `plan-advice.sh` findings: (1) drop the duplicated `--_win-worker` sidecar and second Job Object in `tools/windows_capture.py` and make `tools/windows_capture.py` a clean wrapper over the single containment layer in `tools/private_desktop.py` (`force_private=True` by default); (2) fix the four owning-layer gaps directly in `tools/private_desktop.py`: interpreter discovery (`find_windows_python` checking `WINDOWS_PYTHON` -> `python.exe` -> `py.exe -3` -> `/mnt/c/Windows/py.exe -3`, raising `FileNotFoundError` when absent), explicit `env` override-only forwarding via `WSLENV` in `run()` (preserving existing `WSLENV` direction flags and keeping unrelated host variables private), unambiguous exit-code transport via `--exit-code-file` alongside `--timeout-marker` so genuine exit codes `0`, `124`, `125`, and `256` (avoiding WSL 256->0 truncation) are never misreported as `0` or `TimeoutExpired`, and POSIX normal-exit `os.killpg` in `finally` plus Linux `PR_SET_PDEATHSIG(SIGKILL)` and concurrent bounded output draining (`max_output_bytes`, default 4 MiB) so flooding children never exhaust memory or hang on inherited pipe EOF; (3) add `capture_temp_dir()` in `tools/windows_capture.py` returning a Windows-local scratch directory (avoiding `\\wsl.localhost\...` UNC path failures for atomic SDK publication) alongside `to_windows_path`, `find_windows_python`, `run_windows_capture`, `run_tree`, and CLI; (4) test finite positive timeout validation (`0`, negative, `NaN`, `inf` -> `ValueError`), exact exit codes `0`/`124`/`125`/`256` and genuine timeout, bounded stderr flood, POSIX normal-exit and abrupt-parent-`SIGKILL` teardown, independent planted-fault mutations for POSIX `killpg` and Windows containment, and a recorded WSL run with zero skips proving real private-desktop identity, explicit env isolation, and capture output in `capture_temp_dir()`.

**Build order:**

1. Write `tools/windows_capture.py` as a clean wrapper over the single containment owner `tools/private_desktop.py`, exporting `to_windows_path`, `find_windows_python`, `capture_temp_dir`, `run_windows_capture`, `run_tree`, and the CLI (`--exit-code-file`, non-zero 8-bit truncation guard), with `force_private=True` by default, atomic Job Object containment + stdin-EOF teardown on Windows, lossless exit-code transport distinguishing genuine exit `124` from timeout, and `--_linux-pgid-guard` grandchild teardown on POSIX. Done when: `tools/windows_capture.py` imports cleanly on Linux, WSL, and Windows and runs trusted Windows capture executables without flashing windows or leaking descendants.
2. Add `tests/test_windows_capture.py` covering path conversion (WSL, Windows, UNC, spaces, non-existent leaf, invalid NUL/empty), timeout enforcement, cancellation/parent-EOF teardown, and a real descendant-teardown regression (spawning a grandchild process that stays alive past parent exit/timeout and proving zero surviving descendants after teardown, plus a planted-fault mutation disabling teardown that fails the test). Done when: `python3 -m unittest tests.test_windows_capture -v` passes on Linux/WSL and Windows CI.

- [x] Implement `tools/windows_capture.py` with WSL-to-Windows output path conversion, bounded timeout, private-desktop execution via `tools/private_desktop.py`, and full descendant process-tree teardown on exit, timeout, and cancellation. Done when: Calculator and Minesweeper can import one SDK helper instead of duplicating process-tree and path-conversion logic. Cheaper substitute: per-app copies.
- [x] Add `tests/test_windows_capture.py` covering path conversion, timeout termination, cancellation teardown, and descendant teardown (confirming no grandchild survives teardown, and failing when descendant cleanup is disabled). Done when: tests pass and a planted unkilled child fails the test. Cheaper substitute: happy-path launch only.
- [x] Commit: `tools: shared Windows capture helper for WSL test runners`

**Test checkpoint:** `python3 -m unittest tests.test_windows_capture -v` and `build.yml` exit 0, and the helper's teardown test fails when descendant cleanup is disabled.

> **Verified:** 2026-12-19 | §14 | d8e4627ee8c4de561f943a44b17e70b6a533fea2
> **Review:** `docs/reviews/d08-t01-s14.json`

## 15. Bound serialized supervisor error payload to PIPE_BUF

Follow-up P3 from `D08 T01 §14` (`docs/reviews/08-release/D08-T01-s14.md`): bound the serialized UTF-8/ASCII JSON byte length of `--_linux-pgid-exec` launch-error status payloads in `tools/private_desktop.py` to `<= 4096` bytes even when paths contain supplementary Unicode characters that `json.dumps()` escapes into 12 ASCII bytes each, and add a regression in `tests/test_windows_capture.py`.

**Phase:** 6
**Needs:** none
**Surface:** no

**Build order:**

1. Bound the serialized JSON payload byte length in `tools/private_desktop.py` `--_linux-pgid-exec` error reporting to `<= 4096` bytes and add a 512-emoji path regression in `tests/test_windows_capture.py`. Done when: launching a missing executable whose path contains 512 supplementary Unicode characters returns `OSError` immediately rather than blocking on the status pipe.

- [ ] Bound serialized JSON status payload bytes to `<= 4096` in `tools/private_desktop.py` and add regression in `tests/test_windows_capture.py`. Done when: 512-emoji missing path returns `OSError` without blocking. Cheaper substitute: character-count truncation only.
- [ ] Commit: `tools: bound supervisor JSON status payload bytes`

**Test checkpoint:** `python3 -m unittest tests.test_windows_capture -v` exits 0.

## 16. Contributions land in a line, one proof each

Contributions that have to do with each other overtake each other in `tools/contribute.py finish`: whoever lands first sends all the others back to a new proof of about 80 minutes. On 2026-12-24 three of them waited 5 to 13 hours, one with three green proofs behind it. A second cause makes it worse: `related()` compares bare file names, so a document that says `README.md` or `index.json` has to do with every file of that name.

**Requested-by:** impossible/watcher 1798106552311997-9fd09b, blocked since 2026-12-24

**Phase:** 1
**Needs:** none
**Surface:** no

**Threat model:** The finishes of several programs run at the same time on one Linux machine, each as a process of its own that can be stopped at any moment and started again; they share the git folder of the SDK and one short lock. Main also gets commits that no finish makes. A contribution must never bring another one to main that was not proven and landed by its own finish, never wait without end for one that is gone, and never be told of a failure that the other one brought. GitHub may not answer; no answer is no proof.

**Build order:**

1. Give each finish a place in the line, kept in its own git folder. Done when: a finish that is started again finds its place and the same proof.
2. Put a contribution on top of the last one in the line that it has to do with, wait until that one landed, and prove it again without it only when that one failed or is gone. Done when: two related ones land from one proof each.
3. Compare paths, and bare names only where one file has the name. Done when: a shared general name relates nothing.

- [x] Keep the line in `tools/contribute.py`: each finish writes what it is proving, on what it stands and since when, and holds a lock while it runs. Done when: `tests/test_contribute.py` stops a finish, starts it again, and it waits for the same proof on the same base; and one whose place cannot be read never goes on with a proof that stands on another contribution. Cheaper substitute: a list in memory.
- [x] Place a contribution on the last related one in the line in `tools/contribute.py`, looking again under the lock before it takes its place. Done when: a test with two related contributions at once ends in one proof each and both on main, in order. Cheaper substitute: a wait until the first has landed.
- [x] Wait for the one below, and take the contribution off it when it failed, was placed again or stopped for ten minutes. Done when: tests show that nothing of a failed one reaches main, that the second lands after a proof without it, that a failure together is told, in what is printed too, only once the one below has landed; that the ten minutes count on when the one that waits is started again; and that three in a line, as processes of their own with the first one killed, end with the other two on main and nothing of the first. No fetch holds the lock. Cheaper substitute: an endless wait.
- [x] Compare whole paths in `related()`, and bare names only where the repository has one file of that name. Done when: a test with a shared `README.md` or `index.json` relates nothing, and one with a unique name still does. Cheaper substitute: a list of names to leave out.
- [x] Print the line with `python3 tools/contribute.py waiting`, and end with 1 when the commits here that main lacks have to do with one in it, so that a run holds its push back. It ends with 2 when it cannot tell. Done when: a test of the command sees all three answers. Cheaper substitute: a message to a person.
- [x] Say it in `docs/guide/adding.md` and the help of the tool. Done when: both say how the line works, and the guide how to see that a push would send one back. The rule of when the SDK's own run pushes stays the operator's (`docs/unattended-prompt.md`), and a line for it is proposed in the run file. Cheaper substitute: the help text alone.
- [x] Commit: `tools: contributions land in a line, one proof each`

**Test checkpoint:** `python3 -m unittest tests.test_contribute` exits 0 on Linux, and each new test fails without the line.

> **Verified:** 2026-12-24 | §16 | 09255d2a0a56d4abf48737e05f347d801160aa32
> **Review:** `docs/reviews/d08-t01-s16.json`

## 17. A full Build in 25 minutes

> **Started:** 2026-12-26T00:10Z

**Corrected 2026-12-26:** re-planned with `todo-graph.py replan`; the build first began at 2026-12-24T13:52Z; its review chain is kept as `docs/reviews/08-release/D08-T01-s17-chain1.md`. The item that deals the classes asked for shards that take equally long within a quarter. No deal can promise that: the machines that GitHub gives one Build took 62 to 117 s for the same 467 files on Windows and 34 to 60 s on Linux, and nobody can choose them. In Build 51865912071 the longest of the five Windows shards took 1.65 times the shortest, and 1.14 times once each is divided by the time in which its machine compiled those files. The item now asks for what the deal decides, and the 25 minutes of every job stay the promise of the section. **Corrected 2026-12-26:** Builds 51868944289, 51877828000 and 51880559986 had one to three jobs each of 1,500 to 1,691 s, with nothing left over for a slow machine. Since `8dba27cf6` Windows has six shards, Linux three and `live` four parts, and the numbers stand in `scripts/build_scope.py`.

A full `Build` takes 40 to 100 minutes on each of seven machines, and all repositories of the family share one limit on machines. On 2026-12-24 about 60 of them started in 19 hours, 11 told of a failure only after 67 to 151 minutes, and Calculator, Heliograph, Sounds, Minesweeper and Screensavers waited for a machine.

**Requested-by:** cadence/oliver-grant 1798119206713281-18af3d, blocked since 2026-12-24

**Phase:** 1
**Needs:** none
**Surface:** no

**Threat model:** The Build is what proves a contribution before it reaches main, so a faster one that proves less is worse than a slow one. Tests that run beside each other share the machine, the build folder, the desktop and the clock: one that measures time or needs the real window must never see another. A Build of `main` is never cancelled by a newer one, since the next commit is not proof of this one.

**Build order:**

1. Measure where the time goes for each step, module and test on both systems. Done when: the numbers of before are in the review file.
2. Take out what is built again and gives the same files. Done when: every planted fault is still refused by the same words.
3. Run modules beside each other where they share nothing, and deal the shards by measured seconds. Done when: each shard ends in 25 minutes.

- [x] End the older Build of a contribution or a pull request when a newer commit comes, and none of `main`, also none that waits: `.github/workflows/build.yml`, and `tools/contribute.py`, whose branches carry the commit in their name. Done when: a test reads the rule of the workflow, one of `finish` sees the older run of the same folder ended and its branch gone, also a run that GitHub lists late and one that could not be ended the first time, and three pushes to `main` in a row each keep a group of their own. Cheaper substitute: cancelling by hand.
- [x] Check the headers of an SDK once for each content in `tools/header_check.py`: `tools/header_answers.py` keeps a pass under a digest of the header, all that it includes, its include folders, the rules and the compiler. Done when: a second build of a program on the same SDK starts no compiler for headers; a changed header, manifest, rule or compiler, a check that failed, half an answer and a folder that cannot be written each lead to a fresh check; and a build of a program verifies the toolchain once. Cheaper substitute: a flag that leaves the check out.
- [x] Build once for each module what its tests share, in the modules that measuring names (`tests/test_apps.py`, `tests/test_site.py`, `tests/test_new_app.py`, `tests/test_seed.py`, `tests/test_windows_host.py`). Done when: each planted fault builds again only what it touches, every fault is still refused, and the seconds of before and after stand beside each other. Cheaper substitute: leaving out a planted fault.
- [x] Shorten `test_time_from_input_to_picture` in `tests/test_program_limits.py` without a weaker rule. Done when: each planted wait is measured at its whole length, which the old test did not ask, the plain window is still measured with 40 answers for each input, and the log of a Windows Build shows that both classes ran. Cheaper substitute: a wider limit.
- [x] Run the classes of a shard beside each other in `tools/run_tests.py`, as many as `tools/workers.py` allows (two in the queue of a PC, one for each processor on a hosted runner), and alone, after them, those that measure time or need the desktop or the clipboard. Done when: a test starts classes that write when they ran, sees some overlap, never more than allowed, and none beside an `alone` one; every listed test runs once and one that never ran fails the shard; a failing class fails it and its output is whole; one that hangs is ended with what it started. Cheaper substitute: more shards.
- [x] Deal the modules to the shards by the seconds of real Builds in `tools/run_tests.py`, each set to the speed of the machine that it was measured on, and start the quick ones first. Done when: `--times` reads that speed from the log by how long the machine compiled the SDK, takes the middle one of several Builds, and refuses a log without it or without the times of any shard or live part, which leaves the old weights as they are; by those seconds, over every class that the tests hold and not only the known ones, the longest shard of each system is at most a tenth longer than the shortest; the review file holds, for a Build that was dealt this way, the time of each shard and of the same compile beside it; and the weights name the runs that they come from. Cheaper substitute: a count of tests.
- [x] Prove it on GitHub. Done when: in one green full Build each of its jobs, the three `live` parts among them, takes 25 minutes or less from its start to its end, with its run number, each time and the numbers of before in the review file; the wait for a machine stands apart. Cheaper substitute: a time of this machine. **Corrected 2026-12-26:** there are four `live` parts since `8dba27cf6`, and each of them is held to the same time.
- [x] Commit: `tools: a full Build in 25 minutes`

**Test checkpoint:** `python3 -m unittest tests.test_run_tests tests.test_prove tests.test_contribute tests.test_site` and the modules that changed exit 0 on Linux and on Windows, and a full Build on GitHub is green, each of its jobs in 25 minutes or less from its own start to its own end.

> **Verified:** 2026-12-26 | §17 | 7049545c4ae4980d5a84bc4ca4899d49a0abc8a2
> **Review:** `docs/reviews/d08-t01-s17.json`

## 18. The shares of a Build follow its measured times

Follow-up P3 from `D08 T01 §17` (`docs/reviews/08-release/D08-T01-s17.md`, gap 6): `tests/times.json` deals the test classes to the machines of a Build, and somebody has to run `python3 tools/run_tests.py --times <run>` to renew it. A class that has grown makes one machine take longer than the rest until then.

**Phase:** 6
**Needs:** none
**Surface:** no

**Build order:**

1. Say in the summary of a full Build how far its machines were apart, in `tools/run_tests.py`. Done when: a planted class of ten times its recorded time is named with both numbers.
2. Renew `tests/times.json` with the commit that a contribution makes, in `tools/contribute.py`. Done when: the file that lands holds the times of the last green full Build.

- [ ] Name in the summary of a full Build each class whose time is more than twice, or less than half, of the one in `tests/times.json`, in `tools/run_tests.py`. Done when: a planted log with such a class names it with both times, and one without names nothing. Cheaper substitute: look at the shares by hand.
- [ ] Count a class that `tests/times.json` does not know as 10 seconds also beside known ones of its module, in `parts` of `tools/run_tests.py`, after the log names every class with its time, those under half a second too (review of `D08 T01 §17`, round 1, finding 6). Done when: a known class of 5 seconds with three unknown ones counts 35, one that is known to take none counts nothing, and the shares stay within a tenth. Cheaper substitute: the time of a new class is nothing until the next renewal.
- [ ] Run the failed classes of a red Build again by one command, `python3 tools/run_tests.py --failed <run>`, to look into them; the proof stays a whole Build (completion review of `D08 T01 §17`, gap 3). Done when: a planted log with two failed classes runs these two and no other, one that is green runs none and says so, and `tools/contribute.py` takes no such run as a proof. Cheaper substitute: copy the names by hand.
- [ ] Count the copies of the SDK in a real cache once `D08 T01 §19` is a week old, on 2027-01-02 or later, and repair the daily cleaning of `tools/app_build.py` if they did not become fewer (request `1798230709329948-7a6346`, completion review of `D08 T01 §19`, gap 6). Done when: `ls -d ~/.cache/impossible-sdk/sdk-*/ | wc -l` is below the 133 of 2026-12-25 on a PC that built a program in that week, and the number stands in the answer to the request. Cheaper substitute: the tests with times that are set.
- [ ] Renew `tests/times.json` from the last green full Build of main when `tools/contribute.py finish` builds the commits that land. Done when: a planted run with other times changes the shares in the commits that land, the same run gives the same shares twice, and a run that cannot be read leaves the file as it is. Cheaper substitute: `tools/run_tests.py --times <run>` by hand.
- [ ] Take the green full Build of a contribution's branch as the proof of main when main ends at that very commit, in `candidates` and `proof` of `scripts/build_scope.py`. On 24 December 12 and on 25 December 5 Builds of such branches were green, and main then ran each again for about 25 minutes (heads-up `1798122258907379-4f0a6e`). Done when: a planted main at the commit of a green branch Build runs no share and links that Build; one with another commit, a red, a cancelled or an incomplete Build, or a Build of a branch that is not `contribute/`, runs in full. Cheaper substitute: a second Build of the same commit.
- [ ] Commit: `tools: the shares of a Build follow its measured times`

**Test checkpoint:** `python3 -m unittest tests.test_run_tests tests.test_contribute` exits 0.

## 19. The cache lets old copies of the SDK go

`tools/app_build.py` puts each SDK commit that a program builds against in `~/.cache/impossible-sdk/sdk-<commit>`, and nothing takes one away: 133 folders with 7.8 GB on 2026-12-25, on a disk that was full twice in the month.

**Phase:** 6
**Needs:** none
**Surface:** no
**Requested-by:** cadence/oliver-grant 1798230709329948-7a6346
**Threat model:** builds of several programs at the same time on Windows and on Linux, each with the same cache; a build that ends in the middle; a clock that is set. A copy that a running build uses, the newest copy, and anything in the cache that is no copy of an SDK commit stay. Taking a copy away never makes a build fail.

**Build order:**

1. Write down when a build last took a copy, in `tools/app_build.py`. Done when: a second build of the same commit makes that time newer.
2. Let the function that makes a new copy take the old ones away. Done when: the tests below pass on Windows and Linux.

- [x] Note the time at which a build takes a copy of the SDK in a file beside the copy, and hold that file as long as the process runs, in `sdk_at` of `tools/app_build.py`, which `tools/prove.py` and `tools/program_pages.py` call too. Done when: a build of a copy that is there renews the time, two processes hold the same copy at once, one that is killed leaves nothing held, and a cache whose note or lock cannot be written still gives the copy. Cheaper substitute: the time of the folder, which nothing renews.
- [x] Take away the oldest ten copies that no build took for more than 7 days before a new one is unpacked, under one lock with the taking, in `tools/app_build.py`. Done when: of planted copies the old ones are gone and can be built with again, and there stay one that a running process holds, the newest of all, one of exactly 7 days, one whose time lies in the future, one from before there were notes (its 7 days begin now), one whose files are not those of its commit, a folder and a link with such a name, a compiler and a file; what a killed removal left is cleaned up; a copy that cannot be removed is named and the build goes on; processes that make and take copies at once all get theirs; and the test fails on the commit before this section, on Windows and on Linux. Cheaper substitute: a command that somebody has to run.
- [x] Say in `docs/guide/own-program.md` where the copies are on each system and with `IMPOSSIBLE_TOOLS`, how long they stay, and that one that is gone comes back by itself. Done when: a test holds the folders and the days of the page against the code. Cheaper substitute: the comment in the code.
- [x] Commit: `tools: the cache lets old copies of the SDK go`

**Test checkpoint:** `python3 -m unittest tests.test_apps` exits 0.

> **Verified:** 2026-12-26 | §19 | 22d68997451533e100dcf9dc72d2a635a2bea528
> **Review:** `docs/reviews/d08-t01-s19.json`

## Verification

- The whole-program proof passes from the release archive on a machine without the repository.
- `python3 scripts/todo-graph.py validate` and `python3 scripts/todo-graph.py plan --check` pass.
