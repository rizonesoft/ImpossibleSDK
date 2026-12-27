/* Impossible SDK: comprehensive Windows UI Automation integration, lifetime, and fault-injection test fixture. */
#define COBJMACROS
#define CINTERFACE
#define INITGUID
#include <windows.h>
#include <ole2.h>
#include <oleauto.h>
#include <uiautomation.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <stdbool.h>
#include <limits.h>
#include <math.h>
#include <impossible/window.h>
#include <impossible/uia.h>
#include <impossible/win_host.h>
#include "../../src/uia_internal.h"
#include "../../ui/peer.h"
#include "../../ui/controls/listview.h"
#include "../../ui/controls/navigation_view.h"
#include "../../ui/controls/text_box.h"
#include "../../ui/theme.h"

#define TEST_PEER_STATE_DEFAULT (IM_PEER_STATE_ENABLED | IM_PEER_STATE_CONTROL_ELEMENT | IM_PEER_STATE_CONTENT_ELEMENT)

void *im_alloc(size_t n) { return calloc(1, n ? n : 1); }
void im_free(void *p) { free(p); }

static void *test_alloc_fn(void *ctx, size_t n) { (void)ctx; return calloc(1, n ? n : 1); }
static void *test_realloc_fn(void *ctx, void *p, size_t o, size_t n) { (void)ctx; (void)o; return realloc(p, n ? n : 1); }
static void test_free_fn(void *ctx, void *p, size_t s) { (void)ctx; (void)s; free(p); }
static im_allocator test_allocator(void) {
    im_allocator a = { test_alloc_fn, test_realloc_fn, test_free_fn, NULL };
    return a;
}

static im_peer_id make_peer(im_peer_tree *t, im_peer_id parent, const im_peer_desc *d) {
    im_peer_id id = IM_PEER_NONE;
    (void)im_peer_create(t, parent, d, &id);
    return id;
}

static bool test_lv_row_provider(void *ctx, uint32_t index, im_list_item *out) {
    (void)ctx;
    static const char *rows[3] = { "Row 0", "Row 1", "Row 2" };
    memset(out, 0, sizeof(*out));
    if (index < 3u) {
        out->text = rows[index];
        out->text_len = strlen(rows[index]);
        return true;
    }
    return false;
}

#define CHECK(cond, msg) do { \
    if (!(cond)) { \
        fprintf(stderr, "FAIL [%s:%d]: %s\n", __FILE__, __LINE__, msg); \
        return 1; \
    } \
} while (0)

/* --- Shared UI-thread fixture state --- */

typedef struct uia_fixture {
    im_window win;
    im_window plain_win;
    im_peer_tree *tree;
    im_peer_id root;
    im_peer_id btn_invoke;
    im_peer_id btn_disabled;
    im_peer_id chk_toggle;
    im_peer_id txt_value;
    im_peer_id txt_readonly;
    im_peer_id txt_password;
    im_peer_id txt_rich;
    im_text_box tb;
    im_navigation_view nav;
    uint8_t *tb_font_bytes;
    im_font tb_font;
    im_peer_id tb_peer;
    im_peer_id sld_range;
    im_peer_id cmb_expand;
    im_peer_id lst_select;
    im_peer_id lst_item0;
    im_peer_id lst_item1;
    im_peer_id tbl_grid;
    im_peer_id tbl_hdr_row0;
    im_peer_id tbl_hdr_col0;
    im_peer_id tbl_cell;
    im_peer_id drag_src;
    im_peer_id drop_tgt;
    im_peer_id parent_a;
    im_peer_id parent_b;
    im_peer_id child_reparent;
    im_peer_id lv_peer;
    im_listview lv;

    /* Mutable pattern backing state */
    volatile LONG invoke_count;
    volatile LONG disabled_invoke_count;
    volatile LONG modal_active;
    volatile LONG modal_finished;
    HANDLE modal_release_event;
    HANDLE stall_started_event;
    im_peer_toggle_state toggle_state;
    char value_buf[128];
    char password_buf[128];
    char text_doc[256];
    uint32_t text_doc_len;
    uint64_t text_version; /* 0: the program does not count its changes */
    uint32_t text_sel_start;
    uint32_t text_sel_end;
    uint32_t text_caret_offset;
    bool text_caret_active;
    bool text_comp_active;
    uint32_t text_comp_start;
    uint32_t text_comp_end;
    uint32_t text_target_start;
    uint32_t text_target_end;
    bool text_scrolled_into_view;
    im_peer_text_run text_runs[30];
    bool text_halves; /* two lines and two runs, whatever the text */
    im_number range_val;
    bool range_open; /* no limits */
    im_peer_expand_state expand_state;
    bool sel0;
    bool sel1;
    im_fixed scroll_h;
    im_fixed scroll_v;
    bool scrolled_into_view;
    bool lv_realized[4];
    im_peer_window_visual_state win_vis;
    im_peer_window_interaction_state win_interact;
    bool win_closed_by_pattern;
    volatile LONG win_idle_ready;
    im_fixed win_x;
    im_fixed win_y;
    im_fixed win_w;
    im_fixed win_h;
    im_fixed win_rot;
    DWORD ui_tid;
    volatile LONG focus_cb_calls;
    im_peer_id focus_cb_last;
    volatile LONG hit_cb_mode;
    volatile LONG hit_cb_calls;
    volatile LONG hit_cb_wrong_thread;
    volatile LONG hit_last_x_dip;
    volatile LONG hit_last_y_dip;
    volatile LONG hit_cb_mode5_ran;
    im_peer_id hit_removed_id;
    im_peer_id hit_offscreen_id;
    volatile LONG unrelated_events;
    bool reentrant_close_on_invoke;
    bool reentrant_destroy_on_event;
} uia_fixture;

static void unrelated_listener(im_peer_tree *tree, const im_peer_event *ev, void *ctx) {
    (void)tree; (void)ev;
    uia_fixture *f = (uia_fixture *)ctx;
    if (f) {
        InterlockedIncrement(&f->unrelated_events);
        if (f->reentrant_destroy_on_event && f->tree) {
            f->reentrant_destroy_on_event = false;
            im_uia_detach(&f->win);
            im_peer_tree_destroy(f->tree);
            f->tree = NULL;
        }
    }
}

static bool fixture_focus_cb(im_window *w, im_peer_tree *t, im_peer_id id, void *ctx) {
    (void)w; (void)t;
    uia_fixture *f = (uia_fixture *)ctx;
    if (!f) return false;
    InterlockedIncrement(&f->focus_cb_calls);
    f->focus_cb_last = id;
    return true;
}

static uint64_t fixture_hit_cb(im_window *w, im_peer_tree *t, int32_t x_dip, int32_t y_dip, void *ctx) {
    (void)w;
    uia_fixture *f = (uia_fixture *)ctx;
    if (!f) return IM_PEER_NONE;
    if (GetCurrentThreadId() != f->ui_tid) InterlockedIncrement(&f->hit_cb_wrong_thread);
    InterlockedExchange(&f->hit_last_x_dip, (LONG)x_dip);
    InterlockedExchange(&f->hit_last_y_dip, (LONG)y_dip);
    LONG mode = InterlockedCompareExchange(&f->hit_cb_mode, 0, 0);
    if (mode != 0) InterlockedIncrement(&f->hit_cb_calls);
    if (mode == 1) return f->btn_invoke;
    if (mode == 3) return f->hit_removed_id;
    if (mode == 4) return f->hit_offscreen_id;
    if (mode == 5) {
        InterlockedExchange(&f->hit_cb_mode5_ran, 1);
        im_peer_id old_root = f->root;
        (void)im_peer_remove(t, old_root);
        im_peer_desc nd = {0};
        nd.role = IM_ROLE_WINDOW; nd.explicit_name = "Replacement Root"; nd.automation_id = "replacement_root";
        nd.state_flags = TEST_PEER_STATE_DEFAULT | IM_PEER_STATE_KEYBOARD_FOCUSABLE;
        nd.bounds = (im_rect){ 0, 0, 640 * IM_ONE, 480 * IM_ONE };
        im_peer_id next_root = make_peer(t, IM_PEER_NONE, &nd);
        f->root = next_root;
        im_peer_desc cd = {0};
        cd.role = IM_ROLE_BUTTON; cd.explicit_name = "Replacement Child"; cd.automation_id = "replacement_child";
        cd.state_flags = TEST_PEER_STATE_DEFAULT | IM_PEER_STATE_KEYBOARD_FOCUSABLE;
        cd.bounds = (im_rect){ 0, 0, 640 * IM_ONE, 480 * IM_ONE };
        return make_peer(t, next_root, &cd);
    }
    return IM_PEER_NONE;
}

/* --- Pattern callbacks --- */

static im_peer_result cb_invoke(im_peer_tree *t, im_peer_id id, void *ctx) {
    (void)t;
    uia_fixture *f = (uia_fixture *)ctx;
    if (id == f->btn_disabled) {
        InterlockedIncrement(&f->disabled_invoke_count);
        return IM_PEER_ERR_DISABLED;
    }
    InterlockedIncrement(&f->invoke_count);
    if (f->reentrant_close_on_invoke) {
        f->reentrant_close_on_invoke = false;
        im_uia_detach(&f->win);
        im_window_close(&f->win);
        im_peer_tree_destroy(f->tree);
        f->tree = NULL;
        return IM_PEER_OK;
    }
    /* Simulate a modal wait released by the client AFTER Invoke returns, proving Invoke is async. */
    InterlockedExchange(&f->modal_active, 1);
    if (f->modal_release_event) {
        WaitForSingleObject(f->modal_release_event, 2000);
    }
    InterlockedExchange(&f->modal_active, 0);
    InterlockedExchange(&f->modal_finished, 1);
    return IM_PEER_OK;
}

static im_peer_result cb_toggle_get(im_peer_tree *t, im_peer_id id, void *ctx, im_peer_toggle_state *out) {
    (void)t; (void)id;
    *out = ((uia_fixture *)ctx)->toggle_state;
    return IM_PEER_OK;
}
static im_peer_result cb_toggle(im_peer_tree *t, im_peer_id id, void *ctx) {
    (void)t; (void)id;
    uia_fixture *f = (uia_fixture *)ctx;
    f->toggle_state = (im_peer_toggle_state)((f->toggle_state + 1) % 3);
    return IM_PEER_OK;
}

static im_peer_result cb_value_get(im_peer_tree *t, im_peer_id id, void *ctx, char *buf, size_t cap, size_t *out_len) {
    (void)t;
    uia_fixture *f = (uia_fixture *)ctx;
    const char *src = f->value_buf;
    if (id == f->txt_password) src = f->password_buf;
    if (id == f->txt_readonly) src = "locked";
    size_t n = strlen(src);
    if (out_len) *out_len = n;
    if (buf && cap > 0) {
        size_t c = n < cap - 1 ? n : cap - 1;
        memcpy(buf, src, c);
        buf[c] = '\0';
    }
    return IM_PEER_OK;
}
static im_peer_result cb_value_ro(im_peer_tree *t, im_peer_id id, void *ctx, bool *ro) {
    (void)t;
    uia_fixture *f = (uia_fixture *)ctx;
    if (ro) *ro = (id == f->txt_readonly);
    return IM_PEER_OK;
}
static im_peer_result cb_value_set(im_peer_tree *t, im_peer_id id, void *ctx, const char *val, size_t len) {
    uia_fixture *f = (uia_fixture *)ctx;
    if (id == f->txt_readonly) return IM_PEER_ERR_READONLY;
    char *dst = (id == f->txt_password) ? f->password_buf : f->value_buf;
    size_t c = len < 127 ? len : 127;
    memcpy(dst, val, c);
    dst[c] = '\0';
    im_peer_event ev = {0};
    ev.kind = IM_PEER_EVENT_PROPERTY_CHANGED;
    ev.peer = id;
    ev.property = IM_PEER_PROP_VALUE;
    im_peer_raise_event(t, &ev);
    return IM_PEER_OK;
}

static im_peer_result cb_range_get(im_peer_tree *t, im_peer_id id, void *ctx, im_peer_range_info *out) {
    (void)t; (void)id;
    uia_fixture *f = (uia_fixture *)ctx;
    out->value = f->range_val;
    out->minimum = im_number_make(0, 0);
    out->maximum = im_number_make(1, 2);
    if (f->range_open) out->minimum = out->maximum = im_number_none();
    out->small_change = im_number_make(1, 0);
    out->large_change = im_number_make(1, 1);
    out->is_read_only = false;
    return IM_PEER_OK;
}
static im_peer_result cb_range_set(im_peer_tree *t, im_peer_id id, void *ctx, im_number v) {
    (void)t; (void)id;
    uia_fixture *f = (uia_fixture *)ctx;
    f->range_val = v;
    return IM_PEER_OK;
}

static im_peer_result cb_expand_get(im_peer_tree *t, im_peer_id id, void *ctx, im_peer_expand_state *out) {
    (void)t; (void)id;
    *out = ((uia_fixture *)ctx)->expand_state;
    return IM_PEER_OK;
}
static im_peer_result cb_expand(im_peer_tree *t, im_peer_id id, void *ctx) {
    (void)t; (void)id;
    ((uia_fixture *)ctx)->expand_state = IM_EXPAND_EXPANDED;
    return IM_PEER_OK;
}
static im_peer_result cb_collapse(im_peer_tree *t, im_peer_id id, void *ctx) {
    (void)t; (void)id;
    ((uia_fixture *)ctx)->expand_state = IM_EXPAND_COLLAPSED;
    return IM_PEER_OK;
}

static im_peer_result cb_sel_get(im_peer_tree *t, im_peer_id id, void *ctx, im_peer_selection_info *out) {
    (void)t; (void)id; (void)ctx;
    out->can_select_multiple = true;
    out->is_selection_required = false;
    return IM_PEER_OK;
}
static im_peer_result cb_sel_items(im_peer_tree *t, im_peer_id id, void *ctx, im_peer_id *buf, uint32_t cap, uint32_t *out_n) {
    (void)t; (void)id;
    uia_fixture *f = (uia_fixture *)ctx;
    uint32_t n = 0;
    if (f->sel0) { if (buf && n < cap) buf[n] = f->lst_item0; n++; }
    if (f->sel1) { if (buf && n < cap) buf[n] = f->lst_item1; n++; }
    if (out_n) *out_n = n;
    return IM_PEER_OK;
}

static im_peer_result cb_sitem_get(im_peer_tree *t, im_peer_id id, void *ctx, bool *out_sel, im_peer_id *out_container) {
    (void)t;
    uia_fixture *f = (uia_fixture *)ctx;
    if (out_sel) *out_sel = (id == f->lst_item0) ? f->sel0 : f->sel1;
    if (out_container) *out_container = f->lst_select;
    return IM_PEER_OK;
}
static im_peer_result cb_sitem_select(im_peer_tree *t, im_peer_id id, void *ctx) {
    (void)t;
    uia_fixture *f = (uia_fixture *)ctx;
    f->sel0 = (id == f->lst_item0);
    f->sel1 = (id == f->lst_item1);
    return IM_PEER_OK;
}
static im_peer_result cb_sitem_add(im_peer_tree *t, im_peer_id id, void *ctx) {
    (void)t;
    uia_fixture *f = (uia_fixture *)ctx;
    if (id == f->lst_item0) f->sel0 = true;
    if (id == f->lst_item1) f->sel1 = true;
    return IM_PEER_OK;
}
static im_peer_result cb_sitem_remove(im_peer_tree *t, im_peer_id id, void *ctx) {
    (void)t;
    uia_fixture *f = (uia_fixture *)ctx;
    if (id == f->lst_item0) f->sel0 = false;
    if (id == f->lst_item1) f->sel1 = false;
    return IM_PEER_OK;
}

static im_peer_result cb_scroll_get(im_peer_tree *t, im_peer_id id, void *ctx, im_peer_scroll_info *out) {
    (void)t; (void)id;
    uia_fixture *f = (uia_fixture *)ctx;
    out->horizontal_percent = f->scroll_h;
    out->vertical_percent = f->scroll_v;
    out->horizontal_view_size = 50 * IM_ONE;
    out->vertical_view_size = 50 * IM_ONE;
    out->horizontally_scrollable = true;
    out->vertically_scrollable = true;
    return IM_PEER_OK;
}
static im_peer_result cb_scroll(im_peer_tree *t, im_peer_id id, void *ctx, im_peer_scroll_amount h, im_peer_scroll_amount v) {
    (void)t; (void)id;
    uia_fixture *f = (uia_fixture *)ctx;
    if (h == IM_SCROLL_LARGE_INCREMENT) f->scroll_h = 25 * IM_ONE;
    if (v == IM_SCROLL_SMALL_INCREMENT) f->scroll_v = 10 * IM_ONE;
    return IM_PEER_OK;
}
static im_peer_result cb_scroll_set(im_peer_tree *t, im_peer_id id, void *ctx, im_fixed hp, im_fixed vp) {
    (void)t; (void)id;
    uia_fixture *f = (uia_fixture *)ctx;
    if (hp != IM_FIXED_AUTO) {
        if (hp < 0 || hp > 100 * IM_ONE) return IM_PEER_ERR_OUT_OF_RANGE;
        f->scroll_h = hp;
    }
    if (vp != IM_FIXED_AUTO) {
        if (vp < 0 || vp > 100 * IM_ONE) return IM_PEER_ERR_OUT_OF_RANGE;
        f->scroll_v = vp;
    }
    return IM_PEER_OK;
}
static im_peer_result cb_scroll_into_view(im_peer_tree *t, im_peer_id id, void *ctx) {
    (void)t; (void)id;
    ((uia_fixture *)ctx)->scrolled_into_view = true;
    return IM_PEER_OK;
}

static im_peer_result cb_grid_get(im_peer_tree *t, im_peer_id id, void *ctx, int32_t *out_rows, int32_t *out_cols) {
    (void)t; (void)id; (void)ctx;
    if (out_rows) *out_rows = 2;
    if (out_cols) *out_cols = 2;
    return IM_PEER_OK;
}
static im_peer_result cb_grid_item(im_peer_tree *t, im_peer_id id, void *ctx, int32_t r, int32_t c, im_peer_id *out) {
    (void)t; (void)id;
    uia_fixture *f = (uia_fixture *)ctx;
    if (r == 1 && c == 1) { *out = f->tbl_cell; return IM_PEER_OK; }
    return IM_PEER_ERR_OUT_OF_RANGE;
}
static im_peer_result cb_gitem_get(im_peer_tree *t, im_peer_id id, void *ctx, im_peer_grid_item_info *out) {
    (void)t; (void)id;
    uia_fixture *f = (uia_fixture *)ctx;
    out->row = 1; out->column = 1; out->row_span = 1; out->column_span = 1;
    out->containing_grid = f->tbl_grid;
    return IM_PEER_OK;
}
static im_peer_result cb_table_major(im_peer_tree *t, im_peer_id id, void *ctx, im_peer_row_or_column_major *out) {
    (void)t; (void)id; (void)ctx;
    *out = IM_TABLE_ROW_MAJOR;
    return IM_PEER_OK;
}
static im_peer_result cb_table_hdrs(im_peer_tree *t, im_peer_id id, void *ctx, bool col_hdrs, im_peer_id *buf, uint32_t cap, uint32_t *out_n) {
    (void)t; (void)id;
    uia_fixture *f = (uia_fixture *)ctx;
    if (buf && cap >= 1) buf[0] = col_hdrs ? f->tbl_hdr_col0 : f->tbl_hdr_row0;
    if (out_n) *out_n = 1;
    return IM_PEER_OK;
}

static const char *g_drag_effects[] = { "Move", "Copy" };
static im_peer_result cb_drag_get(im_peer_tree *t, im_peer_id id, void *ctx, im_peer_drag_info *out) {
    (void)t; (void)id; (void)ctx;
    out->is_grabbed = true;
    out->drop_effect = "Move";
    out->drop_effects = g_drag_effects;
    out->drop_effect_count = 2u;
    return IM_PEER_OK;
}
static im_peer_result cb_drag_grabbed(im_peer_tree *t, im_peer_id id, void *ctx, im_peer_id *buf, uint32_t cap, uint32_t *out_n) {
    (void)t; (void)id;
    uia_fixture *f = (uia_fixture *)ctx;
    if (buf && cap >= 1) buf[0] = f->drag_src;
    if (out_n) *out_n = 1u;
    return IM_PEER_OK;
}
static const char *g_drop_effects[] = { "Copy" };
static im_peer_result cb_drop_get(im_peer_tree *t, im_peer_id id, void *ctx, im_peer_drop_target_info *out) {
    (void)t; (void)id; (void)ctx;
    out->drop_target_effect = "Copy";
    out->drop_target_effects = g_drop_effects;
    out->drop_target_effect_count = 1u;
    return IM_PEER_OK;
}

static im_peer_result cb_win_get(im_peer_tree *t, im_peer_id id, void *ctx, im_peer_window_info *out) {
    (void)t; (void)id;
    uia_fixture *f = (uia_fixture *)ctx;
    out->can_maximize = true;
    out->can_minimize = true;
    out->is_modal = false;
    out->is_topmost = false;
    out->visual_state = f->win_vis;
    out->interaction_state = f->win_interact;
    return IM_PEER_OK;
}
static im_peer_result cb_win_set_vis(im_peer_tree *t, im_peer_id id, void *ctx, im_peer_window_visual_state s) {
    (void)t; (void)id;
    ((uia_fixture *)ctx)->win_vis = s;
    return IM_PEER_OK;
}
static im_peer_result cb_win_close(im_peer_tree *t, im_peer_id id, void *ctx) {
    (void)t; (void)id;
    ((uia_fixture *)ctx)->win_closed_by_pattern = true;
    return IM_PEER_OK;
}
static im_peer_result cb_win_wait_idle(im_peer_tree *t, im_peer_id id, void *ctx, int32_t ms, bool *out_idle) {
    (void)t; (void)id; (void)ms;
    uia_fixture *f = (uia_fixture *)ctx;
    *out_idle = (InterlockedCompareExchange(&f->win_idle_ready, 0, 0) != 0);
    return IM_PEER_OK;
}

static im_peer_result cb_xform_get(im_peer_tree *t, im_peer_id id, void *ctx, im_peer_transform_info *out) {
    (void)t; (void)id; (void)ctx;
    out->can_move = true; out->can_resize = true; out->can_rotate = true;
    return IM_PEER_OK;
}
static im_peer_result cb_xform_move(im_peer_tree *t, im_peer_id id, void *ctx, im_fixed x, im_fixed y) {
    (void)t; (void)id;
    uia_fixture *f = (uia_fixture *)ctx;
    f->win_x = x; f->win_y = y;
    return IM_PEER_OK;
}
static im_peer_result cb_xform_resize(im_peer_tree *t, im_peer_id id, void *ctx, im_fixed w, im_fixed h) {
    (void)t; (void)id;
    uia_fixture *f = (uia_fixture *)ctx;
    f->win_w = w; f->win_h = h;
    return IM_PEER_OK;
}
static im_peer_result cb_xform_rotate(im_peer_tree *t, im_peer_id id, void *ctx, im_fixed deg) {
    (void)t; (void)id;
    ((uia_fixture *)ctx)->win_rot = deg;
    return IM_PEER_OK;
}

static const char *g_text_font_names[30] = {
    "Font0", "Font1", "Font2", "Font3", "Font4", "Font5",
    "Font6", "Font7", "Font8", "Font9", "Font10", "Font11",
    "Font12", "Font13", "Font14", "Font15", "Font16", "Font17",
    "Font18", "Font19", "Font20", "Font21", "Font22", "Font23",
    "Font24", "Font25", "Font26", "Font27", "Font28", "Font29"
};

static im_peer_result cb_text_get_version(im_peer_tree *t, im_peer_id id, void *ctx, uint64_t *out) {
    (void)t;
    (void)id;
    *out = ((uia_fixture *)ctx)->text_version;
    return *out ? IM_PEER_OK : IM_PEER_ERR_UNSUPPORTED;
}

static im_peer_result cb_text_get_doc(im_peer_tree *t, im_peer_id id, void *ctx, char *buf, size_t cap, size_t *out_len) {
    (void)t;
    uia_fixture *f = (uia_fixture *)ctx;
    const char *src = (id == f->txt_password) ? f->password_buf : f->text_doc;
    size_t n = strlen(src);
    if (out_len) *out_len = n;
    if (buf && cap > 0) {
        size_t c = n < cap - 1 ? n : cap - 1;
        memcpy(buf, src, c);
        buf[c] = '\0';
    }
    return IM_PEER_OK;
}
static im_peer_result cb_text_get_sel(im_peer_tree *t, im_peer_id id, void *ctx, uint32_t *out_s, uint32_t *out_e) {
    (void)t; (void)id;
    uia_fixture *f = (uia_fixture *)ctx;
    if (out_s) *out_s = f->text_sel_start;
    if (out_e) *out_e = f->text_sel_end;
    return IM_PEER_OK;
}
static im_peer_result cb_text_set_sel(im_peer_tree *t, im_peer_id id, void *ctx, uint32_t s, uint32_t e) {
    (void)t; (void)id;
    uia_fixture *f = (uia_fixture *)ctx;
    if (s > f->text_doc_len) s = f->text_doc_len;
    if (e > f->text_doc_len) e = f->text_doc_len;
    if (e < s) e = s;
    f->text_sel_start = s;
    f->text_sel_end = e;
    f->text_caret_offset = e;
    return IM_PEER_OK;
}
static im_peer_result cb_text_get_runs(im_peer_tree *t, im_peer_id id, void *ctx,
                                       im_peer_text_run *out_runs, uint32_t cap, uint32_t *out_count) {
    (void)t;
    uia_fixture *f = (uia_fixture *)ctx;
    if (id == f->txt_password) {
        if (out_count) *out_count = 0u;
        return IM_PEER_OK;
    }
    if (f->text_halves) {
        im_peer_text_run halves[2] = {f->text_runs[0], f->text_runs[1]};
        halves[0].start = 0u;
        halves[0].end = halves[1].start = f->text_doc_len / 2u;
        halves[1].end = f->text_doc_len;
        if (out_count) *out_count = 2u;
        for (uint32_t i = 0u; out_runs && i < cap && i < 2u; i++) out_runs[i] = halves[i];
        return IM_PEER_OK;
    }
    if (out_count) *out_count = 30u;
    if (out_runs && cap > 0u) {
        uint32_t n = cap < 30u ? cap : 30u;
        for (uint32_t i = 0u; i < n; i++) out_runs[i] = f->text_runs[i];
    }
    return IM_PEER_OK;
}
static im_peer_result cb_text_get_line_range(im_peer_tree *t, im_peer_id id, void *ctx,
                                             uint32_t off, uint32_t *out_s, uint32_t *out_e) {
    (void)t; (void)id;
    uia_fixture *f = (uia_fixture *)ctx;
    if (f->text_halves) {
        const uint32_t half = f->text_doc_len / 2u;
        *out_s = off < half ? 0u : half;
        *out_e = off < half ? half : f->text_doc_len;
        return IM_PEER_OK;
    }
    /* Wrap first paragraph [0, 31) into two visual lines: [0, 17) and [17, 31). */
    if (off < 17u) { *out_s = 0u; *out_e = 17u; }
    else if (off < 31u) { *out_s = 17u; *out_e = 31u; }
    else if (off < 62u) { *out_s = 31u; *out_e = 62u; }
    else { *out_s = 62u; *out_e = f->text_doc_len; }
    return IM_PEER_OK;
}
static im_peer_result cb_text_get_rects(im_peer_tree *t, im_peer_id id, void *ctx,
                                        uint32_t s, uint32_t e, im_rect *out_rects, uint32_t cap, uint32_t *out_count) {
    (void)t; (void)id; (void)ctx;
    if (out_count) *out_count = 1u;
    if (out_rects && cap >= 1u) {
        uint32_t width_chars = (e > s) ? (e - s) : 1u;
        im_fixed left = (20 + (int32_t)(s * 2)) * IM_ONE;
        im_fixed top = 380 * IM_ONE;
        out_rects[0] = (im_rect){ left, top, left + (int32_t)(width_chars * 4) * IM_ONE, top + 20 * IM_ONE };
    }
    return IM_PEER_OK;
}
static im_peer_result cb_text_offset_from_pt(im_peer_tree *t, im_peer_id id, void *ctx,
                                             im_fixed x, im_fixed y, uint32_t *out_offset) {
    (void)t; (void)id; (void)y;
    uia_fixture *f = (uia_fixture *)ctx;
    int32_t dx = (x / IM_ONE) - 20;
    if (dx < 0) dx = 0;
    uint32_t off = (uint32_t)(dx / 2);
    if (off > f->text_doc_len) off = f->text_doc_len;
    *out_offset = off;
    return IM_PEER_OK;
}
static im_peer_result cb_text_get_caret(im_peer_tree *t, im_peer_id id, void *ctx,
                                        uint32_t *out_offset, bool *out_active) {
    (void)t; (void)id;
    uia_fixture *f = (uia_fixture *)ctx;
    if (out_offset) *out_offset = f->text_caret_offset;
    if (out_active) *out_active = f->text_caret_active;
    return IM_PEER_OK;
}
static im_peer_result cb_text_get_composition(im_peer_tree *t, im_peer_id id, void *ctx,
                                              uint32_t *out_cs, uint32_t *out_ce,
                                              uint32_t *out_ts, uint32_t *out_te, bool *out_active) {
    (void)t; (void)id;
    uia_fixture *f = (uia_fixture *)ctx;
    if (out_cs) *out_cs = f->text_comp_start;
    if (out_ce) *out_ce = f->text_comp_end;
    if (out_ts) *out_ts = f->text_target_start;
    if (out_te) *out_te = f->text_target_end;
    if (out_active) *out_active = f->text_comp_active;
    return IM_PEER_OK;
}
static im_peer_result cb_text_get_visible_range(im_peer_tree *t, im_peer_id id, void *ctx,
                                                uint32_t *out_s, uint32_t *out_e) {
    (void)t; (void)id; (void)ctx;
    if (out_s) *out_s = 0u;
    if (out_e) *out_e = 31u;
    return IM_PEER_OK;
}
static im_peer_result cb_text_scroll_into_view(im_peer_tree *t, im_peer_id id, void *ctx,
                                               uint32_t s, uint32_t e, bool align_to_top) {
    (void)t; (void)id; (void)s; (void)e; (void)align_to_top;
    ((uia_fixture *)ctx)->text_scrolled_into_view = true;
    return IM_PEER_OK;
}

static volatile LONG g_paints;
static void dummy_paint(im_window *w, im_canvas *c) { (void)w; (void)c; InterlockedIncrement(&g_paints); }

/* The real boxes need a font for their geometry: Segoe UI of this Windows. The bytes live as long as the program. */
static bool load_font(im_font *font, uint8_t **bytes) {
    char path[MAX_PATH + 32];
    const UINT at = GetWindowsDirectoryA(path, MAX_PATH);
    if (!at || at >= MAX_PATH) return false;
    memcpy(path + at, "\\Fonts\\segoeui.ttf", sizeof("\\Fonts\\segoeui.ttf"));
    FILE *file = fopen(path, "rb");
    if (!file) return false;
    fseek(file, 0, SEEK_END);
    const long size = ftell(file);
    fseek(file, 0, SEEK_SET);
    *bytes = size > 0 ? malloc((size_t)size) : NULL;
    const bool read = *bytes && fread(*bytes, 1u, (size_t)size, file) == (size_t)size;
    fclose(file);
    return read && im_font_init_face(font, *bytes, (size_t)size, 0u);
}

