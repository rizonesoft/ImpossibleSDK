/* Impossible UI: where a scroll view stands and how it moves. Portable, see scroller.h.
   Behaviour ported from pinned microsoft-ui-xaml (MIT), controls/dev/ScrollPresenter and controls/dev/ScrollView. */
#include "scroller.h"
#include "curve.h"

/* ScrollView.cpp: arrows go on by 0.15 of the viewport. The velocity that dies away to a rest of 30 units a second loses
   0.9995 of itself each second, so what is left of the way after a time is 0.0005 to its power. */
#define ARROW_NUM 15
#define ARROW_DEN 100
#define LEFT_AFTER_1_MS UINT64_C(4262445423) /* 0.0005 ^ 0.001, 2^32 = 1 */
#define REST_WAY ((int64_t)258664)           /* 30 / -ln(0.0005), 16.16: where the velocity is down to 30 */

/* What a finger leaves behind loses 0.95 of itself each second, ScrollPresenter's first inertia decay rate, to the same rest. */
#define FLING_AFTER_1_MS UINT64_C(4282119977) /* 0.05 ^ 0.001, 2^32 = 1 */
#define FLING_REST_WAY ((int64_t)656294)      /* 30 / -ln(0.05), 16.16 */
#define FLING_PER_VELOCITY INT64_C(1433695305) /* 1 / -ln(0.05), 2^32 = 1 */
#define FLING_RATE ((int64_t)196329)          /* -ln(0.05), 16.16 */
#define DECAY_RATE ((int64_t)498136)          /* -ln(0.0005), 16.16 */

/* A spring that is just not allowed to swing, measured on real WinUI: x(t) = (x0 + (v0 + w x0) t) e^(-w t). It draws a movement
   to a snap point with w = 12 a second, and back to the edge with 15. */
#define SETTLE_RATE 12
#define SETTLE_AFTER_1_MS UINT64_C(4243735693) /* e^-0.012, 2^32 = 1 */
#define BACK_RATE 15
#define BACK_AFTER_1_MS UINT64_C(4231023563) /* e^-0.015, 2^32 = 1 */
#define SPRING_ENDS (IM_ONE / 16)
/* A throw goes over the edge as if there were none for one picture, and never for longer than this. */
#define OVER_MS 30
/* Beyond the edge a finger moves the content by a quarter of its way. */
#define BEYOND 4

/* ScrollPresenter.cpp: 5 ms for each whole unit of way and 250 for each whole step of zoom, from 50 to 1000 ms. */
#define GLIDE_MS_PER_UNIT 5
#define GLIDE_MS_PER_ZOOM 250
#define GLIDE_MIN_MS 50
#define GLIDE_MAX_MS 1000
#define CHANGE_US_PER_UNIT 1350

/* Closer than this to the far edge counts as being there (ScrollPresenterAnchoring.cpp). */
#define EDGE ((im_fixed)6554)

static int64_t mul(int64_t a, int64_t b) {
    int64_t p = a * b;
    return p >= 0 ? (p + IM_ONE / 2) / IM_ONE : (p - IM_ONE / 2) / IM_ONE;
}

/* a * b / c, rounded to the nearest; a and b are 16.16 and below 2^31. */
static int64_t ratio(int64_t a, int64_t b, int64_t c) {
    if (c <= 0) return 0;
    int64_t p = a * b;
    return p >= 0 ? (p + c / 2) / c : (p - c / 2) / c;
}

/* Within two ends, and within what an im_fixed holds: content that is zoomed can be longer than that. */
static im_fixed keep(int64_t value, int64_t low, int64_t high) {
    if (high > INT32_MAX) high = INT32_MAX;
    if (value > high) value = high;
    return (im_fixed)(value < low ? low : value);
}

static im_fixed nearest(const im_scroller *s, int axis, im_fixed offset, im_fixed leaves);

static int64_t magnitude(int64_t value) { return value < 0 ? -value : value; }

/* A way across the screen as the content counts it, and back: from the right where that is where it begins. */
static im_fixed across(const im_scroller *s, im_fixed way) { return s->rtl ? keep(-(int64_t)way, -INT32_MAX, INT32_MAX) : way; }

void im_scroller_init(im_scroller *s) {
    if (!s) return;
    *s = (im_scroller){.zoom = IM_ONE, .min_zoom = IM_SCROLLER_MIN_ZOOM, .max_zoom = IM_SCROLLER_MAX_ZOOM, .enabled = true, .rails = true, .rail = -1};
    s->axis[0].enabled = s->axis[1].enabled = true;
    s->axis[0].left_point = s->axis[1].left_point = IM_FIXED_AUTO;
}

im_fixed im_scroller_max(const im_scroller *s, int axis) {
    if (!s || axis < 0 || axis > 1) return 0;
    return keep(mul(s->axis[axis].extent, s->zoom) - s->axis[axis].viewport, 0, INT32_MAX);
}

im_fixed im_scroller_place(const im_scroller *s, int axis, bool centred) {
    if (!s || axis < 0 || axis > 1) return 0;
    int64_t room = s->axis[axis].viewport - mul(s->axis[axis].extent, s->zoom);
    const bool right = axis == IM_SCROLLER_X && s->rtl;
    if (room > 0 && centred) return (im_fixed)(room / 2);
    if (right) return keep(room + (room > 0 ? 0 : s->axis[axis].offset), INT32_MIN, INT32_MAX);
    return room > 0 ? 0 : -s->axis[axis].offset;
}

/* Whether the user can move a direction. */
static bool free_to(const im_scroller *s, int i) { return s->enabled && s->axis[i].enabled; }

static void rest(im_scroller_axis *a) {
    a->motion = IM_SCROLLER_REST;
}

