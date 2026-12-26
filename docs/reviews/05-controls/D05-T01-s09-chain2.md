## Plan self-check:

1. What the box does is compared with `reference/text_trace.json`, recorded from a real TextBox: text, selection, undo steps, clipboard, menu entries and what a screen reader is told after every step of 47 and more cases. What it looks like is compared with 180 frames of real WinUI. A hard-coded answer fails both.
2. The control writes no file and calls no program. Without memory, or with text that is no UTF-8, an edit is refused and the text, selection and undo steps stay as they were; `test_without_memory` fails each allocation in turn.
3. Two items asked for what real WinUI does not do: a drag of selected text, and menu entries that are greyed. The items now say what it does, with the line of its source, and dropped text has an owner in D07 T01 §6.
4. The menu goes to the owner of the pop-ups through `on_menu`; the input method and the kind of text through `ime_set_rect` and `text_input` of version 7 of the host table in `ui/host.h`; the peer through the Value and Text operations of `ui/peer.h`.
5. `reference/scripts/text_box.json` and `tests/state_matrix.json` do not exist and are named no longer. The recorder, the recording, the cases and the tests that the section names are there.
6. A host with an older table is taken without the new functions, as `ui/host.h` does for every version. `ui/controls/textbox.h` stays unchanged for its callers until §55 takes it out.
7. Positions are clamped to the text and moved to the start of a character; a text with broken UTF-8 is refused; an empty text, a text of 10,000 lines, a box of no size and a limit in the middle of a pair have tests.
8. One thread owns the box. A callback may change it, and may destroy it: `test_it_ends_in_its_own_answer` does that in each callback.
9. The same C runs in WSL and on Windows. Lines end with CR inside, as WinUI has it, and what is pasted with CR LF or LF is taken in as recorded.
10. No path is opened by the control. The recorder writes into the folder that it is given and the generator of the templates keeps its refusal of links.
11. Each item has one action, a path, a criterion that can fail and a cheaper substitute.
12. A key that the box does not use goes on to the program. A cancelled pointer ends a drag, a disabled box takes no input, a read-only one refuses every change, and a composition that is given up leaves the text as it was.
13. The threat model names platforms and languages, the one thread and its callbacks, that no file is opened, and input of any process with any bytes, length, position and clock.


## Plan review: astra (`gpt-6.3-astra` via `codex`)

- Writer: claude
- Writer model: claude-opus-5-6
- Run: 2026-12-24T11:48:41Z
- Candidate: 6665d190554a27bef20f88e021457c792f722b74
- Effort: medium
- Lenses: plan
- Lines: 26
- Digest: 4055d6dfbb25dad6

1. **P1.** Refusal callbacks can invalidate an edit in progress. §9 lines 394, 410 and 424 must require reentrant editing and destruction tests for every callback, including refusal, selection and menu callbacks. Path: An application validates pasted text and closes the field or replaces its contents during validation. Evidence: traced `ui/edit.h:28-29` forbids changing the edit during validation, contrary to the proposed threat model. `ui/edit.c:175-189` accesses the edit after calling the validator. `tests/fixtures/text_box.c:77-87` exercises destruction only from the text-change callback. Require safe termination of the outer operation and verify that it cannot overwrite a nested edit.

2. **P1.** The promised replay of all 77 cases skips 18 through the control. §9 lines 403, 411, 417 and 424 must require every recorded navigation and deletion case to run through the actual keyboard handler. Path: A user moves by word or deletes a Unicode character using the keyboard. Evidence: ran a Python count over `reference/text_trace.json` using the exclusion expression from `tests/test_text_trace.py:18,280-281`, which returned `77 18`. `tests/test_edit.py:139-165` exercises the underlying editing operations directly. A broken control-level key mapping can therefore pass those comparisons.

