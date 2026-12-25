# D07 T01 §45: caption full screen across a change of scale

The code was written before the plan review, in commit `19debd632`, because the commits that waited had to go to GitHub with a clean tree. The plan review below therefore judges a plan whose work exists.

## Plan self-check:

1. Each item has a test that names one wrong answer: `test_caption_fullscreen_scale` in `tests/fixtures/test_windows.c` has every pair of 100, 125, 150 and 200 % while full screen, the minimized window, the display with another mode, a way back that crosses to another scale, a size that cannot be put back, and a pop-up whose end chooses a size or a limit.
2. No file is written. A display that Windows does not describe leaves the window where Windows put it.
3. One drift was found: the test checkpoint named `tests/test_ui.py -k caption`, which runs nothing. It names `test-windows.exe` and the test that starts it now.
4. `WM_DPICHANGED` suggests a rectangle with the old size in DIP, which is right for an ordinary window and wrong for one that covers its display (`src/window.c`, the case of that message). `WM_DISPLAYCHANGE` comes without a new size for a window that has no frame.
5. `src/window.c`, `src/window_state.h`, `tests/fixtures/test_windows.c` and `docs/guide/first-window.md` exist.
6. No public type changes. The state of a window has three fields more, which no program sees.
7. A size that the program itself chose is told from one that a change of scale chose by a counter of its own, `size_choice_gen`. A limit that is set on the way is not such a choice: it cuts the size of before.
8. A window belongs to one thread. Each call into Windows can run a callback that closes the window, so its state is compared after each of them.
9. Windows x64 alone. The scale and the messages are sent by the test, so it runs on a machine with one display.
10. No path, no address, no file.
11. Each item names one result, a path, a `Done when:` and a cheaper substitute.
12. Refusals: a size that is not to be had leaves full screen all the same, with the result true, and is owed to the next change of size.
13. The threat model names the platform, the languages and the change while minimized, being changed or being closed.

## Plan review: astra (`gpt-6.3-astra` via `codex`)

- Writer: claude
- Writer model: claude-opus-5-6
- Run: 2026-12-25T03:04:18Z
- Candidate: 291b7a56f07c6ecb9def8512f5b5ed6480153397
- Effort: medium
- Lenses: plan
- Lines: 16
- Digest: 81f7116935d990cf

1. **P2.** The plan starts from a defect already addressed in the candidate. Lines 1346 and 1356-1357 require a failing reproduction before implementing the fix. Path: The builder starts from the specified commit. Evidence: traced `src/window.c:2632-2639` already routes caption full screen through `cover_display`, and `src/window.c:3942-3984` already saves and restores logical dimensions. `tests/fixtures/test_windows.c:1171-1231` already exercises the proposed cases. Replace the obsolete starting assumption with verification of the existing implementation and failing regressions for remaining defects.

2. **P2.** Failed monitor placement loses its retry. Lines 1352 and 1359 must include native monitor lookup and positioning failures in the threat model and acceptance criteria. Path: Windows changes display configuration during a scale transition and monitor lookup or positioning fails. Evidence: traced `src/window.c:760-769` clears the pending flag before looking up the monitor and ignores the `SetWindowPos` result. Require retained recovery state, successful retry and fault-injection tests for both failures.

3. **P2.** The checkpoint can pass with stale full-screen content. Lines 1359 and 1364 require monitor bounds without proving that content adopts the new scale while still full screen. Path: A user changes Windows scaling during a presentation. Evidence: traced `tests/fixtures/test_windows.c:1184-1189` checks outer bounds before leaving and client dimensions afterwards, without checking the full-screen DPI event or repaint. Require the new scale, correct `IM_DPI_CHANGED` payload and a repaint at that scale before exit.

4. **P2.** Callback-driven closure lacks a caption-specific regression. Lines 1352, 1361 and 1364 name this threat without exercising it. Path: An application closes its window from a DPI notification or pop-up dismissal during the transition. Evidence: traced `tests/fixtures/test_windows.c:1218-1230` exercises size and limit callbacks only. The separate close test at `tests/fixtures/test_windows.c:4175-4178` does not establish caption transition safety. Require closure during both transitions and verify clean teardown, no subsequent window access and no surviving open-window count.

5. **P3.** The restoration checkpoint does not prove its specified dimensions. Lines 1360 and 1364 require 800 by 600 DIP, while `tests/fixtures/test_windows.c:1173-1188` uses 500 by 400. Add the stated dimensions on a suitably sized display or explicitly define equivalent parameterized coverage.

6. **P3.** The plan lacks a comparative recovery target. Lines 1359-1361 should benchmark WinUI 3 `AppWindow` with `FullScreenPresenter`. Require automatic recovery after a transient display failure without another user action, preserving the application’s latest size choice and avoiding a visible intermediate windowed frame.

LENS plan: findings
HIGHEST: P2
PLAN: gaps
OVERALL: needs-attention