static bool fixture_init(uia_fixture *f) {
    memset(f, 0, sizeof(*f));
    strcpy(f->value_buf, "hello");
    strcpy(f->password_buf, "TopSecret42!");
    f->range_val = im_number_make(20, 0);
    f->expand_state = IM_EXPAND_COLLAPSED;
    f->sel0 = true;
    f->scroll_h = 0;
    f->scroll_v = 0;
    f->win_vis = IM_WINDOW_VISUAL_NORMAL;
    f->win_interact = IM_WINDOW_INTERACTION_READY_FOR_USER_INTERACTION;
    f->modal_release_event = CreateEventW(NULL, TRUE, FALSE, NULL);
    f->stall_started_event = CreateEventW(NULL, TRUE, FALSE, NULL);

    memset(&f->win, 0, sizeof(f->win));
    f->win.title = L"UIA Test Fixture";
    f->win.width = 640;
    f->win.height = 480;
    f->win.paint = dummy_paint;
    if (!im_window_open(&f->win, true)) return false;

    f->tree = (im_peer_tree *)calloc(1, sizeof(im_peer_tree));
    if (!f->tree || im_peer_tree_init(f->tree, test_allocator()) != IM_PEER_OK) return false;

    im_peer_desc d = {0};
    d.role = IM_ROLE_WINDOW; d.explicit_name = "UIA Test Fixture"; d.automation_id = "fixture_root";
    d.state_flags = TEST_PEER_STATE_DEFAULT | IM_PEER_STATE_KEYBOARD_FOCUSABLE;
    d.bounds = (im_rect){ 0, 0, 640 * IM_ONE, 480 * IM_ONE };
    f->root = make_peer(f->tree, IM_PEER_NONE, &d);

    /* Root Window + Transform patterns */
    static const im_peer_pattern_ops root_ops = {
        .window_get = cb_win_get,
        .window_set_visual_state = cb_win_set_vis,
        .window_close = cb_win_close,
        .window_wait_for_input_idle = cb_win_wait_idle,
        .transform_get = cb_xform_get,
        .transform_move = cb_xform_move,
        .transform_resize = cb_xform_resize,
        .transform_rotate = cb_xform_rotate,
    };
    im_peer_set_patterns(f->tree, f->root, IM_PAT_WINDOW | IM_PAT_TRANSFORM, &root_ops, f);

    /* Invoke button */
    d = (im_peer_desc){0};
    d.role = IM_ROLE_BUTTON; d.explicit_name = "Run Action"; d.automation_id = "btn_invoke";
    d.state_flags = TEST_PEER_STATE_DEFAULT | IM_PEER_STATE_KEYBOARD_FOCUSABLE;
    d.bounds = (im_rect){ 20 * IM_ONE, 20 * IM_ONE, 140 * IM_ONE, 60 * IM_ONE };
    f->btn_invoke = make_peer(f->tree, f->root, &d);
    static const im_peer_pattern_ops inv_ops = { .invoke = cb_invoke };
    im_peer_set_patterns(f->tree, f->btn_invoke, IM_PAT_INVOKE, &inv_ops, f);

    /* Disabled button */
    d.explicit_name = "Disabled Action"; d.automation_id = "btn_disabled";
    d.state_flags = IM_PEER_STATE_CONTROL_ELEMENT | IM_PEER_STATE_CONTENT_ELEMENT; /* ENABLED cleared */
    d.bounds = (im_rect){ 160 * IM_ONE, 20 * IM_ONE, 280 * IM_ONE, 60 * IM_ONE };
    f->btn_disabled = make_peer(f->tree, f->root, &d);
    im_peer_set_patterns(f->tree, f->btn_disabled, IM_PAT_INVOKE, &inv_ops, f);

    /* Toggle checkbox */
    d = (im_peer_desc){0};
    d.role = IM_ROLE_CHECKBOX; d.explicit_name = "Enable Feature"; d.automation_id = "chk_toggle";
    d.state_flags = TEST_PEER_STATE_DEFAULT | IM_PEER_STATE_KEYBOARD_FOCUSABLE;
    d.bounds = (im_rect){ 20 * IM_ONE, 80 * IM_ONE, 180 * IM_ONE, 110 * IM_ONE };
    f->chk_toggle = make_peer(f->tree, f->root, &d);
    static const im_peer_pattern_ops tog_ops = { .get_toggle_state = cb_toggle_get, .toggle = cb_toggle };
    im_peer_set_patterns(f->tree, f->chk_toggle, IM_PAT_TOGGLE, &tog_ops, f);

    /* Value edit, readonly edit, password edit */
    static const im_peer_pattern_ops val_ops = { .get_value = cb_value_get, .set_value = cb_value_set, .value_is_readonly = cb_value_ro };
    d = (im_peer_desc){0};
    d.role = IM_ROLE_EDIT; d.explicit_name = "Plain Input"; d.automation_id = "txt_value";
    d.state_flags = TEST_PEER_STATE_DEFAULT | IM_PEER_STATE_KEYBOARD_FOCUSABLE;
    d.bounds = (im_rect){ 20 * IM_ONE, 120 * IM_ONE, 200 * IM_ONE, 150 * IM_ONE };
    f->txt_value = make_peer(f->tree, f->root, &d);
    im_peer_set_patterns(f->tree, f->txt_value, IM_PAT_VALUE, &val_ops, f);

    d.explicit_name = "Readonly Input"; d.automation_id = "txt_readonly";
    d.bounds = (im_rect){ 210 * IM_ONE, 120 * IM_ONE, 380 * IM_ONE, 150 * IM_ONE };
    f->txt_readonly = make_peer(f->tree, f->root, &d);
    im_peer_set_patterns(f->tree, f->txt_readonly, IM_PAT_VALUE, &val_ops, f);

    d.explicit_name = "Password Input"; d.automation_id = "txt_password";
    d.state_flags = TEST_PEER_STATE_DEFAULT | IM_PEER_STATE_KEYBOARD_FOCUSABLE | IM_PEER_STATE_PASSWORD;
    d.bounds = (im_rect){ 390 * IM_ONE, 120 * IM_ONE, 560 * IM_ONE, 150 * IM_ONE };
    f->txt_password = make_peer(f->tree, f->root, &d);
    static const im_peer_pattern_ops val_text_ops = {
        .get_value = cb_value_get, .set_value = cb_value_set, .value_is_readonly = cb_value_ro,
        .text_get_document = cb_text_get_doc,
        .text_get_version = cb_text_get_version,
        .text_get_selection = cb_text_get_sel,
        .text_set_selection = cb_text_set_sel,
        .text_get_runs = cb_text_get_runs,
        .text_get_line_range = cb_text_get_line_range,
        .text_get_bounding_rects = cb_text_get_rects,
        .text_offset_from_point = cb_text_offset_from_pt,
        .text_get_caret = cb_text_get_caret,
        .text_get_composition = cb_text_get_composition,
        .text_get_visible_range = cb_text_get_visible_range,
        .text_scroll_into_view = cb_text_scroll_into_view,
    };
    im_peer_set_patterns(f->tree, f->txt_password, IM_PAT_VALUE | IM_PAT_TEXT, &val_text_ops, f);

    /* Rich multi-paragraph/multi-line/multi-word UTF-8 Text peer with 30 styled runs */
    static const char k_rich_doc[] =
        "Alpha beta gamma delta epsilon\n"
        "Second caf\xc3\xa9 paragraph line ok\n"
        "Third paragraph final words end";
    strcpy(f->text_doc, k_rich_doc);
    f->text_doc_len = (uint32_t)strlen(f->text_doc);
    f->text_sel_start = 0u;
    f->text_sel_end = 5u;
    f->text_caret_offset = 6u;
    f->text_caret_active = true;
    uint32_t run_pos = 0u;
    for (uint32_t i = 0u; i < 30u; i++) {
        uint32_t end = (i == 29u) ? f->text_doc_len : (run_pos + 3u);
        while (end < f->text_doc_len && ((unsigned char)f->text_doc[end] & 0xC0u) == 0x80u) end++;
        if (end > f->text_doc_len) end = f->text_doc_len;
        im_peer_text_run *rn = &f->text_runs[i];
        memset(rn, 0, sizeof(*rn));
        rn->start = run_pos;
        rn->end = end;
        rn->font_name = g_text_font_names[i];
        rn->font_size = (int32_t)(10u + (i % 10u)) * IM_ONE;
        rn->font_weight = 400 + (int32_t)(i % 5u) * 100;
        rn->foreground_argb = 0xFF000000u | ((i * 7u) << 16) | ((i * 5u) << 8) | (i * 3u);
        rn->background_argb = 0xFFFFFFFFu - (i * 0x010203u);
        rn->is_italic = (i % 2u) == 1u;
        rn->right_to_left = (i % 4u) == 1u;
        rn->is_underline = (i % 3u) == 1u;
        rn->is_link = (i % 5u) == 0u;
        if (rn->is_link) {
            rn->link_target_start = 62u; /* "Third" */
            rn->link_target_end = 67u;
        }
        rn->is_spelling_error = (i % 7u) == 0u;
        run_pos = end;
    }
    d = (im_peer_desc){0};
    d.role = IM_ROLE_DOCUMENT; d.explicit_name = "Rich Text"; d.automation_id = "txt_rich";
    d.state_flags = TEST_PEER_STATE_DEFAULT | IM_PEER_STATE_KEYBOARD_FOCUSABLE;
    d.bounds = (im_rect){ 20 * IM_ONE, 380 * IM_ONE, 560 * IM_ONE, 460 * IM_ONE };
    f->txt_rich = make_peer(f->tree, f->root, &d);
    im_peer_set_patterns(f->tree, f->txt_rich, IM_PAT_TEXT, &val_text_ops, f);

    /* RangeValue slider */
    d = (im_peer_desc){0};
    d.role = IM_ROLE_SLIDER; d.explicit_name = "Volume"; d.automation_id = "sld_range";
    d.state_flags = TEST_PEER_STATE_DEFAULT | IM_PEER_STATE_KEYBOARD_FOCUSABLE;
    d.bounds = (im_rect){ 20 * IM_ONE, 160 * IM_ONE, 220 * IM_ONE, 190 * IM_ONE };
    f->sld_range = make_peer(f->tree, f->root, &d);
    static const im_peer_pattern_ops rng_ops = { .range_get = cb_range_get, .range_set_value = cb_range_set };
    im_peer_set_patterns(f->tree, f->sld_range, IM_PAT_RANGE_VALUE, &rng_ops, f);

    /* ExpandCollapse combobox */
    d = (im_peer_desc){0};
    d.role = IM_ROLE_COMBOBOX; d.explicit_name = "Options"; d.automation_id = "cmb_expand";
    d.state_flags = TEST_PEER_STATE_DEFAULT | IM_PEER_STATE_KEYBOARD_FOCUSABLE;
    d.bounds = (im_rect){ 20 * IM_ONE, 200 * IM_ONE, 220 * IM_ONE, 230 * IM_ONE };
    f->cmb_expand = make_peer(f->tree, f->root, &d);
    static const im_peer_pattern_ops exp_ops = { .get_expand_state = cb_expand_get, .expand = cb_expand, .collapse = cb_collapse };
    im_peer_set_patterns(f->tree, f->cmb_expand, IM_PAT_EXPAND_COLLAPSE, &exp_ops, f);

    /* Selection + Scroll list with 2 items (SelectionItem + ScrollItem) */
    d = (im_peer_desc){0};
    d.role = IM_ROLE_LIST; d.explicit_name = "Items"; d.automation_id = "lst_select";
    d.state_flags = TEST_PEER_STATE_DEFAULT;
    d.bounds = (im_rect){ 20 * IM_ONE, 240 * IM_ONE, 220 * IM_ONE, 320 * IM_ONE };
    f->lst_select = make_peer(f->tree, f->root, &d);
    static const im_peer_pattern_ops lst_ops = {
        .selection_get = cb_sel_get, .selection_get_items = cb_sel_items,
        .scroll_get = cb_scroll_get, .scroll = cb_scroll, .scroll_set_percent = cb_scroll_set,
    };
    im_peer_set_patterns(f->tree, f->lst_select, IM_PAT_SELECTION | IM_PAT_SCROLL, &lst_ops, f);

    static const im_peer_pattern_ops sitem_ops = {
        .selection_item_is_selected = cb_sitem_get, .selection_item_select = cb_sitem_select,
        .selection_item_add = cb_sitem_add, .selection_item_remove = cb_sitem_remove,
        .scroll_into_view = cb_scroll_into_view,
    };
    d.role = IM_ROLE_LISTITEM; d.explicit_name = "Item Zero"; d.automation_id = "lst_item0";
    d.bounds = (im_rect){ 24 * IM_ONE, 244 * IM_ONE, 216 * IM_ONE, 276 * IM_ONE };
    f->lst_item0 = make_peer(f->tree, f->lst_select, &d);
    im_peer_set_patterns(f->tree, f->lst_item0, IM_PAT_SELECTION_ITEM | IM_PAT_SCROLL_ITEM, &sitem_ops, f);
    d.explicit_name = "Item One"; d.automation_id = "lst_item1";
    d.bounds = (im_rect){ 24 * IM_ONE, 280 * IM_ONE, 216 * IM_ONE, 312 * IM_ONE };
    f->lst_item1 = make_peer(f->tree, f->lst_select, &d);
    im_peer_set_patterns(f->tree, f->lst_item1, IM_PAT_SELECTION_ITEM | IM_PAT_SCROLL_ITEM, &sitem_ops, f);

    /* Table + Grid + TableItem + GridItem with row/col headers */
    d = (im_peer_desc){0};
    d.role = IM_ROLE_TABLE; d.explicit_name = "Metrics"; d.automation_id = "tbl_grid";
    d.state_flags = TEST_PEER_STATE_DEFAULT;
    d.bounds = (im_rect){ 240 * IM_ONE, 200 * IM_ONE, 500 * IM_ONE, 320 * IM_ONE };
    f->tbl_grid = make_peer(f->tree, f->root, &d);
    static const im_peer_pattern_ops tbl_ops = {
        .grid_get = cb_grid_get, .grid_get_item = cb_grid_item,
        .table_get_major = cb_table_major, .table_get_headers = cb_table_hdrs,
    };
    im_peer_set_patterns(f->tree, f->tbl_grid, IM_PAT_GRID | IM_PAT_TABLE, &tbl_ops, f);

    d.role = IM_ROLE_HEADERITEM; d.explicit_name = "RowHdr0"; d.automation_id = "tbl_hdr_row0";
    f->tbl_hdr_row0 = make_peer(f->tree, f->tbl_grid, &d);
    d.explicit_name = "ColHdr0"; d.automation_id = "tbl_hdr_col0";
    f->tbl_hdr_col0 = make_peer(f->tree, f->tbl_grid, &d);
    d.role = IM_ROLE_DATAITEM; d.explicit_name = "Cell 1,1"; d.automation_id = "tbl_cell";
    f->tbl_cell = make_peer(f->tree, f->tbl_grid, &d);
    static const im_peer_pattern_ops cell_ops = {
        .grid_item_get = cb_gitem_get,
        .table_item_get_headers = cb_table_hdrs,
    };
    im_peer_set_patterns(f->tree, f->tbl_cell, IM_PAT_GRID_ITEM | IM_PAT_TABLE_ITEM, &cell_ops, f);

    /* Drag + DropTarget */
    d = (im_peer_desc){0};
    d.role = IM_ROLE_GROUP; d.explicit_name = "Drag Source"; d.automation_id = "drag_src";
    d.state_flags = TEST_PEER_STATE_DEFAULT;
    d.bounds = (im_rect){ 240 * IM_ONE, 330 * IM_ONE, 340 * IM_ONE, 370 * IM_ONE };
    f->drag_src = make_peer(f->tree, f->root, &d);
    static const im_peer_pattern_ops drg_ops = {
        .drag_get = cb_drag_get, .drag_get_grabbed_items = cb_drag_grabbed,
    };
    im_peer_set_patterns(f->tree, f->drag_src, IM_PAT_DRAG, &drg_ops, f);

    d.explicit_name = "Drop Target"; d.automation_id = "drop_tgt";
    d.bounds = (im_rect){ 360 * IM_ONE, 330 * IM_ONE, 460 * IM_ONE, 370 * IM_ONE };
    f->drop_tgt = make_peer(f->tree, f->root, &d);
    static const im_peer_pattern_ops drp_ops = { .drop_target_get = cb_drop_get };
    im_peer_set_patterns(f->tree, f->drop_tgt, IM_PAT_DROP_TARGET, &drp_ops, f);

    /* Real ListView (ItemContainer + VirtualizedItem) */
    im_palette pal = {0};
    im_listview_init(&f->lv, test_allocator(), &pal);
    im_listview_set_items(&f->lv, 3u, test_lv_row_provider, f);
    im_listview_set_row_count(&f->lv, 3u, 32 * IM_ONE); /* Row 0 realized, Row 1/2 unrealized! */
    f->lv_peer = IM_PEER_NONE;
    if (im_listview_create_peer(&f->lv, f->tree, f->root, &f->lv_peer) == IM_PEER_OK) {
        im_peer_set_name(f->tree, f->lv_peer, "Virtual List", 12u);
        im_peer_set_automation_id(f->tree, f->lv_peer, "lv_peer", 7u);
    }

    /* Real TextBox (real text events, backward selection caret, sub-rect geometry, hit-test) */
    if (!load_font(&f->tb_font, &f->tb_font_bytes)) return false;
    im_text_box_init(&f->tb, test_allocator(), NULL, &pal);
    im_text_box_set_font(&f->tb, &f->tb_font, 0);
    im_text_box_set_text(&f->tb, "Hello backward selection", 24u, 0u);
    im_text_box_layout(&f->tb, (im_rect){ 20 * IM_ONE, 465 * IM_ONE, 420 * IM_ONE, 495 * IM_ONE }, IM_ONE, 0u);
    im_text_box_select(&f->tb, 14u, 6u); /* backward: anchor=14, active=6 */
    f->tb.focused = true;
    f->tb_peer = IM_PEER_NONE;
    if (im_text_box_create_peer(&f->tb, f->tree, f->root, &f->tb_peer) == IM_PEER_OK) {
        im_peer_set_name(f->tree, f->tb_peer, "Real TextBox", 12u);
        im_peer_set_automation_id(f->tree, f->tb_peer, "tb_real", 7u);
    }

    /* A real NavigationView below the window's other parts */
    static const im_nav_entry places[] = {
        {.id = 1u, .text = "Start", .automation_id = "nav_start"},
        {.id = 2u, .text = "Letters", .automation_id = "nav_letters"},
        {.id = 3u, .depth = 1, .text = "Unread", .automation_id = "nav_unread"},
        {.id = 4u, .text = "Parcels", .automation_id = "nav_parcels", .disabled = true},
    };
    const im_nav_fonts nav_fonts = {.body = &f->tb_font, .semibold = &f->tb_font};
    im_peer_id nav_peer = IM_PEER_NONE;
    if (!im_navigation_view_init(&f->nav, &pal, &nav_fonts, test_allocator()) || !im_navigation_view_set_entries(&f->nav, places, 4u, 0u) ||
        !im_navigation_view_choose(&f->nav, 1u, 0u)) return false;
    im_navigation_view_set_appearance(&f->nav, &(im_appearance){.text_scale_percent = 100, .reduced_animation = true}, 0u);
    im_navigation_view_layout(&f->nav, (im_rect){ 0, 600 * IM_ONE, 1100 * IM_ONE, 1100 * IM_ONE }, IM_ONE, 0u);
    if (im_navigation_view_create_peer(&f->nav, f->tree, f->root, &nav_peer) != IM_PEER_OK) return false;

    /* Reparenting / descendant effective-state test containers */
    d = (im_peer_desc){0};
    d.role = IM_ROLE_GROUP; d.explicit_name = "Parent A"; d.automation_id = "parent_a";
    d.state_flags = TEST_PEER_STATE_DEFAULT;
    f->parent_a = make_peer(f->tree, f->root, &d);

    d.explicit_name = "Parent B"; d.automation_id = "parent_b";
    d.state_flags = IM_PEER_STATE_CONTROL_ELEMENT | IM_PEER_STATE_CONTENT_ELEMENT; /* disabled! */
    f->parent_b = make_peer(f->tree, f->root, &d);

    d.role = IM_ROLE_BUTTON; d.explicit_name = "Moving Child"; d.automation_id = "child_reparent";
    d.state_flags = TEST_PEER_STATE_DEFAULT;
    f->child_reparent = make_peer(f->tree, f->parent_a, &d);

    return true;
}

/* --- Mode 1: Idle zero-DLL-load + unrelated listener preservation --- */
static int run_mode_idle(void) {
    uia_fixture f;
    CHECK(fixture_init(&f), "fixture_init");
    uint64_t ulid = 0;
    CHECK(im_peer_add_listener(f.tree, unrelated_listener, &f, &ulid) == IM_PEER_OK, "add unrelated listener");
    CHECK(im_uia_attach(&f.win, f.tree), "im_uia_attach");
    CHECK(!im_uia_is_active(&f.win), "must be inactive while idle");
    CHECK(im_uia_provider_count(&f.win) == 0u, "must allocate 0 providers while idle");
    CHECK(GetModuleHandleW(L"uiautomationcore.dll") == NULL, "must not load uiautomationcore.dll while idle");

    im_peer_set_name(f.tree, f.btn_invoke, "Updated While Idle", 18u);
    CHECK(f.unrelated_events >= 1, "unrelated listener must still fire while UIA attached");
    CHECK(!im_uia_is_active(&f.win), "still inactive after peer mutations");
    CHECK(im_uia_provider_count(&f.win) == 0u, "still 0 providers after peer mutations");
    CHECK(GetModuleHandleW(L"uiautomationcore.dll") == NULL, "still no uiautomationcore.dll loaded");

    LONG before = f.unrelated_events;
    im_uia_detach(&f.win);
    im_peer_set_name(f.tree, f.btn_invoke, "Updated After Detach", 20u);
    CHECK(f.unrelated_events > before, "unrelated listener must survive im_uia_detach");

    im_window_close(&f.win);
    im_peer_tree_destroy(f.tree);
    printf("UIA_IDLE_OK\n");
    return 0;
}

/* --- Mode 2: Full IUIAutomation client + all 19 patterns + events --- */

typedef struct ev_counts {
    IUIAutomationPropertyChangedEventHandler prop_iface;
    IUIAutomationStructureChangedEventHandler struct_iface;
    IUIAutomationFocusChangedEventHandler focus_iface;
    IUIAutomationEventHandler auto_ev_iface;
    IUIAutomationNotificationEventHandler notify_iface;
    IUIAutomationTextEditTextChangedEventHandler text_edit_iface;
    LONG refcount;
    volatile LONG prop_bounds_hits;
    volatile LONG prop_bounds_valid;
    volatile LONG prop_enabled_hits;
    volatile LONG prop_offscreen_hits;
    volatile LONG prop_value_hits;
    volatile LONG prop_password_leaked;
    volatile LONG struct_added_hits;
    volatile LONG struct_removed_hits;
    volatile LONG struct_removed_rtid_ok;
    volatile LONG prop_has_focus_hits;
    volatile LONG focus_event_hits;
    volatile LONG invoke_event_hits;
    volatile LONG text_changed_hits;
    volatile LONG text_sel_hits;
    volatile LONG text_edit_hits;
    volatile LONG text_edit_seen_mask;
    volatile LONG text_edit_payload_ok;
    volatile LONG text_edit_pw_leaked;
    volatile LONG notify_client_hits;
    volatile LONG notify_payload_ok;
} ev_counts;

static HRESULT STDMETHODCALLTYPE ev_prop_qi(IUIAutomationPropertyChangedEventHandler *s, REFIID riid, void **ppv) {
    ev_counts *c = (ev_counts *)s;
    if (IsEqualIID(riid, &IID_IUnknown) || IsEqualIID(riid, &IID_IUIAutomationPropertyChangedEventHandler)) {
        InterlockedIncrement(&c->refcount); *ppv = &c->prop_iface; return S_OK;
    }
    *ppv = NULL; return E_NOINTERFACE;
}
static ULONG STDMETHODCALLTYPE ev_prop_addref(IUIAutomationPropertyChangedEventHandler *s) {
    return (ULONG)InterlockedIncrement(&((ev_counts *)s)->refcount);
}
static ULONG STDMETHODCALLTYPE ev_prop_release(IUIAutomationPropertyChangedEventHandler *s) {
    return (ULONG)InterlockedDecrement(&((ev_counts *)s)->refcount);
}
static HRESULT STDMETHODCALLTYPE ev_prop_handle(IUIAutomationPropertyChangedEventHandler *s, IUIAutomationElement *sender, PROPERTYID pid, VARIANT newVal) {
    (void)sender;
    ev_counts *c = (ev_counts *)s;
    if (pid == UIA_BoundingRectanglePropertyId) {
        InterlockedIncrement(&c->prop_bounds_hits);
        if (newVal.vt == (VT_R8 | VT_ARRAY) && newVal.parray) {
            LONG lb = 0, ub = -1;
            if (SUCCEEDED(SafeArrayGetLBound(newVal.parray, 1, &lb)) &&
                SUCCEEDED(SafeArrayGetUBound(newVal.parray, 1, &ub)) && (ub - lb + 1) == 4) {
                double w = 0.0, h = 0.0;
                LONG i2 = lb + 2, i3 = lb + 3;
                SafeArrayGetElement(newVal.parray, &i2, &w);
                SafeArrayGetElement(newVal.parray, &i3, &h);
                if (w > 100.0 && h > 30.0) InterlockedIncrement(&c->prop_bounds_valid);
            }
        }
    }
    if (pid == UIA_IsEnabledPropertyId) InterlockedIncrement(&c->prop_enabled_hits);
    if (pid == UIA_IsOffscreenPropertyId) InterlockedIncrement(&c->prop_offscreen_hits);
    if (pid == UIA_HasKeyboardFocusPropertyId) InterlockedIncrement(&c->prop_has_focus_hits);
    if (pid == UIA_ValueValuePropertyId) {
        InterlockedIncrement(&c->prop_value_hits);
        if (newVal.vt == VT_BSTR && newVal.bstrVal && wcsstr(newVal.bstrVal, L"Secret") != NULL) {
            InterlockedIncrement(&c->prop_password_leaked);
        }
    }
    return S_OK;
}
static IUIAutomationPropertyChangedEventHandlerVtbl g_ev_prop_vtbl = {
    ev_prop_qi, ev_prop_addref, ev_prop_release, ev_prop_handle
};

static ev_counts *struct_to_c(IUIAutomationStructureChangedEventHandler *s) {
    return (ev_counts *)((char *)s - offsetof(ev_counts, struct_iface));
}
static HRESULT STDMETHODCALLTYPE ev_struct_qi(IUIAutomationStructureChangedEventHandler *s, REFIID riid, void **ppv) {
    ev_counts *c = struct_to_c(s);
    if (IsEqualIID(riid, &IID_IUnknown) || IsEqualIID(riid, &IID_IUIAutomationStructureChangedEventHandler)) {
        InterlockedIncrement(&c->refcount); *ppv = &c->struct_iface; return S_OK;
    }
    *ppv = NULL; return E_NOINTERFACE;
}
static ULONG STDMETHODCALLTYPE ev_struct_addref(IUIAutomationStructureChangedEventHandler *s) {
    return (ULONG)InterlockedIncrement(&struct_to_c(s)->refcount);
}
static ULONG STDMETHODCALLTYPE ev_struct_release(IUIAutomationStructureChangedEventHandler *s) {
    return (ULONG)InterlockedDecrement(&struct_to_c(s)->refcount);
}
static HRESULT STDMETHODCALLTYPE ev_struct_handle(IUIAutomationStructureChangedEventHandler *s, IUIAutomationElement *sender, enum StructureChangeType ct, SAFEARRAY *rtid) {
    (void)sender;
    ev_counts *c = struct_to_c(s);
    if (ct == StructureChangeType_ChildAdded) InterlockedIncrement(&c->struct_added_hits);
    if (ct == StructureChangeType_ChildRemoved) {
        InterlockedIncrement(&c->struct_removed_hits);
        if (rtid) {
            LONG lb = 0, ub = -1;
            if (SUCCEEDED(SafeArrayGetLBound(rtid, 1, &lb)) &&
                SUCCEEDED(SafeArrayGetUBound(rtid, 1, &ub)) && (ub - lb + 1) >= 4) {
                InterlockedIncrement(&c->struct_removed_rtid_ok);
            }
        }
    }
    return S_OK;
}
static IUIAutomationStructureChangedEventHandlerVtbl g_ev_struct_vtbl = {
    ev_struct_qi, ev_struct_addref, ev_struct_release, ev_struct_handle
};

static ev_counts *focus_to_c(IUIAutomationFocusChangedEventHandler *s) {
    return (ev_counts *)((char *)s - offsetof(ev_counts, focus_iface));
}
static HRESULT STDMETHODCALLTYPE ev_focus_qi(IUIAutomationFocusChangedEventHandler *s, REFIID riid, void **ppv) {
    ev_counts *c = focus_to_c(s);
    if (IsEqualIID(riid, &IID_IUnknown) || IsEqualIID(riid, &IID_IUIAutomationFocusChangedEventHandler)) {
        InterlockedIncrement(&c->refcount); *ppv = &c->focus_iface; return S_OK;
    }
    *ppv = NULL; return E_NOINTERFACE;
}
static ULONG STDMETHODCALLTYPE ev_focus_addref(IUIAutomationFocusChangedEventHandler *s) {
    return (ULONG)InterlockedIncrement(&focus_to_c(s)->refcount);
}
static ULONG STDMETHODCALLTYPE ev_focus_release(IUIAutomationFocusChangedEventHandler *s) {
    return (ULONG)InterlockedDecrement(&focus_to_c(s)->refcount);
}
static HRESULT STDMETHODCALLTYPE ev_focus_handle(IUIAutomationFocusChangedEventHandler *s, IUIAutomationElement *sender) {
    (void)sender;
    InterlockedIncrement(&focus_to_c(s)->focus_event_hits);
    return S_OK;
}
static IUIAutomationFocusChangedEventHandlerVtbl g_ev_focus_vtbl = {
    ev_focus_qi, ev_focus_addref, ev_focus_release, ev_focus_handle
};

static ev_counts *aev_to_c(IUIAutomationEventHandler *s) {
    return (ev_counts *)((char *)s - offsetof(ev_counts, auto_ev_iface));
}
static HRESULT STDMETHODCALLTYPE ev_auto_qi(IUIAutomationEventHandler *s, REFIID riid, void **ppv) {
    ev_counts *c = aev_to_c(s);
    if (IsEqualIID(riid, &IID_IUnknown) || IsEqualIID(riid, &IID_IUIAutomationEventHandler)) {
        InterlockedIncrement(&c->refcount); *ppv = &c->auto_ev_iface; return S_OK;
    }
    *ppv = NULL; return E_NOINTERFACE;
}
static ULONG STDMETHODCALLTYPE ev_auto_addref(IUIAutomationEventHandler *s) {
    return (ULONG)InterlockedIncrement(&aev_to_c(s)->refcount);
}
static ULONG STDMETHODCALLTYPE ev_auto_release(IUIAutomationEventHandler *s) {
    return (ULONG)InterlockedDecrement(&aev_to_c(s)->refcount);
}
static HRESULT STDMETHODCALLTYPE ev_auto_handle(IUIAutomationEventHandler *s, IUIAutomationElement *sender, EVENTID eid) {
    (void)sender;
    ev_counts *c = aev_to_c(s);
    if (eid == UIA_Invoke_InvokedEventId) InterlockedIncrement(&c->invoke_event_hits);
    if (eid == UIA_Text_TextChangedEventId) InterlockedIncrement(&c->text_changed_hits);
    if (eid == UIA_Text_TextSelectionChangedEventId) InterlockedIncrement(&c->text_sel_hits);
    return S_OK;
}
static IUIAutomationEventHandlerVtbl g_ev_auto_vtbl = {
    ev_auto_qi, ev_auto_addref, ev_auto_release, ev_auto_handle
};

static ev_counts *not_to_c(IUIAutomationNotificationEventHandler *s) {
    return (ev_counts *)((char *)s - offsetof(ev_counts, notify_iface));
}
static HRESULT STDMETHODCALLTYPE ev_not_qi(IUIAutomationNotificationEventHandler *s, REFIID riid, void **ppv) {
    ev_counts *c = not_to_c(s);
    if (IsEqualIID(riid, &IID_IUnknown) || IsEqualIID(riid, &IID_IUIAutomationNotificationEventHandler)) {
        InterlockedIncrement(&c->refcount); *ppv = &c->notify_iface; return S_OK;
    }
    *ppv = NULL; return E_NOINTERFACE;
}
static ULONG STDMETHODCALLTYPE ev_not_addref(IUIAutomationNotificationEventHandler *s) {
    return (ULONG)InterlockedIncrement(&not_to_c(s)->refcount);
}
static ULONG STDMETHODCALLTYPE ev_not_release(IUIAutomationNotificationEventHandler *s) {
    return (ULONG)InterlockedDecrement(&not_to_c(s)->refcount);
}
static HRESULT STDMETHODCALLTYPE ev_not_handle(IUIAutomationNotificationEventHandler *s, IUIAutomationElement *sender,
                                               enum NotificationKind nk, enum NotificationProcessing np,
                                               BSTR display, BSTR activity) {
    (void)sender;
    ev_counts *c = not_to_c(s);
    InterlockedIncrement(&c->notify_client_hits);
    if (nk == NotificationKind_ActionCompleted &&
        np == NotificationProcessing_CurrentThenMostRecent &&
        display && wcscmp(display, L"Saved") == 0 && activity && wcscmp(activity, L"save-1") == 0) {
        InterlockedIncrement(&c->notify_payload_ok);
    }
    return S_OK;
}
static IUIAutomationNotificationEventHandlerVtbl g_ev_notify_vtbl = {
    ev_not_qi, ev_not_addref, ev_not_release, ev_not_handle
};

/* Heap-allocated refcounted notification handler so late UIA deliveries/releases never touch a popped stack frame. */
typedef struct announce_notify_handler {
    IUIAutomationNotificationEventHandler iface;
    volatile LONG refcount;
    const wchar_t *want_display;
    volatile LONG total_hits;
    volatile LONG matched_ok;
} announce_notify_handler;

static HRESULT STDMETHODCALLTYPE ann_not_qi(IUIAutomationNotificationEventHandler *s, REFIID riid, void **ppv) {
    announce_notify_handler *h = (announce_notify_handler *)s;
    if (!ppv) return E_POINTER;
    if (IsEqualIID(riid, &IID_IUnknown) || IsEqualIID(riid, &IID_IUIAutomationNotificationEventHandler)) {
        InterlockedIncrement(&h->refcount);
        *ppv = &h->iface;
        return S_OK;
    }
    *ppv = NULL;
    return E_NOINTERFACE;
}
static ULONG STDMETHODCALLTYPE ann_not_addref(IUIAutomationNotificationEventHandler *s) {
    announce_notify_handler *h = (announce_notify_handler *)s;
    return (ULONG)InterlockedIncrement(&h->refcount);
}
static ULONG STDMETHODCALLTYPE ann_not_release(IUIAutomationNotificationEventHandler *s) {
    announce_notify_handler *h = (announce_notify_handler *)s;
    LONG n = InterlockedDecrement(&h->refcount);
    if (n == 0) free(h);
    return (ULONG)n;
}
static HRESULT STDMETHODCALLTYPE ann_not_handle(IUIAutomationNotificationEventHandler *s, IUIAutomationElement *sender,
                                                enum NotificationKind nk, enum NotificationProcessing np,
                                                BSTR display, BSTR activity) {
    (void)sender;
    announce_notify_handler *h = (announce_notify_handler *)s;
    InterlockedIncrement(&h->total_hits);
    if (nk == NotificationKind_ActionCompleted &&
        np == NotificationProcessing_ImportantMostRecent &&
        display && h->want_display && wcscmp(display, h->want_display) == 0 &&
        activity && wcscmp(activity, L"status") == 0) {
        InterlockedIncrement(&h->matched_ok);
    }
    return S_OK;
}
static IUIAutomationNotificationEventHandlerVtbl g_ann_notify_vtbl = {
    ann_not_qi, ann_not_addref, ann_not_release, ann_not_handle
};
static announce_notify_handler *announce_handler_create(const wchar_t *want_display) {
    announce_notify_handler *h = (announce_notify_handler *)calloc(1, sizeof(*h));
    if (!h) return NULL;
    h->iface.lpVtbl = &g_ann_notify_vtbl;
    h->refcount = 1;
    h->want_display = want_display;
    return h;
}

