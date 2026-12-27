/* Impossible UI: a text that is edited, its selection and its undo steps. Portable. See edit.h. */
#include "edit.h"
#include "breaks.h"
#include "text.h"
#include "unicode.h"

static void copy_up(char *to, const char *from, uint32_t n) {
    for (uint32_t i = 0; i < n; i++) to[i] = from[i];
}

static void copy_down(char *to, const char *from, uint32_t n) {
    while (n--) to[n] = from[n];
}

/* The most bytes that a block has beyond what it holds. */
#define SPARE 16384u

/* Give back what is far too much, once the steps that needed it are gone. Without memory for a smaller block the larger one stays. */
static void trim(im_edit *e) {
    if (e->kept_cap <= e->kept_len + 2u * SPARE) return;
    const uint32_t cap = e->kept_len + SPARE;
    char *less = e->alloc.realloc(e->alloc.ctx, e->kept, e->kept_cap, cap);
    if (!less) return;
    e->kept = less;
    e->kept_cap = cap;
}

/* Room for `more` items beyond `count`. The larger block is taken before anything changes. */
static bool room(im_edit *e, IM_MEMORY void **items, uint32_t *cap, uint32_t count, uint64_t more, size_t size) {
    if (count + more <= *cap) return true;
    if (more > 2u * IM_EDIT_LONGEST) return false;
    const uint64_t spare = count / 2u < SPARE / size ? count / 2u : SPARE / size, want = count + more + spare + 16u;
    if (want > INT32_MAX / size) return false;
    IM_MEMORY void *grown = e->alloc.realloc(e->alloc.ctx, *items, *cap * size, (size_t)want * size);
    if (!grown) return false;
    *items = grown;
    *cap = (uint32_t)want;
    return true;
}

bool im_edit_init(im_edit *e, im_allocator alloc) {
    *e = (im_edit){.alloc = alloc};
    IM_MEMORY void *text = NULL;
    if (!room(e, &text, &e->text_cap, 0u, 1u, 1u)) return false;
    e->text = text;
    e->text[0] = '\0';
    return true;
}

/* Whoever is asking the caller's rule learns that the text or the selection it asked about is no more. */
static void overtake(im_edit *e) {
    if (e->overtaken) *e->overtaken = true;
    e->overtaken = NULL;
}

static void overtake_text(im_edit *e) {
    e->turn++;
    overtake(e);
}

void im_edit_destroy(im_edit *e) {
    overtake_text(e);
    if (e->text) e->alloc.free(e->alloc.ctx, e->text, e->text_cap);
    if (e->steps) e->alloc.free(e->alloc.ctx, e->steps, e->step_cap * sizeof *e->steps);
    if (e->changes) e->alloc.free(e->alloc.ctx, e->changes, e->change_cap * sizeof *e->changes);
    if (e->kept) e->alloc.free(e->alloc.ctx, e->kept, e->kept_cap);
    *e = (im_edit){0};
}

uint32_t im_edit_start(const im_edit *e) { return e->anchor < e->active ? e->anchor : e->active; }
uint32_t im_edit_end(const im_edit *e) { return e->anchor < e->active ? e->active : e->anchor; }

uint32_t im_edit_units(const char *utf8, size_t len) {
    uint32_t units = 0u;
    for (size_t i = 0u; i < len; i++) {
        uint8_t b = (uint8_t)utf8[i];
        units += (b & 0xC0u) != 0x80u ? b >= 0xF0u ? 2u : 1u : 0u;
    }
    return units;
}

bool im_edit_is_text(const char *utf8, size_t len) {
    for (size_t at = 0u; at < len && utf8[at];) {
        uint32_t cp;
        const size_t n = im_utf8_decode(utf8 + at, len - at, &cp);
        if (cp == 0xFFFDu && !(n == 3u && (uint8_t)utf8[at] == 0xEFu && (uint8_t)utf8[at + 1u] == 0xBFu && (uint8_t)utf8[at + 2u] == 0xBDu)) return false;
        at += n;
    }
    return true;
}

