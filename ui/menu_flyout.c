/* Window-owned bridge from the portable presenter to the command and popup services. */
#include "menu_flyout.h"

typedef struct im_menu_link {
    im_menu_flyout *owner;
    im_menu_binding binding;
    uint32_t observer;
    bool dirty;
    char label[IM_COMMAND_MAX_LABEL];
    char hint[32], access[IM_COMMAND_MAX_ACCESS_KEY];
} im_menu_link;

static im_menu_link *lookup(im_menu_flyout *f, const im_menu_item *item) {
    for (size_t i=0; i<f->binding_count; ++i) if (f->links[i].binding.item == item) return &f->links[i];
    return NULL;
}

static void unsubscribe(im_menu_flyout *f) {
    if (!f->links) return;
    im_menu_link *links = f->links;
    f->links = NULL;
    for (size_t i=0; i<f->binding_count; ++i) {
        if (links[i].observer && links[i].binding.command)
            (void)im_command_remove_observer(links[i].binding.command,links[i].observer);
    }
    im_allocator a = f->options.alloc;
    a.free(a.ctx,links,f->binding_count*sizeof(*links));
}

static char *append(char *dst, const char *src) {
    while (*src) *dst++ = *src++;
    return dst;
}

static void shortcut(im_menu_link *link, im_key_chord key) {
    char *p = link->hint;
    if (key.modifiers & IM_INPUT_MOD_CTRL) p = append(p,"Ctrl+");
    if (key.modifiers & IM_INPUT_MOD_SHIFT) p = append(p,"Shift+");
    if (key.modifiers & IM_INPUT_MOD_ALT) p = append(p,"Alt+");
    if (key.key >= 0x70 && key.key <= 0x87) {
        unsigned n = key.key-0x70+1;
        *p++ = 'F';
        if (n >= 10) *p++ = (char)('0'+n/10);
        *p++ = (char)('0'+n%10);
    } else if (key.key == 0x2e) p = append(p,"Delete");
    else if ((key.key >= '0' && key.key <= '9') || (key.key >= 'A' && key.key <= 'Z')) *p++ = (char)key.key;
    else p = link->hint;
    *p = 0;
}

static bool read_item(im_menu_level *level, size_t index) {
    im_menu_flyout *f = level->owner;
    const im_menu_item *source = level->source+index;
    im_menu_link *link = lookup(f,source);
    im_menu_item item = *source;
    if (link) {
        link->dirty = false;
        im_command *command = link->binding.command;
        if (!command) {
            item.disabled = true;
            if (link->label[0]) item.label = link->label;
        } else {
            uint64_t generation = f->generation;
            uint64_t menu_generation = level->menu.generation;
            bool enabled = im_command_can_execute(command,link->binding.parameter);
            if (generation != f->generation || menu_generation != level->menu.generation ||
                !level->items || link->binding.command != command) return false;
            item.disabled |= !enabled || !command->exec_fn;
            item.checked = command->checked;
            item.icon = command->icon;
            if (command->label[0]) {
                append(link->label,command->label)[0] = 0;
                item.label = link->label;
            }
            if (command->access_key[0]) {
                item.access_key = 0;
                append(link->access,command->access_key)[0] = 0;
                item.access_sequence = link->access;
            }
            if (command->key_count) {
                shortcut(link,command->keys[0]);
                if (link->hint[0]) item.hint = link->hint;
            }
        }
    }
    level->items[index] = item;
    return true;
}

/* The resolver only selects an item. Running application code after dispatch
   lets an action close and reopen this level without replacing a busy table. */
static void select_active(im_menu_link *link) {
    im_menu_flyout *f = link->owner;
    if (!f->depth) return;
    /* Siblings may share a source array. A staged key table must not
       redirect callbacks away from the currently published level. */
    im_menu_level *level = f->levels[f->depth-1];
    for (size_t i=0; i<level->count; ++i) {
        if (level->source+i == link->binding.item) {
            level->selected = i;
            return;
        }
    }
}

static void chord_selected(im_accelerator_invoked_args *args, IM_CONTEXT void *ctx) {
    select_active(ctx);
    args->handled = true;
}

static void access_selected(im_node *node, im_command *cmd, bool scope, IM_CONTEXT void *ctx) {
    (void)node;
    (void)cmd;
    (void)scope;
    select_active(ctx);
}

static bool bind_keys(im_menu_level *level) {
    im_menu_flyout *f = level->owner;
    im_accelerator_table_destroy(&level->accelerators);
    im_access_key_destroy(&level->access);
    im_accelerator_table_init(&level->accelerators,f->options.alloc);
    im_access_key_init(&level->access,f->options.alloc);
    for (size_t i=0; i<level->count; ++i) {
        im_menu_link *link = lookup(f,level->source+i);
        if (!link || level->items[i].disabled || level->items[i].kind==IM_MENU_SEPARATOR) continue;
        im_command *cmd = link->binding.command;
        if (!cmd) continue;
        for (uint32_t k=0; k<cmd->key_count; ++k)
            if (!im_accelerator_add(&level->accelerators,cmd->keys[k],NULL,NULL,NULL,NULL,chord_selected,link))
                return false;
        if (cmd->access_key[0] && !im_access_key_register(&level->access,NULL,NULL,cmd->access_key,false,
                                                         NULL,NULL,access_selected,link)) return false;
    }
    return true;
}

static int32_t floor_dip(im_fixed v) {
    return v >= 0 ? v / IM_ONE : -(int32_t)((-(int64_t)v + IM_ONE - 1) / IM_ONE);
}

