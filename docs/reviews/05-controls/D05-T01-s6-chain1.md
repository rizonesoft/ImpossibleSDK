# D05 T01 §6: repeat, toggle and hyperlink buttons

## Plan self-check:

1. Each item is held against real WinUI's frames, event order or peer in the `live` job, or against a script with a virtual clock. A planted wrong brush, an unknown property and a removed handler must each fail a test.
2. The control writes no file. It refuses a bad address as it is set, a disabled button gets no click, a failed allocation leaves a button that a second try repairs, and `tools/winui/templates.py` refuses an unknown property and keeps the old output.
3. One contradiction was found and corrected: the file, the scripts and the matrix that the plan named do not exist, and the control is `button`, not `buttons`.
4. The delay of 500 ms (`DependencyProperty.cpp:714`), the interval of 33 ms, the key rule (`ButtonBaseKeyProcess.h:24`), the toggle order (`ToggleButton_Partial.cpp`), the underline (`HyperLinkButton_Partial.cpp`) and the default and cancel rule (`ContentDialog_Partial.cpp:1751`) were read in the pinned commit.
5. `ui/controls/button.c`, `ui/command.h`, `tools/winui/templates.py`, `tools/check_control.py`, `tests/fixtures/test_controls.c`, `docs/guide/button.md` and `docs/os-roadmap-answers.md` exist today. `reference/cases/buttons.json`, `samples/gallery/buttons.c` and `tests/test_control_button.py` are new.
6. `im_button_init` and `im_button_set_repeat` stay. Two behaviours change as WinUI's source says, the default delay of a repeat button and Enter's click on release, and the change is told to the programs that use the button.
7. A bad UTF-8 label or address, an empty and an over-long address, no command, a destroyed command, a pointer that leaves or is cancelled, and three states with set values are in the items.
8. A button belongs to one thread and no file is written. The generators keep the lock they have.
9. The control is portable and runs on Linux and Windows. The live comparison runs on Windows in CI, and its children end with the test.
10. The threat model is in the section. The control opens no path, and the address goes to a function of the program.
11. Each item names one result, a path, a `Done when:` and a cheaper substitute, and the source where WinUI decides.
12. Refusals: an address that is not usable, a disabled invocation, a destroyed command. Recovery: the next press after a cancelled one, and the second try after a failed allocation, are tested.
13. The threat model covers the platforms, the callers in C23 and C++23, one thread per window, hostile text and addresses, and callbacks that destroy.

## Plan review: astra (`gpt-6.3-astra` via `codex`)

- Writer: claude
- Writer model: claude-opus-5-6
- Run: 2026-12-24T20:26:28Z
- Candidate: 6539f128a4ce5e6da5c3dad8150f36017a847cfc
- Effort: medium
- Lenses: plan
- Lines: 34
- Digest: 69c59710a6aca6b1

1. **P1.** Command refusal can leave an apparently enabled button that performs the wrong action. §6 line 318 binds `enabled` but omits parameter-dependent `CanExecute`, its change notifications and revalidation after the click callback. Require effective enabled state, cancellation of an active press when execution becomes unavailable, and tests for refusal, recovery and callback-driven changes. Path: a program enables a command whose current selection prevents execution. Evidence: traced `ui/command.h:149-156` and `ui/command.c:282-303`. Execution can refuse independently of `enabled`.

2. **P1.** Repeat activation does not specify the pinned click-mode behaviour. §6 lines 314 and 319 must require Press as the repeat default, immediate activation, Space-driven repetition, Enter without keyboard repetition, Hover-driven repetition and explicit Release-mode behaviour. Test exact click timestamps, including leave and re-entry, and custom delay and interval values. Path: a user holds Enter or Space, or a program selects Hover or Release. Evidence: traced pinned `RepeatButton_Partial.cpp:29,212-219,327-331,537-543` and `ButtonBaseKeyProcess.h:32-55`. The current `ui/controls/button.c:358-367` fires immediately even in Release mode.