void im_scroller_stop(im_scroller *s) {
    if (!s) return;
    for (int i = 0; i < 2; i++) {
        rest(&s->axis[i]);
        s->axis[i].offset = keep(s->axis[i].offset, 0, im_scroller_max(s, i));
    }
    s->zooming = false;
}

/* Let the spring draw a direction from where it is to `to`, `velocity` being its own. */
static void draw_to(im_scroller_axis *a, im_scroller_motion motion, im_fixed to, int64_t velocity, uint32_t now_ms) {
    a->motion = motion;
    a->from = a->offset;
    a->to = to;
    a->pull = velocity + ((int64_t)a->from - to) * (motion == IM_SCROLLER_BACK ? BACK_RATE : SETTLE_RATE);
    a->start_ms = now_ms;
}

/* From beyond the edge back to it. False when it is not beyond one. */
static bool back(im_scroller *s, int i, int64_t velocity, uint32_t now_ms) {
    im_scroller_axis *a = &s->axis[i];
    const im_fixed most = im_scroller_max(s, i), edge = a->offset < 0 ? 0 : most;
    if (a->offset >= 0 && a->offset <= most) return false;
    if (s->reduced_motion) a->offset = edge;
    else draw_to(a, IM_SCROLLER_BACK, edge, velocity, now_ms);
    return true;
}

void im_scroller_hold(im_scroller *s, uint32_t now_ms) {
    if (!s) return;
    im_scroller_step(s, now_ms);
    rest(&s->axis[0]);
    rest(&s->axis[1]);
    s->zooming = false;
}

void im_scroller_let_go(im_scroller *s, uint32_t now_ms) {
    for (int i = 0; s && !s->dragging && i < 2; i++)
        if (s->axis[i].motion == IM_SCROLLER_REST) (void)back(s, i, 0, now_ms);
}

/* Put an offset in place at once, and shift what is under way by as much. */
static void shift(im_scroller *s, int i, int64_t by) {
    im_scroller_axis *a = &s->axis[i];
    im_fixed most = im_scroller_max(s, i);
    a->offset = keep(a->offset + by, 0, most);
    if (a->motion != IM_SCROLLER_REST) {
        a->from = keep(a->from + by, 0, most);
        a->to = keep(a->to + by, 0, most);
    }
}

void im_scroller_rebase(im_scroller *s, int axis, im_fixed by) {
    if (!s || axis < 0 || axis > 1) return;
    im_scroller_axis *a = &s->axis[axis];
    a->offset = keep((int64_t)a->offset + by, INT32_MIN + 1, INT32_MAX);
    if (a->motion == IM_SCROLLER_REST) return;
    a->from = keep((int64_t)a->from + by, INT32_MIN + 1, INT32_MAX);
    a->to = keep((int64_t)a->to + by, INT32_MIN + 1, INT32_MAX);
}

void im_scroller_resize(im_scroller *s, im_fixed viewport_w, im_fixed viewport_h, im_fixed extent_w, im_fixed extent_h) {
    if (!s) return;
    const im_fixed viewport[2] = {viewport_w, viewport_h}, extent[2] = {extent_w, extent_h};
    for (int i = 0; i < 2; i++) {
        im_scroller_axis *a = &s->axis[i];
        im_fixed vp = viewport[i] < 0 ? 0 : viewport[i], ex = extent[i] < 0 ? 0 : extent[i];
        bool far = a->anchor_ratio == IM_ONE && a->motion == IM_SCROLLER_REST && !s->dragging && im_scroller_max(s, i) - a->offset < EDGE;
        int64_t by = 0;
        if (far && ex > a->extent) by += mul((int64_t)ex - a->extent, s->zoom);
        if (far && vp < a->viewport) by += (int64_t)a->viewport - vp;
        a->viewport = vp;
        a->extent = ex;
        shift(s, i, by);
    }
}

void im_scroller_set_snap(im_scroller *s, int axis, const im_scroller_snap *snap) {
    if (!s || axis < 0 || axis > 1) return;
    s->axis[axis].snap = snap ? *snap : (im_scroller_snap){0};
}

/* Whether a point is not one to go on to from `leaves`, on the way to `offset`. */
static bool behind(im_fixed point, im_fixed offset, im_fixed leaves) {
    if (leaves == IM_FIXED_AUTO) return false;
    return offset >= leaves ? point <= leaves : point >= leaves;
}

/* The snap point for an offset. A wheel does not stay at the point that it set out from, `leaves`, but goes on to the next one in
   its direction, as the rules for an impulse in SnapPoint.cpp have it. */
static im_fixed closest(const im_scroller *s, int axis, im_fixed offset, im_fixed leaves) {
    const im_scroller_axis *a = &s->axis[axis];
    const im_scroller_snap *snap = &a->snap;
    int64_t lead = snap->align == IM_SCROLLER_ALIGN_CENTER ? a->viewport / 2 : snap->align == IM_SCROLLER_ALIGN_FAR ? a->viewport : 0;
    int64_t best = 0, far = INT64_MAX;
    const im_fixed most = im_scroller_max(s, axis);
    /* The nearer one; of two as near, the one before. */
    for (size_t i = 0; snap->values && i < snap->count; i++) {
        int64_t point = mul(snap->values[i], s->zoom) - lead, away = magnitude(offset - point);
        if (away < far && !behind(keep(point, 0, most), offset, leaves)) { best = point; far = away; }
    }
    if (snap->interval > 0 && snap->end >= snap->start) {
        int64_t at = ratio((int64_t)offset + lead, IM_ONE, s->zoom); /* in the content without zoom */
        int64_t in = at < snap->start ? snap->start : at > snap->end ? snap->end : at;
        int64_t back = in - snap->first, k = back >= 0 ? back / snap->interval : -((-back + snap->interval - 1) / snap->interval);
        for (int64_t n = k; n <= k + 1; n++) {
            int64_t value = snap->first + n * snap->interval;
            if (value < snap->start || value > snap->end) continue;
            int64_t point = mul(value, s->zoom) - lead, away = magnitude(offset - point);
            if (away < far && !behind(keep(point, 0, most), offset, leaves)) { best = point; far = away; }
        }
    }
    if (far == INT64_MAX) return leaves == IM_FIXED_AUTO ? offset : leaves;
    return keep(best, 0, most);
}

