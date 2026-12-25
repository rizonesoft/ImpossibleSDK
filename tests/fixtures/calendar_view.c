/* Does with ui/controls/calendar_view.c what tests/calendar_replay.py asks: one command a line, numbers and words divided by spaces, times in
   milliseconds and lengths in 16.16. "state" and "sample" answer with a line of JSON, and so does every event. "on <kind> <times> <command>"
   does a command inside of the listener. "new" forgets the view and all that was set, for the next script. The two arguments are a regular and a semibold font. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "ui/controls/calendar_view.h"
#include "ui/calendar_view_internal.h"

#define ROOM 600
#define LEFT 0xA5

static im_calendar_view *view;
static im_calendar_names names;
static im_calendar_run room[ROOM + 1], days[ROOM], blocked[ROOM];
static im_calendar_colors busy[8];
static im_font regular, semibold;
static im_palette palette;
static im_peer_tree tree;
static bool with_peers, ended;
static struct { char command[256]; int kind, times; } reactions[8];
static int reaction_count;
static long long heap_left = -1;

static void *heap_alloc(void *ctx, size_t n) {
    (void)ctx;
    if (!heap_left) return NULL;
    if (heap_left > 0) heap_left--;
    return malloc(n ? n : 1);
}
static void *heap_realloc(void *ctx, void *p, size_t old, size_t n) {
    (void)old;
    if (!heap_left) return NULL;
    (void)ctx;
    return realloc(p, n);
}
static void heap_free(void *ctx, void *p, size_t n) { (void)ctx; (void)n; free(p); }
static const im_allocator heap = {.alloc = heap_alloc, .realloc = heap_realloc, .free = heap_free};

static bool load(im_font *font, const char *path) {
    FILE *f = fopen(path, "rb");
    if (!f || fseek(f, 0, SEEK_END)) return false;
    long size = ftell(f);
    unsigned char *bytes = malloc((size_t)size);
    rewind(f);
    bool ok = bytes && fread(bytes, 1, (size_t)size, f) == (size_t)size && im_font_init(font, bytes, (size_t)size);
    fclose(f);
    return ok;
}

static void say_runs(const char *name, const im_calendar_run *runs, size_t count) {
    printf("\"%s\":[", name);
    for (size_t i = 0; i < count; i++) printf("%s[%d,%d]", i ? "," : "", runs[i].first, runs[i].last);
    printf("]");
}

static void run_command(const char *line);

static void told(im_calendar_view *ctl, const im_calendar_event *event, void *ctx) {
    static const char *const kinds[] = {"selected", "shown", "blocked"};
    if (ctl != view || ctx != &names) exit(4);
    printf("{\"told\":\"%s\",", kinds[event->kind]);
    if (event->kind == IM_CALENDAR_EVENT_SELECTED) {
        say_runs("added", event->added, event->added_count);
        printf(",");
        say_runs("removed", event->removed, event->removed_count);
        printf("}\n");
    } else if (event->kind == IM_CALENDAR_EVENT_SHOWN) printf("\"zoom\":%d,\"page\":[%d,%d]}\n", (int)event->zoom, event->shown.first, event->shown.last);
    else printf("\"day\":%d}\n", event->blocked);
    for (int i = 0; i < reaction_count && !ended; i++)
        if (reactions[i].kind == (int)event->kind && reactions[i].times) {
            reactions[i].times--;
            run_command(reactions[i].command);
        }
}

static void heard(im_peer_tree *t, const im_peer_event *ev, void *ctx) {
    static const char *const kinds[] = {"invoke", "focus", "property", "selected", "added", "removed", "invalidated"};
    (void)ctx;
    char name[1024] = "";
    if (im_peer_is_alive(t, ev->peer)) (void)im_peer_compute_name(t, ev->peer, name, sizeof name, NULL);
    if (ev->kind == IM_PEER_EVENT_NOTIFICATION) printf("{\"heard\":\"say\",\"text\":\"%.*s\",\"activity\":\"%s\"}\n", (int)ev->new_text_len, ev->new_text ? ev->new_text : "", ev->activity_id);
    else if (ev->kind <= IM_PEER_EVENT_SELECTION_INVALIDATED && ev->kind != IM_PEER_EVENT_PROPERTY_CHANGED) printf("{\"heard\":\"%s\",\"name\":\"%s\"}\n", kinds[ev->kind], name);
}

static double units(im_fixed v) { return v / 65536.0; }

static void say_rect(im_rect r) { printf("[%.3f,%.3f,%.3f,%.3f]", units(r.left - view->bounds.left), units(r.top - view->bounds.top), units(r.right - r.left), units(r.bottom - r.top)); }

/* Where the view stands. Offsets count from the first row, as in WinUI. */
static double offset_of(im_calendar_zoom zoom) {
    const im_calendar_panel *p = &view->panels[zoom];
    return p->base * units(p->cell_h) + units(p->scroller.axis[IM_SCROLLER_Y].offset);
}