3. **P1.** The input retrofit can pass without working input. §6 line 320 needs behavioural tests for all 16 obligations, including Tab and labelled access keys, pointer capture and cancellation, equivalent touch activation, and pen barrel, tip and proximity leave. Require mutations that break the resulting action while retaining the handler. Path: keyboard, touchscreen and pen users operate the four existing controls. Evidence: traced `docs/control-contract.md:15-18,30` and `tools/check_control.py:643-664`. The checker accepts handler bodies or token presence without executing the interaction.

4. **P1.** Label lifetime and malformed text have no acceptance test. §6 lines 295, 312 and 323 must define ownership and rejection behaviour for invalid or expired content, preserve the previous valid state on failure, and verify subsequent drawing and peer reads under the sanitizer. Path: a program supplies a temporary label or replaces its backing storage during a callback. Evidence: traced `ui/controls/button.h:75-76` and `ui/controls/button.c:196-202,478-496`. The existing setter retains the caller's pointer for later layout.

5. **P1.** Reentrant state changes are absent from the lifetime proof. §6 lines 315, 316, 318 and 323 require destruction tests but omit callbacks that change checked state, replace the command, clear the address or disable the button during dispatch. Define which resulting state wins and test event ordering, suppression of stale actions and exactly-once notification. Path: a program rejects a toggle in its change callback or clears navigation during a click. Evidence: traced §6 line 295 and pinned `HyperLinkButton_Partial.cpp:166-172`, which reads the URI after the click callback.

6. **P2.** Hyperlink navigation has no observable failure or recovery contract. §6 lines 301 and 316 promise readable opening status but test only delivery to the callback. Specify success, refusal, missing opener, empty address, replacement and clearing, failed-open read-back and successful retry. Test the 2,048-byte boundary and preservation of the accepted address after a rejected replacement. Path: the application cannot launch the requested URI or declines it. Evidence: traced §6 lines 301 and 316 and pinned `HyperLinkButton_Partial.cpp:168-173`. Calling the opener alone cannot establish success.

7. **P2.** The hyperlink underline rule contradicts the pinned implementation. §6 line 313 must consume and test `HyperlinkUnderlineVisible` alongside high contrast, including the generated text-presenter condition. Path: an application enables persistent link underlining in an ordinary theme. Evidence: traced pinned `HyperLinkButton_Partial.cpp:197-212`. The implementation combines the resource directive with high contrast. Contrast-only frames cannot detect the omission.

8. **P2.** The existing repeat regression will reject the planned timing change. §6 lines 299, 314, 319 and 329 explicitly update the Enter assertion but leave the 250 ms expectations and dependent clock sequence unchanged. Update the repeat defaults, remaining-delay assertions, firing boundaries and focus-loss sequence together. Path: the normal control fixture runs against the new 500 ms default. Evidence: traced `tests/fixtures/test_controls.c:278-297` and `ui/controls/button.h:23-25`.

9. **P2.** The automation proof omits the identity of each new kind. §6 lines 310 and 321 must require the matching source-qualified inventory ID and test it through each actual peer, including icon-only accessible names and changes after binding. Path: an automation client identifies a repeat, toggle or hyperlink button. Evidence: traced `ui/controls/button.c:551-552`, `tools/check_control.py:677-693` and `inventory.json:516,754,943`. The shared implementation can retain `controls:Button` for every kind while satisfying the existing mechanical check.

10. **P2.** The reference recorder cannot establish the complete toggle trace as specified. §6 lines 306, 315 and 329 must extend the recorder and its cleanup to capture `Indeterminate`, then require an independent ordered comparison covering all transitions, repeated assignments and programmatic changes. Path: a user cycles a three-state toggle through its intermediate value. Evidence: traced `reference/Script.cs:924-926,1507-1509`. The existing recorder subscribes only to Checked and Unchecked for toggle changes.

11. **P2.** Default and cancel routing lacks reverse-path and arbitration tests. §6 lines 317 and 319 must define replacing and clearing either role, focus transfer, destruction during dispatch, consumed keyboard events, and prevention of double activation when the focused button is also the default. Test restoration of the previous visual style. Path: a page changes its default action or handles Enter in a focused control. Evidence: traced pinned `ContentDialog_Partial.cpp:1756-1783` and `ButtonBaseKeyProcess.h:36-58`. Scope key-down routing and focused-button activation can otherwise both act on one keystroke.

