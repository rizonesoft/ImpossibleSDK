# D05 T02 §25: Menu presenter fallback and opening focus

## Plan self-check:

1. Each item is held against a picture or a painted pixel: the colours in all three themes with and without acrylic at three scroll places, and the frame against real WinUI after a real key.
2. Nothing is saved. A menu copies its options as it opens, so a colour changed later takes effect at the next opening.
3. Two gaps were found and filled: the ground belongs to the pop-up and not to the menu, and rows showed through under the scroll arrows. Both are in the section.
4. The focus of a menu and of a submenu was read in `FlyoutBase_partial.cpp`, `MenuFlyoutPresenter_Partial.cpp` and `MenuFlyoutSubItem_Partial.cpp` of the pinned commit.
5. `ui/controls/menu.h`, `ui/controls/menu.c`, `ui/popup.h`, `ui/popup.c`, `ui/menu_flyout.c`, `reference/Menu.cs`, `tests/fixtures/menu.c` and `tests/test_live.py` exist. No new file is made.
6. Fields are added at the end of `im_menu_options` and `im_popup_desc`, and zero keeps the old look. Applications compile the kit from source, so no binary layout is promised.
7. A first item that is disabled, a menu that scrolls, a submenu opened by key and by mouse, and a pointer opening are in the items.
8. One thread. Two menus open at once are tested for a colour each.
9. Portable C, tested on Linux and Windows. The comparison with WinUI runs in the `live` job.
10. No path, no address and no text from outside.
11. Each item names one result, a path, a `Done when:` and a cheaper substitute.
12. Refusal: a contrast theme and live acrylic take no colour of the application. Recovery: a closed menu leaves nothing behind.
13. The threat model names the platforms, who owns the options and what must not leak.

## Plan review: astra (`gpt-6.3-astra` via `codex`)

- Writer: claude
- Writer model: claude-opus-5-6
- Run: 2026-12-25T00:09:03Z
- Candidate: acd09d45d65a4d30ce82afbd516b512dad0146eb
- Effort: medium
- Lenses: plan
- Lines: 18
- Digest: 143f95ee3e120d76

1. **P2.** Keyboard opening has no complete implementation step. Lines 814 and 823 introduce `keyboard_open` but only require verification. Path: A user opens a context menu with Shift+F10 or the Menu key. Evidence: traced `ui/menu_flyout.c:603-605` sets only touch and pointer origin, while `ui/controls/menu.c:279-284,879` selects an item without enabling its focus frame. Require propagation from both keyboard triggers through the flyout and presenter, preserving unspecified programmatic opening. Test dismissal and reopening with each input method on the same instance.

2. **P2.** Submenu focus can retain the wrong input modality. Lines 812-814 and 823 omit the implementation and proof of last-input tracking. Path: A user opens by pointer and expands a submenu with Right, or opens by keyboard and expands by hovering. Evidence: traced `ui/controls/menu.c:250-256,371-374` updates keyboard state during focus movement but expands directly on Right, and `ui/menu_flyout.c:403-410` copies the original options into each level. Require per-instance modality tracking, child focus visuals, parent focus restoration on Left and Escape, and mixed-input regression tests.

3. **P2.** Theme changes can leave foreground and background on different palettes. Lines 822 and 824 require selection retention but omit the mechanism and transition tests. Path: Windows changes theme or enables high contrast while a menu or submenu remains open. Evidence: traced `ui/menu_flyout.c:404-410`, `ui/controls/menu.c:279,901` and `ui/popup.c:295-306`. The presenter copies its opening palette while the popup paints from the current surface palette. Require synchronized repainting of all open levels, preserving focus, scroll position and selection. Test light, dark, contrast and reverse transitions without reopening.

4. **P2.** The live reference can manufacture the initial focus it is supposed to prove. Lines 819, 823 and 827 need an explicit unmodified opening capture. Path: The hosted keyboard test runs against a presenter that failed to focus its first enabled item. Evidence: traced `reference/Menu.cs:112,183,204-205` explicitly focuses the first item when necessary and opens through `ShowAt`. `tests/test_live.py:4719-4742` compares scripted events. Require genuine keyboard and pointer openings, capture before corrective focus or navigation, and compare the visible frame and focused accessibility peer. Include a leading separator, disabled first item, split item and all-disabled menu.

