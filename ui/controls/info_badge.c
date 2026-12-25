/* InfoBadge.cpp and InfoBadge_themeresources.xaml of the pinned WinUI (MIT). */
#include "info_badge.h"
#include "text.h"

const char *im_template_info_badge(void) {
    return IM_INFO_BADGE_TEMPLATE_KEY;
}

typedef struct badge_style {
    enum im_brush_id background;
    im_icon_id symbol;
    bool font_symbol; /* WinUI takes this one from its symbol font, with a padding of its own */
} badge_style;

static badge_style style_of(im_info_badge_kind kind) {
    switch (kind) {
    case IM_INFO_BADGE_ATTENTION:
        return (badge_style){IM_BRUSH_SystemFillColorAttentionBrush, IM_ICON_ASTERISK, true};
    case IM_INFO_BADGE_INFORMATIONAL:
        return (badge_style){IM_BRUSH_SystemFillColorSolidNeutralBrush, IM_ICON_STATUS_CIRCLE_INFO, true};
    case IM_INFO_BADGE_SUCCESS:
        return (badge_style){IM_BRUSH_SystemFillColorSuccessBrush, IM_ICON_ACCEPT, false};
    case IM_INFO_BADGE_CAUTION:
        return (badge_style){IM_BRUSH_SystemFillColorCautionBrush, IM_ICON_IMPORTANT, false};
    case IM_INFO_BADGE_CRITICAL:
        return (badge_style){IM_BRUSH_SystemFillColorCriticalBrush, IM_ICON_CANCEL, false};
    default:
        return (badge_style){IM_BRUSH_InfoBadgeBackground, IM_ICON_NONE, false};
    }
}

static im_icon_id icon_of(const im_info_badge_options *o) {
    return o->symbol ? style_of(o->kind).symbol : o->icon;
}

static const char *im_state_info_badge(const im_info_badge_options *o) {
    if (o->value >= 0) return "Value";
    if (icon_of(o) != IM_ICON_NONE) return o->symbol && style_of(o->kind).font_symbol ? "FontIcon" : "Icon";
    return o->letter ? "FontIcon" : "Dot";
}

/* The digits of the number, shortened to the most the caller shows. */
static size_t write_number(const im_info_badge_options *o, char out[IM_INFO_BADGE_TEXT_MAX]) {
    bool more = o->most > 0 && o->value > o->most;
    uint32_t v = (uint32_t)(more ? o->most : o->value);
    char digits[10];
    size_t n = 0, len = 0;
    do digits[n++] = (char)('0' + v % 10u); while (v /= 10u);
    while (n) out[len++] = digits[--n];
    if (more) out[len++] = '+';
    return len;
}

static size_t write_letter(uint32_t cp, char out[IM_INFO_BADGE_TEXT_MAX]) {
    if (cp > 0x10FFFFu || (cp >= 0xD800u && cp <= 0xDFFFu)) return 0;
    size_t extra = cp < 0x80u ? 0 : cp < 0x800u ? 1 : cp < 0x10000u ? 2 : 3;
    static const uint8_t lead[4] = {0, 0xC0, 0xE0, 0xF0};
    out[0] = (char)(lead[extra] | (cp >> (6u * extra)));
    for (size_t i = 1; i <= extra; ++i) out[i] = (char)(0x80u | ((cp >> (6u * (extra - i))) & 0x3Fu));
    return extra + 1;
}

static im_fixed whole(im_fixed v) {
    return (im_fixed)(((int64_t)v + IM_ONE - 1) / IM_ONE * IM_ONE);
}

static im_fixed grown(im_fixed v, unsigned percent) {
    return (im_fixed)(((int64_t)v * percent + 50) / 100);
}

static im_fixed letter_line_height(const im_font *font, im_fixed size) {
    int32_t units = (int32_t)font->metrics.ascent - (int32_t)font->metrics.descent + (int32_t)font->metrics.line_gap;
    return im_font_scale_units(font, units > 0 ? units : font->hhea_height, size);
}

static im_text_style style_for(const im_info_badge_options *o, im_fixed size) {
    return (im_text_style){.font = o->font, .font_size = size, .wrap = IM_TEXT_NO_WRAP, .kerning = true,
                           .line_height = im_font_scale_units(o->font, o->font->hhea_height, size)};
}