static int32_t ceil_dip(im_fixed v) {
    return v >= 0 ? (int32_t)(((int64_t)v + IM_ONE - 1) / IM_ONE) : -(int32_t)((-(int64_t)v) / IM_ONE);
}

static im_popup_rect logical_outward(im_rect rect) {
    return (im_popup_rect){floor_dip(rect.left), floor_dip(rect.top), ceil_dip(rect.right), ceil_dip(rect.bottom)};
}

static im_popup_rect logical(im_rect rect) {
    return (im_popup_rect){rect.left/IM_ONE,rect.top/IM_ONE,rect.right/IM_ONE,rect.bottom/IM_ONE};
}

static im_popup_rect logical_inward(im_rect rect) {
    im_popup_rect r = {ceil_dip(rect.left), ceil_dip(rect.top), floor_dip(rect.right), floor_dip(rect.bottom)};
    return (r.left < r.right && r.top < r.bottom) ? r : logical(rect);
}

static bool submenu_anchor(const im_menu_level *level, size_t index, im_rect *out) {
    const im_menu *menu = &level->menu;
    im_rect vis;
    if (index >= level->count || !im_menu_visible_row(menu, index, &vis)) return false;
    im_rect anchor = level->bounds;
    if ((int64_t)anchor.top + vis.bottom > INT32_MAX || (int64_t)anchor.top + vis.top < INT32_MIN)
        return false;
    anchor.bottom = anchor.top + vis.bottom;
    anchor.top += vis.top;
    *out = anchor;
    return true;
}

static bool place_level(im_menu_level *level, im_rect anchor) {
    im_menu_flyout *f = level->owner;
    const im_menu *m = &level->menu;
    im_popup_monitor monitor = {logical_inward(f->work), 96};
    im_popup_rect placed;
    im_popup_placement preferred = !level->depth ? IM_POPUP_BELOW : m->options.rtl ? IM_POPUP_LEFT : IM_POPUP_RIGHT;
    if (!im_popup_place(logical_outward(anchor), ceil_dip(m->layout.width), ceil_dip(m->layout.height),
                        preferred, &monitor, 1, &placed, NULL)) return false;
    im_fixed w = m->layout.width, h = m->layout.height;
    im_fixed left = placed.left * IM_ONE, top = placed.top * IM_ONE;
    if (level->depth > 0) {
        bool right_fits = (int64_t)anchor.right + w <= f->work.right && anchor.right >= f->work.left;
        bool left_fits = (int64_t)anchor.left - w >= f->work.left && anchor.left <= f->work.right;
        if (m->options.rtl) {
            if (left_fits) left = anchor.left - w;
            else if (right_fits) left = anchor.right;
        } else {
            if (right_fits) left = anchor.right;
            else if (left_fits) left = anchor.left - w;
        }
    }
    if ((int64_t)left + w > f->work.right) left = f->work.right - w;
    if ((int64_t)top + h > f->work.bottom) top = f->work.bottom - h;
    if (left < f->work.left) left = f->work.left;
    if (top < f->work.top) top = f->work.top;
    level->bounds = (im_rect){left, top, left + w, top + h};
    return true;
}

static bool settle_flyout(im_menu_flyout *f, size_t from_depth, bool allow_select) {
    if (!f || !f->depth) return true;
    if (from_depth >= f->depth) from_depth = f->depth - 1;
    for (size_t d = from_depth; d + 1 < f->depth; ++d) {
        im_menu_level *parent = f->levels[d];
        im_menu_level *child = f->levels[d + 1];
        im_rect anchor;
        bool owner_ok = parent->menu.expanded < parent->count &&
                        !parent->menu.items[parent->menu.expanded].disabled &&
                        submenu_anchor(parent, parent->menu.expanded, &anchor);
        if (!owner_ok) {
            im_popup_id id = parent->popup;
            if (!im_popup_mgr_close(f->manager, child->popup, IM_POPUP_CLOSE_PROGRAMMATIC) ||
                parent->popup != id) return false;
            return im_menu_restore_selection(&parent->menu);
        }
        if (!im_menu_restore_selection(&parent->menu)) return false;
        if (!place_level(child, anchor) ||
            !im_popup_mgr_set_overlay_bounds(f->manager, child->popup, child->bounds) ||
            (child->menu.tree && im_menu_sync_peers(&child->menu, child->bounds.left, child->bounds.top) != IM_PEER_OK))
            return false;
    }
    if (from_depth + 1 == f->depth && allow_select)
        return im_menu_restore_selection(&f->levels[from_depth]->menu);
    return true;
}

