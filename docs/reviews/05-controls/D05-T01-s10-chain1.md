# D05 T01 §10 Review

## Plan self-check:

1. What the box does is compared with `reference/number_trace.json`, 25 cases and 1,192 steps of a real NumberBox: number, text, caret, selection, both buttons, the pop-up and every event after each step. What it looks like is compared with 180 frames of real WinUI. A hard-coded answer passes neither.
2. The control writes no file and calls no program. A text that is no number is refused and the last one stands. `test_too_little_memory_leaves_a_number_and_its_text` lets each allocation fail in turn: no number is lost, and the text follows.
3. One item asked for an error state, which WinUI's NumberBox does not have. The item says so now, and what a program does instead.
4. The text part is the text box of §9 with room for the buttons; the user's number form comes through `number_format` of the host table in `ui/host.h`; the range is told through the RangeValue operations of `ui/peer.h`, whose values are numbers now and no 16.16, and `src/uia_patterns.c` gives them to Windows as doubles.
5. `reference/scripts/number_box.json` and `tests/state_matrix.json` do not exist and are named no longer. The recorder, the recording, the cases and the tests that the section names are there.
6. RangeValue in `ui/peer.h` changed its type before any control or program used it, so nothing has to follow. A program that has no number form in its host table gets English.
7. Limits may be absent, equal, crossed or below the number; the number may be none; the largest and smallest numbers, a step beyond them and a division by 0 have tests.
8. One thread owns the box. `on_value` may set another number, and may destroy the box: `test_a_program_that_sets_or_destroys_it_in_its_own_callback` does that by key, Enter, focus, wheel, button, held button, finger, disabling and limits.
9. The same C runs in WSL and on Windows, without floating point and without a library.
10. No path is opened by the control. The recorder writes into the folder that it is given.
11. Each item has one action, a path, a criterion that can fail and a cheaper substitute.
12. A key that the box does not use goes on to the program. While an input method composes, keys are its own. A held button stops with the focus, with a cancelled finger, outside of the button and when the box is disabled.
13. The threat model names platforms and languages, the one thread and its callback, that no file is opened, and input of any process with any text, number, position and clock.

## Plan review: astra (`gpt-6.3-astra` via `codex`)

- Writer: claude
- Writer model: claude-opus-5-6
- Run: 2026-12-24T10:41:56Z
- Candidate: a5dc96777b0ef57b2eb80fc806170f596842a66d
- Effort: medium
- Lenses: plan
- Lines: 24
- Digest: 382877fb5bd1e2ae

1. **P1.** Committing an unchanged display can lose the exact number. Section lines 433, 438, 448 and 452 must distinguish formatted display text from an actual user edit. Path: Enter `12345678901`, then move focus away without editing. Evidence: traced `reference/number_trace.json` records the exact value with display text `12345678900`. `ui/number.c:442` rounds the display to ten significant digits, and `ui/controls/number_box.c:143-155,233` reparses it on blur. Require an exact-value regression across Enter, blur and subsequent stepping, with no spurious value-change event.

2. **P1.** The promised numeric domain exceeds the implementation. Section lines 436, 438 and 449 must reconcile the threat model with the actual arithmetic limits. Path: a user enters `10^40`, or a program supplies an otherwise representable decimal with exponent 40. Evidence: traced `ui/number.h:17-20` and `ui/number.c:48-65` impose a magnitude limit of 40 powers, with sufficiently small values becoming zero. `tests/test_number.py:116` explicitly requires rejection of `10^40`. Implement and test the promised exponent range, including overflow and underflow behaviour, or obtain an explicit contract correction.

3. **P1.** Windows number-format changes do not reach the control's formatting behaviour. Section line 448 must require consumption of the actual host notification and preservation of an edit across a locale change. Path: a user changes Windows regional separators while a number is displayed or being edited. Evidence: traced `src/window.c:1251`, `src/host.c:464-466` and `ui/input.c:740-746` deliver `IM_INPUT_NUMBER_FORMAT_CHANGED`. `ui/controls/number_box.c:385-392` handles only appearance changes. `tests/test_control_number_box.py:249-256` simulates the wrong event. Test the real notification, redisplay and subsequent commitment without numeric reinterpretation.

4. **P1.** The replay resolves crossed limits before the control receives them. Section line 451 must exercise both directions of a limit change through the public API. Path: a program lowers the maximum below the existing minimum. Evidence: traced `reference/NumberTrace.cs:154-156` changes the maximum independently. `tests/test_number_trace.py:43-48` adjusts the other bound in the test, while `ui/controls/number_box.c:700-708` always favours the minimum when crossed. Require the control to apply the intended bound change and verify both resulting limits, value, buttons and event.

5. **P2.** The claimed recording comparison omits supported inputs and refusal paths. Section lines 443 and 448-449 must require explicit expected outcomes for every documented deviation. Path: a user types Persian numbers, an unsupported expression or an overprecision decimal. Evidence: traced `tests/test_number_trace.py:105-130` skips the entire Persian case, exceptional inputs and long representations. `tests/test_number.py:76-109` also skips Persian and omits some formatted-text comparisons. `reference/NumberTrace.cs:120-130` supplies 25 formatting values across 14 configurations, not the 14 numbers stated in line 448. Assert accepted values, restored text and events for each applicable case, including the specified leading Persian minus.

