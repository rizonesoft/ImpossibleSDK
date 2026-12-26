/* Impossible UI: what a screen reader hears of a navigation view: WinUI's tree of its buttons, lists and entries. Portable. */
#include "navigation_view_internal.h"

bool im_nav_has_peer(const im_navigation_view *ctl) { return ctl->peer_tree && ctl->peer_id != IM_PEER_NONE; }
bool im_nav_sync(im_navigation_view *ctl) { (void)ctl; return true; }
bool im_nav_say_chosen(im_navigation_view *ctl, uint32_t id, uint32_t before) { (void)ctl; (void)id; (void)before; return true; }
bool im_nav_say_expanded(im_navigation_view *ctl, uint32_t id, bool expanded) { (void)ctl; (void)id; (void)expanded; return true; }
void im_nav_forget_peers(im_navigation_view *ctl, im_nav_item *was, int32_t were) { (void)ctl; (void)was; (void)were; }
void im_nav_leave_peers(im_navigation_view *ctl) { (void)ctl; }