/* Optional points are for a throw alone. */
static im_fixed nearest(const im_scroller *s, int axis, im_fixed offset, im_fixed leaves) {
    return s->axis[axis].snap.reach > 0 ? offset : closest(s, axis, offset, leaves);
}

im_fixed im_scroller_snapped(const im_scroller *s, int axis, im_fixed offset) {
    return s && axis >= 0 && axis <= 1 ? nearest(s, axis, offset, IM_FIXED_AUTO) : offset;
}

static uint32_t glide_ms(int64_t whole, int64_t each) {
    int64_t ms = whole * each;
    return (uint32_t)(ms < GLIDE_MIN_MS ? GLIDE_MIN_MS : ms > GLIDE_MAX_MS ? GLIDE_MAX_MS : ms);
}

static uint32_t root(uint64_t value) {
    uint64_t r = 0;
    for (uint64_t bit = UINT64_C(1) << 31; bit; bit >>= 1)
        if ((r + bit) * (r + bit) <= value) r += bit;
    return (uint32_t)r;
}

/* Send both directions to their targets. False when they are there already. */
static bool go(im_scroller *s, const im_fixed target[2], bool animate, uint32_t now_ms) {
    int64_t way[2];
    bool moves = false;
    for (int i = 0; i < 2; i++) {
        way[i] = magnitude((int64_t)target[i] - s->axis[i].offset);
        moves = moves || way[i] != 0 || s->axis[i].motion != IM_SCROLLER_REST;
    }
    if (!moves) return false;
    s->zooming = false; /* one movement at a time: a zoom on its way would change the range of this one */
    int64_t x = way[0] / IM_ONE, y = way[1] / IM_ONE;
    uint32_t lasts = glide_ms(root((uint64_t)(x * x + y * y)), GLIDE_MS_PER_UNIT);
    for (int i = 0; i < 2; i++) {
        im_scroller_axis *a = &s->axis[i];
        rest(a);
        if (!animate || s->reduced_motion) a->offset = target[i];
        else if (way[i]) {
            a->motion = IM_SCROLLER_GLIDE;
            a->from = a->offset;
            a->to = target[i];
            a->start_ms = now_ms;
            a->duration_ms = lasts;
        }
    }
    return true;
}

bool im_scroller_to(im_scroller *s, im_fixed x, im_fixed y, unsigned how, uint32_t now_ms) {
    if (!s) return false;
    im_fixed target[2] = {x, y};
    for (int i = 0; i < 2; i++) {
        target[i] = keep(target[i], 0, im_scroller_max(s, i));
        if (!(how & IM_SCROLLER_PAST_POINTS)) target[i] = im_scroller_snapped(s, i, target[i]);
    }
    return go(s, target, how & IM_SCROLLER_ANIMATE, now_ms);
}

/* Where a direction will come to rest. */
static im_fixed heading(const im_scroller_axis *a) {
    return a->motion == IM_SCROLLER_REST ? a->offset : a->to;
}

bool im_scroller_by(im_scroller *s, im_fixed dx, im_fixed dy, unsigned how, uint32_t now_ms) {
    if (!s) return false;
    im_scroller_step(s, now_ms);
    int64_t x = (int64_t)heading(&s->axis[0]) + dx, y = (int64_t)heading(&s->axis[1]) + dy;
    return im_scroller_to(s, keep(x, 0, INT32_MAX), keep(y, 0, INT32_MAX), how, now_ms);
}

/* The rest of a way after a time, 2^32 = 1. */
static uint64_t left_after(uint32_t ms, uint64_t power) {
    uint64_t left = UINT64_C(1) << 32;
    if (ms > 16000u) return 0;
    for (; ms; ms >>= 1) {
        if (ms & 1u) left = (left * power) >> 32;
        power = (power * power) >> 32;
    }
    return left;
}

static bool has_points(const im_scroller_axis *a) {
    return a->snap.reach <= 0 && ((a->snap.values && a->snap.count) || (a->snap.interval > 0 && a->snap.end >= a->snap.start));
}

/* A value times a part of 2^30, for values up to 2^46. */
static int64_t part_of(int64_t value, int64_t part) {
    const bool minus = value < 0;
    const uint64_t v = (uint64_t)magnitude(value), p = (uint64_t)part;
    const uint64_t r = ((v >> 16) * p + (((v & 0xFFFFu) * p) >> 16)) >> 14;
    return minus ? -(int64_t)r : (int64_t)r;
}

/* No further beyond an edge than the viewport is long. */
static im_fixed within(int64_t offset, const im_scroller_axis *a, im_fixed most) {
    return keep(offset, -(int64_t)a->viewport, (int64_t)most + a->viewport);
}