12. **P2.** The visual proof leaves combined content and focus insufficiently exercised. §6 lines 311, 312 and 322 need explicit symbol-plus-text measurements, icon-only centring and accessible naming, keyboard focus frames and transition timing checks. The 240-frame count accounts only for the 20 states, four scales and three themes. Path: users navigate labelled icon buttons by keyboard or encounter a clipped or incorrectly spaced symbol. Evidence: traced §6 lines 292 and 311-312 and pinned `RepeatButton_Partial.cpp:73-75`, which treats focus separately from common states.

13. **P2.** The threat model omits failure during generated-file replacement. §6 lines 295, 309 and 329 must cover interrupted writes, disk exhaustion and Windows sharing violations when regenerating template data, preserving the last complete output and allowing retry. Path: a developer regenerates `ui/template_data.c` on a full disk or while another process holds the destination. Evidence: traced §6 lines 295 and 309. The stated generator protections cover links, special files and competing writers but leave these ordinary failure paths untested.

14. **P3.** The gallery checkpoint proves discovery alone. §6 line 324 should operate each example through its peer and verify the visible result, including repeat cessation, three-state cycling, navigation refusal and recovery. Finding a peer can pass with an inert demonstration.

15. **P3.** The strongest alternative is native WinUI 3. To beat it within this surface, §6 lines 316, 318 and 324 should expose an accessible reason when an action is unavailable and demonstrate immediate recovery when the command or navigation condition changes. That gives users actionable feedback without an additional dialog or application-specific control.

LENS plan: findings
HIGHEST: P1
PLAN: gaps
OVERALL: needs-attention

## Disposition of the plan review

All 15 findings are taken into the section, each in the item that owns it: 1 and 15 in the command, 2 and 8 in the repeat, 3 in the retrofit, 4 in an item of its own for labels, 5 in the item about callbacks, 6 in the address, 7 in the underline, 9 in the peer, 10 in the toggle, 11 in the scope, 12 in the symbols and focus frames, 13 in a line of its own below the threat model, which stays as it was reviewed, and 14 in the gallery page.

## Round 1: astra (`gpt-6.3-astra` via `codex`)

- Writer: claude
- Writer model: claude-opus-5-6
- Run: 2026-12-25T00:49:14Z
- Candidate: 5b5f7043f34275583e7b05cc509444161dda1b7e
- Effort: medium
- Lenses: adversarial, integration, source-defect, consistency, quality, optimization
- Lines: 38
- Digest: cf876046ed74259d

## adversarial: needs-attention

1. **P2.** Command binding can access a destroyed button. `ui/controls/button.c:562-565`. Path: An application binds a disabled command to a button whose automation listener destroys and frees the button when it becomes disabled. Evidence: traced. `enabled_changed()` synchronously dispatches the enabled-state notification through `ui/peer.c:915` and `ui/peer_events.c:142`. On return, `tell_peer_text(btn)` dereferences the freed button before checking `g.destroyed`. Reproduce with a heap-allocated button and a listener that destroys it on `IM_PEER_PROP_IS_ENABLED`.

2. **P2.** An invalid button kind indexes outside the peer metadata array. `ui/controls/button.c:322,948-949`. Path: A program passes an unchecked numeric kind from its configuration to the public initializer. Evidence: traced. Initialize with `(im_button_kind)4`, then call `im_button_create_peer`. The initializer stores the value unchanged and peer creation indexes a four-element array with it.

## integration: needs-attention

3. **P1.** Moving between controls leaves the previous button hovered and can continue executing its action. `ui/input.c:846-854`. Path: A user moves the mouse from a Hover-mode repeat button onto another control within the same window. Evidence: traced. The router replaces `r->hovered` and delivers the move exclusively to the new hit. The previous button never receives an exit, so `ui/controls/button.c:768-774` continues firing its timer. Reproduce by hovering the repeat button, moving to its sibling and advancing the clock past 500 ms.

4. **P2.** Changing a button's kind leaves its automation peer describing the previous kind. `ui/controls/button.c:484-499`. Path: An application uses the supported `im_button_set_repeat` API after creating the button's peer. Evidence: traced. Create a standard button and peer, enable repeat, then inspect the peer. Its inventory ID and class remain those of Button. Calling `im_button_create_peer` again returns the existing stale peer at lines 935-937. Converting a toggle also leaves the wrong automation pattern.