static uint32_t put_utf8(char *to, uint32_t cp) {
    if (cp < 0x80u) {
        to[0] = (char)cp;
        return 1u;
    }
    uint32_t more = cp < 0x800u ? 1u : cp < 0x10000u ? 2u : 3u;
    to[0] = (char)((0xFF00u >> (more + 1u) & 0xFFu) | cp >> 6u * more);
    for (uint32_t i = 1u; i <= more; i++) to[i] = (char)(0x80u | (cp >> 6u * (more - i) & 0x3Fu));
    return more + 1u;
}

/* What came in, in order: the ends of lines are made one kind, the case is changed, and what no longer fits is left out. */
typedef struct arriving {
    const char *from;
    size_t len, at;
    bool many_lines;
    im_edit_casing casing;
    uint32_t units; /* that may still come */
} arriving;

static bool line_end(uint32_t cp) {
    return (cp >= '\n' && cp <= '\r') || im_unicode_general_category(cp) == IM_GC_ZL || im_unicode_general_category(cp) == IM_GC_ZP;
}

static bool next(arriving *in, uint32_t *cp) {
    for (;;) {
        if (in->at >= in->len) return false;
        const char *s = in->from + in->at;
        size_t left = in->len - in->at;
        in->at += im_utf8_decode(s, left, cp);
        if (*cp == 0u || (!in->many_lines && line_end(*cp))) return false;
        if (*cp == '\r') {
            if (left > 2u && s[1] == '\r' && s[2] == '\n') { /* where an editor only broke a long line: no end of a line */
                in->at += 2u;
                continue;
            }
            if (left > 1u && s[1] == '\n') in->at++;
            *cp = '\n';
        } else if (im_unicode_general_category(*cp) == IM_GC_ZP) {
            *cp = '\n';
        } else if (im_unicode_general_category(*cp) == IM_GC_ZL) {
            *cp = '\v';
        } else if (in->casing == IM_EDIT_CASE_UPPER) {
            *cp = im_unicode_to_upper(*cp);
        } else if (in->casing == IM_EDIT_CASE_LOWER) {
            *cp = im_unicode_to_lower(*cp);
        }
        uint32_t units = *cp >= 0x10000u ? 2u : 1u;
        if (units > in->units) return false;
        in->units -= units;
        return true;
    }
}

static uint32_t length(arriving in) {
    char bytes[4];
    uint32_t cp, len = 0u;
    while (next(&in, &cp)) len += put_utf8(bytes, cp);
    return len;
}

/* Whether the case of anything is changed. */
static bool recased(arriving in) {
    arriving plain = in;
    uint32_t a, b;
    plain.casing = IM_EDIT_CASE_AS_TYPED;
    while (next(&in, &a) && next(&plain, &b)) if (a != b) return true;
    return false;
}

static void write(char *to, arriving in) {
    uint32_t cp;
    while (next(&in, &cp)) to += put_utf8(to, cp);
}

/* Forget the oldest step. */
static void drop_oldest(im_edit *e) {
    uint32_t changes = e->step_count > 1u ? e->steps[1].first : e->change_count;
    uint32_t bytes = changes < e->change_count ? e->changes[changes].kept : e->kept_len;
    for (uint32_t i = 1u; i < e->step_count; i++) {
        e->steps[i - 1u] = e->steps[i];
        e->steps[i - 1u].first -= changes;
    }
    for (uint32_t i = changes; i < e->change_count; i++) {
        e->changes[i - changes] = e->changes[i];
        e->changes[i - changes].kept -= bytes;
    }
    copy_up(e->kept, e->kept + bytes, e->kept_len - bytes);
    e->step_count--;
    e->step_done--;
    e->change_count -= changes;
    e->kept_len -= bytes;
}

/* The steps that were undone can no longer be done again. */
static void drop_undone(im_edit *e) {
    if (e->step_done == e->step_count) return;
    e->change_count = e->steps[e->step_done].first;
    e->kept_len = e->changes[e->change_count].kept;
    e->step_count = e->step_done;
}