/* Go on by a distance with the velocity of a key, or with the turn of the wheel. False at the edge. */
static bool push(im_scroller *s, int i, int64_t distance, im_scroller_motion motion, uint32_t now_ms) {
    im_scroller_axis *a = &s->axis[i];
    /* The point that a wheel sets out from counts until the view is at rest again. */
    if (a->motion != IM_SCROLLER_TURN || !has_points(a))
        a->left_point = has_points(a) && a->motion == IM_SCROLLER_REST && im_scroller_snapped(s, i, a->offset) == a->offset ? a->offset : IM_FIXED_AUTO;
    const int64_t asked = (int64_t)heading(a) + distance;
    im_fixed goes = keep(asked, 0, im_scroller_max(s, i));
    im_fixed target = nearest(s, i, goes, motion == IM_SCROLLER_TURN ? a->left_point : IM_FIXED_AUTO);
    /* Another notch on the way to the same snap point starts the turn again. */
    if (target == heading(a) && (motion != IM_SCROLLER_TURN || a->motion != IM_SCROLLER_TURN)) return false;
    s->zooming = false;
    rest(a);
    if (s->reduced_motion) { a->offset = target; return true; }
    if (motion == IM_SCROLLER_DECAY && has_points(a)) {
        int64_t velocity = mul(magnitude((int64_t)goes - a->offset) + REST_WAY, DECAY_RATE);
        draw_to(a, IM_SCROLLER_SETTLE, target, goes < a->offset ? -velocity : velocity, now_ms);
        return true;
    }
    a->motion = motion;
    a->from = a->offset;
    a->to = target;
    a->whole = keep(magnitude((int64_t)target - a->offset) + REST_WAY, 0, INT32_MAX);
    a->start_ms = now_ms;
    a->duration_ms = IM_SCROLLER_TURN_MS;
    /* What the edge cuts off the way of a view inside another one it cuts off the time as well. A view of its own keeps the whole time. */
    if (s->outer && motion == IM_SCROLLER_TURN && goes != asked) {
        const int64_t part = ratio(IM_SCROLLER_TURN_MS, magnitude((int64_t)goes - a->from), magnitude(asked - a->from));
        a->duration_ms = part < 1 ? 1u : (uint32_t)part;
    }
    return true;
}

bool im_scroller_change(im_scroller *s, int axis, im_fixed to, uint32_t now_ms) {
    if (!s || axis < 0 || axis > 1) return false;
    im_scroller_step(s, now_ms);
    im_scroller_axis *a = &s->axis[axis];
    to = keep(to, 0, im_scroller_max(s, axis));
    if (to == a->offset && a->motion == IM_SCROLLER_REST) return false;
    s->zooming = false;
    rest(a);
    const int64_t lasts = magnitude((int64_t)to - a->offset) * CHANGE_US_PER_UNIT / (1000 * (int64_t)IM_ONE);
    if (s->reduced_motion || to == a->offset) { a->offset = to; return true; }
    a->motion = IM_SCROLLER_CHANGE;
    a->from = a->offset;
    a->to = to;
    a->start_ms = now_ms;
    a->duration_ms = lasts < IM_SCROLLER_CHANGE_MIN_MS ? IM_SCROLLER_CHANGE_MIN_MS : (uint32_t)lasts;
    return true;
}

void im_scroller_recount(im_scroller *s, int axis, im_fixed by) {
    if (!s || axis < 0 || axis > 1) return;
    im_scroller_axis *a = &s->axis[axis];
    a->offset = keep((int64_t)a->offset + by, INT32_MIN, INT32_MAX);
    a->from = keep((int64_t)a->from + by, INT32_MIN, INT32_MAX);
    a->to = keep((int64_t)a->to + by, INT32_MIN, INT32_MAX);
    if (a->left_point != IM_FIXED_AUTO) a->left_point = keep((int64_t)a->left_point + by, -INT32_MAX, INT32_MAX);
}

bool im_scroller_push(im_scroller *s, int axis, im_fixed to, uint32_t now_ms) {
    if (!s || axis < 0 || axis > 1) return false;
    im_scroller_step(s, now_ms);
    return free_to(s, axis) && push(s, axis, (int64_t)to - heading(&s->axis[axis]), IM_SCROLLER_DECAY, now_ms);
}

bool im_scroller_take_key(im_scroller *s, im_scroller_key key, uint32_t now_ms) {
    if (!s) return false;
    im_scroller_step(s, now_ms);
    /* Left goes to the left. ScrollView.cpp:2322 means that too, but its AddScrollVelocity takes the way for one from the left,
       so that with animations real WinUI goes the other way from the right, and stands still at both edges. */
    bool back = key == IM_SCROLLER_UP || key == (s->rtl ? IM_SCROLLER_RIGHT : IM_SCROLLER_LEFT) || key == IM_SCROLLER_PAGE_UP;
    int i = key == IM_SCROLLER_LEFT || key == IM_SCROLLER_RIGHT ? IM_SCROLLER_X : IM_SCROLLER_Y;
    if (key == IM_SCROLLER_HOME || key == IM_SCROLLER_END) {
        im_fixed target[2] = {heading(&s->axis[0]), heading(&s->axis[1])};
        bool end = key == IM_SCROLLER_END;
        if (!free_to(s, i)) {
            i = IM_SCROLLER_X;
            if (s->rtl) end = !end;
        }
        im_fixed goal = im_scroller_snapped(s, i, end ? im_scroller_max(s, i) : 0);
        if (!free_to(s, i) || goal == target[i]) return false;
        target[i] = goal;
        return go(s, target, true, now_ms);
    }
    if (!free_to(s, i)) return false;
    bool page = key == IM_SCROLLER_PAGE_UP || key == IM_SCROLLER_PAGE_DOWN;
    int64_t way = page ? s->axis[i].viewport : ratio(s->axis[i].viewport, ARROW_NUM, ARROW_DEN);
    return push(s, i, back ? -way : way, IM_SCROLLER_DECAY, now_ms);
}

