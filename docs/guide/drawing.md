<!-- page: group="Guide" order=2 sources=ui/draw.h,ui/simd/simd.h,ui/theme.h,ui/accent.h,ui/resources.h,ui/shadow.h,ui/material.h,ui/button.h,ui/check_box.c,ui/engine.h,ui/peer.h,include/impossible/uia.h,abi/engine.json,ui/controls/button.h,ui/controls/toggle.h,ui/controls/text_box.h,tests/fixtures/text_guide.c,ui/controls/scroll_view.h,ui/scroller.h,ui/controls/scroll_bar.h,samples/gallery/scroll_bar.c,ui/scroll_pane.h,samples/gallery/scroll.c,ui/controls/calendar_view.h,ui/calendar_text.h,ui/calendar_days.h,include/impossible/calendar.h,samples/gallery/calendar_view.c,ui/controls/listview.h,ui/controls/tooltip.h,ui/controls/title_bar.h,ui/controls/menu.h,ui/menu_flyout.h,ui/controls/content_dialog.h,samples/gallery/content_dialog.c,ui/controls/navigation_view.h,tests/fixtures/nav_guide.c,samples/gallery/navigation_view.c,ui/controls/info_badge.h,samples/gallery/info_badge.c,ui/sources.json,ui/tree.h,ui/layout.h,ui/panels.h,ui/clip.h,ui/layer.h,ui/animate.h,ui/transition.h,ui/states.h,ui/host.h,ui/dirty.h,ui/frame.h,ui/transform.h,ui/picture.h,ui/placement.h,ui/popup.h,ui/focus.h,ui/input.h,ui/gesture.h,ui/command.h,ui/accelerator.h,ui/access_key.h,ui/list.h,ui/list_view_model.h,ui/selection_model.h,ui/path.h,ui/icon.h,ui/icon_data.h,ui/gradient.h,ui/font.h,ui/font_variable.h,ui/fontset.h,ui/fallback.h,ui/fallback.c,fonts/fallback.json,ui/glyphs.h,ui/gsub.h,ui/gpos.h,ui/bidi.h,ui/breaks.h,ui/paragraph.h,ui/caret.h,ui/text.h,include/impossible/fonts.h,parts/deflate/deflate.h,parts/deflate/deflate.c,parts/png/png.h,parts/png/write.c,parts/bmp/bmp.h,parts/bmp/write.c,parts/ico/ico.h,parts/ico/read.c,parts/ico/write.c,cmake/ImpossibleSDK.cmake reviewed=2026-12-26 -->
# Drawing

How do you draw Windows 11's shapes and colours? Describe your canvas as a surface, then fill shapes with the brushes of the theme.

## What does a button take?

```c program=drawn_button window tier=1
#include <impossible/window.h>
#include "button.h"

static void paint(im_window *window, im_canvas *canvas) {
    (void)window;
    im_surface surface = {
        .pixels = canvas->pixels, .width = canvas->width, .height = canvas->height, .stride = canvas->width,
        .palette = {.theme = IM_DARK, .slot = {[IM_SLOT_ACCENT_COLOR_LIGHT_2] = 0xFF60CDFF}},
        .scale = (im_fixed)(canvas->scale * IM_ONE),
    };
    for (int i = 0; i < canvas->width * canvas->height; i++)
        canvas->pixels[i] = 0x00202020;
    im_fixed unit = surface.scale;
    im_draw_button(&surface, (im_rect){20 * unit, 20 * unit, 140 * unit, 52 * unit}, IM_BUTTON_ACCENT, IM_REST);
}

int im_main(void) {
    im_window window = {.title = L"A button", .width = 320, .height = 120, .paint = paint};
    return im_window_run(&window, false) ? 0 : 1;
}
```

The button draws its ground and border, without text yet. [Controls](site:controls.html) says what is planned.

For a check box that the user works with, use the control in [Check boxes](site:check-box.html). For its picture alone, two-state, call `im_draw_check_box` from `ui/button.h` with the same device-space bounds and button state, the checked and right-to-left flags, and an allocator for the checkmark. The box sits at the leading edge of the bounds. The theme supplies its dimensions and the colours of the fill, stroke and mark.

## What are the numbers?

Positions are `im_fixed`: 16 bits before the point and 16 after, so `IM_ONE` is one pixel. Multiply sizes given at 100 percent by the surface's scale. There is no floating point in Impossible UI, because an operating system's kernel is built without it. All of it is drawn by the processor. A picture that the graphics card draws comes from the `gpu` part, and [`samples/gpu/main.c`](../../samples/gpu/main.c) shows one.

## Where do the colours come from?

From WinUI's own theme, as [brushes](site:api-theme.html) for dark, light and contrast. The user chooses the accent and the contrast colours, so the program puts them in the palette's slots (either verbatim from Windows via `im_accent_set_os_shades` or derived in fixed-point Q24 HSL via `im_accent_derive` / `im_accent_fill_palette` in `ui/accent.h`, and with all four Windows 11 contrast presets `Aquatic`, `Desert`, `Dusk`, and `Night Sky` via `im_palette_init_contrast` in `ui/resources.h`). Set per-subtree `RequestedTheme` with `im_node_set_requested_theme` (rejecting system-wide `IM_REQ_THEME_CONTRAST` on nodes) and per-subtree accent overrides with `im_node_set_subtree_accent`, override individual WinUI brush or numeric value keys per subtree with `im_resources_set_brush_override_by_name` / `im_resources_set_value_override_by_name`, attach resource context to state machines via `im_states_set_resource_context`, and restyle a live tree in place on `IM_THEME_CHANGED` with `im_resources_restyle_tree` without losing focus, selection, scroll position, text, or explicit local padding/border overrides (clear local overrides with `im_node_clear_local_padding` / `im_node_clear_local_border_thickness`).

## How do clips and opacity layers work?

Attach an `im_layer_ctx` to an `im_surface` with `im_layer_init`, passing a caller-supplied `im_allocator` and a live buffer `memory_limit`. Push rectangular or rounded clips with `im_layer_push_clip_rect` and `im_layer_push_clip_rounded` (calling `im_layer_pop_clip` only when push returned `true`; fractional clip rectangles are intersected exactly in 64-bit fixed point via `im_clip_pixel_coverage_range`, including wide surfaces of 32,768 pixels or more), and push bounded group-opacity layers with `im_layer_push`. Every `im_fill`, `im_fill_argb`, `im_stroke`, `im_draw_button`, `im_shadow_draw` (`ui/shadow.h`: pinned `DropShadowRecipe.h` hollow directional+ambient elevation shadows cached in an LRU `im_shadow_cache` with `im_shadow_outset` for dirty bounds), and `im_material_draw` (`ui/material.h`: Mica, Mica Alt, and Acrylic region recording into `im_material_list` plus theme/contrast/transparency-off fallback painting) honours the active clip and layer automatically. Each recorded `im_material_region` carries its local `bounds`, its `device_bounds` after the surface transform, the clip and group `opacity` in force, whether a rounded or layer clip, nonzero corner radii, a rotated/skewed transform, or a fractional clip inside the surface disqualifies whole-client backdrop eligibility (`has_nonrect_clip`), its `tint_argb` and `fallback_argb`, and whether the user's settings force the fallback (`forced_fallback`: transparency effects off or a contrast theme). Hand a frame's list to the host with `im_host_present_materials` (`ui/host.h`, host table version 3), read the transparency preference with `im_host_transparency_enabled`, and read the active Light/Dark/Contrast system palette with `im_host_system_palette`; both `im_material_draw` and the Windows host share `im_material_region_covers_client` to decide whether a window backdrop covers the whole client cleanly, leaving active whole-client backdrop pixels transparent for Windows and painting the fallback otherwise. Shadow mask planes come from the cache's allocator or the layer allocator; with neither, `im_shadow_draw` handles planes up to 8 KiB only. When `im_layer_push` returns `IM_LAYER_OK` or `IM_LAYER_FALLBACK` (when `memory_limit` or the allocator refuses the offscreen buffer and direct-draw fallback runs instead), pair it with `im_layer_pop`; if it returns `IM_LAYER_ERR`, nothing was pushed.