void im_edit_forget(im_edit *e) {
    e->step_count = e->step_done = e->change_count = e->kept_len = 0u;
    e->open = false;
    trim(e);
}

/* Note that [start, end) became `in`, in the change that it goes on from: typing, erasing and typing over stay one change, however long. */
static void note(im_edit *e, uint32_t start, uint32_t end, arriving in, uint32_t new_len) {
    im_edit_change *c = e->change_count > e->steps[e->step_count - 1u].first ? &e->changes[e->change_count - 1u] : NULL;
    uint32_t caret = c ? c->at + c->new_len : 0u;
    if (!c || (start != caret && end != caret)) {
        c = &e->changes[e->change_count++];
        *c = (im_edit_change){.at = start, .kept = e->kept_len};
        caret = start;
    }
    const uint32_t ahead = start < c->at ? c->at - start : 0u, behind = end - caret; /* of the text that was there before */
    const uint32_t stays = caret - c->at - (caret - start - ahead);                 /* of what the change had brought in */
    char *old = e->kept + c->kept;
    copy_down(old + ahead + c->old_len + behind, old + c->old_len, stays);
    copy_down(old + ahead, old, c->old_len);
    copy_up(old, e->text + start, ahead);
    copy_up(old + ahead + c->old_len, e->text + caret, behind);
    c->at -= ahead;
    c->old_len += ahead + behind;
    write(old + c->old_len + stays, in);
    c->new_len = stays + new_len;
    e->kept_len = c->kept + c->old_len + c->new_len;
}

/* Ask the caller's rule about the text that an edit would leave, and free it. IM_EDIT_CHANGED when the edit may go on. */
static im_edit_result ask(im_edit *e, char *whole, uint32_t len, size_t room) {
    const im_allocator alloc = e->alloc;
    bool overtaken = false, *outer = e->overtaken;
    whole[len] = '\0';
    e->overtaken = &overtaken;
    const bool allowed = e->allow(e->allow_ctx, whole, len);
    alloc.free(alloc.ctx, whole, room);
    if (overtaken) {
        if (outer) *outer = true;
        return IM_EDIT_OVERTAKEN;
    }
    e->overtaken = outer;
    return allowed ? IM_EDIT_CHANGED : IM_EDIT_REFUSED;
}

/* Put `in` where [start, end) stands. Everything that can fail comes before the first change. */
static im_edit_result change(im_edit *e, uint32_t start, uint32_t end, arriving in, bool join, uint32_t anchor, uint32_t active) {
    if (in.len > IM_EDIT_LONGEST) return IM_EDIT_NO_MEMORY; /* before it is counted: a letter in another case is up to 3 bytes for 2 */
    if (!im_edit_is_text(in.from, in.len)) return IM_EDIT_BROKEN;
    uint32_t old_len = end - start, new_len = length(in), len = e->len - old_len + new_len;
    if (!old_len && !new_len) return IM_EDIT_SAME;
    if (len > IM_EDIT_LONGEST) return IM_EDIT_NO_MEMORY;
    if (e->allow) {
        char *whole = e->alloc.alloc(e->alloc.ctx, (size_t)len + 1u);
        if (!whole) return IM_EDIT_NO_MEMORY;
        copy_up(whole, e->text, start);
        write(whole + start, in);
        copy_up(whole + start + new_len, e->text + end, e->len - end);
        const im_edit_result said = ask(e, whole, len, (size_t)len + 1u);
        if (said != IM_EDIT_CHANGED) return said;
    }
    IM_MEMORY void *text = e->text, *steps = e->steps, *changes = e->changes, *kept = e->kept;
    bool fits = room(e, &text, &e->text_cap, e->len, (uint64_t)new_len + 1u, 1u);
    if ((uintptr_t)in.from >= (uintptr_t)e->text && (uintptr_t)in.from <= (uintptr_t)e->text + e->len) /* a piece of the text itself moves with it */
        in.from = (const char *)text + ((uintptr_t)in.from - (uintptr_t)e->text);
    e->text = text;
    fits = fits && room(e, &steps, &e->step_cap, e->step_count, 1u, sizeof *e->steps);
    e->steps = steps;
    fits = fits && room(e, &changes, &e->change_cap, e->change_count, 1u, sizeof *e->changes);
    e->changes = changes;
    fits = fits && room(e, &kept, &e->kept_cap, e->kept_len, (uint64_t)old_len + new_len, 1u);
    e->kept = kept;
    if (!fits) return IM_EDIT_NO_MEMORY;

    overtake_text(e);
    drop_undone(e);
    if (!(join && e->open && e->step_count)) {
        if (e->step_count == IM_EDIT_STEPS) drop_oldest(e);
        e->steps[e->step_count++] = (im_edit_step){.first = e->change_count, .anchor = anchor, .active = active, .side = e->side};
        e->step_done = e->step_count;
    }
    note(e, start, end, in, new_len);
    char *to = e->text + start + new_len;
    if (new_len > old_len) copy_down(to, e->text + end, e->len - end);
    else copy_up(to, e->text + end, e->len - end);
    copy_up(e->text + start, e->kept + e->kept_len - new_len, new_len);
    e->len = len;
    e->text[len] = '\0';
    e->anchor = e->active = start + new_len;
    e->open = join;
    trim(e); /* not before: the room that was made for this change is needed until here */
    return IM_EDIT_CHANGED;
}