5. **P2.** Attaching an already-disabled button leaves its node enabled. `ui/controls/button.c:427-435`. Path: An application initializes a button and binds an unavailable command before attaching its layout node. Evidence: traced. The earlier `enabled_changed()` has no node to update. Attachment configures focusability without synchronizing enabled state. The router can consequently focus and target a button that rejects input and reports itself disabled.

## source-defect: needs-attention

6. **P2.** The live comparison permits differences beyond the governing fidelity limits. `tests/button_window.py:171,192-195`. Path: Every live button frame passes through this comparison. Evidence: ran `PYTHONPATH=tests python3 -B -c` with the existing `test_button_window.picture()` fixture and in-memory mutations. `check_around` accepted 9,568 fill pixels differing by two levels and separately accepted 40 black pixels across the interior. `tests/test_ui.py:4244-4251,4264-4272` distinguishes corners from straight edges and applies the edge limit individually. The candidate instead permits three levels everywhere and grants an unrestricted mismatch count anywhere in the frame.

## consistency: needs-attention

7. **P3.** The router duplicates the touch-target setting. `ui/input.c:538-539`. The router hardcodes 40 units while `ui/controls/button.h:34-36` provides the overridable `IM_TOUCH_MIN_DIP` used by the button. Build with `IM_TOUCH_MIN_DIP=48` and touch five units outside a 32-unit-high button. The button accepts that position when called directly, but the router's expanded target excludes it.

## quality: needs-attention

8. **P2.** The repeat-hover test bypasses the routing behavior it needs to establish. `tests/fixtures/button_kinds.c:223-229`. Path: The application receives routed mouse movements, including movement between sibling controls. Evidence: traced. The fixture sends an outside move directly to the original button through its helper at lines 60-62. The actual router at `ui/input.c:846-854` sends that movement to the new target. The test therefore passes with finding 3 present. Reproduce the same clock sequence through a router containing two sibling buttons.

## optimization: needs-attention

9. **P3.** Pointer movement redundantly synchronizes the visual state. `ui/controls/button.c:609-615,691-693`. A transition into a Hover-mode button performs three state synchronizations for one move. Each calls `im_engine_states_go_to`, which loads and stores the state machine at `ui/engine_kit.c:152-158`. Count those calls while moving into an enabled Hover-mode button without a callback. No measured frame-time target violation was established.

LENS adversarial: findings
LENS integration: findings
LENS source-defect: findings
LENS consistency: findings
LENS quality: findings
LENS optimization: findings
HIGHEST: P1
OVERALL: needs-attention

## Disposition of round 1

1. Fixed: `enabled_changed` is under the guard that tells a destroyed button, and nothing is read after it. A test on heap memory destroys the button from an automation listener, under the address sanitizer.
2. Fixed: a kind that does not exist is a standard button.
3. Fixed in the router, which owns it: when the pointer goes to another control, the first one gets `IM_INPUT_POINTER_LEAVE`, and so does each node around it that the pointer left as well. A panel that still holds the pointer gets none. What the pointer comes to is looked up again afterwards, because the program can have changed the tree in its callback.
4. Fixed: `im_button_set_repeat` tells a live peer its class, inventory id and patterns, through the new `im_peer_set_class`.
5. Fixed: a button that is disabled, by the program or by its command, disables the node that it is attached to.
6. Fixed: each pixel outside the corners has a limit of one level, and only the four corners may add up to a count. At 150 %, where WinUI enlarges a border to a pixel and a half, the two pixels of the border must be a mix of the kit's own colours beside them, and one of them mostly border.
7. Fixed: `IM_TOUCH_MIN_DIP` is in `ui/engine.h`, and the router uses it.
8. Fixed: two buttons in a panel behind a real router, with mouse and finger, and with the second one removed while the first hears that the pointer left.
9. Fixed: a state that is shown already is not asked for again.

The hosted run of the same candidate found one more: the line under a link was a whole pixel at 100 % and 150 %, where WinUI draws the third or half of a pixel that the font says. It has the font's thickness now.