## How do visual states and animations run?

Initialize an `im_state_machine` with `im_states_init` for any compiled WinUI control template (`IM_TEMPLATE_BUTTON`, `IM_TEMPLATE_TOGGLE_SWITCH`, `IM_TEMPLATE_TEXT_BOX`, `IM_TEMPLATE_LIST_VIEW_ITEM_EXPANDED`, and others) and transition groups with `im_states_go_to(sm, state_name, now_ms)` using a caller-supplied millisecond clock. Cubic Bezier key splines (`im_spline_eval_ratio`, Q30 `im_spline_lerp_fixed_ratio`), keyframe tracks (`im_anim_eval_fixed`, `im_anim_eval_color`, `im_anim_eval_object`), theme animations (`Reposition`, `FadeIn`, `FadeOut`, `DragOver`, `DragItem`, `DropTarget`), generated return transitions, straight-ARGB `BrushTransition` fades (`im_brush_transition`), and named WinUI theme transitions in `ui/transition.h` (`Entrance`, `Popup` open/close, `AddDelete` with detached BGRA exit-ghost snapshots (`im_transition_on_delete_isolated` / `im_transition_controller_set_renderer` for isolated per-pixel-alpha captures painted via clip-aware `im_transition_ghosts_draw`), `Reposition`, `Reorder`, `Content`, and `NavigationThemeTransition` bare-Entrance or `DrillIn`/`DrillOut` incoming+outgoing tracks with pinned opacity splines, scope-aware `im_transition_scope` declarations populated during `im_tree_instantiate_template`/`im_tree_instantiate_custom_template_ex`, tree-connected `im_transition_controller` (fed by post-layout `im_tree_queue_reposition` / `im_tree_flush_repositions`), endpoint-pair zero-jump `im_transition_retarget`/`im_transition_reverse`, and distinct `transition_transform`/`transition_opacity` that preserve authored `RenderTransform` and `Opacity`) run entirely in portable integer fixed-point math. Call `im_states_set_reduced_motion(sm, true, now_ms)`, `im_transition_set_reduced_motion(tr, true, now_ms)`, or owner-level `im_transition_controller_set_reduced_motion(ctrl, true, dl, now_ms)` to snap active and delayed transitions and clear exit ghosts immediately while governing future transitions, `im_states_apply_to_tree` to project layout-affecting visual-state values onto an `im_tree` without losing underlying local values, and `im_states_draw_button` to render a Button directly from its active state machine.

## How does the portable engine talk to the host?

Every system-owned service (memory, monotonic clock, clipboard, pointer cursor, caret blink timing, input method, the kind of text that is wanted, opening URLs, sound, file pickers, screen-reader announcements, backdrop materials, owned non-activating pop-ups, and system appearance and user settings) goes through a single versioned and sized `im_host` callback table (`ui/host.h`, `ui/host.c`), paired with portable integer multi-monitor pop-up placement in `ui/popup.h` (`im_popup_scale_dip`, `im_popup_select_monitor`, `im_popup_place`). Every untyped pointer across `im_host`, `im_allocator`, `im_frame_step`, shader callbacks, and image decoder allocators is marked `IM_MEMORY` (allocated bytes) or `IM_CONTEXT` (caller-owned callback context). Hosts built for an older smaller table version are accepted by `im_host_accept` (with each version capped at `IM_HOST_V1_SIZE` through `IM_HOST_V7_SIZE` regardless of backing size), missing callbacks are refused by exact name through `im_host_require`, and every `im_host_*` wrapper returns a defined safe result and clears output buffers on error or cancellation. On Windows, call `im_win_host_init` (`include/impossible/win_host.h`, `src/host.c`) to fill the Tier 0/1 memory, monotonic time, cursor, caret blink rate, material, system palette, pop-up, `appearance` (`include/impossible/appearance.h`, `src/appearance.c`), and `number_format` (`include/impossible/settings.h`, `src/settings.c`, reading live user regional number formatting via `GetLocaleInfoEx` and refreshing on `WM_SETTINGCHANGE` `"intl"` with `IM_NUMBER_FORMAT_CHANGED` / `IM_INPUT_NUMBER_FORMAT_CHANGED`), and `announce` (raising UI Automation notification events dynamically when a client listens, without adding Tier 2 imports) callbacks bound to your `im_window`, and call `im_win_host_add_clipboard` (`include/impossible/clipboard.h`, `src/clipboard.c`) in Tier 2 programs to attach `clipboard_get_utf8` (supporting `(NULL, 0)` zero-allocation length queries and UTF-8 character-boundary truncation) and `clipboard_set_utf8` without pulling Tier 2 imports into Tier 1 binaries. Apply a live `im_appearance` snapshot to a portable tree with `im_resources_apply_appearance` (`ui/resources.h`, combining `im_resources_restyle_tree`, `im_states_set_reduced_motion`, and `im_resources_apply_text_scale` for 100 to 225 percent text-only scaling honouring `IsTextScaleFactorEnabled`), scale text styles with `im_text_style_scaled` / `im_paragraph_apply_text_scale`, refresh a focused caret with `im_caret_blink_refresh_rate`, and update double-click timing and wheel scroll lines via `im_input_router_apply_appearance` and `im_input_wheel_lines`.

## How do dirty rectangles and frame timing work?

Collect damaged device-pixel regions from an `im_tree` with `im_dirty_collect_tree` (`ui/dirty.h`, `ui/dirty.c`), which drains detached or destroyed subtree bounds from `tree->pending_damage`, scales logical bounds by the display scale with outward pixel rounding before clipping, marks the full viewport dirty on scale changes, and merges rectangles down to at most `IM_DIRTY_MAX_RECTS` (16) using exact minimum added waste area. For scrolling a clipped backing-buffer region where nothing in the copy source is already dirty, call `im_dirty_scroll_pixels` to shift unchanged pixels in-place, append only the newly exposed strip(s) to the dirty list (falling back to marking the clipped scroll area dirty while preserving unrelated damage whenever pending damage intersects the copy source or a full-page scroll leaves no overlap, and leaving `out_present_rect` empty for a zero-distance no-op), and return `out_present_rect`: the caller repaints only the emitted dirty strips into the backing buffer and presents the full `out_present_rect` so shifted pixels reach the screen. Optional host SIMD row kernels (`ui/simd/draw_sse2.c`, declared optional in `parts.json` and built in the separate `ImpossibleUISimd` target so portable `ImpossibleUI` stays free of SSE/FP instructions) are selected at runtime during quiescent drawing via `im_draw_set_simd_ops(im_simd_sse2_ops())` (with the table kept alive and immutable until deselected) and deselected back to portable scalar rows via `im_draw_set_simd_ops(NULL)`; diagnostic fast-path counters are opt-in via `im_draw_set_stats_enabled(true)` (default off for lock-free concurrent draws). Drive repaint scheduling with `im_frame_scheduler` (`ui/frame.h`, `ui/frame.c`): `im_frame_step` requests a one-shot frame (`im_frame_request_fn`, returning `true` when accepted by the host) only while damage, an active animation, or a settled final frame is owed, acknowledges only the painted generation via `im_frame_begin_paint` and `im_frame_on_painted` so damage or settlement queued during paint is never lost, and makes zero calls while the window is idle.

## How do transforms, pictures, and pointer hit-testing work?