5. **P2.** Colour samples cannot establish that rows stop beneath the scroll arrows. Lines 814, 819 and 824 omit a proof of clipping and keyboard visibility. Path: A scrolling menu places a highlighted row, text or focus frame beneath either arrow. Evidence: traced `ui/controls/menu.c:233-247,906-924`. Hit testing and reveal reserve edge space, while painting clips to the full viewport. Require tests with contrasting row content crossing both edges, verify the arrow and surrounding ground, and navigate to and invoke the first enabled item beyond the initial viewport. A few unobstructed background pixels can pass with the defect intact.

6. **P2.** The gallery and checkpoint can bypass the layer that owns the fallback. Lines 810, 821-824 and 827 omit an end-to-end popup paint requirement. Path: Calculator supplies custom colours through a real flyout while the gallery or fixture renders the presenter directly. Evidence: traced `samples/gallery/menu.c:26-27,38-43`, `ui/menu_flyout.c:424-433` and `ui/popup.c:295-306`. Require the complete options-to-popup path in the gallery and regression fixture, including two independently configured menus, unset and single-theme overrides, child levels, transparency changes and animated versus settled painting. Verify that removing descriptor forwarding fails the test.

7. **P3.** The strongest alternative is native WinUI `MenuFlyout`. Lines 808-809 and 819 should add a measurable usability advantage within this surface. Guarantee that the first actionable row is visibly revealed and immediately invokable with Enter even after a long disabled prefix, without an extra navigation key. Verify the command and restored owner focus after dismissal.

LENS plan: findings
HIGHEST: P2
PLAN: gaps
OVERALL: needs-attention

## Disposition of the plan review

1. Accepted: `keyboard_open` has an item of its own, from the menu key and Shift-F10 through the flyout to the presenter, and one menu is opened by key and by mouse in turn.
2. Accepted: the flyout remembers whether its last input was a key. A submenu opens by it, and the item that opened a submenu takes its frame back by it.
3. Accepted, and it was a fault from before: the pop-up painted its ground with the palette of the surface and the menu its text with its own. Both now take the palette of the menu, and `im_menu_flyout_set_palette` gives every open level a new one.
4. Accepted: both sides open by the menu key on the owner, and nothing sets the focus after it. The picture and the focused peer are compared. A separator, disabled rows, a split item and a menu with nothing to choose are in the portable test.
5. Accepted: rows of wide letters cross both edges, and every pixel of an edge but its arrow is held against the ground. The last row beyond the first view is reached and run.
6. Accepted for the test, which paints through the flyout and the pop-up manager with two menus, one colour of two, submenus, a change of transparency and a menu that is still opening. The gallery's small picture of a menu keeps drawing the presenter alone, since it has no pop-up and shows no colour of an application.
7. Accepted: Enter runs the first command at once after eleven rows that cannot be chosen.

## Round 1: astra (`gpt-6.3-astra` via `codex`)

- Writer: claude
- Writer model: claude-opus-5-6
- Run: 2026-12-25T00:18:26Z
- Candidate: 5e5582acef8ce0d064ef51f1422b8f4a6d848fac
- Effort: medium
- Lenses: adversarial, integration, source-defect, consistency, quality, optimization
- Lines: 34
- Digest: 5ea801603fd97194

## Adversarial: needs-attention

1. **P2.** Palette updates bypass theme validation. Path: A C or C++ application supplies an invalid theme value when updating an open flyout. Evidence: traced `ui/menu_flyout.c:294-297`. The setter copies the value into every level without the validation performed by `ui/controls/menu.c:93`. Subsequent drawing uses that value as an array index in `ui/theme.h:100` and `ui/theme.c:19`. Reproduce by passing a palette with theme `(im_theme)3` to the setter and painting the menu. Reject invalid themes before changing any level.

## Integration: needs-attention

2. **P2.** Submenus can inherit different fallback colours from their open parent. Path: An application changes its flyout options for the next opening while the current menu remains open, then expands a submenu. Evidence: traced `ui/menu_flyout.c:412,445-446`. Each level reads the mutable flyout options again. Open with a red fallback, change `f.options.fallback_light` to blue and expand a child with transparency disabled. The parent remains red and the child becomes blue, violating the opening lifetime documented at `docs/guide/drawing.md:112`.