static void state(void) {
    const im_calendar_panel *p = &view->panels[view->zoom];
    const im_calendar_items items = im_calendar_view_items(view, view->zoom);
    char text[1024];
    int32_t first = 0, last = -1, day = 0;
    (void)im_calendar_view_header(view, text, sizeof text);
    printf("{\"mode\":%d,\"header\":\"%s\",\"up\":%d,\"previous\":%d,\"next\":%d,", (int)view->zoom, text, im_calendar_view_part_enabled(view, IM_CALENDAR_PART_HEADER),
           im_calendar_view_part_enabled(view, IM_CALENDAR_PART_PREVIOUS), im_calendar_view_part_enabled(view, IM_CALENDAR_PART_NEXT));
    printf("\"offset\":%.3f,\"viewport\":%.3f,\"extent\":%.1f,", offset_of(view->zoom), units(p->scroller.axis[IM_SCROLLER_Y].viewport), p->all_rows * units(p->cell_h));
    printf("\"focus\":%d,\"seen_focus\":%d,\"day\":%d,\"shown\":%d,", view->has_focus ? (int)view->focus : -1, view->focus_seen, im_calendar_view_focused_day(view, &day) ? day : -1, view->shown);
    printf("\"least\":%d,\"most\":%d,\"weeks\":%d,\"first_weekday\":%d,\"open\":%d,", view->least, view->most, view->weeks, view->first_weekday, view->range_open);
    size_t count;
    const im_calendar_run *chosen = im_calendar_view_chosen(view, &count);
    say_runs("chosen", chosen, count);
    printf(",\"count\":%lld,", (long long)im_calendar_view_chosen_days(view));
    const im_calendar_run page = im_calendar_view_page(view);
    printf("\"page\":[%d,%d],", page.first, page.last);
    im_calendar_run ahead = {0, -1};
    (void)im_calendar_view_preview(view, &ahead);
    printf("\"ahead\":[%d,%d],\"items\":[", ahead.first, ahead.last);
    (void)im_calendar_view_seen(view, view->zoom, &first, &last);
    for (int32_t i = first; i <= last; i++) {
        printf("%s[%d,", i > first ? "," : "", im_calendar_items_day(&items, i));
        say_rect(im_calendar_view_item_rect(view, view->zoom, i));
        printf("]");
    }
    printf("],\"parts\":[");
    for (int i = 0; i < 3; i++) {
        if (i) printf(",");
        say_rect(im_calendar_view_part_rect(view, (im_calendar_part)i));
    }
    im_fixed w, h;
    im_calendar_view_measure(view, &w, &h);
    printf("],\"least_size\":[%.3f,%.3f],\"cells\":[%.3f,%.3f,%.3f],\"names\":", units(w), units(h), units(view->metrics.item_w[0]), units(view->metrics.item_w[1]), units(view->metrics.item_w[2]));
    say_rect(im_calendar_view_weekday_rect(view, 0));
    printf(",\"view\":");
    say_rect(im_calendar_view_viewport(view, view->zoom));
    printf("}\n");
}