Construct 2D affine transforms in Q30 signed 64-bit fixed point with `ui/transform.h` (`im_transform_translate`, `im_transform_scale`, `im_transform_rotate`, `im_transform_skew`, `im_transform_composite`, `im_transform_multiply`, `im_transform_invert`, `im_transform_viewport_bounds_q30`). Set `surface->transform` to rasterize filled shapes, gradient strokes, zero-padded bilinear alpha-mask glyphs (`im_draw_alpha_mask`), and premultiplied pictures (`im_picture_draw`, `im_picture_draw_nine_slice` in `ui/picture.h`) through any invertible transform while honouring `surface->layers` clips and group opacity via `im_layer_blend_premul_pixel`. Attach a `RenderTransform` to an `im_node` with `im_node_set_render_transform` (or let `im_states_apply_to_tree` project compiled `RenderTransformOrigin` and named transform animations automatically) and declare any visual paint overhang (such as `im_draw_alpha_mask_outset` for magnified A8 masks) with `im_node_set_paint_outset` so painting (`im_node_device_transform`), dirty-rectangle collection (`im_dirty_collect_tree`, tracking transformed or outset node damage directly in viewport-clipped device pixels with wide integer-pixel clips via `im_clip_push_irect` and `im_layer_push_clip_irect`), and device-pixel pointer hit-testing (`im_input_hit_test`, `im_input_to_local` in `ui/input.h`) share the exact same transform chain. Its 128-bit divisions call no compiler runtime and are fast enough for one in each pixel of a gradient.

Use `im_picture_draw` from `ui/picture.h` to place a picture in a rectangle. The shared `im_stretch` type lives in `ui/draw.h`, so a renderer can select a fit without loading the template engine. Choose `IM_STRETCH_UNIFORM` to keep the whole picture visible or `IM_STRETCH_UNIFORM_TO_FILL` to cover the rectangle while preserving the aspect ratio.

## How do paths, arcs, gradients, and extended panels work?

