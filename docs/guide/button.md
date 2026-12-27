<!-- page: group="Impossible UI" order=1 sources=ui/button.h,ui/check_box.c,ui/engine.h,ui/peer.h,ui/controls/button.h,ui/controls/toggle.h,ui/controls/text_box.h,ui/controls/listview.h,ui/sources.json,ui/draw.c,tests/test_ui.py,reference/App.xaml.cs,tests/reference/cases.json,tests/fixtures/control_shots.c,tools/winui/resources.py,reference/Menu.cs,tests/menu_window.py,ui/controls/menu.c,samples/gallery/buttons.c,reference/cases/buttons.json,tests/button_window.py,tests/fixtures/button_callers.c reviewed=2026-12-25 -->
# How a control is compared

How do we know it looks like Windows 11? A small program draws the same control with real WinUI 3, and the tests compare the two pixel by pixel.

## What is compared today?

The standard and the accent button, at rest, hovered, pressed and disabled, dark and light (sixteen cases at 100 percent, without text), plus ten white-on-black corner radius probes (radii 4, 8 and 16 at scales 1, 1.5 and 2, and an asymmetric 40 by 20 probe with a single radius-16 corner) are compared pixel by pixel against `control-shots.exe`. Additional multi-scale (150, 200 and 300 percent), RTL, SDK-owned icon, disabled-property, and scripted input captures live in the same verified store (`tests/reference/cases.json`), alongside the five-scale (100, 125, 150, 200 and 300 percent) panel layout oracle (`tests/fixtures/layout_reference.json`) for `Grid`, `StackPanel`, `Border`, `ContentPresenter`, and instantiated `Button` templates. A button that WinUI laid out on a display that stood at 150 percent (`tests/fixtures/native_dpi.json`) has the same whole pixels here.

The live comparison checks each ListView label against the requested font family before storing a frame. The control fixture calls `im_draw_check_box` for the two-state CheckBox indicator. It uses the theme's size, stroke and glyph colours for normal, hover, pressed and disabled states. The local tests check the disabled mark against its fill and the indicator position in both reading directions.

For menus, `reference/Menu.cs` sets the shortcut font before WinUI measures the shared column. The WinUI caption style otherwise chooses its own font. The SDK measures the label and shortcut at their respective body and caption sizes using the supplied font’s metrics. The live comparison checks the font and all four edges of the label and shortcut rectangles in both reading directions. It also checks the ordered focus and command events and the state of each automation peer.

The `live` job of `build.yml` compares fresh WinUI captures with the stored ones on each Build. Run `IMPOSSIBLE_DISPLAY=desktop python3 reference/run.py --update-store` to atomically refresh `tests/reference/`.

| Part | May differ by |
| --- | --- |
| Straight edges and fills | 1 of 255, which is rounding |
| Corners of the standard button (dark) | 3 of 255 |
| Corners of the standard button (light) | 6 of 255 |
| Corners of the accent button | 14 of 255 |
| White-on-black radius probes | 40 of 255 |

The `test_buttons_match_real_winui` test in `tests/test_ui.py` checks these limits. The fixture draws each button with this call.

```c from=tests/fixtures/control_shots.c
                im_draw_button(&surface, (im_rect){20 * pad, 16 * pad, 140 * pad, 48 * pad}, (im_button_style)style, (im_button_state)state);
```

## Which kinds of button are there?

One type, `im_button`, is four kinds. `im_button_init_kind` picks one, and `im_button_init` still gives the standard button.

| Kind | What it does |
| --- | --- |
| `IM_BUTTON_KIND_STANDARD` | Clicks as the pointer, Space or Enter is let go. It has the accent and the subtle style too |
| `IM_BUTTON_KIND_REPEAT` | Clicks as it goes down, again after 500 ms, and then every 33 ms while it is held |
| `IM_BUTTON_KIND_TOGGLE` | Goes from off to on, and to a third state where you allow one, before it tells the click |
| `IM_BUTTON_KIND_HYPERLINK` | Gives its address to your function after the click |

Run `gallery --buttons` to try all four. The text of every kind can have a symbol before it, and `im_button_set_name` names a symbol that stands alone for a screen reader. Keep the memory of a label, a name and an address until you set another: the button does not copy them.

A repeat button ends its own repeating when your click disables it. The click that disables a button is still finished, with its command and address, as in WinUI, so you can disable a button in its click against a second one. This is the gallery's, which counts to ten:

```c from=samples/gallery/buttons.c
    page->count++;
    if (page->count == GALLERY_MOST) im_button_set_enabled(button, false, page->now); /* ends the repeating too */
```

A hyperlink button opens nothing by itself. Your function gets the address, and what it returns stays in `open_result`, so your program can say that a link was refused:

```c from=samples/gallery/buttons.c
    if (page->buttons[GALLERY_TOGGLE].check != IM_BUTTON_ON) {
        link_says(page, REFUSED, IM_NOTIFY_ACTION_ABORTED);
        return false;
    }
    page->opened = address; /* a program would hand it to the system here */
    link_says(page, OPENED, IM_NOTIFY_ACTION_COMPLETED);
    return true;
```

Tell a screen reader too, with what the user can do about it. The gallery sets the link's help text and raises a notification:

```c from=samples/gallery/buttons.c
    (void)im_peer_set_help_text(&page->peers, link, text, length(text));
    (void)im_peer_raise_notification(&page->peers, link, kind, IM_NOTIFY_MOST_RECENT, text, length(text), "link");
```

A command of `ui/command.h` gives a button its label, its symbol and whether it can be used. While it can not, a screen reader reads the command's description as the reason. Enter reaches the default button of a scope from anywhere on the page, unless the button with the focus takes it:

```c from=samples/gallery/buttons.c
    im_button_scope_set_default(&page->scope, &page->buttons[GALLERY_CLEAR]); /* Enter reaches it from anywhere on the page */
```

Call `im_button_step_repeat` from your tick, and `im_button_next_delay_ms` for the time until the next one. The `live` job holds the kinds against real WinUI in every state and theme, with the same mouse, keys, finger and pen (`reference/cases/buttons.json`). In a contrast theme the text stands on a plate of the window's colour, as Windows draws it, so that it can be read on a checked button too.

A check box is a button of its own kind, with its own page: [Check boxes](site:check-box.html).

## How are corners smoothed?

Corner clamping follows WinUI's `CGeometryBuilder::CalculateRoundedCornersRectangle`, which partitions adjacent corner radii proportionally along each shared edge. Each quarter-circle arc is represented as a cubic Bezier (`kappa = 4*(sqrt(2)-1)/3`) and flattened in 16.16 fixed point into `N = 2^k` chords by Wang's formula at Direct2D's `0.25` px flattening tolerance (`N = 2` up to 2.9 px, `N = 4` up to 11.6 px, `N = 8` up to 46.4 px, `N = 16` up to 185.6 px, scaling up to `N = 256` for signed 16.16 radii under 32,768 px). The remaining difference on probe corners comes from Direct2D's GPU per-primitive triangle antialiasing, which varies by 8 to 24 of 255 across the four corners of a symmetric probe (4-way reflection floor of 4 to 12). On accent buttons, the measured corner limit of 14 of 255 stands on horizontal and vertical reflection symmetry (not diagonal symmetry).

## Where do the values come from?

From WinUI's MIT source at a pinned commit, generated into [theme values](site:values.html). Where a copy of that source is at hand, the tests fail when the generated file is not what it gives. No Microsoft font, icon, picture, sound or wording is used.