static bool refresh(im_menu_level *level) {
    im_menu *m = &level->menu;
    im_allocator a = m->options.alloc;
    size_t size = m->count * sizeof(im_menu_row);
    im_menu_row *rows = a.alloc(a.ctx,size);
    if (!rows) return false;
    im_menu_layout layout;
    bool ok = im_menu_measure(&m->options,m->items,m->count,&layout,rows);
    if (ok) {
        for (size_t i=0; i<m->count; ++i) {
            rows[i].peer = m->rows[i].peer;
            m->rows[i] = rows[i];
        }
        m->layout = layout;
        im_fixed max_off = layout.extent > layout.height ? layout.extent - layout.height : 0;
        if (m->offset < 0) m->offset = 0;
        else if (m->offset > max_off) m->offset = max_off;
    }
    a.free(a.ctx,rows,size);
    if (!ok || !bind_keys(level)) return false;
    im_menu_flyout *f = level->owner;
    if (level->depth > 0) {
        im_menu_level *parent = f->levels[level->depth - 1];
        im_rect anchor;
        if (!submenu_anchor(parent, parent->menu.expanded, &anchor))
            return settle_flyout(f, level->depth - 1, true);
        if (!place_level(level, anchor)) return false;
    } else {
        int64_t x = level->bounds.left, y = level->bounds.top;
        if (x + layout.width > f->work.right) x = f->work.right - layout.width;
        if (y + layout.height > f->work.bottom) y = f->work.bottom - layout.height;
        level->bounds = (im_rect){(im_fixed)x,(im_fixed)y,(im_fixed)(x+layout.width),(im_fixed)(y+layout.height)};
    }
    if (!im_popup_mgr_set_overlay_bounds(f->manager,level->popup,level->bounds)) return false;
    if (m->tree && im_menu_sync_peers(m,level->bounds.left,level->bounds.top)!=IM_PEER_OK) return false;
    return settle_flyout(f, level->depth, true);
}

static void changed(im_command *cmd, uint32_t flags, IM_CONTEXT void *ctx) {
    im_menu_link *link = ctx;
    im_menu_flyout *f = link->owner;
    if (cmd != link->binding.command) return;
    link->dirty = true;
    if (flags & IM_CMD_CHANGED_DESTROYED) {
        link->observer = 0;
        f->bindings[link - f->links].command = NULL;
        link->binding.command = NULL;
    }
    uint64_t generation = f->generation;
    for (size_t d=0; d<f->depth; ++d) {
        im_menu_level *level = f->levels[d];
        for (size_t i=0; i<level->count; ++i) {
            if (level->source+i != link->binding.item) continue;
            im_popup_id popup = level->popup;
            if (flags == IM_CMD_CHANGED_CHECKED) {
                level->items[i].checked = cmd->checked;
                im_peer_tree *tree = level->menu.tree;
                if (!tree) return;
                im_peer_info info;
                im_peer_id id = level->rows[i].peer;
                if (im_peer_get_info(tree,id,&info)==IM_PEER_OK) {
                    uint32_t state = info.state_flags & ~IM_PEER_STATE_SELECTED;
                    if (cmd->checked) state |= IM_PEER_STATE_SELECTED;
                    if (im_peer_set_state_flags(tree,id,state)==IM_PEER_OK) return;
                }
                if (generation == f->generation && level->popup == popup) im_menu_flyout_close(f);
                return;
            }
            if ((!read_item(level,i) || !refresh(level)) && generation == f->generation && level->popup == popup)
                im_menu_flyout_close(f);
            return;
        }
    }
}

static bool contains_item(const im_menu_item *items, size_t count, const im_menu_item *item,
                          const im_menu_item **path, unsigned depth, size_t *remaining) {
    if (count > *remaining) return false;
    *remaining -= count;
    if (!items || depth >= IM_POPUP_MAX_OPEN || count > INT32_MAX || count > SIZE_MAX/sizeof(*items)) return false;
    for (unsigned i=0; i<depth; ++i) if (path[i]==items) return false;
    path[depth]=items;
    for (size_t i=0; i<count; ++i) {
        if (items+i==item) return items[i].kind!=IM_MENU_SEPARATOR;
        if ((items[i].kind==IM_MENU_SPLIT || items[i].kind==IM_MENU_SUBMENU) &&
            contains_item(items[i].children,items[i].count,item,path,depth+1,remaining)) return true;
    }
    return false;
}

static bool subscribe(im_menu_flyout *f) {
    if (!f->binding_count) return true;
    const im_menu_item *path[IM_POPUP_MAX_OPEN];
    if (!f->bindings || f->binding_count > SIZE_MAX/sizeof(im_menu_link)) return false;
    im_allocator a = f->options.alloc;
    f->links = a.alloc(a.ctx,f->binding_count*sizeof(im_menu_link));
    if (!f->links) return false;
    for (size_t i=0; i<f->binding_count; ++i)
        f->links[i] = (im_menu_link){.owner=f,.binding=f->bindings[i]};
    for (size_t i=0; i<f->binding_count; ++i) {
        im_menu_link *link = f->links+i;
        size_t remaining = IM_MENU_MAX_TREE_ITEMS;
        if (!link->binding.item || lookup(f,link->binding.item)!=link ||
            !contains_item(f->source,f->count,link->binding.item,path,0,&remaining)) return false;
        if (!link->binding.command) continue;
        link->observer = im_command_add_observer(link->binding.command,changed,link);
        if (!link->observer) return false;
    }
    return true;
}

static void release_level(im_menu_level *level) {
    im_allocator a = level->owner->options.alloc;
    im_menu_item *items = level->items;
    im_menu_row *rows = level->rows;
    size_t count = level->count;
    level->departing = false;
    level->count = 0;
    level->popup = IM_POPUP_NONE;
    level->items = NULL;
    level->rows = NULL;
    im_accelerator_table_destroy(&level->accelerators);
    im_access_key_destroy(&level->access);
    im_menu_close(&level->menu);
    if (items) a.free(a.ctx,items,count*sizeof(*items));
    if (rows) a.free(a.ctx,rows,count*sizeof(*rows));
}