Extend `ui/layout.h` with `ui/panels.h` (`im_panels_measure_override`, `im_panels_arrange_override`) for `Canvas` (with lazily cached stable `Canvas.ZIndex` paint order via `im_node_paint_order`, `im_node_sorted_children`, and `im_states_draw_tree`, plus matching reverse hit-testing), `Viewbox` (with single-child enforcement, shared `im_stretch` from `ui/template.h`, and an independent `viewbox_transform` that preserves a child's `RenderTransform` and RTL placement), `UniformGrid`, `WrapPanel` (matching pinned `WrapPanel.cpp`), `RelativePanel` (node-owned unbounded name-based sibling resolution with precedence-aware chain sizing and cycle/missing-target diagnostics via `im_layout_last_error`), `VariableSizedWrapGrid` (compact bitset occupancy-map span placement, child-zero automatic sizing, zero-allocation arrange reusing measured placements, and `HorizontalChildrenAlignment`/`VerticalChildrenAlignment` including `Stretch`), `ItemsWrapGrid`, and `ItemsStackPanel` (variable containers, group headers, and `GroupPadding`), all mirrored right-to-left under `IM_FLOW_RTL`.

Build fixed-point vector paths with `ui/path.h` (`im_path_move_to`, `im_path_line_to`, `im_path_quad_to`, `im_path_cubic_to`, `im_path_arc_to`, `im_path_arc_angles`, `im_path_close`, `im_node_set_path_intrinsic_bounds`) or zero-copy static `im_path_data` tables (sharing `im_path_seg` with `ui/template.h`, range-checked against `im_template_tables.path_seg_count` and `dash_value_count`, including SDK-owned `im_path_sdk_checkmark`, `im_path_sdk_window_maximize`, and `im_path_sdk_window_restore`), with compiled `IM_ELEM_PATH` painting (including arbitrary-length compiled `StrokeDashArray`, `StrokeDashOffset`, `StrokeDashCap`, and multi-stop theme gradient brushes via `im_path_draw_stretched_shaded`) via `im_states_draw_path_node`. Fill paths with `im_path_fill_argb` or `im_path_fill_shaded` using 16-subscanline analytic horizontal coverage (`IM_FILL_EVEN_ODD` or `IM_FILL_NON_ZERO`), and stroke paths in local space before `surface->transform` with `im_path_stroke_argb` or `im_path_stroke_shaded` (supporting Flat, Square, Round, and Triangle caps, Miter with `miter_limit`, Bevel, and Round joins, and `dash_array`/`dash_offset`). Evaluate and paint WinUI 3 `LinearGradientBrush` and `RadialGradientBrush` (`Center`, `RadiusX`, `RadiusY`, `GradientOrigin`, `IM_MAPPING_RELATIVE`/`IM_MAPPING_ABSOLUTE`, `IM_SPREAD_PAD`/`IM_SPREAD_REFLECT`/`IM_SPREAD_REPEAT`, straight-alpha sRGB stop interpolation) over rounded rectangles (using `im_shape_contains` under transforms) and paths with `ui/gradient.h` (`im_gradient_fill_rect_linear`, `im_gradient_fill_rect_radial`, `im_gradient_fill_path_linear`, `im_gradient_fill_path_radial`, `im_gradient_stroke_path_linear`, `im_gradient_stroke_path_radial`).

| Call | What it does |
| --- | --- |
| [`im_fill`](site:api-draw.html#im_fill) | Fills a rounded shape with a brush, fitting adjacent radii proportionally along each edge |
| [`im_stroke`](site:api-draw.html#im_stroke) | Draws the line between a shape and the same shape moved in (`im_stroke_argb` takes a straight ARGB colour) |
| [`im_inset`](site:api-draw.html#im_inset) | Moves a shape's edges in |
| [`im_value`](site:api-theme.html#im_value) | A number of the theme, such as a corner radius |

## Fixed-point text

`ui/font.h` parses TrueType (`glyf`/`loca`, simple and composite glyphs), TrueType Collections (`ttcf`), and non-CID OpenType CFF v1 (`OTTO`, Type 2 charstrings with local/global subroutines and hint masks; CFF2, CID-keyed CFF, and deprecated `seac` are refused) directly from caller-owned memory with bounds checks, full `cmap` Format-4/12 and `loca` structural validation, `post` underline and `OS/2` strikeout decoration metrics (with documented fallbacks when absent and strict refusal on truncated tables), the horizontal header’s ascender-to-descender distance in `hhea_height`, a content-and-face-index `face_id`, and per-glyph complexity limits, scaling outlines in 64-bit integer fixed point (using `__int128` intermediates for CFF 16.16 conversion) and rasterising them through `im_path_fill_argb` or an attached `im_glyph_cache` (`im_surface.glyphs`; `im_font`, `im_font_metrics` returned by value from `im_font_get_metrics`, and `im_surface` changed layout, so all objects allocating, embedding, or calling `im_font_get_metrics` must be rebuilt together against the updated headers). `ui/glyphs.h` provides an O(1) hash + intrusive doubly-linked LRU cache strictly bounded by `max_bytes` across all cache-owned allocations, keyed on `(face_id, canonical_axes, size_px, glyph_id, phase_x)` with exact 64-bit Q30 device-space snapping (quarter-pixel X, whole-pixel Y, pure-translation folding, and scale/rotate/skew bypass), storing full unclipped 17-bit `[0, IM_ONE]` coverage from `im_path_rasterize_coverage` and replaying it byte-for-byte through `im_path_blend_coverage` across clips and opacity layers, with `im_glyph_cache_invalidate_face` and `im_glyph_cache_clear`. `ui/fontset.h` validates and indexes caller-owned font faces in portable fixed point, matches `(family, weight, stretch, slope)` with DirectWrite's WWS rules, and refuses damaged or truncated font buffers cleanly in favour of a designated fallback face. Pinned open-source Selawik (SIL OFL 1.1), Cascadia Code (SIL OFL 1.1), Lato (Regular, Semibold, Bold; SIL OFL 1.1), and Liberation Sans Bold (SIL OFL 1.1) faces ship in `fonts/` with hash verification in `tools/bootstrap.py` and notices in `licenses/`, `ui/gsub.h` executes portable OpenType GSUB v1.0/1.1 glyph substitution across all eight lookup types with GDEF class/mark filtering and `LigCaretList` interior ligature carets under hard recursion, expansion, and op-budget caps with atomic rollback on exhaustion, `ui/gpos.h` executes portable OpenType GPOS v1.0/1.1 glyph positioning across all nine lookup types (Single, Pair, Cursive, MarkToBase, MarkToLigature, MarkToMark, Context, Chaining Context, Extension) with `GDEF` mark filtering, `FeatureVariations`/`VariationIndex` deltas, and legacy TrueType `kern` Format 0/2 fallback under saturating cumulative op budgets, `include/impossible/fonts.h` (`src/fonts.c`, linked cleanly by `ImpossibleSDK` via its private `ImpossibleUI` dependency) queries installed Windows families (such as `Segoe UI Variable`, including multi-face TrueType Collections returning the matched `im_win_font_buffer.face_index` and localized UTF-8 family names) at Tier 0 with fallback to bundled Selawik when absent, and `im_type_ramp` (`ui/theme.h`, generated into `ui/theme_data.c` from pinned WinUI `TextBlock_themeresources.xaml` with natural `MaxHeight`/`Full` line advances derived from Selawik's metric-compatible OS/2 `usWinAscent + usWinDescent`) carries the eight WinUI Fluent type ramp styles from Caption through Display. `ui/breaks.h` delegates all UAX #14 and UAX #29 segmentation exclusively to `parts/unicode/unicode.h` (with zero break tables or UAX rules in `ui/`), layers explicitly named WinUI/DirectWrite adjustments (`IM_BREAK_WINUI_DIFF_BACKSLASH_BEFORE`, `IM_BREAK_WINUI_DIFF_SLASH_BEFORE_DIGIT`, `IM_BREAK_WINUI_DIFF_WORD_MID_PUNCT`), provides UTF-8 byte-offset grapheme and WinUI word navigation (`im_breaks_next_grapheme`, `im_breaks_prev_grapheme`, `im_breaks_next_word`, `im_breaks_prev_word`), and exposes a bounded-memory streaming UTF-8 chunked breaker (`im_breaks_stream`) backed by `im_unicode_breaker_feed_partial` with bounded draining for both word and line lookahead. `ui/paragraph.h` lays out multi-run styled UTF-8 paragraphs on shared baselines in 64-bit 48.16 document coordinates (avoiding horizontal and vertical 16.16 saturation in long lines and 10,000+ line documents), supports Left/Center/Right and WinUI two-tier Justify alignment (including normalized collapsed spaces marked via `im_para_glyph.is_space`), `CharacterEllipsis` and `WordEllipsis` trimming with `max_lines`, `Preserve`/`Collapse`/`PreserveNoWrap` white-space rules and explicit/default tab stops, font-metric underline/strikethrough and line-box highlight decorations (`im_paragraph_draw` paints highlights behind glyphs with overhang-safe viewport clipping), and atomic incremental re-layout (`im_paragraph_edit`) re-measuring only affected hard paragraphs or intra-block soft-wrapped tails. `ui/caret.h` builds caret geometry (`im_caret_rect_for_pos`), grapheme-grouped midpoint hit testing (`im_caret_hit_test`), block-local keyboard navigation with hard-break crossing, sticky `preferred_x`, and `PageUp`/`PageDown` (`im_caret_move`), two-pass per-line selection rectangles (`im_caret_selection_rects`, matching WinUI 3 with 1 DIP empty-line stubs), viewport-clipped 48.16 selection/caret drawing (`im_caret_draw_selection`, `im_caret_draw_caret`), and cooperative host-rate blinking with typing-pause reset, one-shot wake deadline re-arming, and shared-timer frame-scheduler coordination (`im_caret_blink_*`, `im_caret_blink_step_with_frame` using `im_frame_scheduler.pending_delay_ms` so caret wakes never postpone immediate repaints) over `ui/paragraph.h`, `ui/breaks.h`, `ui/host.h`, and `ui/frame.h`. `ui/text.h` wraps `ui/paragraph.h` for single-style UTF-8 text layout and drawing into any `im_surface`, exposing `letter_spacing` tracking, OpenType `features` (such as `tnum` tabular numerals and `calt` ligature toggles), and an optional zero-default `fallback` (`const im_font_fallback *`) identically on both `im_text_style` and `im_para_run` (with deep-copied feature storage, ligature-aware interior carets in `ui/caret.h`, and per-glyph `font` and `missing_cp` appended at the end of `im_text_glyph` and `im_para_glyph`; consumers allocating or passing these structs must rebuild against the updated headers). `ui/fallback.h` (`ui/fallback.c`) parses `fonts/fallback.json` (schema v1, bounded, atomic on error) with `im_fallback_list_parse_json`, builds pointer-stable fallback chains with `im_font_fallback_build_from_fontset` (using exact-family `im_fontset_open_exact` without silent substitution, skipping missing or damaged faces without gaps) or caller-owned `im_font_fallback_add`, splits UTF-8 runs by Unicode script and cmap coverage with `im_fallback_split_runs` while keeping every UAX #29 grapheme cluster atomically in one font, keeping Private Use Area (`Gc=Co`) scalars private to the primary font without falling back into unrelated PUA glyphs, and suppressing unmapped control/format/variation-selector scalars without emitting `.notdef` ink or tofu boxes, and draws pixel-snapped framed 4- or 6-digit uppercase hex missing-glyph boxes (`im_fallback_draw_missing_glyph`, `im_fallback_missing_glyph_advance`, guaranteed to fit strictly inside their measured advance at all UI sizes) when no primary or fallback font covers a cluster; on Windows, `im_win_fonts_load_fallback` (`include/impossible/fonts.h`, `src/fonts.c`, Tier 0) resolves the configured families in a single directory pass over host Windows Fonts (pinning the target directory and every ancestor directory against concurrent replacement without `FILE_SHARE_DELETE`, checking ancestor and file attributes against reparse points, scoring each validated face once by WWS distance to Regular, and propagating OOM without replacing prior state) with optional bundled `im_fontset` fallback, storing owned host buffers in `im_win_font_fallback_store` (whose internal allocations all use the caller's `im_allocator` for deterministic rollback and leak freedom). Callers must destroy or rebuild any retained `im_text_layout` or `im_paragraph` before replacing (`im_font_fallback_build_from_fontset` / `im_win_fonts_load_fallback`) or destroying the `im_font_fallback` chain and its backing `im_win_font_fallback_store` (destroy layouts first, then the chain, then the buffer store). `ui/font_variable.h` evaluates OpenType variable font `fvar`, `avar`, `gvar`, `HVAR`, `MVAR`, and `STAT` variation tables in fixed point so named instances and continuous axis coordinates scale outlines and metrics portably.

## Icons

`ui/icon.h` (handwritten renderer) and `ui/icon_data.h` / `ui/icon_data.c` (generated by `tools/winui/icons.py` from `icons/source/glyphs2.py`, `icons/manifest.json`, and `icons/legacy-aliases.json`, with elliptical arcs lowered to cubics at generation time) provide portable vector lookup and rendering for all 1,577 glyphs and 1,591 Segoe Fluent Icons and legacy alias codepoints. Look up a codepoint with `im_icon_from_codepoint` (or `im_icon_lookup_codepoint`), query authored style availability (`IM_ICON_REGULAR`, `IM_ICON_FILLED`, `IM_ICON_ACCENT`) with `im_icon_has_style`, query RTL directional mirroring with `im_icon_should_mirror`, and query logical intrinsic size with `im_icon_intrinsic_size`. Draw icons directly with `im_icon_draw`, `im_icon_draw_grid`, `im_icon_draw_ex`, `im_icon_draw_ex_grid` (with explicit `im_icon_grid` selection `IM_ICON_GRID_AUTO` / `IM_ICON_GRID_16` / `IM_ICON_GRID_20` resolved by `im_icon_resolve_grid`, optional local-space foreground shader for gradient brushes, group `opacity` applied once to the composed glyph, optional stroke thickness scaling, and explicit debug-box control on invalid IDs), or `im_icon_draw_filled_and_stroked` (atomically compositing both fill and outline strokes into one scratch buffer before touching the destination): under `IM_ICON_GRID_AUTO` (the zero default, and the fallback for out-of-range values), the renderer picks the 16 px optical grid when the rounded minimum Euclidean device dimension is at most 18 px and the 20 px grid above that, centers the authored viewBox uniformly inside `bounds`, composites multi-layer strokes, fills, accent layers, and SVG mask knockouts in premultiplied off-surface scratch buffers (leaving the destination untouched on allocation failure), and falls back to `IM_ICON_REGULAR` when a requested style is unauthored (and to the alternate grid if a requested grid has no authored commands). Compiled WinUI `Path` (`Data`), `TextBlock` (`Text`), and `FontIcon` (`Glyph`) template nodes with `IM_TVAL_ICON` values route through `ui/icon.h` automatically in `im_states_draw_tree` and `im_states_draw_path_node`.

A second part of the set, 2,383 symbols without a code point, is compiled into `ui/icon_more_data.c`. A program that wants one of them includes `icon_more_data.h`, calls `im_icon_add_more()` once on the interface thread before the first of them is used, and then draws `IM_ICON_TABLE` like any other icon. A program that does not make the call does not carry them; one that does grows by about 822 KB. Until the call each of those identifiers is an unknown one: `im_icon_is_known` is false, a menu or a title bar refuses it, and drawing it gives the box for a missing icon in a debug build and nothing in a release build. `icons/index.json` lists every symbol with its role and the names in Fluent UI System Icons that lead to it.

## Input and focus

`ui/focus.h` tracks keyboard, pointer, and programmatic focus (`im_focus_manager`) with WinUI `TabIndex` ordering, `Local`/`Cycle`/`Once` `TabNavigation`, `XYFocus` directional navigation (explicit opt-in via `IM_XY_FOCUS_ENABLED`, configurable Projection vs Distance strategy via `im_node_set_xy_focus_strategy`, history, and RTL support), Alt `AccessKey` activation (up to 6 UTF-16 code units, Unicode 16 simple case folding with Turkic casing via `im_focus_set_turkic_casing`, `im_focus_feed_access_key_with_casing`, `im_focus_activate_access_key_cp_with_casing`, and `IM_INPUT_MOD_TURKIC`), and automatic tree-observer cleanup when a focused node is detached, replaced, destroyed, disabled, or collapsed. `ui/input.h` routes pointer, multi-touch, pen, fractional two-axis high-resolution wheel/touchpad (`im_input_wheel_scroll`), key (including `key_repeat` from Windows `lParam` bit 30), and text events (`im_input_router`) with hit-testing that honours `is_hit_test_visible`, per-contact capture, press-leave-release cancellation, template-child owner resolution, observer-guarded bubbling, and `im_input_draw_focus_visual` for WinUI's two-ring keyboard-only focus visual under transforms, clips, and subtree theme overrides. `ui/peer.h` (`ui/peer.c`, `ui/peer_events.c`, `ui/peer_name.c`, `ui/peer_patterns.c`, and `ui/peer_tree.c`) provides portable generation-counted automation peers and inventory IDs decoupled from `ui/tree.c`, including optional styled text-run, line-range, bounding-rectangle, hit-test, and caret callbacks exposed on Windows as UIA `Text`, `Text2`, and `TextEdit` patterns in `src/uia_text.c` (with password peers suppressed across every pattern and event). `ui/gesture.h` provides portable fixed-point touch and pen gesture recognition (tap, double-tap, 500 ms timer-scheduled hold, drag, two-finger pinch, and per-contact cancellation via `im_gesture_attach_router` and `im_gesture_on_frame`) and scroll inertia with over-scroll bounce (`im_scroll_inertia`, bound for automatic fresh-input interruption via `im_gesture_bind_inertia`).

For a compact app icon, set `im_title_bar_options.icon_picture` to a premultiplied `im_picture` and leave `icon` at `IM_ICON_NONE`. Keep the picture and its pixels alive until the next update or destruction. The bar fits the image into its 16 DIP icon slot, dims it by half when inactive and returns `IM_TITLE_ICON` for the system menu. Map that hit to `IM_CAPTION_ICON` in the window callback. The default leading padding is 14 DIP. For a 32 DIP bar without buttons or headers, set `left_inset = 2 * IM_ONE` to place the icon at x = 16 and the title at x = 48.

The title bar publishes the visible icon, title and subtitle alongside its buttons. Text peers expose the current label through the Text pattern. When inserting a header, use `im_peer_move_after` to put its peer after the preceding sibling, or pass `IM_PEER_NONE` to place it first. Moving a sibling preserves its identity, descendants and keyboard focus. A change of order raises `IM_PEER_EVENT_STRUCTURE_INVALIDATED` on the parent.

`im_surface.premul_alpha` selects premultiplied Porter-Duff Source-Over compositing across shapes, layers, shadows, and glyph masks when a window draws over a system backdrop or hosts pop-ups (`ui/popup.h`, with modal overlay dimming and teardown guards) and tooltips (`ui/controls/tooltip.h`, with wrapped glyph rendering, DPI and text-scale progression, and automation peer state).

## Commands, accelerators, access keys, and data lists

`ui/command.h` (`ui/command.c`, with clean-room English strings in `ui/strings/commands.h` and Impossible Symbols icons from `ui/icon_data.h`) defines `im_command` and all 17 `StandardUICommandKind` commands (`im_standard_command_kind`, matching WinUI enum values 1:1, initialized by `im_command_init_standard`), sharing label, icon, key chords, access key, enabled/checked state, and `can_execute` predicates across buttons, menu items, accelerators, and access keys with tombstone-safe multi-observer propagation; `im_command_icon_size` gives the 20 epx square that the icon takes where nothing sets a size. `ui/accelerator.h` (`ui/accelerator.c`) resolves `im_accelerator_table` key chords in WinUI scope precedence (focused element, nearest ancestor, `ScopeOwner`, then window/global; an element that holds the focus answers for its own accelerators whatever their `ScopeOwner`), skipping disabled, collapsed, or detached targets and falling through when unhandled. `ui/access_key.h` (`ui/access_key.c`) runs WinUI Alt key-tip mode (`im_access_key_manager`) with key-tip show/update/hide callbacks, exact-match priority over longer prefixes, visual-tree duplicate order, nested scopes, and Unicode case folding. `ui/list.h` (`ui/list.c`) provides an observable collection with stable 64-bit item IDs (`im_list_item_id`), exact `insert`/`remove`/`move`/`replace`/`reset` deltas, nested-mutation refusal, and generation-guarded incremental loading (`im_list_request_more_near_end`, `im_list_complete_load`, `im_list_fail_load`). Give `im_list_set_incremental_source` a clean-up callback and the list calls it once for each item that entered under that source, when a reset or destroy drops the item; an item that `im_list_remove` or `im_list_replace` hands back is yours again. `ui/list_view_model.h` (`ui/list_view_model.c`) maintains a live sorted, filtered, and grouped projection over `im_data_list` with explicit OOM dirty-invalidation (`im_list_view_model_needs_rebuild` / `im_list_view_model_rebuild`), and `ui/selection_model.h` (`ui/selection_model.c`) preserves selection, current item, and anchor by item identity across `None`, `Single`, `Multiple`, and `Extended` modes.

## How do I open a context menu?

Use one zero-initialized `im_menu_flyout` from `ui/menu_flyout.h` per owner. Set its popup manager, logical work area, options, source items and count. Bind each command to the address of its item and pass the argument the command expects. Keep the source tree and bindings alive until the menu closes. A command can change its label, shortcut, checked state or availability while the menu is open. Remove bindings to closed menus before freeing their commands.

Call `im_menu_context_init` with the keyboard anchor in logical DIPs. On Windows, bind the context's gesture recognizer with `im_win_gesture_bind_window` and advance it with `im_menu_context_frame` on each requested frame. Translate events with `im_win_event_to_menu_input` from `impossible/win_host.h` and give `im_menu_context_input` the first chance to handle them. A right click or hold requests the menu at the pointer. The menu key and Shift-F10 use the keyboard anchor. The optional `on_requested` callback receives the original position and trigger before placement. Return true to handle the request yourself.

When you open a flyout directly, set `options.pointer_open` for a pointer opening and clear it for a keyboard opening. If the first enabled command is a split item, a pointer opening leaves automation focus on the presenter until a button takes focus. The context handler sets this flag for you on right click and hold and clears it on a keyboard request.

Set `options.keyboard_open` when a key opens the flyout and clear it for a pointer opening. With both flags set, the pointer wins. The first enabled item then shows its focus frame before the first arrow, as in WinUI. The context handler sets it for the menu key and Shift-F10. A submenu follows the last input by itself: the key that opens it shows the frame, the mouse does not. The item that opened it shows its frame again when a key closes the submenu.

To give a menu your own colour while acrylic is not drawn, set `options.fallback_light` and `options.fallback_dark` to opaque 0xAARRGGBB values. Zero keeps the theme's colour. The menu takes both values when it opens, its submenus take them from the menu, and each menu can have its own. The scroll edges show the same colour as the rest of the menu. With transparency on the menu stays acrylic, and a contrast theme always uses the user's colours. When the theme changes while a menu is open, call `im_menu_flyout_set_palette`: every open level takes the new colours and keeps its focus and scroll place. Any other pop-up can have its own colours with `palette` and the two fields of that name in `im_popup_desc`.

Touch menus fit split buttons to the available width so both actions are visible before the first tap. Set `options.keep_touch_minimum` only when you need WinUI's original inner minimum width. In that mode a narrow viewport can clip the secondary button. A tap always follows the drawn divider. Mouse or pen hover brings both buttons into view.

Set `options.wrap_labels` when constrained menus should wrap labels across multiple lines instead of clipping. Wrapping keeps row geometry, split buttons, hints, and chevrons inside `options.max_width`, so it takes precedence over `options.keep_touch_minimum`.

By default, Home and End move to the first and last enabled commands, typing a letter cycles through matching labels, and submenu arrows mirror in right-to-left menus. Set `options.winui_navigation` to true to match WinUI's fixed Right and Left submenu keys and leave Home, End and bare letters to the host. Registered access keys work in either mode.

Send remaining events to `im_menu_flyout_input` while the menu is open. Pass the popup ID that scheduled each timer to `im_menu_flyout_tick` so a late timer cannot open a submenu on a replacement popup. Paint through `im_popup_manager_paint`. Call `im_menu_flyout_close` before destroying the manager. The portable presenter in `ui/controls/menu.h` also works with a host that supplies its own popup layer.

## How do I ask for a decision in one window?

Keep one zero-initialized `im_dialog_window` from `ui/controls/content_dialog.h` per owner window. Set its `manager` to the window's popup manager for modal focus and automation. Initialize an `im_content_dialog` once with `im_content_dialog_init`. Supply measured sizes in 16.16 DIPs, a title, content and the actions you need. Set `title_width` to the measured width of the heading to align it at the leading edge. Zero reserves the full line. An empty button label hides that action. Call `im_content_dialog_show`. If it returns `IM_DIALOG_ALREADY_OPEN`, the first dialog stays open.

Give the content first chance at input. Pass each event and whether the content used it to `im_content_dialog_input`. A consumed event ends there, including owner shortcuts. On resize call `im_content_dialog_arrange` with the new measurements. Paint with `im_content_dialog_draw` using the elapsed milliseconds since opening. Keep drawing during dismissal until the closed notification releases the owner. With reduced motion the dialog closes immediately. The gallery example in `samples/gallery/content_dialog.c` also shows how to supply your own host without a popup manager.

Return `IM_DIALOG_DEFER` from a click or closing notification to wait for an asynchronous decision. Save that notification's token and call `im_content_dialog_complete` on the UI thread with the token and your decision. A click can run a command before a separate closing decision. Read the final result on `IM_DIALOG_CLOSED`. Escape, the close action and `im_content_dialog_hide` request a result of `IM_DIALOG_RESULT_NONE`. Keep the dialog, strings, commands and callback data alive until the callbacks return. Call `im_content_dialog_destroy` when tearing down the host.

## How do I add a scroll bar?

Use an `im_scroll_pane` from `ui/scroll_pane.h`. It joins a scroll view and its two scroll bars, so wheel, touch, keys, arrows, track, thumb and a screen reader all move the same offset. Initialize it with `im_scroll_pane_init`, and give it the size of your content whenever the window or the content changes. The bars lie over the content, so text does not wrap again when a bar appears.

The pane also follows the user. `im_appearance` says whether Windows always shows scroll bars (`always_show_scroll_bars`), whether animations are off, and which theme is on. Pass it at the start and again when your window gets `IM_THEME_CHANGED`:

```c from=samples/gallery/scroll.c
void gallery_scroll_look(gallery_scroll *page, const im_appearance *look, uint32_t now) {
    im_scroll_pane_set_appearance(&page->pane, look, now);
}

void gallery_scroll_place(gallery_scroll *page, im_fixed width, im_fixed height, im_fixed scale, uint32_t now) {
    im_scroll_pane_layout(&page->pane, place_of(width, height), U(GALLERY_LINE_WIDTH), U(GALLERY_LINES * GALLERY_LINE_HEIGHT), scale, now);
    (void)im_peer_set_bounds(&page->peers, page->list, page->pane.view.bounds);
    place_lines(page);
}
```

Give each input event to `im_scroll_pane_on_event`, then call `im_scroll_pane_step`. While that returns true, ask for another frame and step again. To paint, call `im_scroll_pane_begin`, draw your content from `im_scroll_view_origin`, and call `im_scroll_pane_end`. For a screen reader, call `im_scroll_pane_create_peer` once, and hang the peers of your content below it: the page does that for each of its lines, and `place_lines` moves them with the content. Lay a text out once for a scale and draw it from then on, as the page does. Run `gallery --scroll` to try it with a list of 40 lines.

### When do I use a scroll bar on its own?

Use an `im_scroll_bar` from `ui/controls/scroll_bar.h` when you scroll something that is no `im_scroll_view`. Tell it what there is to scroll with `im_scroll_bar_set_range`: the least value, the greatest value and the size of the visible part. `im_scroll_bar_split` gives you the rectangles of the content and the bar, over the content or beside it.

The bar is a thin line until the pointer is over it. It then grows, and it shrinks again after the pointer has left. Call `im_scroll_bar_set_mode` with the mouse indicator when a mouse moves over the content, and with the touch indicator while a finger scrolls. Pass `always_show_scroll_bars` to `im_scroll_bar_set_always_show`.

Set `scrolled` to hear about a new value that the user chose. While it runs, `moved_by` names the button that moved the bar, also when a screen reader pressed it. It is `IM_SCROLL_BAR_NOTHING` for the thumb and for a value that a screen reader set. Your function may destroy the bar and free it. While `im_scroll_bar_step` returns true, call it again with the next frame: a held arrow repeats and the bar grows. `samples/gallery/scroll_bar.c` shows all seven states, including hidden and reduced-motion variants.

## How do I show a calendar?

Use an `im_calendar_view` from `ui/controls/calendar_view.h`. This is a whole program that asks for a day and prints it:

```c program=pick_a_day window tier=1
#include <impossible/calendar.h>
#include <impossible/fonts.h>
#include <impossible/thread.h>
#include <impossible/win_host.h>
#include <impossible/window.h>
#include "controls/calendar_view.h"
#include "host.h"

static im_window window;
static im_host host;
static im_calendar_names names;
static im_calendar_view view;
static im_calendar_run room[7];
static char chosen[128];
static im_fixed scale = IM_ONE;

static void told(im_calendar_view *ctl, const im_calendar_event *event, IM_CONTEXT void *context) {
    (void)context;
    if (event->kind != IM_CALENDAR_EVENT_SELECTED || !event->added_count) return;
    im_calendar_write(ctl->names, IM_CALENDAR_SAY_DATE, event->added[0].first, chosen, sizeof chosen);
    im_window_close(&window);
}

static void paint(im_window *at, im_canvas *canvas) {
    im_appearance look;
    if (im_host_appearance(&host, &look) != IM_HOST_OK) im_appearance_defaults(&look);
    const uint32_t now = im_host_now_ms(&host);
    im_surface surface = {.pixels = canvas->pixels, .width = canvas->width, .height = canvas->height, .stride = canvas->width,
                          .scale = scale = (im_fixed)(canvas->scale * IM_ONE), .palette = look.palette};
    const uint32_t ground = im_brush_over(&look.palette, IM_BRUSH_ApplicationPageBackgroundThemeBrush, 0, IM_ONE, scale);
    for (int i = 0; i < canvas->width * canvas->height; i++) canvas->pixels[i] = ground;

    im_calendar_view_set_palette(&view, &look.palette, now);
    im_calendar_view_set_reduced_motion(&view, look.reduced_animation, now);
    im_calendar_view_layout(&view, (im_rect){0, 0, 320 * IM_ONE, 380 * IM_ONE}, scale, now);
    const bool moves = im_calendar_view_step(&view, now);
    im_layer_ctx layers;
    if (!im_layer_init(&layers, &surface, im_host_allocator(&host), 0)) return;
    surface.layers = &layers;
    im_calendar_view_draw(&view, &surface, now);
    im_layer_destroy(&layers);
    if (moves) im_window_request_frame(at, 16);
}

static bool event(im_window *at, const im_event *event) {
    im_input_event input;
    if (!im_win_event_to_input(event, &input)) return false;
    const bool used = im_calendar_view_on_event(&view, &input, scale);
    im_window_invalidate(at, 0, 0, 4096, 4096);
    return used;
}

int im_main(void) {
    static im_win_font_buffer files[2];
    static im_font fonts[2];
    static const char *const families[2] = {"Segoe UI", "Segoe UI Semibold"};
    window = (im_window){.title = L"Choose a day", .width = 320, .height = 380, .paint = paint, .event = event};
    im_win_host_init(&host, &window);
    for (int i = 0; i < 2; i++)
        if (!im_win_fonts_find_family(families[i], &files[i]) || !im_font_init_face(&fonts[i], files[i].data, files[i].size, files[i].face_index)) return 1;

    im_local_date date;
    int32_t today;
    if (im_clock_local_date(&date) != IM_STATUS_OK) return 1;
    im_calendar_day_of(IM_CALENDAR_GREGORIAN, &(im_calendar_date){.year = date.year, .month = date.month, .day = date.day}, &today);
    im_calendar_names_read(&names, NULL, -1);
    const im_calendar_fonts look = {.body = &fonts[0], .semibold = &fonts[1], .alloc = im_host_allocator(&host)};
    im_palette palette = {.theme = IM_LIGHT};
    if (!im_calendar_view_init(&view, &palette, &names, &look, room, 7, today)) return 1;
    im_calendar_view_set_listener(&view, told, NULL);

    const bool ran = im_window_run(&window, false);
    im_calendar_view_destroy(&view);
    im_print(chosen);
    return ran ? 0 : 1;
}
```

`im_calendar_names_read` takes the language, the calendar and the first day of the week from the user's settings. Name a locale such as `"de-AT"` to have another one. A day is a number: days since 1 January 1970. `im_calendar_day_of` and `im_calendar_date_of` turn it into a date of any of the eleven calendars and back, and `im_calendar_write` writes it in the user's words.

Your listener hears what came and what went. At any other time ask `im_calendar_view_chosen` for the days and `im_calendar_view_chosen_days` for how many they are. Set what the user can do with these calls:

- `im_calendar_view_set_selection`: no day, one, several, or a range from one day to another. Seven entries of `room` are enough for one day or one range. Several days need seven for each run of days that are chosen one after the other.
- `im_calendar_view_set_limits`: the first and the last day.
- `im_calendar_view_set_blocked`: days that nobody can choose. A range does not go over them unless you say so, and the listener is told which day stopped it.
- `im_calendar_view_set_colors`: up to ten colours for each busy day.

Call `im_calendar_view_set_today` when the day changes, and `im_calendar_view_create_peer` for a screen reader. Run `gallery --calendar` to try a range with blocked days. `samples/gallery/calendar_view.c` is that page, and `samples/gallery/main.c` shows how its window follows midnight, the size of the text and a screen reader.

## How do I let the user type a text?

Use an `im_text_box` from `ui/controls/text_box.h`. This part of a program shows one for a name, takes 20 characters and no digits, and keeps what was typed:

```c from=tests/fixtures/text_guide.c
/* What the program knows of the name that is being typed. */
typedef struct person {
    char name[81]; /* 20 UTF-16 units take 60 bytes at most */
    int changes;
} person;

/* The user's text is another one. The box holds it as UTF-8, ended by a NUL. */
static void name_changed(im_text_box *box, IM_CONTEXT void *context) {
    person *who = context;
    uint32_t n = 0;
    for (; n < box->edit.len && n + 1u < sizeof who->name; n++) who->name[n] = box->edit.text[n];
    who->name[n] = '\0';
    who->changes++;
}

/* The whole text as an edit would leave it. False refuses the edit, and nothing changes. */
static bool no_digits(IM_CONTEXT void *context, const char *utf8, size_t length) {
    (void)context;
    for (size_t i = 0; i < length; i++)
        if (utf8[i] >= '0' && utf8[i] <= '9') return false;
    return true;
}

/* The box stays at its address until im_text_box_destroy. */
static bool ask_for_a_name(im_text_box *box, const im_host *host, const im_palette *colors, const im_font *font, person *who) {
    if (!im_text_box_init(box, im_host_allocator(host), host, colors)) return false;
    im_text_box_set_font(box, font, 14 * IM_ONE);
    im_text_box_set_labels(box, "Name", "First and last name", "As it is on your card");
    box->edit.max_length = 20;      /* typing and pasting stop here */
    box->edit.allow = no_digits;
    box->on_text = name_changed;
    box->ctx = who;
    im_text_box_layout(box, (im_rect){0, 0, 280 * IM_ONE, im_text_box_height(box, 280 * IM_ONE, IM_ONE)}, IM_ONE, 0);
    return true;
}
```

Send it the window's input with `im_text_box_on_event`, tell it with `im_text_box_set_focus` when it gets or loses the focus, and paint it with `im_text_box_draw`. After `im_text_box_step` ask `im_text_box_next_delay_ms` when the caret blinks next. The box selects, copies, pastes and undoes as WinUI's does.

Your listener hears each change once, whether it came from the keyboard, the clipboard, a screen reader or your own `im_text_box_set_text`. An edit that you refuse changes nothing, so it hears nothing either. A text that you set yourself is neither cut nor asked about. Set the rest with these calls and fields:

- `im_text_box_set_lines`: many lines, and whether a long line goes on in the next one. `im_text_box_set_bars` adds scroll bars.
- `edit.casing`: capital or small letters only.
- `im_text_box_set_read_only`: the user can select and copy, and not change.
- `scope`: a number, an address or an email, so that a touch keyboard shows the right keys.
- `on_menu`: the box asks for its menu of Cut, Copy, Paste, Undo, Redo and Select All. You show it with `im_menu`. Its `commands` work in a tool bar too.

Call `im_text_box_create_peer` for a screen reader. It then says the label, the text and each letter that the caret passes, and says so when the limit stops the user. Run `gallery --text-box` to try four boxes. `samples/gallery/text_box.c` is that page, and `samples/gallery/main.c` shows its window.

## How do I let the user move between parts of a program?

Use an `im_navigation_view` from `ui/controls/navigation_view.h`. You give it one list of places. It shows them in a pane next to your page and tells you which one the user chose. This part of a program has three places, one more inside of them, the settings and a way back:

```c from=tests/fixtures/nav_guide.c
/* The places of the program. The numbers are its own. */
enum { HOME = 1, MAIL, UNREAD, HELP };

/* What the program knows of where the user is. */
typedef struct tour {
    uint32_t place;
    uint32_t back[8];
    int behind;
    bool returning;
    uint32_t now;
} tour;

static void show_way_back(im_navigation_view *view, const tour *at) {
    im_navigation_view_set_buttons(view, true, at->behind > 0, true, true, at->now);
}

/* The view tells what the user did. IM_NAV_SETTINGS is the entry for the settings, which it has by itself. */
static void moved(im_navigation_view *view, im_nav_event *event, IM_CONTEXT void *context) {
    tour *at = context;
    if (event->kind == IM_NAV_CHOSEN && event->id) {
        if (at->place && !at->returning && at->behind < 8) at->back[at->behind++] = at->place;
        at->place = event->id; /* and show its page */
        show_way_back(view, at);
    }
    if (event->kind == IM_NAV_BACK_ASKED && at->behind) {
        at->returning = true;
        (void)im_navigation_view_choose(view, at->back[--at->behind], at->now);
        at->returning = false;
        show_way_back(view, at);
    }
}

/* The view stays at its address until im_navigation_view_destroy. */
static bool begin_tour(im_navigation_view *view, tour *at, const im_palette *colors, const im_nav_fonts *fonts, im_allocator memory) {
    static const im_nav_entry entries[] = {
        {.id = HOME, .text = "Home", .icon = IM_ICON_HOME},
        {.id = MAIL, .text = "Mail", .icon = IM_ICON_MAIL},
        {.id = UNREAD, .depth = 1, .text = "Unread"},
        {.id = HELP, .footer = true, .text = "Help", .icon = IM_ICON_HELP},
    };
    if (!im_navigation_view_init(view, colors, fonts, memory)) return false;
    view->on_event = moved;
    view->ctx = at;
    show_way_back(view, at);
    if (!im_navigation_view_set_entries(view, entries, sizeof entries / sizeof entries[0], at->now) || !im_navigation_view_choose(view, HOME, at->now)) {
        im_navigation_view_destroy(view);
        return false;
    }
    im_navigation_view_layout(view, (im_rect){0, 0, 1100 * IM_ONE, 700 * IM_ONE}, IM_ONE, at->now);
    return true;
}
```

The pane follows the width of the window by itself. Up to 640 units only a button shows, to 1,007 a narrow pane with icons, and above that the whole pane. Call `im_navigation_view_set_pane` to keep it in one place, or to have it at the top. Entries that do not fit at the top go behind a button with three dots.

Send it the window's input with `im_navigation_view_on_event`, also the keys that your page did not use. Call `im_navigation_view_step` for each frame while it returns true. Paint `im_navigation_view_draw`, then your page, then `im_navigation_view_draw_over`, because an open pane can lie over the page. `im_navigation_view_part_rect` says where your page stands.

You can also use these:

- An entry with `depth` 1 belongs to the one before it, which opens and closes. `footer` puts an entry at the end of the pane, and `kind` makes a heading or a line.
- `badge` puts an `im_info_badge` on an entry. The view moves it along.
- `not_chosen` makes an entry a button: the view tells you of the click with `IM_NAV_INVOKED`, and the choice stays.
- `im_navigation_view_set_places` keeps room for a header, a search box and content of your own. You draw them, and the view says where.
- On `IM_NAV_PANE_CLOSING` set `refuse` to keep the pane open.

Call `im_navigation_view_create_peer` for a screen reader, and `im_navigation_view_set_tooltip` so that a narrow pane says the names of its icons. A new list keeps what is chosen, open and in focus by the numbers of the entries. Run `gallery --navigation` to try it. `samples/gallery/navigation_view.c` is that page, and `samples/gallery/main.c` shows its window.

## How do I show that something is new?

Put an `im_info_badge` from `ui/controls/info_badge.h` on the element. Initialize it once with `im_info_badge_init` and call `im_info_badge_update` with your options. A `value` of 0 or more shows a number. Set `most` to 99 to show a larger number as `99+`. Leave `value` at `IM_INFO_BADGE_NO_VALUE` for an icon, a letter or, without either, a plain dot. The `kind` chooses the colour, and `symbol` adds the icon that WinUI gives that kind.

Call `im_info_badge_attach` with the rectangle of the element, a corner and a margin. Corners and margins mirror in right-to-left layouts. Paint with `im_info_badge_draw` after the element. Attach it once: an update that makes the badge wider keeps its corner. When the element itself moves, call it again. The badge takes no focus. Set `owner` to the action of the element so that a press on the badge does the same thing.

People who use a screen reader need the number too. Call `im_info_badge_name_owner` once. The element then reads as "Mail, 12", and each update changes that too. It says the whole number, also where the badge shows `99+`. `samples/gallery/info_badge.c` shows every kind and corner.

## Can Impossible OS take it?

Yes. Portable controls in `ui/controls/` (`button.h`, `toggle.h`, `text_box.h`, `listview.h`, `tooltip.h`, `title_bar.h`, `menu.h`, `scroll_view.h`, `scroll_bar.h`, `calendar_view.h`, `navigation_view.h`, `info_badge.h`) reach a host engine exclusively through `ui/engine.h` (never including `tree.h`, `layout.h`, `states.h`, `resources.h`, `focus.h`, `input.h`, `host.h`, or `frame.h` directly or transitively), backed on Windows by `ui/engine_kit.c` and declared for Impossible OS import in `abi/engine.json` (which pins the 27 `im_engine_*` signatures including `im_engine_input_draw_button_focus` for virtual caption buttons, boolean-checked `im_engine_states_palette`, the 7,680-byte 8-byte-aligned opaque-byte `im_engine_state` storage contract, and the OS-side `os_beyond` subsystems), alongside portable flyout placement (`ui/placement.h`) and popup/light-dismiss management (`ui/popup.h`). Everything in `ui/` (classified by `ui/sources.json` and fail-closed validated by `cmake/ImpossibleSDK.cmake`, including the compiled-template controls in `ui/controls/button.h`, `ui/controls/toggle.h`, `ui/controls/text_box.h`, `ui/controls/listview.h`, `ui/controls/tooltip.h` and `ui/controls/title_bar.h`) and the portable drawing and codec parts in `parts/` (including `parts/bmp/`, `parts/checksum/`, `parts/deflate/`, `parts/gif/`, `parts/ico/`, `parts/image/`, `parts/inflate/`, `parts/png/`, and `parts/unicode/`) calls no system function and no C library. Streaming compression (`parts/deflate/deflate.h`, with fixed caller-owned `im_deflate` state) and decompression (`parts/inflate/inflate.h`) support raw DEFLATE, zlib, and gzip in bounded memory. Image decoders and lossless metadata-free writers (`parts/bmp/bmp.h`, `parts/gif/gif.h`, `parts/ico/ico.h` for ICO and CUR with hotspots, exact straight-alpha compositing, Windows chooser parity with over-depth penalty, and destination-invert masks, and `parts/png/png.h` with `parts/image/image.h`; `IM_PNG_WRITE_AUTO` picks the colour type with the smallest uncompressed row plus `PLTE`/`tRNS` estimate while `IM_PNG_WRITE_RGBA` encodes directly without a classification pass, scores all five row filters per scanline, and splits large streams across consecutive `IDAT` chunks) work on gamma-free straight 8-bit encoded samples (`IM_PIXEL_BGRA8` or `IM_PIXEL_RGBA8`) without colour-profile conversion. The tests compile each portable part alone as a kernel would and refuse any symbol beyond the four memory routines (the non-portable `cxx` runtime part, including its SEH unwind, emulated TLS, and `atexit` lifecycle support, is built on demand via `ImpossibleCxx` when `impossible_add_program(... CXX ...)` is used and verified by `tools/check_parts.py`, while C++23 module scanning, tier `LINK_DEPENDS` tracking, generated private-name import libraries (`generated/libim_win.a` / `generated/im_private.h`), build-here link gating (`tools/link_check.py` / `objects.json` with versioned compile receipts, pinned runtime-source SHA-256 binding, verified-input staging, pre-link `prepare-link`, `llvm-nm -u` private-name enforcement against `parts.json`'s `windows_layer`, and post-build `verify-link`), and the separate internal `impossible_add_test_program` path under `build/<host>/test/`, `ImpossibleFileTest` (`EXCLUDE_FROM_ALL`, `.imtest`-marked file fault hooks), plus optional `GPU` linking (`ImpossibleGpu`, portable `parts/gpu/gpu.c` plus Windows-layer `src/gpu/gpu_win.c`) and build-time DXBC Shader Model 5.0 shader compilation (`impossible_add_shader`, using `restat`-friendly `SYMBOLIC` dependency evaluation) via `cmake/ImpossibleSDK.cmake` are verified by `CxxProofSample`, `TiersReader`, `PrivateNameBoundary`, `Shaders`, `GpuLoaderAndShippingConsumer`, `EffectiveTier`, and `TestBuildPath`).