static ev_counts *te_to_c(IUIAutomationTextEditTextChangedEventHandler *s) {
    return (ev_counts *)((char *)s - offsetof(ev_counts, text_edit_iface));
}
static HRESULT STDMETHODCALLTYPE ev_te_qi(IUIAutomationTextEditTextChangedEventHandler *s, REFIID riid, void **ppv) {
    ev_counts *c = te_to_c(s);
    if (IsEqualIID(riid, &IID_IUnknown) || IsEqualIID(riid, &IID_IUIAutomationTextEditTextChangedEventHandler)) {
        InterlockedIncrement(&c->refcount); *ppv = &c->text_edit_iface; return S_OK;
    }
    *ppv = NULL; return E_NOINTERFACE;
}
static ULONG STDMETHODCALLTYPE ev_te_addref(IUIAutomationTextEditTextChangedEventHandler *s) {
    return (ULONG)InterlockedIncrement(&te_to_c(s)->refcount);
}
static ULONG STDMETHODCALLTYPE ev_te_release(IUIAutomationTextEditTextChangedEventHandler *s) {
    return (ULONG)InterlockedDecrement(&te_to_c(s)->refcount);
}
static HRESULT STDMETHODCALLTYPE ev_te_handle(IUIAutomationTextEditTextChangedEventHandler *s,
                                              IUIAutomationElement *sender,
                                              enum TextEditChangeType ct, SAFEARRAY *strs) {
    (void)sender;
    ev_counts *c = te_to_c(s);
    InterlockedIncrement(&c->text_edit_hits);
    if (strs) {
        LONG lb = 0, ub = -1;
        if (SUCCEEDED(SafeArrayGetLBound(strs, 1, &lb)) && SUCCEEDED(SafeArrayGetUBound(strs, 1, &ub)) && ub >= lb) {
            BSTR b = NULL;
            if (SUCCEEDED(SafeArrayGetElement(strs, &lb, &b)) && b) {
                if (wcsstr(b, L"Secret") != NULL) InterlockedIncrement(&c->text_edit_pw_leaked);
                if (ct == TextEditChangeType_AutoCorrect && wcscmp(b, L"ok") == 0) {
                    InterlockedOr(&c->text_edit_seen_mask, 1);
                    InterlockedIncrement(&c->text_edit_payload_ok);
                } else if (ct == TextEditChangeType_Composition && (wcscmp(b, L"ka") == 0 || wcscmp(b, L"ime") == 0)) {
                    InterlockedOr(&c->text_edit_seen_mask, 2);
                    InterlockedIncrement(&c->text_edit_payload_ok);
                } else if (ct == TextEditChangeType_CompositionFinalized && (wcscmp(b, L"fin") == 0 || wcscmp(b, L"IME!") == 0)) {
                    InterlockedOr(&c->text_edit_seen_mask, 4);
                    InterlockedIncrement(&c->text_edit_payload_ok);
                } else if (ct == TextEditChangeType_AutoComplete && wcscmp(b, L"cmp") == 0) {
                    InterlockedOr(&c->text_edit_seen_mask, 8);
                    InterlockedIncrement(&c->text_edit_payload_ok);
                }
                SysFreeString(b);
            }
        }
    }
    return S_OK;
}
static IUIAutomationTextEditTextChangedEventHandlerVtbl g_ev_text_edit_vtbl = {
    ev_te_qi, ev_te_addref, ev_te_release, ev_te_handle
};

static IUIAutomationElement *find_string(IUIAutomation *uia, IUIAutomationElement *root, PROPERTYID prop, const wchar_t *aid) {
    VARIANT v; VariantInit(&v);
    v.vt = VT_BSTR;
    v.bstrVal = SysAllocString(aid);
    IUIAutomationCondition *cond = NULL;
    IUIAutomation_CreatePropertyCondition(uia, prop, v, &cond);
    VariantClear(&v);
    if (!cond) return NULL;
    IUIAutomationElement *el = NULL;
    IUIAutomationElement_FindFirst(root, TreeScope_Descendants, cond, &el);
    IUIAutomationCondition_Release(cond);
    return el;
}

static IUIAutomationElement *find_by_aid(IUIAutomation *uia, IUIAutomationElement *root, const wchar_t *aid) {
    return find_string(uia, root, UIA_AutomationIdPropertyId, aid);
}

/* What a client finds of an entry: its name, whether it is expanded and whether it is chosen. False when it is not there. */
static bool read_place(IUIAutomation *uia, IUIAutomationElement *root, const wchar_t *aid, const wchar_t *name, int expanded, int chosen) {
    IUIAutomationElement *el = find_by_aid(uia, root, aid);
    if (!el) return false;
    BSTR said = NULL;
    bool ok = SUCCEEDED(IUIAutomationElement_get_CurrentName(el, &said)) && said && !wcscmp(said, name);
    if (said) SysFreeString(said);
    IUIAutomationExpandCollapsePattern *open = NULL;
    enum ExpandCollapseState state = ExpandCollapseState_LeafNode;
    (void)IUIAutomationElement_GetCurrentPatternAs(el, UIA_ExpandCollapsePatternId, &IID_IUIAutomationExpandCollapsePattern, (void **)&open);
    if (open) {
        ok = SUCCEEDED(IUIAutomationExpandCollapsePattern_get_CurrentExpandCollapseState(open, &state)) && ok;
        IUIAutomationExpandCollapsePattern_Release(open);
    }
    if (expanded >= 0) ok = ok && open && state == (expanded ? ExpandCollapseState_Expanded : ExpandCollapseState_Collapsed);
    IUIAutomationSelectionItemPattern *pick = NULL;
    BOOL is = FALSE;
    (void)IUIAutomationElement_GetCurrentPatternAs(el, UIA_SelectionItemPatternId, &IID_IUIAutomationSelectionItemPattern, (void **)&pick);
    ok = ok && pick && SUCCEEDED(IUIAutomationSelectionItemPattern_get_CurrentIsSelected(pick, &is)) && !is == !chosen;
    if (pick) IUIAutomationSelectionItemPattern_Release(pick);
    IUIAutomationElement_Release(el);
    return ok;
}

/* A client expands, chooses and reads the entries of a real NavigationView. 0, or the step that failed. */
static int use_navigation(IUIAutomation *uia, IUIAutomationElement *root) {
    IUIAutomationExpandCollapsePattern *open = NULL;
    IUIAutomationSelectionItemPattern *pick = NULL;
    IUIAutomationElement *el;
    HRESULT hr;
    if (!read_place(uia, root, L"nav_start", L"Start", -1, 1) || !read_place(uia, root, L"nav_letters", L"Letters", 0, 0)) return 1;
    el = find_by_aid(uia, root, L"nav_unread");
    if (el) { IUIAutomationElement_Release(el); return 2; } /* hidden still */
    el = find_by_aid(uia, root, L"nav_letters");
    (void)IUIAutomationElement_GetCurrentPatternAs(el, UIA_ExpandCollapsePatternId, &IID_IUIAutomationExpandCollapsePattern, (void **)&open);
    IUIAutomationElement_Release(el);
    if (!open) return 3;
    hr = IUIAutomationExpandCollapsePattern_Expand(open);
    if (FAILED(hr) || !read_place(uia, root, L"nav_letters", L"Letters", 1, 0) || !read_place(uia, root, L"nav_unread", L"Unread", -1, 0)) {
        IUIAutomationExpandCollapsePattern_Release(open);
        return 4;
    }
    el = find_by_aid(uia, root, L"nav_unread");
    (void)IUIAutomationElement_GetCurrentPatternAs(el, UIA_SelectionItemPatternId, &IID_IUIAutomationSelectionItemPattern, (void **)&pick);
    IUIAutomationElement_Release(el);
    hr = pick ? IUIAutomationSelectionItemPattern_Select(pick) : E_FAIL;
    if (pick) IUIAutomationSelectionItemPattern_Release(pick);
    const bool chosen = SUCCEEDED(hr) && read_place(uia, root, L"nav_unread", L"Unread", -1, 1) && read_place(uia, root, L"nav_start", L"Start", -1, 0);
    hr = IUIAutomationExpandCollapsePattern_Collapse(open);
    IUIAutomationExpandCollapsePattern_Release(open);
    if (!chosen) return 5;
    if (FAILED(hr) || !read_place(uia, root, L"nav_letters", L"Letters", 0, 0)) return 6;
    el = find_by_aid(uia, root, L"nav_unread");
    if (el) { IUIAutomationElement_Release(el); return 7; }
    el = find_by_aid(uia, root, L"nav_parcels");
    BOOL works = TRUE;
    if (!el || FAILED(IUIAutomationElement_get_CurrentIsEnabled(el, &works)) || works) { if (el) IUIAutomationElement_Release(el); return 8; }
    IUIAutomationElement_Release(el);
    return 0;
}

typedef struct client_thread_ctx {
    uia_fixture *f;
    HWND hwnd;
    DWORD ui_tid;
    int rc;
} client_thread_ctx;

#define WM_UIA_TEST_MUTATE    (WM_APP + 40)
#define WM_UIA_TEST_ANNOUNCE  (WM_APP + 45)
#define WM_UIA_TEST_STALL     (WM_APP + 41)
#define WM_UIA_TEST_SETDPI      (WM_APP + 42)
#define WM_UIA_TEST_PW_TOGGLE   (WM_APP + 43)
#define WM_UIA_TEST_COMP_TOGGLE (WM_APP + 44)
#define WM_UIA_TEST_HIT_SETUP   (WM_APP + 46)

static void destroy_tb_in_cb(im_text_box *tb, IM_CONTEXT void *ctx) {
    bool *called = (bool *)ctx;
    if (called) *called = true;
    im_text_box_destroy(tb);
}

typedef struct peer_destroy_tb_ctx {
    im_peer_id peer;
    im_text_box *tb;
    im_peer_event_kind target_kind;
    bool fired;
} peer_destroy_tb_ctx;

static void destroy_tb_on_peer_ev(im_peer_tree *tree, const im_peer_event *ev, void *raw) {
    peer_destroy_tb_ctx *c = (peer_destroy_tb_ctx *)raw;
    if (!c || !ev || c->fired || ev->peer != c->peer || ev->kind != c->target_kind) return;
    c->fired = true;
    im_peer_remove(tree, c->peer);
    im_text_box_destroy(c->tb);
}