static void sample(uint32_t at) {
    char text[1024];
    (void)im_calendar_view_header(view, text, sizeof text);
    printf("{\"header\":\"%s\",\"header opacity\":%.4f", text, units(im_engine_states_sample_fixed(&view->sm, "HeaderButton", "Opacity", at, IM_ONE)));
    for (int i = 0; i < 3; i++)
        printf(",\"%s offset\":%.3f,\"%s opacity\":%.4f,\"%s scale\":%.4f", im_calendar_view_zooms[i].state, offset_of((im_calendar_zoom)i), im_calendar_view_zooms[i].state,
               units(im_engine_states_sample_fixed(&view->sm, im_calendar_view_zooms[i].layer, "Opacity", at, i == (int)view->zoom ? IM_ONE : 0)), im_calendar_view_zooms[i].state,
               units(im_engine_states_sample_fixed(&view->sm, im_calendar_view_zooms[i].transform, "ScaleX", at, IM_ONE)));
    printf("}\n");
}

static void say_text(const char *text) {
    putchar('"');
    for (; *text; text++) {
        if (*text == '"' || *text == '\\') putchar('\\');
        putchar(*text);
    }
    putchar('"');
}

/* The peers under the view, with all that they answer. */
static void dump(void) {
    static im_peer_id ids[128];
    im_peer_id root = view->peer_id;
    uint32_t count = 0;
    int32_t rows = 0, columns = 0;
    im_peer_selection_info chosen = {0};
    char text[2048];
    bool fixed = false;
    size_t len = 0;
    im_peer_info info;
    if (im_peer_get_info(&tree, root, &info) != IM_PEER_OK || im_peer_grid_get(&tree, root, &rows, &columns) != IM_PEER_OK || im_peer_selection_get(&tree, root, &chosen) != IM_PEER_OK ||
        im_peer_get_value(&tree, root, text, sizeof text, &len) != IM_PEER_OK || im_peer_value_is_readonly(&tree, root, &fixed) != IM_PEER_OK) exit(5);
    printf("{\"role\":%d,\"class\":\"%s\",\"id\":\"%s\",\"patterns\":%u,\"rows\":%d,\"columns\":%d,\"several\":%d,\"required\":%d,\"selected\":%u,\"value\":", (int)info.role, info.class_name,
           info.inventory_id, info.pattern_mask, rows, columns, chosen.can_select_multiple, chosen.is_selection_required, chosen.selected_count);
    say_text(text);
    (void)im_peer_table_get_headers(&tree, root, true, ids, 128, &count);
    printf(",\"readonly\":%d,\"headers\":%u,\"children\":[", fixed, count);
    (void)im_peer_get_children(&tree, root, ids, 128, &count);
    for (uint32_t i = 0; i < count && i < 128; i++) {
        im_peer_grid_item_info at = {0};
        im_peer_id header = IM_PEER_NONE, container = IM_PEER_NONE, same = IM_PEER_NONE;
        uint32_t headers = 0;
        bool on = false;
        (void)im_peer_get_info(&tree, ids[i], &info);
        (void)im_peer_compute_name(&tree, ids[i], text, sizeof text, &len);
        printf("%s{\"role\":%d,\"class\":\"%s\",\"name\":", i ? "," : "", (int)info.role, info.class_name);
        say_text(text);
        printf(",\"flags\":%u,\"patterns\":%u,\"focused\":%d,\"at\":", info.effective_state_flags, info.pattern_mask, tree.focused_peer == ids[i]);
        say_rect(info.bounds);
        if (im_peer_grid_item_get(&tree, ids[i], &at) == IM_PEER_OK) {
            (void)im_peer_table_item_get_headers(&tree, ids[i], true, &header, 1, &headers);
            (void)im_peer_compute_name(&tree, header, text, sizeof text, &len);
            printf(",\"cell\":[%d,%d,%d,%d],\"over\":", at.row, at.column, at.row_span, at.column_span);
            say_text(headers ? text : "");
            (void)im_peer_grid_get_item(&tree, root, at.row, at.column, &same);
            printf(",\"same\":%d", at.row >= rows || (same == ids[i] && at.containing_grid == root));
        }
        if (im_peer_selection_item_is_selected(&tree, ids[i], &on, &container) == IM_PEER_OK) printf(",\"chosen\":%d", on);
        printf("}");
    }
    printf("]}\n");
}

