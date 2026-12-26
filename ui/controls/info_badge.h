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
    bool attached;            /* im_info_badge_attach gave these, and an update keeps the badge in its corner */
    im_rect around;
    im_info_badge_corner corner;
    im_fixed margin[4];
    const im_rect *controls;  /* im_info_badge_among gave these */
    size_t control_count;
    char text[IM_INFO_BADGE_TEXT_MAX];
    size_t text_len;
    /* What a press on the badge does: the action of its owner. NULL while the owner is disabled or has none. It may end the badge. */
    void (*owner)(IM_CONTEXT void *ctx);
    IM_CONTEXT void *ctx;
    uint32_t pointer;
    bool pressed;
    im_peer_tree *tree;
    im_peer_id peer;
    im_peer_tree *named_tree; /* im_info_badge_name_owner gave these: the owner and a copy of its own name */
    im_peer_id named;
    im_allocator names;       /* the allocator of that tree */
    char *owner_name;
    size_t owner_name_len;
} im_info_badge;

/* Return the compiled WinUI template key in im_templates[]. */
const char *im_template_info_badge(void);

/* Make an empty badge. It has no size before its first update. */
void im_info_badge_init(im_info_badge *badge);

/* Take new options and measure. A badge that was attached stays in its corner, and an owner that was named is named again.
   False leaves all of it as it was: a value below -1, a number without a font, a letter that the font lacks, an icon that
   does not exist, or no memory. Whoever listens to the peers hears of it when all has changed, and may change or end the
   badge then. */
bool im_info_badge_update(im_info_badge *badge, const im_info_badge_options *options, uint32_t now_ms);

/* Put the badge in a corner of its owner, with a margin of left, top, right and bottom that mirrors with the direction.
   Call it again when the owner moves; an update keeps the corner by itself. A badge that is larger than its owner stands
   over the other edge. False for an owner that is turned round or a place outside of the numbers. */
bool im_info_badge_attach(im_info_badge *badge, im_rect owner, im_info_badge_corner corner, const im_fixed margin[4]);

/* Paint the badge at its bounds. */
bool im_info_badge_draw(const im_info_badge *badge, im_surface *surface);

/* Where other controls stand close to the owner, as a row of small buttons: the rectangles of all of them, the owner's too, in
   the order in which they are drawn. One list serves every badge of the row. It is kept, not copied; NULL and 0 take it back.
   A press is then judged as the input router does it (ui/input.h): on a control it is that control's, and one beside all
   of them means the nearest one. An owner that is a node of the router has its press from there and needs neither. */
void im_info_badge_among(im_info_badge *badge, const im_rect *controls, size_t count);

/* A press on the badge does what its owner does. A finger has all that is seen of the badge, and 40 units. They stand around
   it, and where its owner ends they move into the owner. An owner smaller than that has 40 units around it as every control has: im_info_badge_among says what
   else stands there.
   A key is taken only to cancel a press under way (Escape). */
bool im_info_badge_input(im_info_badge *badge, const im_input_event *event, im_fixed scale);

/* Do the action of the owner. False when it has none. */
bool im_info_badge_activate(im_info_badge *ctl);

/* Create the peer below the owner's peer, or move it there. An owner that the badge names is the only one it can stand below.
   End the badge and not the peer by itself: im_info_badge_destroy() removes it. */
im_peer_result im_info_badge_create_peer(im_info_badge *badge, im_peer_tree *tree, im_peer_id owner, im_peer_id *out_id);

/* Name the owner with its own name and the number, as "Mail, 12", and keep it so in every later update. The number is whole
   where the badge shows "99+". Without a number, and when the badge is destroyed, the owner has its own name. Another owner
   than before: that one has its own name back, and the peer moves below the new one. Without memory nothing changes. */
im_peer_result im_info_badge_name_owner(im_info_badge *badge, im_peer_tree *tree, im_peer_id owner,
                                        const char *name, size_t len);

/* Remove the peer, give the owner its own name back and forget it. A tree or an owner that goes first takes the peer along
   and the badge forgets both. A badge that named an owner and has no peer is destroyed before the tree. */
void im_info_badge_destroy(im_info_badge *badge);

#ifdef __cplusplus
}
#endif