Each fix, taken out again one at a time, fails `tests/fixtures/button_kinds.c` or `tests/test_button_window.py`.

- Implemented: gap 1, a button destroyed while its peer hears that it is disabled is not touched again, in 24854d2a82d68365ff305118f004f599a3225f7c at ui/controls/button.c:572; test_order on heap memory with the address sanitizer -> passed
- Implemented: gap 2, a kind that does not exist becomes a standard button, in 24854d2a82d68365ff305118f004f599a3225f7c at ui/controls/button.c:328; test_order with kind 4 -> passed
- Implemented: gap 3, the router tells what the pointer left, in 24854d2a82d68365ff305118f004f599a3225f7c at ui/input.c:722; test_from_one_to_another -> passed
- Implemented: gap 4, a peer takes the class, the inventory id and the patterns of the new kind, in 24854d2a82d68365ff305118f004f599a3225f7c at ui/controls/button.c:942; test_order -> passed
- Implemented: gap 5, a disabled button disables the node that it is attached to, in 24854d2a82d68365ff305118f004f599a3225f7c at ui/controls/button.c:441; test_order -> passed
- Implemented: gap 6, one level for each pixel outside the corners, in 7a558ec49691aa64383dcd50a55a12d1d02cf6b1 at tests/button_window.py:169; tests.test_button_window with a fill two levels off -> passed
- Implemented: gap 7, one setting for the least that a finger touches, in 24854d2a82d68365ff305118f004f599a3225f7c at ui/engine.h:198; tests.test_control_button -> passed
- Implemented: gap 8, the repeat under the pointer is tested behind the router, in 24854d2a82d68365ff305118f004f599a3225f7c at tests/fixtures/button_kinds.c:769; the test fails without the leave -> passed
- Implemented: gap 9, a state that is shown already is not asked for again, in 24854d2a82d68365ff305118f004f599a3225f7c at ui/controls/button.c:141; a button that takes another template keeps its look -> passed

## Completion review: astra (`gpt-6.3-astra` via `codex`)

- Writer: claude
- Writer model: claude-opus-5-6
- Run: 2026-12-25T02:39:05Z
- Candidate: cba635ce396ce2269ec17f046829d3611ee3e3ba
- Effort: low
- Lenses: plan-delivery, record, excellence
- Lines: 47
- Digest: 88732618e4f5c9ce

## Part 1. Completeness

1. **present.** Compiled styles and compatibility with C23 and C++23 callers. `tests/test_control_button.py:16,50`.
2. **present.** State rendering, symbols, text, focus, themes and scaling have comparison coverage. `tests/test_ui.py:4437`, `tests/test_live.py:4873,5270`. I could not verify a passing Windows live run for this tip.
3. **missing-in-scope.** Repeat timing does not restart after a brief pointer exit and return. The fixture explicitly expects the previous deadline to survive. `tests/fixtures/button_kinds.c:195-198`.
4. **present.** Toggle cycling, event ordering and hyperlink activation have dedicated tests. `tests/fixtures/button_kinds.c:247,283,840`.
5. **present.** Command binding, default and cancel routing, and automation peers have dedicated tests. `tests/fixtures/button_kinds.c:326,427,477`.
6. **missing-in-scope.** Keyboard cancellation leaves the repeat source active, permitting an unintended repeat after another activation key is pressed. `ui/controls/button.c:638-650,659-671`.
7. **present.** Pointer, touch, pen and the four-control retrofit have behavioral coverage. `tests/test_control_button.py:58`, `tests/fixtures/button_kinds.c:132`.
8. **present.** Label validation, callback lifetime handling and drawing tests exist. `tests/fixtures/button_kinds.c:312,537,670`.
9. **present.** Gallery examples and their interaction tests. `samples/gallery/buttons.c:71-104,170-201`, `tests/test_control_button.py:55`.
10. **present.** Guide examples and roadmap answers. `docs/guide/button.md`, `docs/os-roadmap-answers.md:5`.
11. **missing-in-scope.** The section's delivery record still leaves all 19 implementation items unchecked, including those with implemented tests. `todo/05-controls/TODO-01-controls.md:310-328`. The Commit item and Implementation Order row are excluded from this finding.