/* A real TextBox takes a refused text out again and forgets its steps with it. */
static im_edit_result forgets(im_edit *e, im_edit_result done) {
    if (done == IM_EDIT_REFUSED) im_edit_forget(e);
    return done;
}

static uint32_t between(const im_edit *e, uint32_t at) {
    if (at >= e->len) return e->len;
    while (at && ((uint8_t)e->text[at] & 0xC0u) == 0x80u) at--;
    return at;
}

/* What the user brings in: within the limit, in the case that is asked for. A line end at the end of the selection stays. */
static im_edit_result bring(im_edit *e, uint32_t anchor, uint32_t active, const char *utf8, size_t len, bool join) {
    e->cut = false;
    if (e->read_only) return IM_EDIT_SAME;
    if (len > IM_EDIT_LONGEST) return IM_EDIT_NO_MEMORY;
    if (!im_edit_is_text(utf8, len)) return IM_EDIT_BROKEN;
    uint32_t start = anchor < active ? anchor : active, end = anchor < active ? active : anchor;
    arriving in = {.from = utf8, .len = len, .many_lines = e->many_lines || e->wraps, .casing = e->casing, .units = UINT32_MAX};
    bool only_line_end = len == 1u && (utf8[0] == '\n' || utf8[0] == '\r');
    if (end > start && e->text[end - 1u] == '\n' && !only_line_end) end--;
    if (e->max_length) {
        uint32_t taken = im_edit_units(e->text, e->len) - im_edit_units(e->text + start, end - start);
        in.units = taken < e->max_length ? e->max_length - taken : 0u;
    }
    if (e->max_length) {
        arriving whole = in;
        whole.units = UINT32_MAX;
        e->cut = length(in) < length(whole);
    }
    if (!length(in) && (join || start == end)) return IM_EDIT_SAME;
    if (join) return change(e, start, end, in, true, anchor, active);
    const bool other_case = recased(in); /* asked before the change: it may move the text that `in` is a piece of */
    const im_edit_result done = change(e, start, end, in, false, start, end); /* undo brings back only what a paste took */
    if (done == IM_EDIT_CHANGED && other_case) e->anchor = e->active = start; /* a real TextBox leaves the caret before it then */
    return done;
}

im_edit_result im_edit_type(im_edit *e, const char *utf8, size_t len) { return forgets(e, bring(e, e->anchor, e->active, utf8, len, true)); }

im_edit_result im_edit_type_over(im_edit *e, const char *utf8, size_t len) {
    const uint32_t at = e->active;
    if (e->anchor != at || at >= e->len || e->text[at] == '\n' || !len || utf8[0] == '\n') return im_edit_type(e, utf8, len);
    const uint32_t end = (uint32_t)im_breaks_next_grapheme(e->text, e->len, at);
    const bool begins = !(e->open && e->step_count);
    const im_edit_result done = forgets(e, bring(e, at, end, utf8, len, true));
    if (done == IM_EDIT_CHANGED && begins) { /* where Undo leaves the caret there */
        im_edit_step *s = &e->steps[e->step_count - 1u];
        s->anchor = s->active = end;
        s->side = 0u;
    }
    return done;
}