/* What a script does through the peer of a name. */
static void through_peer(const char *what, const char *name) {
    static im_peer_id ids[128];
    uint32_t count = 0;
    char text[1024];
    im_peer_result r = IM_PEER_ERR_NOT_FOUND;
    if (view->peer_id != IM_PEER_NONE) (void)im_peer_get_children(&tree, view->peer_id, ids, 128, &count);
    for (uint32_t i = 0; i < count && r == IM_PEER_ERR_NOT_FOUND; i++) {
        if (im_peer_compute_name(&tree, ids[i], text, sizeof text, NULL) != IM_PEER_OK || strcmp(text, name)) continue;
        r = !strcmp(what, "focus") ? (im_calendar_view_focus_peer(view, ids[i], view->clock) ? IM_PEER_OK : IM_PEER_ERR_DISABLED) : !strcmp(what, "invoke") ? im_peer_invoke(&tree, ids[i]) : !strcmp(what, "select") ? im_peer_selection_item_select(&tree, ids[i]) : !strcmp(what, "add") ? im_peer_selection_item_add(&tree, ids[i])
          : !strcmp(what, "remove") ? im_peer_selection_item_remove(&tree, ids[i]) : im_peer_scroll_into_view(&tree, ids[i]);
    }
    printf("{\"peer\":\"%s\",\"result\":%d}\n", what, (int)r);
}

static bool make(int calendar, int today, int runs) {
    if (!names.used) im_calendar_names_default(&names, (im_calendar)calendar);
    view = malloc(sizeof *view);
    memset(room, LEFT, sizeof room);
    const im_calendar_fonts fonts = {.body = &regular, .semibold = &semibold, .alloc = heap};
    if (!view || !im_calendar_view_init(view, &palette, &names, &fonts, room, (size_t)runs, today)) return false;
    im_calendar_view_set_listener(view, told, &names);
    return true;
}

static void draw(uint32_t at, int theme, im_fixed scale, const char *path) {
    const int width = (int)(((int64_t)(view->bounds.right + 8 * IM_ONE) * scale) >> 32), height = (int)(((int64_t)(view->bounds.bottom + 8 * IM_ONE) * scale) >> 32);
    uint32_t *pixels = malloc((size_t)width * (size_t)height * 4u);
    im_layer_ctx layers;
    im_palette own = palette;
    own.theme = (im_theme)theme;
    const uint32_t ground = theme == IM_CONTRAST ? own.slot[IM_SLOT_COLOR_WINDOW] : theme == IM_DARK ? 0xFF202020u : 0xFFF3F3F3u;
    im_surface s = {.pixels = pixels, .width = width, .height = height, .stride = width, .palette = own, .scale = scale};
    for (int i = 0; i < width * height; i++) pixels[i] = ground;
    im_layer_init(&layers, &s, heap, 64u << 20);
    s.layers = &layers;
    (void)im_calendar_view_set_palette(view, &own, at);
    const bool ok = im_calendar_view_draw(view, &s, at);
    const bool level = layers.frame_count == 0;
    im_layer_destroy(&layers);
    FILE *f = fopen(path, "wb");
    if (!f) exit(6);
    fwrite(pixels, 4, (size_t)width * (size_t)height, f);
    fclose(f);
    /* Pixels that lie wholly outside of the view and are not as they were. */
    const int64_t pixel = ((int64_t)IM_ONE << 16) / scale;
    int outside = 0;
    for (int i = 0; i < width * height; i++) {
        const int64_t x = i % width * pixel, y = i / width * pixel;
        if ((x + pixel <= view->bounds.left || x >= view->bounds.right || y + pixel <= view->bounds.top || y >= view->bounds.bottom) && pixels[i] != ground) outside++;
    }
    free(pixels);
    printf("{\"outside\":%d,\"drawn\":%d,\"width\":%d,\"height\":%d,\"level\":%d}\n", outside, ok, width, height, level);
}