static void closed(im_popup_id id, im_popup_close_reason reason, IM_CONTEXT void *ctx) {
    im_menu_level *level = ctx;
    im_menu_flyout *f = level->owner;
    if (level->popup != id) return;
    (void)reason;
    /* Restoring focus can synchronously close an ancestor before the
       descendant gets its notification. Never resurrect the old branch. */
    if (f->depth <= level->depth || f->levels[level->depth] != level) {
        release_level(level);
        return;
    }
    f->depth = level->depth;
    if (!f->depth) {
        ++f->generation;
        unsubscribe(f);
    } else {
        im_menu *parent = &f->levels[f->depth-1]->menu;
        parent->expanded = SIZE_MAX;
        parent->pending = SIZE_MAX;
        /* The item takes the focus back, with its frame if a key closed the submenu. */
        parent->keyboard = f->keyed;
    }
    size_t depth = f->depth;
    uint64_t generation = f->generation;
    release_level(level);
    if (depth && f->generation == generation && f->depth == depth) {
        im_menu_level *parent = f->levels[depth-1];
        parent->departing = false;
        if (parent->menu.tree)
            (void)im_menu_sync_peers(&parent->menu,parent->bounds.left,parent->bounds.top);
        (void)settle_flyout(f, depth - 1, true);
    }
}

bool im_menu_flyout_set_palette(im_menu_flyout *f, const im_palette *palette) {
    if (!f || !palette || (unsigned)palette->theme > IM_CONTRAST) return false;
    f->options.palette = *palette;
    for (size_t i=0; i<f->depth; ++i) f->levels[i]->menu.options.palette = *palette;
    return true;
}

void im_menu_flyout_close(im_menu_flyout *f) {
    if (f && f->depth) (void)im_popup_mgr_close(f->manager,f->levels[0]->popup,IM_POPUP_CLOSE_PROGRAMMATIC);
}

/* The device that opens a menu. A submenu takes that of the last input. */
typedef struct opening {
    bool touch, pointer, keyboard;
} opening;

static bool open_level(im_menu_flyout *f, const im_menu_item *source, size_t count, im_rect anchor,
                       size_t d, size_t owner_index, im_peer_id owner, const opening *by);

static bool action(im_menu *menu, im_menu_action act, size_t index, IM_CONTEXT void *ctx) {
    im_menu_level *level = ctx;
    im_menu_flyout *f = level->owner;
    if (act == IM_MENU_DISMISS || act == IM_MENU_COLLAPSE) {
        size_t d = level->depth;
        if (act == IM_MENU_COLLAPSE && menu->expanded != SIZE_MAX && f->depth > d+1) ++d;
        /* Only a submenu has an owner to collapse on the return arrow. */
        if (act == IM_MENU_COLLAPSE && !d) return false;
        return im_popup_mgr_close(f->manager,f->levels[d]->popup,IM_POPUP_CLOSE_ESCAPE);
    }
    if (index >= level->count) return false;
    if (act == IM_MENU_FOCUS) {
        return !menu->tree || im_peer_set_focus(menu->tree,menu->rows[index].peer)==IM_PEER_OK;
    }
    const im_menu_item *source = level->source+index;
    uint64_t generation = menu->generation;
    if (act == IM_MENU_EXPAND) {
        if (menu->expanded == index) {
            (void)settle_flyout(f, level->depth, false);
            return true;
        }
        im_rect anchor;
        bool ok = submenu_anchor(level, index, &anchor) &&
                  open_level(f,source->children,source->count,anchor,level->depth+1,index,menu->rows[index].peer,NULL);
        if (!ok && f->depth > level->depth && f->levels[level->depth] == level)
            (void)settle_flyout(f, level->depth, false);
        return ok;
    }
    im_menu_link *link = lookup(f,source);
    if (!link) {
        if (!f->fallback || !f->fallback(menu,act,index,f->ctx)) return false;
    } else {
        im_command *cmd = link->binding.command;
        bool checked = menu->items[index].checked;
        if (!cmd || !im_command_execute(cmd,link->binding.parameter)) return false;
        if (generation != menu->generation || link->binding.command != cmd) return true;
        if (source->kind == IM_MENU_TOGGLE) im_command_set_checked(cmd,!checked);
        if (source->kind == IM_MENU_RADIO) {
            for (size_t i=0; i<level->count; ++i) {
                const im_menu_item *other = level->source+i;
                if (other->kind != IM_MENU_RADIO || other->group != source->group) continue;
                im_menu_link *radio = lookup(f,other);
                if (radio && radio->binding.command) im_command_set_checked(radio->binding.command,i==index);
                if (generation != menu->generation) return true;
            }
        }
    }
    if (generation == menu->generation && source->kind != IM_MENU_TOGGLE && source->kind != IM_MENU_RADIO)
        im_menu_flyout_close(f);
    return true;
}

static void paint_level(im_surface *s, im_rect bounds, im_fixed progress, IM_CONTEXT void *ctx) {
    im_menu_level *level = ctx;
    level->painted = false;
    if (s->scale <= 0 || progress <= 0) return;
    int64_t x = (int64_t)bounds.left*IM_ONE/s->scale;
    int64_t y = (int64_t)bounds.top*IM_ONE/s->scale;
    if (x < INT32_MIN || x > INT32_MAX || y < INT32_MIN || y > INT32_MAX) return;
    level->painted = im_menu_draw(&level->menu,s,(im_fixed)x,(im_fixed)y,level->owner->now_ms);
}