im_edit_result im_edit_paste(im_edit *e, const char *utf8, size_t len) { return forgets(e, bring(e, e->anchor, e->active, utf8, len, false)); }

im_edit_result im_edit_drop(im_edit *e, uint32_t at, const char *utf8, size_t len) {
    const uint32_t anchor = e->anchor, active = e->active;
    at = between(e, at);
    const im_edit_result done = bring(e, at, at, utf8, len, false); /* one that is refused was never in the text: the steps stay */
    if (done != IM_EDIT_CHANGED) return done;
    e->steps[e->step_count - 1u].anchor = anchor;
    e->steps[e->step_count - 1u].active = active;
    const im_edit_change *c = &e->changes[e->change_count - 1u];
    e->anchor = c->at;
    e->active = c->at + c->new_len;
    return done;
}

static arriving as_it_is(const im_edit *e, const char *utf8, size_t len) {
    return (arriving){.from = utf8, .len = len, .many_lines = e->many_lines || e->wraps, .units = UINT32_MAX};
}

im_edit_result im_edit_put(im_edit *e, const char *utf8, size_t len) {
    uint32_t start = im_edit_start(e);
    im_edit_result done = forgets(e, change(e, start, im_edit_end(e), as_it_is(e, utf8, len), false, e->anchor, e->active));
    if (done == IM_EDIT_CHANGED) e->anchor = start;
    return done;
}

im_edit_result im_edit_set_text(im_edit *e, const char *utf8, size_t len) {
    if (len == e->len) {
        uint32_t i = 0u;
        while (i < e->len && utf8[i] == e->text[i]) i++;
        if (i == e->len) {
            e->turn++;
            return IM_EDIT_SAME;
        }
    }
    im_edit_result done = forgets(e, change(e, 0u, e->len, as_it_is(e, utf8, len), false, 0u, 0u));
    if (done == IM_EDIT_CHANGED || done == IM_EDIT_SAME) {
        im_edit_forget(e);
        e->anchor = e->active = 0u;
    }
    return done;
}

static im_edit_result take_out(im_edit *e, uint32_t start, uint32_t end, bool join, uint32_t anchor, uint32_t active) {
    e->cut = false;
    return forgets(e, change(e, start, end, (arriving){.from = ""}, join, anchor, active));
}

/* Where Backspace erases from. A mark over a letter goes alone and leaves the letter; an emoji of several parts goes whole, but for a flag,
   which Windows shows as its two letters. */
static uint32_t before(const im_edit *e, uint32_t at) {
    uint32_t cluster = (uint32_t)im_breaks_prev_grapheme(e->text, e->len, at), last = at - 1u, cp, end;
    while (last > cluster && ((uint8_t)e->text[last] & 0xC0u) == 0x80u) last--;
    const uint32_t second = cluster + (uint32_t)im_utf8_decode(e->text + cluster, at - cluster, &cp);
    (void)im_utf8_decode(e->text + last, at - last, &end);
    /* Two signs side by side in one cluster are a flag: every other one has a joiner, a colour or a mark after the first. */
    const bool flag = second == last && im_unicode_general_category(end) == IM_GC_SO;
    return im_unicode_general_category(cp) == IM_GC_SO && !flag ? cluster : last;
}

im_edit_result im_edit_back(im_edit *e, bool word) {
    if (e->read_only) return IM_EDIT_SAME;
    if (e->anchor != e->active) return take_out(e, im_edit_start(e), im_edit_end(e), false, e->anchor, e->active);
    uint32_t at = e->active;
    if (!at) return IM_EDIT_SAME;
    uint32_t from = word ? (uint32_t)im_breaks_prev_word(e->text, e->len, at) : before(e, at);
    return take_out(e, from, at, !word, at, at);
}

