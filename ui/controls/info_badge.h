/* InfoBadge shows a dot, a number or a symbol on another element. It takes no focus and has no action of its own.
   Sizes and states come from the pinned controls/dev/InfoBadge (MIT). */
#pragma once

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include "draw.h"
#include "engine.h"
#include "font.h"
#include "icon.h"
#include "peer.h"

#ifdef __cplusplus
extern "C" {
#endif

/* Inventory identity, template key and complete pinned state list. */
#define IM_INFO_BADGE_INVENTORY_ID "controls:InfoBadge"
#define IM_INFO_BADGE_TEMPLATE_KEY "DefaultInfoBadgeStyle"
#define IM_INFO_BADGE_STATES "Dot,Icon,FontIcon,Value"
#ifndef IM_TOUCH_MIN_DIP
/* Minimum height of each touch target in DIPs. */
#define IM_TOUCH_MIN_DIP 40
#endif
/* Palette index for system contrast colours. */
#define IM_THEME_HIGH_CONTRAST 2
/* The value of a badge without a number. */
#define IM_INFO_BADGE_NO_VALUE (-1)
/* Longest text of a badge: ten digits, a plus sign and the end. */
#define IM_INFO_BADGE_TEXT_MAX 12

/* What the badge says, which chooses its colour and, with symbol, its icon. */
typedef enum im_info_badge_kind {
    IM_INFO_BADGE_DEFAULT = 0,
    IM_INFO_BADGE_ATTENTION,
    IM_INFO_BADGE_INFORMATIONAL,
    IM_INFO_BADGE_SUCCESS,
    IM_INFO_BADGE_CAUTION,
    IM_INFO_BADGE_CRITICAL
} im_info_badge_kind;

/* The corner of the owner. Start and end follow the reading direction. */
typedef enum im_info_badge_corner {
    IM_INFO_BADGE_TOP_END = 0,
    IM_INFO_BADGE_TOP_START,
    IM_INFO_BADGE_BOTTOM_END,
    IM_INFO_BADGE_BOTTOM_START
} im_info_badge_corner;

/* Everything a badge shows. A number wins over an icon, an icon over a letter, and without any of them it is a dot. */
typedef struct im_info_badge_options {
    im_allocator alloc;
    im_palette palette;
    const im_font *font;      /* for the number and the letter */
    im_info_badge_kind kind;
    int32_t value;            /* 0 or more, or IM_INFO_BADGE_NO_VALUE */
    int32_t most;             /* a larger value shows this and a plus sign; 0 shows every number whole, as WinUI does */
    im_icon_id icon;
    uint32_t letter;          /* one Unicode scalar of font, or 0 */
    bool symbol;              /* the icon WinUI gives the kind; the default kind has none */
    im_fixed width, height;   /* 0 is the natural size */
    unsigned text_scale;      /* percent, 100 to 300; the badge grows with its number */
    bool flow_rtl;
    int density;              /* WinUI has one size for both densities */
} im_info_badge_options;

/* A badge lives as long as its peer. bounds is in the DIPs of the window; the caller places it. */
typedef struct im_info_badge {
    im_info_badge_options options;
    im_engine_state states;
    im_fixed width, height;   /* the size of the badge */
    im_rect content;          /* the number, letter or icon, from the badge's corner */
    im_rect bounds;
    char text[IM_INFO_BADGE_TEXT_MAX];
    size_t text_len;
    void (*owner)(IM_CONTEXT void *ctx); /* what a press on the badge does: the action of its owner, or NULL */
    IM_CONTEXT void *ctx;
    uint32_t pointer;
    bool pressed;
    im_peer_tree *tree;
    im_peer_id peer;
} im_info_badge;

/* Return the compiled WinUI template key in im_templates[]. */
const char *im_template_info_badge(void);

/* Make an empty badge. It has no size before its first update. */
void im_info_badge_init(im_info_badge *badge);

/* Take new options and measure. False leaves the badge as it was: a value below -1, a number without a font, or no memory. */
bool im_info_badge_update(im_info_badge *badge, const im_info_badge_options *options, uint32_t now_ms);

/* Put the badge in a corner of its owner, with a margin of left, top, right and bottom that mirrors with the direction.
   Call it again after an update that changes the size. */
bool im_info_badge_attach(im_info_badge *badge, im_rect owner, im_info_badge_corner corner, const im_fixed margin[4]);

/* Paint the badge at its bounds. */
bool im_info_badge_draw(const im_info_badge *badge, im_surface *surface);

/* A press on the badge does what its owner does; with a finger the target is at least 40 units.
   A key is taken only to cancel a press under way (Escape). */
bool im_info_badge_input(im_info_badge *badge, const im_input_event *event, im_fixed scale);

/* Do the action of the owner. False when it has none. */
bool im_info_badge_activate(im_info_badge *ctl);

/* Create the peer below the owner's peer. */
im_peer_result im_info_badge_create_peer(im_info_badge *badge, im_peer_tree *tree, im_peer_id owner, im_peer_id *out_id);

/* Name the owner with its own name and the number, as "Mail, 12". Without a number the owner has its own name. */
im_peer_result im_info_badge_name_owner(const im_info_badge *badge, im_peer_tree *tree, im_peer_id owner,
                                        const char *name, size_t len);

/* Remove the peer and forget the owner. */
void im_info_badge_destroy(im_info_badge *badge);

#ifdef __cplusplus
}
#endif