static bool open_level(im_menu_flyout *f, const im_menu_item *source, size_t count, im_rect anchor,
                       size_t d, size_t owner_index, im_peer_id owner, const opening *by) {
    if (d >= IM_POPUP_MAX_OPEN || !source || !count || count > IM_MENU_MAX_TREE_ITEMS ||
        count > SIZE_MAX/sizeof(im_menu_row) || count > SIZE_MAX/sizeof(im_menu_item)) return false;
    im_popup_id parent_popup = d ? f->levels[d - 1]->popup : IM_POPUP_NONE;
    im_allocator a = f->options.alloc;
    im_menu_level *old = d < f->depth ? f->levels[d] : NULL;
    im_popup_id previous = old ? old->popup : IM_POPUP_NONE;
    im_menu_level *level = old ? f->spare : f->levels[d];
    if (level->items) return false;
    level->painted = false;
    level->access_echo = 0;
    level->owner = f;
    level->depth = d;
    level->source = source;
    level->items = a.alloc(a.ctx,count*sizeof(im_menu_item));
    level->rows = a.alloc(a.ctx,count*sizeof(im_menu_row));
    level->count = count;
    if (!level->items || !level->rows) goto fail;
    for (size_t i=0; i<count; ++i) if (!read_item(level,i)) goto fail;
    /* A later CanExecute callback can invalidate an earlier row. Drain
       only changed bindings, refusing a model that never settles. */
    size_t retries = count;
    for (;;) {
        bool again = false;
        for (size_t i=0; i<count; ++i) {
            im_menu_link *link = lookup(f,source+i);
            if (!link || !link->dirty) continue;
            if (!retries || !read_item(level,i)) goto fail;
            --retries;
            again = true;
        }
        if (!again) break;
    }
    if (d > 0) {
        if (f->depth < d || f->levels[d - 1]->popup != parent_popup ||
            owner_index >= f->levels[d - 1]->count ||
            f->levels[d - 1]->menu.items[owner_index].disabled ||
            !submenu_anchor(f->levels[d - 1], owner_index, &anchor))
            goto fail;
    }
    im_menu *m = &level->menu;
    /* A submenu looks like the menu it opens from, whatever the application has set for the next opening since. */
    im_menu_options options = d ? f->levels[d-1]->menu.options : f->options;
    int64_t width = (int64_t)f->work.right - f->work.left;
    int64_t height = (int64_t)f->work.bottom - f->work.top;
    if (width <= 0 || height <= 0) goto fail;
    if (width < options.max_width) options.max_width = (im_fixed)width;
    if (height < options.max_height) options.max_height = (im_fixed)height;
    if (by) {
        options.touch = by->touch;
        options.pointer_open = by->pointer;
        options.keyboard_open = by->keyboard;
    } else {
        options.keyboard_open = f->keyed;
        options.pointer_open = !f->keyed;
    }
    /* The pop-up paints the ground of a level, acrylic or solid, and blends it in as the level opens. */
    if (options.live_acrylic && !d) options.fallback_light = options.fallback_dark = 0;
    options.live_acrylic = true;
    if (!im_menu_show(m,&options,level->items,count,level->rows,action,level)) goto fail;
    if (!bind_keys(level)) goto fail;
    if (!place_level(level, anchor)) goto fail;
    im_peer_tree *tree = f->manager->peer_tree;
    if (tree) {
        im_peer_id id;
        if (im_menu_create_peer(m,tree,f->manager->peer_parent,&id)!=IM_PEER_OK ||
            im_menu_sync_peers(m,level->bounds.left,level->bounds.top)!=IM_PEER_OK) goto fail;
    }
    im_popup_desc desc = {
        .parent_popup=d ? f->levels[d-1]->popup : IM_POPUP_NONE,.light_dismiss=d ? IM_LIGHT_DISMISS_PASS_THROUGH : IM_LIGHT_DISMISS_SWALLOW,
        .dismiss_on_escape=true,.dismiss_on_focus_loss=true,.move_focus_in=true,.use_acrylic=true,
        .return_focus_peer=owner,
        .bounds=level->bounds,
        /* SplitMenuFlyoutItem redirects only keyboard and programmatic focus
           to its primary button. Its provider reports that button's focus. */
        .initial_focus_peer=m->focus>=count ? m->peer :
            (!d && options.pointer_open && m->items[m->focus].kind==IM_MENU_SPLIT) ? m->peer : m->rows[m->focus].peer,
        .reduced_motion=options.reduced_motion,.paint_content=paint_level,.on_closed=closed,.user_ctx=level,
        .palette=&m->options.palette,.fallback_light=options.fallback_light,.fallback_dark=options.fallback_dark
    };
    if (d > 0) {
        im_rect fresh;
        if (f->depth < d || f->levels[d - 1]->popup != parent_popup ||
            owner_index >= f->levels[d - 1]->count ||
            f->levels[d - 1]->menu.items[owner_index].disabled ||
            !submenu_anchor(f->levels[d - 1], owner_index, &fresh))
            goto fail;
        if (fresh.left != anchor.left || fresh.top != anchor.top ||
            fresh.right != anchor.right || fresh.bottom != anchor.bottom) {
            anchor = fresh;
            if (!place_level(level, anchor)) goto fail;
            if (tree && im_menu_sync_peers(m, level->bounds.left, level->bounds.top) != IM_PEER_OK) goto fail;
            desc.bounds = level->bounds;
        }
    }
    if (!im_popup_mgr_open(f->manager,&desc,f->now_ms,&level->popup) ||
        !im_popup_mgr_is_open(f->manager,level->popup)) goto fail;
    if (d > 0 && (f->depth < d || f->levels[d - 1]->popup != parent_popup)) {
        if (level->popup) (void)im_popup_mgr_close(f->manager, level->popup, IM_POPUP_CLOSE_PROGRAMMATIC);
        if (level->items) release_level(level);
        return false;
    }
    if (old) {
        /* Both popups belong to the same parent. Keep the original until
           the replacement, including its Window peer, has succeeded. */
        if (old->popup != previous || !im_popup_mgr_close(f->manager,previous,IM_POPUP_CLOSE_PROGRAMMATIC) ||
            f->depth != d || !im_popup_mgr_is_open(f->manager,level->popup)) {
            if (level->popup) (void)im_popup_mgr_close(f->manager,level->popup,IM_POPUP_CLOSE_PROGRAMMATIC);
            goto fail;
        }
        f->spare = old;
        f->levels[d] = level;
    }
    f->depth = d+1;
    if (d > 0) {
        im_popup_id opened = level->popup;
        for (int pass = 0; pass < 2; ++pass) {
            im_rect fresh;
            bool ok = f->depth > d && f->levels[d] == level && level->popup == opened &&
                      f->levels[d - 1]->popup == parent_popup &&
                      owner_index < f->levels[d - 1]->count &&
                      !f->levels[d - 1]->menu.items[owner_index].disabled &&
                      submenu_anchor(f->levels[d - 1], owner_index, &fresh);
            if (!ok) {
                if (f->depth > d && f->levels[d] == level && level->popup == opened)
                    (void)im_popup_mgr_close(f->manager, opened, IM_POPUP_CLOSE_PROGRAMMATIC);
                return false;
            }
            if (fresh.left == anchor.left && fresh.top == anchor.top &&
                fresh.right == anchor.right && fresh.bottom == anchor.bottom)
                return true;
            anchor = fresh;
            if (!place_level(level, anchor) ||
                !im_popup_mgr_set_overlay_bounds(f->manager, opened, level->bounds) ||
                (tree && im_menu_sync_peers(m, level->bounds.left, level->bounds.top) != IM_PEER_OK)) {
                if (f->depth > d && f->levels[d] == level && level->popup == opened)
                    (void)im_popup_mgr_close(f->manager, opened, IM_POPUP_CLOSE_PROGRAMMATIC);
                return false;
            }
        }
        im_rect final_anchor;
        if (f->depth <= d || f->levels[d] != level || level->popup != opened ||
            f->levels[d - 1]->popup != parent_popup ||
            owner_index >= f->levels[d - 1]->count ||
            f->levels[d - 1]->menu.items[owner_index].disabled ||
            !submenu_anchor(f->levels[d - 1], owner_index, &final_anchor) ||
            final_anchor.left != anchor.left || final_anchor.top != anchor.top ||
            final_anchor.right != anchor.right || final_anchor.bottom != anchor.bottom) {
            if (f->depth > d && f->levels[d] == level && level->popup == opened)
                (void)im_popup_mgr_close(f->manager, opened, IM_POPUP_CLOSE_PROGRAMMATIC);
            return false;
        }
    }
    return true;
fail:
    release_level(level);
    return false;
}