/* What a mouse or a finger does at a place, as the window sends it. */
static bool point(im_input_event_kind kind, im_pointer_device device, im_fixed x, im_fixed y, uint32_t at, int32_t wheel, uint32_t mods) {
    im_input_event e = {.mods = mods, .kind = kind, .device = device, .dev_x = x, .dev_y = y, .timestamp_ms = at, .wheel_dy = wheel, .pointer_id = device == IM_DEVICE_MOUSE ? 0u : 7u};
    return im_calendar_view_on_event(view, &e, IM_ONE);
}

/* A click with the button, the finger or the pen down for 40 ms, as the recorder makes it. */
static void click(im_rect at, uint32_t up, im_pointer_device device, uint32_t mods) {
    const im_fixed x = at.left / 2 + at.right / 2, y = at.top / 2 + at.bottom / 2;
    if (at.right <= at.left) {
        printf("{\"nothing to click\":1}\n");
        return;
    }
    if (device != IM_DEVICE_TOUCH) (void)point(IM_INPUT_POINTER_MOVE, device, x, y, up - 40u, 0, mods);
    if (!ended) (void)point(IM_INPUT_POINTER_DOWN, device, x, y, up - 40u, 0, mods);
    if (!ended) (void)point(IM_INPUT_POINTER_UP, device, x, y, up, 0, mods);
}

/* The first and the last day of every month between two days: whether the page of its month has it in the column of its weekday, and in
   the week after the one before. Days and weekdays are counted here, a day at a time, and not asked of the calendar. */
static void every_month(int32_t from, int32_t to, int year, int month, int weekday) {
    static const int lengths[12] = {31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31};
    int months = 0, wrong = 0;
    im_calendar_view_set_listener(view, NULL, NULL);
    for (int32_t first = from; first <= to; months++) {
        const int days_in = lengths[month - 1] + (month == 2 && year % 4 == 0 && (year % 100 != 0 || year % 400 == 0));
        const int32_t last = first + days_in - 1;
        const int column = (weekday - view->first_weekday + 7) % 7, end = column + days_in - 1;
        im_calendar_view_show(view, first, 0u);
        const im_rect a = im_calendar_view_day_rect(view, first), b = im_calendar_view_day_rect(view, last), begins = im_calendar_view_weekday_rect(view, column),
                      ends = im_calendar_view_weekday_rect(view, end % 7), days_at = im_calendar_view_viewport(view, IM_CALENDAR_ZOOM_MONTH);
        const im_calendar_run page = im_calendar_view_page(view);
        const im_fixed cell = view->panels[IM_CALENDAR_ZOOM_MONTH].cell_h;
        if (page.first != first || page.last != last || a.left != begins.left || b.left != ends.left || a.top != days_at.top + IM_ONE || b.top != a.top + end / 7 * cell) wrong++;
        weekday = (weekday + days_in) % 7;
        first = last + 1;
        if (++month > 12) {
            month = 1;
            year++;
        }
    }
    printf("{\"months\":%d,\"wrong\":%d,\"weekday\":%d,\"year\":%d}\n", months, wrong, weekday, year);
    im_calendar_view_set_listener(view, told, &names);
}