Persistence, application menus, command palettes, file recovery and application-level undo fall outside this control's stated adjacency.

## Part 2. Excellence

COMPETITOR: Microsoft WinUI 3, microsoft-ui-xaml commit `5417e89b32818cfd85f757e9d1290203dc3cfecb`

1. **P2.** Keyboard cancellation can carry repeat behavior into an Enter activation. WinUI's separate Space repetition and single Enter activation are the stated baseline. Target zero additional clicks during a one-second Enter hold following cancellation of Space. `in-scope`.
2. **P3.** The candidate establishes a visual parity target but provides no comparative performance evidence demonstrating an advantage over WinUI. Target lower median and 95th-percentile input-to-paint latency on the same Windows host, measured across all three kinds. `out-of-scope`, owned by SDK performance benchmarking.

The common activation paths take one click or one keypress in either product. I could not establish an advantage in speed, defaults, error recovery, accessibility or visual polish from the inspected evidence. The brief pointer-return behavior is a discrepancy against the written contract, but the candidate attributes it to WinUI, so I do not claim a competitive disadvantage for that behavior.

## Gap list

1. **P2.** Brief pointer excursions retain the previous repeat deadline. `missing-in-scope`  
   Class: repeat-reentry-deadline  
   Path: A user holding a repeat button moves outside its boundary and back before the next timer tick.  
   Evidence: traced `ui/controls/button.c:234-241,612-624,774-781`. Leaving preserves the armed timer, and returning cannot restart an armed timer. `tests/fixtures/button_kinds.c:195-198` expects a click at 2566 ms after returning at 2550 ms. The contract at `todo/05-controls/TODO-01-controls.md:315` requires the delay to restart. Reconcile that requirement with the pinned behavior and test the agreed timing.
2. **P2.** Cancelled Space repetition can transfer to Enter. `missing-in-scope`, `in-scope`  
   Class: repeat-key-cancellation  
   Path: A keyboard user holds Space on a repeat button, presses Escape, then presses Enter before releasing Space.  
   Evidence: traced `ui/controls/button.c:638-655,659-671,774-781`. Escape clears `pressed` and `key_pressed` but leaves `repeat_by_key` and the timer intact. Enter restores `pressed`, allowing the old timer to click again. Require exactly one Enter click and no subsequent repeats.
3. **P3.** Implementation checklist lacks earned completion marks. `missing-in-scope`  
   Class: implementation-checklist-record  
   Evidence: `todo/05-controls/TODO-01-controls.md:310-328` retains every implementation checkbox despite the delivered code and fixtures. Record verified items individually and leave genuinely outstanding proof open.
4. **P3.** Comparative input latency remains unmeasured. `out-of-scope`, SDK performance benchmarking.  
   Class: button-performance-comparison  
   Target lower median and 95th-percentile input-to-paint latency than pinned WinUI under identical conditions.

LENS plan-delivery: findings  
LENS record: findings  
LENS excellence: findings  
HIGHEST: P2  
COMPLETION: gaps

- Implemented: gap 1, the item says what the pinned source does with a pointer that is back before the next tick, in 11e604912cfcc69556c40136a44c25bd32f76e02 at todo/05-controls/TODO-01-controls.md:315; tests.test_control_button with the clicks at their exact times -> passed
- Implemented: gap 2, a key that cancels a press ends its repeat for good, in 11e604912cfcc69556c40136a44c25bd32f76e02 at ui/controls/button.c:671; Space then Escape then Enter in tests/fixtures/button_kinds.c with one click, which fails without the fix -> passed
- Implemented: gap 3, the 19 items that are proven are ticked, in 24893a46d5b1261e1d271a06853a9eb14243408e at todo/05-controls/TODO-01-controls.md:310; plan --check -> ok
- Filed: D09 T06 §5 (gap 4) because the comparison of time from input to picture with WinUI needs the measuring tool and the machine of that section, which has an item for these three kinds now

## Reconciliation review: astra (`gpt-6.3-astra` via `codex`)