/* The offset that keeps what is under `at` of the viewport in its place while the zoom goes from one value to another. */
static im_fixed around(const im_scroller *s, int i, im_fixed offset, im_fixed at, im_fixed from, im_fixed to) {
    int64_t most = mul(s->axis[i].extent, to) - s->axis[i].viewport;
    return keep(ratio((int64_t)offset + at, to, from) - at, 0, most < 0 ? 0 : most);
}

static void zoom_now(im_scroller *s, im_fixed zoom) {
    im_fixed x = around(s, 0, s->zoom_offset_x, s->zoom_x, s->zoom_from, zoom);
    im_fixed y = around(s, 1, s->zoom_offset_y, s->zoom_y, s->zoom_from, zoom);
    s->zoom = zoom;
    s->axis[0].offset = x;
    s->axis[1].offset = y;
}

static bool zoom_to(im_scroller *s, im_fixed zoom, im_fixed x, im_fixed y, bool animate, bool turned, uint32_t now_ms) {
    im_fixed to = keep(zoom, s->min_zoom, s->max_zoom);
    if (to == s->zoom && !s->zooming) return false;
    im_scroller_stop(s);
    s->zoom_from = s->zoom;
    s->zoom_to = to;
    s->zoom_x = s->rtl ? keep((int64_t)s->axis[0].viewport - x, INT32_MIN, INT32_MAX) : x;
    s->zoom_y = y;
    s->zoom_offset_x = s->axis[0].offset;
    s->zoom_offset_y = s->axis[1].offset;
    if (!animate || s->reduced_motion) {
        zoom_now(s, to);
        return true;
    }
    s->zooming = true;
    s->zoom_start_ms = now_ms;
    s->zoom_turned = turned;
    s->zoom_duration_ms = turned ? IM_SCROLLER_TURN_MS : glide_ms(magnitude((int64_t)to - s->zoom_from) / IM_ONE, GLIDE_MS_PER_ZOOM);
    return true;
}

bool im_scroller_zoom(im_scroller *s, im_fixed zoom, im_fixed x, im_fixed y, bool animate, uint32_t now_ms) {
    if (!s) return false;
    im_scroller_step(s, now_ms);
    return zoom_to(s, zoom, x, y, animate, false, now_ms);
}

bool im_scroller_take_wheel(im_scroller *s, int32_t dx, int32_t dy, bool ctrl, im_fixed x, im_fixed y, uint32_t now_ms) {
    if (!s) return false;
    im_scroller_step(s, now_ms);
    if (ctrl && s->enabled && s->zoom_enabled && dy) {
        int64_t times = IM_ONE + ratio((int64_t)magnitude(dy) * IM_ONE, IM_SCROLLER_WHEEL_ZOOM, 120 * (int64_t)IM_ONE);
        im_fixed was = s->zooming ? s->zoom_to : s->zoom;
        im_fixed zoom = keep(dy > 0 ? mul(was, times) : ratio(was, IM_ONE, times), s->min_zoom, s->max_zoom);
        return zoom != was && zoom_to(s, zoom, x, y, true, true, now_ms);
    }
    /* A wheel turned away from the user goes back; one tilted to the right goes on. */
    const int64_t turned[2] = {s->rtl ? -(int64_t)dx : dx, -(int64_t)dy};
    int32_t left[2] = {0, 0};
    bool moved = false;
    for (int i = 0; i < 2; i++) {
        im_scroller_axis *a = &s->axis[i];
        if (!turned[i]) continue;
        bool back = turned[i] < 0;
        bool room = free_to(s, i) && (back ? heading(a) > 0 : heading(a) < im_scroller_max(s, i));
        if (!room) {
            a->wheel_rest = 0;
            if (a->chain != IM_SCROLLER_CHAIN_NEVER) left[i] = i ? dy : dx;
            continue;
        }
        if ((a->wheel_rest < 0) != back) a->wheel_rest = 0;
        const int64_t notch = s->notch > 0 ? mul(a->viewport, s->notch) : IM_SCROLLER_WHEEL_NOTCH;
        int64_t sum = a->wheel_rest + turned[i] * notch, way = sum / 120;
        a->wheel_rest = sum % 120;
        if (push(s, i, way, IM_SCROLLER_TURN, now_ms)) moved = true;
    }
    if ((left[0] || left[1]) && s->outer) {
        /* Only a zoom asks where the wheel is turned, and that is never handed on. */
        moved = im_scroller_take_wheel(s->outer, left[0], left[1], false, 0, 0, now_ms) || moved;
    }
    return moved;
}

void im_scroller_drag_start(im_scroller *s, uint32_t now_ms) {
    if (!s) return;
    im_scroller_hold(s, now_ms);
    s->dragging = true;
    s->rail = -1;
    s->set_out = false;
}