static DWORD WINAPI client_full_thread(LPVOID raw) {
    client_thread_ctx *ctx = (client_thread_ctx *)raw;
    uia_fixture *f = ctx->f;
    ctx->rc = 1;

    HRESULT hr = CoInitializeEx(NULL, COINIT_MULTITHREADED);
    if (FAILED(hr)) { fprintf(stderr, "CoInitializeEx failed 0x%08lx\n", (unsigned long)hr); return 1; }

    IUIAutomation *uia = NULL;
    hr = CoCreateInstance(&CLSID_CUIAutomation8, NULL, CLSCTX_INPROC_SERVER, &IID_IUIAutomation, (void **)&uia);
    if (FAILED(hr) || !uia) { fprintf(stderr, "CoCreateInstance CUIAutomation8 failed 0x%08lx\n", (unsigned long)hr); CoUninitialize(); return 1; }

    /* 1. Access root while NO event listeners are registered (UiaClientsAreListening() == FALSE). */
    IUIAutomationElement *root = NULL;
    hr = IUIAutomation_ElementFromHandle(uia, ctx->hwnd, &root);
    if (FAILED(hr) || !root) { fprintf(stderr, "ElementFromHandle failed 0x%08lx\n", (unsigned long)hr); goto done; }

    BSTR root_name = NULL;
    IUIAutomationElement_get_CurrentName(root, &root_name);
    if (!root_name || wcscmp(root_name, L"UIA Test Fixture") != 0) {
        fprintf(stderr, "root name mismatch\n");
        if (root_name) SysFreeString(root_name);
        goto done;
    }
    SysFreeString(root_name);

    /* Verify unsolicited / mismatched IM_MSG_UIA_CALL is rejected cleanly without crashing! */
    LRESULT bad_call = SendMessageW(ctx->hwnd, IM_MSG_UIA_CALL, (WPARAM)999999u, (LPARAM)0xDEADBEEFull);
    if (bad_call != 0) { fprintf(stderr, "unsolicited IM_MSG_UIA_CALL was not rejected\n"); goto done; }

    /* 2. Check Window + Transform patterns on root, including WaitForInputIdle timeout -> ready. */
    IUIAutomationWindowPattern *winp = NULL;
    if (FAILED(IUIAutomationElement_GetCurrentPatternAs(root, UIA_WindowPatternId, &IID_IUIAutomationWindowPattern, (void **)&winp)) || !winp) {
        fprintf(stderr, "WindowPattern missing on root\n"); goto done;
    }
    BOOL idle = TRUE;
    /* Set win_idle_ready = 1 BEFORE stalling so an immediate-FALSE bug cannot pass,
       wait for stall_started_event so the UI thread is confirmed inside Sleep(140),
       and assert BOTH lower (>= 25 ms) and upper (< 110 ms) bounds on WaitForInputIdle(40). */
    InterlockedExchange(&f->win_idle_ready, 1);
    ResetEvent(f->stall_started_event);
    PostMessageW(ctx->hwnd, WM_UIA_TEST_STALL, 140, 0);
    if (WaitForSingleObject(f->stall_started_event, 2000) != WAIT_OBJECT_0) {
        fprintf(stderr, "UI stall never started\n"); goto done;
    }
    ULONGLONG idle_t0 = GetTickCount64();
    hr = IUIAutomationWindowPattern_WaitForInputIdle(winp, 40, &idle);
    ULONGLONG idle_dt = GetTickCount64() - idle_t0;
    if (FAILED(hr) || idle != FALSE || idle_dt < 25u || idle_dt >= 110u) {
        fprintf(stderr, "WaitForInputIdle bounded timeout failed: hr=0x%08lx idle=%d dt=%llu ms\n",
                (unsigned long)hr, (int)idle, (unsigned long long)idle_dt);
        goto done;
    }
    Sleep(140); /* let stall finish */
    hr = IUIAutomationWindowPattern_WaitForInputIdle(winp, 100, &idle);
    if (FAILED(hr) || idle != TRUE) { fprintf(stderr, "WaitForInputIdle expected TRUE after stall\n"); goto done; }
    enum WindowInteractionState wis = WindowInteractionState_Running;
    IUIAutomationWindowPattern_get_CurrentWindowInteractionState(winp, &wis);
    if (wis != WindowInteractionState_ReadyForUserInteraction) { fprintf(stderr, "WindowInteractionState mismatch\n"); goto done; }
    IUIAutomationWindowPattern_SetWindowVisualState(winp, WindowVisualState_Maximized);
    if (f->win_vis != IM_WINDOW_VISUAL_MAXIMIZED) { fprintf(stderr, "SetWindowVisualState failed\n"); goto done; }
    IUIAutomationWindowPattern_Close(winp);
    if (!f->win_closed_by_pattern) { fprintf(stderr, "WindowPattern.Close failed\n"); goto done; }
    IUIAutomationWindowPattern_Release(winp);

    IUIAutomationTransformPattern *xfp = NULL;
    if (FAILED(IUIAutomationElement_GetCurrentPatternAs(root, UIA_TransformPatternId, &IID_IUIAutomationTransformPattern, (void **)&xfp)) || !xfp) {
        fprintf(stderr, "TransformPattern missing\n"); goto done;
    }
    IUIAutomationTransformPattern_Move(xfp, -10.0, 20.0);
    IUIAutomationTransformPattern_Resize(xfp, 500.0, 400.0);
    IUIAutomationTransformPattern_Rotate(xfp, 45.0);
    if (f->win_x != -10 * IM_ONE || f->win_y != 20 * IM_ONE || f->win_w != 500 * IM_ONE || f->win_rot != 45 * IM_ONE) {
        fprintf(stderr, "TransformPattern values mismatch\n"); goto done;
    }
    /* NaN rejection */
    hr = IUIAutomationTransformPattern_Move(xfp, NAN, 0.0);
    if (SUCCEEDED(hr)) { fprintf(stderr, "TransformPattern.Move accepted NaN\n"); goto done; }
    IUIAutomationTransformPattern_Release(xfp);

    /* 3. Invoke pattern (async non-blocking on modal dialog + disabled refusal). */
    IUIAutomationElement *el_btn = find_by_aid(uia, root, L"btn_invoke");
    IUIAutomationElement *el_dis = find_by_aid(uia, root, L"btn_disabled");
    if (!el_btn || !el_dis) {
        IUIAutomationTreeWalker *rw = NULL;
        IUIAutomation_get_RawViewWalker(uia, &rw);
        IUIAutomationElement *ch = NULL;
        HRESULT hr_fc = rw ? IUIAutomationTreeWalker_GetFirstChildElement(rw, root, &ch) : E_FAIL;
        fprintf(stderr, "Invoke buttons not found (root=%llu btn=%llu el_btn=%p el_dis=%p hr_fc=0x%08lx first_child=%p)\n",
                (unsigned long long)f->root, (unsigned long long)f->btn_invoke,
                (void *)el_btn, (void *)el_dis, (unsigned long)hr_fc, (void *)ch);
        int ci = 0;
        while (ch && ci < 20) {
            BSTR cn = NULL, caid = NULL;
            CONTROLTYPEID ct = 0;
            IUIAutomationElement_get_CurrentName(ch, &cn);
            IUIAutomationElement_get_CurrentAutomationId(ch, &caid);
            IUIAutomationElement_get_CurrentControlType(ch, &ct);
            fprintf(stderr, "  child[%d] ct=%d name=%ls aid=%ls\n", ci++, (int)ct, cn ? cn : L"(null)", caid ? caid : L"(null)");
            if (cn) SysFreeString(cn);
            if (caid) SysFreeString(caid);
            IUIAutomationElement *nx = NULL;
            IUIAutomationTreeWalker_GetNextSiblingElement(rw, ch, &nx);
            IUIAutomationElement_Release(ch);
            ch = nx;
        }
        if (ch) IUIAutomationElement_Release(ch);
        if (rw) IUIAutomationTreeWalker_Release(rw);
        goto done;
    }

    IUIAutomationInvokePattern *inv = NULL;
    if (FAILED(IUIAutomationElement_GetCurrentPatternAs(el_btn, UIA_InvokePatternId, &IID_IUIAutomationInvokePattern, (void **)&inv)) || !inv) {
        fprintf(stderr, "InvokePattern missing\n"); goto done;
    }
    ULONGLONG t0 = GetTickCount64();
    hr = IUIAutomationInvokePattern_Invoke(inv);
    ULONGLONG dt = GetTickCount64() - t0;
    LONG finished_at_return = InterlockedCompareExchange(&f->modal_finished, 0, 0);
    if (f->modal_release_event) SetEvent(f->modal_release_event);
    if (FAILED(hr)) { fprintf(stderr, "Invoke failed 0x%08lx\n", (unsigned long)hr); goto done; }
    if (finished_at_return != 0) { fprintf(stderr, "Invoke waited for modal callback (%llu ms)\n", (unsigned long long)dt); goto done; }
    for (int i = 0; i < 40 && !InterlockedCompareExchange(&f->modal_finished, 0, 0); i++) Sleep(10);
    if (!InterlockedCompareExchange(&f->modal_finished, 0, 0) || f->invoke_count != 1) {
        fprintf(stderr, "Async Invoke did not complete\n"); goto done;
    }
    IUIAutomationInvokePattern_Release(inv);

    IUIAutomationInvokePattern *inv_dis = NULL;
    IUIAutomationElement_GetCurrentPatternAs(el_dis, UIA_InvokePatternId, &IID_IUIAutomationInvokePattern, (void **)&inv_dis);
    hr = IUIAutomationInvokePattern_Invoke(inv_dis);
    if (hr != UIA_E_ELEMENTNOTENABLED || f->disabled_invoke_count != 0) {
        fprintf(stderr, "Disabled Invoke expected UIA_E_ELEMENTNOTENABLED, got 0x%08lx\n", (unsigned long)hr); goto done;
    }
    IUIAutomationInvokePattern_Release(inv_dis);

    /* SetFocus bidirectional sync + bounding rect + negative-coordinate move + boundary hit-test */
    hr = IUIAutomationElement_SetFocus(el_btn);
    if (FAILED(hr) || f->focus_cb_last != f->btn_invoke) {
        fprintf(stderr, "SetFocus sync failed hr=0x%08lx\n", (unsigned long)hr); goto done;
    }
    RECT rc_before = {0};
    if (FAILED(IUIAutomationElement_get_CurrentBoundingRectangle(el_btn, &rc_before)) ||
        (rc_before.right - rc_before.left) < 100 || (rc_before.bottom - rc_before.top) < 30) {
        fprintf(stderr, "btn_invoke bounding rect invalid\n"); goto done;
    }
    /* Move window to negative X coordinate and verify screen coordinates, DPI scaling, and ElementFromPoint identity */
    SetWindowPos(ctx->hwnd, NULL, -40, 20, 0, 0, SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE);
    RECT rc_after = {0};
    if (FAILED(IUIAutomationElement_get_CurrentBoundingRectangle(el_btn, &rc_after)) ||
        rc_after.left >= rc_before.left) {
        fprintf(stderr, "btn_invoke bounding rect did not track negative-X move\n"); goto done;
    }
    /* Verify exact DPI transition (96 -> 144 = 1.5x of 120x40 DIP -> exact 180x60 +-1 px -> restore 96) */
    SendMessageW(ctx->hwnd, WM_UIA_TEST_SETDPI, 144, 0);
    RECT rc_dpi = {0};
    if (FAILED(IUIAutomationElement_get_CurrentBoundingRectangle(el_btn, &rc_dpi)) ||
        abs((rc_dpi.right - rc_dpi.left) - 180) > 1 || abs((rc_dpi.bottom - rc_dpi.top) - 60) > 1) {
        fprintf(stderr, "btn_invoke 144 DPI rect expected 180x60, got %ldx%ld\n",
                (long)(rc_dpi.right - rc_dpi.left), (long)(rc_dpi.bottom - rc_dpi.top));
        goto done;
    }
    SendMessageW(ctx->hwnd, WM_UIA_TEST_SETDPI, 96, 0);
    SetWindowPos(ctx->hwnd, NULL, 40, 40, 0, 0, SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE);
    RECT rc_hit = {0};
    IUIAutomationElement_get_CurrentBoundingRectangle(el_btn, &rc_hit);
    /* Boundary hit-testing: inside top-left, inside bottom-right, and just outside left edge */
    POINT inside_pts[2] = {
        { rc_hit.left + 1, rc_hit.top + 1 },
        { rc_hit.right - 2, rc_hit.bottom - 2 },
    };
    for (int pi = 0; pi < 2; pi++) {
        IUIAutomationElement *hit_el = NULL;
        if (FAILED(IUIAutomation_ElementFromPoint(uia, inside_pts[pi], &hit_el)) || !hit_el) {
            fprintf(stderr, "ElementFromPoint failed on inside boundary %d\n", pi); goto done;
        }
        BSTR hit_aid = NULL;
        IUIAutomationElement_get_CurrentAutomationId(hit_el, &hit_aid);
        IUIAutomationElement_Release(hit_el);
        if (!hit_aid || wcscmp(hit_aid, L"btn_invoke") != 0) {
            fprintf(stderr, "ElementFromPoint boundary %d identity mismatch: %ls\n", pi, hit_aid ? hit_aid : L"(null)");
            if (hit_aid) SysFreeString(hit_aid);
            goto done;
        }
        SysFreeString(hit_aid);
    }
    POINT pt_out = { rc_hit.left - 3, rc_hit.top + 1 };
    IUIAutomationElement *out_el = NULL;
    if (SUCCEEDED(IUIAutomation_ElementFromPoint(uia, pt_out, &out_el)) && out_el) {
        BSTR out_aid = NULL;
        IUIAutomationElement_get_CurrentAutomationId(out_el, &out_aid);
        IUIAutomationElement_Release(out_el);
        if (out_aid && wcscmp(out_aid, L"btn_invoke") == 0) {
            fprintf(stderr, "ElementFromPoint outside left boundary hit btn_invoke\n");
            SysFreeString(out_aid);
            goto done;
        }
        if (out_aid) SysFreeString(out_aid);
    }
    /* Shape-aware hit-test callback: override outside rect, IM_PEER_NONE fallback, reject removed/offscreen, clear callback */
    {
        SendMessageW(ctx->hwnd, WM_UIA_TEST_HIT_SETUP, 0, 0);
        LONG before_calls = InterlockedCompareExchange(&ctx->f->hit_cb_calls, 0, 0);
        InterlockedExchange(&ctx->f->hit_cb_mode, 1);
        IUIAutomationElement *ov_el = NULL;
        if (FAILED(IUIAutomation_ElementFromPoint(uia, pt_out, &ov_el)) || !ov_el) {
            fprintf(stderr, "ElementFromPoint custom hit-test override failed\n"); goto done;
        }
        BSTR ov_aid = NULL;
        IUIAutomationElement_get_CurrentAutomationId(ov_el, &ov_aid);
        IUIAutomationElement_Release(ov_el);
        if (!ov_aid || wcscmp(ov_aid, L"btn_invoke") != 0) {
            fprintf(stderr, "ElementFromPoint custom override expected btn_invoke, got %ls\n", ov_aid ? ov_aid : L"(null)");
            if (ov_aid) SysFreeString(ov_aid);
            goto done;
        }
        SysFreeString(ov_aid);
        if (InterlockedCompareExchange(&ctx->f->hit_cb_calls, 0, 0) <= before_calls) {
            fprintf(stderr, "ElementFromPoint custom hit-test callback was not invoked\n"); goto done;
        }
        if (InterlockedCompareExchange(&ctx->f->hit_cb_wrong_thread, 0, 0) != 0) {
            fprintf(stderr, "ElementFromPoint hit-test callback ran off UI thread\n"); goto done;
        }
        {
            POINT cl_org = { 0, 0 };
            ClientToScreen(ctx->hwnd, &cl_org);
            int32_t exp_x = (int32_t)(pt_out.x - cl_org.x) * IM_ONE;
            int32_t exp_y = (int32_t)(pt_out.y - cl_org.y) * IM_ONE;
            int32_t got_x = (int32_t)InterlockedCompareExchange(&ctx->f->hit_last_x_dip, 0, 0);
            int32_t got_y = (int32_t)InterlockedCompareExchange(&ctx->f->hit_last_y_dip, 0, 0);
            if (abs(got_x - exp_x) > IM_ONE || abs(got_y - exp_y) > IM_ONE) {
                fprintf(stderr, "ElementFromPoint hit-test DIP mismatch: got (%d,%d) exp (%d,%d)\n",
                        got_x, got_y, exp_x, exp_y);
                goto done;
            }
        }
        /* Verify DIP scaling at 144 DPI (1.5x): (150, 60) px from client origin maps to (100, 40) DIP. */
        SendMessageW(ctx->hwnd, WM_UIA_TEST_SETDPI, 144, 0);
        {
            POINT cl_org = { 0, 0 };
            ClientToScreen(ctx->hwnd, &cl_org);
            POINT pt_144 = { cl_org.x + 150, cl_org.y + 60 };
            IUIAutomationElement *dpi_el = NULL;
            InterlockedExchange(&ctx->f->hit_cb_mode, 2);
            if (FAILED(IUIAutomation_ElementFromPoint(uia, pt_144, &dpi_el)) || !dpi_el) {
                SendMessageW(ctx->hwnd, WM_UIA_TEST_SETDPI, 96, 0);
                fprintf(stderr, "ElementFromPoint 144 DPI hit-test failed\n");
                goto done;
            }
            IUIAutomationElement_Release(dpi_el);
            SendMessageW(ctx->hwnd, WM_UIA_TEST_SETDPI, 96, 0);
            int32_t exp_x = 100 * IM_ONE;
            int32_t exp_y = 40 * IM_ONE;
            int32_t got_x = (int32_t)InterlockedCompareExchange(&ctx->f->hit_last_x_dip, 0, 0);
            int32_t got_y = (int32_t)InterlockedCompareExchange(&ctx->f->hit_last_y_dip, 0, 0);
            if (abs(got_x - exp_x) > IM_ONE || abs(got_y - exp_y) > IM_ONE) {
                fprintf(stderr, "ElementFromPoint 144 DPI DIP mismatch: got (%d,%d) exp (%d,%d)\n",
                        got_x, got_y, exp_x, exp_y);
                goto done;
            }
        }
        /* mode=2 returns IM_PEER_NONE inside btn_invoke -> falls back to rectangular hit test */
        InterlockedExchange(&ctx->f->hit_cb_mode, 2);
        IUIAutomationElement *fb_el = NULL;
        if (FAILED(IUIAutomation_ElementFromPoint(uia, inside_pts[0], &fb_el)) || !fb_el) {
            fprintf(stderr, "ElementFromPoint fallback failed\n"); goto done;
        }
        BSTR fb_aid = NULL;
        IUIAutomationElement_get_CurrentAutomationId(fb_el, &fb_aid);
        IUIAutomationElement_Release(fb_el);
        if (!fb_aid || wcscmp(fb_aid, L"btn_invoke") != 0) {
            fprintf(stderr, "ElementFromPoint fallback expected btn_invoke, got %ls\n", fb_aid ? fb_aid : L"(null)");
            if (fb_aid) SysFreeString(fb_aid);
            goto done;
        }
        SysFreeString(fb_aid);
        /* mode=3 returns removed peer ID, mode=4 returns offscreen peer ID -> must fall back to btn_invoke */
        for (LONG bad_mode = 3; bad_mode <= 4; bad_mode++) {
            InterlockedExchange(&ctx->f->hit_cb_mode, bad_mode);
            IUIAutomationElement *bad_el = NULL;
            if (FAILED(IUIAutomation_ElementFromPoint(uia, inside_pts[0], &bad_el)) || !bad_el) {
                fprintf(stderr, "ElementFromPoint failed to fall back in mode %ld\n", (long)bad_mode);
                goto done;
            }
            BSTR bad_aid = NULL;
            HRESULT hr_aid = IUIAutomationElement_get_CurrentAutomationId(bad_el, &bad_aid);
            IUIAutomationElement_Release(bad_el);
            if (FAILED(hr_aid) || !bad_aid || wcscmp(bad_aid, L"btn_invoke") != 0) {
                fprintf(stderr, "ElementFromPoint mode %ld expected btn_invoke fallback, got %ls\n",
                        (long)bad_mode, bad_aid ? bad_aid : L"(null)");
                if (bad_aid) SysFreeString(bad_aid);
                goto done;
            }
            SysFreeString(bad_aid);
        }
        /* Clear callback -> pt_out reverts to rectangular hit testing and must hit fixture_root */
        InterlockedExchange(&ctx->f->hit_cb_mode, 1);
        SendMessageW(ctx->hwnd, WM_UIA_TEST_HIT_SETUP, 1, 0);
        IUIAutomationElement *clr_el = NULL;
        if (FAILED(IUIAutomation_ElementFromPoint(uia, pt_out, &clr_el)) || !clr_el) {
            fprintf(stderr, "ElementFromPoint after clearing callback failed\n");
            goto done;
        }
        BSTR clr_aid = NULL;
        HRESULT hr_clr = IUIAutomationElement_get_CurrentAutomationId(clr_el, &clr_aid);
        IUIAutomationElement_Release(clr_el);
        if (FAILED(hr_clr) || !clr_aid || wcscmp(clr_aid, L"fixture_root") != 0) {
            fprintf(stderr, "ElementFromPoint after clear expected fixture_root, got %ls\n", clr_aid ? clr_aid : L"(null)");
            if (clr_aid) SysFreeString(clr_aid);
            goto done;
        }
        SysFreeString(clr_aid);
        InterlockedExchange(&ctx->f->hit_cb_mode, 0);
    }
    IUIAutomationElement_Release(el_btn);
    IUIAutomationElement_Release(el_dis);

    /* 4. Toggle pattern */
    IUIAutomationElement *el_chk = find_by_aid(uia, root, L"chk_toggle");
    IUIAutomationTogglePattern *tog = NULL;
    if (!el_chk || FAILED(IUIAutomationElement_GetCurrentPatternAs(el_chk, UIA_TogglePatternId, &IID_IUIAutomationTogglePattern, (void **)&tog)) || !tog) {
        fprintf(stderr, "TogglePattern missing\n"); goto done;
    }
    enum ToggleState ts = ToggleState_Off;
    /* Reading paints nothing. What the client does is painted without a key or a pointer that would tell the program of it. */
    IUIAutomationTogglePattern_get_CurrentToggleState(tog, &ts);
    Sleep(50);
    const LONG paints = g_paints;
    f->win.state->asked = false;
    IUIAutomationTogglePattern_get_CurrentToggleState(tog, &ts);
    Sleep(50);
    if (g_paints != paints || f->win.state->asked) { fprintf(stderr, "a read of the toggle state asks for a picture\n"); goto done; }
    IUIAutomationTogglePattern_Toggle(tog);
    if (g_paints == paints && !f->win.state->asked) { fprintf(stderr, "a toggle by the client asks for no picture\n"); goto done; }
    IUIAutomationTogglePattern_get_CurrentToggleState(tog, &ts);
    if (ts != ToggleState_On) { fprintf(stderr, "Toggle failed\n"); goto done; }
    IUIAutomationTogglePattern_Release(tog);
    IUIAutomationElement_Release(el_chk);

    /* 5. Value pattern (normal, read-only refusal, password E_ACCESSDENIED + IsPassword) */
    IUIAutomationElement *el_val = find_by_aid(uia, root, L"txt_value");
    IUIAutomationElement *el_ro = find_by_aid(uia, root, L"txt_readonly");
    IUIAutomationElement *el_pw = find_by_aid(uia, root, L"txt_password");
    if (!el_val || !el_ro || !el_pw) { fprintf(stderr, "Value elements missing\n"); goto done; }
    IUIAutomationValuePattern *vp = NULL;
    IUIAutomationElement_GetCurrentPatternAs(el_val, UIA_ValuePatternId, &IID_IUIAutomationValuePattern, (void **)&vp);
    BSTR bset = SysAllocString(L"world");
    IUIAutomationValuePattern_SetValue(vp, bset);
    SysFreeString(bset);
    BSTR bgot = NULL;
    IUIAutomationValuePattern_get_CurrentValue(vp, &bgot);
    if (!bgot || wcscmp(bgot, L"world") != 0) { fprintf(stderr, "Value roundtrip failed\n"); goto done; }
    SysFreeString(bgot);
    IUIAutomationValuePattern_Release(vp);

    IUIAutomationElement_GetCurrentPatternAs(el_ro, UIA_ValuePatternId, &IID_IUIAutomationValuePattern, (void **)&vp);
    bset = SysAllocString(L"nope");
    hr = IUIAutomationValuePattern_SetValue(vp, bset);
    SysFreeString(bset);
    if (SUCCEEDED(hr)) { fprintf(stderr, "ReadOnly Value accepted SetValue\n"); goto done; }
    IUIAutomationValuePattern_Release(vp);

    BOOL is_pw = FALSE;
    IUIAutomationElement_get_CurrentIsPassword(el_pw, &is_pw);
    if (!is_pw) { fprintf(stderr, "IsPassword not TRUE\n"); goto done; }
    IUIAutomationElement_GetCurrentPatternAs(el_pw, UIA_ValuePatternId, &IID_IUIAutomationValuePattern, (void **)&vp);
    bgot = NULL;
    hr = IUIAutomationValuePattern_get_CurrentValue(vp, &bgot);
    if (hr != E_ACCESSDENIED && !(SUCCEEDED(hr) && (!bgot || bgot[0] == L'\0'))) {
        fprintf(stderr, "Password get_Value leaked or unexpected hr=0x%08lx val=%ls\n",
                (unsigned long)hr, bgot ? bgot : L"(null)");
        if (bgot) SysFreeString(bgot);
        goto done;
    }
    if (bgot) SysFreeString(bgot);
    /* Also verify direct server-side IValueProvider::get_Value returns literal E_ACCESSDENIED. */
    {
        im_uia_bridge *b_pw = (im_uia_bridge *)f->win.state->uia_ctx;
        im_uia_provider *p_pw = im_uia_provider_create(b_pw, f->txt_password, false);
        IValueProvider *svp = NULL;
        BSTR sb = NULL;
        if (!p_pw || FAILED(IRawElementProviderSimple_QueryInterface(&p_pw->simple, &IID_IValueProvider, (void **)&svp))) {
            fprintf(stderr, "Direct QI IValueProvider failed\n"); goto done;
        }
        HRESULT shr = IValueProvider_get_Value(svp, &sb);
        IValueProvider_Release(svp);
        IRawElementProviderSimple_Release(&p_pw->simple);
        if (shr != E_ACCESSDENIED || sb != NULL) {
            fprintf(stderr, "Direct server IValueProvider::get_Value expected E_ACCESSDENIED, got 0x%08lx\n", (unsigned long)shr);
            if (sb) SysFreeString(sb);
            goto done;
        }
    }
    IUIAutomationValuePattern_Release(vp);
    /* Password peer MUST NOT expose Text / Text2 / TextEdit patterns. */
    {
        IUnknown *pw_pat = NULL;
        IUIAutomationElement_GetCurrentPattern(el_pw, UIA_TextPatternId, &pw_pat);
        if (pw_pat) { IUnknown_Release(pw_pat); fprintf(stderr, "Password exposed TextPattern\n"); goto done; }
        IUIAutomationElement_GetCurrentPattern(el_pw, UIA_TextPattern2Id, &pw_pat);
        if (pw_pat) { IUnknown_Release(pw_pat); fprintf(stderr, "Password exposed TextPattern2\n"); goto done; }
        IUIAutomationElement_GetCurrentPattern(el_pw, UIA_TextEditPatternId, &pw_pat);
        if (pw_pat) { IUnknown_Release(pw_pat); fprintf(stderr, "Password exposed TextEditPattern\n"); goto done; }
    }
    IUIAutomationElement_Release(el_val);
    IUIAutomationElement_Release(el_ro);
    IUIAutomationElement_Release(el_pw);

    /* 5b. Text / Text2 / TextEdit patterns (navigation, 30-run attrs, mixed, rects, point, caret, dynamic password block) */
    {
        IUIAutomationElement *el_rich = find_by_aid(uia, root, L"txt_rich");
        if (!el_rich) { fprintf(stderr, "txt_rich missing\n"); goto done; }
        IUIAutomationTextPattern2 *tp2 = NULL;
        if (FAILED(IUIAutomationElement_GetCurrentPatternAs(el_rich, UIA_TextPattern2Id,
                                                            &IID_IUIAutomationTextPattern2, (void **)&tp2)) || !tp2) {
            fprintf(stderr, "TextPattern2 missing on txt_rich\n"); goto done;
        }
        IUIAutomationTextEditPattern *tep = NULL;
        if (FAILED(IUIAutomationElement_GetCurrentPatternAs(el_rich, UIA_TextEditPatternId,
                                                            &IID_IUIAutomationTextEditPattern, (void **)&tep)) || !tep) {
            fprintf(stderr, "TextEditPattern missing on txt_rich\n"); goto done;
        }
        /* Inactive composition returns NULL cleanly */
        IUIAutomationTextRange *comp_r = NULL;
        IUIAutomationTextRange *tgt_r = NULL;
        if (FAILED(IUIAutomationTextEditPattern_GetActiveComposition(tep, &comp_r)) || comp_r != NULL ||
            FAILED(IUIAutomationTextEditPattern_GetConversionTarget(tep, &tgt_r)) || tgt_r != NULL) {
            fprintf(stderr, "Inactive composition expected NULL ranges\n"); goto done;
        }
        /* Active composition returns exact ranges [6, 10) ("beta") and [6, 8) ("be") */
        SendMessageW(ctx->hwnd, WM_UIA_TEST_COMP_TOGGLE, 1, 0);
        if (FAILED(IUIAutomationTextEditPattern_GetActiveComposition(tep, &comp_r)) || !comp_r ||
            FAILED(IUIAutomationTextEditPattern_GetConversionTarget(tep, &tgt_r)) || !tgt_r) {
            fprintf(stderr, "Active composition ranges missing\n"); goto done;
        }
        BSTR cb = NULL, tb = NULL;
        IUIAutomationTextRange_GetText(comp_r, -1, &cb);
        IUIAutomationTextRange_GetText(tgt_r, -1, &tb);
        IUIAutomationTextRange_Release(comp_r);
        IUIAutomationTextRange_Release(tgt_r);
        SendMessageW(ctx->hwnd, WM_UIA_TEST_COMP_TOGGLE, 0, 0);
        if (!cb || wcscmp(cb, L"beta") != 0 || !tb || wcscmp(tb, L"be") != 0) {
            fprintf(stderr, "Composition text mismatch: comp='%ls' target='%ls'\n",
                    cb ? cb : L"(null)", tb ? tb : L"(null)");
            if (cb) SysFreeString(cb);
            if (tb) SysFreeString(tb);
            goto done;
        }
        SysFreeString(cb);
        SysFreeString(tb);
        IUIAutomationTextEditPattern_Release(tep);

        IUIAutomationTextRange *doc_r = NULL;
        if (FAILED(IUIAutomationTextPattern2_get_DocumentRange(tp2, &doc_r)) || !doc_r) {
            fprintf(stderr, "get_DocumentRange failed\n"); goto done;
        }
        BSTR full_txt = NULL;
        if (FAILED(IUIAutomationTextRange_GetText(doc_r, -1, &full_txt)) || !full_txt ||
            wcsstr(full_txt, L"caf\u00e9") == NULL || wcsstr(full_txt, L"Third paragraph") == NULL) {
            fprintf(stderr, "DocumentRange text mismatch: %ls\n", full_txt ? full_txt : L"(null)");
            if (full_txt) SysFreeString(full_txt);
            goto done;
        }
        SysFreeString(full_txt);

        BSTR trunc_txt = NULL;
        if (FAILED(IUIAutomationTextRange_GetText(doc_r, 5, &trunc_txt)) || !trunc_txt || wcscmp(trunc_txt, L"Alpha") != 0) {
            fprintf(stderr, "GetText(5) mismatch: %ls\n", trunc_txt ? trunc_txt : L"(null)");
            if (trunc_txt) SysFreeString(trunc_txt);
            goto done;
        }
        SysFreeString(trunc_txt);

        /* Clone, Compare, CompareEndpoints, Move, MoveEndpointByUnit, MoveEndpointByRange, ExpandToEnclosingUnit */
        IUIAutomationTextRange *r1 = NULL;
        if (FAILED(IUIAutomationTextRange_Clone(doc_r, &r1)) || !r1) { fprintf(stderr, "Clone failed\n"); goto done; }
        BOOL eq = FALSE;
        if (FAILED(IUIAutomationTextRange_Compare(doc_r, r1, &eq)) || !eq) { fprintf(stderr, "Compare expected TRUE\n"); goto done; }
        int cmp_ep = 99;
        IUIAutomationTextRange_CompareEndpoints(doc_r, TextPatternRangeEndpoint_Start, r1, TextPatternRangeEndpoint_End, &cmp_ep);
        if (cmp_ep >= 0) { fprintf(stderr, "CompareEndpoints expected < 0, got %d\n", cmp_ep); goto done; }

        /* MoveEndpointByUnit on End to Start, expand by Word -> "Alpha " (UIA includes trailing space), Move(Word, 1) -> "beta " */
        int moved = 0;
        IUIAutomationTextRange_MoveEndpointByRange(r1, TextPatternRangeEndpoint_End, doc_r, TextPatternRangeEndpoint_Start);
        IUIAutomationTextRange_ExpandToEnclosingUnit(r1, TextUnit_Word);
        BSTR wtxt = NULL;
        IUIAutomationTextRange_GetText(r1, -1, &wtxt);
        if (!wtxt || wcscmp(wtxt, L"Alpha ") != 0) {
            fprintf(stderr, "Expand Word expected 'Alpha ', got '%ls'\n", wtxt ? wtxt : L"(null)");
            if (wtxt) SysFreeString(wtxt);
            goto done;
        }
        SysFreeString(wtxt);

        IUIAutomationTextRange_Move(r1, TextUnit_Word, 1, &moved);
        wtxt = NULL;
        IUIAutomationTextRange_GetText(r1, -1, &wtxt);
        if (moved != 1 || !wtxt || wcscmp(wtxt, L"beta ") != 0) {
            fprintf(stderr, "Move Word 1 expected 'beta ' (moved=%d), got '%ls'\n", moved, wtxt ? wtxt : L"(null)");
            if (wtxt) SysFreeString(wtxt);
            goto done;
        }
        SysFreeString(wtxt);

        /* Boundary preservation, INT_MIN overflow safety, and Document unit navigation */
        {
            IUIAutomationTextRange *bnd_r = NULL;
            IUIAutomationTextRange_Clone(r1, &bnd_r);
            IUIAutomationTextRange_Move(bnd_r, TextUnit_Word, 1000, &moved);
            BSTR last_w = NULL;
            IUIAutomationTextRange_GetText(bnd_r, -1, &last_w);
            if (!last_w || wcslen(last_w) == 0) {
                fprintf(stderr, "Move(Word, 1000) collapsed to empty range\n");
                if (last_w) SysFreeString(last_w);
                IUIAutomationTextRange_Release(bnd_r);
                goto done;
            }
            int stay = -1;
            IUIAutomationTextRange_Move(bnd_r, TextUnit_Word, 1, &stay);
            BSTR stay_w = NULL;
            IUIAutomationTextRange_GetText(bnd_r, -1, &stay_w);
            if (stay != 0 || !stay_w || wcscmp(stay_w, last_w) != 0) {
                fprintf(stderr, "Move past end did not preserve range (moved=%d got='%ls' want='%ls')\n",
                        stay, stay_w ? stay_w : L"(null)", last_w);
                SysFreeString(last_w);
                if (stay_w) SysFreeString(stay_w);
                IUIAutomationTextRange_Release(bnd_r);
                goto done;
            }
            SysFreeString(last_w);
            SysFreeString(stay_w);

            IUIAutomationTextRange_Move(bnd_r, TextUnit_Word, INT_MIN, &moved);
            BSTR head_w = NULL;
            IUIAutomationTextRange_GetText(bnd_r, -1, &head_w);
            if (moved >= 0 || !head_w || wcscmp(head_w, L"Alpha ") != 0) {
                fprintf(stderr, "Move(Word, INT_MIN) failed (moved=%d got='%ls')\n", moved, head_w ? head_w : L"(null)");
                if (head_w) SysFreeString(head_w);
                IUIAutomationTextRange_Release(bnd_r);
                goto done;
            }
            SysFreeString(head_w);

            IUIAutomationTextRange_ExpandToEnclosingUnit(bnd_r, TextUnit_Document);
            int dmv = -1;
            IUIAutomationTextRange_Move(bnd_r, TextUnit_Document, 1, &dmv);
            BSTR doc_t = NULL;
            IUIAutomationTextRange_GetText(bnd_r, -1, &doc_t);
            if (dmv != 0 || !doc_t || wcsstr(doc_t, L"Third paragraph") == NULL) {
                fprintf(stderr, "Document unit nav failed (dmv=%d)\n", dmv);
                if (doc_t) SysFreeString(doc_t);
                IUIAutomationTextRange_Release(bnd_r);
                goto done;
            }
            SysFreeString(doc_t);
            IUIAutomationTextRange_Release(bnd_r);
        }

        /* Visual Line unit check: [0,17) vs Paragraph [0,31) */
        IUIAutomationTextRange_MoveEndpointByRange(r1, TextPatternRangeEndpoint_Start, doc_r, TextPatternRangeEndpoint_Start);
        IUIAutomationTextRange_MoveEndpointByRange(r1, TextPatternRangeEndpoint_End, doc_r, TextPatternRangeEndpoint_Start);
        IUIAutomationTextRange_ExpandToEnclosingUnit(r1, TextUnit_Line);
        BSTR ltxt = NULL;
        IUIAutomationTextRange_GetText(r1, -1, &ltxt);
        if (!ltxt || wcscmp(ltxt, L"Alpha beta gamma ") != 0) {
            fprintf(stderr, "Expand Line expected 'Alpha beta gamma ', got '%ls'\n", ltxt ? ltxt : L"(null)");
            if (ltxt) SysFreeString(ltxt);
            goto done;
        }
        SysFreeString(ltxt);

        IUIAutomationTextRange_ExpandToEnclosingUnit(r1, TextUnit_Paragraph);
        BSTR ptxt = NULL;
        IUIAutomationTextRange_GetText(r1, -1, &ptxt);
        if (!ptxt || wcscmp(ptxt, L"Alpha beta gamma delta epsilon\n") != 0) {
            fprintf(stderr, "Expand Paragraph mismatch: '%ls'\n", ptxt ? ptxt : L"(null)");
            if (ptxt) SysFreeString(ptxt);
            goto done;
        }
        SysFreeString(ptxt);

        /* Character unit move + FindText (case-insensitive & backward) */
        IUIAutomationTextRange_MoveEndpointByRange(r1, TextPatternRangeEndpoint_Start, doc_r, TextPatternRangeEndpoint_Start);
        IUIAutomationTextRange_MoveEndpointByRange(r1, TextPatternRangeEndpoint_End, doc_r, TextPatternRangeEndpoint_Start);
        IUIAutomationTextRange_MoveEndpointByUnit(r1, TextPatternRangeEndpoint_End, TextUnit_Character, 5, &moved);
        BSTR ctxt = NULL;
        IUIAutomationTextRange_GetText(r1, -1, &ctxt);
        if (moved != 5 || !ctxt || wcscmp(ctxt, L"Alpha") != 0) {
            fprintf(stderr, "MoveEndpoint Character mismatch: %ls\n", ctxt ? ctxt : L"(null)");
            if (ctxt) SysFreeString(ctxt);
            goto done;
        }
        SysFreeString(ctxt);

        BSTR needle = SysAllocString(L"PARAGRAPH");
        IUIAutomationTextRange *found = NULL;
        IUIAutomationTextRange_FindText(doc_r, needle, FALSE, TRUE, &found);
        SysFreeString(needle);
        if (!found) { fprintf(stderr, "FindText(PARAGRAPH) failed\n"); goto done; }
        IUIAutomationTextRange_Release(found);

        needle = SysAllocString(L"caf\u00e9");
        found = NULL;
        IUIAutomationTextRange_FindText(doc_r, needle, TRUE, FALSE, &found);
        SysFreeString(needle);
        if (!found) { fprintf(stderr, "FindText(cafe backward) failed\n"); goto done; }
        IUIAutomationTextRange_Release(found);

        /* All 30 runs: walk by Format unit and verify EVERY attribute matches! */
        IUIAutomationTextRange *fmt_r = NULL;
        IUIAutomationTextRange_Clone(doc_r, &fmt_r);
        IUIAutomationTextRange_MoveEndpointByRange(fmt_r, TextPatternRangeEndpoint_End, doc_r, TextPatternRangeEndpoint_Start);
        IUIAutomationTextRange_ExpandToEnclosingUnit(fmt_r, TextUnit_Format);
        for (int ri = 0; ri < 30; ri++) {
            VARIANT av; VariantInit(&av);
            wchar_t expected_font[32];
            swprintf(expected_font, 32, L"Font%d", ri);
            if (FAILED(IUIAutomationTextRange_GetAttributeValue(fmt_r, UIA_FontNameAttributeId, &av)) ||
                av.vt != VT_BSTR || !av.bstrVal || wcscmp(av.bstrVal, expected_font) != 0) {
                fprintf(stderr, "Run %d FontName mismatch: vt=%d val=%ls (want %ls)\n",
                        ri, (int)av.vt, (av.vt == VT_BSTR && av.bstrVal) ? av.bstrVal : L"(null)", expected_font);
                VariantClear(&av);
                goto done;
            }
            VariantClear(&av);

            IUIAutomationTextRange_GetAttributeValue(fmt_r, UIA_FontSizeAttributeId, &av);
            double want_sz = 0.75 * (10 + ri % 10); /* points */
            if (av.vt != VT_R8 || fabs(av.dblVal - want_sz) > 0.01) {
                fprintf(stderr, "Run %d FontSize mismatch\n", ri); VariantClear(&av); goto done;
            }
            VariantClear(&av);

            IUIAutomationTextRange_GetAttributeValue(fmt_r, UIA_FontWeightAttributeId, &av);
            if (av.vt != VT_I4 || av.lVal != (LONG)(400 + (ri % 5) * 100)) {
                fprintf(stderr, "Run %d FontWeight mismatch\n", ri); VariantClear(&av); goto done;
            }
            VariantClear(&av);

            IUIAutomationTextRange_GetAttributeValue(fmt_r, UIA_ForegroundColorAttributeId, &av);
            LONG want_fg = (LONG)(((ri * 7u) & 0xFFu) | (((ri * 5u) & 0xFFu) << 8) | (((ri * 3u) & 0xFFu) << 16));
            if (av.vt != VT_I4 || av.lVal != want_fg) {
                fprintf(stderr, "Run %d ForegroundColor mismatch\n", ri); VariantClear(&av); goto done;
            }
            VariantClear(&av);

            IUIAutomationTextRange_GetAttributeValue(fmt_r, UIA_BackgroundColorAttributeId, &av);
            uint32_t bg_argb = 0xFFFFFFFFu - ((uint32_t)ri * 0x010203u);
            LONG want_bg = (LONG)(((bg_argb >> 16) & 0xFFu) | (bg_argb & 0xFF00u) | ((bg_argb & 0xFFu) << 16));
            if (av.vt != VT_I4 || av.lVal != want_bg) {
                fprintf(stderr, "Run %d BackgroundColor mismatch\n", ri); VariantClear(&av); goto done;
            }
            VariantClear(&av);

            IUIAutomationTextRange_GetAttributeValue(fmt_r, UIA_IsReadOnlyAttributeId, &av);
            if (av.vt != VT_BOOL || av.boolVal != VARIANT_FALSE) {
                fprintf(stderr, "Run %d IsReadOnly mismatch\n", ri); VariantClear(&av); goto done;
            }
            VariantClear(&av);

            IUIAutomationTextRange_GetAttributeValue(fmt_r, UIA_IsItalicAttributeId, &av);
            if (av.vt != VT_BOOL || ((av.boolVal != VARIANT_FALSE) != ((ri % 2) == 1))) {
                fprintf(stderr, "Run %d IsItalic mismatch\n", ri); VariantClear(&av); goto done;
            }
            VariantClear(&av);

            IUIAutomationTextRange_GetAttributeValue(fmt_r, UIA_TextFlowDirectionsAttributeId, &av);
            if (av.vt != VT_I4 || av.lVal != (ri % 4 == 1)) {
                fprintf(stderr, "Run %d TextFlowDirections mismatch\n", ri); VariantClear(&av); goto done;
            }
            VariantClear(&av);

            IUIAutomationTextRange_GetAttributeValue(fmt_r, UIA_LinkAttributeId, &av);
            if ((ri % 5) == 0) {
                IUIAutomationTextRange *link_r = NULL;
                BSTR link_txt = NULL;
                bool link_ok = (av.vt == VT_UNKNOWN && av.punkVal != NULL &&
                                SUCCEEDED(IUnknown_QueryInterface(av.punkVal, &IID_IUIAutomationTextRange, (void **)&link_r)) &&
                                link_r != NULL &&
                                SUCCEEDED(IUIAutomationTextRange_GetText(link_r, -1, &link_txt)) &&
                                link_txt != NULL && wcscmp(link_txt, L"Third") == 0);
                if (link_txt) SysFreeString(link_txt);
                if (link_r) IUIAutomationTextRange_Release(link_r);
                if (!link_ok) {
                    fprintf(stderr, "Run %d Link expected VT_UNKNOWN range 'Third', vt=%d\n", ri, (int)av.vt);
                    VariantClear(&av);
                    goto done;
                }
            } else {
                /* Windows UIA Core delivers ReservedNotSupportedValue for a NULL VT_UNKNOWN LinkAttributeId. */
                IUnknown *ns = NULL;
                bool is_ns = false;
                if (av.vt == VT_UNKNOWN && av.punkVal != NULL &&
                    SUCCEEDED(IUIAutomation_get_ReservedNotSupportedValue(uia, &ns)) && ns) {
                    is_ns = (av.punkVal == ns);
                    IUnknown_Release(ns);
                }
                if (!(av.vt == VT_UNKNOWN && (av.punkVal == NULL || is_ns))) {
                    fprintf(stderr, "Run %d Link expected null/NotSupported VT_UNKNOWN, got vt=%d is_not_supported=%d\n",
                            ri, (int)av.vt, (int)is_ns);
                    VariantClear(&av);
                    goto done;
                }
            }
            VariantClear(&av);

            IUIAutomationTextRange_GetAttributeValue(fmt_r, UIA_UnderlineStyleAttributeId, &av);
            LONG want_ul = ((ri % 7) == 0) ? 11 : (((ri % 3) == 1) ? 4 : 0);
            if (av.vt != VT_I4 || av.lVal != want_ul) {
                fprintf(stderr, "Run %d UnderlineStyle mismatch\n", ri); VariantClear(&av); goto done;
            }
            VariantClear(&av);

            IUIAutomationTextRange_GetAttributeValue(fmt_r, UIA_AnnotationTypesAttributeId, &av);
            LONG lb = 0, ub = -1;
            int alen = (av.vt == (VT_I4 | VT_ARRAY) && av.parray &&
                        SUCCEEDED(SafeArrayGetLBound(av.parray, 1, &lb)) &&
                        SUCCEEDED(SafeArrayGetUBound(av.parray, 1, &ub))) ? (int)(ub - lb + 1) : -1;
            int want_alen = ((ri % 7) == 0) ? 1 : 0;
            if (alen != want_alen) {
                fprintf(stderr, "Run %d AnnotationTypes len=%d want=%d\n", ri, alen, want_alen);
                VariantClear(&av);
                goto done;
            }
            VariantClear(&av);

            if (ri < 29) {
                IUIAutomationTextRange_Move(fmt_r, TextUnit_Format, 1, &moved);
                if (moved != 1) { fprintf(stderr, "Format move failed at run %d\n", ri); goto done; }
            }
        }
        IUIAutomationTextRange_Release(fmt_r);

        /* Mixed attribute value across full multi-run document */
        VARIANT mv; VariantInit(&mv);
        IUnknown *res_mixed = NULL;
        IUIAutomation_get_ReservedMixedAttributeValue(uia, &res_mixed);
        if (FAILED(IUIAutomationTextRange_GetAttributeValue(doc_r, UIA_FontNameAttributeId, &mv)) ||
            mv.vt != VT_UNKNOWN || !mv.punkVal || mv.punkVal != res_mixed) {
            fprintf(stderr, "Mixed FontName expected ReservedMixedAttributeValue (vt=%d got=%p want=%p)\n",
                    (int)mv.vt, (void *)(mv.vt == VT_UNKNOWN ? mv.punkVal : NULL), (void *)res_mixed);
            if (res_mixed) IUnknown_Release(res_mixed);
            VariantClear(&mv);
            goto done;
        }
        if (res_mixed) IUnknown_Release(res_mixed);
        VariantClear(&mv);

        /* FindAttribute locates Font17 */
        VARIANT fv; VariantInit(&fv);
        fv.vt = VT_BSTR;
        fv.bstrVal = SysAllocString(L"Font17");
        IUIAutomationTextRange *fa_r = NULL;
        if (FAILED(IUIAutomationTextRange_FindAttribute(doc_r, UIA_FontNameAttributeId, fv, FALSE, &fa_r)) || !fa_r) {
            VariantClear(&fv);
            fprintf(stderr, "FindAttribute(Font17) failed\n"); goto done;
        }
        VariantClear(&fv);
        VARIANT fa_chk; VariantInit(&fa_chk);
        IUIAutomationTextRange_GetAttributeValue(fa_r, UIA_FontNameAttributeId, &fa_chk);
        if (fa_chk.vt != VT_BSTR || !fa_chk.bstrVal || wcscmp(fa_chk.bstrVal, L"Font17") != 0) {
            VariantClear(&fa_chk);
            IUIAutomationTextRange_Release(fa_r);
            fprintf(stderr, "FindAttribute(Font17) returned wrong run\n"); goto done;
        }
        VariantClear(&fa_chk);
        IUIAutomationTextRange_Release(fa_r);

        /* GetBoundingRectangles + RangeFromPoint roundtrip */
        SAFEARRAY *rects = NULL;
        if (FAILED(IUIAutomationTextRange_GetBoundingRectangles(r1, &rects)) || !rects) {
            fprintf(stderr, "GetBoundingRectangles failed\n"); goto done;
        }
        LONG rlb = 0, rub = -1;
        SafeArrayGetLBound(rects, 1, &rlb);
        SafeArrayGetUBound(rects, 1, &rub);
        if ((rub - rlb + 1) < 4 || ((rub - rlb + 1) % 4) != 0) {
            SafeArrayDestroy(rects);
            fprintf(stderr, "GetBoundingRectangles invalid length\n"); goto done;
        }
        double rx = 0.0, ry = 0.0, rw = 0.0, rh = 0.0;
        LONG i0 = rlb, i1 = rlb + 1, i2 = rlb + 2, i3 = rlb + 3;
        SafeArrayGetElement(rects, &i0, &rx);
        SafeArrayGetElement(rects, &i1, &ry);
        SafeArrayGetElement(rects, &i2, &rw);
        SafeArrayGetElement(rects, &i3, &rh);
        SafeArrayDestroy(rects);
        if (rw <= 0.0 || rh <= 0.0) { fprintf(stderr, "GetBoundingRectangles empty rect\n"); goto done; }
        POINT hit_pt = { (LONG)(rx + 6.0), (LONG)(ry + rh * 0.5) };
        IUIAutomationTextRange *pt_r = NULL;
        if (FAILED(IUIAutomationTextPattern2_RangeFromPoint(tp2, hit_pt, &pt_r)) || !pt_r) {
            fprintf(stderr, "RangeFromPoint failed\n"); goto done;
        }
        IUIAutomationTextRange_ExpandToEnclosingUnit(pt_r, TextUnit_Character);
        BSTR pt_ch = NULL;
        IUIAutomationTextRange_GetText(pt_r, -1, &pt_ch);
        IUIAutomationTextRange_Release(pt_r);
        if (!pt_ch || wcscmp(pt_ch, L"p") != 0) {
            /* rx is offset 0 (20 DIP), +6 DIP => offset 3 ('h' or 'p' depending on rounding) */
            if (!pt_ch || (wcscmp(pt_ch, L"h") != 0 && wcscmp(pt_ch, L"p") != 0)) {
                fprintf(stderr, "RangeFromPoint landed on wrong char: '%ls'\n", pt_ch ? pt_ch : L"(null)");
                if (pt_ch) SysFreeString(pt_ch);
                goto done;
            }
        }
        SysFreeString(pt_ch);

        /* GetVisibleRanges returns [0, 31) ("Alpha beta gamma delta epsilon\n") */
        IUIAutomationTextRangeArray *vis_ra = NULL;
        int vis_n = 0;
        if (FAILED(IUIAutomationTextPattern2_GetVisibleRanges(tp2, &vis_ra)) || !vis_ra) {
            fprintf(stderr, "GetVisibleRanges failed\n"); goto done;
        }
        IUIAutomationTextRangeArray_get_Length(vis_ra, &vis_n);
        IUIAutomationTextRange *vis_r = NULL;
        BSTR vis_txt = NULL;
        if (vis_n == 1 && SUCCEEDED(IUIAutomationTextRangeArray_GetElement(vis_ra, 0, &vis_r)) && vis_r) {
            IUIAutomationTextRange_GetText(vis_r, -1, &vis_txt);
            IUIAutomationTextRange_Release(vis_r);
        }
        IUIAutomationTextRangeArray_Release(vis_ra);
        if (!vis_txt || wcscmp(vis_txt, L"Alpha beta gamma delta epsilon\n") != 0) {
            fprintf(stderr, "GetVisibleRanges mismatch: '%ls'\n", vis_txt ? vis_txt : L"(null)");
            if (vis_txt) SysFreeString(vis_txt);
            goto done;
        }
        SysFreeString(vis_txt);

        /* ScrollIntoView forwards to peer callback; AddToSelection rejects single-selection */
        f->text_scrolled_into_view = false;
        if (FAILED(IUIAutomationTextRange_ScrollIntoView(r1, TRUE)) || !f->text_scrolled_into_view) {
            fprintf(stderr, "ScrollIntoView did not invoke peer callback\n"); goto done;
        }
        HRESULT hr_add = IUIAutomationTextRange_AddToSelection(r1);
        if (hr_add != (HRESULT)UIA_E_INVALIDOPERATION) {
            fprintf(stderr, "AddToSelection expected UIA_E_INVALIDOPERATION, got 0x%08lx\n", (unsigned long)hr_add); goto done;
        }

        /* Select + GetSelection + GetCaretRange (verify exact endpoints!) */
        if (FAILED(IUIAutomationTextRange_Select(r1)) || f->text_sel_start != 0u || f->text_sel_end != 5u) {
            fprintf(stderr, "Select failed (%u..%u)\n", f->text_sel_start, f->text_sel_end); goto done;
        }
        IUIAutomationTextRangeArray *sel_ra = NULL;
        int sel_rc = 0;
        if (FAILED(IUIAutomationTextPattern2_GetSelection(tp2, &sel_ra)) || !sel_ra) {
            fprintf(stderr, "GetSelection failed\n"); goto done;
        }
        IUIAutomationTextRangeArray_get_Length(sel_ra, &sel_rc);
        IUIAutomationTextRange *sel0 = NULL;
        BSTR sel_txt = NULL;
        if (sel_rc == 1 && SUCCEEDED(IUIAutomationTextRangeArray_GetElement(sel_ra, 0, &sel0)) && sel0) {
            IUIAutomationTextRange_GetText(sel0, -1, &sel_txt);
            IUIAutomationTextRange_Release(sel0);
        }
        IUIAutomationTextRangeArray_Release(sel_ra);
        if (sel_rc != 1 || !sel_txt || wcscmp(sel_txt, L"Alpha") != 0) {
            fprintf(stderr, "GetSelection mismatch (n=%d txt='%ls')\n", sel_rc, sel_txt ? sel_txt : L"(null)");
            if (sel_txt) SysFreeString(sel_txt);
            goto done;
        }
        SysFreeString(sel_txt);

        BOOL caret_active = FALSE;
        IUIAutomationTextRange *caret_r = NULL;
        if (FAILED(IUIAutomationTextPattern2_GetCaretRange(tp2, &caret_active, &caret_r)) || !caret_r || !caret_active) {
            fprintf(stderr, "GetCaretRange failed (active=%d)\n", (int)caret_active); goto done;
        }
        IUIAutomationTextRange_ExpandToEnclosingUnit(caret_r, TextUnit_Character);
        BSTR caret_ch = NULL;
        IUIAutomationTextRange_GetText(caret_r, -1, &caret_ch);
        IUIAutomationTextRange_Release(caret_r);
        if (!caret_ch || wcscmp(caret_ch, L" ") != 0) {
            fprintf(stderr, "GetCaretRange expected offset 5 (' '), got '%ls'\n", caret_ch ? caret_ch : L"(null)");
            if (caret_ch) SysFreeString(caret_ch);
            goto done;
        }
        SysFreeString(caret_ch);

        /* Real im_text_box peer: backward selection caret=6 ('b'), sub-rect < full 400 DIP width, RangeFromPoint */
        {
            IUIAutomationElement *el_tb = find_by_aid(uia, root, L"tb_real");
            IUIAutomationTextPattern2 *tb_tp2 = NULL;
            if (!el_tb || FAILED(IUIAutomationElement_GetCurrentPatternAs(el_tb, UIA_TextPattern2Id,
                                                                         &IID_IUIAutomationTextPattern2, (void **)&tb_tp2)) || !tb_tp2) {
                fprintf(stderr, "Real textbox TextPattern2 missing\n"); goto done;
            }
            BOOL tb_ca = FALSE;
            IUIAutomationTextRange *tb_cr = NULL;
            if (FAILED(IUIAutomationTextPattern2_GetCaretRange(tb_tp2, &tb_ca, &tb_cr)) || !tb_cr || !tb_ca) {
                fprintf(stderr, "Real textbox GetCaretRange failed\n"); goto done;
            }
            IUIAutomationTextRange_ExpandToEnclosingUnit(tb_cr, TextUnit_Character);
            BSTR tb_cc = NULL;
            IUIAutomationTextRange_GetText(tb_cr, -1, &tb_cc);
            IUIAutomationTextRange_Release(tb_cr);
            if (!tb_cc || wcscmp(tb_cc, L"b") != 0) {
                fprintf(stderr, "Real textbox backward selection caret expected 'b' (offset 6), got '%ls'\n", tb_cc ? tb_cc : L"(null)");
                if (tb_cc) SysFreeString(tb_cc);
                goto done;
            }
            SysFreeString(tb_cc);

            IUIAutomationTextRange *tb_doc = NULL;
            IUIAutomationTextPattern2_get_DocumentRange(tb_tp2, &tb_doc);
            IUIAutomationTextRange_MoveEndpointByRange(tb_doc, TextPatternRangeEndpoint_End, tb_doc, TextPatternRangeEndpoint_Start);
            int tm = 0;
            IUIAutomationTextRange_MoveEndpointByUnit(tb_doc, TextPatternRangeEndpoint_End, TextUnit_Character, 5, &tm);
            SAFEARRAY *tb_rcs = NULL;
            if (FAILED(IUIAutomationTextRange_GetBoundingRectangles(tb_doc, &tb_rcs)) || !tb_rcs) {
                fprintf(stderr, "Real textbox GetBoundingRectangles failed\n"); goto done;
            }
            LONG tlb = 0;
            SafeArrayGetLBound(tb_rcs, 1, &tlb);
            LONG ti0 = tlb, ti1 = tlb + 1, ti2 = tlb + 2, ti3 = tlb + 3;
            double tb_rx = 0.0, tb_ry = 0.0, tb_w = 0.0, tb_rh = 0.0;
            SafeArrayGetElement(tb_rcs, &ti0, &tb_rx);
            SafeArrayGetElement(tb_rcs, &ti1, &tb_ry);
            SafeArrayGetElement(tb_rcs, &ti2, &tb_w);
            SafeArrayGetElement(tb_rcs, &ti3, &tb_rh);
            SafeArrayDestroy(tb_rcs);
            IUIAutomationTextRange_Release(tb_doc);
            if (tb_w <= 0.0 || tb_w >= 120.0) {
                fprintf(stderr, "Real textbox [0,5) rect expected sub-rect (< 120 DIP), got %.1f\n", tb_w); goto done;
            }
            /* Collapsed caret range [0,0) must return 0 bounding rects per UIA spec. */
            IUIAutomationTextRange *tb_empty = NULL;
            IUIAutomationTextPattern2_get_DocumentRange(tb_tp2, &tb_empty);
            IUIAutomationTextRange_MoveEndpointByRange(tb_empty, TextPatternRangeEndpoint_End, tb_empty, TextPatternRangeEndpoint_Start);
            SAFEARRAY *tb_ercs = NULL;
            if (FAILED(IUIAutomationTextRange_GetBoundingRectangles(tb_empty, &tb_ercs)) || !tb_ercs) {
                fprintf(stderr, "Real textbox collapsed GetBoundingRectangles failed\n"); goto done;
            }
            LONG elb = 0, eub = -1;
            SafeArrayGetLBound(tb_ercs, 1, &elb);
            SafeArrayGetUBound(tb_ercs, 1, &eub);
            SafeArrayDestroy(tb_ercs);
            IUIAutomationTextRange_Release(tb_empty);
            if (eub >= elb) {
                fprintf(stderr, "Real textbox collapsed range expected 0 rects, got %ld\n", (long)(eub - elb + 1)); goto done;
            }
            /* RangeFromPoint on tb_real at offset 6 ('b'), in the first half of its own rectangle. */
            IUIAutomationTextRange *tb_pt = NULL;
            IUIAutomationTextRange *tb_b = NULL;
            int bm = 0;
            SAFEARRAY *tb_brcs = NULL;
            IUIAutomationTextPattern2_get_DocumentRange(tb_tp2, &tb_b);
            IUIAutomationTextRange_MoveEndpointByRange(tb_b, TextPatternRangeEndpoint_End, tb_b, TextPatternRangeEndpoint_Start);
            IUIAutomationTextRange_MoveEndpointByUnit(tb_b, TextPatternRangeEndpoint_End, TextUnit_Character, 7, &bm);
            IUIAutomationTextRange_MoveEndpointByUnit(tb_b, TextPatternRangeEndpoint_Start, TextUnit_Character, 6, &bm);
            if (FAILED(IUIAutomationTextRange_GetBoundingRectangles(tb_b, &tb_brcs)) || !tb_brcs) {
                fprintf(stderr, "Real textbox GetBoundingRectangles of 'b' failed\n"); goto done;
            }
            LONG blb = 0;
            SafeArrayGetLBound(tb_brcs, 1, &blb);
            LONG bi0 = blb, bi2 = blb + 2;
            double b_x = 0.0, b_w = 0.0;
            SafeArrayGetElement(tb_brcs, &bi0, &b_x);
            SafeArrayGetElement(tb_brcs, &bi2, &b_w);
            SafeArrayDestroy(tb_brcs);
            IUIAutomationTextRange_Release(tb_b);
            POINT tb_u = { (LONG)(b_x + b_w * 0.25), (LONG)(tb_ry + tb_rh * 0.5) };
            if (FAILED(IUIAutomationTextPattern2_RangeFromPoint(tb_tp2, tb_u, &tb_pt)) || !tb_pt) {
                fprintf(stderr, "Real textbox RangeFromPoint failed\n"); goto done;
            }
            IUIAutomationTextRange_ExpandToEnclosingUnit(tb_pt, TextUnit_Character);
            BSTR tb_pch = NULL;
            IUIAutomationTextRange_GetText(tb_pt, -1, &tb_pch);
            IUIAutomationTextRange_Release(tb_pt);
            if (!tb_pch || wcscmp(tb_pch, L"b") != 0) {
                fprintf(stderr, "Real textbox RangeFromPoint landed on '%ls' (expected 'b')\n", tb_pch ? tb_pch : L"(null)");
                if (tb_pch) SysFreeString(tb_pch);
                goto done;
            }
            SysFreeString(tb_pch);
            /* Real textbox ScrollIntoView and GetVisibleRanges returns valid range. */
            IUIAutomationTextRange *tb_far = NULL;
            IUIAutomationTextPattern2_get_DocumentRange(tb_tp2, &tb_far);
            IUIAutomationTextRange_MoveEndpointByRange(tb_far, TextPatternRangeEndpoint_Start, tb_far, TextPatternRangeEndpoint_End);
            IUIAutomationTextRange_ScrollIntoView(tb_far, TRUE);
            IUIAutomationTextRange_Release(tb_far);
            IUIAutomationTextRangeArray *tb_vis = NULL;
            int tb_vis_n = 0;
            if (FAILED(IUIAutomationTextPattern2_GetVisibleRanges(tb_tp2, &tb_vis)) || !tb_vis) {
                fprintf(stderr, "Real textbox GetVisibleRanges failed\n"); goto done;
            }
            IUIAutomationTextRangeArray_get_Length(tb_vis, &tb_vis_n);
            IUIAutomationTextRangeArray_Release(tb_vis);
            if (tb_vis_n != 1) {
                fprintf(stderr, "Real textbox GetVisibleRanges expected 1 range, got %d\n", tb_vis_n); goto done;
            }
            /* Multiline line range at explicit '\n', CRLF backward word movement, Unicode U+3000 word split, and 4096-char rect overflow safety. */
            {
                im_text_box mtb;
                im_palette mpal = {0};
                im_peer_tree *mtree = f->tree;
                im_peer_id mid = IM_PEER_NONE;
                const im_rect mbounds = { 0, 0, 200 * IM_ONE, 80 * IM_ONE };
                if (!im_text_box_init(&mtb, test_allocator(), NULL, &mpal)) {
                    fprintf(stderr, "Multiline textbox init failed\n"); goto done;
                }
                im_text_box_set_font(&mtb, &f->tb_font, 0);
                im_text_box_set_lines(&mtb, true, false, 0u);
                im_text_box_layout(&mtb, mbounds, IM_ONE, 0u);
                if (!im_text_box_set_text(&mtb, "Alpha\nBeta", 10u, 0u) ||
                    im_text_box_create_peer(&mtb, mtree, f->root, &mid) != IM_PEER_OK) {
                    fprintf(stderr, "Multiline textbox init failed\n"); goto done;
                }
                uint32_t ls = 99u, le = 99u;
                if (im_peer_text_get_line_range(mtree, mid, 5u, &ls, &le) != IM_PEER_OK || ls != 0u || le != 6u) {
                    fprintf(stderr, "Multiline offset 5 expected [0,6), got [%u,%u)\n", ls, le);
                    im_peer_remove(mtree, mid); im_text_box_destroy(&mtb); goto done;
                }
                /* 4096-char rect overflow safety (must clamp inside viewport width without signed int32 wrap) */
                char big[4096];
                memset(big, 'A', sizeof(big));
                im_text_box_set_text(&mtb, big, sizeof(big), 0u);
                im_rect rbuf[4];
                uint32_t rcnt = 0u;
                if (im_peer_text_get_bounding_rects(mtree, mid, 0u, 4096u, rbuf, 4u, &rcnt) != IM_PEER_OK ||
                    rcnt != 1u || rbuf[0].right <= rbuf[0].left || rbuf[0].right > 200 * IM_ONE) {
                    fprintf(stderr, "4096-char textbox rects overflowed or empty (cnt=%u l=%d r=%d)\n",
                            rcnt, rbuf[0].left, rbuf[0].right);
                    im_peer_remove(mtree, mid); im_text_box_destroy(&mtb); goto done;
                }
                /* Completely scrolled-off range returns 0 rects */
                (void)im_peer_text_scroll_into_view(mtree, mid, 4096u, 4096u, false);
                rcnt = 99u;
                if (im_peer_text_get_bounding_rects(mtree, mid, 0u, 5u, rbuf, 4u, &rcnt) != IM_PEER_OK || rcnt != 0u) {
                    fprintf(stderr, "Scrolled-off range expected 0 rects, got %u\n", rcnt);
                    im_peer_remove(mtree, mid); im_text_box_destroy(&mtb); goto done;
                }
                /* CRLF backward word integrity ("A\r\nB") and Unicode U+3000 word split ("Alpha\u3000Beta") through real UIA */
                im_peer_set_automation_id(mtree, mid, "tb_uni", 6u);
                im_text_box_set_text(&mtb, "A\r\nB", 4u, 0u);
                IUIAutomationElement *el_uni = find_by_aid(uia, root, L"tb_uni");
                IUIAutomationTextPattern2 *uni_tp = NULL;
                if (!el_uni || FAILED(IUIAutomationElement_GetCurrentPatternAs(el_uni, UIA_TextPattern2Id,
                                                                              &IID_IUIAutomationTextPattern2, (void **)&uni_tp)) || !uni_tp) {
                    fprintf(stderr, "tb_uni TextPattern2 missing\n");
                    if (el_uni) IUIAutomationElement_Release(el_uni);
                    im_peer_remove(mtree, mid); im_text_box_destroy(&mtb); goto done;
                }
                IUIAutomationTextRange *ur = NULL;
                IUIAutomationTextPattern2_get_DocumentRange(uni_tp, &ur);
                IUIAutomationTextRange_MoveEndpointByRange(ur, TextPatternRangeEndpoint_Start, ur, TextPatternRangeEndpoint_End);
                int um = 0;
                BSTR utxt = NULL;
                IUIAutomationTextRange_Move(ur, TextUnit_Word, -2, &um);
                IUIAutomationTextRange_ExpandToEnclosingUnit(ur, TextUnit_Word);
                IUIAutomationTextRange_GetText(ur, -1, &utxt);
                if (!utxt || wcscmp(utxt, L"\r") != 0) {
                    fprintf(stderr, "CRLF backward word expected '\\r', got '%ls' (um=%d)\n", utxt ? utxt : L"(null)", um);
                    if (utxt) SysFreeString(utxt);
                    IUIAutomationTextRange_Release(ur); IUIAutomationTextPattern2_Release(uni_tp);
                    IUIAutomationElement_Release(el_uni);
                    im_peer_remove(mtree, mid); im_text_box_destroy(&mtb); goto done;
                }
                SysFreeString(utxt);
                IUIAutomationTextRange_Release(ur);

                im_text_box_set_text(&mtb, "Alpha\xe3\x80\x80" "Beta", 12u, 0u);
                ur = NULL;
                IUIAutomationTextPattern2_get_DocumentRange(uni_tp, &ur);
                IUIAutomationTextRange_MoveEndpointByRange(ur, TextPatternRangeEndpoint_End, ur, TextPatternRangeEndpoint_Start);
                IUIAutomationTextRange_ExpandToEnclosingUnit(ur, TextUnit_Word);
                utxt = NULL;
                IUIAutomationTextRange_GetText(ur, -1, &utxt);
                if (!utxt || wcscmp(utxt, L"Alpha\u3000") != 0) {
                    fprintf(stderr, "U+3000 word expected 'Alpha\\u3000', got '%ls'\n", utxt ? utxt : L"(null)");
                    if (utxt) SysFreeString(utxt);
                    IUIAutomationTextRange_Release(ur); IUIAutomationTextPattern2_Release(uni_tp);
                    IUIAutomationElement_Release(el_uni);
                    im_peer_remove(mtree, mid); im_text_box_destroy(&mtb); goto done;
                }
                SysFreeString(utxt);
                IUIAutomationTextRange_Release(ur);

                /* Overflowing scroll (>32767 px): ScrollIntoView(TRUE), GetBoundingRectangles, and GetVisibleRanges must agree. */
                {
                    char big5[5000];
                    memset(big5, 'A', sizeof(big5));
                    im_text_box_set_text(&mtb, big5, sizeof(big5), 0u);
                    ur = NULL;
                    IUIAutomationTextPattern2_get_DocumentRange(uni_tp, &ur);
                    IUIAutomationTextRange_MoveEndpointByRange(ur, TextPatternRangeEndpoint_Start, ur, TextPatternRangeEndpoint_End);
                    HRESULT hr_siv = IUIAutomationTextRange_ScrollIntoView(ur, TRUE);
                    IUIAutomationTextRange_Release(ur);
                    const int64_t scrolled_x = mtb.base[0] + mtb.view.scroller.axis[0].offset;
                    if (FAILED(hr_siv) || scrolled_x <= (int64_t)32767 * (int64_t)IM_ONE) {
                        fprintf(stderr, "Overflow ScrollIntoView hr=0x%08lx scroll_x=%lld (expected >32767*IM_ONE)\n",
                                hr_siv, (long long)scrolled_x);
                        IUIAutomationTextPattern2_Release(uni_tp);
                        IUIAutomationElement_Release(el_uni);
                        im_peer_remove(mtree, mid); im_text_box_destroy(&mtb); goto done;
                    }
                    rcnt = 0u;
                    if (im_peer_text_get_bounding_rects(mtree, mid, 4990u, 5000u, rbuf, 4u, &rcnt) != IM_PEER_OK ||
                        rcnt != 1u || rbuf[0].right <= rbuf[0].left || rbuf[0].right > 200 * IM_ONE) {
                        im_peer_info minfo = {0};
                        (void)im_peer_get_info(mtree, mid, &minfo);
                        fprintf(stderr, "Overflow scrolled rect failed (cnt=%u l=%d r=%d scroll_x=%lld len=%u pv=%d bl=%d br=%d)\n",
                                rcnt, rbuf[0].left, rbuf[0].right, (long long)scrolled_x, mtb.edit.len,
                                (int)mtb.para_valid, minfo.bounds.left, minfo.bounds.right);
                        IUIAutomationTextPattern2_Release(uni_tp);
                        IUIAutomationElement_Release(el_uni);
                        im_peer_remove(mtree, mid); im_text_box_destroy(&mtb); goto done;
                    }
                    IUIAutomationTextRangeArray *ovis = NULL;
                    int ovis_n = 0;
                    if (FAILED(IUIAutomationTextPattern2_GetVisibleRanges(uni_tp, &ovis)) || !ovis) {
                        fprintf(stderr, "Overflow GetVisibleRanges failed\n");
                        IUIAutomationTextPattern2_Release(uni_tp);
                        IUIAutomationElement_Release(el_uni);
                        im_peer_remove(mtree, mid); im_text_box_destroy(&mtb); goto done;
                    }
                    IUIAutomationTextRangeArray_get_Length(ovis, &ovis_n);
                    IUIAutomationTextRange *ovr = NULL;
                    if (ovis_n == 1 && SUCCEEDED(IUIAutomationTextRangeArray_GetElement(ovis, 0, &ovr)) && ovr) {
                        IUIAutomationTextRange *odoc = NULL;
                        int odiff = 0;
                        IUIAutomationTextPattern2_get_DocumentRange(uni_tp, &odoc);
                        IUIAutomationTextRange_CompareEndpoints(ovr, TextPatternRangeEndpoint_Start, odoc, TextPatternRangeEndpoint_Start, &odiff);
                        IUIAutomationTextRange_MoveEndpointByRange(odoc, TextPatternRangeEndpoint_End, ovr, TextPatternRangeEndpoint_Start);
                        BSTR opfx = NULL;
                        IUIAutomationTextRange_GetText(odoc, -1, &opfx);
                        UINT olen = opfx ? SysStringLen(opfx) : 0u;
                        if (opfx) SysFreeString(opfx);
                        IUIAutomationTextRange_Release(odoc);
                        IUIAutomationTextRange_Release(ovr);
                        if (odiff <= 0 || olen < 4000u) {
                            fprintf(stderr, "Overflow GetVisibleRanges started at %u (cmp=%d, expected >= 4000)\n", olen, odiff);
                            IUIAutomationTextRangeArray_Release(ovis);
                            IUIAutomationTextPattern2_Release(uni_tp);
                            IUIAutomationElement_Release(el_uni);
                            im_peer_remove(mtree, mid); im_text_box_destroy(&mtb); goto done;
                        }
                    } else {
                        fprintf(stderr, "Overflow GetVisibleRanges expected 1 range, got %d\n", ovis_n);
                        IUIAutomationTextRangeArray_Release(ovis);
                        IUIAutomationTextPattern2_Release(uni_tp);
                        IUIAutomationElement_Release(el_uni);
                        im_peer_remove(mtree, mid); im_text_box_destroy(&mtb); goto done;
                    }
                    IUIAutomationTextRangeArray_Release(ovis);
                }

                /* Composition regressions: max_length, set_text clearing stale composition, aliased input across growth, destroy-in-callback, and ScrollIntoView(FALSE) on multiline end.
                   What an input method shows is not in the text until it is committed. */
                {
                    const im_composition wxyz = { .phase = IM_COMPOSITION_SHOWN, .utf8 = "wxyz", .len = 4u, .caret = 4u };
                    const im_composition wxyz_done = { .phase = IM_COMPOSITION_COMMITTED, .utf8 = "wxyz", .len = 4u };
                    /* max_length enforcement */
                    im_text_box_set_text(&mtb, "ab", 2u, 0u);
                    mtb.edit.max_length = 4u;
                    im_text_box_select(&mtb, 2u, 2u);
                    if (!im_text_box_compose(&mtb, &wxyz, 0u) || strcmp(mtb.edit.text, "ab") != 0 ||
                        !im_text_box_compose(&mtb, &wxyz_done, 0u) || strcmp(mtb.edit.text, "abwx") != 0 || mtb.edit.len != 4u) {
                        fprintf(stderr, "Composition max_length failed: '%s' (%u)\n", mtb.edit.text, mtb.edit.len);
                        im_peer_remove(mtree, mid); im_text_box_destroy(&mtb); goto done;
                    }
                    mtb.edit.max_length = 0u;

                    /* Over-limit 2-UTF-16-unit emoji composition must preserve selection without deleting it. */
                    im_text_box_set_text(&mtb, "abcd", 4u, 0u);
                    mtb.edit.max_length = 4u;
                    im_text_box_select(&mtb, 3u, 4u);
                    uint32_t osel_s = 0u, osel_n = 0u;
                    const im_composition emoji = { .phase = IM_COMPOSITION_COMMITTED, .utf8 = "\xf0\x9f\x98\x80", .len = 4u };
                    (void)im_text_box_compose(&mtb, &emoji, 0u);
                    im_text_box_selection_utf16(&mtb, &osel_s, &osel_n);
                    if (strcmp(mtb.edit.text, "abcd") != 0 || mtb.edit.len != 4u || osel_s != 3u || osel_n != 1u) {
                        fprintf(stderr, "Composition over-limit deleted selection: '%s' (%u) sel=[%u,+%u)\n",
                                mtb.edit.text, mtb.edit.len, osel_s, osel_n);
                        im_peer_remove(mtree, mid); im_text_box_destroy(&mtb); goto done;
                    }
                    mtb.edit.max_length = 0u;

                    /* set_text clears active composition so commit does not corrupt UTF-8 continuation bytes */
                    im_text_box_set_text(&mtb, "a", 1u, 0u);
                    im_text_box_select(&mtb, 1u, 1u);
                    const im_composition bc = { .phase = IM_COMPOSITION_SHOWN, .utf8 = "bc", .len = 2u, .caret = 2u };
                    const im_composition z = { .phase = IM_COMPOSITION_COMMITTED, .utf8 = "Z", .len = 1u };
                    im_text_box_compose(&mtb, &bc, 0u);
                    im_text_box_set_text(&mtb, "\xc3\xa9", 2u, 0u);
                    im_text_box_compose(&mtb, &z, 0u);
                    if (strcmp(mtb.edit.text, "Z\xc3\xa9") != 0 || mtb.edit.len != 3u) {
                        fprintf(stderr, "Composition stale offset after set_text failed: len=%u\n", mtb.edit.len);
                        im_peer_remove(mtree, mid); im_text_box_destroy(&mtb); goto done;
                    }

                    /* Aliased input from the box's own text across buffer growth (byte-for-byte check). */
                    char seed60[61];
                    memset(seed60, 'q', 60u);
                    seed60[60] = '\0';
                    im_text_box_set_text(&mtb, seed60, 60u, 0u);
                    im_text_box_select(&mtb, 60u, 60u);
                    const im_composition own = { .phase = IM_COMPOSITION_COMMITTED, .utf8 = mtb.edit.text, .len = mtb.edit.len };
                    if (!im_text_box_compose(&mtb, &own, 0u)) {
                        fprintf(stderr, "Composition aliased growth call failed\n");
                        im_peer_remove(mtree, mid); im_text_box_destroy(&mtb); goto done;
                    }
                    if (mtb.edit.len != 120u) {
                        fprintf(stderr, "Composition aliased growth failed: len=%u\n", mtb.edit.len);
                        im_peer_remove(mtree, mid); im_text_box_destroy(&mtb); goto done;
                    }
                    for (size_t qi = 0u; qi < 120u; qi++) {
                        if (mtb.edit.text[qi] != 'q') {
                            fprintf(stderr, "Composition aliased growth byte %zu corrupted: 0x%02x\n", qi, (unsigned char)mtb.edit.text[qi]);
                            im_peer_remove(mtree, mid); im_text_box_destroy(&mtb); goto done;
                        }
                    }

                    /* Overlapping non-growth aliased replacement inside live buffer (prove spare cap prevents realloc). */
                    im_text_box_set_text(&mtb, "abcdef", 6u, 0u);
                    im_text_box_select(&mtb, 6u, 6u);
                    const im_composition xs = { .phase = IM_COMPOSITION_COMMITTED, .utf8 = "XXXXXXXXXX", .len = 10u };
                    im_text_box_compose(&mtb, &xs, 0u);
                    im_text_box_select(&mtb, 6u, 16u);
                    (void)im_text_box_put(&mtb, "", 0u, 0u);
                    const char *base_before = mtb.edit.text;
                    im_text_box_select(&mtb, 1u, 3u);
                    const im_composition over = { .phase = IM_COMPOSITION_COMMITTED, .utf8 = base_before + 2u, .len = 3u };
                    if (!im_text_box_compose(&mtb, &over, 0u) || mtb.edit.text != base_before ||
                        strcmp(mtb.edit.text, "acdedef") != 0) {
                        fprintf(stderr, "Composition overlapping alias failed: same_ptr=%d '%s' (%u)\n",
                                mtb.edit.text == base_before, mtb.edit.text, mtb.edit.len);
                        im_peer_remove(mtree, mid); im_text_box_destroy(&mtb); goto done;
                    }

                    /* Exact-height multiline viewport excludes completely clipped next row. */
                    im_text_box_set_text(&mtb, "Row0\nRow1", 9u, 0u);
                    const im_fixed *mpad = im_value(&mpal, IM_VALUE_TextControlThemePadding);
                    const im_fixed *medge = im_value(&mpal, IM_VALUE_TextControlBorderThemeThickness);
                    const im_fixed around = mpad[1] + mpad[3] + medge[1] + medge[3];
                    const im_fixed exact_line_h = mtb.para.lines[0].height;
                    im_text_box_layout(&mtb, (im_rect){ 0, 0, 200 * IM_ONE, around + exact_line_h }, IM_ONE, 0u);
                    uint32_t evs = 99u, eve = 99u;
                    rcnt = 99u;
                    if (im_peer_text_get_visible_range(mtree, mid, &evs, &eve) != IM_PEER_OK ||
                        im_peer_text_get_bounding_rects(mtree, mid, 5u, 9u, rbuf, 4u, &rcnt) != IM_PEER_OK ||
                        rcnt != 0u || evs != 0u || eve != 4u) {
                        fprintf(stderr, "Exact-height multiline visible mismatch: vis=[%u,%u) row1_rcnt=%u\n",
                                evs, eve, rcnt);
                        im_peer_remove(mtree, mid); im_text_box_destroy(&mtb); goto done;
                    }
                    /* Zero-height clipped viewport returns empty visible range matching 0 rects. */
                    im_text_box_layout(&mtb, (im_rect){ 0, 0, 200 * IM_ONE, around }, IM_ONE, 0u);
                    evs = 99u; eve = 99u; rcnt = 99u;
                    if (im_peer_text_get_visible_range(mtree, mid, &evs, &eve) != IM_PEER_OK ||
                        im_peer_text_get_bounding_rects(mtree, mid, 0u, 9u, rbuf, 4u, &rcnt) != IM_PEER_OK ||
                        evs != 0u || eve != 0u || rcnt != 0u) {
                        fprintf(stderr, "Zero-height multiline visible mismatch: vis=[%u,%u) rcnt=%u\n",
                                evs, eve, rcnt);
                        im_peer_remove(mtree, mid); im_text_box_destroy(&mtb); goto done;
                    }
                    im_text_box_layout(&mtb, mbounds, IM_ONE, 0u);

                    /* Font-backed multiline ScrollIntoView(FALSE) on LF and CRLF line ranges keeps preceding line visible. */
                    {
                        im_text_box ftb;
                        im_peer_id fid = IM_PEER_NONE;
                        if (!im_text_box_init(&ftb, test_allocator(), NULL, &mpal)) {
                            im_peer_remove(mtree, mid); im_text_box_destroy(&mtb); goto done;
                        }
                        im_text_box_set_font(&ftb, &f->tb_font, 0);
                        im_text_box_set_lines(&ftb, true, false, 0u);
                        im_text_box_layout(&ftb, (im_rect){ 0, 0, 200 * IM_ONE, 120 * IM_ONE }, IM_ONE, 0u);
                        if (im_text_box_create_peer(&ftb, mtree, f->root, &fid) != IM_PEER_OK) {
                            im_text_box_destroy(&ftb);
                            im_peer_remove(mtree, mid); im_text_box_destroy(&mtb); goto done;
                        }
                        const char *cases[2] = { "Line0\nLine1\nLine2", "Line0\r\nLine1\r\nLine2" };
                        const uint32_t ends[2] = { 6u, 6u }; /* the box keeps one \n where CRLF was set */
                        for (int ci = 0; ci < 2; ci++) {
                            im_text_box_set_text(&ftb, cases[ci], strlen(cases[ci]), 0u);
                            im_text_box_layout(&ftb, (im_rect){ 0, 0, 200 * IM_ONE, 120 * IM_ONE }, IM_ONE, 0u);
                            uint32_t fvs = 0u, fve = 0u;
                            rcnt = 0u;
                            if (im_peer_text_get_visible_range(mtree, fid, &fvs, &fve) != IM_PEER_OK ||
                                im_peer_text_get_bounding_rects(mtree, fid, 0u, 5u, rbuf, 4u, &rcnt) != IM_PEER_OK ||
                                !ftb.para_valid || ftb.para.line_count < 3u || ftb.para.lines[0].height <= 0) {
                                fprintf(stderr, "Font-backed ScrollIntoView[%d]: para_valid=%d lines=%u rcnt=%u\n",
                                        ci, ftb.para_valid, ftb.para.line_count, rcnt);
                                im_peer_remove(mtree, fid); im_text_box_destroy(&ftb);
                                im_peer_remove(mtree, mid); im_text_box_destroy(&mtb); goto done;
                            }
                            im_fixed one_line_h = ftb.para.lines[0].height;
                            im_text_box_layout(&ftb, (im_rect){ 0, 0, 200 * IM_ONE, around + one_line_h }, IM_ONE, 0u);
                            (void)im_peer_text_scroll_into_view(mtree, fid, ftb.edit.len, ftb.edit.len, false); /* two lines down */
                            rcnt = 0u;
                            if (im_peer_text_scroll_into_view(mtree, fid, 0u, ends[ci], false) != IM_PEER_OK ||
                                ftb.base[1] + ftb.view.scroller.axis[1].offset != 0 ||
                                im_peer_text_get_bounding_rects(mtree, fid, 0u, 5u, rbuf, 4u, &rcnt) != IM_PEER_OK ||
                                rcnt < 1u) {
                                fprintf(stderr, "Font-backed ScrollIntoView[%d] failed: scroll_y=%lld rcnt=%u\n",
                                        ci, (long long)(ftb.base[1] + ftb.view.scroller.axis[1].offset), rcnt);
                                im_peer_remove(mtree, fid); im_text_box_destroy(&ftb);
                                im_peer_remove(mtree, mid); im_text_box_destroy(&mtb); goto done;
                            }
                        }
                        im_peer_remove(mtree, fid);
                        im_text_box_destroy(&ftb);
                    }

                    /* Multiline ScrollIntoView(FALSE) scrolls to end and agrees with rects and visible range. */
                    const char *ml = "L0\nL1\nL2\nL3\nL4\nL5\nL6\nL7\nL8\nL9";
                    im_text_box_set_text(&mtb, ml, strlen(ml), 0u);
                    ur = NULL;
                    IUIAutomationTextPattern2_get_DocumentRange(uni_tp, &ur);
                    HRESULT hr_bot = IUIAutomationTextRange_ScrollIntoView(ur, FALSE);
                    IUIAutomationTextRange_Release(ur);
                    rcnt = 0u;
                    uint32_t mvs = 0u, mve = 0u;
                    const int64_t scrolled_y = mtb.base[1] + mtb.view.scroller.axis[1].offset;
                    if (FAILED(hr_bot) || scrolled_y <= 0 ||
                        im_peer_text_get_bounding_rects(mtree, mid, 27u, 29u, rbuf, 4u, &rcnt) != IM_PEER_OK || rcnt != 1u ||
                        im_peer_text_get_visible_range(mtree, mid, &mvs, &mve) != IM_PEER_OK || mve < 29u) {
                        fprintf(stderr, "Multiline ScrollIntoView(FALSE) hr=0x%08lx scroll_y=%lld rcnt=%u vis=[%u,%u)\n",
                                hr_bot, (long long)scrolled_y, rcnt, mvs, mve);
                        im_peer_remove(mtree, mid); im_text_box_destroy(&mtb); goto done;
                    }

                    /* on_text destroys a heap-allocated textbox during a commit; its memory goes when the call has returned */
                    im_text_box *dtb = (im_text_box *)malloc(sizeof(*dtb));
                    if (!dtb || !im_text_box_init(dtb, test_allocator(), NULL, &mpal)) {
                        free(dtb);
                        im_peer_remove(mtree, mid); im_text_box_destroy(&mtb); goto done;
                    }
                    bool destroyed_cb = false;
                    dtb->on_text = destroy_tb_in_cb;
                    dtb->ctx = &destroyed_cb;
                    const im_composition hi = { .phase = IM_COMPOSITION_COMMITTED, .utf8 = "hi", .len = 2u };
                    const bool hi_ok = im_text_box_compose(dtb, &hi, 0u);
                    free(dtb);
                    if (!hi_ok || !destroyed_cb) {
                        fprintf(stderr, "Composition destroy-in-callback failed: cb=%d\n", destroyed_cb);
                        im_peer_remove(mtree, mid); im_text_box_destroy(&mtb); goto done;
                    }

                    /* Peer event listeners destroying heap-allocated textbox during composition (TEXT_CHANGED and TEXT_SELECTION_CHANGED). */
                    const im_peer_event_kind peer_ev_targets[2] = {
                        IM_PEER_EVENT_TEXT_CHANGED,
                        IM_PEER_EVENT_TEXT_SELECTION_CHANGED
                    };
                    for (int pei = 0; pei < 2; pei++) {
                        im_text_box *ptb = (im_text_box *)malloc(sizeof(*ptb));
                        im_peer_id pid = IM_PEER_NONE;
                        if (!ptb || !im_text_box_init(ptb, test_allocator(), NULL, &mpal) ||
                            im_text_box_create_peer(ptb, mtree, f->root, &pid) != IM_PEER_OK) {
                            if (ptb) { im_text_box_destroy(ptb); free(ptb); }
                            im_peer_remove(mtree, mid); im_text_box_destroy(&mtb); goto done;
                        }
                        peer_destroy_tb_ctx pctx = { pid, ptb, peer_ev_targets[pei], false };
                        uint64_t plid = 0u;
                        if (im_peer_add_listener(mtree, destroy_tb_on_peer_ev, &pctx, &plid) != IM_PEER_OK) {
                            im_peer_remove(mtree, pid); im_text_box_destroy(ptb); free(ptb);
                            im_peer_remove(mtree, mid); im_text_box_destroy(&mtb); goto done;
                        }
                        const im_composition ok_done = { .phase = IM_COMPOSITION_COMMITTED, .utf8 = "ok", .len = 2u };
                        bool comp_ok = im_text_box_compose(ptb, &ok_done, 0u);
                        im_peer_remove_listener(mtree, plid);
                        if (pctx.fired) free(ptb);
                        if (!comp_ok || !pctx.fired) {
                            if (!pctx.fired) { im_peer_remove(mtree, pid); im_text_box_destroy(ptb); free(ptb); }
                            fprintf(stderr, "Composition destroy-in-peer-event[%d] failed: ok=%d fired=%d\n",
                                    pei, comp_ok, pctx.fired);
                            im_peer_remove(mtree, mid); im_text_box_destroy(&mtb); goto done;
                        }
                    }
                }
                IUIAutomationTextPattern2_Release(uni_tp);
                IUIAutomationElement_Release(el_uni);
                im_peer_remove(mtree, mid);
                im_text_box_destroy(&mtb);
            }
            IUIAutomationTextPattern2_Release(tb_tp2);
            IUIAutomationElement_Release(el_tb);
        }

        /* Dynamic password toggle on an ALREADY-HELD server ITextRangeProvider must immediately return E_ACCESSDENIED */
        {
            im_uia_bridge *b_tx = (im_uia_bridge *)f->win.state->uia_ctx;
            im_uia_provider *p_tx = im_uia_provider_create(b_tx, f->txt_rich, false);
            ITextProvider2 *stp2 = NULL;
            ITextRangeProvider *held = NULL;
            if (!p_tx || FAILED(IRawElementProviderSimple_QueryInterface(&p_tx->simple, &IID_ITextProvider2, (void **)&stp2)) ||
                FAILED(ITextProvider2_get_DocumentRange(stp2, &held)) || !held) {
                fprintf(stderr, "Direct QI ITextProvider2 / get_DocumentRange failed\n"); goto done;
            }
            SendMessageW(ctx->hwnd, WM_UIA_TEST_PW_TOGGLE, 1, 0);
            BSTR blocked_b = NULL;
            HRESULT hr_blk_txt = ITextRangeProvider_GetText(held, -1, &blocked_b);
            if (blocked_b) SysFreeString(blocked_b);
            VARIANT blocked_v; VariantInit(&blocked_v);
            HRESULT hr_blk_attr = ITextRangeProvider_GetAttributeValue(held, UIA_FontNameAttributeId, &blocked_v);
            VariantClear(&blocked_v);
            HRESULT hr_blk_sel = ITextRangeProvider_Select(held);
            ITextRangeProvider *blk_clone = NULL;
            HRESULT hr_blk_clone = ITextRangeProvider_Clone(held, &blk_clone);
            if (blk_clone) ITextRangeProvider_Release(blk_clone);
            SAFEARRAY *blk_rects = NULL;
            HRESULT hr_blk_rects = ITextRangeProvider_GetBoundingRectangles(held, &blk_rects);
            if (blk_rects) SafeArrayDestroy(blk_rects);
            IRawElementProviderSimple *blk_enc = NULL;
            HRESULT hr_blk_enc = ITextRangeProvider_GetEnclosingElement(held, &blk_enc);
            if (blk_enc) IRawElementProviderSimple_Release(blk_enc);
            HRESULT hr_blk_mv = ITextRangeProvider_MoveEndpointByRange(held, TextPatternRangeEndpoint_Start,
                                                                       held, TextPatternRangeEndpoint_Start);
            SendMessageW(ctx->hwnd, WM_UIA_TEST_PW_TOGGLE, 0, 0);
            ITextRangeProvider_Release(held);
            ITextProvider2_Release(stp2);
            IRawElementProviderSimple_Release(&p_tx->simple);
            if (hr_blk_txt != E_ACCESSDENIED || hr_blk_attr != E_ACCESSDENIED || hr_blk_sel != E_ACCESSDENIED ||
                hr_blk_clone != E_ACCESSDENIED || hr_blk_rects != E_ACCESSDENIED ||
                hr_blk_enc != E_ACCESSDENIED || hr_blk_mv != E_ACCESSDENIED) {
                fprintf(stderr, "Dynamic password toggle failed to block held range (txt=0x%08lx attr=0x%08lx sel=0x%08lx clone=0x%08lx rects=0x%08lx enc=0x%08lx mv=0x%08lx)\n",
                        (unsigned long)hr_blk_txt, (unsigned long)hr_blk_attr, (unsigned long)hr_blk_sel,
                        (unsigned long)hr_blk_clone, (unsigned long)hr_blk_rects,
                        (unsigned long)hr_blk_enc, (unsigned long)hr_blk_mv);
                goto done;
            }
        }

        IUIAutomationTextRange_Release(r1);
        IUIAutomationTextRange_Release(doc_r);
        IUIAutomationTextPattern2_Release(tp2);
        IUIAutomationElement_Release(el_rich);
    }

    /* 6. RangeValue pattern */
    IUIAutomationElement *el_rng = find_by_aid(uia, root, L"sld_range");
    IUIAutomationRangeValuePattern *rp = NULL;
    IUIAutomationElement_GetCurrentPatternAs(el_rng, UIA_RangeValuePatternId, &IID_IUIAutomationRangeValuePattern, (void **)&rp);
    hr = IUIAutomationRangeValuePattern_SetValue(rp, 75.0);
    if (FAILED(hr) || im_number_compare(f->range_val, im_number_make(75, 0))) { fprintf(stderr, "RangeValue SetValue failed\n"); goto done; }
    hr = IUIAutomationRangeValuePattern_SetValue(rp, 250.0);
    if (SUCCEEDED(hr) || im_number_compare(f->range_val, im_number_make(75, 0))) { fprintf(stderr, "RangeValue out-of-range not rejected\n"); goto done; }
    f->range_open = true;
    static const struct { double wanted; int64_t digits; int32_t power; } numbers[] = {
        {0.1, 1, -1}, {-1234567.891, -1234567891, -3}, {40000.0, 4, 4}, {1e-12, 1, -12}, {5e30, 5, 30}, {0.0, 0, 0}, {123456789012345.0, 123456789012345, 0},
        {1000000000000001.0, 1000000000000001, 0}, {-9007199254740991.0, -9007199254740991, 0}, {144115188075855872.0, 144115188075855872, 0}, {123456789.1234567, 1234567891234567, -7},
        {0.30000000000000004, 30000000000000004, -17}, {1.0 / 3.0, 3333333333333333, -16}, {8796093022208.5, 87960930222085, -1}, {9.999999999999999e39, 9999999999999999, 24}, {1e23, 1, 23}, {4.9e-20, 49, -21},
    };
    for (size_t i = 0; i < sizeof numbers / sizeof *numbers; i++) {
        double back = -1.0;
        hr = IUIAutomationRangeValuePattern_SetValue(rp, numbers[i].wanted);
        if (FAILED(hr) || im_number_compare(f->range_val, im_number_make(numbers[i].digits, numbers[i].power)) ||
            FAILED(IUIAutomationRangeValuePattern_get_CurrentValue(rp, &back)) || back != numbers[i].wanted) {
            fprintf(stderr, "RangeValue %.17g came as %lld e%d and went as %.17g\n", numbers[i].wanted, (long long)f->range_val.digits, (int)f->range_val.power, back);
            goto done;
        }
    }
    double least = 0.0, most = 0.0, nothing = 0.0;
    f->range_val = im_number_none();
    if (FAILED(IUIAutomationRangeValuePattern_get_CurrentMinimum(rp, &least)) || FAILED(IUIAutomationRangeValuePattern_get_CurrentMaximum(rp, &most)) ||
        FAILED(IUIAutomationRangeValuePattern_get_CurrentValue(rp, &nothing)) || least > -1.7e308 || most < 1.7e308 || nothing == nothing) {
        fprintf(stderr, "RangeValue without limits or a value: %g %g %g\n", least, most, nothing);
        goto done;
    }
    f->range_open = false;
    f->range_val = im_number_make(75, 0);
    IUIAutomationRangeValuePattern_Release(rp);
    IUIAutomationElement_Release(el_rng);

    /* 6b. The entries of a real NavigationView */
    {
        const int step = use_navigation(uia, root);
        if (step) { fprintf(stderr, "NavigationView: step %d of the client failed\n", step); goto done; }
    }

    /* 7. ExpandCollapse pattern */
    IUIAutomationElement *el_exp = find_by_aid(uia, root, L"cmb_expand");
    IUIAutomationExpandCollapsePattern *ep = NULL;
    IUIAutomationElement_GetCurrentPatternAs(el_exp, UIA_ExpandCollapsePatternId, &IID_IUIAutomationExpandCollapsePattern, (void **)&ep);
    IUIAutomationExpandCollapsePattern_Expand(ep);
    if (f->expand_state != IM_EXPAND_EXPANDED) { fprintf(stderr, "Expand failed\n"); goto done; }
    IUIAutomationExpandCollapsePattern_Collapse(ep);
    if (f->expand_state != IM_EXPAND_COLLAPSED) { fprintf(stderr, "Collapse failed\n"); goto done; }
    IUIAutomationExpandCollapsePattern_Release(ep);
    IUIAutomationElement_Release(el_exp);

    /* 8. Selection + SelectionItem + Scroll + ScrollItem */
    IUIAutomationElement *el_lst = find_by_aid(uia, root, L"lst_select");
    IUIAutomationElement *el_li1 = find_by_aid(uia, root, L"lst_item1");
    IUIAutomationSelectionItemPattern *sip = NULL;
    IUIAutomationElement_GetCurrentPatternAs(el_li1, UIA_SelectionItemPatternId, &IID_IUIAutomationSelectionItemPattern, (void **)&sip);
    IUIAutomationSelectionItemPattern_AddToSelection(sip);
    if (!f->sel1) { fprintf(stderr, "AddToSelection failed\n"); goto done; }
    IUIAutomationSelectionItemPattern_Release(sip);

    IUIAutomationScrollItemPattern *scip = NULL;
    IUIAutomationElement_GetCurrentPatternAs(el_li1, UIA_ScrollItemPatternId, &IID_IUIAutomationScrollItemPattern, (void **)&scip);
    IUIAutomationScrollItemPattern_ScrollIntoView(scip);
    if (!f->scrolled_into_view) { fprintf(stderr, "ScrollIntoView failed\n"); goto done; }
    IUIAutomationScrollItemPattern_Release(scip);

    IUIAutomationScrollPattern *scp = NULL;
    IUIAutomationElement_GetCurrentPatternAs(el_lst, UIA_ScrollPatternId, &IID_IUIAutomationScrollPattern, (void **)&scp);
    IUIAutomationScrollPattern_SetScrollPercent(scp, 50.0, UIA_ScrollPatternNoScroll);
    if (f->scroll_h != 50 * IM_ONE || f->scroll_v != 0) { fprintf(stderr, "SetScrollPercent NoScroll failed\n"); goto done; }
    IUIAutomationScrollPattern_Release(scp);

    IUIAutomationSelectionPattern *sp = NULL;
    IUIAutomationElement_GetCurrentPatternAs(el_lst, UIA_SelectionPatternId, &IID_IUIAutomationSelectionPattern, (void **)&sp);
    IUIAutomationElementArray *sel_arr = NULL;
    IUIAutomationSelectionPattern_GetCurrentSelection(sp, &sel_arr);
    int sel_len = 0;
    if (sel_arr) { IUIAutomationElementArray_get_Length(sel_arr, &sel_len); IUIAutomationElementArray_Release(sel_arr); }
    if (sel_len != 2) { fprintf(stderr, "GetCurrentSelection expected 2, got %d\n", sel_len); goto done; }
    IUIAutomationSelectionPattern_Release(sp);
    IUIAutomationElement_Release(el_li1);
    IUIAutomationElement_Release(el_lst);

    /* 9. Grid + GridItem + Table + TableItem */
    IUIAutomationElement *el_tbl = find_by_aid(uia, root, L"tbl_grid");
    IUIAutomationElement *el_cell = find_by_aid(uia, root, L"tbl_cell");
    IUIAutomationGridPattern *gp = NULL;
    IUIAutomationElement_GetCurrentPatternAs(el_tbl, UIA_GridPatternId, &IID_IUIAutomationGridPattern, (void **)&gp);
    int rows = 0, cols = 0;
    IUIAutomationGridPattern_get_CurrentRowCount(gp, &rows);
    IUIAutomationGridPattern_get_CurrentColumnCount(gp, &cols);
    if (rows != 2 || cols != 2) { fprintf(stderr, "Grid row/col count mismatch\n"); goto done; }
    IUIAutomationGridPattern_Release(gp);

    IUIAutomationTablePattern *tp = NULL;
    if (FAILED(IUIAutomationElement_GetCurrentPatternAs(el_tbl, UIA_TablePatternId, &IID_IUIAutomationTablePattern, (void **)&tp)) || !tp) {
        fprintf(stderr, "TablePattern missing\n"); goto done;
    }
    enum RowOrColumnMajor maj = RowOrColumnMajor_Indeterminate;
    IUIAutomationTablePattern_get_CurrentRowOrColumnMajor(tp, &maj);
    if (maj != RowOrColumnMajor_RowMajor) { fprintf(stderr, "Table RowOrColumnMajor mismatch\n"); goto done; }
    IUIAutomationElementArray *thdrs = NULL;
    int thlen = 0;
    IUIAutomationTablePattern_GetCurrentRowHeaders(tp, &thdrs);
    if (thdrs) { IUIAutomationElementArray_get_Length(thdrs, &thlen); IUIAutomationElementArray_Release(thdrs); }
    if (thlen != 1) { fprintf(stderr, "Table row headers expected 1, got %d\n", thlen); goto done; }
    thdrs = NULL; thlen = 0;
    IUIAutomationTablePattern_GetCurrentColumnHeaders(tp, &thdrs);
    if (thdrs) { IUIAutomationElementArray_get_Length(thdrs, &thlen); IUIAutomationElementArray_Release(thdrs); }
    if (thlen != 1) { fprintf(stderr, "Table col headers expected 1, got %d\n", thlen); goto done; }
    IUIAutomationTablePattern_Release(tp);

    IUIAutomationGridItemPattern *gip = NULL;
    IUIAutomationElement_GetCurrentPatternAs(el_cell, UIA_GridItemPatternId, &IID_IUIAutomationGridItemPattern, (void **)&gip);
    int cr = -1, cc = -1;
    IUIAutomationGridItemPattern_get_CurrentRow(gip, &cr);
    IUIAutomationGridItemPattern_get_CurrentColumn(gip, &cc);
    if (cr != 1 || cc != 1) { fprintf(stderr, "GridItem row/col mismatch\n"); goto done; }
    IUIAutomationGridItemPattern_Release(gip);

    IUIAutomationTableItemPattern *tip = NULL;
    IUIAutomationElement_GetCurrentPatternAs(el_cell, UIA_TableItemPatternId, &IID_IUIAutomationTableItemPattern, (void **)&tip);
    IUIAutomationElementArray *hdrs = NULL;
    int hlen = 0;
    IUIAutomationTableItemPattern_GetCurrentRowHeaderItems(tip, &hdrs);
    if (hdrs) { IUIAutomationElementArray_get_Length(hdrs, &hlen); IUIAutomationElementArray_Release(hdrs); }
    if (hlen != 1) { fprintf(stderr, "TableItem row headers expected 1, got %d\n", hlen); goto done; }
    hdrs = NULL; hlen = 0;
    IUIAutomationTableItemPattern_GetCurrentColumnHeaderItems(tip, &hdrs);
    if (hdrs) { IUIAutomationElementArray_get_Length(hdrs, &hlen); IUIAutomationElementArray_Release(hdrs); }
    if (hlen != 1) { fprintf(stderr, "TableItem col headers expected 1, got %d\n", hlen); goto done; }
    IUIAutomationTableItemPattern_Release(tip);
    IUIAutomationElement_Release(el_cell);
    IUIAutomationElement_Release(el_tbl);

    /* 10. ItemContainer + VirtualizedItem on real ListView (FindItemByProperty(NULL, 0, VT_EMPTY) enumeration!) */
    IUIAutomationElement *el_lv = find_by_aid(uia, root, L"lv_peer");
    IUIAutomationItemContainerPattern *icp = NULL;
    if (!el_lv || FAILED(IUIAutomationElement_GetCurrentPatternAs(el_lv, UIA_ItemContainerPatternId, &IID_IUIAutomationItemContainerPattern, (void **)&icp)) || !icp) {
        fprintf(stderr, "ItemContainerPattern missing on ListView\n"); goto done;
    }
    VARIANT empty_v; VariantInit(&empty_v);
    IUIAutomationElement *cur = NULL;
    int enum_count = 0;
    bool exhausted_cleanly = false;
    bool realized_row2 = false;
    static const wchar_t *k_expected_rows[3] = { L"Row 0", L"Row 1", L"Row 2" };
    for (int step = 0; step < 6; step++) {
        IUIAutomationElement *next = NULL;
        hr = IUIAutomationItemContainerPattern_FindItemByProperty(icp, cur, 0, empty_v, &next);
        if (cur) IUIAutomationElement_Release(cur);
        if (FAILED(hr)) { fprintf(stderr, "ItemContainer FindItemByProperty failed hr=0x%08lx\n", (unsigned long)hr); goto done; }
        if (!next) { exhausted_cleanly = true; break; }
        if (enum_count < 3) {
            BSTR rn = NULL;
            IUIAutomationElement_get_CurrentName(next, &rn);
            if (!rn || wcscmp(rn, k_expected_rows[enum_count]) != 0) {
                fprintf(stderr, "ItemContainer row %d name mismatch\n", enum_count);
                if (rn) SysFreeString(rn);
                IUIAutomationElement_Release(next);
                goto done;
            }
            SysFreeString(rn);
        }
        enum_count++;
        if (enum_count == 3) {
            /* Row 2 is unrealized: require VirtualizedItem::Realize to succeed! */
            IUIAutomationVirtualizedItemPattern *vip = NULL;
            if (FAILED(IUIAutomationElement_GetCurrentPatternAs(next, UIA_VirtualizedItemPatternId, &IID_IUIAutomationVirtualizedItemPattern, (void **)&vip)) || !vip) {
                fprintf(stderr, "VirtualizedItemPattern missing on unrealized Row 2\n");
                IUIAutomationElement_Release(next);
                goto done;
            }
            hr = IUIAutomationVirtualizedItemPattern_Realize(vip);
            IUIAutomationVirtualizedItemPattern_Release(vip);
            if (FAILED(hr)) {
                fprintf(stderr, "VirtualizedItem::Realize failed hr=0x%08lx\n", (unsigned long)hr);
                IUIAutomationElement_Release(next);
                goto done;
            }
            realized_row2 = true;
        }
        cur = next;
    }
    if (enum_count != 3 || !exhausted_cleanly || !realized_row2) {
        fprintf(stderr, "ItemContainer enumeration failed: count=%d exhausted=%d realized=%d\n",
                enum_count, (int)exhausted_cleanly, (int)realized_row2);
        goto done;
    }
    IUIAutomationItemContainerPattern_Release(icp);
    IUIAutomationElement_Release(el_lv);

    /* 11. Drag + DropTarget */
    IUIAutomationElement *el_drag = find_by_aid(uia, root, L"drag_src");
    IUIAutomationElement *el_drop = find_by_aid(uia, root, L"drop_tgt");
    IUIAutomationDragPattern *dp = NULL;
    if (!el_drag || FAILED(IUIAutomationElement_GetCurrentPatternAs(el_drag, UIA_DragPatternId, &IID_IUIAutomationDragPattern, (void **)&dp)) || !dp) {
        fprintf(stderr, "DragPattern missing\n"); goto done;
    }
    BOOL grabbed = FALSE;
    IUIAutomationDragPattern_get_CurrentIsGrabbed(dp, &grabbed);
    if (!grabbed) { fprintf(stderr, "Drag.IsGrabbed not TRUE\n"); goto done; }
    SAFEARRAY *effs = NULL;
    IUIAutomationDragPattern_get_CurrentDropEffects(dp, &effs);
    if (!effs) { fprintf(stderr, "Drag.DropEffects NULL\n"); goto done; }
    SafeArrayDestroy(effs);
    IUIAutomationElementArray *gitems = NULL;
    IUIAutomationDragPattern_GetCurrentGrabbedItems(dp, &gitems);
    int glen = 0;
    if (gitems) { IUIAutomationElementArray_get_Length(gitems, &glen); IUIAutomationElementArray_Release(gitems); }
    if (glen != 1) { fprintf(stderr, "Drag.GetGrabbedItems expected 1, got %d\n", glen); goto done; }
    IUIAutomationDragPattern_Release(dp);
    IUIAutomationElement_Release(el_drag);

    IUIAutomationDropTargetPattern *dtp = NULL;
    if (!el_drop || FAILED(IUIAutomationElement_GetCurrentPatternAs(el_drop, UIA_DropTargetPatternId, &IID_IUIAutomationDropTargetPattern, (void **)&dtp)) || !dtp) {
        fprintf(stderr, "DropTargetPattern missing\n"); goto done;
    }
    SAFEARRAY *dteffs = NULL;
    IUIAutomationDropTargetPattern_get_CurrentDropTargetEffects(dtp, &dteffs);
    if (!dteffs) { fprintf(stderr, "DropTarget.DropTargetEffects NULL\n"); goto done; }
    SafeArrayDestroy(dteffs);
    IUIAutomationDropTargetPattern_Release(dtp);
    IUIAutomationElement_Release(el_drop);

    /* 12. Events: Property (bounds, descendant enabled on flag & reparent, password silence), Structure, Focus */
    ev_counts evc;
    memset(&evc, 0, sizeof(evc));
    evc.prop_iface.lpVtbl = &g_ev_prop_vtbl;
    evc.struct_iface.lpVtbl = &g_ev_struct_vtbl;
    evc.focus_iface.lpVtbl = &g_ev_focus_vtbl;
    evc.auto_ev_iface.lpVtbl = &g_ev_auto_vtbl;
    evc.notify_iface.lpVtbl = &g_ev_notify_vtbl;
    evc.text_edit_iface.lpVtbl = &g_ev_text_edit_vtbl;
    evc.refcount = 1;

    PROPERTYID prop_ids[5] = {
        UIA_BoundingRectanglePropertyId, UIA_IsEnabledPropertyId,
        UIA_ValueValuePropertyId, UIA_HasKeyboardFocusPropertyId,
        UIA_IsOffscreenPropertyId
    };
    SAFEARRAY *psa = SafeArrayCreateVector(VT_I4, 0, 5);
    for (LONG i = 0; i < 5; i++) SafeArrayPutElement(psa, &i, &prop_ids[i]);
    IUIAutomation_AddPropertyChangedEventHandler(uia, root, TreeScope_Subtree, NULL, &evc.prop_iface, psa);
    SafeArrayDestroy(psa);
    IUIAutomation_AddStructureChangedEventHandler(uia, root, TreeScope_Subtree, NULL, &evc.struct_iface);
    if (FAILED(IUIAutomation_AddFocusChangedEventHandler(uia, NULL, &evc.focus_iface))) {
        fprintf(stderr, "AddFocusChangedEventHandler failed\n"); goto done;
    }
    if (FAILED(IUIAutomation_AddAutomationEventHandler(uia, UIA_Invoke_InvokedEventId, root, TreeScope_Subtree, NULL, &evc.auto_ev_iface))) {
        fprintf(stderr, "AddAutomationEventHandler(Invoke) failed\n"); goto done;
    }
    if (FAILED(IUIAutomation_AddAutomationEventHandler(uia, UIA_Text_TextChangedEventId, root, TreeScope_Subtree, NULL, &evc.auto_ev_iface))) {
        fprintf(stderr, "AddAutomationEventHandler(TextChanged) failed\n"); goto done;
    }
    if (FAILED(IUIAutomation_AddAutomationEventHandler(uia, UIA_Text_TextSelectionChangedEventId, root, TreeScope_Subtree, NULL, &evc.auto_ev_iface))) {
        fprintf(stderr, "AddAutomationEventHandler(TextSelectionChanged) failed\n"); goto done;
    }
    IUIAutomation3 *uia3 = NULL;
    if (FAILED(IUIAutomation_QueryInterface(uia, &IID_IUIAutomation3, (void **)&uia3)) || !uia3) {
        fprintf(stderr, "IUIAutomation3 unavailable for TextEditTextChangedEventHandler\n"); goto done;
    }
    if (FAILED(IUIAutomation3_AddTextEditTextChangedEventHandler(uia3, root, TreeScope_Subtree, TextEditChangeType_AutoCorrect, NULL, &evc.text_edit_iface)) ||
        FAILED(IUIAutomation3_AddTextEditTextChangedEventHandler(uia3, root, TreeScope_Subtree, TextEditChangeType_Composition, NULL, &evc.text_edit_iface)) ||
        FAILED(IUIAutomation3_AddTextEditTextChangedEventHandler(uia3, root, TreeScope_Subtree, TextEditChangeType_CompositionFinalized, NULL, &evc.text_edit_iface)) ||
        FAILED(IUIAutomation3_AddTextEditTextChangedEventHandler(uia3, root, TreeScope_Subtree, TextEditChangeType_AutoComplete, NULL, &evc.text_edit_iface))) {
        IUIAutomation3_Release(uia3);
        fprintf(stderr, "AddTextEditTextChangedEventHandler failed\n"); goto done;
    }
    IUIAutomation5 *uia5 = NULL;
    if (FAILED(IUIAutomation_QueryInterface(uia, &IID_IUIAutomation5, (void **)&uia5)) || !uia5) {
        fprintf(stderr, "IUIAutomation5 unavailable for NotificationEventHandler\n"); goto done;
    }
    if (FAILED(IUIAutomation5_AddNotificationEventHandler(uia5, root, TreeScope_Subtree, NULL, &evc.notify_iface))) {
        IUIAutomation5_Release(uia5);
        fprintf(stderr, "AddNotificationEventHandler failed\n"); goto done;
    }

    /* Trigger mutations on UI thread (including unchanged-state no-ops to prove silence!) */
#ifdef IM_UIA_TEST_HOOKS
    int32_t focus_ev_before = im_uia_test_get_focus_event_count();
    int32_t text_chg_before = im_uia_test_get_text_changed_count();
    int32_t text_sel_before = im_uia_test_get_text_sel_changed_count();
    int32_t text_edit_before = im_uia_test_get_text_edit_count();
#endif
    SendMessageW(ctx->hwnd, WM_UIA_TEST_MUTATE, 0, 0);
    bool fg_owned = (GetForegroundWindow() == ctx->hwnd);
    for (int i = 0; i < 40; i++) {
        if (evc.prop_bounds_hits >= 1 && evc.prop_bounds_valid >= 1 && evc.prop_enabled_hits >= 2 &&
            evc.prop_offscreen_hits >= 4 && evc.struct_added_hits >= 3 &&
            evc.struct_removed_hits >= 3 && evc.struct_removed_rtid_ok >= 3 &&
            evc.prop_has_focus_hits >= 2 && evc.invoke_event_hits >= 1 &&
            evc.text_changed_hits >= 8 && evc.text_sel_hits >= 5 &&
            evc.text_edit_hits >= 6 && evc.text_edit_seen_mask == 15 &&
            (!fg_owned || evc.focus_event_hits >= 1) && evc.notify_payload_ok >= 1) break;
        Sleep(25);
    }
    Sleep(50); /* allow any spurious duplicate events to surface before exact assertions */
    IUIAutomation_RemoveAllEventHandlers(uia);
    IUIAutomation5_Release(uia5);
    IUIAutomation3_Release(uia3);

    if (evc.prop_bounds_hits != 1 || evc.prop_bounds_valid != 1) {
        fprintf(stderr, "BoundingRectangle expected exact 1/1, got %ld/%ld\n", evc.prop_bounds_hits, evc.prop_bounds_valid); goto done;
    }
    if (evc.prop_enabled_hits != 2) { fprintf(stderr, "Descendant IsEnabled expected exact 2, got %ld\n", evc.prop_enabled_hits); goto done; }
    if (evc.prop_offscreen_hits != 4) {
        /* parent_a + child_reparent each toggle OFFSCREEN true->false = 4 transitions (and unchanged no-op emits 0). */
        fprintf(stderr, "IsOffscreen expected exact 4, got %ld\n", evc.prop_offscreen_hits); goto done;
    }
    if (evc.prop_password_leaked != 0) { fprintf(stderr, "Password plaintext leaked in property event!\n"); goto done; }
    /* 2 reparents (parent_a->parent_b->parent_a) + 1 transient create/remove = exact 3 added, 3 removed, 3 RTIDs. */
    if (evc.struct_added_hits != 3 || evc.struct_removed_hits != 3 || evc.struct_removed_rtid_ok != 3) {
        fprintf(stderr, "StructureChanged expected exact 3/3/3, got %ld/%ld/%ld\n",
                evc.struct_added_hits, evc.struct_removed_hits, evc.struct_removed_rtid_ok); goto done;
    }
    /* Exact client receipt of UiaRaiseAutomationEvent (Invoke_Invoked) on every desktop. */
    if (evc.invoke_event_hits != 1) {
        fprintf(stderr, "Client Invoke_Invoked automation event expected exact 1, got %ld\n", evc.invoke_event_hits); goto done;
    }
    /* Separate exact assertions: 2 HasKeyboardFocus property transitions (T->F, F->T) AND exact 1 FocusChanged event!
       On an active input desktop (GetForegroundWindow() == hwnd), Windows delivers global FocusChanged to the client;
       on a non-input private desktop (GetForegroundWindow() == NULL), Windows suppresses global FocusChanged delivery
       even when UiaRaiseAutomationEvent(FocusChanged) succeeds with S_OK. */
    if (evc.prop_has_focus_hits != 2) {
        fprintf(stderr, "HasKeyboardFocus property expected exact 2, got %ld\n", evc.prop_has_focus_hits); goto done;
    }
    if (fg_owned) {
        /* Foreground desktop delivers our im_peer_set_focus event (plus optional initial HWND activation focus). */
        if (evc.focus_event_hits < 1 || evc.focus_event_hits > 2) {
            fprintf(stderr, "Client FocusChanged event expected 1..2 on foreground desktop, got %ld\n", evc.focus_event_hits); goto done;
        }
    } else if (evc.focus_event_hits > 1) {
        fprintf(stderr, "Duplicate client FocusChanged event: %ld\n", evc.focus_event_hits); goto done;
    }
#ifdef IM_UIA_TEST_HOOKS
    if ((im_uia_test_get_focus_event_count() - focus_ev_before) != 1) {
        fprintf(stderr, "UiaRaiseAutomationEvent(FocusChanged) expected exact 1, got %d\n",
                im_uia_test_get_focus_event_count() - focus_ev_before); goto done;
    }
    if ((im_uia_test_get_text_changed_count() - text_chg_before) != 8) {
        fprintf(stderr, "TextChanged expected exact 8 (5 rich + 3 real textbox, password suppressed), got %d\n",
                im_uia_test_get_text_changed_count() - text_chg_before); goto done;
    }
    if ((im_uia_test_get_text_sel_changed_count() - text_sel_before) != 4) {
        fprintf(stderr, "TextSelectionChanged expected exact 4 (1 rich + 3 real textbox, password suppressed), got %d\n",
                im_uia_test_get_text_sel_changed_count() - text_sel_before); goto done;
    }
    if ((im_uia_test_get_text_edit_count() - text_edit_before) != 6 ||
        im_uia_test_get_last_text_edit_kind() != (int32_t)IM_PEER_TEXT_EDIT_COMPOSITION_FINALIZED ||
        im_uia_test_get_last_text_edit_len() != 4) {
        fprintf(stderr, "TextEdit expected exact 6, got count=%d (last kind=%d len=%d) client hits=%ld mask=%ld ok=%ld leak=%ld tc=%ld ts=%ld\n",
                im_uia_test_get_text_edit_count() - text_edit_before,
                im_uia_test_get_last_text_edit_kind(), im_uia_test_get_last_text_edit_len(),
                evc.text_edit_hits, evc.text_edit_seen_mask, evc.text_edit_payload_ok, evc.text_edit_pw_leaked,
                evc.text_changed_hits, evc.text_sel_hits); goto done;
    }
#endif
    if (evc.text_changed_hits != 8 || evc.text_sel_hits != 4) {
        fprintf(stderr, "Client Text events expected 8/4, got %ld/%ld\n",
                evc.text_changed_hits, evc.text_sel_hits); goto done;
    }
    if (evc.text_edit_hits != 6 || evc.text_edit_seen_mask != 15 || evc.text_edit_payload_ok != 6 || evc.text_edit_pw_leaked != 0) {
        fprintf(stderr, "Client TextEdit events expected hits=6 mask=15 ok=6 leak=0, got hits=%ld mask=%ld ok=%ld leak=%ld\n",
                evc.text_edit_hits, evc.text_edit_seen_mask, evc.text_edit_payload_ok, evc.text_edit_pw_leaked); goto done;
    }
    if (evc.notify_client_hits != 1 || evc.notify_payload_ok != 1) {
        fprintf(stderr, "Client Notification expected exact 1/1, got %ld/%ld\n", evc.notify_client_hits, evc.notify_payload_ok); goto done;
    }

    /* Verify im_win_host_init + im_host_announce delivers a live UIA notification on the bound window. */
    {
        IUIAutomation5 *uia5_ann = NULL;
        if (FAILED(IUIAutomation_QueryInterface(uia, &IID_IUIAutomation5, (void **)&uia5_ann)) || !uia5_ann) {
            fprintf(stderr, "IUIAutomation5 unavailable for host announce check\n"); goto done;
        }
        announce_notify_handler *ann_att = announce_handler_create(L"Copied");
        if (!ann_att) {
            IUIAutomation5_Release(uia5_ann);
            fprintf(stderr, "OOM allocating attached announce handler\n"); goto done;
        }
        if (FAILED(IUIAutomation5_AddNotificationEventHandler(uia5_ann, root, TreeScope_Subtree, NULL, &ann_att->iface))) {
            ann_not_release(&ann_att->iface);
            IUIAutomation5_Release(uia5_ann);
            fprintf(stderr, "AddNotificationEventHandler failed for host announce check\n"); goto done;
        }
        LRESULT ann_rc = SendMessageW(ctx->hwnd, WM_UIA_TEST_ANNOUNCE, 0, 0);
        for (int i = 0; i < 40 && ann_att->matched_ok < 1; i++) Sleep(25);
        Sleep(25);
        IUIAutomation_RemoveAllEventHandlers(uia);
        LONG att_total = ann_att->total_hits;
        LONG att_ok = ann_att->matched_ok;
        ann_not_release(&ann_att->iface);
        if (ann_rc != (LRESULT)IM_HOST_OK || att_total != 1 || att_ok != 1) {
            IUIAutomation5_Release(uia5_ann);
            fprintf(stderr, "Host announce notification expected rc=0 1/1, got rc=%ld %ld/%ld\n", (long)ann_rc, att_total, att_ok); goto done;
        }
        /* Also verify fallback IRawElementProviderSimple delivery on a plain window without im_uia_attach. */
        HWND plain_hwnd = (HWND)SendMessageW(ctx->hwnd, WM_UIA_TEST_ANNOUNCE, 1, 0);
        if (!plain_hwnd) {
            IUIAutomation5_Release(uia5_ann);
            fprintf(stderr, "Plain announce window open failed\n"); goto done;
        }
        IUIAutomationElement *plain_el = NULL;
        HRESULT hr_plain = IUIAutomation_ElementFromHandle(uia, plain_hwnd, &plain_el);
        if (FAILED(hr_plain) || !plain_el) {
            SendMessageW(ctx->hwnd, WM_UIA_TEST_ANNOUNCE, 3, 0);
            IUIAutomation5_Release(uia5_ann);
            fprintf(stderr, "ElementFromHandle failed for plain announce window: 0x%08lx\n", (unsigned long)hr_plain); goto done;
        }
        announce_notify_handler *ann_plain = announce_handler_create(L"Pasted");
        if (!ann_plain) {
            IUIAutomationElement_Release(plain_el);
            SendMessageW(ctx->hwnd, WM_UIA_TEST_ANNOUNCE, 3, 0);
            IUIAutomation5_Release(uia5_ann);
            fprintf(stderr, "OOM allocating plain announce handler\n"); goto done;
        }
        if (FAILED(IUIAutomation5_AddNotificationEventHandler(uia5_ann, plain_el, TreeScope_Subtree, NULL, &ann_plain->iface))) {
            ann_not_release(&ann_plain->iface);
            IUIAutomationElement_Release(plain_el);
            SendMessageW(ctx->hwnd, WM_UIA_TEST_ANNOUNCE, 3, 0);
            IUIAutomation5_Release(uia5_ann);
            fprintf(stderr, "AddNotificationEventHandler failed for plain announce window\n"); goto done;
        }
        LRESULT plain_rc = SendMessageW(ctx->hwnd, WM_UIA_TEST_ANNOUNCE, 2, 0);
        for (int i = 0; i < 40 && ann_plain->matched_ok < 1; i++) Sleep(25);
        Sleep(25);
        IUIAutomation_RemoveAllEventHandlers(uia);
        LONG plain_total = ann_plain->total_hits;
        LONG plain_ok = ann_plain->matched_ok;
        ann_not_release(&ann_plain->iface);
        IUIAutomationElement_Release(plain_el);
        SendMessageW(ctx->hwnd, WM_UIA_TEST_ANNOUNCE, 3, 0);
        IUIAutomation5_Release(uia5_ann);
        if (plain_rc != (LRESULT)IM_HOST_OK || plain_total != 1 || plain_ok != 1) {
            fprintf(stderr, "Plain host announce fallback notification expected rc=0 1/1, got rc=%ld %ld/%ld\n", (long)plain_rc, plain_total, plain_ok); goto done;
        }
    }

    /* Reentrant root replacement inside hit-test callback must not return the successor root. */
    {
        SendMessageW(ctx->hwnd, WM_UIA_TEST_HIT_SETUP, 0, 0);
        POINT cl_pt = { 10, 10 };
        ClientToScreen(ctx->hwnd, &cl_pt);
        InterlockedExchange(&ctx->f->hit_cb_mode5_ran, 0);
        InterlockedExchange(&ctx->f->hit_cb_mode, 5);
        IUIAutomationElement *reent_el = NULL;
        HRESULT hr_reent = IUIAutomation_ElementFromPoint(uia, cl_pt, &reent_el);
        if (SUCCEEDED(hr_reent) && reent_el) {
            BSTR reent_aid = NULL;
            IUIAutomationElement_get_CurrentAutomationId(reent_el, &reent_aid);
            IUIAutomationElement_Release(reent_el);
            if (reent_aid && (wcscmp(reent_aid, L"replacement_root") == 0 || wcscmp(reent_aid, L"replacement_child") == 0)) {
                fprintf(stderr, "ElementFromPoint returned successor peer after reentrant root removal: %ls\n", reent_aid);
                SysFreeString(reent_aid);
                goto done;
            }
            if (reent_aid) SysFreeString(reent_aid);
        }
        if (InterlockedCompareExchange(&ctx->f->hit_cb_mode5_ran, 0, 0) != 1) {
            fprintf(stderr, "ElementFromPoint mode 5 callback did not run\n"); goto done;
        }
        InterlockedExchange(&ctx->f->hit_cb_mode, 0);
    }

    /* Synchronous cross-thread WM_CLOSE while retaining root element, verifying post-close failure HRESULT */
    if (ctx->hwnd) {
        SendMessageW(ctx->hwnd, WM_CLOSE, 0, 0);
        ctx->hwnd = NULL;
    }
    BSTR dead_name = NULL;
    HRESULT hr_dead = IUIAutomationElement_get_CurrentName(root, &dead_name);
    if (dead_name) SysFreeString(dead_name);
    if (SUCCEEDED(hr_dead)) {
        fprintf(stderr, "Retained root element unexpectedly succeeded after synchronous WM_CLOSE\n");
        goto done;
    }
    ctx->rc = 0;
done:
    if (ctx->hwnd) SendMessageW(ctx->hwnd, WM_CLOSE, 0, 0);
    if (ctx->ui_tid) PostThreadMessageW(ctx->ui_tid, WM_QUIT, 0, 0);
    if (root) IUIAutomationElement_Release(root);
    if (uia) IUIAutomation_Release(uia);
    CoUninitialize();
    return (DWORD)ctx->rc;
}