## Disposition of the plan review

1. Accepted: the first step checks what `19debd632` built, each case with a planted fault, instead of showing a defect that is gone.
2. Accepted, and a real fault: a display that Windows does not tell and a window that it does not move are owed now, and covered at the next activation, restore, or change of display or scale. What was owed to full screen ends with it, and a size that was owed before full screen comes back after it. Four planted faults are caught.
3. Accepted: the test wants one `IM_DPI_CHANGED` with the new scale and one whole repaint while the window is still in full screen. The scale of the canvas comes from Windows (`GetDpiForWindow`), which a message of the test does not change; the move between two real displays in the same program has it.
4. Accepted: a close at the event, at the end of a pop-up on a change of scale, and at the end of a pop-up on leaving, each with the number of open windows after it.
5. Accepted: the item names the sizes that are tested. 800 by 600 DIP at 200 % needs a display of 1200 pixels, and a hosted one has 768: that is why the first version of this test failed on GitHub.
6. Accepted in part: WinUI 3's `AppWindow` with `FullScreenPresenter` is the product to compare with. Recovery comes with the next message of Windows about the window, not from a clock, because a program at rest does no work here.

## Round 1: astra (`gpt-6.3-astra` via `codex`)

- Writer: claude
- Writer model: claude-opus-5-6
- Run: 2026-12-25T03:42:17Z
- Candidate: 24893a46d5b1261e1d271a06853a9eb14243408e
- Effort: medium
- Lenses: adversarial, integration, source-defect, consistency, quality, optimization
- Lines: 54
- Digest: e7578fe5ff9509b1

## Adversarial

**Verdict: needs-attention**

1. **P3.** A failed transition discards an outstanding DPI retry. `src/window.c:3962` clears `pending_dpi_fit_on_restore` before either transition attempt succeeds. The rollback at `src/window.c:3964-3981` restores the previous frame and bounds without restoring that obligation. Reproduce by forcing a DPI fit failure, then forcing the fullscreen transition's final invalidation to fail while its rollback succeeds. The next restore no longer retries the original fit.

## Integration

**Verdict: needs-attention**

2. **P2.** A DPI callback can immediately undo fullscreen coverage. `src/window.c:2644` covers the monitor before delivering `IM_DPI_CHANGED` at line 2665. The callback can successfully call `im_window_set_client_size`, which clears the retry flag at line 3444. Nothing subsequently restores coverage.

   **Path:** An application responds to a scale change by resizing its client, as the existing `wider_on_scale` fixture does.

   **Evidence:** traced through `src/window.c:2643-2668` and `src/window.c:3343-3380,3442-3451`. Reproduce by installing `wider_on_scale` from `tests/fixtures/test_windows.c:1140` before sending the fullscreen DPI change. The window remains flagged fullscreen at the callback's smaller dimensions.

## Source-defect

**Verdict: approve**

No findings.

## Consistency

**Verdict: approve**

No findings.

## Quality

**Verdict: needs-attention**

3. **P2.** The popup-close test can pass without exercising popup dismissal during the scale change. `tests/fixtures/test_windows.c:1287-1297` installs `close_at_scale` for every iteration, including the popup case. If fullscreen positioning never dismisses the popup, the DPI callback closes the owner anyway.

   **Path:** A scale change leaves the physical monitor bounds unchanged, so positioning need not generate a size or move notification.

   **Evidence:** traced through `tests/fixtures/test_windows.c:1185-1188,1285-1297` and `src/window.c:2665,2697`. Remove the popup dismissal callback for `way == 1`. The DPI callback still closes the owner and satisfies every final assertion. The test needs to distinguish which callback initiated closure.

## Optimization

**Verdict: approve**

No findings.

Static review of the pinned candidate. Windows runtime tests were not executed.

LENS adversarial: findings
LENS integration: findings
LENS source-defect: clean
LENS consistency: clean
LENS quality: findings
LENS optimization: clean
HIGHEST: P2
OVERALL: needs-attention

- Implemented: gap 1, a refused transition keeps what was owed, in 9242b689e961c6516cb2071195e859803602e2a6 at src/window.c:3994; both ways refused in test_caption_fullscreen_scale and two planted faults -> passed
- Implemented: gap 2, a size that the app sets in full screen waits for its end and the display stays covered, in 9242b689e961c6516cb2071195e859803602e2a6 at src/window.c:3369; the wider_on_scale callback in full screen and a planted fault -> passed
- Implemented: gap 3, with a pop-up only its end can close the window, which showed that a pop-up of the old scale stayed open and is closed now, in 9242b689e961c6516cb2071195e859803602e2a6 at src/window.c:2645; test_caption_fullscreen_scale and a planted fault -> passed

## Completion review: astra (`gpt-6.3-astra` via `codex`)