bool im_scroller_drag(im_scroller *s, im_fixed dx, im_fixed dy) {
    if (!s || !s->dragging) return false;
    im_fixed by[2] = {across(s, dx), dy};
    if (s->rails && !s->set_out && (dx || dy)) {
        /* It sets out straight when one direction is more than twice the other. */
        if (magnitude(dx) > 2 * magnitude(dy)) s->rail = IM_SCROLLER_X;
        else if (magnitude(dy) > 2 * magnitude(dx)) s->rail = IM_SCROLLER_Y;
    }
    s->set_out = s->set_out || dx || dy;
    im_fixed left[2] = {0, 0};
    bool moved = false;
    for (int i = 0; i < 2; i++) {
        im_scroller_axis *a = &s->axis[i];
        if (s->rail >= 0 && s->rail != i) continue;
        im_fixed was = a->offset;
        const im_fixed most = im_scroller_max(s, i);
        const bool passes = s->outer && a->chain != IM_SCROLLER_CHAIN_NEVER;
        if (free_to(s, i) && (passes || !most)) a->offset = keep((int64_t)was - by[i], 0, most);
        else if (free_to(s, i)) a->offset = keep((int64_t)was - ((was < 0 && by[i] > 0) || (was > most && by[i] < 0) ? by[i] / BEYOND : by[i]), -(int64_t)a->viewport, (int64_t)most + a->viewport);
        if (passes) left[i] = keep((int64_t)by[i] + a->offset - was, -INT32_MAX, INT32_MAX);
        moved = moved || a->offset != was;
    }
    if (s->outer && (left[0] || left[1])) {
        if (!s->outer->dragging) {
            im_scroller_stop(s->outer);
            s->outer->dragging = true;
            s->outer->rail = -1;
            s->outer->set_out = false;
        }
        moved = im_scroller_drag(s->outer, across(s, left[0]), left[1]) || moved;
    }
    return moved;
}

/* Let a throw lose the same part of its velocity in each moment, and go to an optional point where that changes the way little. */
static void brake(im_scroller *s, int i, im_fixed velocity, uint32_t now_ms) {
    im_scroller_axis *a = &s->axis[i];
    const int64_t v = magnitude(velocity), square = v * v;
    int64_t way = square / (2 * (int64_t)s->brake), goes = (int64_t)a->offset + (velocity > 0 ? -way : way);
    const uint32_t lasts = (uint32_t)(v * 1000 / s->brake);
    if (s->reduced_motion) way = goes = 0;
    if (!way || !lasts) return;
    if (a->snap.reach > 0) {
        const int64_t point = closest(s, i, keep(goes, 0, im_scroller_max(s, i)), IM_FIXED_AUTO);
        if (magnitude(point - goes) <= mul(way, a->snap.reach)) goes = point;
    }
    a->motion = IM_SCROLLER_BRAKE;
    a->from = a->offset;
    a->to = keep(goes, INT32_MIN / 2, INT32_MAX / 2);
    a->start_ms = now_ms;
    a->duration_ms = lasts;
}

void im_scroller_drag_end(im_scroller *s, im_fixed velocity_x, im_fixed velocity_y, uint32_t now_ms) {
    if (!s || !s->dragging) return;
    const im_fixed velocity[2] = {across(s, velocity_x), velocity_y};
    im_fixed left[2] = {0, 0};
    s->dragging = false;
    for (int i = 0; i < 2; i++) {
        im_scroller_axis *a = &s->axis[i];
        if (back(s, i, 0, now_ms)) continue; /* let go beyond the edge, whatever its velocity */
        const bool held = s->rail >= 0 && s->rail != i;
        if (has_points(a) && free_to(s, i)) { /* however slowly it was let go, it comes to rest at a point */
            const int64_t v = held ? 0 : velocity[i], way = (magnitude(v) * FLING_PER_VELOCITY) >> 32;
            const im_fixed ends = im_scroller_snapped(s, i, keep(a->offset + (v > 0 ? -way : way), 0, im_scroller_max(s, i)));
            if (ends == a->offset) continue;
            if (s->reduced_motion) a->offset = ends;
            else draw_to(a, IM_SCROLLER_SETTLE, ends, -v, now_ms);
            continue;
        }
        if (!velocity[i] || held) continue;
        im_fixed most = im_scroller_max(s, i);
        /* A finger that goes up takes the content on. */
        bool room = free_to(s, i) && (velocity[i] > 0 ? a->offset > 0 : a->offset < most);
        if (!room) {
            if (a->chain != IM_SCROLLER_CHAIN_NEVER) left[i] = velocity[i];
            continue;
        }
        if (s->brake > 0) {
            brake(s, i, velocity[i], now_ms);
            continue;
        }
        if (s->reduced_motion) continue;
        int64_t whole = (magnitude(velocity[i]) * FLING_PER_VELOCITY) >> 32, way = whole - FLING_REST_WAY;
        if (way <= 0) continue;
        im_fixed goes = keep(a->offset + (velocity[i] > 0 ? -way : way), 0, most);
        a->motion = IM_SCROLLER_FLING;
        a->from = a->offset;
        a->to = goes;
        a->whole = (im_fixed)whole;
        a->start_ms = now_ms;
    }
    s->rail = -1;
    if (s->outer && s->outer->dragging) im_scroller_drag_end(s->outer, across(s, left[0]), left[1], now_ms);
}

/* The offset with which an element is in view, after ComputeZoomedOffsetWithMinimalChange. */
static im_fixed in_view(im_fixed offset, im_fixed viewport, int64_t from, int64_t to) {
    int64_t end = (int64_t)offset + viewport;
    bool above = from < offset && to < end, below = to > end && from > offset, larger = to - from > viewport;
    int64_t goal = offset;
    if ((above && !larger) || (below && larger)) goal = from;
    else if (above || below) goal = to - viewport;
    return keep(goal, INT32_MIN, INT32_MAX);
}