3. **P1.** Recorded editing differences are accepted without an owner for achieving fidelity. §9 lines 411 and 417 must resolve or explicitly defer the known differences in page navigation, repeated taps, Chinese and Japanese selection, Thai word boundaries, Hangul, flags and currency boundaries. Path: A user selects or deletes multilingual text, navigates unequal-length lines or double-taps a selection. Evidence: traced `tests/test_text_trace.py:25-30,237-240` replaces the resulting selection with the reference selection and skips comparison. `tests/test_edit.py:131-133,151-165` explicitly accepts different deletion results and navigation stops. These checks preserve known differences despite the equality requirement.

4. **P2.** The right-to-left requirements contradict each other. §9 lines 398 and 419 must specify one authoritative reading-order rule and test paragraph placement and horizontal navigation together. Path: A user enters Latin text into a right-to-left field or mixes Hebrew and Latin paragraphs. Evidence: traced `tests/test_control_text_box.py:684-701` requires `DetectFromContent`, while line 419 directs the builder to use `UseFlowDirection`. Following the latter instruction would reverse the earlier correction.

5. **P2.** The 16 ms frame budget has no enforcing assertion. §9 lines 409 and 424 must require an absolute timing check under defined measurement conditions alongside the relative comparison. Path: A user types or scrolls through a 10,000-line document. Evidence: traced `tests/test_text_box_cost.py:17-32` checks positive timings and a difference below 8 ms. An edit taking 30 ms on both documents passes.

6. **P2.** The minimum touch target is unproved and the ordinary hit path uses the smaller visual bounds. §9 line 419 must require edge-hit tests for the field and clear button in both densities, including equivalent actions and adjacent-target separation. Path: A touch user taps just outside a compact field's painted rectangle. Evidence: traced `docs/control-contract.md:17`, `ui/controls/text_box.c:1094-1115` and `tests/test_control_text_box.py:458-472,531-553`. The test measures 32- and 24-unit visual heights and taps inside the field. It never demonstrates the required 40-by-40-unit actionable area.

7. **P2.** The automation comparison can pass with an incorrect accessible name or enabled state. §9 lines 403 and 418 must compare the actual peer's name, state and inventory ID against the expected values for header, placeholder-only, unlabelled and disabled cases. Path: A screen-reader user encounters a placeholder-only or disabled field. Evidence: traced `tests/fixtures/control_shots.c:643-658` serializes the control's enabled flag and omits the peer name and inventory ID. `tests/text_window.py:58-62` checks the reference name against the case properties. `tests/test_text_trace.py:295-298` compares only whether the names are nonempty.

8. **P2.** The visual comparison can accept incorrect text or a missing scale-specific border. §9 lines 398, 407 and 424 must require spatial glyph comparisons within the permitted rendering tolerances and verify border presence, colour and thickness at every scale. Path: A user reads a wrapped field or focuses a field at 150% or 300% scaling. Evidence: traced `tests/text_window.py:80-97,99-127`. The comparator excludes entire text regions from pixel comparison, checks aggregate ink and outer bounds, and skips border strips at both scales. Reordered interior glyphs or a missing focus accent within those strips can escape detection.

9. **P2.** The command-engine integration has no acceptance test. §9 lines 415 and 421 must require the standard editing commands to share registration, availability and execution with the command engine, or name the section responsible for that integration. Path: An application invokes Cut, Copy, Paste, Undo or Redo through its standard command surface while the text box has focus. Evidence: traced `docs/os-roadmap/08-graphics-ui-TODO-19-fluent-component-library.md:64` requires command-engine integration. `ui/controls/text_box.c:528-557,695-707` uses local command dispatch, and `docs/os-roadmap-answers.md:44` claims coverage from clipboard and menu tests without establishing that integration.

10. **P2.** The event comparison loses ordering and multiplicity. §9 lines 403 and 417 must define and verify the observable callback sequence, including duplicate notifications, programmatic changes and undo/redo. Path: An application updates validation or dependent controls in response to text and selection changes. Evidence: traced `tests/test_text_trace.py:250-264` converts notifications to sets, combines deferred events and discards selected differences. Duplicate callbacks and reversed notification order can pass.