static LRESULT CALLBACK mutate_subclass_proc(HWND hwnd, UINT msg, WPARAM wParam, LPARAM lParam, WNDPROC orig, uia_fixture *f) {
    if (msg == WM_UIA_TEST_STALL) {
        if (f && f->stall_started_event) SetEvent(f->stall_started_event);
        Sleep((DWORD)wParam);
        return 0;
    }
    if (msg == WM_UIA_TEST_SETDPI && f && f->win.state) {
        f->win.state->current_dpi = (uint32_t)wParam;
        return 0;
    }
    if (msg == WM_UIA_TEST_PW_TOGGLE && f && f->tree) {
        uint32_t flags = TEST_PEER_STATE_DEFAULT | IM_PEER_STATE_KEYBOARD_FOCUSABLE |
                         (wParam ? IM_PEER_STATE_PASSWORD : 0u);
        im_peer_set_state_flags(f->tree, f->txt_rich, flags);
        return 0;
    }
    if (msg == WM_UIA_TEST_COMP_TOGGLE && f) {
        f->text_comp_active = (wParam != 0);
        f->text_comp_start = 6u;
        f->text_comp_end = 10u;
        f->text_target_start = 6u;
        f->text_target_end = 8u;
        return 0;
    }
    if (msg == WM_UIA_TEST_HIT_SETUP && f && f->tree) {
        if (wParam == 0) {
            im_peer_desc hd = {0};
            hd.role = IM_ROLE_BUTTON; hd.explicit_name = "Removed Hit"; hd.automation_id = "hit_removed";
            hd.state_flags = TEST_PEER_STATE_DEFAULT;
            hd.bounds = (im_rect){ 0, 0, 40 * IM_ONE, 40 * IM_ONE };
            f->hit_removed_id = make_peer(f->tree, f->root, &hd);
            if (f->hit_removed_id != IM_PEER_NONE) im_peer_remove(f->tree, f->hit_removed_id);
            hd.explicit_name = "Offscreen Hit"; hd.automation_id = "hit_offscreen";
            hd.state_flags = TEST_PEER_STATE_DEFAULT | IM_PEER_STATE_OFFSCREEN;
            f->hit_offscreen_id = make_peer(f->tree, f->root, &hd);
            im_uia_set_hit_test_callback(&f->win, fixture_hit_cb, f);
        } else {
            im_uia_set_hit_test_callback(&f->win, NULL, NULL);
            if (f->hit_offscreen_id != IM_PEER_NONE) {
                im_peer_remove(f->tree, f->hit_offscreen_id);
                f->hit_offscreen_id = IM_PEER_NONE;
            }
        }
        return 0;
    }
    if (msg == WM_UIA_TEST_ANNOUNCE && f) {
        if (wParam == 0) {
            im_host h;
            im_win_host_init(&h, &f->win);
            return (LRESULT)im_host_announce(&h, "Copied");
        }
        if (wParam == 1) {
            memset(&f->plain_win, 0, sizeof(f->plain_win));
            f->plain_win.title = L"PlainAnnounce";
            f->plain_win.width = 200;
            f->plain_win.height = 120;
            f->plain_win.paint = dummy_paint;
            if (!im_window_open(&f->plain_win, false)) return 0;
            return (LRESULT)(f->plain_win.state ? f->plain_win.state->native : NULL);
        }
        if (wParam == 2) {
            im_host h;
            im_win_host_init(&h, &f->plain_win);
            return (LRESULT)im_host_announce(&h, "Pasted");
        }
        if (wParam == 3) {
            im_window_close(&f->plain_win);
            return 0;
        }
        return 0;
    }
    if (msg == WM_UIA_TEST_MUTATE && f && f->tree) {
        /* Bounds change + unchanged bounds no-op (must emit exactly 1 event) */
        im_rect moved = { 24 * IM_ONE, 24 * IM_ONE, 150 * IM_ONE, 64 * IM_ONE };
        im_peer_set_bounds(f->tree, f->btn_invoke, moved);
        im_peer_set_bounds(f->tree, f->btn_invoke, moved);
        /* Reparent child from enabled parent_a -> disabled parent_b, then back -> 2 descendant IsEnabled transitions */
        im_peer_reparent(f->tree, f->child_reparent, f->parent_b);
        im_peer_reparent(f->tree, f->child_reparent, f->parent_a);
        /* Ancestor OFFSCREEN flag toggle + unchanged no-op -> exact 4 transitions */
        im_peer_set_state_flags(f->tree, f->parent_a, TEST_PEER_STATE_DEFAULT | IM_PEER_STATE_OFFSCREEN);
        im_peer_set_state_flags(f->tree, f->parent_a, TEST_PEER_STATE_DEFAULT | IM_PEER_STATE_OFFSCREEN);
        im_peer_set_state_flags(f->tree, f->parent_a, TEST_PEER_STATE_DEFAULT);
        /* Password value change (must not leak plaintext!) */
        cb_value_set(f->tree, f->txt_password, f, "NewSecret99!", 12);
        /* Text / TextEdit events: typed + composition + finalized on rich peer, plus suppressed password events */
        {
            im_peer_event tev = {0};
            tev.kind = IM_PEER_EVENT_TEXT_CHANGED;
            tev.peer = f->txt_rich;
            tev.new_text = "a"; tev.new_text_len = 1u;
            tev.text_edit_kind = IM_PEER_TEXT_EDIT_NONE;
            im_peer_raise_event(f->tree, &tev);
            tev.new_text = "ok"; tev.new_text_len = 2u;
            tev.text_edit_kind = IM_PEER_TEXT_EDIT_AUTOCORRECT;
            im_peer_raise_event(f->tree, &tev);
            tev.new_text = "ka"; tev.new_text_len = 2u;
            tev.text_edit_kind = IM_PEER_TEXT_EDIT_COMPOSITION;
            im_peer_raise_event(f->tree, &tev);
            tev.new_text = "fin"; tev.new_text_len = 3u;
            tev.text_edit_kind = IM_PEER_TEXT_EDIT_COMPOSITION_FINALIZED;
            im_peer_raise_event(f->tree, &tev);
            tev.new_text = "cmp"; tev.new_text_len = 3u;
            tev.text_edit_kind = IM_PEER_TEXT_EDIT_AUTOCOMPLETE;
            im_peer_raise_event(f->tree, &tev);
            tev.kind = IM_PEER_EVENT_TEXT_SELECTION_CHANGED;
            im_peer_raise_event(f->tree, &tev);
            /* Real im_text_box edit, composition, finalize, and keyboard Shift+Left selection notification */
            im_text_box_set_text(&f->tb, "Edited textbox", 14u, 100u);
            {
                const im_composition ime = { .phase = IM_COMPOSITION_SHOWN, .utf8 = "ime", .len = 3u, .caret = 3u };
                const im_composition ime_done = { .phase = IM_COMPOSITION_COMMITTED, .utf8 = "IME!", .len = 4u };
                im_text_box_compose(&f->tb, &ime, 110u);
                im_text_box_compose(&f->tb, &ime_done, 120u);
            }
            {
                im_input_event kev = {0};
                kev.kind = IM_INPUT_KEY_DOWN;
                kev.key = IM_VK_LEFT;
                kev.mods = IM_INPUT_MOD_SHIFT;
                bool rep = false;
                im_rect tbr = { 20 * IM_ONE, 465 * IM_ONE, 420 * IM_ONE, 495 * IM_ONE };
                (void)im_text_box_on_event(&f->tb, &kev, tbr, IM_ONE, NULL, 130u, &rep);
            }
            /* Suppressed password text (nonzero TextEdit category!) + selection events */
            tev.kind = IM_PEER_EVENT_TEXT_CHANGED;
            tev.peer = f->txt_password;
            tev.new_text = "Secret"; tev.new_text_len = 6u;
            tev.text_edit_kind = IM_PEER_TEXT_EDIT_COMPOSITION;
            im_peer_raise_event(f->tree, &tev);
            tev.kind = IM_PEER_EVENT_TEXT_SELECTION_CHANGED;
            im_peer_raise_event(f->tree, &tev);
        }
        /* Structure add + remove */
        im_peer_desc td = {0};
        td.role = IM_ROLE_TEXT; td.explicit_name = "Transient"; td.state_flags = TEST_PEER_STATE_DEFAULT;
        im_peer_id tmp = make_peer(f->tree, f->root, &td);
        im_peer_remove(f->tree, tmp);
        /* Invoke automation event + Focus + Notification */
        im_peer_event iev = {0};
        iev.kind = IM_PEER_EVENT_INVOKE;
        iev.peer = f->btn_invoke;
        im_peer_raise_event(f->tree, &iev);
        SetForegroundWindow(hwnd);
        SetFocus(hwnd);
        im_peer_set_focus(f->tree, f->chk_toggle);
        im_peer_raise_notification(f->tree, f->root, IM_NOTIFY_ACTION_COMPLETED, IM_NOTIFY_CURRENT_THEN_MOST_RECENT, "Saved", 5u, "save-1");
        return 0;
    }
    return CallWindowProcW(orig, hwnd, msg, wParam, lParam);
}