bool im_scroller_into_view(im_scroller *s, im_rect target, const im_scroller_view_options *options, uint32_t now_ms) {
    im_scroller_view_options o = options ? *options : (im_scroller_view_options){IM_FIXED_AUTO, IM_FIXED_AUTO, 0, 0, true, true};
    bool moved = false;
    for (; s; s = s->outer) {
        im_scroller_step(s, now_ms);
        int64_t from[2] = {target.left, target.top}, to[2] = {target.right, target.bottom};
        const im_fixed part[2] = {o.ratio_x, o.ratio_y};
        im_fixed *off[2] = {&o.offset_x, &o.offset_y}, goal[2];
        bool seen = true;
        for (int i = 0; i < 2; i++) {
            const im_scroller_axis *a = &s->axis[i];
            im_fixed most = im_scroller_max(s, i);
            if (part[i] != IM_FIXED_AUTO) {
                int64_t room = ratio(a->viewport, IM_ONE, s->zoom);
                from[i] += mul(to[i] - from[i] - room, keep(part[i], 0, IM_ONE));
                to[i] = from[i] + room;
            }
            int64_t zoomed = mul(from[i], s->zoom), size = mul(to[i] - from[i], s->zoom);
            int64_t place = keep(in_view(a->offset, a->viewport, zoomed, zoomed + size), 0, most);
            int64_t used = *off[i] > 0 ? (place < *off[i] ? place : *off[i]) : (most - place < -(int64_t)*off[i] ? place - most : *off[i]);
            goal[i] = keep(place - used, 0, most);
            if (o.snap) goal[i] = im_scroller_snapped(s, i, goal[i]);
            /* The outer view does not make up for the part of the shift that this one took. */
            from[i] = zoomed - goal[i] - used;
            to[i] = from[i] + (size < a->viewport ? size : a->viewport);
            seen = seen && from[i] <= a->viewport && to[i] >= 0;
            *off[i] = (im_fixed)(*off[i] - used);
        }
        if (goal[0] != s->axis[0].offset || goal[1] != s->axis[1].offset) moved = go(s, goal, o.animate, now_ms) || moved;
        if (!seen) break;
        if (s->outer && s->outer->rtl != s->rtl) { /* the same place, counted from the other side */
            const int64_t near = s->axis[0].viewport - to[0];
            to[0] = s->axis[0].viewport - from[0];
            from[0] = near;
            o.offset_x = keep(-(int64_t)o.offset_x, -INT32_MAX, INT32_MAX);
            if (o.ratio_x != IM_FIXED_AUTO) o.ratio_x = IM_ONE - keep(o.ratio_x, 0, IM_ONE);
        }
        target = (im_rect){keep(from[0] + s->outer_x, INT32_MIN, INT32_MAX), keep(from[1] + s->outer_y, INT32_MIN, INT32_MAX),
                           keep(to[0] + s->outer_x, INT32_MIN, INT32_MAX), keep(to[1] + s->outer_y, INT32_MIN, INT32_MAX)};
    }
    return moved;
}

im_rect im_scroller_seen(const im_scroller *s, im_rect target) {
    if (!s) return target;
    im_fixed x = heading(&s->axis[0]), y = heading(&s->axis[1]);
    return (im_rect){keep(mul(target.left, s->zoom) - x, INT32_MIN, INT32_MAX), keep(mul(target.top, s->zoom) - y, INT32_MIN, INT32_MAX),
                     keep(mul(target.right, s->zoom) - x, INT32_MIN, INT32_MAX), keep(mul(target.bottom, s->zoom) - y, INT32_MIN, INT32_MAX)};
}

/* Whether a direction holds on to an element: not at the near edge with a ratio of 0, not at the far one with 1. */
static bool holds(const im_scroller *s, int i) {
    const im_scroller_axis *a = &s->axis[i];
    if (a->anchor_ratio == IM_FIXED_AUTO || a->motion == IM_SCROLLER_GLIDE || s->zooming) return false;
    if (a->anchor_ratio == 0) return a->offset >= EDGE;
    return a->anchor_ratio != IM_ONE || im_scroller_max(s, i) - a->offset >= EDGE;
}

int im_scroller_pick_anchor(const im_scroller *s, const im_scroller_anchor *places, size_t count) {
    if (!s || !places) return -1;
    const bool held[2] = {holds(s, 0), holds(s, 1)};
    if (!held[0] && !held[1]) return -1;
    int64_t from[2], room[2];
    for (int i = 0; i < 2; i++) {
        from[i] = ratio(s->axis[i].offset, IM_ONE, s->zoom);
        room[i] = ratio(s->axis[i].viewport, IM_ONE, s->zoom);
    }
    int best = -1;
    uint64_t closest = UINT64_MAX;
    for (size_t n = 0; n < count && n <= INT32_MAX; n++) {
        const int64_t near[2] = {places[n].near_x, places[n].near_y}, far[2] = {places[n].far_x, places[n].far_y};
        uint64_t sum = 0;
        bool seen = true;
        for (int i = 0; i < 2; i++) {
            seen = seen && near[i] <= from[i] + room[i] && far[i] >= from[i];
            if (!held[i]) continue;
            int64_t point = from[i] + mul(room[i], s->axis[i].anchor_ratio);
            /* In 1/16 of a unit, so that four squares fit. */
            uint64_t a = (uint64_t)magnitude(point - near[i]) >> 12, b = (uint64_t)magnitude(point - far[i]) >> 12;
            sum += a * a + b * b;
        }
        if (seen && sum <= closest) {
            closest = sum;
            best = (int)n;
        }
    }
    return best;
}

void im_scroller_keep_anchor(im_scroller *s, const im_scroller_anchor *before, const im_scroller_anchor *after) {
    if (!s || !before || !after) return;
    const im_fixed was[2][2] = {{before->near_x, before->far_x}, {before->near_y, before->far_y}};
    const im_fixed is[2][2] = {{after->near_x, after->far_x}, {after->near_y, after->far_y}};
    for (int i = 0; i < 2; i++) {
        if (!holds(s, i)) continue;
        im_fixed part = s->axis[i].anchor_ratio;
        int64_t old = was[i][0] + mul((int64_t)was[i][1] - was[i][0], part), now = is[i][0] + mul((int64_t)is[i][1] - is[i][0], part);
        shift(s, i, mul(now - old, s->zoom));
    }
}