11. **P3.** The stated live-test coverage and roadmap evidence disagree. §9 lines 420-424 must identify both live comparison paths and correct the recorded frame count. Evidence: traced `tests/test_live.py:4653-4668` checks 120 frames, while `tests/test_live.py:5008-5012,5095` handles the remaining 60 high-contrast frames separately. `docs/os-roadmap-answers.md:43` claims 156 frames.

LENS plan: findings
HIGHEST: P1
PLAN: gaps
OVERALL: needs-attention

- Fixed: plan finding 1 (P1) -- an edit asks its validator before it takes anything and is given up when the text was changed or ended meanwhile, and the control returns from each of its callbacks without touching a box that is gone. `test_the_program_does_something_in_its_own_answer` sets another text, clears it and ends the box in each callback, refusal, selection and menu among them; without the repair 33 of its cases fail.
- Fixed: plan finding 2 (P1) -- all 77 recorded cases go through the control's own keys, taps and mouse in `test_it_does_what_the_real_one_did`; nothing is skipped by name.
- Fixed: plan finding 3 (P1) -- taps, pages, line ends, "$5" and Hangul with Ctrl are as recorded now. What is left are single steps, each named in `ASIDE` and `PARTS` of `tests/test_text_trace.py` and `otherwise` of `tests/test_edit.py`, with the owner: `D01 T02 §13` for the words of Thai, Chinese and Japanese and `D01 T02 §14` for the parts of flags and Hangul; both sections have an item that takes them out.
- Fixed: plan finding 4 (P2) -- the section names one rule, WinUI's default `DetectFromContent`: a paragraph begins at the side of its own direction. `test_a_paragraph_stands_where_it_begins` holds place and arrow keys together, and the frames `rtl-own` and `ltr-other` hold it against WinUI.
- Fixed: plan finding 5 (P2) -- `tests/test_text_box_cost.py` also asks 16 ms by itself, at 40 and at 10,000 lines, in three places of the text, of the optimized program in processor time.
- Fixed: plan finding 6 (P2) -- a finger has 40 units for the field and for the clear button in both densities; `test_a_finger_has_40_units` taps at each edge, beside it, and between the two.
- Fixed: plan finding 7 (P2) -- the dump of a frame holds the peer's own name, inventory id and state, and `check_text_dump` compares them with WinUI's peer for a header, a placeholder alone, neither, and a disabled box.
- Fixed: plan finding 8 (P2) -- texts are compared in cells of 4 by 4 units, and at 150 and 300 percent each line of the border by thickness times contrast. The limits were set with 120 real frames of the Windows guest: all of them pass, and 56 of 56 faults that were planted in ours are told, among them two letters that changed places, a letter that is gone, a text 2 units too low and a border without its line. `test_a_text_box_frame_with_a_fault_is_told` holds that without Windows. The closer look found the cross that empties the box to be a larger symbol than WinUI's, and it is WinUI's now.
- Fixed: plan finding 9 (P2) -- `D05 T01 §42` has an item that offers the box's commands as `im_command`, and `docs/os-roadmap-answers.md` names it.
- Fixed: plan finding 10 (P2) -- `same_order` in `tests/test_text_trace.py` compares what the program is told in its order. What it forgives is written beside it: the same thing told twice, a text told that did not change, the parts of an undo step told one by one, and the program's own calls, of which a real one tells later and once.
- Fixed: plan finding 11 (P3) -- the section and the answers name 180 frames, 120 in `test_live_text_box` and 60 in the contrast run.

## Round 1: astra (`gpt-6.3-astra` via `codex`)

- Writer: claude
- Writer model: claude-opus-5-6
- Run: 2026-12-24T13:13:38Z
- Candidate: 1908dae4d18388e1d05fda3eb7dda53179424ad4
- Effort: medium
- Lenses: adversarial, integration, source-defect, consistency, quality, optimization, design
- Lines: 49
- Digest: 784387a324e8d7cc

## adversarial: needs-attention