static im_fixed number_size(const im_info_badge_options *o) {
    return grown(im_value(&o->palette, IM_VALUE_InfoBadgeValueFontSize)[0], o->text_scale);
}

/* The template: a grid as high as InfoBadgeMaxHeight allows, and never narrower than it is high. */
static bool measure(im_info_badge *b) {
    const im_info_badge_options *o = &b->options;
    const char *state = im_state_info_badge(o);
    bool value = state[0] == 'V', dot = state[0] == 'D';
    bool letter = !value && !dot && icon_of(o) == IM_ICON_NONE;
    b->text_len = value ? write_number(o, b->text) : letter ? write_letter(o->letter, b->text) : 0;
    b->text[b->text_len] = 0;
    im_fixed w = 0, h = 0;
    if (value || letter) {
        if (!o->font || !b->text_len || !o->alloc.alloc || !o->alloc.realloc || !o->alloc.free) return false;
        /* A font icon is 20 units until its box scales it. */
        im_text_style t = style_for(o, value ? number_size(o) : 20 * IM_ONE);
        if (letter) t.line_height = 0;
        if (!im_text_layout_measure(o->alloc, b->text, b->text_len, &t, &w, &h)) return false;
        if (value) {
            w = whole(w);
            h = whole(h);
        }
        if (w <= 0 || h <= 0) return false;
    } else if (!dot) {
        w = h = 20 * IM_ONE;
    }
    im_fixed pad[4], margin[4] = {0};
    for (int i = 0; i < 4; ++i) pad[i] = im_value(&o->palette, IM_VALUE_InfoBadgePadding)[i];
    if (!value && o->symbol && style_of(o->kind).font_symbol) {
        /* AttentionIconInfoBadgeStyle and InformationalIconInfoBadgeStyle set this padding. */
        pad[1] = 4 * IM_ONE;
        pad[3] = 2 * IM_ONE;
    }
    if (!dot) {
        enum im_value_id id = value ? IM_VALUE_ValueInfoBadgeTextMargin :
                              state[0] == 'F' ? IM_VALUE_IconInfoBadgeFontIconMargin : IM_VALUE_IconInfoBadgeIconMargin;
        for (int i = 0; i < 4; ++i) margin[i] = im_value(&o->palette, id)[i];
    }
    im_fixed left = pad[0] + margin[0], top = pad[1] + margin[1];
    im_fixed across = left + pad[2] + margin[2], down = top + pad[3] + margin[3];
    im_fixed most = im_value(&o->palette, IM_VALUE_InfoBadgeMaxHeight)[0];
    im_fixed least = im_value(&o->palette, IM_VALUE_InfoBadgeMinHeight)[0];
    if (value) most = grown(most, o->text_scale);
    im_fixed height = o->height ? o->height : dot ? least : value ? h + down : most;
    height = height > most ? most : height < least ? least : height;
    im_fixed room = height > down ? height - down : 0;
    if (!value && !dot) {
        w = whole((im_fixed)((int64_t)w * room / h));
        h = room;
    }
    im_fixed width = o->width ? o->width : dot ? 0 : w + across;
    if (!o->width && width < height) width = height;
    im_fixed narrow = im_value(&o->palette, IM_VALUE_InfoBadgeMinWidth)[0];
    if (width < narrow) width = narrow;
    b->width = width;
    b->height = height;
    im_fixed x = left + (width - across - w) / 2, y = top + (room > h ? (room - h) / 2 : 0);
    if (letter && width > across + w) x = whole(x);
    b->content = (im_rect){x, y, x + w, y + h};
    return true;
}

void im_info_badge_init(im_info_badge *badge) {
    if (!badge) return;
    *badge = (im_info_badge){.options = {.value = IM_INFO_BADGE_NO_VALUE, .text_scale = 100}};
}

static void removed(im_peer_tree *tree, im_peer_id id, IM_CONTEXT void *ctx) {
    im_info_badge *b = ctx;
    if (b->tree == tree && b->peer == id) {
        b->tree = NULL;
        b->peer = IM_PEER_NONE;
    }
}

void im_info_badge_destroy(im_info_badge *badge) {
    if (!badge) return;
    if (badge->tree) (void)im_peer_remove(badge->tree, badge->peer);
    im_info_badge_init(badge);
}