static bool open_by(im_menu_flyout *f, im_rect anchor, uint32_t now_ms, opening by) {
    if (!f || !f->manager || f->depth || f->preparing || !f->options.alloc.alloc ||
        !f->options.alloc.free || anchor.left > anchor.right || anchor.top > anchor.bottom) return false;
    if (!f->spare) {
        for (size_t i=0; i<IM_POPUP_MAX_OPEN; ++i) f->levels[i] = &f->storage[i];
        for (size_t i=0; i<=IM_POPUP_MAX_OPEN; ++i) im_menu_init(&f->storage[i].menu);
        f->spare = &f->storage[IM_POPUP_MAX_OPEN];
    }
    f->preparing = true;
    ++f->generation;
    f->now_ms = now_ms;
    f->keyed = by.keyboard;
    bool ok = subscribe(f) && open_level(f,f->source,f->count,anchor,0,SIZE_MAX,IM_PEER_NONE,&by);
    if (!ok) unsubscribe(f);
    f->preparing = false;
    return ok;
}

bool im_menu_flyout_open(im_menu_flyout *f, im_rect anchor, uint32_t now_ms) {
    return f && open_by(f,anchor,now_ms,(opening){f->options.touch,f->options.pointer_open,f->options.keyboard_open});
}

bool im_menu_flyout_input(im_menu_flyout *f, const im_input_event *e, im_fixed scale) {
    if (!f || !f->depth || !e || scale <= 0) return false;
    f->now_ms = e->timestamp_ms;
    if (e->kind == IM_INPUT_KEY_DOWN || e->kind == IM_INPUT_KEY_UP || e->kind == IM_INPUT_TEXT) f->keyed = true;
    else if (e->kind <= IM_INPUT_POINTER_WHEEL) f->keyed = false;
    if (e->kind == IM_INPUT_FOCUS_LOST) {
        im_menu_flyout_close(f);
        return true;
    }
    if (e->kind == IM_INPUT_POINTER_LEAVE || e->kind == IM_INPUT_POINTER_CANCEL) {
        bool handled = false;
        for (size_t i=0; i<f->depth; ++i) {
            im_menu_level *p = f->levels[i];
            if (p->menu.captured && p->menu.pointer != e->pointer_id) continue;
            p->departing = false;
            handled |= im_menu_input(&p->menu,e,IM_ONE);
        }
        return handled;
    }
    im_menu_level *level = f->levels[f->depth-1];
    level->selected = SIZE_MAX;
    /* TranslateMessage can deliver the same access letter again as WM_SYSCHAR. */
    if (e->kind == IM_INPUT_TEXT && level->access_echo) {
        uint32_t echo = level->access_echo;
        level->access_echo = 0;
        if (e->codepoint == echo || (echo >= 'A' && echo <= 'Z' && e->codepoint == echo+32)) return true;
    }
    if (e->kind == IM_INPUT_KEY_DOWN || e->kind == IM_INPUT_KEY_UP) level->access_echo = 0;
    if (level->access.count && e->key == IM_VK_MENU) {
        if (e->kind == IM_INPUT_KEY_UP || (e->kind == IM_INPUT_KEY_DOWN && e->key_repeat)) return true;
        if (e->kind == IM_INPUT_KEY_DOWN && !im_access_key_is_active(&level->access)) {
            (void)im_access_key_enter(&level->access,NULL);
            return im_access_key_is_active(&level->access);
        }
    }
    unsigned key_mods = e->mods & (IM_INPUT_MOD_SHIFT | IM_INPUT_MOD_CTRL | IM_INPUT_MOD_ALT);
    bool plain_activate_key = !key_mods &&
        ((e->kind == IM_INPUT_KEY_DOWN && (e->key == IM_VK_RETURN || e->key == IM_VK_SPACE)) ||
         (e->kind == IM_INPUT_TEXT && (e->codepoint == '\r' || e->codepoint == '\n' || e->codepoint == ' ')));
    if (plain_activate_key && !im_menu_visible_row(&level->menu, level->menu.focus, NULL)) {
        (void)im_access_key_exit(&level->access);
        return false;
    }
    if (!plain_activate_key && e->kind == IM_INPUT_KEY_DOWN && !e->key_repeat) {
        im_key_chord chord = {e->key,key_mods};
        (void)im_accelerator_resolve(&level->accelerators,NULL,chord,e->key_repeat,false);
        if (level->selected != SIZE_MAX) return im_menu_activate(&level->menu,level->selected,false);
    }
    if ((e->kind == IM_INPUT_KEY_DOWN || e->kind == IM_INPUT_TEXT) && level->access.count &&
        ((e->mods & IM_INPUT_MOD_ALT) || im_access_key_is_active(&level->access))) {
        if (plain_activate_key) {
            (void)im_access_key_exit(&level->access);
        } else {
            uint32_t cp = e->kind == IM_INPUT_TEXT ? e->codepoint : (uint32_t)e->key;
            if (cp >= 32 && !e->key_repeat) {
                if (!im_access_key_is_active(&level->access)) (void)im_access_key_enter(&level->access,NULL);
                im_access_key_result result = im_access_key_on_char(&level->access,cp);
                if (e->kind == IM_INPUT_KEY_DOWN && (result.handled || level->selected != SIZE_MAX)) level->access_echo = cp;
                if (level->selected != SIZE_MAX) return im_menu_activate(&level->menu,level->selected,false);
                if (result.outcome != IM_AK_OUTCOME_NO_MATCH && result.handled) return true;
            }
            (void)im_access_key_exit(&level->access);
        }
    }
    if (e->kind == IM_INPUT_POINTER_DOWN) (void)im_access_key_on_pointer_down(&level->access);
    im_input_event local = *e;
    if (e->kind <= IM_INPUT_POINTER_WHEEL) {
        int64_t x = (int64_t)e->dev_x*IM_ONE/scale, y = (int64_t)e->dev_y*IM_ONE/scale;
        if (x < INT32_MIN || x > INT32_MAX || y < INT32_MIN || y > INT32_MAX) return false;
        if (e->kind == IM_INPUT_POINTER_DOWN) {
            bool swallow = false;
            im_popup_id root = f->levels[0]->popup;
            (void)im_popup_handle_pointer_down(f->manager,(im_fixed)x,(im_fixed)y,&swallow);
            if (swallow || !f->depth) return swallow;
            if (f->levels[0]->popup != root) return true;
            level = f->levels[f->depth-1];
        }
        for (size_t i=f->depth; i>0; --i) {
            im_menu_level *p = f->levels[i-1];
            im_rect b = p->bounds;
            if (p->menu.captured || (x>=b.left && x<b.right && y>=b.top && y<b.bottom)) {
                level = p;
                break;
            }
        }
        x -= level->bounds.left;
        y -= level->bounds.top;
        if (x < INT32_MIN || x > INT32_MAX || y < INT32_MIN || y > INT32_MAX) return false;
        local.dev_x = (im_fixed)x;
        local.dev_y = (im_fixed)y;
        if (e->kind == IM_INPUT_POINTER_MOVE && e->device != IM_DEVICE_TOUCH && !level->menu.captured) {
            /* CascadingMenuHelper keeps the child alive across the path
               from the owner row into its popup, including a flipped popup. */
            for (size_t i=0; i<level->depth; ++i) f->levels[i]->departing = false;
            im_menu *parent = &level->menu;
            if (level->depth+1 < f->depth && parent->expanded < parent->count) {
                im_rect r = parent->rows[parent->expanded].bounds;
                if (x >= r.left && x < r.right && y+parent->offset >= r.top && y+parent->offset < r.bottom) {
                    level->departing = false;
                } else {
                    if (!level->departing) level->close_due = e->timestamp_ms + parent->delay_ms;
                    level->departing = true;
                    level->next_hover = local;
                }
                return true;
            }
        }
    }
    size_t d = level->depth;
    bool handled = im_menu_input(&level->menu,&local,IM_ONE);
    if (f->depth > 0 && !settle_flyout(f, d < f->depth ? d : f->depth - 1, false)) return false;
    return handled;
}