6. **P2.** The automation comparison cannot establish peer equality. Section lines 443 and 454 must compare the complete supported peer information and actions. Path: a screen reader inspects an empty, disabled, labelled or compact NumberBox. Evidence: traced `tests/fixtures/control_shots.c:664-681` emits only roles and pattern masks for the box and edit, plus button enablement. `tests/number_window.py:51-55` checks only the candidate Spinner role and RangeValue bit, and checks the name against the reference itself. `tests/test_number_trace.py:144-151` also omits recorded properties. Assert candidate names, child roles, enabled and focusable states, patterns, range properties and inventory identity.

7. **P2.** The visual comparison conceals differences outside the pop-up and text rectangles. Section lines 444, 447 and 456 must require comparison of all unaffected control pixels. Path: opening the compact spinner leaves a missing border, indicator, header or other drawing defect outside those rectangles. Evidence: traced `tests/number_window.py:58-73` replaces every candidate pixel outside two rectangles with the reference pixel before comparison. Restrict the exclusion to the independently established uncapturable shadow region and prove a changed surrounding control pixel fails.

8. **P2.** The keyboard and focus checkpoint cannot verify the promised focus transitions. Section line 453 must record and assert actual focus ownership after each action, including Tab, reverse traversal and button presses. Path: a keyboard user leaves and returns to the box or activates a labelled control. Evidence: traced `reference/NumberTrace.cs:65-72` omits focus from ordinary snapshots, `tests/test_number_trace.py:19-29` never compares it, and `tests/test_control_number_box.py:72-77` manually removes focus for an unconsumed Tab. Add navigation through a real focus manager and verify the labelled access key required by `docs/control-contract.md:15`.

9. **P2.** The input and animation checkpoint leaves required interactions unproved. Section line 455 must require executable coverage for compact-density popup touch targets, pen hover, barrel and proximity leave, and reduced-animation transitions. Path: a tablet user operates the compact popup, or a user disables animations. Evidence: traced `tests/test_control_number_box.py:178-191,207-222` exercises popup touch only at standard density, compact density only inline, and pen tip presses only. `tools/check_control.py:649-650` inspects a handler's presence. Add behavioural assertions for the missing combinations and verify that reduced motion changes transition behaviour without changing actions.

10. **P2.** The editing integration lacks a complete reverse and commitment test. Section lines 436, 452-453 and 460 must cover clipboard paste, undo, redo, composition completion and cancellation through the embedded editor. Path: a user pastes an invalid expression, reverses an edit or finishes an input-method composition before committing. Evidence: traced `reference/NumberTrace.cs:72` assigns the inner text directly, and `tests/test_control_number_box.py:244-247` checks only two keys during active composition. Require the real editing paths to preserve selection, committed value and event counts through acceptance, refusal and reversal.

LENS plan: findings
HIGHEST: P1
PLAN: gaps
OVERALL: needs-attention

- Fixed: plan finding 1 (P1) -- `as_written` in `ui/controls/number_box.c` tells an edit from the text that the box wrote itself, and only an edit is read. `test_a_number_with_more_digits_than_are_shown_stays_the_same` goes through Enter, leaving, `validate`, Escape, a step and an edit and allows no event. WinUI does lose the digits, so this is a named difference.
- Fixed: plan finding 2 (P1) -- the threat model names the range that `ui/number.h` has: 18 digits below 10 to the 40th power, and what happens beyond it.
- Fixed: plan finding 3 (P1) -- the box follows `IM_INPUT_NUMBER_FORMAT_CHANGED`: its text and the limits in its name are written anew with the focus and without it, and an edit stays. `test_the_user_writes_numbers_in_another_way_now` sends that event and no other.
- Fixed: plan finding 4 (P1) -- `im_number_box_set_limits` keeps the limit that is another than before. The replay gives it the limits as they stand and the one that the recorder set, and corrects nothing itself.
- Fixed: plan finding 5 (P2) -- no text and no language is skipped any longer: `otherwise` in `tests/test_number.py` names the number and the text that are wanted wherever they are not those of the real one, for `ui/number.c` alone and through the control. The count is corrected: 25 numbers and 14 texts in 14 pairs of language and form.
- Fixed: plan finding 6 (P2) -- `test_what_a_screen_reader_is_told` compares type, name, class, enabled, focusable, content, control, patterns, range and read-only of the box, its text and both buttons with the recording, and the inventory ids. It found that a disabled control was told as focusable, repaired for every control in `im_peer_effective_flags` of `ui/peer.c`.
- Fixed: plan finding 7 (P2) -- only a pixel within our own shadow, and only one that is WinUI's under a black shadow, counts as WinUI's. `test_only_a_shadow_is_left_out_of_a_number_box_frame` changes pixels in the shadow, under the pop-up and far from both, and each is found.
- Fixed: plan finding 8 (P2) -- the replay compares the focus after every recorded press, and `test_the_focus_comes_by_keys_and_there_is_one_stop` goes there by Tab, Shift+Tab and the access key of the label, and on with the next Tab, with each place of the buttons.
- Fixed: plan finding 9 (P2) -- a finger in the pop-up of the compact density, a pen that hovers, leaves, is taken away, has its button held or its other end down, and animations turned off have tests. Two defects were found and repaired: a pen with its button held pressed any button (`ui/controls/button.c`), and nothing turned the fading of the two buttons off (`im_number_box_set_reduced_motion`).
- Fixed: plan finding 10 (P2) -- `test_the_clipboard_and_undo` and `test_what_an_input_method_commits` paste, cut, undo, redo, compose, give up and commit through the box and compare the number and its events.