- Writer: claude
- Writer model: claude-opus-5-6
- Run: 2026-12-25T03:42:15Z
- Candidate: 24893a46d5b1261e1d271a06853a9eb14243408e
- Effort: low
- Lenses: adversarial, integration, plan-delivery, record
- Lines: 29
- Digest: 5f9328b641050a26

1. **open, P2.** Brief pointer excursions still retain the previous repeat deadline. (recurring: completion, reconciliation 1)  
   Class: repeat-reentry-deadline  
   Path: A user holding a repeat button moves outside and returns before the next tick.  
   Evidence: traced `ui/controls/button.c:234-241` and `tests/fixtures/button_kinds.c:196-198`. The original contract at `todo/05-controls/TODO-01-controls.md:315` required restarting the delay on return. Commit `11e604912` narrowed that promise and retained the old timing. The implementation record at `docs/reviews/05-controls/D05-T01-s6.md:204` confirms the wording change. The original obligation remains unmet.

2. **closed.** Keyboard cancellation ends Space repetition.  
   Class: repeat-key-cancellation  
   Commit `11e604912` clears the repeat source and updates the timer at `ui/controls/button.c:646-647`. The regression at `tests/fixtures/button_kinds.c:217-225` verifies that Enter clicks once after cancellation. The passing check is recorded at `docs/reviews/05-controls/D05-T01-s6.md:205`.

3. **open, P3.** Implementation checklist includes an unearned completion mark.  
   Class: implementation-checklist-record  
   Commit `24893a46d` ticks all 19 items at `todo/05-controls/TODO-01-controls.md:310-328`, as recorded at `docs/reviews/05-controls/D05-T01-s6.md:206`. The repeat item at `todo/05-controls/TODO-01-controls.md:315` remains unearned against the original contract because gap 1 persists.

4. **closed.** Comparative input latency has an owned follow-up.  
   Class: button-performance-comparison  
   The filing at `docs/reviews/05-controls/D05-T01-s6.md:207` resolves successfully to D09 T06 §5. `todo/09-platform/TODO-06-machine-levels.md:164` explicitly requires same-machine median and 95th-percentile measurements for all three button kinds against WinUI.

5. **P2.** Inventory audit accepts a peer that discards its inventory ID.  
   Class: inventory-table-field-validation  
   Path: A control implementation retains its table-based class name but accidentally removes the inventory ID assignment during maintenance.  
   Evidence: ran a read-only Python mutation replacing the assignment at `ui/controls/button.c:969` with `desc.inventory_id = NULL;`. `_reads_name` returned `True` because the class-name lookup at `ui/controls/button.c:970` still references the same table. The new check at `tools/check_control.py:137-143` and `tools/check_control.py:699` therefore accepts a missing inventory ID. The regression at `tests/test_ui.py:10999-11010` does not exercise this case.

LENS adversarial: findings
LENS integration: findings
LENS plan-delivery: findings
LENS record: findings
HIGHEST: P2
RECURRING: 2
RECONCILIATION: gaps

## Writer note: the repeat after a short way outside is what WinUI does, and the old text of the item was wrong

The section promises WinUI's `RepeatButton`, from the pinned `RepeatButton_Partial.cpp`. In that file `UpdateRepeatState` stops the timer when the pointer is not over the button, and starts it when it is; `StartTimer` leaves a timer that runs alone (`if (!m_tpTimer->get_IsEnabled())`, line 504), and `TickCallback` (line 550) is what stops it with the pointer outside while the button holds the capture. The first text of the item, "start with the delay again when it returns", was written from memory before that file was read, and holds only after a tick outside. Code that waited anew at every return would click at other times than WinUI does, which is the defect that this section exists to prevent. So the text was corrected and not the code.

## Redesign: repeat-reentry-deadline

- Mechanism: the promise came from a paraphrase, so each pass compared the code with words that the source contradicts. The item names the file and both lines now, and the times in the test are those of that file's rule.
- Regression: `tests/fixtures/button_kinds.c:196` has a pointer that leaves and is back before the tick (the click comes at 2566 ms, as if it had stayed) and one that is outside at a tick (the repeat ends and has its delay again after the return).