/* A dot or an icon says nothing by itself, so only a badge with text is an element for a screen reader. */
static uint32_t peer_flags(const im_info_badge *b) {
    return IM_PEER_STATE_ENABLED | (b->text_len ? IM_PEER_STATE_CONTROL_ELEMENT : 0u);
}

static im_peer_result publish(im_info_badge *live, const im_info_badge *src) {
    if (!live->tree) return IM_PEER_OK;
    im_peer_result r = im_peer_set_bounds(live->tree, live->peer, src->bounds);
    if (r == IM_PEER_OK && live->tree) r = im_peer_set_state_flags(live->tree, live->peer, peer_flags(src));
    return r == IM_PEER_OK && live->tree ? im_peer_set_content(live->tree, live->peer, src->text_len ? src->text : "", src->text_len) : r;
}

bool im_info_badge_update(im_info_badge *badge, const im_info_badge_options *options, uint32_t now_ms) {
    if (!badge || !options || options->value < IM_INFO_BADGE_NO_VALUE || options->most < 0 || options->width < 0 ||
        options->height < 0 || options->text_scale < 100 || options->text_scale > 300 ||
        (unsigned)options->kind > IM_INFO_BADGE_CRITICAL || (unsigned)options->density > 1u) return false;
    im_info_badge next = *badge;
    next.options = *options;
    if (!measure(&next)) return false;
    im_engine_states_init(&next.states, IM_ENGINE_TEMPLATE_INFO_BADGE, &options->palette);
    im_engine_states_go_to(&next.states, im_state_info_badge(options), now_ms);
    next.bounds.right = next.bounds.left + next.width;
    next.bounds.bottom = next.bounds.top + next.height;
    im_info_badge prev = *badge;
    if (publish(badge, &next) != IM_PEER_OK) {
        (void)publish(badge, &prev);
        return false;
    }
    next.tree = badge->tree;
    next.peer = badge->peer;
    *badge = next;
    return true;
}

bool im_info_badge_attach(im_info_badge *badge, im_rect owner, im_info_badge_corner corner, const im_fixed margin[4]) {
    static const im_fixed none[4];
    if (!badge || badge->width <= 0 || (unsigned)corner > IM_INFO_BADGE_BOTTOM_START) return false;
    if (!margin) margin = none;
    bool start = corner == IM_INFO_BADGE_TOP_START || corner == IM_INFO_BADGE_BOTTOM_START;
    bool top = corner == IM_INFO_BADGE_TOP_END || corner == IM_INFO_BADGE_TOP_START;
    bool left = start != badge->options.flow_rtl;
    im_fixed gap = margin[start ? 0 : 2];
    im_fixed x = left ? owner.left + gap : owner.right - gap - badge->width;
    im_fixed y = top ? owner.top + margin[1] : owner.bottom - margin[3] - badge->height;
    im_rect old_bounds = badge->bounds;
    badge->bounds = (im_rect){x, y, x + badge->width, y + badge->height};
    if (publish(badge, badge) != IM_PEER_OK) {
        badge->bounds = old_bounds;
        (void)publish(badge, badge);
        return false;
    }
    return true;
}

static int64_t pixels64(im_fixed dip, im_fixed scale) {
    return ((int64_t)dip * scale + IM_ONE / 2) / IM_ONE;
}

static im_fixed pixels(im_fixed dip, im_fixed scale) {
    return (im_fixed)pixels64(dip, scale);
}

static im_fixed clamp_fixed(int64_t v) {
    if (v < INT32_MIN) return INT32_MIN;
    if (v > INT32_MAX) return INT32_MAX;
    return (im_fixed)v;
}

/* Each brush has its own colour in the contrast theme, so no kind needs a rule of its own there. */
_Static_assert(IM_THEME_HIGH_CONTRAST == IM_CONTRAST, "the contrast theme moved");