static WNDPROC g_orig_wndproc = NULL;
static uia_fixture *g_active_fixture = NULL;
static LRESULT CALLBACK fixture_hook_proc(HWND hwnd, UINT msg, WPARAM wParam, LPARAM lParam) {
    return mutate_subclass_proc(hwnd, msg, wParam, lParam, g_orig_wndproc, g_active_fixture);
}

static int run_mode_client_full(void) {
    uia_fixture f;
    CHECK(fixture_init(&f), "fixture_init");
    f.ui_tid = GetCurrentThreadId();
    CHECK(im_uia_attach(&f.win, f.tree), "im_uia_attach");
    im_uia_set_focus_callback(&f.win, fixture_focus_cb, &f);

    HWND hwnd = f.win.state->native;
    g_active_fixture = &f;
    g_orig_wndproc = (WNDPROC)SetWindowLongPtrW(hwnd, GWLP_WNDPROC, (LONG_PTR)fixture_hook_proc);

    client_thread_ctx ctx = { &f, hwnd, GetCurrentThreadId(), 1 };
    HANDLE th = CreateThread(NULL, 0, client_full_thread, &ctx, 0, NULL);
    CHECK(th != NULL, "CreateThread");

    MSG msg;
    while (GetMessageW(&msg, NULL, 0, 0) > 0) {
        TranslateMessage(&msg);
        DispatchMessageW(&msg);
        if (f.win.state == NULL || f.win.state->closing) break;
    }
    WaitForSingleObject(th, 10000);
    CloseHandle(th);
    im_uia_detach(&f.win);
    im_window_close(&f.win);
    im_peer_tree_destroy(f.tree);
    CHECK(ctx.rc == 0, "client_full_thread passed");
    printf("UIA_CLIENT_FULL_OK\n");
    return 0;
}