bool im_menu_flyout_tick(im_menu_flyout *f, im_popup_id id, uint32_t now_ms) {
    if (!f || !id) return false;
    for (size_t i=0; i<f->depth; ++i) {
        im_menu_level *level = f->levels[i];
        if (level->popup == id) {
            f->now_ms = now_ms;
            if (level->departing && i+1 < f->depth && now_ms-level->close_due <= INT32_MAX) {
                im_input_event hover = level->next_hover;
                level->departing = false;
                if (!im_popup_mgr_close(f->manager,f->levels[i+1]->popup,IM_POPUP_CLOSE_PROGRAMMATIC)) return false;
                if (level->popup != id || f->depth != i+1) return true;
                (void)im_menu_input(&level->menu,&hover,IM_ONE);
                if (level->popup != id) return true;
                (void)im_menu_tick(&level->menu,level->menu.generation,now_ms);
                return true;
            }
            im_fixed before = level->menu.offset;
            bool handled = im_menu_tick(&level->menu,level->menu.generation,now_ms);
            if ((handled || (f->depth > i && f->levels[i] == level && level->menu.offset != before)) && f->depth > 0 &&
                !settle_flyout(f, i < f->depth ? i : f->depth - 1, false)) return false;
            return handled;
        }
    }
    return false;
}