bool im_info_badge_draw(const im_info_badge *badge, im_surface *surface) {
    if (!badge || !surface || !surface->pixels || surface->scale <= 0) return false;
    if (badge->width <= 0) return true;
    const im_info_badge_options *o = &badge->options;
    im_surface s = *surface;
    s.palette = o->palette;
    im_rect b = badge->bounds;
    im_rect r = s.transform ? b : (im_rect){pixels(b.left, s.scale), pixels(b.top, s.scale),
                                            pixels(b.right, s.scale), pixels(b.bottom, s.scale)};
    im_fixed radius = (r.bottom - r.top) / 2;
    im_fill(&s, r, (im_radii){radius, radius, radius, radius}, style_of(o->kind).background);
    uint32_t ink = im_brush_over(&o->palette, IM_BRUSH_InfoBadgeForeground, 0, r.bottom, s.scale);
    im_rect c = {b.left + badge->content.left, b.top + badge->content.top,
                 b.left + badge->content.right, b.top + badge->content.bottom};
    if (!badge->text_len) {
        im_icon_id icon = icon_of(o);
        if (icon == IM_ICON_NONE) return true;
        if (o->palette.theme == IM_CONTRAST && o->symbol) {
            im_rect plate = s.transform ? c : (im_rect){pixels(c.left, s.scale), pixels(c.top, s.scale),
                                                        pixels(c.right, s.scale), pixels(c.bottom, s.scale)};
            if (plate.right > plate.left && plate.bottom > plate.top)
                im_fill_argb(&s, plate, (im_radii){0}, o->palette.slot[IM_SLOT_COLOR_WINDOW]);
            ink = o->palette.slot[IM_SLOT_COLOR_WINDOW_TEXT];
        }
        return im_icon_draw(&s, o->alloc, icon, IM_ICON_REGULAR, c, ink, ink, o->flow_rtl);
    }
    im_fixed size = number_size(o);
    if (o->value < 0) {
        im_fixed line = whole(letter_line_height(o->font, 20 * IM_ONE));
        size = (im_fixed)((int64_t)20 * IM_ONE * (c.bottom - c.top) / line);
    }
    im_text_style t = style_for(o, s.transform ? size : pixels(size, s.scale));
    if (o->value < 0) t.line_height = 0;
    t.color = ink;
    im_text_layout text;
    if (!im_text_layout_build(&text, o->alloc, badge->text, badge->text_len, &t)) return false;
    im_fixed tx = s.transform ? c.left : pixels(c.left, s.scale);
    im_fixed ty = s.transform ? c.top : pixels(c.top, s.scale);
    if (o->palette.theme == IM_CONTRAST) {
        /* WinUI paints the contrast plate across the text element's layout box, shifted 0.5 DIP down for Value badges. */
        int64_t half = o->value >= 0 ? (s.transform ? IM_ONE / 2 : pixels64(IM_ONE / 2, s.scale)) : 0;
        int64_t pl = s.transform ? (int64_t)c.left : pixels64(c.left, s.scale);
        int64_t pt = (s.transform ? (int64_t)c.top : pixels64(c.top, s.scale)) + half;
        int64_t pr = s.transform ? (int64_t)c.right : pixels64(c.right, s.scale);
        int64_t pb = (s.transform ? (int64_t)c.bottom : pixels64(c.bottom, s.scale)) + half;
        im_fixed fl = clamp_fixed(pl), ft = clamp_fixed(pt), fr = clamp_fixed(pr), fb = clamp_fixed(pb);
        if (fr > fl && fb > ft)
            im_fill_argb(&s, (im_rect){fl, ft, fr, fb}, (im_radii){0}, o->palette.slot[IM_SLOT_COLOR_WINDOW]);
        t.color = o->palette.slot[IM_SLOT_COLOR_WINDOW_TEXT];
    }
    bool ok = im_text_layout_draw(&s, o->alloc, &text, &t, tx, ty);
    im_text_layout_destroy(&text);
    return ok;
}

bool im_info_badge_activate(im_info_badge *ctl) {
    if (!ctl || !ctl->owner) return false;
    ctl->owner(ctl->ctx);
    return true;
}

/* A finger needs more room than a badge has. */
static im_rect on_touch(im_rect r) {
    im_fixed x = IM_TOUCH_MIN_DIP * IM_ONE - (r.right - r.left), y = IM_TOUCH_MIN_DIP * IM_ONE - (r.bottom - r.top);
    if (x > 0) { r.left -= x / 2; r.right += x - x / 2; }
    if (y > 0) { r.top -= y / 2; r.bottom += y - y / 2; }
    return r;
}

/* The barrel button and the eraser are not a press. */
static bool on_pen(const im_input_event *e) {
    return !(e->pointer_valid_mask & IM_POINTER_HAS_PEN_FLAGS) ||
           !(e->pen_flags & (IM_PEN_FLAG_BARREL | IM_PEN_FLAG_ERASER));
}