static void answer(const char *word, bool yes) { printf("{\"%s\":%d}\n", word, yes); }

static void run_command(const char *line) {
    char word[24], text[1024] = "";
    long long a[200] = {0};
    int at = 0, used = 0, n = 0;
    if (sscanf(line, "%23s%n", word, &at) != 1) return;
    const char *rest = line + at;
    while (n < 200 && sscanf(rest, "%lld%n", &a[n], &used) == 1) {
        rest += used;
        n++;
    }
    while (*rest == ' ') rest++;
    snprintf(text, sizeof text, "%s", rest);
    text[strcspn(text, "\r\n")] = 0;
    const uint32_t now = (uint32_t)a[0];
    im_input_event e = {.timestamp_ms = now};
#define IS(w) (!strcmp(word, w))
    if (IS("name")) {
        if (!names.used) im_calendar_names_default(&names, IM_CALENDAR_GREGORIAN);
        answer("name", im_calendar_names_set(&names, (int)a[0], text, strlen(text)));
    } else if (IS("language")) im_calendar_names_default(&names, (im_calendar)a[0]);
    else if (IS("make")) answer("make", make((int)a[0], (int)a[1], (int)a[2]));
    else if (IS("on")) {
        reactions[reaction_count].kind = (int)a[0];
        reactions[reaction_count].times = (int)a[1];
        snprintf(reactions[reaction_count++].command, sizeof reactions[0].command, "%s", text[0] ? text : "");
    } else if (IS("heap")) heap_left = a[0];
    else if (IS("quiet")) reaction_count = 0;
    else if (ended) return;
    else if (IS("peers")) {
        im_peer_id id;
        uint64_t listener;
        with_peers = true;
        (void)im_peer_tree_init(&tree, heap);
        (void)im_peer_add_listener(&tree, heard, NULL, &listener);
        answer("peers", im_calendar_view_create_peer(view, &tree, IM_PEER_NONE, &id) == IM_PEER_OK && id == view->peer_id);
    } else if (IS("dump")) dump();
    else if (IS("every")) every_month((int32_t)a[0], (int32_t)a[1], (int)a[2], (int)a[3], (int)a[4]);
    else if (IS("limits")) answer("limits", im_calendar_view_set_limits(view, (int32_t)a[1], (int32_t)a[2], now));
    else if (IS("weeks")) answer("weeks", im_calendar_view_set_weeks(view, (int)a[1], now));
    else if (IS("first")) answer("first", im_calendar_view_set_first_weekday(view, (int)a[1], now));
    else if (IS("names")) {
        static im_calendar_names other[2];
        static int turn;
        im_calendar_names *next = &other[turn++ & 1];
        im_calendar_names_default(next, (im_calendar)a[1]);
        next->first_weekday = (int)a[2];
        answer("names", im_calendar_view_set_names(view, next, now));
    } else if (IS("layout")) im_calendar_view_layout(view, (im_rect){(im_fixed)a[1], (im_fixed)a[2], (im_fixed)(a[1] + a[3]), (im_fixed)(a[2] + a[4])}, (im_fixed)a[5], now);
    else if (IS("fit")) { /* as large as it wants to be, or as it is told */
        im_fixed w, h;
        im_calendar_view_measure(view, &w, &h);
        im_calendar_view_layout(view, (im_rect){0, 0, a[1] ? (im_fixed)a[1] : w, a[2] ? (im_fixed)a[2] : h}, IM_ONE, now);
    } else if (IS("tap")) click(im_calendar_view_part_rect(view, (im_calendar_part)a[1]), now, (im_pointer_device)a[2], (uint32_t)a[3]);
    else if (IS("tapday")) { /* the item of a day in this zoom, as much of it as is seen */
        const im_calendar_items items = im_calendar_view_items(view, view->zoom);
        const im_rect v = im_calendar_view_viewport(view, view->zoom);
        im_rect r = im_calendar_view_item_rect(view, view->zoom, im_calendar_items_find(&items, (int32_t)a[1]));
        if (r.top < v.top) r.top = v.top;
        if (r.bottom > v.bottom) r.bottom = v.bottom;
        if (r.bottom <= r.top) r = (im_rect){0};
        click(r, now, (im_pointer_device)a[2], (uint32_t)a[3]);
    }
    else if (IS("inview")) { /* time kind device x y wheel, from the middle of the days */
        const im_rect r = im_calendar_view_viewport(view, view->zoom);
        (void)point((im_input_event_kind)a[1], (im_pointer_device)a[2], r.left / 2 + r.right / 2 + (im_fixed)a[3], r.top / 2 + r.bottom / 2 + (im_fixed)a[4], now, (int32_t)a[5], 0u);
    } else if (IS("place")) { /* time offset: at rest at this many units from the first row */
        im_calendar_panel *p = &view->panels[view->zoom];
        im_scroller_stop(&p->scroller);
        p->scroller.axis[IM_SCROLLER_Y].offset = (im_fixed)(a[1] - (long long)p->base * p->cell_h);
        (void)im_calendar_view_step(view, now);
    } else if (IS("text")) answer("text", im_calendar_view_set_text_scale(view, (im_fixed)a[0]));
    else if (IS("density")) answer("density", im_calendar_view_set_density(view, (int)a[0]));
    else if (IS("rtl")) im_calendar_view_set_rtl(view, a[0]);
    else if (IS("reduce")) im_calendar_view_set_reduced_motion(view, a[1], now);
    else if (IS("enable")) im_calendar_view_set_enabled(view, a[1], now);
    else if (IS("today")) im_calendar_view_set_today(view, (int32_t)a[0], a[1]);
    else if (IS("marks")) im_calendar_view_set_marks(view, a[0], a[1]);
    else if (IS("select")) answer("select", im_calendar_view_set_selection(view, (im_calendar_selection)a[1], now));
    else if (IS("block")) {
        for (int i = 0; i + 3 < n; i += 2) blocked[i / 2] = (im_calendar_run){(int32_t)a[i + 2], (int32_t)a[i + 3]};
        answer("block", im_calendar_view_set_blocked(view, blocked, (size_t)(n - 2) / 2, a[1], now));
    } else if (IS("busy")) {
        for (int i = 0; i < n && i < 8; i++) {
            busy[i] = (im_calendar_colors){.day = (int32_t)a[i], .count = (uint32_t)(i ? 10 : 3)};
            for (int k = 0; k < IM_CALENDAR_VIEW_COLORS; k++) busy[i].argb[k] = k & 1 ? 0xFF00A000u : 0xFFC00000u;
        }
        answer("busy", im_calendar_view_set_colors(view, busy, (size_t)n));
    } else if (IS("choose")) {
        for (int i = 0; i + 2 < n; i += 2) days[i / 2] = (im_calendar_run){(int32_t)a[i + 1], (int32_t)a[i + 2]};
        answer("choose", im_calendar_view_choose(view, days, (size_t)(n - 1) / 2, now));
    } else if (IS("show")) im_calendar_view_show(view, (int32_t)a[1], now);
    else if (IS("zoom")) answer("zoom", im_calendar_view_set_zoom(view, (im_calendar_zoom)a[1], now));
    else if (IS("activate")) answer("activate", im_calendar_view_activate(view, (im_calendar_part)a[1], (int32_t)a[2], now));
    else if (IS("template")) answer("template", !strcmp(im_template_calendar_view(), IM_CALENDAR_VIEW_TEMPLATE_KEY));
    else if (IS("focus")) im_calendar_view_set_focus(view, a[1], a[2], a[3], now);
    else if (IS("key") || IS("keyup")) {
        e.kind = IS("key") ? IM_INPUT_KEY_DOWN : IM_INPUT_KEY_UP;
        e.key = (int32_t)a[1];
        e.mods = (uint32_t)a[2];
        e.key_repeat = a[3];
        answer("used", im_calendar_view_on_event(view, &e, IM_ONE));
    } else if (IS("point")) { /* time kind device x y mods id */
        e.kind = (im_input_event_kind)a[1];
        e.device = (im_pointer_device)a[2];
        e.dev_x = (im_fixed)a[3];
        e.dev_y = (im_fixed)a[4];
        e.mods = (uint32_t)a[5];
        e.pointer_id = (uint32_t)a[6];
        e.wheel_dy = (int32_t)a[7];
        answer("used", im_calendar_view_on_event(view, &e, IM_ONE));
    } else if (IS("at")) answer("busy", im_calendar_view_step(view, now));
    else if (IS("sample")) {
        (void)im_calendar_view_step(view, now);
        if (!ended) sample(now);
    } else if (IS("state")) state();
    else if (IS("draw")) draw(now, (int)a[1], (im_fixed)a[2], text);
    else if (IS("peer")) {
        char what[16];
        int past = 0;
        if (sscanf(text, "%15s%n", what, &past) == 1) through_peer(what, text + past + (text[past] == ' '));
    } else if (IS("end")) {
        im_calendar_view_destroy(view);
        memset(view, LEFT, sizeof *view);
        ended = true;
    } else {
        fprintf(stderr, "no command: %s\n", line);
        exit(2);
    }
}