/* The two ways to an end in a fixed time: that of ScrollTo and ZoomTo, and that of the wheel. */
static im_fixed glided(im_fixed from, im_fixed to, uint32_t ms, uint32_t lasts) {
    return im_spline_lerp_fixed_ratio(from, to, IM_SCROLLER_GLIDE_X1, IM_SCROLLER_GLIDE_Y1, IM_SCROLLER_GLIDE_X2, IM_SCROLLER_GLIDE_Y2, ms, lasts);
}

static im_fixed changed(im_fixed from, im_fixed to, uint32_t ms, uint32_t lasts) {
    return im_spline_lerp_fixed_ratio(from, to, IM_SCROLLER_CHANGE_X1, IM_SCROLLER_CHANGE_Y1, IM_SCROLLER_CHANGE_X2, IM_SCROLLER_CHANGE_Y2, ms, lasts);
}

static im_fixed turned(im_fixed from, im_fixed to, uint32_t ms, uint32_t lasts) {
    return im_lerp_fixed_q30(from, to, im_sine_out_q30_ratio(ms, lasts));
}

bool im_scroller_step(im_scroller *s, uint32_t now_ms) {
    if (!s) return false;
    bool busy = false;
    if (s->zooming) {
        uint32_t ms = im_anim_elapsed_ms(s->zoom_start_ms, now_ms);
        if (s->reduced_motion || ms >= s->zoom_duration_ms) {
            zoom_now(s, s->zoom_to);
            s->zooming = false;
        } else {
            zoom_now(s, s->zoom_turned ? turned(s->zoom_from, s->zoom_to, ms, s->zoom_duration_ms) : glided(s->zoom_from, s->zoom_to, ms, s->zoom_duration_ms));
            busy = true;
        }
    }
    for (int i = 0; i < 2; i++) {
        im_scroller_axis *a = &s->axis[i];
        uint32_t ms = im_anim_elapsed_ms(a->start_ms, now_ms);
        if (s->reduced_motion && a->motion != IM_SCROLLER_REST) {
            a->offset = a->motion == IM_SCROLLER_BRAKE ? keep(a->to, 0, im_scroller_max(s, i)) : a->to;
            rest(a);
        } else if (a->motion == IM_SCROLLER_GLIDE || a->motion == IM_SCROLLER_TURN || a->motion == IM_SCROLLER_CHANGE) {
            if (ms >= a->duration_ms) {
                a->offset = a->to;
                rest(a);
            } else a->offset = a->motion == IM_SCROLLER_TURN ? turned(a->from, a->to, ms, a->duration_ms)
                             : a->motion == IM_SCROLLER_CHANGE ? changed(a->from, a->to, ms, a->duration_ms) : glided(a->from, a->to, ms, a->duration_ms);
        } else if (a->motion == IM_SCROLLER_BRAKE) {
            const im_fixed most = im_scroller_max(s, i);
            const int64_t left = ms >= a->duration_ms ? 0 : a->duration_ms - ms, whole = a->duration_ms;
            const int64_t at = a->to - ((int64_t)a->to - a->from) * left / whole * left / whole;
            a->offset = keep(at, 0, most); /* it stops at the edge */
            if (!left || a->offset != at) rest(a);
        } else if (a->motion == IM_SCROLLER_SETTLE || a->motion == IM_SCROLLER_BACK) {
            const int64_t left = (int64_t)(left_after(ms, a->motion == IM_SCROLLER_BACK ? BACK_AFTER_1_MS : SETTLE_AFTER_1_MS) >> 2);
            const int64_t apart = (int64_t)a->from - a->to, drawn = ms > 16000u ? 0 : a->pull * ms / 1000;
            /* Neither part is larger than 2^33 where anything is left of it, so each is taken in two steps. */
            if (ms > 16000u || part_of(magnitude(apart), left) + part_of(magnitude(drawn), left) < SPRING_ENDS) {
                a->offset = a->to;
                rest(a);
            } else a->offset = within(a->to + part_of(apart, left) + part_of(drawn, left), a, im_scroller_max(s, i));
        } else if (a->motion != IM_SCROLLER_REST) {
            /* The way that the velocity would go, of which a part is left where it is taken for standing still. */
            int64_t way = magnitude((int64_t)a->to - a->from), whole = a->whole;
            uint64_t left = left_after(ms, a->motion == IM_SCROLLER_DECAY ? LEFT_AFTER_1_MS : FLING_AFTER_1_MS);
            int64_t done = whole - (int64_t)(((uint64_t)whole * (left >> 2)) >> 30);
            int64_t end = whole - (a->motion == IM_SCROLLER_DECAY ? REST_WAY : FLING_REST_WAY);
            if (a->motion == IM_SCROLLER_FLING && done > way && done < end) {
                /* Over the edge, with the velocity that is left there. */
                int64_t over = done - way, velocity = mul(whole - way, FLING_RATE), far = velocity * OVER_MS / 1000;
                if (over > far) over = far;
                const bool on = a->to > a->from || (a->to == a->from && a->to != 0);
                a->offset = within((int64_t)a->to + (on ? over : -over), a, im_scroller_max(s, i));
                draw_to(a, IM_SCROLLER_BACK, a->to, on ? velocity : -velocity, now_ms);
            } else if (done >= way || done >= end) {
                a->offset = a->to;
                rest(a);
            } else a->offset = (im_fixed)(a->to > a->from ? a->from + done : a->from - done);
        }
        busy = busy || a->motion != IM_SCROLLER_REST;
    }
    return busy;
}
