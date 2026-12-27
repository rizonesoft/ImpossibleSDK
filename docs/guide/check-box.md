<!-- page: group="Impossible UI" order=2 sources=ui/controls/check_box.h,ui/controls/check_box.c,ui/button.h,ui/check_box.c,ui/controls/button.h,samples/gallery/check_box.c,tests/fixtures/check_box.c,tests/check_box_window.py,reference/cases/check_box.json reviewed=2026-12-27 -->
# Check boxes

How do you let the user turn something on or off? Use `im_check_box` from `ui/controls/check_box.h`. It is a button with a state, so everything that you know from [buttons](site:button.html) works here too: the click, the name, a command and the scope of a dialog.

## How do you make one?

Begin it, give it the node that has its place, and set its label. The gallery makes each of its check boxes this way:

```c from=samples/gallery/check_box.c
        im_check_box_attach_node(box, node, &look->palette);
        if (i > GALLERY_ALL) (void)im_check_box_set_parent(box, &page->boxes[GALLERY_ALL], 0u);
        ok = im_check_box_set_label(box, font, labels[i], length(labels[i])) &&
```

The label is yours: the box does not copy it, so keep it as long as the box shows it. Run `gallery --check-box` to try all of them.

Pass every input event on with `im_check_box_handle_event`, and draw with `im_check_box_draw`. While `im_check_box_next_delay_ms` returns true, draw again after that time: the mark is on its way. A step of the mark begins with the picture that follows the change, so a state that comes and goes between two pictures shows nothing.

## What does the user do?

A press on the box, on the label or in the room beside it changes the state, and so does Space. Enter is left to the default button of the dialog. With two states the plus of the number pad turns the box on and the minus turns it off.

`on_checked` tells the new state, and after that `on_click` tells the click. The state changes first, so your click handler reads the new one. You may change this box or another from either call. Two handlers that keep turning each other over are stopped after eight rounds, so they can not end the program.

## How do you show that only some are on?

There are two ways to the third state, and they are for different things.

- **The user may choose it.** `im_button_set_three_state` lets the clicks go from off to on, to mixed and back to off.
- **It comes from other boxes.** `im_check_box_set_parent` puts a box below another. The one above is on when all below it are on, off when none is, and mixed otherwise. A click on it turns all of them on, or off when one of them was on. When a handler sets one of them on the way, that choice stays.

A box below that is not available keeps its state when the one above is clicked, and it still counts. Say in your own words how many are on, and a screen reader reads it with the box above:

```c from=samples/gallery/check_box.c
    page->boxes[GALLERY_ALL].on_count = count_in_words;
```

## What if a box can not be used yet?

Say why. `im_button_set_enabled` greys it out, and the help text of its peer tells a screen reader what to do first:

```c from=samples/gallery/check_box.c
    im_button_set_enabled(&page->boxes[GALLERY_CORRECT].button, on, page->now);
    (void)im_peer_set_help_text(&page->peers, page->ids[GALLERY_CORRECT], on ? "" : WHY, on ? 0u : sizeof WHY - 1u);
```

## How much room does it need?

Ask `im_check_box_measure` with the width that you have. A box is at least 120 by 32 units. A long label goes on as many lines as it takes, and the box stays in the middle of the height. The user's text size makes the text larger and leaves the box as it is.

A list or a menu that only needs the picture of a box, without behaviour, can call `im_draw_check_box` from `ui/button.h`.

## How do we know that it is Windows 11's?

The `live` job draws every state with real WinUI in dark, light and contrast at 100, 150, 200 and 300 percent and compares the pictures (`tests/check_box_window.py`). It plays the same mouse, keys, finger and pen on both, and holds the line of the mark at ten moments against WinUI's own drawing. Turning on takes 19 frames of 1/60 s, turning off takes 4, and mixed appears at once.

Two things are different on purpose. Boxes that belong together are a pattern of the WinUI Gallery that each program writes itself, and here it is part of the control. A user who turns animations off sees the end of each step at once.