- Implemented: gap 1, the item and the test follow the pinned timer rule and the redesign says why, in 9242b689e961c6516cb2071195e859803602e2a6 at docs/reviews/05-controls/D05-T01-s6.md:254; tests.test_control_button with the clicks at 2566 ms and after a tick outside -> passed
- Implemented: gap 3, the tick of the repeat item stands on that rule, in 9242b689e961c6516cb2071195e859803602e2a6 at todo/05-controls/TODO-01-controls.md:315; tests.test_control_button -> passed
- Implemented: gap 5, an id counts only where inventory_id is set from the id field of the table, in 9242b689e961c6516cb2071195e859803602e2a6 at tools/check_control.py:137; a peer with NULL and one with the class name are refused in tests.test_ui.ControlsContractTests -> passed

## Reconciliation review: astra (`gpt-6.3-astra` via `codex`)

- Writer: claude
- Writer model: claude-opus-5-6
- Run: 2026-12-25T03:55:14Z
- Candidate: 9242b689e961c6516cb2071195e859803602e2a6
- Effort: low
- Lenses: adversarial, integration, plan-delivery, record
- Lines: 30
- Digest: b813319b6cf876e5

1. **open, P2.** Brief pointer excursions retain the previous repeat deadline. (recurring: completion, reconciliation 1, reconciliation 2)  
   Class: repeat-reentry-deadline  
   Path: A user holding a repeat button moves outside and returns before the next tick.  
   Evidence: traced `ui/controls/button.c:234-241` and `ui/controls/button.c:613-623`. The fixture at `tests/fixtures/button_kinds.c:196-198` still expects clicks at 2566 and 2599 ms after returning at 2550 ms. The writer's explanation at `docs/reviews/05-controls/D05-T01-s6.md:250-259` explains the WinUI rationale, but the original restart obligation at `todo/05-controls/TODO-01-controls.md:315` was narrowed. The repair changes no corresponding timer behavior.

2. **closed.** Keyboard cancellation ends Space repetition.  
   Class: repeat-key-cancellation  
   Commit `11e604912` clears the repeat source and updates the timer at `ui/controls/button.c:646-647`. The regression at `tests/fixtures/button_kinds.c:217-225` verifies a single subsequent Enter activation. Passing evidence is recorded at `docs/reviews/05-controls/D05-T01-s6.md:205`.

3. **open, P3.** The repeat checklist mark remains unearned.  
   Class: implementation-checklist-record  
   The implementation records at `docs/reviews/05-controls/D05-T01-s6.md:206` and `docs/reviews/05-controls/D05-T01-s6.md:260` retain the completed mark at `todo/05-controls/TODO-01-controls.md:315` against the revised promise. Gap 1 remains outstanding under the original contract.

4. **closed.** Comparative button performance has an owned follow-up.  
   Class: button-performance-comparison  
   The filing at `docs/reviews/05-controls/D05-T01-s6.md:207` resolves to D09 T06 §5 with exit 4. `todo/09-platform/TODO-06-machine-levels.md:164` requires comparative median and 95th-percentile measurements for all three kinds.

5. **closed.** Inventory validation rejects the discarded ID.  
   Class: inventory-table-field-validation  
   Commit `9242b689e` requires the table's inventory field at `tools/check_control.py:137-143`. The regression at `tests/test_ui.py:10999-11012` covers both faulty assignments. A read-only mutation run returned `[False, False, True]` for NULL, class name and the correct inventory field respectively. The implementation record is at `docs/reviews/05-controls/D05-T01-s6.md:261`.

No additional repair findings under the scheduled lenses.

LENS adversarial: findings
LENS integration: clean
LENS plan-delivery: findings
LENS record: findings
HIGHEST: P2
RECURRING: 3
RECONCILIATION: gaps

- Implemented: gap 1, the promise of the item is WinUI's own rule, which the redesign quotes from the pinned file with its lines, and the code follows it, in 9242b689e961c6516cb2071195e859803602e2a6 at tests/fixtures/button_kinds.c:196; tests.test_control_button -> passed
- Implemented: gap 3, the ticked item says that rule, in 9242b689e961c6516cb2071195e859803602e2a6 at todo/05-controls/TODO-01-controls.md:315; tests.test_control_button -> passed