im_edit_result im_edit_delete(im_edit *e, bool word) {
    if (e->read_only) return IM_EDIT_SAME;
    if (e->anchor != e->active) return take_out(e, im_edit_start(e), im_edit_end(e), false, e->anchor, e->active);
    uint32_t at = e->active;
    if (at == e->len) {
        e->open = false;
        return IM_EDIT_SAME;
    }
    uint32_t to = (uint32_t)(word ? im_breaks_next_word(e->text, e->len, at) : im_breaks_next_grapheme(e->text, e->len, at));
    return take_out(e, at, to, false, at, word ? to : at); /* a word that comes back is selected */
}

/* Put `len` bytes of `from` where `old` bytes stand at `at` in a text of `whole` bytes, and give its new length. */
static uint32_t swap(char *text, uint32_t whole, uint32_t at, uint32_t old, const char *from, uint32_t len) {
    if (len > old) copy_down(text + at + len, text + at + old, whole - at - old);
    else copy_up(text + at + len, text + at + old, whole - at - old);
    copy_up(text + at, from, len);
    return whole - old + len;
}

/* The changes of a step, in `text` of `len` bytes: back from the last, or on from the first. The new length. */
static uint32_t step_through(const im_edit *e, char *text, uint32_t len, uint32_t first, uint32_t end, bool back) {
    for (uint32_t i = 0u; i < end - first; i++) {
        const im_edit_change *c = &e->changes[back ? end - 1u - i : first + i];
        const char *old = e->kept + c->kept, *brought = old + c->old_len;
        len = back ? swap(text, len, c->at, c->new_len, old, c->old_len) : swap(text, len, c->at, c->old_len, brought, c->new_len);
    }
    return len;
}

/* A step back or on. A real TextBox asks its rule about that text too, which may be another rule than when the step was made. */
static im_edit_result step(im_edit *e, bool back) {
    e->cut = false;
    if (e->read_only || !(back ? im_edit_can_undo(e) : im_edit_can_redo(e))) return IM_EDIT_SAME;
    const uint32_t which = back ? e->step_done - 1u : e->step_done, first = e->steps[which].first;
    const uint32_t end = which + 1u < e->step_count ? e->steps[which + 1u].first : e->change_count;
    if (e->allow) {
        /* As large as the text, which has been this long before: there is always room. */
        char *whole = e->alloc.alloc(e->alloc.ctx, e->text_cap);
        if (!whole) return IM_EDIT_NO_MEMORY;
        copy_up(whole, e->text, e->len);
        const im_edit_result said = ask(e, whole, step_through(e, whole, e->len, first, end, back), e->text_cap);
        if (said != IM_EDIT_CHANGED) return forgets(e, said);
    }
    overtake_text(e);
    e->len = step_through(e, e->text, e->len, first, end, back);
    e->text[e->len] = '\0';
    e->step_done = back ? which : which + 1u;
    if (back) {
        e->anchor = e->steps[which].anchor;
        e->active = e->steps[which].active;
        e->side = e->steps[which].side;
    } else {
        const im_edit_change *last = &e->changes[end - 1u];
        e->side = 0u;
        e->anchor = e->active = last->at + last->new_len;
    }
    e->open = false;
    return IM_EDIT_CHANGED;
}

bool im_edit_can_undo(const im_edit *e) { return e->step_done > 0u; }
bool im_edit_can_redo(const im_edit *e) { return e->step_done < e->step_count; }

im_edit_result im_edit_undo(im_edit *e) { return step(e, true); }
im_edit_result im_edit_redo(im_edit *e) { return step(e, false); }

void im_edit_select(im_edit *e, uint32_t anchor, uint32_t active) {
    anchor = between(e, anchor);
    active = between(e, active);
    if (anchor != e->anchor || active != e->active) overtake(e);
    e->anchor = anchor;
    e->active = active;
}

void im_edit_move(im_edit *e, uint32_t anchor, uint32_t active) {
    im_edit_select(e, anchor, active);
    e->open = false;
}