static bool request_menu(im_menu_context *context, im_menu_trigger origin, im_rect anchor,
                         bool touch, uint32_t now) {
    im_menu_flyout *f = context->flyout;
    if (!f || f->depth || f->preparing || context->requesting) return false;
    context->secondary = false;
    ++context->requests;
    if (context->on_requested) {
        uint64_t generation = f->generation;
        context->requesting = true;
        bool handled = context->on_requested(origin,anchor,context->ctx);
        context->requesting = false;
        if (handled || context->flyout != f || f->generation != generation) return true;
    }
    /* The device belongs to this opening. The options are the application's, also while its commands are asked. */
    bool pointer = origin==IM_MENU_RIGHT_CLICK || origin==IM_MENU_HOLD;
    return open_by(f,anchor,now,(opening){touch,pointer,!pointer});
}

static void context_gesture(const im_gesture_event *event, IM_CONTEXT void *ctx) {
    if (event->kind != IM_GESTURE_HOLD_START) return;
    im_menu_context *context = ctx;
    im_rect point = {event->x,event->y,event->x,event->y};
    for (size_t i=0; i<IM_GESTURE_MAX_CONTACTS; ++i) {
        const im_gesture_contact *contact = &context->gestures.contacts[i];
        if (contact->active && contact->pointer_id == event->pointer_id) {
            (void)request_menu(context,IM_MENU_HOLD,point,contact->device==IM_DEVICE_TOUCH,event->timestamp_ms);
            return;
        }
    }
}

void im_menu_context_init(im_menu_context *context, im_menu_flyout *flyout, im_rect anchor) {
    if (!context) return;
    *context = (im_menu_context){.flyout=flyout,.keyboard_anchor=anchor};
    im_gesture_init(&context->gestures,0);
    im_gesture_set_callback(&context->gestures,context_gesture,context);
}

bool im_menu_context_input(im_menu_context *context, const im_input_event *e, im_fixed scale) {
    if (!context || !context->flyout || !e || scale <= 0) return false;
    im_gesture_recognizer *g = &context->gestures;
    if (e->kind == IM_INPUT_FOCUS_LOST) {
        context->secondary = false;
        for (size_t i=0; i<IM_GESTURE_MAX_CONTACTS; ++i)
            if (g->contacts[i].active)
                (void)im_gesture_cancel_contact(g,g->contacts[i].pointer_id,e->timestamp_ms,NULL);
        return im_menu_flyout_input(context->flyout,e,scale);
    }
    if (e->kind == IM_INPUT_POINTER_CANCEL && e->device == IM_DEVICE_MOUSE) context->secondary = false;
    if (e->kind == IM_INPUT_SECONDARY_DOWN) {
        context->secondary = !context->flyout->depth;
        return context->secondary;
    }
    if (e->kind == IM_INPUT_SECONDARY_UP) {
        if (!context->secondary) return false;
        context->secondary = false;
        int64_t x = (int64_t)e->dev_x * IM_ONE / scale, y = (int64_t)e->dev_y * IM_ONE / scale;
        if (x < INT32_MIN || x > INT32_MAX || y < INT32_MIN || y > INT32_MAX) return false;
        im_rect point = {(im_fixed)x,(im_fixed)y,(im_fixed)x,(im_fixed)y};
        return request_menu(context,IM_MENU_RIGHT_CLICK,point,false,e->timestamp_ms);
    }
    if (im_menu_context_key(e))
        return request_menu(context,e->key==0x5d ? IM_MENU_KEY : IM_MENU_SHIFT_F10,context->keyboard_anchor,false,e->timestamp_ms);
    if (e->device != IM_DEVICE_MOUSE && e->kind <= IM_INPUT_POINTER_CANCEL &&
        (!context->flyout->depth || im_gesture_contact_consumed(g,e->pointer_id)))
        return im_gesture_process(g,e,scale,NULL);
    return false;
}

bool im_menu_context_frame(im_menu_context *context, uint32_t now_ms) {
    return context && im_gesture_on_frame(&context->gestures,now_ms,NULL);
}