/* --- Mode 3: External IUIAutomation client against live gallery.exe on the same private desktop --- */
typedef struct find_pid_hwnd_ctx {
    DWORD pid;
    HWND hwnd;
} find_pid_hwnd_ctx;

static BOOL CALLBACK enum_pid_hwnd_proc(HWND h, LPARAM lp) {
    find_pid_hwnd_ctx *c = (find_pid_hwnd_ctx *)lp;
    DWORD pid = 0;
    GetWindowThreadProcessId(h, &pid);
    if (pid == c->pid && IsWindowVisible(h)) {
        c->hwnd = h;
        return FALSE;
    }
    return TRUE;
}

static bool check_caption_buttons(IUIAutomation *uia, IUIAutomationElement *root) {
    const wchar_t *names[] = {L"Go back", L"Toggle navigation"};
    for (int i = 0; i < 2; ++i) {
        IUIAutomationElement *button = NULL;
        for (int n = 0; n < 40 && !button; ++n) {
            button = find_string(uia, root, UIA_NamePropertyId, names[i]);
            if (!button) Sleep(50);
        }
        if (!button) {
            fprintf(stderr, "missing caption button %ls\n", names[i]);
            return false;
        }
        BOOL focused = FALSE;
        IUIAutomationInvokePattern *invoke = NULL;
        bool ok = SUCCEEDED(IUIAutomationElement_SetFocus(button)) &&
                  SUCCEEDED(IUIAutomationElement_get_CurrentHasKeyboardFocus(button, &focused)) && focused &&
                  SUCCEEDED(IUIAutomationElement_GetCurrentPatternAs(button, UIA_InvokePatternId,
                            &IID_IUIAutomationInvokePattern, (void **)&invoke)) && invoke &&
                  SUCCEEDED(IUIAutomationInvokePattern_Invoke(invoke));
        if (invoke) IUIAutomationInvokePattern_Release(invoke);
        IUIAutomationElement_Release(button);
        if (!ok) {
            fprintf(stderr, "caption focus or invocation failed for %ls (focused=%d)\n", names[i], (int)focused);
            return false;
        }
    }
    return true;
}

static int run_mode_gallery_spawn(const char *gallery_path, bool caption) {
    int wlen = MultiByteToWideChar(CP_UTF8, 0, gallery_path, -1, NULL, 0);
    CHECK(wlen > 0 && wlen < 1024, "gallery path utf8");
    wchar_t wcmd[1024];
    MultiByteToWideChar(CP_UTF8, 0, gallery_path, -1, wcmd, 1024);

    STARTUPINFOW si = {0};
    si.cb = sizeof(si);
    PROCESS_INFORMATION pi = {0};
    wchar_t args[] = L"gallery.exe --title-bar";
    CHECK(CreateProcessW(wcmd, caption ? args : NULL, NULL, NULL, FALSE, 0, NULL, NULL, &si, &pi), "launch gallery.exe");

    HWND hwnd = NULL;
    for (int i = 0; i < 100 && !hwnd; i++) {
        find_pid_hwnd_ctx ctx = { pi.dwProcessId, NULL };
        EnumWindows(enum_pid_hwnd_proc, (LPARAM)&ctx);
        hwnd = ctx.hwnd;
        if (!hwnd) Sleep(50);
    }
    int rc = 1;
    if (hwnd) {
        if (SUCCEEDED(CoInitializeEx(NULL, COINIT_MULTITHREADED))) {
            IUIAutomation *uia = NULL;
            if (SUCCEEDED(CoCreateInstance(&CLSID_CUIAutomation, NULL, CLSCTX_INPROC_SERVER, &IID_IUIAutomation, (void **)&uia)) && uia) {
                IUIAutomationElement *root = NULL;
                HRESULT result = IUIAutomation_ElementFromHandle(uia, hwnd, &root);
                if (SUCCEEDED(result) && root && caption) {
                    if (check_caption_buttons(uia, root)) {
                        printf("CAPTION_UIA_OK buttons=2\n");
                        rc = 0;
                    }
                } else if (SUCCEEDED(result) && root) {
                    /* Walk exact direct children of gallery root via ControlViewWalker and verify exact sequence,
                       exact count (4 SDK peers excluding Win32 non-client TitleBar), non-empty rects, and focus readback. */
                    static const wchar_t *k_gal_ids[4] = {
                        L"GalleryButton", L"GalleryToggle", L"GalleryTextBox", L"GalleryListView"
                    };
                    IUIAutomationTreeWalker *walker = NULL;
                    IUIAutomation_get_ControlViewWalker(uia, &walker);
                    IUIAutomationElement *child = NULL;
                    int sdk_count = 0;
                    bool tree_exact = true;
                    BOOL focus_readback_ok = FALSE;
                    if (walker && SUCCEEDED(IUIAutomationTreeWalker_GetFirstChildElement(walker, root, &child))) {
                        while (child) {
                            CONTROLTYPEID ct = 0;
                            IUIAutomationElement_get_CurrentControlType(child, &ct);
                            if (ct != UIA_TitleBarControlTypeId) {
                                BSTR aid = NULL;
                                IUIAutomationElement_get_CurrentAutomationId(child, &aid);
                                if (sdk_count >= 4 || !aid || wcscmp(aid, k_gal_ids[sdk_count]) != 0) {
                                    fprintf(stderr, "gallery child[%d] mismatch: got %ls\n", sdk_count, aid ? aid : L"(null)");
                                    tree_exact = false;
                                }
                                if (aid) SysFreeString(aid);
                                RECT grc = {0};
                                if (FAILED(IUIAutomationElement_get_CurrentBoundingRectangle(child, &grc)) ||
                                    (grc.right - grc.left) <= 0 || (grc.bottom - grc.top) <= 0) {
                                    fprintf(stderr, "gallery child[%d] empty bounding rect\n", sdk_count);
                                    tree_exact = false;
                                }
                                if (sdk_count == 0) {
                                    HRESULT hr_sf = IUIAutomationElement_SetFocus(child);
                                    BOOL has_focus = FALSE;
                                    (void)IUIAutomationElement_get_CurrentHasKeyboardFocus(child, &has_focus);
                                    if (SUCCEEDED(hr_sf) && has_focus) focus_readback_ok = TRUE;
                                }
                                sdk_count++;
                            }
                            IUIAutomationElement *next = NULL;
                            IUIAutomationTreeWalker_GetNextSiblingElement(walker, child, &next);
                            IUIAutomationElement_Release(child);
                            child = next;
                        }
                    } else {
                        tree_exact = false;
                    }
                    if (walker) IUIAutomationTreeWalker_Release(walker);
                    if (sdk_count == 4 && tree_exact && focus_readback_ok) {
                        printf("GALLERY_UIA_OK children=%d\n", sdk_count);
                        rc = 0;
                    } else {
                        fprintf(stderr, "gallery UIA tree mismatch: sdk_count=%d tree_exact=%d focus_ok=%d\n",
                                sdk_count, (int)tree_exact, (int)focus_readback_ok);
                    }
                }
                if (root) IUIAutomationElement_Release(root);
                IUIAutomation_Release(uia);
            }
            CoUninitialize();
        }
        PostMessageW(hwnd, WM_CLOSE, 0, 0);
    } else {
        fprintf(stderr, "gallery.exe HWND never appeared\n");
    }
    if (WaitForSingleObject(pi.hProcess, 3000) != WAIT_OBJECT_0) {
        TerminateProcess(pi.hProcess, 0);
        WaitForSingleObject(pi.hProcess, 2000);
    }
    CloseHandle(pi.hThread);
    CloseHandle(pi.hProcess);
    return rc;
}

/* --- Mode 4: Lifetime stress (retained interfaces, re-entrant close/destroy, 1000 random cycles) --- */
static int run_mode_lifetime_stress(void) {
    /* 4a. Re-entrant destroy from inside an event listener */
    {
        uia_fixture f;
        CHECK(fixture_init(&f), "reentrant event fixture");
        uint64_t ulid = 0;
        CHECK(im_peer_add_listener(f.tree, unrelated_listener, &f, &ulid) == IM_PEER_OK, "add listener");
        CHECK(im_uia_attach(&f.win, f.tree), "attach");
        f.reentrant_destroy_on_event = true;
        im_peer_set_name(f.tree, f.btn_invoke, "Trigger Reentrant Destroy", 25u);
        CHECK(f.tree == NULL, "reentrant destroy ran");
        im_window_close(&f.win);
    }

    /* 4b. Re-entrant window close + im_peer_tree_destroy INSIDE a pattern callback (proves shared dispatch_depth) */
    {
        uia_fixture f;
        CHECK(fixture_init(&f), "reentrant pattern fixture");
        CHECK(im_uia_attach(&f.win, f.tree), "attach");
        f.reentrant_close_on_invoke = true;
        CHECK(im_peer_invoke(f.tree, f.btn_invoke) == IM_PEER_OK, "reentrant invoke with destroy");
        CHECK(f.tree == NULL, "tree destroyed inside invoke callback");
    }

    /* 4b2. Deferred disconnect survives window teardown (RPC_E_CANTCALLOUT_ININPUTSYNCCALL) */
#ifdef IM_UIA_TEST_HOOKS
    {
        uia_fixture f;
        CHECK(fixture_init(&f), "deferred disc fixture");
        CHECK(im_uia_attach(&f.win, f.tree), "attach");
        im_uia_bridge *b = (im_uia_bridge *)f.win.state->uia_ctx;
        im_uia_bridge_addref(b); /* keep bridge inspectable after window close */
        b->activated = true;
        im_uia_provider *p = im_uia_provider_create(b, f.btn_invoke, false);
        CHECK(p != NULL, "prov create");
        im_uia_test_hooks h = {0};
        h.force_disconnect_inputsync = true;
        im_uia_set_test_hooks(&h);
        uint32_t done_before = im_uia_test_deferred_disc_completed();
        im_window_close(&f.win);
        /* Release caller's local ref so ONLY the deferred worker holds a ref until it disconnects and releases p. */
        IRawElementProviderSimple_Release(&p->simple);
        for (int i = 0; i < 40 && (im_uia_test_deferred_disc_pending() > 0u || b->live_providers > 0u); i++) Sleep(10);
        CHECK(im_uia_test_deferred_disc_pending() == 0u, "deferred disconnect worker must drain after teardown");
        CHECK(im_uia_test_deferred_disc_completed() > done_before, "deferred disconnect worker must have executed >= 1 item");
        CHECK(b->live_providers == 0u, "deferred disconnect worker must release retained provider ref (live_providers == 0)");
        im_uia_set_test_hooks(NULL);
        im_uia_bridge_release(b);
        im_peer_tree_destroy(f.tree);
    }
#endif

    /* 4c. 1,000 random open/query/retain/close cycles with retained provider verification */
    uint32_t rng = 0x12345678u;
    for (int iter = 0; iter < 1000; iter++) {
        rng = rng * 1664525u + 1013904223u;
        im_window w = {0};
        w.title = L"Stress";
        w.width = 200;
        w.height = 120;
        w.paint = dummy_paint;
        CHECK(im_window_open(&w, false), "stress open");
        im_peer_tree *t = (im_peer_tree *)calloc(1, sizeof(im_peer_tree));
        CHECK(t && im_peer_tree_init(t, test_allocator()) == IM_PEER_OK, "stress tree init");
        im_peer_desc d = {0};
        d.role = IM_ROLE_WINDOW; d.explicit_name = "Root"; d.state_flags = TEST_PEER_STATE_DEFAULT;
        im_peer_id root = make_peer(t, IM_PEER_NONE, &d);
        d.role = IM_ROLE_BUTTON; d.explicit_name = "B";
        im_peer_id btn = make_peer(t, root, &d);
        CHECK(im_uia_attach(&w, t), "stress attach");

        /* Directly instantiate a retained server provider via bridge internals to avoid 1000 OS COM roundtrips */
        im_uia_bridge *b = (im_uia_bridge *)w.state->uia_ctx;
        im_uia_provider *p = im_uia_provider_create(b, btn, false);
        CHECK(p != NULL, "provider create");
        IRawElementProviderSimple *simp = &p->simple;

        /* Verify IUnknown::QueryInterface works before close */
        IRawElementProviderFragment *frag = NULL;
        CHECK(SUCCEEDED(IRawElementProviderSimple_QueryInterface(simp, &IID_IRawElementProviderFragment, (void **)&frag)), "QI before close");

        if ((rng & 3u) == 0u) {
            im_uia_detach(&w);
            im_window_close(&w);
        } else if ((rng & 3u) == 1u) {
            im_window_close(&w);
        } else if ((rng & 3u) == 2u) {
            im_peer_remove(t, btn);
            im_window_close(&w);
        } else {
            im_window_close(&w);
            im_uia_detach(&w);
        }

        /* Retained COM interface MUST still answer QueryInterface/AddRef/Release, and return ELEMENTNOTAVAILABLE on data calls */
        IUnknown *u2 = NULL;
        CHECK(SUCCEEDED(IRawElementProviderSimple_QueryInterface(simp, &IID_IUnknown, (void **)&u2)) && u2 != NULL, "QI after close");
        IUnknown_Release(u2);

        VARIANT v; VariantInit(&v);
        HRESULT hr = IRawElementProviderSimple_GetPropertyValue(simp, UIA_NamePropertyId, &v);
        CHECK(hr == UIA_E_ELEMENTNOTAVAILABLE, "GetPropertyValue after close must return UIA_E_ELEMENTNOTAVAILABLE");
        enum ProviderOptions opts = 0;
        CHECK(IRawElementProviderSimple_get_ProviderOptions(simp, &opts) == UIA_E_ELEMENTNOTAVAILABLE,
              "get_ProviderOptions after close must return UIA_E_ELEMENTNOTAVAILABLE");
        IRawElementProviderSimple *host = NULL;
        CHECK(IRawElementProviderSimple_get_HostRawElementProvider(simp, &host) == UIA_E_ELEMENTNOTAVAILABLE,
              "get_HostRawElementProvider after close must return UIA_E_ELEMENTNOTAVAILABLE");
        SAFEARRAY *eroots = NULL;
        CHECK(IRawElementProviderFragment_GetEmbeddedFragmentRoots(frag, &eroots) == UIA_E_ELEMENTNOTAVAILABLE,
              "GetEmbeddedFragmentRoots after close must return UIA_E_ELEMENTNOTAVAILABLE");

        IRawElementProviderFragment_Release(frag);
        IRawElementProviderSimple_Release(simp);
        im_peer_tree_destroy(t);
    }

    printf("UIA_LIFETIME_STRESS_OK\n");
    return 0;
}