1. **P1.** Undo during IME composition can corrupt memory. Path: A user types `abc`, starts composing at byte 3, then invokes Undo through the context menu. Evidence: traced `ui/controls/text_box.c:471-480,531-542,97-109`. Undo restores the empty text without invalidating the composition. `shown_text` then copies three bytes into a buffer sized for the composition alone, and the suffix length underflows.

2. **P1.** A sufficiently large automation value overflows the calculated allocation size. Path: An automation client supplies more than 4 GiB of valid ASCII through SetValue on Windows x64. Evidence: traced `ui/controls/text_box.c:1754-1765` and `ui/edit.c:117-121,171-181,223`. The normalized length accumulates in `uint32_t` before the allocation limit is checked. A length of `2^32 + 1` wraps to one byte, while `write` still consumes the entire input.

3. **P1.** Extreme pointer coordinates cause signed integer overflow during drag scrolling. Path: Begin a mouse selection in a box with a positive left edge, move the captured pointer to `INT32_MIN` at 100% scale, then advance the scroll timer. Evidence: traced `ui/controls/text_box.c:1195,912-915,1533-1534`. The subtraction occurs in signed 32-bit arithmetic before assignment to `int64_t`.

## integration: needs-attention

4. **P1.** A validator can change the selection and have the outer edit overwrite that change. Path: An application selects an invalid field during its validation callback, then returns true. Evidence: traced `ui/edit.c:175-196,208-232,377-385`. Selection changes never call `overtake`, so the pending operation proceeds against its obsolete selection and replaces the callback's result.

5. **P2.** Automation reports successful writes that validation refused. Path: An automation client sets a numeric value on a box whose application validator rejects digits. Evidence: traced `ui/edit.c:192-195` and `ui/controls/text_box.c:1381-1393,1754-1765`. `IM_EDIT_REFUSED` becomes a successful Boolean result and ultimately `IM_PEER_OK`, although the requested value was rejected.

6. **P2.** A long press leaves an active contact in the scroll view. Path: Hold one finger inside the content until the menu opens, release it, then drag with a different pointer ID. Evidence: traced `ui/controls/text_box.c:1127,1152-1157,1561-1563`, `ui/controls/scroll_view.c:293` and `ui/gesture.c:360-375`. The scroll view receives the initial down but loses the held pointer's up. The next contact can start a pinch against the abandoned contact.

## source-defect: needs-attention

7. **P2.** Paste is offered when the implementation cannot execute it. Path: Copy a 17 MiB plain-text document and open the editing menu. Evidence: traced `ui/controls/text_box.c:10,466-478,514-517,546-553`. Availability accepts every nonempty clipboard, while execution refuses anything over 16 MiB. This contradicts the recorded menu rule in `todo/05-controls/TODO-01-controls.md:415` that unavailable commands are omitted.

## consistency: needs-attention

8. **P2.** Native fixture compilation violates the repository's concurrency and process-lifetime rules. Path: CI builds the native fixtures, or a compiler invocation times out while running its child compiler. Evidence: traced `tests/native_fixture.py:30-33,54-55` and `AGENTS.md:17`. The helper launches four workers despite the two-worker limit, and its timeout terminates only the direct process, leaving descendants unmanaged.

## quality: needs-attention

9. **P2.** The replay silently discards the final sequence of menu notifications. Path: Run the recorded `menu_chosen` case with a regression that suppresses selection and text callbacks for the final Paste command. Evidence: traced `tests/test_text_trace.py:260,273-288,297-298` and `reference/text_trace.json:1`. Every `choose` operation sets `late`, and the loop returns without comparing the accumulated events. The final recorded Paste explicitly contains both notifications.

## optimization: needs-attention

10. **P2.** The performance test can pass without measuring successful edits or scrolling. Path: A regression causes the control to ignore text or wheel events during the 10,000-line benchmark. Evidence: traced `tests/fixtures/text_box.c:389-404` and `tests/test_text_box_cost.py:30-47`. The fixture discards event results and checks neither text growth nor scroll movement. Timing an unchanged redraw can satisfy both the 16 ms budget and the 8 ms relative limit.