## Source-defect: needs-attention

3. **P2.** Keyboard expansion leaves two focus frames visible. Path: Open a menu by key, navigate to a submenu and press Right. Evidence: traced `ui/controls/menu.c:321-327,945-965` and `ui/menu_flyout.c:418,442-443`. Expansion transfers focus to the child but leaves the parent's `keyboard` flag set. Both presenters draw their focus frames because drawing checks neither expansion nor actual focus ownership. The same stale parent frame survives mouse expansion from a keyboard-opened menu. This contradicts the focus transfer and return contract at `todo/05-controls/TODO-02-more-controls.md:823`.

## Consistency: needs-attention

4. **P3.** The direct-opening documentation leaves two independent input flags ambiguous. `docs/guide/drawing.md:108-110` instructs callers to set `pointer_open` for pointer opening and `keyboard_open` for keyboard opening without requiring the latter to be cleared on subsequent pointer openings. Reuse one options structure for a keyboard opening followed by a pointer opening. With both flags true, `ui/controls/menu.c:291` displays a keyboard frame while `ui/menu_flyout.c:443` applies pointer-specific automation focus. The context handler already keeps these flags mutually exclusive at `ui/menu_flyout.c:620-621`.

## Quality: needs-attention

5. **P2.** The submenu-return regression manually creates the state it should verify. Path: Keyboard navigation into and out of a submenu. Evidence: traced `tests/fixtures/menu.c:255-267`. The fixture assigns `menu->focus = 3` before expansion and `menu->keyboard = false` before return. It therefore passes with the duplicate-frame defect in finding 3. Navigate through actual input and compare both levels' focus pixels before and after collapse.

6. **P2.** The palette transition test never updates an open submenu. Path: A user changes theme while navigating a cascading menu. Evidence: traced `tests/fixtures/menu.c:205-218,259-267`. The only call to `im_menu_flyout_set_palette` occurs at depth one. Restricting the setter to the root would leave this test green despite violating the explicit every-level requirement at `todo/05-controls/TODO-02-more-controls.md:824`. Exercise the transition with a child open and verify both levels' rendered colours, selection and scroll position.

## Optimization: approve

No measured performance regression identified.

LENS adversarial: findings
LENS integration: findings
LENS source-defect: findings
LENS consistency: findings
LENS quality: findings
LENS optimization: clean
HIGHEST: P2
OVERALL: needs-attention

## Disposition of round 1

1. Fixed: `im_menu_flyout_set_palette` returns false for a palette without a valid theme and changes nothing.
2. Fixed: a submenu takes its options from the menu it opens from, not from the ones that the application may have set since.
3. Fixed: an item whose submenu is open draws no frame. While testing it a second fault of this kind came out: a row that a hover opens while half of it is out of view was moved into view as if by key, which switched the frame on.
4. Fixed: with both flags set the pointer wins, and the header and the guide say so.
5. Fixed: the test goes to the submenu with the arrows, reads the pixels of both frames, and compares the whole picture before and after.
6. Fixed: light, dark, contrast and light again with the submenu open, both levels' colours, selection and scroll place.

Each of the eight changes, taken out again one at a time, fails the test.

- Implemented: gap 1, a palette without a valid theme is refused with nothing changed, in 404a66b4a7914d2bd8b1149bb5d35280e45f96e2 at ui/menu_flyout.c:295; the portable test refuses theme 3 and NULL -> passed
- Implemented: gap 2, a submenu takes its options from the menu it opens from, in 404a66b4a7914d2bd8b1149bb5d35280e45f96e2 at ui/menu_flyout.c:414; the submenu keeps the colour after the options changed -> passed
- Implemented: gap 3, an item whose submenu is open draws no frame and a hover never switches one on, in 404a66b4a7914d2bd8b1149bb5d35280e45f96e2 at ui/controls/menu.c:948; the pixels of both frames are read in the portable test -> passed
- Implemented: gap 4, the pointer wins when both flags are set, and the guide says so, in 404a66b4a7914d2bd8b1149bb5d35280e45f96e2 at ui/controls/menu.c:291; a menu with both flags opens without a frame -> passed
- Implemented: gap 5, the test reaches the submenu with the arrows and compares the whole picture before and after, in 404a66b4a7914d2bd8b1149bb5d35280e45f96e2 at tests/fixtures/menu.c:259; the test fails with the fault of gap 3 put back -> passed
- Implemented: gap 6, light, dark, contrast and light again with the submenu open, in 404a66b4a7914d2bd8b1149bb5d35280e45f96e2 at tests/fixtures/menu.c:270; the test fails when only the root takes the palette -> passed