static bool on_pointer(im_info_badge *b, const im_input_event *e, im_fixed scale) {
    im_rect r = e->device == IM_DEVICE_TOUCH ? on_touch(b->bounds) : b->bounds;
    int64_t x = (int64_t)e->dev_x * IM_ONE / scale, y = (int64_t)e->dev_y * IM_ONE / scale;
    bool inside = x >= r.left && x < r.right && y >= r.top && y < r.bottom;
    if (e->kind == IM_INPUT_POINTER_DOWN) {
        if (b->pressed || !inside || !b->owner || (e->device == IM_DEVICE_PEN && !on_pen(e))) return false;
        b->pressed = true;
        b->pointer = e->pointer_id;
        return true;
    }
    if (!b->pressed || e->pointer_id != b->pointer) return false;
    if (e->kind == IM_INPUT_POINTER_UP) {
        b->pressed = false;
        if (inside) (void)im_info_badge_activate(b);
    } else if (e->kind == IM_INPUT_POINTER_CANCEL) {
        b->pressed = false;
    }
    return true;
}

/* A badge is no tab stop, so a key only ends a press that is under way. */
static bool on_key(im_info_badge *b, const im_input_event *e) {
    if (!b->pressed || e->kind != IM_INPUT_KEY_DOWN || e->key != IM_VK_ESCAPE) return false;
    b->pressed = false;
    return true;
}

bool im_info_badge_input(im_info_badge *badge, const im_input_event *event, im_fixed scale) {
    if (!badge || !event || scale <= 0 || badge->width <= 0) return false;
    switch (event->kind) {
    case IM_INPUT_POINTER_MOVE:
    case IM_INPUT_POINTER_DOWN:
    case IM_INPUT_POINTER_UP:
    case IM_INPUT_POINTER_CANCEL:
        return on_pointer(badge, event, scale);
    case IM_INPUT_KEY_DOWN:
        return on_key(badge, event);
    case IM_INPUT_FOCUS_LOST:
        badge->pressed = false;
        return false;
    default:
        return false;
    }
}

im_peer_result im_info_badge_create_peer(im_info_badge *badge, im_peer_tree *tree, im_peer_id owner, im_peer_id *out_id) {
    if (!badge || !tree || !out_id) return IM_PEER_ERR_INVALID;
    if (badge->tree) {
        if (badge->tree != tree) return IM_PEER_ERR_TREE_MISMATCH;
        *out_id = badge->peer;
        return IM_PEER_OK;
    }
    im_peer_desc desc = {
        .role = IM_ROLE_TEXT, .class_name = "TextBlock",
        .inventory_id = IM_INFO_BADGE_INVENTORY_ID, .bounds = badge->bounds,
        .state_flags = peer_flags(badge),
        .content_text = badge->text, .content_text_len = badge->text_len,
        .on_removed = removed, .pattern_ctx = badge
    };
    im_peer_id id = IM_PEER_NONE;
    im_peer_result r = im_peer_create(tree, owner, &desc, &id);
    if (r != IM_PEER_OK) return r;
    badge->tree = tree;
    badge->peer = id;
    *out_id = id;
    return IM_PEER_OK;
}

im_peer_result im_info_badge_name_owner(const im_info_badge *badge, im_peer_tree *tree, im_peer_id owner,
                                        const char *name, size_t len) {
    if (!badge || !tree || (!name && len)) return IM_PEER_ERR_INVALID;
    const im_info_badge_options *o = &badge->options;
    if (o->value < 0 || !badge->text_len) return im_peer_set_name(tree, owner, name, len);
    if (len > SIZE_MAX - 2 - IM_INFO_BADGE_TEXT_MAX) return IM_PEER_ERR_INVALID;
    size_t size = len + 2 + badge->text_len;
    char *full = o->alloc.alloc(o->alloc.ctx, size);
    if (!full) return IM_PEER_ERR_NO_MEMORY;
    size_t n = 0;
    for (size_t i = 0; i < len; ++i) full[n++] = name[i];
    if (len) { full[n++] = ','; full[n++] = ' '; }
    for (size_t i = 0; i < badge->text_len; ++i) full[n++] = badge->text[i];
    im_peer_result r = im_peer_set_name(tree, owner, full, n);
    o->alloc.free(o->alloc.ctx, full, size);
    return r;
}