- Writer: claude
- Writer model: claude-opus-5-6
- Run: 2026-12-25T03:55:21Z
- Candidate: 9242b689e961c6516cb2071195e859803602e2a6
- Effort: low
- Lenses: plan-delivery, record, excellence
- Lines: 35
- Digest: 4c4897e6d4637e12

## Part 1. Completeness

1. **present**. Full-screen monitor coverage across scale changes. `src/window.c:762-775,2643-2646` and `tests/fixtures/test_windows.c:1191-1213`.
2. **present**. Restoration of the original logical client size across all 16 combinations of 100%, 125%, 150% and 200%. `src/window.c:3964-3973,4001-4016` and `tests/fixtures/test_windows.c:1200-1219`.
3. **present**. Minimized-window recovery and display-mode changes. `src/window.c:1838-1842,1942-1945` and `tests/fixtures/test_windows.c:1220-1229`.
4. **present**. Failed restoration preserves the requested size and reports the actual mode. `tests/fixtures/test_windows.c:1238-1245,1291-1299`.
5. **present**. Pop-up dismissal callbacks can change the restored size or limits. `tests/fixtures/test_windows.c:1247-1258`.
6. **present**. Failed monitor lookup and positioning retain pending work for retry. `src/window.c:762-775,2042-2048` and `tests/fixtures/test_windows.c:1260-1275`.
7. **present**. Scale notification, whole-window repaint and callback closure. `src/window.c:2663-2670` and `tests/fixtures/test_windows.c:1205-1213,1312-1325`.
8. **present**. Explicit application resizing during full screen and its reverse path. `src/window.c:3369-3377` and `tests/fixtures/test_windows.c:1301-1309`.
9. **present**. Public API documentation and guide. `include/impossible/window.h:320-325,381-383` and `docs/guide/first-window.md`.
10. **missing-in-scope**. The section requires planted-fault verification for every case and a hosted Windows checkpoint. The supplied section records completed checklist items but contains no results demonstrating those runs. `todo/07-windows/TODO-01-windows-services.md:1356-1367`. I could inspect the tests but could not independently establish their execution.

Controls, commands, settings and persistence are outside this service's declared surface. The unstamped commit and implementation-order entries are excluded as instructed.

## Part 2. Excellence

COMPETITOR: Microsoft Edge 143 for Windows 11

Edge provides a [single-key full-screen toggle](https://support.microsoft.com/en-us/edge/keyboard-shortcuts-in-microsoft-edge) and automatic display scaling. The SDK leaves command bindings to applications. Its automatic scaling requires zero additional user actions.

1. **P3.** Actual rendered scaling remains unverified. The fixture explicitly acknowledges that injecting `WM_DPICHANGED` leaves the canvas at Windows' actual scale (`tests/fixtures/test_windows.c:1179-1183`). Consequently, its repaint count cannot establish equivalent visual sharpness or layout accuracy. Target a real display-scale transition at each supported scale, with zero uncovered pixels, correct rendered DIP dimensions and one complete repaint. **out-of-scope**, Windows integration testing, D07.

Speed, comparative recovery reliability, screen-reader behaviour and visual polish could not be judged from the static candidate. No comparative performance measurements or real-scale captures were available.

## Gap list

1. **P3.** Required mutation and Windows execution evidence is absent from the reviewed record. **missing-in-scope**. Record the planted-fault outcomes and candidate-bound Windows checkpoint results. `todo/07-windows/TODO-01-windows-services.md:1356-1367`.
2. **P3.** Synthetic DPI messages cannot establish actual rendered-scale fidelity. **out-of-scope**. D07 Windows integration testing owns real-scale verification. `tests/fixtures/test_windows.c:1179-1183`.

LENS plan-delivery: clean
LENS record: findings
LENS excellence: findings
HIGHEST: P3
COMPLETION: gaps

## What ran

Each fault below was planted in `src/window.c` alone, `test-windows.exe` was built and run, and it failed in the case named:

| Planted | The case that failed |
| --- | --- |
| a change of scale does not cover the display | it covers the display at another scale |
| a change of the display's mode does not | is covered in its new one |
| the old size is not put back on leaving | and has its size in DIP afterwards |
| a window that Windows did not move is forgotten | a display that is not covered is owed |
| no new try on activation | and covered when the window is activated |
| what was owed to full screen outlives it | what was owed to full screen ends with it |
| a size owed before full screen is lost | a size that was owed before full screen comes after it |
| the same after a refused way in | and after a full screen that Windows refused |
| the display owed is forgotten after a refused way out | a display that is owed stays owed when full screen cannot be left |
| a size that the app sets resizes full screen | a size that the app chooses in full screen leaves the display covered |
| a pop-up of the old scale stays | and nothing of it is left |

Without a fault it passes here, on two real displays of 100 and 150 %, and in the hosted Builds 51720167850 (`9242b689e`) and 51724630492 (`384a50c53`), in `test_private_desktop.PrivateDesktopWindowsExecutionTests` and `test_boundary.OpaqueWindowBoundary`.