## Completion review: astra (`gpt-6.3-astra` via `codex`)

- Writer: claude
- Writer model: claude-opus-5-6
- Run: 2026-12-25T00:28:52Z
- Candidate: c48686bb6a0c34428af976d3e1849910f0294500
- Effort: low
- Lenses: plan-delivery, record, excellence
- Lines: 34
- Digest: 4efcff9e3558be3f

## Part 1. Completeness

1. **present** Per-instance fallback colours, lifetime and zero-initialized defaults. `ui/controls/menu.h:62-69`, `tests/fixtures/menu.c:146-234`.
2. **present** Calculator’s approved light and dark colours, with acrylic and system contrast taking precedence. `ui/popup.c:297-310`, `tests/fixtures/menu.c:419-559`.
3. **present** Scroll edges expose the presenter ground without underlying rows showing through. `ui/controls/menu.c:931-946`, `tests/fixtures/menu.c:131-201`.
4. **present** Initial keyboard focus skips disabled entries and distinguishes keyboard and pointer openings. `ui/controls/menu.c:288-291`, `ui/menu_flyout.c:624-627`, `tests/fixtures/menu.c:286-325`.
5. **present** Submenu focus transfer, return and inherited appearance. `ui/menu_flyout.c:277-281,414-425`, `tests/fixtures/menu.c:256-312`.
6. **present** Open-menu palette replacement, selection and scroll preservation, including rejected palettes. `ui/menu_flyout.c:294-299`, `tests/fixtures/menu.c:270-285`.
7. **present** Real keyboard-opening comparison before the first navigation key. `reference/Menu.cs:186-212`, `tests/fixtures/control_shots.c:858-881`, `tests/test_live.py:4978-4995`. The hosted comparison remains unexecuted on this candidate.
8. **present** Review evidence records the six corrections and their regression checks in `docs/reviews/05-controls/D05-T02-s25.md:112-121`. No premature stamp or claimed hosted pass was found.

Application commands, persistence, settings and record recovery are outside this control’s declared adjacency. `todo/05-controls/TODO-02-more-controls.md:20-26`.

**Verdict:** The implementation covers the specified checklist. Final visual fidelity remains unverified pending the hosted live job. This was a read-only source review. I did not independently rerun the portable tests.

## Part 2. Excellence

COMPETITOR: Microsoft Calculator for Windows 11, version 11.x

Microsoft Calculator provides native Windows menu navigation, system-theme integration and keyboard focus feedback.

1. **P3.** Demonstrated visual superiority remains unestablished. The candidate targets native fidelity, and its hosted comparison has not run. Target zero unexpected visual differences across all 496 generated light and dark presenter cases, with the initial keyboard frame independently visible. `in-scope`.

The common keyboard path requires one opening keystroke and no navigation keystroke to identify the initial selection, matching the competitor’s interaction model. I could not establish comparative rendering speed, actual contrast, scaling fidelity or screen-reader behaviour from the available execution evidence. File recovery is inapplicable.

## Gap list

1. **P3.** Demonstrate initial-focus and presenter fidelity against real WinUI on the candidate, with zero unexpected differences across the 496 light and dark presenter cases. `in-scope`. The hosted job is pending because pushes are on hold.

LENS plan-delivery: clean
LENS record: clean
LENS excellence: findings
HIGHEST: P3
COMPLETION: gaps

- Implemented: gap 1, the presenters in light, dark and contrast and the first frame equal real WinUI on the hosted machine, in d8aee5347ce75ad528cb7b82a5a82e732cc8450e at tests/test_live.py:4978; Build 51765883737, test_live_menu_presenters -> ok