/* --- Mode 5: Fault injection (optional notify missing, DLL load fail, post invoke fail, OOM) --- */
static int run_mode_fault_injection(void) {
#ifdef IM_UIA_TEST_HOOKS
    /* 5a. Missing UiaRaiseNotificationEvent */
    {
        im_uia_test_hooks h = {0};
        h.hide_notify_export = true;
        im_uia_set_test_hooks(&h);
        im_uia_reset_api_for_test();
        const im_uia_api *api = im_uia_get_api();
        CHECK(api->ok && api->raise_notify == NULL, "api must succeed without UiaRaiseNotificationEvent");
    }
    /* 5b. Required DLL load failure */
    {
        im_uia_test_hooks h = {0};
        h.force_dll_load_fail = true;
        im_uia_set_test_hooks(&h);
        im_uia_reset_api_for_test();
        uia_fixture f;
        CHECK(fixture_init(&f), "dll fail fixture");
        CHECK(im_uia_attach(&f.win, f.tree), "attach");
        LRESULT lr = SendMessageW(f.win.state->native, WM_GETOBJECT, 0, (LPARAM)UiaRootObjectId);
        CHECK(lr == 0 && !im_uia_is_active(&f.win), "WM_GETOBJECT must degrade cleanly when DLL fails");
        im_window_close(&f.win);
        im_peer_tree_destroy(f.tree);
    }
    /* 5c. Restore clean API, then test OOM in BSTR / SAFEARRAY and recovery */
    {
        im_uia_set_test_hooks(NULL);
        im_uia_reset_api_for_test();
        const im_uia_api *api = im_uia_get_api();
        CHECK(api->ok, "api restored");

        im_uia_test_hooks h = {0};
        h.fail_bstr_after = 2;
        im_uia_set_test_hooks(&h);
        const char *arr[3] = { "a", "b", "c" };
        SAFEARRAY *sa = im_uia_make_bstr_array(arr, 3u);
        CHECK(sa == NULL, "mid-array BSTR OOM must fail cleanly");

        im_uia_set_test_hooks(NULL);
        sa = im_uia_make_bstr_array(arr, 3u);
        CHECK(sa != NULL, "must recover after OOM hook cleared");
        api->sa_destroy(sa);

        /* Mid-collection SAFEARRAY OOM on provider array must clean up partial providers and recover */
        uia_fixture fp;
        CHECK(fixture_init(&fp), "sa oom fixture");
        CHECK(im_uia_attach(&fp.win, fp.tree), "attach");
        im_uia_bridge *bp = (im_uia_bridge *)fp.win.state->uia_ctx;
        im_peer_id ids[3] = { fp.btn_invoke, fp.chk_toggle, fp.txt_value };
        im_uia_test_hooks hs = {0};
        hs.fail_sa_after = 2;
        im_uia_set_test_hooks(&hs);
        SAFEARRAY *psa_fail = im_uia_make_provider_array(bp, ids, 3u);
        CHECK(psa_fail == NULL, "mid-array provider SAFEARRAY OOM must fail");
        CHECK(im_uia_provider_count(&fp.win) == 0u, "provider array OOM must leak 0 providers");
        im_uia_set_test_hooks(NULL);
        SAFEARRAY *psa_ok = im_uia_make_provider_array(bp, ids, 3u);
        CHECK(psa_ok != NULL, "provider array must recover after OOM cleared");
        api->sa_destroy(psa_ok);
        CHECK(im_uia_provider_count(&fp.win) == 0u, "destroying recovered provider array must release all providers");
        im_window_close(&fp.win);
        im_peer_tree_destroy(fp.tree);
    }
    /* 5d. Failed PostMessageW rollback on Invoke (verify node unlinked and bridge refcount restored) */
    {
        uia_fixture f;
        CHECK(fixture_init(&f), "post fail fixture");
        CHECK(im_uia_attach(&f.win, f.tree), "attach");
        im_uia_test_hooks h = {0};
        h.force_post_invoke_fail = true;
        im_uia_set_test_hooks(&h);
        im_uia_bridge *b = (im_uia_bridge *)f.win.state->uia_ctx;
        im_uia_provider *p = im_uia_provider_create(b, f.btn_invoke, false);
        CHECK(p != NULL, "prov create");
        LONG refs_before = __atomic_load_n(&b->refcount, __ATOMIC_ACQUIRE);
        IInvokeProvider *inv = NULL;
        CHECK(SUCCEEDED(IRawElementProviderSimple_QueryInterface(&p->simple, &IID_IInvokeProvider, (void **)&inv)), "QI invoke");
        HRESULT hr = IInvokeProvider_Invoke(inv);
        CHECK(FAILED(hr), "Invoke must fail when PostMessageW fails");
        CHECK(b->invoke_head == NULL, "failed PostMessageW must unlink invoke node");
        CHECK(__atomic_load_n(&b->refcount, __ATOMIC_ACQUIRE) == refs_before, "failed PostMessageW must release bridge ref");
        IInvokeProvider_Release(inv);
        IRawElementProviderSimple_Release(&p->simple);
        im_uia_set_test_hooks(NULL);
        im_window_close(&f.win);
        im_peer_tree_destroy(f.tree);
    }
#endif
    printf("UIA_FAULT_INJECTION_OK\n");
    return 0;
}

#ifdef IM_UIA_TEST_HOOKS
/* --- What a client asks of a text, on the window's own thread, so that each allocation can fail and each answer is ours --- */
typedef struct text_client {
    ITextProvider2 *text;
    ITextEditProvider *edit;
} text_client;

static bool text_client_of(uia_fixture *f, im_peer_id peer, text_client *c) {
    im_uia_provider *p = im_uia_provider_create((im_uia_bridge *)f->win.state->uia_ctx, peer, false);
    if (!p) return false;
    const bool ok = SUCCEEDED(IRawElementProviderSimple_QueryInterface(&p->simple, &IID_ITextProvider2, (void **)&c->text)) &&
                    SUCCEEDED(IRawElementProviderSimple_QueryInterface(&p->simple, &IID_ITextEditProvider, (void **)&c->edit));
    IRawElementProviderSimple_Release(&p->simple);
    return ok;
}

static void text_client_end(text_client *c) {
    ITextProvider2_Release(c->text);
    ITextEditProvider_Release(c->edit);
}

static ITextRangeProvider *whole_text(text_client *c) {
    ITextRangeProvider *r = NULL;
    return SUCCEEDED(ITextProvider2_get_DocumentRange(c->text, &r)) ? r : NULL;
}

/* A range from one count of characters to another. */
static ITextRangeProvider *text_part(text_client *c, int from, int to) {
    ITextRangeProvider *r = whole_text(c);
    int moved = 0;
    if (!r) return NULL;
    (void)ITextRangeProvider_MoveEndpointByRange(r, TextPatternRangeEndpoint_End, r, TextPatternRangeEndpoint_Start);
    (void)ITextRangeProvider_MoveEndpointByUnit(r, TextPatternRangeEndpoint_End, TextUnit_Character, to, &moved);
    (void)ITextRangeProvider_MoveEndpointByUnit(r, TextPatternRangeEndpoint_Start, TextUnit_Character, from, &moved);
    return r;
}

static bool reads_as(ITextRangeProvider *r, int most, const wchar_t *want) {
    BSTR got = NULL;
    const HRESULT hr = r ? ITextRangeProvider_GetText(r, most, &got) : E_POINTER;
    const bool same = SUCCEEDED(hr) && got && !wcscmp(got, want);
    if (!same) fprintf(stderr, "a range of at most %d letters: hr=0x%08lx '%ls', wanted '%ls'\n", most, (unsigned long)hr, got ? got : L"(null)", want);
    if (got) SysFreeString(got);
    return same;
}

/* Everything that can be asked, by number. What came is let go at once; *left tells whether anything was given at all. */
#define TEXT_QUESTIONS 24
static HRESULT ask_text(text_client *c, ITextRangeProvider *r, int which, bool *left) {
    ITextRangeProvider *range = NULL;
    SAFEARRAY *list = NULL;
    BSTR letters = NULL;
    VARIANT v;
    HRESULT hr;
    int moved = 0;
    WINBOOL yes = FALSE;
    static WCHAR one[] = L"e";
    memset(&v, 0, sizeof v);
    switch (which) {
    case 0: hr = ITextProvider2_get_DocumentRange(c->text, &range); break;
    case 1: hr = ITextProvider2_GetSelection(c->text, &list); break;
    case 2: hr = ITextProvider2_GetVisibleRanges(c->text, &list); break;
    case 3: hr = ITextProvider2_GetCaretRange(c->text, &yes, &range); break;
    case 4: hr = ITextRangeProvider_Clone(r, &range); break;
    case 5: hr = ITextRangeProvider_GetText(r, -1, &letters); break;
    case 6: hr = ITextRangeProvider_GetText(r, 2, &letters); break;
    case 7: hr = ITextRangeProvider_GetBoundingRectangles(r, &list); break;
    case 8: hr = ITextRangeProvider_GetAttributeValue(r, UIA_FontSizeAttributeId, &v); break;
    case 9: hr = ITextRangeProvider_Compare(r, r, &yes); break;
    case 10: hr = ITextRangeProvider_CompareEndpoints(r, TextPatternRangeEndpoint_Start, r, TextPatternRangeEndpoint_End, &moved); break;
    case 11: hr = ITextRangeProvider_FindText(r, one, FALSE, FALSE, &range); break;
    case 12: hr = ITextRangeProvider_ScrollIntoView(r, TRUE); break;
    case 13: hr = ITextRangeProvider_MoveEndpointByRange(r, TextPatternRangeEndpoint_Start, r, TextPatternRangeEndpoint_Start); break;
    case 14: hr = ITextRangeProvider_ExpandToEnclosingUnit(r, TextUnit_Word); break;
    case 15: hr = ITextRangeProvider_ExpandToEnclosingUnit(r, TextUnit_Line); break;
    case 16: hr = ITextRangeProvider_ExpandToEnclosingUnit(r, TextUnit_Format); break;
    case 17: hr = ITextRangeProvider_Move(r, TextUnit_Character, 1, &moved); break;
    case 18: hr = ITextRangeProvider_MoveEndpointByUnit(r, TextPatternRangeEndpoint_End, TextUnit_Word, 1, &moved); break;
    case 19: hr = ITextRangeProvider_Select(r); break;
    case 20: hr = ITextEditProvider_GetActiveComposition(c->edit, &range); break;
    case 21: hr = ITextEditProvider_GetConversionTarget(c->edit, &range); break;
    case 22: hr = ITextProvider2_RangeFromPoint(c->text, ((struct UiaPoint){100.0, 100.0}), &range); break;
    default: v.vt = VT_BOOL, v.boolVal = VARIANT_FALSE, hr = ITextRangeProvider_FindAttribute(r, UIA_IsReadOnlyAttributeId, v, FALSE, &range); v.vt = VT_EMPTY; break;
    }
    *left = range || list || letters || v.vt != VT_EMPTY;
    if (range) ITextRangeProvider_Release(range);
    if (list) SafeArrayDestroy(list);
    if (letters) SysFreeString(letters);
    if (v.vt == VT_UNKNOWN && v.punkVal) IUnknown_Release(v.punkVal);
    return hr;
}

static im_peer_result turn(im_peer_tree *tree, im_peer_id peer, uint32_t flag, bool on) {
    im_peer_info info;
    if (im_peer_get_info(tree, peer, &info) != IM_PEER_OK) return IM_PEER_ERR_INVALID;
    return im_peer_set_state_flags(tree, peer, on ? info.state_flags | flag : info.state_flags & ~flag);
}

static LONG g_choices;
static void count_choices(im_peer_tree *tree, const im_peer_event *ev, void *ctx) {
    (void)tree;
    if (ev->kind == IM_PEER_EVENT_TEXT_SELECTION_CHANGED && ev->peer == *(const im_peer_id *)ctx) g_choices++;
}

static bool put_in(uia_fixture *f, const char *utf8) { return im_text_box_set_text(&f->tb, utf8, strlen(utf8), 0u) && !strcmp(f->tb.edit.text, utf8); }

/* From one end to the other in steps of one unit: each step goes on, the last one arrives, and one more moves nothing and says so. */
static bool walks_to_the_end(text_client *c, enum TextUnit unit, int by, int most) {
    ITextRangeProvider *all = whole_text(c), *r = whole_text(c);
    const enum TextPatternRangeEndpoint to = by > 0 ? TextPatternRangeEndpoint_End : TextPatternRangeEndpoint_Start;
    int moved = 0, steps = 0, side = 0;
    bool ok = all && r && SUCCEEDED(ITextRangeProvider_MoveEndpointByRange(r, by > 0 ? to : TextPatternRangeEndpoint_End, all, by > 0 ? TextPatternRangeEndpoint_Start : TextPatternRangeEndpoint_End));
    if (ok && by < 0) ok = SUCCEEDED(ITextRangeProvider_MoveEndpointByRange(r, TextPatternRangeEndpoint_Start, all, TextPatternRangeEndpoint_End));
    while (ok && steps <= most) {
        ITextRangeProvider *before = NULL;
        ok = SUCCEEDED(ITextRangeProvider_Clone(r, &before)) && SUCCEEDED(ITextRangeProvider_MoveEndpointByUnit(r, to, unit, by, &moved)) &&
             SUCCEEDED(ITextRangeProvider_CompareEndpoints(r, to, before, to, &side));
        if (before) ITextRangeProvider_Release(before);
        if (!moved) break;
        ok = ok && moved == by && side == by;
        steps++;
    }
    ok = ok && !moved && !side && steps <= most && SUCCEEDED(ITextRangeProvider_CompareEndpoints(r, to, all, to, &side)) && !side;
    if (!ok) fprintf(stderr, "unit %d by %d: %d steps of at most %d, moved %d, off by %d\n", (int)unit, by, steps, most, moved, side);
    if (all) ITextRangeProvider_Release(all);
    if (r) ITextRangeProvider_Release(r);
    return ok;
}

static int run_mode_text(void) {
    uia_fixture f;
    text_client c;
    bool given = false;
    uint64_t heard = 0;
    im_uia_test_hooks none = {0};
    im_uia_set_test_hooks(&none);
    CHECK(fixture_init(&f) && im_uia_attach(&f.win, f.tree) && text_client_of(&f, f.tb_peer, &c), "a client of the text box");
    im_text_box_set_lines(&f.tb, true, true, 0u);
    CHECK(im_peer_add_listener(f.tree, count_choices, &f.tb_peer, &heard) == IM_PEER_OK, "listener");
    const int32_t held = im_uia_test_text_held();

    /* A range that is kept over an edit is cut to the new text, at a whole character, whatever is asked first. */
    static const struct { const char *now; const wchar_t *left; int from; } edits[] = {
        {"Hello", L"", 5}, {"Hello ba", L"ba", 6}, {"", L"", 0}, {"Hello \xE2\x82\xAC", L"\u20AC", 6}, {"Hello \xE2\x82\xAC!!", L"\u20AC!!", 6}, {"\xF0\x9F\x98\x80\xF0\x9F\x98\x80", L"\xD83D\xDE00", 1}};
    for (size_t i = 0; i < sizeof edits / sizeof *edits; i++)
        for (int first = 0; first < 6; first++) {
            CHECK(put_in(&f, "Hello backward selection"), "the text before the edit");
            ITextRangeProvider *kept = text_part(&c, 6, 14), *same = NULL, *fresh = NULL;
            CHECK(reads_as(kept, -1, L"backward"), "the range before the edit");
            CHECK(put_in(&f, edits[i].now), "the edit");
            WINBOOL equal = FALSE;
            int side = 9;
            uint32_t from = 99u, to = 99u;
            fresh = text_part(&c, edits[i].from, 24);
            if (first == 0) CHECK(SUCCEEDED(ITextRangeProvider_Clone(kept, &same)), "clone");
            if (first == 1) CHECK(SUCCEEDED(ITextRangeProvider_Compare(kept, fresh, &equal)) && equal, "compare with the same places in the new text");
            if (first == 2) CHECK(SUCCEEDED(ITextRangeProvider_CompareEndpoints(kept, TextPatternRangeEndpoint_End, fresh, TextPatternRangeEndpoint_End, &side)) && !side, "compare the ends");
            if (first == 3) CHECK(SUCCEEDED(ITextRangeProvider_Select(kept)) && im_peer_text_get_selection(f.tree, f.tb_peer, &from, &to) == IM_PEER_OK && to == f.tb.edit.len, "select");
            if (first == 4) CHECK(SUCCEEDED(ITextRangeProvider_MoveEndpointByRange(fresh, TextPatternRangeEndpoint_End, kept, TextPatternRangeEndpoint_End)), "move to its end");
            if (first == 5) CHECK(SUCCEEDED(ITextRangeProvider_ScrollIntoView(kept, FALSE)), "scroll");
            CHECK(reads_as(same ? same : kept, -1, edits[i].left) && reads_as(fresh, -1, edits[i].left), "what is left of it");
            if (same) ITextRangeProvider_Release(same);
            ITextRangeProvider_Release(kept);
            ITextRangeProvider_Release(fresh);
        }

    /* What only asks leaves a kept range as it was: when the text is long again it is what it was before, whatever was asked in between. */
    static const int asks[] = {4, 5, 6, 7, 8, 9, 10, 11, 12, 19, 23};
    for (size_t i = 0; i < sizeof asks / sizeof *asks; i++) {
        CHECK(put_in(&f, "Hello backward selection"), "the long text");
        ITextRangeProvider *kept = text_part(&c, 6, 14), *other = text_part(&c, 0, 3);
        int moved = 9;
        CHECK(put_in(&f, "Hello ba") && SUCCEEDED(ask_text(&c, kept, asks[i], &given)), "a question while it is short");
        CHECK(SUCCEEDED(ITextRangeProvider_MoveEndpointByUnit(kept, TextPatternRangeEndpoint_End, TextUnit_Word, 1, &moved)) && !moved, "a move that goes nowhere");
        CHECK(SUCCEEDED(ITextRangeProvider_MoveEndpointByRange(other, TextPatternRangeEndpoint_End, kept, TextPatternRangeEndpoint_End)) && reads_as(other, -1, L"Hello ba"), "to its end");
        CHECK(put_in(&f, "Hello backward selection") && reads_as(kept, -1, L"backward") && reads_as(other, -1, L"Hello ba"), "what was asked changed nothing, what was moved stays");
        ITextRangeProvider_Release(kept);
        ITextRangeProvider_Release(other);
    }

    /* No half of an emoji at any limit. */
    CHECK(put_in(&f, "a\xF0\x9F\x98\x80" "b"), "an emoji");
    static const wchar_t *const cut[] = {L"", L"a", L"a", L"a\xD83D\xDE00", L"a\xD83D\xDE00" L"b", L"a\xD83D\xDE00" L"b"};
    ITextRangeProvider *all = whole_text(&c);
    for (int most = 0; most < 6; most++) CHECK(reads_as(all, most, cut[most]), "a limit");
    CHECK(reads_as(all, -1, cut[5]), "no limit");
    ITextRangeProvider_Release(all);

    /* What an input method shows is what a client reads: the letters, the part that is converted now, the caret, and what they replace. */
    static const im_composition_clause two[] = {{0u, 3u, false}, {3u, 6u, true}};
    static const struct { const wchar_t *made, *target, *text; im_composition what; } shown[] = {
        {L"\u304B", NULL, L"one \u304B three", {.phase = IM_COMPOSITION_SHOWN, .utf8 = "\xE3\x81\x8B", .len = 3u, .caret = 3u}},
        {L"\u304B\u306A", L"\u306A", L"one \u304B\u306A three", {.phase = IM_COMPOSITION_SHOWN, .utf8 = "\xE3\x81\x8B\xE3\x81\xAA", .len = 6u, .caret = 6u,
                                                                 .clauses = two, .clause_count = 2u}},
        {NULL, NULL, L"one two three", {.phase = IM_COMPOSITION_CANCELLED}},
        {L"x", NULL, L"one x three", {.phase = IM_COMPOSITION_SHOWN, .utf8 = "x", .len = 1u, .caret = 1u}},
        {NULL, NULL, L"one \u4EEE three", {.phase = IM_COMPOSITION_COMMITTED, .utf8 = "\xE4\xBB\xAE", .len = 3u}}};
    CHECK(put_in(&f, "one two three"), "the text to compose in");
    im_text_box_select(&f.tb, 4u, 7u);
    for (size_t i = 0; i < sizeof shown / sizeof *shown; i++) {
        ITextRangeProvider *made = NULL, *target = NULL, *caret = NULL;
        WINBOOL active = FALSE;
        int side = 9;
        CHECK(im_text_box_compose(&f.tb, &shown[i].what, 0u), "compose");
        all = whole_text(&c);
        CHECK(SUCCEEDED(ITextEditProvider_GetActiveComposition(c.edit, &made)) && SUCCEEDED(ITextEditProvider_GetConversionTarget(c.edit, &target)), "ask for it");
        CHECK(!made == !shown[i].made && (!made || reads_as(made, -1, shown[i].made)), "what is composed");
        CHECK(!target == !shown[i].target && (!target || reads_as(target, -1, shown[i].target)), "what is converted");
        CHECK(reads_as(all, -1, shown[i].text), "the text with it");
        CHECK(SUCCEEDED(ITextProvider2_GetCaretRange(c.text, &active, &caret)) && caret, "the caret");
        CHECK(!made || (SUCCEEDED(ITextRangeProvider_CompareEndpoints(caret, TextPatternRangeEndpoint_Start, made, TextPatternRangeEndpoint_End, &side)) && !side), "the caret stands behind it");
        ITextRangeProvider_Release(caret);
        ITextRangeProvider_Release(all);
        if (made) ITextRangeProvider_Release(made);
        if (target) ITextRangeProvider_Release(target);
    }

    /* Each unit ends, both ways, in every kind of text. */
    static const char *const texts[] = {"", "a", "\n", "a\n", "\n\n", "one two\nthree\n\n", "a\xF0\x9F\x98\x80\n\xE2\x82\xAC ", "\xD7\xA9\xD7\x9C\xD7\x95\xD7\x9D abc\n", "  "};
    for (size_t i = 0; i < sizeof texts / sizeof *texts; i++) {
        CHECK(put_in(&f, texts[i]), "a text to walk in");
        ITextRangeProvider *whole = whole_text(&c);
        for (int unit = TextUnit_Character; unit <= TextUnit_Document; unit++) {
            CHECK(walks_to_the_end(&c, (enum TextUnit)unit, 1, (int)f.tb.edit.len) && walks_to_the_end(&c, (enum TextUnit)unit, -1, (int)f.tb.edit.len), texts[i]);
            for (int at = 0; at <= (int)f.tb.edit.len; at++) {
                ITextRangeProvider *place = text_part(&c, at, at), *unit_there = text_part(&c, at, at);
                int before = 9, after = 9, left = 9;
                const bool answered = SUCCEEDED(ITextRangeProvider_ExpandToEnclosingUnit(unit_there, (enum TextUnit)unit)) &&
                      SUCCEEDED(ITextRangeProvider_CompareEndpoints(unit_there, TextPatternRangeEndpoint_Start, place, TextPatternRangeEndpoint_Start, &before)) &&
                      SUCCEEDED(ITextRangeProvider_CompareEndpoints(unit_there, TextPatternRangeEndpoint_End, place, TextPatternRangeEndpoint_End, &after)) &&
                      SUCCEEDED(ITextRangeProvider_CompareEndpoints(place, TextPatternRangeEndpoint_End, whole, TextPatternRangeEndpoint_End, &left));
                /* Behind the last letter there is none, and a real box gives an empty range there too. */
                const bool holds = answered && before <= 0 && after >= 0 && (before < 0 || after > 0 || !left);
                if (!holds) fprintf(stderr, "text %zu, unit %d, place %d: %d %d\n", i, unit, at, before, after);
                CHECK(holds, "the unit around a place holds it");
                ITextRangeProvider_Release(place);
                ITextRangeProvider_Release(unit_there);
            }
        }
        ITextRangeProvider_Release(whole);
    }
    /* A program's own text can end in the middle of a character, or have such a piece within, and lines that end in each way. */
    static const char *const broken[] = {"a\r\nb\rc\n", "\xE2\x82", "a\x80\x80" "b", "\xF0\x9F\x98", "\r\n", "x\xC3"};
    text_client rich;
    CHECK(text_client_of(&f, f.txt_rich, &rich), "a client of the other text");
    for (size_t i = 0; i < sizeof broken / sizeof *broken; i++) {
        strcpy(f.text_doc, broken[i]);
        f.text_doc_len = (uint32_t)strlen(broken[i]);
        f.text_halves = true; /* its lines and its runs are then the two halves of the text, which may meet within a character */
        for (int unit = TextUnit_Character; unit <= TextUnit_Document; unit++)
            CHECK(walks_to_the_end(&rich, (enum TextUnit)unit, 1, (int)f.text_doc_len) && walks_to_the_end(&rich, (enum TextUnit)unit, -1, (int)f.text_doc_len), "a broken text");
    }
    f.text_halves = false;
    /* A program that changes its text and tells nobody: the words are those of the text that is there, whether it counts its changes or not. */
    static const struct { const char *now; const wchar_t *first; } silent[] = {{"one two", L"one "}, {"a bcdef", L"a "}, {"abcde f and more", L"abcde "}};
    for (size_t n = 0; n < 2u * (sizeof silent / sizeof *silent); n++) {
        const size_t i = n / 2u;
        f.text_version = n % 2u ? n : 0u;
        strcpy(f.text_doc, silent[i].now);
        f.text_doc_len = (uint32_t)strlen(silent[i].now);
        ITextRangeProvider *all = whole_text(&rich), *first = whole_text(&rich);
        CHECK(all && first && SUCCEEDED(ITextRangeProvider_MoveEndpointByRange(first, TextPatternRangeEndpoint_End, all, TextPatternRangeEndpoint_Start)) &&
              SUCCEEDED(ITextRangeProvider_ExpandToEnclosingUnit(first, TextUnit_Word)) && reads_as(first, -1, silent[i].first), "the words of the text that is there");
        ITextRangeProvider_Release(all);
        ITextRangeProvider_Release(first);
    }
    text_client_end(&rich);

    /* A box that is off takes no choice, one within something that is off neither, and a read-only one does. */
    CHECK(put_in(&f, "one two three"), "the text to choose in");
    im_text_box_select(&f.tb, 1u, 2u);
    ITextRangeProvider *kept = text_part(&c, 4, 7);
    for (int how = 0; how < 3; how++) {
        uint32_t from = 0u, to = 0u;
        const LONG told = g_choices;
        if (how == 0) im_text_box_set_enabled(&f.tb, false, 0u);
        if (how == 1) (void)turn(f.tree, f.root, IM_PEER_STATE_ENABLED, false);
        if (how == 2) f.tb.edit.read_only = true;
        const HRESULT hr = ITextRangeProvider_Select(kept);
        CHECK(im_peer_text_get_selection(f.tree, f.tb_peer, &from, &to) == IM_PEER_OK, "read the choice");
        CHECK(how == 2 ? SUCCEEDED(hr) && from == 4u && to == 7u && g_choices == told + 1 : hr == UIA_E_ELEMENTNOTENABLED && from == 1u && to == 2u && g_choices == told, how == 2 ? "read-only" : "off");
        if (how == 0) im_text_box_set_enabled(&f.tb, true, 0u);
        if (how == 1) (void)turn(f.tree, f.root, IM_PEER_STATE_ENABLED, true);
        f.tb.edit.read_only = false;
        CHECK(SUCCEEDED(ITextRangeProvider_Select(kept)) && im_peer_text_get_selection(f.tree, f.tb_peer, &from, &to) == IM_PEER_OK && from == 4u && to == 7u, "and again when it is on");
        im_text_box_select(&f.tb, 1u, 2u);
    }

    /* Without memory each question fails, gives nothing, keeps nothing, and is answered the next time. */
    const im_composition ime = {.phase = IM_COMPOSITION_SHOWN, .utf8 = "ime", .len = 3u, .caret = 3u, .clauses = (const im_composition_clause[]){{0u, 3u, true}}, .clause_count = 1u};
    for (int which = 0; which < TEXT_QUESTIONS; which++) {
        int failed = 0;
        for (int nth = 1; ; nth++) {
            CHECK(put_in(&f, "") && put_in(&f, "one two three"), "the text to ask, new, so that no words of it are kept");
            im_text_box_select(&f.tb, 4u, 4u);
            if (which == 20 || which == 21) CHECK(im_text_box_compose(&f.tb, &ime, 0u), "something is composed");
            const int32_t before = im_uia_test_text_held(), all = im_uia_test_text_all();
            const im_uia_test_hooks h = {.fail_text_at = nth};
            im_uia_set_test_hooks(&h);
            const HRESULT hr = ask_text(&c, kept, which, &given);
            im_uia_set_test_hooks(NULL);
            if (im_uia_test_text_held() != before) fprintf(stderr, "question %d, allocation %d\n", which, nth);
            CHECK(im_uia_test_text_held() == before, "nothing is kept");
            CHECK(SUCCEEDED(hr) || im_uia_test_text_all() == all, "nor is the text that a refused question had read");
            if (SUCCEEDED(hr)) break;
            CHECK(hr == E_OUTOFMEMORY && !given && nth < 20, "it says that there is no memory, and gives nothing");
            failed++;
            CHECK(SUCCEEDED(ask_text(&c, kept, which, &given)), "the next time it is answered");
        }
        if (!failed) fprintf(stderr, "question %d allocates nothing\n", which);
        CHECK(failed, "each question needs memory");
    }

    /* A reader goes through a long text word by word, one call a word: its words are looked for once, and again only for a new text. */
    char many[60001];
    for (size_t i = 0; i < 10000u; i++) memcpy(many + i * 6u, "words ", 6u);
    many[60000] = '\0';
    CHECK(put_in(&f, many), "ten thousand words");
    for (int edited = 0; edited < 2; edited++) {
        const int32_t searched = im_uia_test_word_searches(), read = im_uia_test_text_reads();
        /* A few steps tell it already: with a look at every step the whole way takes minutes. */
        ITextRangeProvider *few = whole_text(&c);
        CHECK(few && SUCCEEDED(ITextRangeProvider_ExpandToEnclosingUnit(few, TextUnit_Word)), "the first steps");
        for (int step = 0; step < 20; step++) CHECK(SUCCEEDED(ITextRangeProvider_MoveEndpointByUnit(few, TextPatternRangeEndpoint_Start, TextUnit_Word, 1, &(int){0})), "a step");
        ITextRangeProvider_Release(few);
        CHECK(im_uia_test_word_searches() == searched + 1 && im_uia_test_text_reads() == read + 1, "one look and one read for the first steps");
        CHECK(walks_to_the_end(&c, TextUnit_Word, 1, 10000) && walks_to_the_end(&c, TextUnit_Word, -1, 10000), "every word, there and back");
        ITextRangeProvider *one = whole_text(&c);
        CHECK(one && SUCCEEDED(ITextRangeProvider_ExpandToEnclosingUnit(one, TextUnit_Word)) && SUCCEEDED(ITextRangeProvider_MoveEndpointByUnit(one, TextPatternRangeEndpoint_End, TextUnit_Word, -9999, &(int){0})), "its first word");
        for (int step = 0, moved = 1; step < 9999; step++) CHECK(reads_as(one, -1, L"words ") && SUCCEEDED(ITextRangeProvider_Move(one, TextUnit_Word, 1, &moved)) && moved == 1, "each word is read as it is come to");
        CHECK(reads_as(one, -1, L"words "), "the last one too");
        ITextRangeProvider_Release(one);
        CHECK(im_uia_test_word_searches() == searched + 1 && im_uia_test_words_kept() == 1, "one look for the words of a text");
        CHECK(im_uia_test_text_reads() == read + 1 && im_uia_test_text_kept() == 1, "and it is read once, however many calls there are");
        im_text_box_select(&f.tb, 3u, 3u);
        CHECK(im_uia_test_words_kept() == 1, "a new place of the caret changes no word");
        CHECK(put_in(&f, "one two") && !im_uia_test_text_kept() && put_in(&f, many), "a new text lets the words go");
    }
    ITextRangeProvider *word = whole_text(&c);
    CHECK(word && SUCCEEDED(ITextRangeProvider_ExpandToEnclosingUnit(word, TextUnit_Word)) && im_uia_test_words_kept() == 1, "words before the text is a secret");
    CHECK(turn(f.tree, f.tb_peer, IM_PEER_STATE_PASSWORD, true) == IM_PEER_OK && ITextRangeProvider_ExpandToEnclosingUnit(word, TextUnit_Word) == E_ACCESSDENIED && !im_uia_test_text_kept(), "nothing of it is kept once it is one");
    ITextRangeProvider_Release(word);
    (void)turn(f.tree, f.tb_peer, IM_PEER_STATE_PASSWORD, false);

    /* A secret, of any length, also in a range from before it was one: no question is answered and nothing is given. */
    static const char *const secrets[] = {"", "x", "correct horse"};
    for (size_t i = 0; i < sizeof secrets / sizeof *secrets; i++) {
        CHECK(put_in(&f, secrets[i]), "a secret");
        (void)turn(f.tree, f.tb_peer, IM_PEER_STATE_PASSWORD, true);
        for (int which = 0; which < TEXT_QUESTIONS; which++) {
            const HRESULT hr = ask_text(&c, kept, which, &given);
            if (hr != E_ACCESSDENIED || given) fprintf(stderr, "question %d: 0x%08lx\n", which, (unsigned long)hr);
            CHECK(hr == E_ACCESSDENIED && !given, "nothing of a secret");
        }
        (void)turn(f.tree, f.tb_peer, IM_PEER_STATE_PASSWORD, false);
    }

    /* The window goes while a client still holds its ranges. */
    CHECK(im_uia_test_text_held() == held + 1, "only the kept range is left");
    CHECK(put_in(&f, "one two") && SUCCEEDED(ITextRangeProvider_ExpandToEnclosingUnit(kept, TextUnit_Word)) && im_uia_test_words_kept() == 1, "words as the window goes");
    im_window_close(&f.win);
    CHECK(!im_uia_test_text_kept() && !im_uia_test_words_kept(), "the window took them along");
    for (int which = 0; which < TEXT_QUESTIONS; which++) CHECK(ask_text(&c, kept, which, &given) == UIA_E_ELEMENTNOTAVAILABLE && !given, "nothing is there any more");
    ITextRangeProvider_Release(kept);
    text_client_end(&c);
    CHECK(im_uia_test_text_held() == held, "all is freed");
    im_text_box_destroy(&f.tb);
    im_peer_tree_destroy(f.tree);
    printf("UIA_TEXT_OK\n");
    return 0;
}
#endif

int main(int argc, char **argv) {
    if (argc < 2) {
        fprintf(stderr, "usage: test_uia --mode <idle|client-full|gallery-spawn|caption-spawn|lifetime-stress|fault-injection|text>\n");
        return 2;
    }
    const char *mode = (argc >= 3 && strcmp(argv[1], "--mode") == 0) ? argv[2] : argv[1];
    if (strcmp(mode, "idle") == 0) return run_mode_idle();
    if (strcmp(mode, "client-full") == 0) return run_mode_client_full();
    if (strcmp(mode, "gallery-spawn") == 0 && argc >= 4) return run_mode_gallery_spawn(argv[3], false);
    if (strcmp(mode, "caption-spawn") == 0 && argc >= 4) return run_mode_gallery_spawn(argv[3], true);
    if (strcmp(mode, "lifetime-stress") == 0) return run_mode_lifetime_stress();
    if (strcmp(mode, "fault-injection") == 0) return run_mode_fault_injection();
#ifdef IM_UIA_TEST_HOOKS
    if (strcmp(mode, "text") == 0) return run_mode_text();
#endif
    fprintf(stderr, "unknown mode: %s\n", mode);
    return 2;
}