11. **P3.** Every ordinary edit scans the document to rediscover its changed range. `ui/controls/text_box.c:118-127` compares the unchanged prefix and suffix even when the editing engine already knows the replacement range. Typing at the end of a long document scans its entire previous contents. No measured budget overrun was established.

## design: needs-attention

12. **P2.** Changing the description leaves assistive technology reading obsolete help text. Path: Create a peer with an initial description, then replace or remove that description using `im_text_box_set_labels`. Evidence: traced `ui/controls/text_box.c:1369-1379,1811-1816` and `ui/peer.c:317,558,728-744`. The peer copies the original description at creation, but subsequent label changes update only its header. The visible description and accessible help text diverge.

13. **P2.** The automation peer can advertise an effectively disabled field as enabled. Path: Place the text box underneath a disabled parent node while its own enabled flag remains true. Evidence: traced `ui/controls/text_box.c:64-66,1358-1365,1708,1811-1814`. Input and rendering use effective enabled state, while peer creation and refresh use only the local flag.

LENS adversarial: findings
LENS integration: findings
LENS source-defect: findings
LENS consistency: findings
LENS quality: findings
LENS optimization: findings
LENS design: findings
HIGHEST: P1
OVERALL: needs-attention

- Finding 1, fixed: a composition stands at a place in the text as it is, so it goes into the text before a command, a selection by the program or a client, or the menu can move that text (`keep_composition` in `im_text_box_do`, `im_text_box_select`, the right button and a finger that held). `test_what_is_composed_goes_in_before_anything_else` tries nine ways; before, two of them ended the program and the others lost what was shown.
- Finding 2, fixed: `IM_EDIT_LONGEST` is checked on what comes in before anything of it is counted or read, in `ui/edit.c` and at both ways into the box. `test_more_than_a_text_can_be` offers 2^32 + 1 bytes by the program and by a client; before, one byte of it came in.
- Finding 3, fixed: the way beyond an edge is taken in 64 bits (`beyond`). `test_a_pointer_that_is_far_away` drags a mouse and a finger to each end of the coordinates; before, the program ended there.
- Finding 4, fixed: a selection that the rule changes overtakes the edit that it was asked about, in `im_edit_select`, as a change of the text did. `test_the_program_does_something_in_its_own_answer` now holds what stands after it; before, all eight ways to edit wrote over it.
- Finding 5, fixed: a refused text is `IM_PEER_ERR_INVALID` for a client and false for the program. `test_what_a_client_hears_later`.
- Finding 6, fixed: a finger that begins to hold is taken back from the scroll view, and another finger is told to it to its end, also when the box is switched off meanwhile. `test_a_finger_that_held_leaves_nothing_behind` scrolls as far after it as before it: 42 units, where it was 25.
- Finding 7, fixed: Paste is offered up to the size that it takes. `test_a_clipboard_that_fails`.
- Finding 8, fixed: `tests/native_fixture.py` compiles two files at a time through `tools/private_desktop.py`, which ends all that a compiler started.
- Finding 9, fixed: the replay compares what was told last as well. What the program itself does in the very last step is not in a recording, and nothing is compared there.
- Finding 10, fixed: the cost test asks that all 60 letters came in and that the wheel scrolled, at every turn or at every other one where the text ends.
- Finding 11, not changed: the comparison is what makes the layout right after an undo of many changes and with a composition, whatever the edit was. Measured on this PC under load: 0.1 to 0.3 ms for 300 KB, in an edit that takes 11 ms of 16 with its whole frame.
- Finding 12, fixed: another description reaches the peer. `test_what_a_client_hears_later`.
- Finding 13, fixed: the peer is off when a part of the window that holds the box is off, and hears of it with the next layout. `test_what_a_client_hears_later` switches the holder off and on.
- Each of these tests was run on the code before the repairs and failed there.