/* The view goes, and with it all that was set. An error where it wrote past the room of the program, or into itself once it had ended. */
static int forget(void) {
    const unsigned char *past = (const unsigned char *)&room[ROOM], *own = (const unsigned char *)view;
    for (size_t i = 0; view && i < sizeof room[0]; i++) if (past[i] != LEFT) return 7;
    for (size_t i = 0; ended && i < sizeof *view; i++) if (own[i] != LEFT) return 8;
    reaction_count = 0;
    heap_left = -1;
    if (view && !ended) im_calendar_view_destroy(view);
    if (with_peers) im_peer_tree_destroy(&tree);
    free(view);
    view = NULL;
    with_peers = ended = false;
    names.used = 0;
    return 0;
}

int main(int argc, char **argv) {
    static char line[8192];
    int wrong = 0;
    if (argc != 3 || !load(&regular, argv[1]) || !load(&semibold, argv[2])) return 3;
    static const uint32_t accents[7] = {0xFF99EBFFu, 0xFF4CC2FFu, 0xFF0091F8u, 0xFF0078D4u, 0xFF0067C0u, 0xFF003E92u, 0xFF001A68u};
    for (int k = 0; k < 7; k++) palette.slot[k] = accents[k];
    palette.slot[IM_SLOT_COLOR_WINDOW] = palette.slot[IM_SLOT_COLOR_BUTTON_FACE] = 0xFF202020u; /* the theme "Night sky" is much like this */
    palette.slot[IM_SLOT_COLOR_WINDOW_TEXT] = palette.slot[IM_SLOT_COLOR_BUTTON_TEXT] = 0xFFFFFFFFu;
    palette.slot[IM_SLOT_COLOR_HIGHLIGHT] = 0xFF8EE3F0u;
    palette.slot[IM_SLOT_COLOR_HIGHLIGHT_TEXT] = 0xFF263B50u;
    palette.slot[IM_SLOT_COLOR_GRAY_TEXT] = palette.slot[IM_SLOT_COLOR_DISABLED_TEXT] = 0xFFA6A6A6u;
    palette.slot[IM_SLOT_COLOR_HOTLIGHT] = 0xFF75E9FCu;
    while (!wrong && fgets(line, sizeof line, stdin)) {
        if (strncmp(line, "new", 3)) run_command(line);
        else if (!(wrong = forget())) puts("{\"new\":1}"), fflush(stdout);
    }
    return wrong ? wrong : forget();
}
