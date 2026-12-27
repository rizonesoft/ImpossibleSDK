#include "menu_flyout.h"
#include "material.h"
#include "host.h"
#include "template_data.h"
#include "paragraph.h"
#include <string.h>
#include <stdio.h>
#include <stdlib.h>

#define D(n) ((n)*IM_ONE)
#define CHECK(x) do { if (!(x)) { fprintf(stderr,"check %d: %s\n",__LINE__,#x); return 1; } } while (0)
static void *allocate(void *ctx, size_t size) { (void)ctx; return malloc(size); }
static void *resize(void *ctx, void *p, size_t old, size_t size) { (void)ctx; (void)old; return realloc(p,size); }
static void release(void *ctx, void *p, size_t size) { (void)ctx; (void)size; free(p); }

typedef struct failures {
    size_t call, fail_at, live;
} failures;

static void *fault_alloc(void *ctx, size_t size) {
    failures *f=ctx;
    if (++f->call==f->fail_at) return NULL;
    void *p=malloc(size);
    if (p) ++f->live;
    return p;
}

static void *fault_resize(void *ctx, void *p, size_t old, size_t size) {
    failures *f=ctx;
    (void)old;
    if (!p) return fault_alloc(ctx,size);
    return ++f->call==f->fail_at ? NULL : realloc(p,size);
}

static void fault_release(void *ctx, void *p, size_t size) {
    failures *f=ctx;
    (void)size;
    if (p) --f->live;
    free(p);
}

static size_t invoked, expanded;
static bool handle(im_menu *menu, im_menu_action action, size_t index, void *ctx) {
    (void)ctx;
    if (action == IM_MENU_EXPAND) expanded = index+1;
    if (action == IM_MENU_EXECUTE) invoked = index+1;
    if (action == IM_MENU_DISMISS) im_menu_close(menu);
    return true;
}

static void close_parent(im_peer_tree *tree, const im_peer_event *ev, void *ctx) {
    im_menu_flyout *f=ctx;
    if (ev->kind==IM_PEER_EVENT_FOCUS_CHANGED && f->depth==2 && f->levels[0]->rows &&
        tree->focused_peer==f->levels[0]->rows[0].peer) im_menu_flyout_close(f);
}

static void changed_property(im_peer_tree *tree, const im_peer_event *ev, void *ctx) {
    (void)tree;
    if (ev->kind==IM_PEER_EVENT_PROPERTY_CHANGED) ++*(unsigned *)ctx;
}

static bool disable_earlier(const im_command *command, void *param, void *ctx) {
    (void)command;
    (void)param;
    im_command_set_enabled(ctx,false);
    return true;
}

static bool permitted(const im_command *command, void *param, void *ctx) {
    (void)command;
    return param!=NULL && *(bool *)ctx;
}

typedef struct request_log {
    unsigned count;
    im_rect anchors[4];
    im_menu_trigger origins[4];
} request_log;

static bool requested(im_menu_trigger origin, im_rect anchor, void *ctx) {
    request_log *log=ctx;
    unsigned i=log->count++;
    if (i>=4) return true;
    log->anchors[i]=anchor;
    log->origins[i]=origin;
    return false;
}

static int runs;
static void reopen(im_command *cmd, void *parameter, void *ctx) {
    (void)cmd;
    (void)parameter;
    im_menu_flyout *f=ctx;
    im_rect anchor=f->levels[0]->bounds;
    im_menu_flyout_close(f);
    if (im_menu_flyout_open(f,anchor,250)) ++runs;
}

static void reopen_and_destroy(im_command *cmd, void *parameter, void *ctx) {
    reopen(cmd,parameter,ctx);
    im_command_destroy(cmd);
}

static bool replace_on_query(const im_command *cmd, void *parameter, void *ctx) {
    (void)cmd;
    (void)parameter;
    im_menu_flyout *f=ctx;
    if (f->depth==1) {
        im_rect anchor=f->levels[0]->bounds;
        im_menu_flyout_close(f);
        return im_menu_flyout_open(f,anchor,2700);
    }
    return true;
}

static void execute(im_command *cmd, void *parameter, void *ctx) {
    if (parameter==ctx && cmd->enabled) ++runs;
}

static void count_execute(im_command *cmd, void *parameter, void *ctx) {
    if (parameter==ctx && cmd->enabled) ++(*(int *)ctx);
}

static bool glass;
static im_host_result transparency(void *ctx, bool *enabled) { (void)ctx; *enabled = glass; return IM_HOST_OK; }

enum { SHOT_W = 260, SHOT_H = 200 };

static bool shoot(im_popup_manager *manager, im_palette palette, uint32_t *pixels) {
    for (int i=0; i<SHOT_W*SHOT_H; ++i) pixels[i] = 0xff808080;
    im_surface s = {.pixels=pixels,.width=SHOT_W,.height=SHOT_H,.stride=SHOT_W,.scale=IM_ONE,.palette=palette};
    return im_popup_manager_paint(manager,&s,(im_rect){0,0,D(SHOT_W),D(SHOT_H)},9000);
}

/* Every pixel of a scroll edge but its arrow has the colour of the presenter beside the rows. */
static bool even_edge(const uint32_t *pixels, const im_menu_level *level, bool down, uint32_t ground) {
    im_rect v = level->menu.layout.viewport;
    /* Within the round corners of the presenter. */
    int left = (level->bounds.left+v.left)/IM_ONE+8, right = (level->bounds.left+v.right)/IM_ONE-8;
    int top = (level->bounds.top+(down ? v.bottom-D(16) : v.top))/IM_ONE;
    int arrow = left+(right-left-12)/2, ink = 0;
    for (int y=top; y<top+16; ++y) for (int x=left; x<right; ++x) {
        bool same = pixels[y*SHOT_W+x] == ground;
        if (x >= arrow-1 && x < arrow+13) ink += !same;
        else if (!same) return false;
    }
    return ink > 3;
}

/* A command that is asked whether it can run while a menu opens. It reads the options of its application and sets them for the next opening. */
typedef struct asked {
    im_menu_flyout *flyout;
    bool touch, pointer, keyboard;
} asked;

static bool set_for_next(const im_command *command, void *param, void *ctx) {
    (void)command;
    (void)param;
    asked *a = ctx;
    a->touch = a->flyout->options.touch;
    a->pointer = a->flyout->options.pointer_open;
    a->keyboard = a->flyout->options.keyboard_open;
    a->flyout->options.keyboard_open = false;
    a->flyout->options.pointer_open = a->flyout->options.touch = true;
    return true;
}

static int check_device_of_an_opening(im_menu_options o) {
    im_menu_item item = {.label="Copy"};
    im_command command;
    CHECK(im_command_init_standard(&command,o.alloc,IM_STD_CMD_COPY));
    im_popup_manager manager;
    im_popup_manager_init(&manager,o.alloc,1024*1024,NULL,IM_PEER_NONE);
    im_menu_binding binding = {.item=&item,.command=&command};
    o.touch = o.pointer_open = o.keyboard_open = false;
    im_menu_flyout f = {.manager=&manager,.options=o,.work={0,0,D(SHOT_W),D(SHOT_H)},.source=&item,.count=1,.bindings=&binding,.binding_count=1};
    asked a = {.flyout=&f};
    im_command_set_handlers(&command,execute,NULL,set_for_next,&a);
    im_menu_context context;
    im_menu_context_init(&context,&f,(im_rect){0});
    im_input_event key = {.kind=IM_INPUT_KEY_DOWN,.key=0x5d};
    CHECK(im_menu_context_input(&context,&key,IM_ONE) && f.depth == 1);
    CHECK(!a.touch && !a.pointer && !a.keyboard); /* It saw what the application had set, and not the device of this opening. */
    CHECK(f.levels[0]->menu.keyboard && !f.levels[0]->menu.options.touch);
    im_menu_flyout_close(&f);
    CHECK(f.options.touch && f.options.pointer_open && !f.options.keyboard_open); /* And what it set stays for the next one. */
    im_popup_manager_destroy(&manager);
    im_command_destroy(&command);
    return 0;
}

bool gallery_page_menu(im_surface *surface, const im_menu_options *options, const im_menu_item *items,
                       size_t count, const im_input_event *events, size_t event_count,
                       bool (*inspect)(im_menu *menu));

/* The page of the gallery: a level that a late key opened is there, and a picture that is not whole is none. */
static int check_gallery_page(im_menu_options o) {
    static uint32_t whole[SHOT_W*SHOT_H], shot[SHOT_W*SHOT_H];
    im_menu_item inside = {.label="Inside"}, item = {.kind=IM_MENU_SUBMENU,.label="More",.children=&inside,.count=1};
    o.reduced_motion = false;
    o.keyboard_open = true;
    im_input_event right = {.kind=IM_INPUT_KEY_DOWN,.key=IM_VK_RIGHT};
    im_surface s = {.pixels=whole,.width=SHOT_W,.height=SHOT_H,.stride=SHOT_W,.scale=IM_ONE,.palette=o.palette};
    for (int i=0; i<SHOT_W*SHOT_H; ++i) whole[i] = 0xff808080;
    CHECK(gallery_page_menu(&s,&o,&item,1,&right,1,NULL));
    s.pixels = shot;
    for (int late=0; late<3; ++late) {
        right.timestamp_ms = late == 0 ? 1600 : late == 1 ? 900 : UINT32_MAX-200;
        for (int i=0; i<SHOT_W*SHOT_H; ++i) shot[i] = 0xff808080;
        CHECK(gallery_page_menu(&s,&o,&item,1,&right,1,NULL) && !memcmp(whole,shot,sizeof(shot)));
    }
    size_t refused = 0;
    for (size_t k=1; k<=512; ++k) {
        failures fault = {.fail_at=k};
        im_menu_options poor = o;
        poor.alloc = (im_allocator){fault_alloc,fault_resize,fault_release,&fault};
        for (int i=0; i<SHOT_W*SHOT_H; ++i) shot[i] = 0xff808080;
        bool painted = gallery_page_menu(&s,&poor,&item,1,&right,1,NULL);
        CHECK(!fault.live && (!painted || !memcmp(whole,shot,sizeof(shot))));
        if (!painted) ++refused;
        if (fault.call < k) {
            CHECK(painted);
            break;
        }
        CHECK(k < 512);
    }
    CHECK(refused > 3);
    return 0;
}

/* The ground of a menu with acrylic, without it and in a contrast theme, and the focus frame of the first item. */
static int check_ground_and_opening(im_menu_options o) {
    static uint32_t shot[SHOT_W*SHOT_H], plain[SHOT_W*SHOT_H];
    im_menu_item child = {.label="Child"};
    im_menu_item list[12];
    for (int i=0; i<12; ++i) list[i] = (im_menu_item){.label="WWWWWW"};
    list[0].disabled = true;
    list[3] = (im_menu_item){.kind=IM_MENU_SUBMENU,.label="More",.children=&child,.count=1};
    im_host host = {.version=IM_HOST_VERSION,.size=(uint32_t)sizeof(host),.transparency_enabled=transparency};
    im_popup_manager manager;
    im_popup_manager_init(&manager,o.alloc,1024*1024,NULL,IM_PEER_NONE);
    im_popup_mgr_set_host(&manager,&host);
    o.max_width = D(SHOT_W);
    o.max_height = D(130);
    o.reduced_motion = true;
    im_menu_flyout f = {.manager=&manager,.options=o,.work={0,0,D(SHOT_W),D(SHOT_H)},.source=list,.count=12};
    im_rect at = {D(20),D(20),D(20),D(20)};
    im_palette palettes[3] = {o.palette,o.palette,o.palette};
    palettes[0].theme = IM_LIGHT;
    palettes[1].theme = IM_DARK;
    palettes[2].theme = IM_CONTRAST;
    for (int i=0; i<IM_SLOT_COUNT; ++i) palettes[2].slot[i] = 0xffffff00;
    palettes[2].slot[IM_SLOT_COLOR_WINDOW] = 0xff102030;
    for (int theme=0; theme<3; ++theme) for (int live=0; live<2; ++live) {
        glass = live != 0;
        f.options.palette = palettes[theme];
        for (int place=0; place<3; ++place) {
            uint32_t grounds[2];
            for (int own=0; own<2; ++own) {
                f.options.fallback_light = own ? 0xfff9fbfd : 0;
                f.options.fallback_dark = own ? 0xff2b323c : 0;
                CHECK(im_menu_flyout_open(&f,at,0));
                im_menu_level *level = f.levels[0];
                im_fixed end = level->menu.layout.extent-level->menu.layout.height;
                CHECK(end > D(60));
                level->menu.offset = place == 0 ? 0 : place == 1 ? D(47) : end;
                memcpy(plain,shot,sizeof(shot));
                CHECK(shoot(&manager,palettes[theme],shot) && level->painted);
                uint32_t ground = shot[(level->bounds.top/IM_ONE+60)*SHOT_W+level->bounds.left/IM_ONE+2];
                grounds[own] = ground;
                if (theme == 2) CHECK(ground == 0x102030);
                else if (own && !live) CHECK(ground == (theme ? 0x2b323c : 0xf9fbfd));
                else CHECK(ground != 0x2b323c && ground != 0xf9fbfd);
                CHECK(place == 0 || even_edge(shot,level,false,ground));
                CHECK(place == 2 || even_edge(shot,level,true,ground));
                im_menu_flyout_close(&f);
            }
            /* Live acrylic and a contrast theme look the same with colours of the menu's own. */
            CHECK((live || theme == 2) == !memcmp(plain,shot,sizeof(shot)));
            CHECK((live || theme == 2) == (grounds[0] == grounds[1]));
        }
    }
    /* Two menus have a colour each, and an open one follows the theme with its selection kept. */
    glass = false;
    im_popup_manager others;
    im_popup_manager_init(&others,o.alloc,1024*1024,NULL,IM_PEER_NONE);
    im_popup_mgr_set_host(&others,&host);
    f.options.palette = palettes[0];
    im_menu_flyout second = {.manager=&others,.options=f.options,.work=f.work,.source=list,.count=12};
    second.options.fallback_light = 0xff336699;
    CHECK(im_menu_flyout_open(&f,at,0) && im_menu_flyout_open(&second,at,0));
    int spot = (f.levels[0]->bounds.top/IM_ONE+20)*SHOT_W+f.levels[0]->bounds.left/IM_ONE+2;
    CHECK(shoot(&others,palettes[0],shot) && shot[spot] == 0x336699);
    CHECK(shoot(&manager,palettes[0],shot) && shot[spot] == 0xf9fbfd);
    im_input_event key = {.kind=IM_INPUT_KEY_DOWN,.key=IM_VK_DOWN,.timestamp_ms=10};
    CHECK(im_menu_flyout_input(&f,&key,IM_ONE) && f.levels[0]->menu.focus == 2);
    f.levels[0]->menu.offset = D(20);
    /* The surface still has the old theme: the menu paints the ground and its text in one. */
    for (int k=0; k<4; ++k) {
        static const uint32_t want[4] = {0x2b323c,0x102030,0x2b323c,0xf9fbfd};
        static const int next[4] = {1,2,1,0};
        CHECK(im_menu_flyout_set_palette(&f,&palettes[next[k]]));
        CHECK(shoot(&manager,palettes[0],shot) && shot[spot] == want[k]);
        CHECK(f.levels[0]->menu.focus == 2 && f.levels[0]->menu.offset == D(20) && f.options.palette.theme == palettes[next[k]].theme);
    }
    glass = true;
    CHECK(shoot(&manager,palettes[0],shot) && shot[spot] != 0xf9fbfd);
    glass = false;
    CHECK(shoot(&manager,palettes[0],shot) && shot[spot] == 0xf9fbfd);
    im_menu_flyout_close(&f);
    im_menu_flyout_close(&second);
    /* A colour for one theme leaves the other alone, and a menu that is still opening blends its own colour in. */
    second.options.palette = palettes[1];
    second.options.fallback_dark = 0;
    CHECK(im_menu_flyout_open(&second,at,0) && shoot(&others,palettes[1],plain));
    im_menu_flyout_close(&second);
    second.options.fallback_light = 0;
    CHECK(im_menu_flyout_open(&second,at,0) && shoot(&others,palettes[1],shot) && shot[spot] == plain[spot]);
    im_menu_flyout_close(&second);
    second.options.fallback_dark = 0xffff0000;
    second.options.reduced_motion = false;
    CHECK(im_menu_flyout_open(&second,at,0));
    im_surface half = {.pixels=shot,.width=SHOT_W,.height=SHOT_H,.stride=SHOT_W,.scale=IM_ONE,.palette=palettes[1]};
    for (int i=0; i<SHOT_W*SHOT_H; ++i) shot[i] = 0;
    CHECK(im_popup_manager_paint(&others,&half,(im_rect){0,0,D(SHOT_W),D(SHOT_H)},40));
    CHECK((shot[spot+40*SHOT_W]&0xff0000) && (shot[spot+40*SHOT_W]&0xff0000) != 0xff0000 && !(shot[spot+40*SHOT_W]&0xffff));
    im_menu_flyout_close(&second);
    im_popup_manager_destroy(&others);

    /* A key opens the menu with the frame that the arrows draw, on the first item that is enabled. A pointer opens it without. */
    im_menu_context context;
    im_menu_context_init(&context,&f,at);
    key = (im_input_event){.kind=IM_INPUT_KEY_DOWN,.key=0x5d,.timestamp_ms=20};
    CHECK(im_menu_context_input(&context,&key,IM_ONE) && f.depth == 1);
    im_menu *menu = &f.levels[0]->menu;
    CHECK(menu->focus == 1 && shoot(&manager,palettes[0],shot));
    key.key = IM_VK_DOWN;
    CHECK(im_menu_flyout_input(&f,&key,IM_ONE) && menu->focus == 2);
    key.key = IM_VK_UP;
    CHECK(im_menu_flyout_input(&f,&key,IM_ONE) && menu->focus == 1 && !menu->offset);
    CHECK(shoot(&manager,palettes[0],plain) && !memcmp(plain,shot,sizeof(shot)));
    /* The key that opens a submenu shows its focus. The pointer that opens it does not. */
    key.key = IM_VK_DOWN;
    CHECK(im_menu_flyout_input(&f,&key,IM_ONE) && im_menu_flyout_input(&f,&key,IM_ONE) && menu->focus == 3);
    /* Where the left side of the frame of this row is. */
    im_rect row = menu->rows[3].bounds;
    int mark = ((f.levels[0]->bounds.top+(row.top+row.bottom)/2-menu->offset)/IM_ONE)*SHOT_W+f.levels[0]->bounds.left/IM_ONE+2;
    CHECK(shoot(&manager,palettes[0],plain) && plain[mark] != 0xf9fbfd);
    im_fixed place = menu->offset;
    f.options.fallback_light = 0xff0000ff; /* for the next opening */
    key.key = IM_VK_RIGHT;
    CHECK(im_menu_flyout_input(&f,&key,IM_ONE) && f.depth == 2 && f.levels[1]->menu.keyboard);
    im_rect low = f.levels[1]->bounds;
    int inner = (low.top/IM_ONE+14)*SHOT_W+low.right/IM_ONE-10;
    int child_mark = (low.top/IM_ONE+(low.bottom-low.top)/(2*IM_ONE))*SHOT_W+low.left/IM_ONE+2;
    /* One frame at a time, in the submenu now. A new theme reaches both levels and moves neither. */
    for (int k=0; k<4; ++k) {
        static const uint32_t want[4] = {0xf9fbfd,0x2b323c,0x102030,0xf9fbfd};
        static const int next[4] = {0,1,2,0};
        CHECK(im_menu_flyout_set_palette(&f,&palettes[next[k]]) && shoot(&manager,palettes[0],shot));
        CHECK(shot[inner] == want[k] && shot[child_mark] != want[k] && shot[mark] == want[k]);
        CHECK(menu->focus == 3 && menu->offset == place && f.levels[1]->menu.focus == 0 && f.depth == 2);
    }
    im_palette wrong = palettes[1];
    wrong.theme = (im_theme)3;
    CHECK(!im_menu_flyout_set_palette(&f,&wrong) && !im_menu_flyout_set_palette(&f,NULL));
    CHECK(shoot(&manager,palettes[0],shot) && shot[inner] == 0xf9fbfd && f.options.palette.theme == IM_LIGHT);
    /* The item takes its frame back with the key that closes the submenu, and without it under a pointer. */
    key.key = IM_VK_LEFT;
    CHECK(im_menu_flyout_input(&f,&key,IM_ONE) && f.depth == 1 && menu->focus == 3);
    CHECK(shoot(&manager,palettes[0],shot) && !memcmp(plain,shot,sizeof(shot)));
    f.options.fallback_light = 0xfff9fbfd;
    im_menu_flyout_close(&f);
    key.key = 0x5d;
    CHECK(im_menu_context_input(&context,&key,IM_ONE) && f.depth == 1);
    menu = &f.levels[0]->menu;
    im_rect more = menu->rows[3].bounds;
    im_input_event over = {.kind=IM_INPUT_POINTER_MOVE,.device=IM_DEVICE_MOUSE,.timestamp_ms=100,
        .dev_x=f.levels[0]->bounds.left+more.left+D(8),.dev_y=f.levels[0]->bounds.top+more.top+D(4)};
    CHECK(im_menu_flyout_input(&f,&over,IM_ONE) && menu->pending == 3);
    CHECK(im_menu_flyout_tick(&f,f.levels[0]->popup,600) && f.depth == 2 && !f.levels[1]->menu.keyboard);
    im_menu_flyout_close(&f);
    im_input_event press = {.kind=IM_INPUT_SECONDARY_DOWN,.device=IM_DEVICE_MOUSE,.dev_x=D(20),.dev_y=D(20),.timestamp_ms=700};
    (void)im_menu_context_input(&context,&press,IM_ONE);
    press.kind = IM_INPUT_SECONDARY_UP;
    CHECK(im_menu_context_input(&context,&press,IM_ONE) && f.depth == 1 && f.levels[0]->menu.focus == 1);
    CHECK(shoot(&manager,palettes[0],shot) && memcmp(plain,shot,sizeof(shot)));
    /* Opened by a pointer, the first arrow shows the frame, and so does the submenu that a key opens. */
    menu = &f.levels[0]->menu;
    over.timestamp_ms = 800;
    over.dev_x = f.levels[0]->bounds.left+more.left+D(8);
    over.dev_y = f.levels[0]->bounds.top+more.top+D(4);
    CHECK(im_menu_flyout_input(&f,&over,IM_ONE) && im_menu_flyout_tick(&f,f.levels[0]->popup,1300) && f.depth == 2);
    CHECK(!menu->keyboard && !f.levels[1]->menu.keyboard);
    key.key = IM_VK_LEFT;
    CHECK(im_menu_flyout_input(&f,&key,IM_ONE) && f.depth == 1 && menu->keyboard && menu->focus == 3);
    key.key = IM_VK_RIGHT;
    CHECK(im_menu_flyout_input(&f,&key,IM_ONE) && f.depth == 2 && f.levels[1]->menu.keyboard);
    im_menu_flyout_close(&f);
    /* A program that sets both flags has a pointer opening. */
    f.options.keyboard_open = f.options.pointer_open = true;
    CHECK(im_menu_flyout_open(&f,at,1400) && !f.levels[0]->menu.keyboard);
    im_menu_flyout_close(&f);

    /* Enter runs the first command at once, however many rows before it cannot be chosen. */
    for (int i=0; i<11; ++i) list[i] = (im_menu_item){.label="Unavailable",.disabled=true};
    list[0] = (im_menu_item){.kind=IM_MENU_SEPARATOR};
    list[11] = (im_menu_item){.kind=IM_MENU_SPLIT,.label="Run",.children=&child,.count=1};
    f.fallback = handle;
    key.key = 0x5d;
    CHECK(im_menu_context_input(&context,&key,IM_ONE) && f.depth == 1);
    menu = &f.levels[0]->menu;
    CHECK(menu->focus == 11 && menu->keyboard && menu->offset > 0);
    CHECK(menu->rows[11].bounds.bottom-menu->offset <= menu->layout.viewport.bottom);
    invoked = 0;
    key.key = IM_VK_RETURN;
    CHECK(im_menu_flyout_input(&f,&key,IM_ONE) && !invoked);
    key.kind = IM_INPUT_KEY_UP;
    CHECK(im_menu_flyout_input(&f,&key,IM_ONE) && invoked == 12);
    im_menu_flyout_close(&f);
    invoked = 0;
    /* A menu with nothing to choose opens without a frame: a key and a pointer give the same picture, and Enter runs nothing. */
    list[11].disabled = true;
    key = (im_input_event){.kind=IM_INPUT_KEY_DOWN,.key=0x5d,.timestamp_ms=900};
    CHECK(im_menu_context_input(&context,&key,IM_ONE) && f.depth == 1 && f.levels[0]->menu.focus == SIZE_MAX);
    CHECK(shoot(&manager,palettes[0],shot));
    key.key = IM_VK_RETURN;
    (void)im_menu_flyout_input(&f,&key,IM_ONE);
    key.kind = IM_INPUT_KEY_UP;
    (void)im_menu_flyout_input(&f,&key,IM_ONE);
    CHECK(f.depth == 1 && !invoked);
    im_menu_flyout_close(&f);
    im_menu_context_init(&context,&f,at);
    press = (im_input_event){.kind=IM_INPUT_SECONDARY_DOWN,.device=IM_DEVICE_MOUSE,.dev_x=at.left,.dev_y=at.bottom,.timestamp_ms=950};
    (void)im_menu_context_input(&context,&press,IM_ONE);
    press.kind = IM_INPUT_SECONDARY_UP;
    CHECK(im_menu_context_input(&context,&press,IM_ONE) && f.depth == 1 && shoot(&manager,palettes[0],plain));
    CHECK(!memcmp(plain,shot,sizeof(shot)));
    im_menu_flyout_close(&f);

    /* A finger opens the menu and a key its submenu: the split item that is first there has the frame, and Enter runs it at once. */
    im_menu_item inside[2] = {{.kind=IM_MENU_SPLIT,.label="Inside",.children=&child,.count=1},{.label="After"}};
    list[1] = (im_menu_item){.kind=IM_MENU_SUBMENU,.label="Under",.children=inside,.count=2};
    im_input_event hold = {.kind=IM_INPUT_POINTER_DOWN,.device=IM_DEVICE_TOUCH,.pointer_id=9,.dev_x=D(20),.dev_y=D(20),.timestamp_ms=1000};
    (void)im_menu_context_input(&context,&hold,IM_ONE);
    CHECK(im_menu_context_frame(&context,1500) && f.depth == 1 && f.levels[0]->menu.options.touch);
    hold.kind = IM_INPUT_POINTER_UP;
    hold.timestamp_ms = 1550;
    (void)im_menu_context_input(&context,&hold,IM_ONE);
    key = (im_input_event){.kind=IM_INPUT_KEY_DOWN,.key=IM_VK_RIGHT,.timestamp_ms=1600};
    CHECK(f.levels[0]->menu.focus == 1 && im_menu_flyout_input(&f,&key,IM_ONE) && f.depth == 2);
    menu = &f.levels[1]->menu;
    CHECK(menu->options.touch && menu->keyboard && menu->focus == 0);
    low = f.levels[1]->bounds;
    child_mark = ((low.top+(menu->rows[0].bounds.top+menu->rows[0].bounds.bottom)/2)/IM_ONE)*SHOT_W+low.left/IM_ONE+2;
    CHECK(shoot(&manager,palettes[0],shot) && shot[child_mark] != 0xf9fbfd);
    key.key = IM_VK_RETURN;
    CHECK(im_menu_flyout_input(&f,&key,IM_ONE) && !invoked);
    key.kind = IM_INPUT_KEY_UP;
    CHECK(im_menu_flyout_input(&f,&key,IM_ONE) && invoked == 1);
    im_menu_flyout_close(&f);

    /* The device of a context opening is gone with it, whether the menu opened or not: the application's own opening is as it set it. */
    f.options.touch = f.options.pointer_open = f.options.keyboard_open = false;
    for (int turn=0; turn<4; ++turn) {
        f.count = turn&1 ? 0 : 12;
        if (turn<2) {
            key = (im_input_event){.kind=IM_INPUT_KEY_DOWN,.key=0x5d,.timestamp_ms=2000};
            CHECK(im_menu_context_input(&context,&key,IM_ONE) == !(turn&1));
        } else {
            hold.kind = IM_INPUT_POINTER_DOWN;
            hold.timestamp_ms = 2000;
            (void)im_menu_context_input(&context,&hold,IM_ONE);
            (void)im_menu_context_frame(&context,2500);
            hold.kind = IM_INPUT_POINTER_UP;
            hold.timestamp_ms = 2550;
            (void)im_menu_context_input(&context,&hold,IM_ONE);
        }
        CHECK(f.depth == !(turn&1));
        im_menu_flyout_close(&f);
        f.count = 12;
        CHECK(!f.options.touch && !f.options.pointer_open && !f.options.keyboard_open);
        CHECK(im_menu_flyout_open(&f,at,2600) && !f.levels[0]->menu.keyboard && !f.levels[0]->menu.options.touch);
        im_menu_flyout_close(&f);
    }
    im_popup_manager_destroy(&manager);
    return 0;
}

static bool mock_trans_enabled;
static im_host_result mock_transparency(void *ctx, bool *out_enabled) {
    (void)ctx;
    *out_enabled = mock_trans_enabled;
    return IM_HOST_OK;
}

static uint32_t *new_canvas(int w, int h, uint32_t fill) {
    uint32_t *px = malloc((size_t)w * (size_t)h * sizeof(uint32_t));
    if (!px) return NULL;
    for (int i = 0; i < w * h; ++i) px[i] = fill;
    return px;
}

static bool has_diff_pixel(const uint32_t *a, const uint32_t *b, int stride,
                           int x0, int y0, int x1, int y1) {
    for (int y = y0; y < y1; ++y)
        for (int x = x0; x < x1; ++x)
            if ((a[y * stride + x] & 0xffffffu) != (b[y * stride + x] & 0xffffffu)) return true;
    return false;
}

static bool all_equal_pixel(const uint32_t *px, int stride,
                            int x0, int y0, int x1, int y1, uint32_t want) {
    for (int y = y0; y < y1; ++y)
        for (int x = x0; x < x1; ++x)
            if ((px[y * stride + x] & 0xffffffu) != (want & 0xffffffu)) return false;
    return true;
}

static int reject_focus_calls;
static bool reject_focus_handler(im_menu *menu, im_menu_action action, size_t index, void *ctx) {
    (void)menu; (void)ctx;
    if (action == IM_MENU_FOCUS) { ++reject_focus_calls; return false; }
    if (action == IM_MENU_EXECUTE) invoked = index + 1;
    if (action == IM_MENU_EXPAND) expanded = index + 1;
    return true;
}

typedef struct grow_parent_ctx {
    im_command *parent_cmd;
    bool fired;
} grow_parent_ctx;

typedef struct focus_mutate_ctx {
    im_command *parent_cmd;
    const char *label;
    bool fired;
} focus_mutate_ctx;

static void focus_mutate_parent(im_peer_tree *tree, const im_peer_event *ev, void *ctx) {
    (void)tree;
    focus_mutate_ctx *m = ctx;
    if (ev->kind == IM_PEER_EVENT_FOCUS_CHANGED && !m->fired) {
        m->fired = true;
        (void)im_command_set_label(m->parent_cmd, m->label);
    }
}

static bool can_exec_grow_parent(const im_command *cmd, void *parameter, void *ctx) {
    (void)cmd; (void)parameter;
    grow_parent_ctx *g = ctx;
    if (!g->fired) {
        g->fired = true;
        (void)im_command_set_label(g->parent_cmd, "a\nb\nc\nd\ne");
    }
    return true;
}

static int check_menu_rules(im_menu_flyout *f, const im_peer_tree *tree, int *exec_runs) {
    for (size_t d = 0; d < f->depth; ++d) {
        im_menu *m = &f->levels[d]->menu;
        im_fixed max_off = m->layout.extent > m->layout.height ? m->layout.extent - m->layout.height : 0;
        CHECK(m->offset >= 0 && m->offset <= max_off);
        size_t idxs[4] = {m->focus, m->hover, m->pending, m->pressed};
        for (int k = 0; k < 4; ++k) {
            if (idxs[k] == SIZE_MAX) continue;
            CHECK(idxs[k] < m->count && !m->items[idxs[k]].disabled &&
                  m->items[idxs[k]].kind != IM_MENU_SEPARATOR && im_menu_visible_row(m, idxs[k], NULL));
        }
        if (d + 1 == f->depth) {
            if (m->focus == SIZE_MAX) {
                CHECK(tree->focused_peer == m->peer);
                int before = *exec_runs;
                int keys[2] = {IM_VK_RETURN, IM_VK_SPACE};
                for (int ki = 0; ki < 2; ++ki) {
                    im_input_event kd = {.kind = IM_INPUT_KEY_DOWN, .key = keys[ki]};
                    im_input_event ku = {.kind = IM_INPUT_KEY_UP, .key = keys[ki]};
                    (void)im_menu_flyout_input(f, &kd, IM_ONE);
                    (void)im_menu_flyout_input(f, &ku, IM_ONE);
                    CHECK(*exec_runs == before && f->depth == d + 1 && m->open);
                }
            } else {
                im_peer_info info = {0};
                CHECK(im_peer_get_info(tree, m->rows[m->focus].peer, &info) == IM_PEER_OK);
                CHECK((info.state_flags & IM_PEER_STATE_ENABLED) != 0 &&
                      (info.state_flags & IM_PEER_STATE_OFFSCREEN) == 0);
            }
        }
        if (d + 1 < f->depth) {
            im_menu_level *parent = f->levels[d];
            im_menu_level *child = f->levels[d + 1];
            CHECK(parent->menu.expanded < parent->count);
            CHECK(!parent->menu.items[parent->menu.expanded].disabled);
            CHECK(im_menu_visible_row(&parent->menu, parent->menu.expanded, NULL));
            im_peer_info oinfo = {0};
            CHECK(im_peer_get_info(tree, parent->rows[parent->menu.expanded].peer, &oinfo) == IM_PEER_OK);
            CHECK((oinfo.state_flags & IM_PEER_STATE_OFFSCREEN) == 0);
            int64_t cw = (int64_t)child->bounds.right - child->bounds.left;
            bool right_fits = (int64_t)parent->bounds.right + cw <= f->work.right && parent->bounds.right >= f->work.left;
            bool left_fits = (int64_t)parent->bounds.left - cw >= f->work.left && parent->bounds.left <= f->work.right;
            if (right_fits || left_fits) {
                CHECK(child->bounds.left >= parent->bounds.right || child->bounds.right <= parent->bounds.left);
            }
            im_peer_info cinfo = {0};
            CHECK(im_peer_get_info(tree, child->menu.peer, &cinfo) == IM_PEER_OK);
            CHECK(cinfo.bounds.left == child->bounds.left && cinfo.bounds.top == child->bounds.top &&
                  cinfo.bounds.right == child->bounds.right && cinfo.bounds.bottom == child->bounds.bottom);
        }
    }
    return 0;
}

static int apply_pair_op(im_menu_flyout *f, im_command *c0, int op, int step) {
    im_rect pb = f->levels[0]->bounds;
    switch (op) {
    case 0: /* labels */
        CHECK(im_command_set_label(c0, (step & 1) ? "a" : "a\nb\nc\nd\ne"));
        break;
    case 1: { /* scroll */
        im_input_event wh = {.kind = IM_INPUT_POINTER_WHEEL,
                             .dev_x = (pb.left + pb.right) / 2,
                             .dev_y = (pb.top + pb.bottom) / 2,
                             .wheel_dy = f->levels[0]->menu.offset > 0 ? 120 : -120};
        (void)im_menu_flyout_input(f, &wh, IM_ONE);
        break;
    }
    case 2: /* size / work-area width change + refresh (including fractional 160.5 DIP width) */
        f->work.right = (step & 1) ? D(400) : D(190);
        f->levels[0]->menu.options.max_width = (step & 1) ? D(160) + IM_ONE / 2 : D(130);
        CHECK(im_command_set_label(c0, (step & 1) ? "Top wrapped label text saturating width" : "Top"));
        break;
    case 3: { /* pointer */
        im_input_event mv = {.kind = IM_INPUT_POINTER_MOVE, .device = IM_DEVICE_MOUSE,
                             .dev_x = (pb.left + pb.right) / 2,
                             .dev_y = pb.top + D(20) + (step & 1 ? D(30) : 0)};
        (void)im_menu_flyout_input(f, &mv, IM_ONE);
        break;
    }
    case 4: { /* key */
        im_input_event kd = {.kind = IM_INPUT_KEY_DOWN, .key = (step & 1) ? IM_VK_RIGHT : IM_VK_DOWN};
        (void)im_menu_flyout_input(f, &kd, IM_ONE);
        break;
    }
    case 5: /* submenu open / close */
        if (f->depth > 1) {
            im_input_event esc = {.kind = IM_INPUT_KEY_DOWN, .key = IM_VK_ESCAPE};
            (void)im_menu_flyout_input(f, &esc, IM_ONE);
            CHECK(f->depth == 1);
        } else {
            CHECK(im_menu_activate(&f->levels[0]->menu, 1, true) && f->depth == 2 &&
                  im_menu_visible_row(&f->levels[0]->menu, 1, NULL));
        }
        break;
    }
    return 0;
}

static int test_settle_pairs(const im_font *font, im_allocator alloc) {
    /* One test running all 6 x 6 ordered pairs of (labels, scroll, size, pointer, key, submenu open/close). */
    for (int a = 0; a < 6; ++a)
    for (int b = 0; b < 6; ++b) {
        im_command c0 = {0}, c1 = {0}, c2 = {0}, cl = {0};
        bool allow = true;
        int exec_runs = 0;
        im_command_init(&c0, alloc); im_command_init(&c1, alloc);
        im_command_init(&c2, alloc); im_command_init(&cl, alloc);
        im_command_set_handlers(&c0, count_execute, &exec_runs, permitted, &allow);
        im_command_set_handlers(&c1, count_execute, &exec_runs, permitted, &allow);
        im_command_set_handlers(&c2, count_execute, &exec_runs, permitted, &allow);
        im_command_set_handlers(&cl, count_execute, &exec_runs, permitted, &allow);
        CHECK(im_command_set_label(&c0, "a"));
        CHECK(im_command_set_label(&c1, "Sub"));
        CHECK(im_command_set_label(&c2, "Split"));
        CHECK(im_command_set_label(&cl, "Leaf"));
        im_menu_item leaf = {.kind = IM_MENU_COMMAND, .label = "Leaf"};
        im_menu_item pitems[4] = {
            {.kind = IM_MENU_COMMAND, .label = "a"},
            {.kind = IM_MENU_SUBMENU, .label = "Sub", .children = &leaf, .count = 1},
            {.kind = IM_MENU_SPLIT, .label = "Split", .children = &leaf, .count = 1},
            {.kind = IM_MENU_COMMAND, .label = "Tail"}
        };
        im_menu_binding pbinds[4] = {
            {.item = &pitems[0], .command = &c0, .parameter = &exec_runs},
            {.item = &pitems[1], .command = &c1, .parameter = &exec_runs},
            {.item = &pitems[2], .command = &c2, .parameter = &exec_runs},
            {.item = &leaf, .command = &cl, .parameter = &exec_runs}
        };
        im_peer_tree ptree;
        im_peer_id proot = IM_PEER_NONE;
        im_peer_desc powner = {.role = IM_ROLE_WINDOW, .state_flags = IM_PEER_STATE_ENABLED | IM_PEER_STATE_KEYBOARD_FOCUSABLE};
        CHECK(im_peer_tree_init(&ptree, alloc) == IM_PEER_OK);
        CHECK(im_peer_create(&ptree, IM_PEER_NONE, &powner, &proot) == IM_PEER_OK);
        CHECK(im_peer_set_focus(&ptree, proot) == IM_PEER_OK);
        im_popup_manager pmgr;
        im_popup_manager_init(&pmgr, alloc, 1024 * 1024, &ptree, proot);
        im_menu_flyout pf = {
            .manager = &pmgr,
            .options = {.alloc = alloc, .font = font, .max_width = D(180), .max_height = D(110),
                        .text_scale = 100, .palette = {.theme = IM_LIGHT}, .wrap_labels = true,
                        .keyboard_open = true, .reduced_motion = true},
            .work = {0, 0, D(400), D(110)},
            .source = pitems, .count = 4, .bindings = pbinds, .binding_count = 4
        };
        CHECK(im_menu_flyout_open(&pf, (im_rect){0, 0, D(40), D(24)}, 100));
        if (check_menu_rules(&pf, &ptree, &exec_runs)) return 1;
        if (apply_pair_op(&pf, &c0, a, 0)) return 1;
        CHECK(pf.depth > 0);
        if (check_menu_rules(&pf, &ptree, &exec_runs)) return 1;
        if (apply_pair_op(&pf, &c0, b, 1)) return 1;
        CHECK(pf.depth > 0);
        if (check_menu_rules(&pf, &ptree, &exec_runs)) return 1;
        im_menu_flyout_close(&pf);
        im_popup_manager_destroy(&pmgr);
        im_peer_tree_destroy(&ptree);
        im_command_destroy(&c0); im_command_destroy(&c1);
        im_command_destroy(&c2); im_command_destroy(&cl);
    }

    /* Round 9 Finding 1: Rejected focus handler and peer-sync OOM on End keep viewport & active row consistent. */
    {
        im_menu_item items[6] = {
            {.label = "Zero"}, {.label = "One"}, {.label = "Two"},
            {.label = "Three"}, {.label = "Four"}, {.label = "Five"}
        };
        im_menu_row rows[6] = {0};
        im_menu_options o = {.alloc = alloc, .font = font, .max_width = D(180), .max_height = D(96),
                             .text_scale = 100, .palette = {.theme = IM_LIGHT}, .keyboard_open = true};
        im_peer_tree rtree;
        im_peer_id rroot = IM_PEER_NONE;
        im_peer_desc rwin = {.role = IM_ROLE_WINDOW, .state_flags = IM_PEER_STATE_ENABLED | IM_PEER_STATE_KEYBOARD_FOCUSABLE};
        CHECK(im_peer_tree_init(&rtree, alloc) == IM_PEER_OK);
        CHECK(im_peer_create(&rtree, IM_PEER_NONE, &rwin, &rroot) == IM_PEER_OK);
        CHECK(im_peer_set_focus(&rtree, rroot) == IM_PEER_OK);
        im_menu m;
        im_menu_init(&m);
        CHECK(im_menu_show(&m, &o, items, 6, rows, reject_focus_handler, NULL));
        im_peer_id rm = IM_PEER_NONE;
        CHECK(im_menu_create_peer(&m, &rtree, rroot, &rm) == IM_PEER_OK);
        im_fixed off0 = m.offset;
        size_t foc0 = m.focus;
        reject_focus_calls = 0;
        im_input_event end_key = {.kind = IM_INPUT_KEY_DOWN, .key = 0x23};
        CHECK(!im_menu_input(&m, &end_key, IM_ONE) && reject_focus_calls > 0);
        CHECK(m.offset == off0 && m.focus == foc0);
        if (m.focus != SIZE_MAX) {
            CHECK(im_menu_visible_row(&m, m.focus, NULL));
            im_peer_info rinfo = {0};
            CHECK(im_peer_get_info(&rtree, m.rows[m.focus].peer, &rinfo) == IM_PEER_OK);
            CHECK((rinfo.state_flags & IM_PEER_STATE_OFFSCREEN) == 0);
        }
        im_menu_close(&m);
        im_peer_tree_destroy(&rtree);

        im_menu_item oitems[70];
        im_menu_row orows[70];
        for (int oi = 0; oi < 70; ++oi) oitems[oi] = (im_menu_item){.label = "Item"};
        memset(orows, 0, sizeof(orows));
        failures fault = {0};
        im_allocator fa = {fault_alloc, fault_resize, fault_release, &fault};
        im_menu_options fo = o;
        fo.alloc = fa;
        im_peer_tree otree;
        im_peer_id oroot = IM_PEER_NONE;
        CHECK(im_peer_tree_init(&otree, fa) == IM_PEER_OK);
        CHECK(im_menu_show(&m, &fo, oitems, 70, orows, handle, NULL));
        CHECK(im_menu_create_peer(&m, &otree, IM_PEER_NONE, &oroot) == IM_PEER_OK);
        im_fixed foff0 = m.offset;
        size_t ffoc0 = m.focus;
        /* Scrolling alone needs no memory. What needs it is a label that the program changed, so two long ones are told with the scroll. */
        static char long_names[4][2][400];
        for (int which = 0; which < 4; ++which)
            for (int row = 0; row < 2; ++row) memset(long_names[which][row], 'a' + which * 2 + row, sizeof long_names[which][row] - 1);
        for (size_t offset_fail = 1; offset_fail <= 2; ++offset_fail) {
            fault.fail_at = 0;
            m.offset = foff0;
            m.focus = ffoc0;
            m.keyboard = true;
            m.scrolled = false;
            CHECK(im_menu_sync_peers(&m, 0, 0) == IM_PEER_OK);
            for (int row = 0; row < 2; ++row) oitems[30 + row].label = long_names[offset_fail - 1][row];
            size_t calls_before = fault.call;
            fault.fail_at = calls_before + offset_fail;
            CHECK(!im_menu_input(&m, &end_key, IM_ONE));
            CHECK(fault.call > calls_before);
            fault.fail_at = 0;
            CHECK(m.offset == foff0 && m.focus == ffoc0);
            if (m.focus != SIZE_MAX) {
                CHECK(im_menu_visible_row(&m, m.focus, NULL));
                im_peer_info oinfo = {0};
                CHECK(im_peer_get_info(&otree, m.rows[m.focus].peer, &oinfo) == IM_PEER_OK);
                CHECK((oinfo.state_flags & IM_PEER_STATE_OFFSCREEN) == 0);
                CHECK(oinfo.bounds.right > oinfo.bounds.left && oinfo.bounds.bottom > oinfo.bounds.top);
            }
        }

        /* Round 10 Finding 7: Failed wheel scroll and edge-scroll publication still run logical settle(). */
        for (int smode = 0; smode < 2; ++smode) {
            fault.fail_at = 0;
            m.offset = 0;
            m.focus = 0;
            m.keyboard = true;
            m.scrolled = false;
            CHECK(im_menu_sync_peers(&m, 0, 0) == IM_PEER_OK);
            for (int row = 0; row < 2; ++row) oitems[30 + row].label = long_names[2 + smode][row];
            size_t cb = fault.call;
            fault.fail_at = cb + 1;
            if (smode == 0) {
                im_input_event wh = {.kind = IM_INPUT_POINTER_WHEEL, .dev_x = D(40), .dev_y = D(40), .wheel_dy = -240};
                CHECK(!im_menu_input(&m, &wh, IM_ONE));
            } else {
                m.offset = D(30);
                m.scrolled = true; /* as the wheel or the edge left it */
                m.edge = 1;
                m.due = 0;
                CHECK(!im_menu_tick(&m, m.generation, 100));
            }
            CHECK(fault.call > cb);
            fault.fail_at = 0;
            /* The wheel is taken back with its scroll, so the focused row is still seen. The edge began where that row is out of sight. */
            CHECK(m.focus == (smode ? SIZE_MAX : 0) && m.offset == (smode ? D(30) : 0));
        }
        im_menu_close(&m);
        im_peer_tree_destroy(&otree);
        CHECK(!fault.live);
    }

    /* Round 9 Finding 2: Pending hover submenu timer is cancelled when growth pushes its owner offscreen. */
    {
        im_command c0 = {0};
        bool allow = true;
        int exec_runs = 0;
        im_command_init(&c0, alloc);
        im_command_set_handlers(&c0, count_execute, &exec_runs, permitted, &allow);
        CHECK(im_command_set_label(&c0, "a"));
        im_menu_item leaf = {.kind = IM_MENU_COMMAND, .label = "Leaf"};
        im_menu_item items[3] = {
            {.kind = IM_MENU_COMMAND, .label = "a"},
            {.kind = IM_MENU_SUBMENU, .label = "Sub", .children = &leaf, .count = 1},
            {.kind = IM_MENU_COMMAND, .label = "Tail"}
        };
        im_menu_binding binds[1] = {{.item = &items[0], .command = &c0, .parameter = &exec_runs}};
        im_peer_tree ptree;
        im_peer_id proot = IM_PEER_NONE;
        im_peer_desc powner = {.role = IM_ROLE_WINDOW, .state_flags = IM_PEER_STATE_ENABLED | IM_PEER_STATE_KEYBOARD_FOCUSABLE};
        CHECK(im_peer_tree_init(&ptree, alloc) == IM_PEER_OK);
        CHECK(im_peer_create(&ptree, IM_PEER_NONE, &powner, &proot) == IM_PEER_OK);
        CHECK(im_peer_set_focus(&ptree, proot) == IM_PEER_OK);
        im_popup_manager pmgr;
        im_popup_manager_init(&pmgr, alloc, 1024 * 1024, &ptree, proot);
        im_menu_flyout pf = {
            .manager = &pmgr,
            .options = {.alloc = alloc, .font = font, .max_width = D(180), .max_height = D(110),
                        .text_scale = 100, .palette = {.theme = IM_LIGHT}, .wrap_labels = true,
                        .pointer_open = true, .reduced_motion = true},
            .work = {0, 0, D(400), D(110)},
            .source = items, .count = 3, .bindings = binds, .binding_count = 1
        };
        CHECK(im_menu_flyout_open(&pf, (im_rect){0, 0, D(40), D(24)}, 100));
        im_menu *pm = &pf.levels[0]->menu;
        im_rect r1 = pm->rows[1].bounds;
        im_input_event mv = {.kind = IM_INPUT_POINTER_MOVE, .device = IM_DEVICE_MOUSE,
                             .dev_x = pf.levels[0]->bounds.left + D(40),
                             .dev_y = pf.levels[0]->bounds.top + (r1.top + r1.bottom) / 2,
                             .timestamp_ms = 100};
        CHECK(im_menu_flyout_input(&pf, &mv, IM_ONE));
        CHECK(pm->pending == 1);
        CHECK(im_command_set_label(&c0, "a\nb\nc\nd\ne"));
        CHECK(pm->pending == SIZE_MAX);
        (void)im_menu_flyout_tick(&pf, pf.levels[0]->popup, 1000);
        CHECK(pf.depth == 1 && pm->pending == SIZE_MAX);
        im_menu_flyout_close(&pf);
        im_popup_manager_destroy(&pmgr);
        im_peer_tree_destroy(&ptree);
        im_command_destroy(&c0);
    }
    /* Round 10 Finding 1 (P1): Unmodified Enter/Space accelerators cannot bypass focus guard; Ctrl+Enter still works. */
    {
        im_command ac0 = {0}, ac1 = {0}, ac2 = {0};
        bool aallow = true;
        int aruns0 = 0, aruns1 = 0, aruns2 = 0;
        im_command_init(&ac0, alloc); im_command_init(&ac1, alloc); im_command_init(&ac2, alloc);
        im_command_set_handlers(&ac0, count_execute, &aruns0, permitted, &aallow);
        im_command_set_handlers(&ac1, count_execute, &aruns1, permitted, &aallow);
        im_command_set_handlers(&ac2, count_execute, &aruns2, permitted, &aallow);
        CHECK(im_command_set_label(&ac0, "EnterCmd"));
        CHECK(im_command_set_label(&ac1, "SpaceCmd"));
        CHECK(im_command_set_label(&ac2, "CtrlEnterCmd"));
        im_key_chord kret = {IM_VK_RETURN, 0}, kspc = {IM_VK_SPACE, 0}, kctrlret = {IM_VK_RETURN, IM_INPUT_MOD_CTRL};
        CHECK(im_command_set_keys(&ac0, &kret, 1));
        CHECK(im_command_set_keys(&ac1, &kspc, 1));
        CHECK(im_command_set_keys(&ac2, &kctrlret, 1));
        im_menu_item aitems[6] = {
            {.kind = IM_MENU_COMMAND, .label = "EnterCmd"},
            {.kind = IM_MENU_COMMAND, .label = "SpaceCmd"},
            {.kind = IM_MENU_COMMAND, .label = "CtrlEnterCmd"},
            {.kind = IM_MENU_COMMAND, .label = "Three"},
            {.kind = IM_MENU_COMMAND, .label = "Four"},
            {.kind = IM_MENU_COMMAND, .label = "Five"}
        };
        im_menu_binding abinds[3] = {
            {.item = &aitems[0], .command = &ac0, .parameter = &aruns0},
            {.item = &aitems[1], .command = &ac1, .parameter = &aruns1},
            {.item = &aitems[2], .command = &ac2, .parameter = &aruns2}
        };
        im_peer_tree atree;
        im_peer_id aroot = IM_PEER_NONE;
        im_peer_desc aowner = {.role = IM_ROLE_WINDOW, .state_flags = IM_PEER_STATE_ENABLED | IM_PEER_STATE_KEYBOARD_FOCUSABLE};
        CHECK(im_peer_tree_init(&atree, alloc) == IM_PEER_OK);
        CHECK(im_peer_create(&atree, IM_PEER_NONE, &aowner, &aroot) == IM_PEER_OK);
        CHECK(im_peer_set_focus(&atree, aroot) == IM_PEER_OK);
        im_popup_manager amgr;
        im_popup_manager_init(&amgr, alloc, 1024 * 1024, &atree, aroot);
        im_menu_flyout af = {
            .manager = &amgr,
            .options = {.alloc = alloc, .font = font, .max_width = D(200), .max_height = D(96),
                        .text_scale = 100, .palette = {.theme = IM_LIGHT},
                        .keyboard_open = true, .reduced_motion = true},
            .work = {0, 0, D(200), D(96)},
            .source = aitems, .count = 6, .bindings = abinds, .binding_count = 3
        };
        CHECK(im_menu_flyout_open(&af, (im_rect){0, 0, D(40), D(24)}, 100));
        im_input_event wh = {.kind = IM_INPUT_POINTER_WHEEL, .dev_x = D(40), .dev_y = D(40), .wheel_dy = -120};
        CHECK(im_menu_flyout_input(&af, &wh, IM_ONE));
        CHECK(af.levels[0]->menu.focus == SIZE_MAX && atree.focused_peer == af.levels[0]->menu.peer);
        im_input_event kd_ret = {.kind = IM_INPUT_KEY_DOWN, .key = IM_VK_RETURN};
        im_input_event kd_spc = {.kind = IM_INPUT_KEY_DOWN, .key = IM_VK_SPACE};
        (void)im_menu_flyout_input(&af, &kd_ret, IM_ONE);
        (void)im_menu_flyout_input(&af, &kd_spc, IM_ONE);
        CHECK(aruns0 == 0 && aruns1 == 0 && af.depth == 1);
        im_input_event kd_cret = {.kind = IM_INPUT_KEY_DOWN, .key = IM_VK_RETURN, .mods = IM_INPUT_MOD_CTRL};
        CHECK(im_menu_flyout_input(&af, &kd_cret, IM_ONE) && aruns2 == 1);
        im_menu_flyout_close(&af);
        im_popup_manager_destroy(&amgr);
        im_peer_tree_destroy(&atree);
        im_command_destroy(&ac0); im_command_destroy(&ac1); im_command_destroy(&ac2);
    }

    /* Round 10 Finding 4: Disabling a hovered sibling while a submenu is open clears parent hover. */
    {
        im_command hc0 = {0};
        bool hallow = true;
        int hruns = 0;
        im_command_init(&hc0, alloc);
        im_command_set_handlers(&hc0, count_execute, &hruns, permitted, &hallow);
        CHECK(im_command_set_label(&hc0, "HoverCmd"));
        im_menu_item leaf = {.kind = IM_MENU_COMMAND, .label = "Leaf"};
        im_menu_item hitems[2] = {
            {.kind = IM_MENU_COMMAND, .label = "HoverCmd"},
            {.kind = IM_MENU_SUBMENU, .label = "Sub", .children = &leaf, .count = 1}
        };
        im_menu_binding hbinds[1] = {{.item = &hitems[0], .command = &hc0, .parameter = &hruns}};
        im_peer_tree htree;
        im_peer_id hroot = IM_PEER_NONE;
        im_peer_desc howner = {.role = IM_ROLE_WINDOW, .state_flags = IM_PEER_STATE_ENABLED | IM_PEER_STATE_KEYBOARD_FOCUSABLE};
        CHECK(im_peer_tree_init(&htree, alloc) == IM_PEER_OK);
        CHECK(im_peer_create(&htree, IM_PEER_NONE, &howner, &hroot) == IM_PEER_OK);
        CHECK(im_peer_set_focus(&htree, hroot) == IM_PEER_OK);
        im_popup_manager hmgr;
        im_popup_manager_init(&hmgr, alloc, 1024 * 1024, &htree, hroot);
        im_menu_flyout hf = {
            .manager = &hmgr,
            .options = {.alloc = alloc, .font = font, .max_width = D(200), .max_height = D(200),
                        .text_scale = 100, .palette = {.theme = IM_LIGHT},
                        .keyboard_open = true, .reduced_motion = true},
            .work = {0, 0, D(400), D(200)},
            .source = hitems, .count = 2, .bindings = hbinds, .binding_count = 1
        };
        CHECK(im_menu_flyout_open(&hf, (im_rect){0, 0, D(40), D(24)}, 100));
        im_rect r0 = hf.levels[0]->menu.rows[0].bounds;
        im_input_event mv = {.kind = IM_INPUT_POINTER_MOVE, .device = IM_DEVICE_MOUSE,
                             .dev_x = hf.levels[0]->bounds.left + D(40),
                             .dev_y = hf.levels[0]->bounds.top + (r0.top + r0.bottom) / 2};
        CHECK(im_menu_flyout_input(&hf, &mv, IM_ONE) && hf.levels[0]->menu.hover == 0);
        im_input_event down = {.kind = IM_INPUT_KEY_DOWN, .key = IM_VK_DOWN};
        im_input_event right = {.kind = IM_INPUT_KEY_DOWN, .key = IM_VK_RIGHT};
        CHECK(im_menu_flyout_input(&hf, &down, IM_ONE));
        CHECK(im_menu_flyout_input(&hf, &right, IM_ONE) && hf.depth == 2);
        hallow = false;
        im_command_notify_can_execute_changed(&hc0);
        CHECK(hf.depth == 2 && hf.levels[0]->menu.hover == SIZE_MAX);
        im_menu_flyout_close(&hf);
        im_popup_manager_destroy(&hmgr);
        im_peer_tree_destroy(&htree);
        im_command_destroy(&hc0);
    }

    /* Round 11 #1: Scrolling away from focus still allows clicking/tapping a visible submenu row to open it. */
    for (int is_touch = 0; is_touch <= 1; ++is_touch) {
        im_menu_item leaf = {.kind = IM_MENU_COMMAND, .label = "Leaf"};
        im_menu_item citems[6] = {
            {.kind = IM_MENU_COMMAND, .label = "Zero"},
            {.kind = IM_MENU_COMMAND, .label = "One"},
            {.kind = IM_MENU_COMMAND, .label = "Two"},
            {.kind = IM_MENU_SUBMENU, .label = "Sub", .children = &leaf, .count = 1},
            {.kind = IM_MENU_COMMAND, .label = "Four"},
            {.kind = IM_MENU_COMMAND, .label = "Five"}
        };
        im_peer_tree ctree;
        im_peer_id croot = IM_PEER_NONE;
        im_peer_desc cowner = {.role = IM_ROLE_WINDOW, .state_flags = IM_PEER_STATE_ENABLED | IM_PEER_STATE_KEYBOARD_FOCUSABLE};
        CHECK(im_peer_tree_init(&ctree, alloc) == IM_PEER_OK);
        CHECK(im_peer_create(&ctree, IM_PEER_NONE, &cowner, &croot) == IM_PEER_OK);
        CHECK(im_peer_set_focus(&ctree, croot) == IM_PEER_OK);
        im_popup_manager cmgr;
        im_popup_manager_init(&cmgr, alloc, 1024 * 1024, &ctree, croot);
        im_menu_flyout cf = {
            .manager = &cmgr,
            .options = {.alloc = alloc, .font = font, .max_width = D(200), .max_height = D(96),
                        .text_scale = 100, .touch = is_touch != 0, .palette = {.theme = IM_LIGHT},
                        .keyboard_open = true, .reduced_motion = true},
            .work = {0, 0, D(400), D(96)},
            .source = citems, .count = 6
        };
        CHECK(im_menu_flyout_open(&cf, (im_rect){0, 0, D(40), D(24)}, 100));
        im_menu *cm = &cf.levels[0]->menu;
        im_input_event wh = {.kind = IM_INPUT_POINTER_WHEEL, .dev_x = D(40), .dev_y = D(40), .wheel_dy = -240};
        CHECK(im_menu_flyout_input(&cf, &wh, IM_ONE));
        CHECK(cm->focus == SIZE_MAX);
        im_rect vis = {0};
        CHECK(im_menu_visible_row(cm, 3, &vis));
        im_fixed px = cf.levels[0]->bounds.left + (vis.left + vis.right) / 2;
        im_fixed py = cf.levels[0]->bounds.top + (vis.top + vis.bottom) / 2;
        im_pointer_device dev = is_touch ? IM_DEVICE_TOUCH : IM_DEVICE_MOUSE;
        im_input_event down = {.kind = IM_INPUT_POINTER_DOWN, .device = dev, .pointer_id = 1, .dev_x = px, .dev_y = py};
        im_input_event up = {.kind = IM_INPUT_POINTER_UP, .device = dev, .pointer_id = 1, .dev_x = px, .dev_y = py};
        CHECK(im_menu_flyout_input(&cf, &down, IM_ONE));
        CHECK(cm->pressed == 3);
        CHECK(im_menu_flyout_input(&cf, &up, IM_ONE));
        CHECK(cf.depth == 2);
        im_menu_flyout_close(&cf);
        im_popup_manager_destroy(&cmgr);
        im_peer_tree_destroy(&ctree);
    }

    /* Round 11 #2 & #7: Direct automation expansion reconciles hover/detached submenus; idle parent tick skips sync. */
    {
        int eruns = 0;
        failures efault = {0};
        im_allocator efa = {fault_alloc, fault_resize, fault_release, &efault};
        im_menu_item leaf = {.kind = IM_MENU_COMMAND, .label = "Leaf"};
        im_menu_item eitems[5] = {
            {.kind = IM_MENU_COMMAND, .label = "a\nb\nc\nd\ne"},
            {.kind = IM_MENU_SUBMENU, .label = "Sub", .children = &leaf, .count = 1},
            {.kind = IM_MENU_COMMAND, .label = "Mid"},
            {.kind = IM_MENU_SUBMENU, .label = "FailSub", .children = &leaf, .count = 1},
            {.kind = IM_MENU_SUBMENU, .label = "Far", .children = &leaf, .count = 1}
        };
        im_peer_tree etree;
        im_peer_id eroot = IM_PEER_NONE;
        im_peer_desc eowner = {.role = IM_ROLE_WINDOW, .state_flags = IM_PEER_STATE_ENABLED | IM_PEER_STATE_KEYBOARD_FOCUSABLE};
        CHECK(im_peer_tree_init(&etree, alloc) == IM_PEER_OK);
        CHECK(im_peer_create(&etree, IM_PEER_NONE, &eowner, &eroot) == IM_PEER_OK);
        CHECK(im_peer_set_focus(&etree, eroot) == IM_PEER_OK);
        im_popup_manager emgr;
        im_popup_manager_init(&emgr, alloc, 1024 * 1024, &etree, eroot);
        im_menu_flyout ef = {
            .manager = &emgr,
            .options = {.alloc = efa, .font = font, .max_width = D(200), .max_height = D(96),
                        .text_scale = 100, .wrap_labels = true, .palette = {.theme = IM_LIGHT},
                        .keyboard_open = true, .reduced_motion = true},
            .work = {0, 0, D(450), D(96)},
            .source = eitems, .count = 5
        };
        CHECK(im_menu_flyout_open(&ef, (im_rect){0, 0, D(40), D(24)}, 100));
        im_menu *em = &ef.levels[0]->menu;
        im_rect r0 = em->rows[0].bounds;
        im_input_event mv = {.kind = IM_INPUT_POINTER_MOVE, .device = IM_DEVICE_MOUSE,
                             .dev_x = ef.levels[0]->bounds.left + D(40),
                             .dev_y = ef.levels[0]->bounds.top + (r0.top + r0.bottom) / 2};
        CHECK(im_menu_flyout_input(&ef, &mv, IM_ONE) && em->hover == 0);
        CHECK(!im_menu_visible_row(em, 4, NULL));
        CHECK(im_peer_expand(&etree, em->rows[4].peer) == IM_PEER_OK && ef.depth == 2);
        CHECK(em->hover == SIZE_MAX);
        if (check_menu_rules(&ef, &etree, &eruns)) return 1;

        /* R11 #7: Idle parent tick returns false and does not republish child peers. */
        im_peer_id cpeer = ef.levels[1]->menu.rows[0].peer;
        CHECK(im_peer_set_accelerator_key(&etree, cpeer, "SENTINEL", 8) == IM_PEER_OK);
        CHECK(!im_menu_flyout_tick(&ef, ef.levels[0]->popup, 1000));
        im_peer_info cinfo = {0};
        CHECK(im_peer_get_info(&etree, cpeer, &cinfo) == IM_PEER_OK);
        CHECK(cinfo.accelerator_key && !strcmp(cinfo.accelerator_key, "SENTINEL"));

        /* R11 #2 failed replacement: detached open child closes when offscreen submenu replacement fails OOM. */
        im_menu_flyout_close(&ef);
        CHECK(im_menu_flyout_open(&ef, (im_rect){0, 0, D(40), D(24)}, 200));
        em = &ef.levels[0]->menu;
        CHECK(im_peer_expand(&etree, em->rows[1].peer) == IM_PEER_OK && ef.depth == 2);
        em->hover = 0;
        em->offset = em->layout.extent - em->layout.height;
        CHECK(!im_menu_visible_row(em, 1, NULL));
        size_t ecb = efault.call;
        efault.fail_at = ecb + 1;
        CHECK(im_peer_expand(&etree, em->rows[3].peer) == IM_PEER_ERR_DISABLED);
        CHECK(efault.call > ecb);
        efault.fail_at = 0;
        CHECK(ef.depth == 1 && em->expanded == SIZE_MAX && em->hover == SIZE_MAX);
        if (check_menu_rules(&ef, &etree, &eruns)) return 1;
        im_menu_flyout_close(&ef);
        im_popup_manager_destroy(&emgr);
        im_peer_tree_destroy(&etree);
        CHECK(!efault.live);
    }

    /* Round 11 #5: Negative fractional work-area right boundary flips child left with zero horizontal overlap. */
    {
        im_menu_item leaf = {.kind = IM_MENU_COMMAND, .label = "Long submenu label saturating 161 DIP width"};
        im_menu_item nitems[2] = {
            {.kind = IM_MENU_COMMAND, .label = "Long parent label saturating 161 DIP width"},
            {.kind = IM_MENU_SUBMENU, .label = "Sub", .children = &leaf, .count = 1}
        };
        im_peer_tree ntree;
        im_peer_id nroot = IM_PEER_NONE;
        im_peer_desc nowner = {.role = IM_ROLE_WINDOW, .state_flags = IM_PEER_STATE_ENABLED | IM_PEER_STATE_KEYBOARD_FOCUSABLE};
        CHECK(im_peer_tree_init(&ntree, alloc) == IM_PEER_OK);
        CHECK(im_peer_create(&ntree, IM_PEER_NONE, &nowner, &nroot) == IM_PEER_OK);
        CHECK(im_peer_set_focus(&ntree, nroot) == IM_PEER_OK);
        im_popup_manager nmgr;
        im_popup_manager_init(&nmgr, alloc, 1024 * 1024, &ntree, nroot);
        im_menu_flyout nf = {
            .manager = &nmgr,
            .options = {.alloc = alloc, .font = font, .max_width = D(161), .max_height = D(200),
                        .text_scale = 100, .wrap_labels = true, .palette = {.theme = IM_LIGHT},
                        .keyboard_open = true, .reduced_motion = true},
            .work = {-D(1000), 0, -IM_ONE / 2, D(200)},
            .source = nitems, .count = 2
        };
        CHECK(im_menu_flyout_open(&nf, (im_rect){-D(322), 0, -D(300), D(24)}, 100));
        im_rect pb = nf.levels[0]->bounds;
        CHECK(pb.left == -D(322) && pb.right == -D(161));
        CHECK(im_menu_activate(&nf.levels[0]->menu, 1, true) && nf.depth == 2);
        im_rect cb = nf.levels[1]->bounds;
        CHECK((cb.right - cb.left) == D(161));
        CHECK(cb.right <= pb.left && cb.left >= nf.work.left);
        im_menu_flyout_close(&nf);
        im_popup_manager_destroy(&nmgr);
        im_peer_tree_destroy(&ntree);
    }

    /* Round 12 #1: Disabling focused command clears hover/pending on submenu scrolled out by replacement focus. */
    {
        im_command dc = {0};
        bool dallow = true;
        int druns = 0;
        im_command_init(&dc, alloc);
        im_command_set_handlers(&dc, count_execute, &druns, permitted, &dallow);
        CHECK(im_command_set_label(&dc, "Focused"));
        im_menu_item leaf = {.kind = IM_MENU_COMMAND, .label = "Leaf"};
        im_menu_item ditems[6] = {
            {.kind = IM_MENU_SUBMENU, .label = "Sub", .children = &leaf, .count = 1},
            {.kind = IM_MENU_COMMAND, .label = "Focused"},
            {.kind = IM_MENU_COMMAND, .label = "Dis1", .disabled = true},
            {.kind = IM_MENU_COMMAND, .label = "Dis2", .disabled = true},
            {.kind = IM_MENU_COMMAND, .label = "Dis3", .disabled = true},
            {.kind = IM_MENU_COMMAND, .label = "Next"}
        };
        im_menu_binding dbinds[1] = {{.item = &ditems[1], .command = &dc, .parameter = &druns}};
        im_peer_tree dtree;
        im_peer_id droot = IM_PEER_NONE;
        im_peer_desc downer = {.role = IM_ROLE_WINDOW, .state_flags = IM_PEER_STATE_ENABLED | IM_PEER_STATE_KEYBOARD_FOCUSABLE};
        CHECK(im_peer_tree_init(&dtree, alloc) == IM_PEER_OK);
        CHECK(im_peer_create(&dtree, IM_PEER_NONE, &downer, &droot) == IM_PEER_OK);
        CHECK(im_peer_set_focus(&dtree, droot) == IM_PEER_OK);
        im_popup_manager dmgr;
        im_popup_manager_init(&dmgr, alloc, 1024 * 1024, &dtree, droot);
        im_menu_flyout df = {
            .manager = &dmgr,
            .options = {.alloc = alloc, .font = font, .max_width = D(200), .max_height = D(96),
                        .text_scale = 100, .palette = {.theme = IM_LIGHT},
                        .keyboard_open = true, .reduced_motion = true},
            .work = {0, 0, D(400), D(96)},
            .source = ditems, .count = 6, .bindings = dbinds, .binding_count = 1
        };
        CHECK(im_menu_flyout_open(&df, (im_rect){0, 0, D(40), D(24)}, 100));
        im_menu *dm = &df.levels[0]->menu;
        im_input_event down = {.kind = IM_INPUT_KEY_DOWN, .key = IM_VK_DOWN};
        CHECK(im_menu_flyout_input(&df, &down, IM_ONE) && dm->focus == 1);
        im_rect r0 = dm->rows[0].bounds;
        im_input_event mv = {.kind = IM_INPUT_POINTER_MOVE, .device = IM_DEVICE_MOUSE,
                             .dev_x = df.levels[0]->bounds.left + D(40),
                             .dev_y = df.levels[0]->bounds.top + (r0.top + r0.bottom) / 2,
                             .timestamp_ms = 100};
        CHECK(im_menu_flyout_input(&df, &mv, IM_ONE) && dm->pending == 0 && dm->hover == 0);
        dallow = false;
        im_command_notify_can_execute_changed(&dc);
        CHECK(dm->focus == 5 && !im_menu_visible_row(dm, 0, NULL));
        CHECK(dm->pending == SIZE_MAX && dm->hover == SIZE_MAX);
        (void)im_menu_flyout_tick(&df, df.levels[0]->popup, 1000);
        CHECK(df.depth == 1);
        im_menu_flyout_close(&df);
        im_popup_manager_destroy(&dmgr);
        im_peer_tree_destroy(&dtree);
        im_command_destroy(&dc);
    }

    /* Round 12 #2: Child CanExecute mutating parent wrapped label during im_peer_expand aborts stale expansion. */
    {
        im_command pc = {0}, cc = {0};
        bool pallow = true;
        int gruns = 0;
        grow_parent_ctx gctx = {.parent_cmd = &pc, .fired = false};
        im_command_init(&pc, alloc);
        im_command_init(&cc, alloc);
        im_command_set_handlers(&pc, count_execute, &gruns, permitted, &pallow);
        im_command_set_handlers(&cc, count_execute, &gruns, can_exec_grow_parent, &gctx);
        CHECK(im_command_set_label(&pc, "a"));
        CHECK(im_command_set_label(&cc, "Leaf"));
        im_menu_item leaf = {.kind = IM_MENU_COMMAND, .label = "Leaf"};
        im_menu_item gitems[3] = {
            {.kind = IM_MENU_COMMAND, .label = "a"},
            {.kind = IM_MENU_SUBMENU, .label = "Sub", .children = &leaf, .count = 1},
            {.kind = IM_MENU_COMMAND, .label = "Tail"}
        };
        im_menu_binding gbinds[2] = {
            {.item = &gitems[0], .command = &pc, .parameter = &gruns},
            {.item = &leaf, .command = &cc, .parameter = &gruns}
        };
        im_peer_tree gtree;
        im_peer_id groot = IM_PEER_NONE;
        im_peer_desc gowner = {.role = IM_ROLE_WINDOW, .state_flags = IM_PEER_STATE_ENABLED | IM_PEER_STATE_KEYBOARD_FOCUSABLE};
        CHECK(im_peer_tree_init(&gtree, alloc) == IM_PEER_OK);
        CHECK(im_peer_create(&gtree, IM_PEER_NONE, &gowner, &groot) == IM_PEER_OK);
        CHECK(im_peer_set_focus(&gtree, groot) == IM_PEER_OK);
        im_popup_manager gmgr;
        im_popup_manager_init(&gmgr, alloc, 1024 * 1024, &gtree, groot);
        im_menu_flyout gf = {
            .manager = &gmgr,
            .options = {.alloc = alloc, .font = font, .max_width = D(180), .max_height = D(96),
                        .text_scale = 100, .wrap_labels = true, .palette = {.theme = IM_LIGHT},
                        .keyboard_open = true, .reduced_motion = true},
            .work = {0, 0, D(400), D(96)},
            .source = gitems, .count = 3, .bindings = gbinds, .binding_count = 2
        };
        CHECK(im_menu_flyout_open(&gf, (im_rect){0, 0, D(40), D(24)}, 100));
        im_menu *gm = &gf.levels[0]->menu;
        CHECK(im_menu_visible_row(gm, 1, NULL));
        CHECK(im_peer_expand(&gtree, gm->rows[1].peer) == IM_PEER_ERR_DISABLED);
        CHECK(gctx.fired && gf.depth == 1 && gm->expanded == SIZE_MAX);
        if (check_menu_rules(&gf, &gtree, &gruns)) return 1;
        im_menu_flyout_close(&gf);
        im_popup_manager_destroy(&gmgr);
        im_peer_tree_destroy(&gtree);
        im_command_destroy(&pc);
        im_command_destroy(&cc);
    }

    /* Round 12 #3: Active access-key mode cannot bypass no-focus guard with unmodified Space. */
    {
        im_command sc = {0};
        bool sallow = true;
        int sruns = 0;
        im_command_init(&sc, alloc);
        im_command_set_handlers(&sc, count_execute, &sruns, permitted, &sallow);
        CHECK(im_command_set_label(&sc, "SpaceAK"));
        CHECK(im_command_set_access_key(&sc, " "));
        im_menu_item sitems[6] = {
            {.kind = IM_MENU_COMMAND, .label = "SpaceAK"},
            {.kind = IM_MENU_COMMAND, .label = "One"},
            {.kind = IM_MENU_COMMAND, .label = "Two"},
            {.kind = IM_MENU_COMMAND, .label = "Three"},
            {.kind = IM_MENU_COMMAND, .label = "Four"},
            {.kind = IM_MENU_COMMAND, .label = "Five"}
        };
        im_menu_binding sbinds[1] = {{.item = &sitems[0], .command = &sc, .parameter = &sruns}};
        im_peer_tree stree;
        im_peer_id sroot = IM_PEER_NONE;
        im_peer_desc sowner = {.role = IM_ROLE_WINDOW, .state_flags = IM_PEER_STATE_ENABLED | IM_PEER_STATE_KEYBOARD_FOCUSABLE};
        CHECK(im_peer_tree_init(&stree, alloc) == IM_PEER_OK);
        CHECK(im_peer_create(&stree, IM_PEER_NONE, &sowner, &sroot) == IM_PEER_OK);
        CHECK(im_peer_set_focus(&stree, sroot) == IM_PEER_OK);
        im_popup_manager smgr;
        im_popup_manager_init(&smgr, alloc, 1024 * 1024, &stree, sroot);
        im_menu_flyout sf = {
            .manager = &smgr,
            .options = {.alloc = alloc, .font = font, .max_width = D(200), .max_height = D(96),
                        .text_scale = 100, .palette = {.theme = IM_LIGHT},
                        .keyboard_open = true, .reduced_motion = true},
            .work = {0, 0, D(200), D(96)},
            .source = sitems, .count = 6, .bindings = sbinds, .binding_count = 1
        };
        CHECK(im_menu_flyout_open(&sf, (im_rect){0, 0, D(40), D(24)}, 100));
        im_input_event wh = {.kind = IM_INPUT_POINTER_WHEEL, .dev_x = D(40), .dev_y = D(40), .wheel_dy = -120};
        CHECK(im_menu_flyout_input(&sf, &wh, IM_ONE));
        CHECK(sf.levels[0]->menu.focus == SIZE_MAX);
        im_input_event alt_down = {.kind = IM_INPUT_KEY_DOWN, .key = IM_VK_MENU};
        im_input_event alt_up = {.kind = IM_INPUT_KEY_UP, .key = IM_VK_MENU};
        im_input_event sp_down = {.kind = IM_INPUT_KEY_DOWN, .key = IM_VK_SPACE};
        im_input_event sp_text = {.kind = IM_INPUT_TEXT, .codepoint = ' '};
        CHECK(im_menu_flyout_input(&sf, &alt_down, IM_ONE));
        CHECK(im_menu_flyout_input(&sf, &alt_up, IM_ONE));
        CHECK(!im_menu_flyout_input(&sf, &sp_down, IM_ONE));
        CHECK(!im_menu_flyout_input(&sf, &sp_text, IM_ONE));
        CHECK(sruns == 0 && sf.levels[0]->menu.focus == SIZE_MAX);
        im_menu_flyout_close(&sf);
        im_popup_manager_destroy(&smgr);
        im_peer_tree_destroy(&stree);
        im_command_destroy(&sc);
    }

    /* Round 13: Synchronous focus listener widening/growing parent during im_peer_expand revalidates placement. */
    for (int mode = 0; mode < 2; ++mode) {
        im_command wc = {0};
        bool wallow = true;
        int wruns = 0;
        focus_mutate_ctx wctx = {
            .parent_cmd = &wc,
            .label = mode == 0 ? "Much wider parent label widening parent menu" : "a\nb\nc\nd\ne",
            .fired = false
        };
        im_command_init(&wc, alloc);
        im_command_set_handlers(&wc, count_execute, &wruns, permitted, &wallow);
        CHECK(im_command_set_label(&wc, "a"));
        im_menu_item leaf = {.kind = IM_MENU_COMMAND, .label = "Leaf"};
        im_menu_item witems[3] = {
            {.kind = IM_MENU_COMMAND, .label = "a"},
            {.kind = IM_MENU_SUBMENU, .label = "Sub", .children = &leaf, .count = 1},
            {.kind = IM_MENU_COMMAND, .label = "Tail"}
        };
        im_menu_binding wbinds[1] = {{.item = &witems[0], .command = &wc, .parameter = &wruns}};
        im_peer_tree wtree;
        im_peer_id wroot = IM_PEER_NONE;
        im_peer_desc wowner = {.role = IM_ROLE_WINDOW, .state_flags = IM_PEER_STATE_ENABLED | IM_PEER_STATE_KEYBOARD_FOCUSABLE};
        CHECK(im_peer_tree_init(&wtree, alloc) == IM_PEER_OK);
        CHECK(im_peer_create(&wtree, IM_PEER_NONE, &wowner, &wroot) == IM_PEER_OK);
        CHECK(im_peer_set_focus(&wtree, wroot) == IM_PEER_OK);
        im_popup_manager wmgr;
        im_popup_manager_init(&wmgr, alloc, 1024 * 1024, &wtree, wroot);
        im_menu_flyout wf = {
            .manager = &wmgr,
            .options = {.alloc = alloc, .font = font,
                        .max_width = mode == 0 ? D(220) : D(180),
                        .max_height = mode == 0 ? D(200) : D(96),
                        .text_scale = 100, .wrap_labels = true, .palette = {.theme = IM_LIGHT},
                        .keyboard_open = true, .reduced_motion = true},
            .work = {0, 0, mode == 0 ? D(600) : D(400), mode == 0 ? D(200) : D(96)},
            .source = witems, .count = 3, .bindings = wbinds, .binding_count = 1
        };
        CHECK(im_menu_flyout_open(&wf, (im_rect){0, 0, D(40), D(24)}, 100));
        im_menu *wm = &wf.levels[0]->menu;
        im_fixed orig_right = wf.levels[0]->bounds.right;
        uint64_t lid = 0;
        CHECK(im_peer_add_listener(&wtree, focus_mutate_parent, &wctx, &lid) == IM_PEER_OK);
        if (mode == 0) {
            CHECK(im_peer_expand(&wtree, wm->rows[1].peer) == IM_PEER_OK);
            CHECK(wctx.fired && wf.depth == 2);
            im_rect pb = wf.levels[0]->bounds, cb = wf.levels[1]->bounds;
            CHECK(pb.right > orig_right && cb.left >= pb.right);
        } else {
            CHECK(im_peer_expand(&wtree, wm->rows[1].peer) == IM_PEER_ERR_DISABLED);
            CHECK(wctx.fired && wf.depth == 1 && wm->expanded == SIZE_MAX);
        }
        (void)im_peer_remove_listener(&wtree, lid);
        if (check_menu_rules(&wf, &wtree, &wruns)) return 1;
        im_menu_flyout_close(&wf);
        im_popup_manager_destroy(&wmgr);
        im_peer_tree_destroy(&wtree);
        im_command_destroy(&wc);
    }
    return 0;
}

static int test_wrap_labels(const im_font *font, im_allocator alloc) {
    im_menu_item items[4] = {
        {.kind = IM_MENU_RADIO, .label = "Rotate right", .hint = "ROR \xc2\xb7 F4", .checked = true},
        {.kind = IM_MENU_RADIO, .label = "Rotate right through carry", .hint = "RCR \xc2\xb7 F4"},
        {.kind = IM_MENU_SEPARATOR},
        {.kind = IM_MENU_COMMAND, .label = "Rotate right 1 bit through carry", .hint = "Ctrl+Shift+R"}
    };
    im_menu_options base = {.alloc = alloc, .font = font, .max_width = D(382), .max_height = D(800),
                            .text_scale = 225, .palette = {.theme = IM_LIGHT}};
    im_menu_layout nl = {0}, wl = {0}, rl = {0};
    im_menu_row nr[4] = {0}, wr[4] = {0}, rr[4] = {0};
    CHECK(im_menu_measure(&base, items, 4, &nl, nr));
    im_fixed single_line_h = nr[0].label.bottom - nr[0].label.top;
    CHECK(nr[3].label.bottom - nr[3].label.top == single_line_h);

    im_menu_options wo = base;
    wo.wrap_labels = true;
    CHECK(im_menu_measure(&wo, items, 4, &wl, wr));
    CHECK(wl.width == D(382));
    CHECK(wr[3].label.bottom - wr[3].label.top > single_line_h);
    CHECK(wr[3].bounds.bottom - wr[3].bounds.top > nr[3].bounds.bottom - nr[3].bounds.top);
    CHECK(wl.extent > nl.extent);
    CHECK(wr[3].label.right <= wr[3].hint.left - D(24));
    CHECK(wr[3].hint.right <= wl.width);

    /* Draw and verify ink appears in both the upper and lower halves of the wrapped label. */
    im_menu m;
    im_menu_init(&m);
    CHECK(im_menu_show(&m, &wo, items, 4, wr, handle, NULL));
    int cw = (wl.width + IM_ONE - 1) / IM_ONE + 8;
    int ch = (wl.height + IM_ONE - 1) / IM_ONE + 8;
    uint32_t *pixels = calloc((size_t)cw * (size_t)ch, sizeof(uint32_t));
    CHECK(pixels);
    for (size_t k = 0; k < (size_t)cw * (size_t)ch; ++k) pixels[k] = 0xffffffffu;
    im_surface s = {.pixels = pixels, .width = cw, .height = ch, .stride = cw, .scale = IM_ONE, .palette = wo.palette};
    CHECK(im_menu_draw(&m, &s, 0, 0, 0));
    int lx0 = wr[3].label.left / IM_ONE, lx1 = wr[3].label.right / IM_ONE;
    int ly0 = wr[3].label.top / IM_ONE, ly1 = wr[3].label.bottom / IM_ONE;
    int mid = (ly0 + ly1) / 2;
    size_t top_ink = 0, bot_ink = 0;
    for (int y = ly0; y < mid; ++y)
        for (int x = lx0; x < lx1; ++x)
            if (pixels[y * cw + x] != 0xffffffffu) ++top_ink;
    for (int y = mid; y < ly1; ++y)
        for (int x = lx0; x < lx1; ++x)
            if (pixels[y * cw + x] != 0xffffffffu) ++bot_ink;
    CHECK(top_ink > 20 && bot_ink > 20);
    im_menu_close(&m);
    free(pixels);

    /* RTL parity: same wrapped row height and mirrored non-overlapping hint. */
    wo.rtl = true;
    CHECK(im_menu_measure(&wo, items, 4, &rl, rr));
    CHECK(rr[3].label.bottom - rr[3].label.top == wr[3].label.bottom - wr[3].label.top);
    CHECK(rr[3].hint.right <= rr[3].label.left - D(24));

    /* Finding 1: DPI rounding on fitting single-line label ("iii" at 120% text_scale x 125% DPI) never wraps. */
    {
        im_menu_item fit_item = {.label = "iii"};
        im_menu_options fo = {.alloc = alloc, .font = font, .max_width = D(382), .max_height = D(400),
                              .text_scale = 120, .palette = {.theme = IM_LIGHT}, .wrap_labels = false};
        im_menu_options fwo = fo;
        fwo.wrap_labels = true;
        im_menu_layout fl0 = {0}, fl1 = {0};
        im_menu_row fr0 = {0}, fr1 = {0};
        CHECK(im_menu_measure(&fo, &fit_item, 1, &fl0, &fr0));
        CHECK(im_menu_measure(&fwo, &fit_item, 1, &fl1, &fr1));
        CHECK(fr0.label.bottom - fr0.label.top == fr1.label.bottom - fr1.label.top);
        CHECK(fl0.width == fl1.width && fl0.height == fl1.height);
        im_fixed sc = IM_ONE * 5 / 4;
        int sw = (int)(((int64_t)fl0.width * sc) / ((int64_t)IM_ONE * IM_ONE)) + 8;
        int sh = (int)(((int64_t)fl0.height * sc) / ((int64_t)IM_ONE * IM_ONE)) + 8;
        uint32_t *p0 = calloc((size_t)sw * (size_t)sh, sizeof(uint32_t));
        uint32_t *p1 = calloc((size_t)sw * (size_t)sh, sizeof(uint32_t));
        CHECK(p0 && p1);
        for (size_t k = 0; k < (size_t)sw * (size_t)sh; ++k) p0[k] = p1[k] = 0xffffffffu;
        im_surface s0 = {.pixels = p0, .width = sw, .height = sh, .stride = sw, .scale = sc, .palette = fo.palette};
        im_surface s1 = {.pixels = p1, .width = sw, .height = sh, .stride = sw, .scale = sc, .palette = fwo.palette};
        im_menu m0, m1;
        im_menu_init(&m0);
        im_menu_init(&m1);
        CHECK(im_menu_show(&m0, &fo, &fit_item, 1, &fr0, handle, NULL));
        CHECK(im_menu_show(&m1, &fwo, &fit_item, 1, &fr1, handle, NULL));
        CHECK(im_menu_draw(&m0, &s0, 0, 0, 0) && im_menu_draw(&m1, &s1, 0, 0, 0));
        CHECK(!memcmp(p0, p1, (size_t)sw * (size_t)sh * sizeof(uint32_t)));
        im_menu_close(&m0);
        im_menu_close(&m1);
        free(p0);
        free(p1);
    }

    /* Finding 2: Narrow touch menu (208 DIP < 240 DIP touch min) wraps inside visible viewport (LTR and RTL). */
    for (int rtl = 0; rtl <= 1; ++rtl) {
        im_menu_options to = {.alloc = alloc, .font = font, .max_width = D(208), .max_height = D(800),
                              .text_scale = 125, .touch = true, .rtl = rtl != 0,
                              .palette = {.theme = IM_LIGHT}, .wrap_labels = true};
        im_menu_layout tl = {0};
        im_menu_row tr[4] = {0};
        CHECK(im_menu_measure(&to, items, 4, &tl, tr));
        CHECK(tl.width == D(208));
        for (int i = 0; i < 4; ++i) {
            if (items[i].kind == IM_MENU_SEPARATOR) continue;
            CHECK(tr[i].label.left >= tl.viewport.left && tr[i].label.right <= tl.viewport.right);
            CHECK(tr[i].hint.left >= tl.viewport.left && tr[i].hint.right <= tl.viewport.right);
        }
        CHECK(tr[3].label.bottom - tr[3].label.top > D(24));
    }

    /* Finding 3: Live im_command_set_label refresh clamps scroll offset and keeps focused item visible. */
    {
        im_command cmd_head = {0}, cmd_tail = {0};
        bool allow = true;
        im_command_init(&cmd_head, alloc);
        im_command_init(&cmd_tail, alloc);
        im_command_set_handlers(&cmd_head, execute, &runs, permitted, &allow);
        im_command_set_handlers(&cmd_tail, execute, &runs, permitted, &allow);
        CHECK(im_command_set_label(&cmd_head, "Top item that wraps across multiple lines when narrow"));
        CHECK(im_command_set_label(&cmd_tail, "Bottom target item"));
        im_menu_item live_items[2] = {
            {.kind = IM_MENU_COMMAND, .label = "Top"},
            {.kind = IM_MENU_COMMAND, .label = "Bottom"}
        };
        im_menu_binding binds[2] = {
            {.item = &live_items[0], .command = &cmd_head, .parameter = &runs},
            {.item = &live_items[1], .command = &cmd_tail, .parameter = &runs}
        };
        im_peer_tree ltree;
        im_peer_id lroot = IM_PEER_NONE;
        im_peer_desc lowner = {.role = IM_ROLE_WINDOW, .state_flags = IM_PEER_STATE_ENABLED | IM_PEER_STATE_KEYBOARD_FOCUSABLE};
        CHECK(im_peer_tree_init(&ltree, alloc) == IM_PEER_OK);
        CHECK(im_peer_create(&ltree, IM_PEER_NONE, &lowner, &lroot) == IM_PEER_OK);
        CHECK(im_peer_set_focus(&ltree, lroot) == IM_PEER_OK);
        im_popup_manager lmgr;
        im_popup_manager_init(&lmgr, alloc, 1024 * 1024, &ltree, lroot);
        im_menu_flyout lf = {
            .manager = &lmgr,
            .options = {.alloc = alloc, .font = font, .max_width = D(200), .max_height = D(110),
                        .text_scale = 150, .palette = {.theme = IM_LIGHT}, .wrap_labels = true,
                        .keyboard_open = true, .reduced_motion = true},
            .work = {0, 0, D(200), D(110)},
            .source = live_items, .count = 2,
            .bindings = binds, .binding_count = 2
        };
        im_rect anchor = {0, 0, D(40), D(32)};
        CHECK(im_menu_flyout_open(&lf, anchor, 100));
        im_menu *lm = &lf.levels[0]->menu;
        im_input_event down = {.kind = IM_INPUT_KEY_DOWN, .key = IM_VK_DOWN};
        CHECK(im_menu_flyout_input(&lf, &down, IM_ONE));
        CHECK(lm->focus == 1 && lm->offset > 0);
        /* Shorten head label: offset must clamp to new limit (never blank). */
        CHECK(im_command_set_label(&cmd_head, "Hi"));
        im_fixed max_off = lm->layout.extent > lm->layout.height ? lm->layout.extent - lm->layout.height : 0;
        CHECK(lm->offset >= 0 && lm->offset <= max_off);
        /* Lengthen head label again: focused item 1 must stay visible in viewport. */
        CHECK(im_command_set_label(&cmd_head, "Top item that wraps across many lines again to push focus down further"));
        im_rect rb = lm->rows[1].bounds;
        im_rect vp = lm->layout.viewport;
        CHECK(rb.bottom - lm->offset <= vp.bottom && rb.top - lm->offset >= vp.top - D(16));
        im_menu_flyout_close(&lf);
        im_popup_manager_destroy(&lmgr);
        im_peer_tree_destroy(&ltree);
        im_command_destroy(&cmd_head);
        im_command_destroy(&cmd_tail);
    }

    /* Round 2 Finding 1: Narrow touch split menus with wrap_labels keep split button, chevron, and input aligned. */
    {
        im_menu_item sub_leaf = {.label = "Sub"};
        im_menu_item split_item = {.label = "Split action label", .kind = IM_MENU_SPLIT, .children = &sub_leaf, .count = 1};
        for (int keep = 0; keep <= 1; ++keep)
        for (int rtl = 0; rtl <= 1; ++rtl)
        for (int width = 190; width <= 208; width += 18) {
            im_menu_options so = {.alloc = alloc, .font = font, .max_width = D(width), .max_height = D(400),
                                  .text_scale = 125, .touch = true, .keep_touch_minimum = keep != 0,
                                  .rtl = rtl != 0, .palette = {.theme = IM_LIGHT}, .wrap_labels = true};
            im_menu sm;
            im_menu_row sr = {0};
            im_menu_init(&sm);
            CHECK(im_menu_show(&sm, &so, &split_item, 1, &sr, handle, NULL));
            CHECK(sm.layout.width == D(width));
            CHECK(sr.bounds.left >= sm.layout.viewport.left && sr.bounds.right <= sm.layout.viewport.right);
            CHECK(sr.secondary.left >= sm.layout.viewport.left && sr.secondary.right <= sm.layout.viewport.right);
            CHECK(sr.chevron.left >= sr.secondary.left && sr.chevron.right <= sr.secondary.right);
            CHECK(sr.label.left >= sm.layout.viewport.left && sr.label.right <= sm.layout.viewport.right);
            /* Mouse/pen hover must not shift split button or chevron geometry. */
            im_rect chev_before = sr.chevron, sec_before = sr.secondary;
            im_input_event hover = {.device = IM_DEVICE_MOUSE, .kind = IM_INPUT_POINTER_MOVE, .pointer_id = 9,
                                    .dev_x = (sr.primary.left + sr.primary.right) / 2,
                                    .dev_y = (sr.primary.top + sr.primary.bottom) / 2};
            (void)im_menu_input(&sm, &hover, IM_ONE);
            CHECK(sr.chevron.left == chev_before.left && sr.chevron.right == chev_before.right);
            CHECK(sr.secondary.left == sec_before.left && sr.secondary.right == sec_before.right);
            /* Tapping chevron center expands submenu; tapping primary center invokes primary. */
            for (int sec = 0; sec < 2; ++sec) {
                im_rect btn = sec ? sr.chevron : sr.primary;
                im_input_event tap = {.device = IM_DEVICE_TOUCH, .kind = IM_INPUT_POINTER_DOWN, .pointer_id = 4,
                                      .dev_x = (btn.left + btn.right) / 2,
                                      .dev_y = (btn.top + btn.bottom) / 2};
                invoked = expanded = 0;
                CHECK(im_menu_input(&sm, &tap, IM_ONE) && sm.captured && sm.secondary == (sec != 0));
                tap.kind = IM_INPUT_POINTER_UP;
                CHECK(im_menu_input(&sm, &tap, IM_ONE));
                CHECK(expanded == (size_t)sec && invoked == (size_t)!sec);
            }
            invoked = expanded = 0;
            im_menu_close(&sm);
        }
    }

    /* Round 2 Finding 2: Enabling the first command from zero enabled commands keeps live accessible flyout open. */
    {
        im_command c0 = {0}, c1 = {0};
        bool en0 = false, en1 = false;
        im_command_init(&c0, alloc);
        im_command_init(&c1, alloc);
        im_command_set_handlers(&c0, execute, &runs, permitted, &en0);
        im_command_set_handlers(&c1, execute, &runs, permitted, &en1);
        CHECK(im_command_set_label(&c0, "First"));
        CHECK(im_command_set_label(&c1, "Second"));
        im_menu_item eitems[2] = {{.kind = IM_MENU_COMMAND, .label = "First"}, {.kind = IM_MENU_COMMAND, .label = "Second"}};
        im_menu_binding ebinds[2] = {{.item = &eitems[0], .command = &c0, .parameter = &runs},
                                     {.item = &eitems[1], .command = &c1, .parameter = &runs}};
        im_peer_tree etree;
        im_peer_id eroot = IM_PEER_NONE;
        im_peer_desc eowner = {.role = IM_ROLE_WINDOW, .state_flags = IM_PEER_STATE_ENABLED | IM_PEER_STATE_KEYBOARD_FOCUSABLE};
        CHECK(im_peer_tree_init(&etree, alloc) == IM_PEER_OK);
        CHECK(im_peer_create(&etree, IM_PEER_NONE, &eowner, &eroot) == IM_PEER_OK);
        CHECK(im_peer_set_focus(&etree, eroot) == IM_PEER_OK);
        im_popup_manager emgr;
        im_popup_manager_init(&emgr, alloc, 1024 * 1024, &etree, eroot);
        im_menu_flyout ef = {
            .manager = &emgr,
            .options = {.alloc = alloc, .font = font, .max_width = D(200), .max_height = D(200),
                        .text_scale = 100, .palette = {.theme = IM_LIGHT}, .keyboard_open = true, .reduced_motion = true},
            .work = {0, 0, D(200), D(200)},
            .source = eitems, .count = 2, .bindings = ebinds, .binding_count = 2
        };
        CHECK(im_menu_flyout_open(&ef, (im_rect){0, 0, D(40), D(32)}, 100));
        CHECK(ef.depth == 1 && ef.levels[0]->menu.focus == SIZE_MAX);
        /* Round 10 Finding 6: All-disabled flyout focuses menu presenter peer instead of popup Window peer. */
        CHECK(etree.focused_peer == ef.levels[0]->menu.peer);
        en1 = true;
        im_command_notify_can_execute_changed(&c1);
        CHECK(ef.depth == 1 && ef.levels[0]->menu.open);
        CHECK(ef.levels[0]->menu.focus == 1);
        im_peer_info pinfo = {0};
        CHECK(im_peer_get_info(&etree, ef.levels[0]->rows[1].peer, &pinfo) == IM_PEER_OK);
        CHECK((pinfo.state_flags & IM_PEER_STATE_ENABLED) != 0);
        CHECK(etree.focused_peer == ef.levels[0]->rows[1].peer);
        im_menu_flyout_close(&ef);
        im_popup_manager_destroy(&emgr);
        im_peer_tree_destroy(&etree);
        im_command_destroy(&c0);
        im_command_destroy(&c1);
    }

    /* Round 2 Finding 3: Deliberate wheel scrolling on a keyboard-opened default menu survives command notification. */
    {
        im_command scmds[6];
        bool sallow = true;
        im_menu_item sitems[6];
        im_menu_binding sbinds[6];
        const char *slabels[6] = {"Alpha", "Bravo", "Charlie", "Delta", "Echo", "Foxtrot"};
        for (int i = 0; i < 6; ++i) {
            memset(&scmds[i], 0, sizeof(scmds[i]));
            im_command_init(&scmds[i], alloc);
            im_command_set_handlers(&scmds[i], execute, &runs, permitted, &sallow);
            CHECK(im_command_set_label(&scmds[i], slabels[i]));
            sitems[i] = (im_menu_item){.kind = IM_MENU_COMMAND, .label = slabels[i]};
            sbinds[i] = (im_menu_binding){.item = &sitems[i], .command = &scmds[i], .parameter = &runs};
        }
        im_peer_tree stree;
        im_peer_id sroot = IM_PEER_NONE;
        im_peer_desc sowner = {.role = IM_ROLE_WINDOW, .state_flags = IM_PEER_STATE_ENABLED | IM_PEER_STATE_KEYBOARD_FOCUSABLE};
        CHECK(im_peer_tree_init(&stree, alloc) == IM_PEER_OK);
        CHECK(im_peer_create(&stree, IM_PEER_NONE, &sowner, &sroot) == IM_PEER_OK);
        CHECK(im_peer_set_focus(&stree, sroot) == IM_PEER_OK);
        im_popup_manager smgr;
        im_popup_manager_init(&smgr, alloc, 1024 * 1024, &stree, sroot);
        im_menu_flyout sf = {
            .manager = &smgr,
            .options = {.alloc = alloc, .font = font, .max_width = D(200), .max_height = D(96),
                        .text_scale = 100, .palette = {.theme = IM_LIGHT}, .wrap_labels = false,
                        .keyboard_open = true, .reduced_motion = true},
            .work = {0, 0, D(200), D(96)},
            .source = sitems, .count = 6, .bindings = sbinds, .binding_count = 6
        };
        CHECK(im_menu_flyout_open(&sf, (im_rect){0, 0, D(40), D(32)}, 100));
        im_menu *sm = &sf.levels[0]->menu;
        CHECK(sm->focus == 0 && sm->keyboard && sm->offset == 0);
        im_input_event wheel = {.kind = IM_INPUT_POINTER_WHEEL, .dev_x = D(40), .dev_y = D(40), .wheel_dy = -120};
        CHECK(im_menu_flyout_input(&sf, &wheel, IM_ONE));
        im_fixed scrolled_off = sm->offset;
        CHECK(scrolled_off > 0);
        /* Round 7 Finding 1: Offscreen focus clears without an expanded child so Enter/Space cannot execute it. */
        CHECK(sm->focus == SIZE_MAX && stree.focused_peer == sm->peer);
        int before_runs = runs;
        int akeys[2] = {IM_VK_RETURN, IM_VK_SPACE};
        for (int ki = 0; ki < 2; ++ki) {
            im_input_event kd = {.kind = IM_INPUT_KEY_DOWN, .key = akeys[ki]};
            im_input_event ku = {.kind = IM_INPUT_KEY_UP, .key = akeys[ki]};
            (void)im_menu_flyout_input(&sf, &kd, IM_ONE);
            (void)im_menu_flyout_input(&sf, &ku, IM_ONE);
            CHECK(runs == before_runs && sf.depth == 1 && sm->open && sm->offset == scrolled_off);
        }
        CHECK(im_command_set_label(&scmds[4], "Echo!"));
        CHECK(sm->offset == scrolled_off && sm->focus == SIZE_MAX && stree.focused_peer == sm->peer);
        im_menu_flyout_close(&sf);
        im_popup_manager_destroy(&smgr);
        im_peer_tree_destroy(&stree);
        for (int i = 0; i < 6; ++i) im_command_destroy(&scmds[i]);
    }

    /* Round 2 Finding 4: Mandatory Unicode breaks (U+0085, U+000B, U+000C) trigger multi-line layout and drawing. */
    {
        const char *br_labels[4] = {"Open\nrecent", "Open\xC2\x85recent", "Open\vrecent", "Open\frecent"};
        im_menu_options bo = {.alloc = alloc, .font = font, .max_width = D(382), .max_height = D(400),
                              .text_scale = 100, .palette = {.theme = IM_LIGHT}, .wrap_labels = true};
        im_menu_item one_item = {.label = "Open"};
        im_menu_layout ol = {0};
        im_menu_row orow = {0};
        CHECK(im_menu_measure(&bo, &one_item, 1, &ol, &orow));
        im_fixed one_h = orow.label.bottom - orow.label.top;
        for (int bi = 0; bi < 4; ++bi) {
            im_menu_item br_item = {.label = br_labels[bi]};
            im_menu_layout bl = {0};
            im_menu_row br = {0};
            CHECK(im_menu_measure(&bo, &br_item, 1, &bl, &br));
            CHECK(br.label.bottom - br.label.top > one_h);
            im_menu bm;
            im_menu_init(&bm);
            CHECK(im_menu_show(&bm, &bo, &br_item, 1, &br, handle, NULL));
            int bw = (bl.width + IM_ONE - 1) / IM_ONE + 8;
            int bh = (bl.height + IM_ONE - 1) / IM_ONE + 8;
            uint32_t *bp = calloc((size_t)bw * (size_t)bh, sizeof(uint32_t));
            CHECK(bp);
            for (size_t k = 0; k < (size_t)bw * (size_t)bh; ++k) bp[k] = 0xffffffffu;
            im_surface bs = {.pixels = bp, .width = bw, .height = bh, .stride = bw, .scale = IM_ONE, .palette = bo.palette};
            CHECK(im_menu_draw(&bm, &bs, 0, 0, 0));
            int bx0 = br.label.left / IM_ONE, bx1 = br.label.right / IM_ONE;
            int by0 = br.label.top / IM_ONE, by1 = br.label.bottom / IM_ONE;
            int bmid = (by0 + by1) / 2;
            size_t top_ink = 0, bot_ink = 0;
            for (int y = by0; y < bmid; ++y)
                for (int x = bx0; x < bx1; ++x)
                    if (bp[y * bw + x] != 0xffffffffu) ++top_ink;
            for (int y = bmid; y < by1; ++y)
                for (int x = bx0; x < bx1; ++x)
                    if (bp[y * bw + x] != 0xffffffffu) ++bot_ink;
            CHECK(top_ink > 10 && bot_ink > 10);
            im_menu_close(&bm);
            free(bp);
        }
    }

    /* Round 2 Finding 5: Measurement and drawing wrap at the exact same width without a 1 DIP extra-line allowance. */
    {
        const char *phrase = "alpha beta gamma";
        im_menu_item pi = {.label = phrase};
        im_menu_options ref_opt = {.alloc = alloc, .font = font, .max_width = D(100), .max_height = D(400),
                                   .text_scale = 100, .palette = {.theme = IM_LIGHT}, .wrap_labels = true};
        im_menu_layout ref_l = {0};
        im_menu_row ref_r = {0};
        CHECK(im_menu_measure(&ref_opt, &pi, 1, &ref_l, &ref_r));
        im_fixed overhead = ref_l.width - (ref_r.label.right - ref_r.label.left);
        const im_type_ramp_style *ramp = im_type_ramp(IM_TYPE_BODY);
        im_fixed body_sz = ramp->font_size;
        im_fixed body_lh = font->hhea_height ? im_font_scale_units(font, font->hhea_height, body_sz) : ramp->line_height;
        im_fixed target_w = 0;
        uint32_t target_lines = 0;
        im_fixed target_h = 0;
        for (im_fixed probe_w = D(40); probe_w <= D(180); probe_w += IM_ONE / 4) {
            im_para_run prun = {.byte_end = (uint32_t)strlen(phrase), .font = font, .font_size = body_sz, .kerning = true};
            im_para_style pst = {.max_width = probe_w, .line_height = body_lh, .max_lines = 0,
                                 .trim = IM_PARA_TRIM_NONE, .wrap = IM_PARA_WRAP,
                                 .align = IM_PARA_ALIGN_LEFT, .base_dir = IM_BIDI_BASE_LTR};
            im_paragraph p_fit = {0}, p_nar = {0};
            CHECK(im_paragraph_build(&p_fit, alloc, phrase, strlen(phrase), &prun, 1, &pst));
            pst.max_width = probe_w - IM_ONE;
            CHECK(im_paragraph_build(&p_nar, alloc, phrase, strlen(phrase), &prun, 1, &pst));
            if (p_fit.line_count == 2 && p_nar.line_count == 3) {
                target_w = probe_w;
                target_lines = p_fit.line_count;
                target_h = p_fit.height;
                im_paragraph_destroy(&p_fit);
                im_paragraph_destroy(&p_nar);
                break;
            }
            im_paragraph_destroy(&p_fit);
            im_paragraph_destroy(&p_nar);
        }
        CHECK(target_w > 0 && target_lines == 2);
        im_menu_options exact_opt = ref_opt;
        exact_opt.max_width = overhead + target_w;
        im_menu_layout el = {0};
        im_menu_row er = {0};
        CHECK(im_menu_measure(&exact_opt, &pi, 1, &el, &er));
        CHECK((er.label.right - er.label.left) == target_w);
        im_fixed want_h = (target_h + IM_ONE - 1) & ~(IM_ONE - 1);
        CHECK((er.label.bottom - er.label.top) == want_h);
    }

    /* Round 3 Finding 1: Oversized focused row stays stationary across repeated live refreshes. */
    {
        im_command oc0 = {0}, oc1 = {0}, oc2 = {0};
        bool oallow = true;
        im_command_init(&oc0, alloc);
        im_command_init(&oc1, alloc);
        im_command_init(&oc2, alloc);
        im_command_set_handlers(&oc0, execute, &runs, permitted, &oallow);
        im_command_set_handlers(&oc1, execute, &runs, permitted, &oallow);
        im_command_set_handlers(&oc2, execute, &runs, permitted, &oallow);
        CHECK(im_command_set_label(&oc0, "One"));
        CHECK(im_command_set_label(&oc1, "Two wrapped row that spans many lines across a narrow menu so its height exceeds the viewport height easily"));
        CHECK(im_command_set_label(&oc2, "Three"));
        im_menu_item oitems[3] = {
            {.kind = IM_MENU_COMMAND, .label = "One"},
            {.kind = IM_MENU_COMMAND, .label = "Two"},
            {.kind = IM_MENU_COMMAND, .label = "Three"}
        };
        im_menu_binding obinds[3] = {
            {.item = &oitems[0], .command = &oc0, .parameter = &runs},
            {.item = &oitems[1], .command = &oc1, .parameter = &runs},
            {.item = &oitems[2], .command = &oc2, .parameter = &runs}
        };
        im_peer_tree otree;
        im_peer_id oroot = IM_PEER_NONE;
        im_peer_desc oowner = {.role = IM_ROLE_WINDOW, .state_flags = IM_PEER_STATE_ENABLED | IM_PEER_STATE_KEYBOARD_FOCUSABLE};
        CHECK(im_peer_tree_init(&otree, alloc) == IM_PEER_OK);
        CHECK(im_peer_create(&otree, IM_PEER_NONE, &oowner, &oroot) == IM_PEER_OK);
        CHECK(im_peer_set_focus(&otree, oroot) == IM_PEER_OK);
        im_popup_manager omgr;
        im_popup_manager_init(&omgr, alloc, 1024 * 1024, &otree, oroot);
        im_menu_flyout of = {
            .manager = &omgr,
            .options = {.alloc = alloc, .font = font, .max_width = D(160), .max_height = D(100),
                        .text_scale = 125, .palette = {.theme = IM_LIGHT}, .wrap_labels = true,
                        .keyboard_open = true, .reduced_motion = true},
            .work = {0, 0, D(160), D(100)},
            .source = oitems, .count = 3, .bindings = obinds, .binding_count = 3
        };
        CHECK(im_menu_flyout_open(&of, (im_rect){0, 0, D(40), D(32)}, 100));
        im_menu *om = &of.levels[0]->menu;
        im_input_event down = {.kind = IM_INPUT_KEY_DOWN, .key = IM_VK_DOWN};
        CHECK(im_menu_flyout_input(&of, &down, IM_ONE));
        CHECK(om->focus == 1);
        CHECK((int64_t)(om->rows[1].bounds.bottom - om->rows[1].bounds.top) >
              (int64_t)(om->layout.viewport.bottom - om->layout.viewport.top));
        im_fixed off1 = om->offset;
        CHECK(im_command_set_label(&oc2, "Three!"));
        CHECK(om->offset == off1);
        CHECK(im_command_set_label(&oc2, "Three!!"));
        CHECK(om->offset == off1);
        im_command_notify_can_execute_changed(&oc2);
        CHECK(om->offset == off1);
        im_menu_flyout_close(&of);
        im_popup_manager_destroy(&omgr);
        im_peer_tree_destroy(&otree);
        im_command_destroy(&oc0);
        im_command_destroy(&oc1);
        im_command_destroy(&oc2);
    }

    /* Round 3 Finding 2: Live wrapping repositions an open submenu and closes it if its anchor scrolls out of view. */
    {
        im_command pc0 = {0};
        bool pallow = true;
        im_command_init(&pc0, alloc);
        im_command_set_handlers(&pc0, execute, &runs, permitted, &pallow);
        CHECK(im_command_set_label(&pc0, "Head"));
        im_menu_item sub_leaf = {.kind = IM_MENU_COMMAND, .label = "Leaf"};
        im_menu_item pitems[2] = {
            {.kind = IM_MENU_COMMAND, .label = "Head"},
            {.kind = IM_MENU_SUBMENU, .label = "Sub", .children = &sub_leaf, .count = 1}
        };
        im_menu_binding pbinds[1] = {{.item = &pitems[0], .command = &pc0, .parameter = &runs}};
        im_peer_tree ptree;
        im_peer_id proot = IM_PEER_NONE;
        im_peer_desc powner = {.role = IM_ROLE_WINDOW, .state_flags = IM_PEER_STATE_ENABLED | IM_PEER_STATE_KEYBOARD_FOCUSABLE};
        CHECK(im_peer_tree_init(&ptree, alloc) == IM_PEER_OK);
        CHECK(im_peer_create(&ptree, IM_PEER_NONE, &powner, &proot) == IM_PEER_OK);
        CHECK(im_peer_set_focus(&ptree, proot) == IM_PEER_OK);
        im_popup_manager pmgr;
        im_popup_manager_init(&pmgr, alloc, 1024 * 1024, &ptree, proot);
        im_menu_flyout pf = {
            .manager = &pmgr,
            .options = {.alloc = alloc, .font = font, .max_width = D(180), .max_height = D(220),
                        .text_scale = 100, .palette = {.theme = IM_LIGHT}, .wrap_labels = true,
                        .keyboard_open = true, .reduced_motion = true},
            .work = {0, 0, D(400), D(220)},
            .source = pitems, .count = 2, .bindings = pbinds, .binding_count = 1
        };
        CHECK(im_menu_flyout_open(&pf, (im_rect){0, 0, D(40), D(24)}, 100));
        CHECK(im_menu_activate(&pf.levels[0]->menu, 1, true));
        CHECK(pf.depth == 2);
        im_fixed child_top = pf.levels[1]->bounds.top;
        CHECK(im_command_set_label(&pc0, "Head label extended across several wrapped lines to push submenu row down"));
        CHECK(pf.depth == 2 && pf.levels[1]->bounds.top > child_top);
        im_peer_info cinfo = {0};
        CHECK(im_peer_get_info(&ptree, pf.levels[1]->menu.peer, &cinfo) == IM_PEER_OK);
        CHECK(cinfo.bounds.top == pf.levels[1]->bounds.top);
        /* Push submenu row completely below the parent viewport so its anchor is no longer visible. */
        char long_head[64];
        size_t pos = 0;
        for (int line = 0; line < 20; ++line) {
            long_head[pos++] = 'a';
            long_head[pos++] = '\n';
        }
        long_head[pos] = 0;
        CHECK(im_command_set_label(&pc0, long_head));
        CHECK(pf.depth == 1 && pf.levels[0]->menu.open && pf.levels[0]->menu.expanded == SIZE_MAX);
        im_menu_flyout_close(&pf);
        im_popup_manager_destroy(&pmgr);
        im_peer_tree_destroy(&ptree);
        im_command_destroy(&pc0);
    }

    /* Round 3 Finding 3: 50 'i' glyphs at 256% text scale x 150% DPI keep 2 logical lines with no 3rd-line wrap. */
    {
        char fifty[51], split50[52];
        memset(fifty, 'i', 50);
        fifty[50] = 0;
        memset(split50, 'i', 25);
        split50[25] = '\n';
        memcpy(split50 + 26, fifty, 25);
        split50[51] = 0;
        im_menu_item i50 = {.label = fifty};
        im_menu_item isplit = {.label = split50};
        im_menu_options ref_o = {.alloc = alloc, .font = font, .max_width = D(100), .max_height = D(800),
                                 .text_scale = 256, .palette = {.theme = IM_LIGHT}, .wrap_labels = true};
        im_menu_layout rl50 = {0};
        im_menu_row rr50 = {0};
        CHECK(im_menu_measure(&ref_o, &i50, 1, &rl50, &rr50));
        im_fixed ovh = rl50.width - (rr50.label.right - rr50.label.left);
        im_menu_options o50 = ref_o;
        o50.max_width = ovh + D(217);
        im_menu_layout l50 = {0}, lsplit = {0};
        im_menu_row r50 = {0}, rsplit = {0};
        CHECK(im_menu_measure(&o50, &i50, 1, &l50, &r50));
        CHECK(im_menu_measure(&o50, &isplit, 1, &lsplit, &rsplit));
        CHECK((r50.label.bottom - r50.label.top) == (rsplit.label.bottom - rsplit.label.top));
        im_fixed sc = IM_ONE * 3 / 2;
        int sw = (int)(((int64_t)l50.width * sc) / ((int64_t)IM_ONE * IM_ONE)) + 16;
        int sh = (int)(((int64_t)l50.height * sc) / ((int64_t)IM_ONE * IM_ONE)) + 16;
        uint32_t *p50 = calloc((size_t)sw * (size_t)sh, sizeof(uint32_t));
        uint32_t *psplit = calloc((size_t)sw * (size_t)sh, sizeof(uint32_t));
        CHECK(p50 && psplit);
        for (size_t k = 0; k < (size_t)sw * (size_t)sh; ++k) p50[k] = psplit[k] = 0xffffffffu;
        im_surface s50 = {.pixels = p50, .width = sw, .height = sh, .stride = sw, .scale = sc, .palette = o50.palette};
        im_surface ssplit = {.pixels = psplit, .width = sw, .height = sh, .stride = sw, .scale = sc, .palette = o50.palette};
        im_menu m50, msplit;
        im_menu_init(&m50);
        im_menu_init(&msplit);
        CHECK(im_menu_show(&m50, &o50, &i50, 1, &r50, handle, NULL));
        CHECK(im_menu_show(&msplit, &o50, &isplit, 1, &rsplit, handle, NULL));
        CHECK(im_menu_draw(&m50, &s50, 0, 0, 0) && im_menu_draw(&msplit, &ssplit, 0, 0, 0));
        CHECK(!memcmp(p50, psplit, (size_t)sw * (size_t)sh * sizeof(uint32_t)));
        im_menu_close(&m50);
        im_menu_close(&msplit);
        free(p50);
        free(psplit);
    }

    /* Round 3 Finding 4: 400-line label at 300% text scale x 200% DPI avoids signed 32-bit height overflow. */
    {
        char tall[800];
        for (int i = 0; i < 399; ++i) {
            tall[i * 2] = 'a';
            tall[i * 2 + 1] = '\n';
        }
        tall[798] = 'a';
        tall[799] = 0;
        im_menu_item ti = {.label = tall};
        im_menu_options to = {.alloc = alloc, .font = font, .max_width = D(200), .max_height = D(200),
                              .text_scale = 300, .palette = {.theme = IM_LIGHT}, .wrap_labels = true};
        im_menu tm;
        im_menu_row tr = {0};
        im_menu_init(&tm);
        CHECK(im_menu_show(&tm, &to, &ti, 1, &tr, handle, NULL));
        CHECK((int64_t)tr.label.bottom * 2 - (int64_t)tr.label.top * 2 > INT32_MAX);
        tm.offset = (tm.layout.extent - tm.layout.height) / 2;
        im_fixed sc = 2 * IM_ONE;
        int sw = (int)(((int64_t)tm.layout.width * sc) / ((int64_t)IM_ONE * IM_ONE)) + 8;
        int sh = (int)(((int64_t)tm.layout.height * sc) / ((int64_t)IM_ONE * IM_ONE)) + 8;
        uint32_t *tp = calloc((size_t)sw * (size_t)sh, sizeof(uint32_t));
        CHECK(tp);
        for (size_t k = 0; k < (size_t)sw * (size_t)sh; ++k) tp[k] = 0xffffffffu;
        im_surface ts = {.pixels = tp, .width = sw, .height = sh, .stride = sw, .scale = sc, .palette = to.palette};
        CHECK(im_menu_draw(&tm, &ts, 0, 0, 0));
        size_t ink = 0;
        for (int y = 40; y < sh - 40; ++y)
            for (int x = 24; x < sw - 24; ++x)
                if (tp[y * sw + x] != 0xffffffffu) ++ink;
        CHECK(ink > 50);
        im_menu_close(&tm);
        free(tp);
    }

    /* Round 4 Finding 1: Submenu closes when live growth pushes its parent behind the bottom scroll indicator. */
    {
        im_command ic0 = {0};
        bool iallow = true;
        im_command_init(&ic0, alloc);
        im_command_set_handlers(&ic0, execute, &runs, permitted, &iallow);
        CHECK(im_command_set_label(&ic0, "a"));
        im_menu_item sub_leaf = {.kind = IM_MENU_COMMAND, .label = "Leaf"};
        im_menu_item iitems[3] = {
            {.kind = IM_MENU_COMMAND, .label = "a"},
            {.kind = IM_MENU_SUBMENU, .label = "Sub", .children = &sub_leaf, .count = 1},
            {.kind = IM_MENU_COMMAND, .label = "Tail"}
        };
        im_menu_item igrown[3] = {
            {.kind = IM_MENU_COMMAND, .label = "a\nb\nc\nd\ne"},
            iitems[1],
            iitems[2]
        };
        im_menu_options ref_io = {.alloc = alloc, .font = font, .max_width = D(180), .max_height = D(600),
                                  .text_scale = 100, .palette = {.theme = IM_LIGHT}, .wrap_labels = true};
        im_menu_layout il_ref = {0};
        im_menu_row ir_ref[3] = {0};
        CHECK(im_menu_measure(&ref_io, igrown, 3, &il_ref, ir_ref));
        im_fixed vp_pad = il_ref.height - (il_ref.viewport.bottom - il_ref.viewport.top);
        im_fixed row0_grown_h = ir_ref[0].bounds.bottom - ir_ref[0].bounds.top;
        im_fixed max_h = vp_pad + row0_grown_h + D(10);
        CHECK(max_h < il_ref.extent);
        im_menu_binding ibinds[1] = {{.item = &iitems[0], .command = &ic0, .parameter = &runs}};
        im_peer_tree itree;
        im_peer_id iroot = IM_PEER_NONE;
        im_peer_desc iowner = {.role = IM_ROLE_WINDOW, .state_flags = IM_PEER_STATE_ENABLED | IM_PEER_STATE_KEYBOARD_FOCUSABLE};
        CHECK(im_peer_tree_init(&itree, alloc) == IM_PEER_OK);
        CHECK(im_peer_create(&itree, IM_PEER_NONE, &iowner, &iroot) == IM_PEER_OK);
        CHECK(im_peer_set_focus(&itree, iroot) == IM_PEER_OK);
        im_popup_manager imgr;
        im_popup_manager_init(&imgr, alloc, 1024 * 1024, &itree, iroot);
        im_menu_flyout ifly = {
            .manager = &imgr,
            .options = {.alloc = alloc, .font = font, .max_width = D(180), .max_height = max_h,
                        .text_scale = 100, .palette = {.theme = IM_LIGHT}, .wrap_labels = true,
                        .keyboard_open = true, .reduced_motion = true},
            .work = {0, 0, D(400), max_h},
            .source = iitems, .count = 3, .bindings = ibinds, .binding_count = 1
        };
        CHECK(im_menu_flyout_open(&ifly, (im_rect){0, 0, D(40), D(24)}, 100));
        CHECK(ifly.levels[0]->menu.focus == 0);
        CHECK(im_menu_activate(&ifly.levels[0]->menu, 1, true));
        CHECK(ifly.depth == 2);
        CHECK(im_command_set_label(&ic0, "a\nb\nc\nd\ne"));
        CHECK(ifly.depth == 1 && ifly.levels[0]->menu.open && ifly.levels[0]->menu.expanded == SIZE_MAX);
        im_menu_flyout_close(&ifly);
        im_popup_manager_destroy(&imgr);
        im_peer_tree_destroy(&itree);
        im_command_destroy(&ic0);
    }

    /* Round 4 Finding 2: Exact-fit and < 2 DIP spare-height focused rows stay stationary across repeated refreshes. */
    for (int spare_case = 0; spare_case < 2; ++spare_case) {
        im_fixed extra = spare_case ? D(1) : 0;
        const char *mid_label = "Two wrapped row that spans several lines across a narrow menu";
        im_menu_item mref[3] = {{.label = "One"}, {.label = mid_label}, {.label = "Three"}};
        im_menu_options mro = {.alloc = alloc, .font = font, .max_width = D(160), .max_height = D(600),
                               .text_scale = 125, .palette = {.theme = IM_LIGHT}, .wrap_labels = true};
        im_menu_layout ml_ref = {0};
        im_menu_row mr_ref[3] = {0};
        CHECK(im_menu_measure(&mro, mref, 3, &ml_ref, mr_ref));
        im_fixed vp_pad = ml_ref.height - (ml_ref.viewport.bottom - ml_ref.viewport.top);
        im_fixed row1_h = mr_ref[1].bounds.bottom - mr_ref[1].bounds.top;
        im_fixed max_h = vp_pad + D(32) + row1_h + extra;
        im_command ec0 = {0}, ec1 = {0}, ec2 = {0};
        bool eallow = true;
        im_command_init(&ec0, alloc);
        im_command_init(&ec1, alloc);
        im_command_init(&ec2, alloc);
        im_command_set_handlers(&ec0, execute, &runs, permitted, &eallow);
        im_command_set_handlers(&ec1, execute, &runs, permitted, &eallow);
        im_command_set_handlers(&ec2, execute, &runs, permitted, &eallow);
        CHECK(im_command_set_label(&ec0, "One"));
        CHECK(im_command_set_label(&ec1, mid_label));
        CHECK(im_command_set_label(&ec2, "Three"));
        im_menu_item eitems[3] = {
            {.kind = IM_MENU_COMMAND, .label = "One"},
            {.kind = IM_MENU_COMMAND, .label = "Two"},
            {.kind = IM_MENU_COMMAND, .label = "Three"}
        };
        im_menu_binding ebinds[3] = {
            {.item = &eitems[0], .command = &ec0, .parameter = &runs},
            {.item = &eitems[1], .command = &ec1, .parameter = &runs},
            {.item = &eitems[2], .command = &ec2, .parameter = &runs}
        };
        im_peer_tree etree;
        im_peer_id eroot = IM_PEER_NONE;
        im_peer_desc eowner = {.role = IM_ROLE_WINDOW, .state_flags = IM_PEER_STATE_ENABLED | IM_PEER_STATE_KEYBOARD_FOCUSABLE};
        CHECK(im_peer_tree_init(&etree, alloc) == IM_PEER_OK);
        CHECK(im_peer_create(&etree, IM_PEER_NONE, &eowner, &eroot) == IM_PEER_OK);
        CHECK(im_peer_set_focus(&etree, eroot) == IM_PEER_OK);
        im_popup_manager emgr;
        im_popup_manager_init(&emgr, alloc, 1024 * 1024, &etree, eroot);
        im_menu_flyout ef = {
            .manager = &emgr,
            .options = {.alloc = alloc, .font = font, .max_width = D(160), .max_height = max_h,
                        .text_scale = 125, .palette = {.theme = IM_LIGHT}, .wrap_labels = true,
                        .keyboard_open = true, .reduced_motion = true},
            .work = {0, 0, D(160), max_h},
            .source = eitems, .count = 3, .bindings = ebinds, .binding_count = 3
        };
        CHECK(im_menu_flyout_open(&ef, (im_rect){0, 0, D(40), D(24)}, 100));
        im_menu *em = &ef.levels[0]->menu;
        im_input_event down = {.kind = IM_INPUT_KEY_DOWN, .key = IM_VK_DOWN};
        CHECK(im_menu_flyout_input(&ef, &down, IM_ONE));
        CHECK(em->focus == 1);
        im_fixed max_off = em->layout.extent - em->layout.height;
        CHECK(em->offset > 0 && em->offset < max_off);
        CHECK((em->layout.viewport.bottom - em->layout.viewport.top) - D(32) == row1_h + extra);
        im_fixed off1 = em->offset;
        CHECK(im_command_set_label(&ec2, "Three!"));
        CHECK(em->offset == off1);
        CHECK(im_command_set_label(&ec2, "Three!!"));
        CHECK(em->offset == off1);
        im_command_notify_can_execute_changed(&ec2);
        CHECK(em->offset == off1);
        im_menu_flyout_close(&ef);
        im_popup_manager_destroy(&emgr);
        im_peer_tree_destroy(&etree);
        im_command_destroy(&ec0);
        im_command_destroy(&ec1);
        im_command_destroy(&ec2);
    }

    /* Round 4 Finding 3: RLO directional override spanning a soft wrap break is preserved at 150% DPI. */
    {
        const char *bsrc = "\xE2\x80\xAE" "abcde fghij klmno" "\xE2\x80\xAC";
        const char *bref = "\xE2\x80\xAE" "abcde fghij" "\xE2\x80\xAC\n\xE2\x80\xAE" "klmno" "\xE2\x80\xAC";
        const char *bbad = "\xE2\x80\xAE" "abcde fghij" "\xE2\x80\xAC\nklmno";
        const im_type_ramp_style *ramp = im_type_ramp(IM_TYPE_BODY);
        im_fixed body_sz = ramp->font_size;
        im_fixed body_lh = font->hhea_height ? im_font_scale_units(font, font->hhea_height, body_sz) : ramp->line_height;
        im_fixed target_w = 0;
        for (im_fixed probe_w = D(50); probe_w <= D(180); probe_w += D(2)) {
            im_para_run pr = {.byte_end = (uint32_t)strlen(bsrc), .font = font, .font_size = body_sz, .kerning = true};
            im_para_style ps = {.max_width = probe_w, .line_height = body_lh, .max_lines = 0,
                                .trim = IM_PARA_TRIM_NONE, .wrap = IM_PARA_WRAP,
                                .align = IM_PARA_ALIGN_LEFT, .base_dir = IM_BIDI_BASE_LTR};
            im_paragraph p = {0};
            CHECK(im_paragraph_build(&p, alloc, bsrc, strlen(bsrc), &pr, 1, &ps));
            if (p.line_count == 2 && p.lines[1].byte_start < strlen(bsrc) &&
                !strncmp(bsrc + p.lines[1].byte_start, "klmno", 5)) {
                target_w = probe_w;
                im_paragraph_destroy(&p);
                break;
            }
            im_paragraph_destroy(&p);
        }
        CHECK(target_w > 0);
        im_menu_item isrc[2] = {{.label = bsrc}, {.label = "WWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWW"}};
        im_menu_item iref[2] = {{.label = bref}, isrc[1]};
        im_menu_item ibad[2] = {{.label = bbad}, isrc[1]};
        im_menu_options ro = {.alloc = alloc, .font = font, .max_width = D(60), .max_height = D(400),
                              .text_scale = 100, .palette = {.theme = IM_LIGHT}, .wrap_labels = true};
        im_menu_layout rl = {0};
        im_menu_row rr[2] = {0};
        CHECK(im_menu_measure(&ro, isrc, 2, &rl, rr));
        im_fixed ovh = rl.width - (rr[0].label.right - rr[0].label.left);
        im_menu_options bo = ro;
        bo.max_width = ovh + target_w;
        im_menu_layout ls = {0}, lr = {0}, lb = {0};
        im_menu_row rs[2] = {0}, rrf[2] = {0}, rb[2] = {0};
        CHECK(im_menu_measure(&bo, isrc, 2, &ls, rs));
        CHECK(im_menu_measure(&bo, iref, 2, &lr, rrf));
        CHECK(im_menu_measure(&bo, ibad, 2, &lb, rb));
        CHECK(ls.width == lr.width && ls.height == lr.height && ls.width == lb.width && ls.height == lb.height);
        CHECK((rs[0].label.right - rs[0].label.left) == target_w);
        im_fixed sc = IM_ONE * 3 / 2;
        int sw = (int)(((int64_t)ls.width * sc) / ((int64_t)IM_ONE * IM_ONE)) + 16;
        int sh = (int)(((int64_t)ls.height * sc) / ((int64_t)IM_ONE * IM_ONE)) + 16;
        size_t px_bytes = (size_t)sw * (size_t)sh * sizeof(uint32_t);
        uint32_t *ps = calloc((size_t)sw * (size_t)sh, sizeof(uint32_t));
        uint32_t *pr = calloc((size_t)sw * (size_t)sh, sizeof(uint32_t));
        uint32_t *pb = calloc((size_t)sw * (size_t)sh, sizeof(uint32_t));
        CHECK(ps && pr && pb);
        for (size_t k = 0; k < (size_t)sw * (size_t)sh; ++k) ps[k] = pr[k] = pb[k] = 0xffffffffu;
        im_surface ss = {.pixels = ps, .width = sw, .height = sh, .stride = sw, .scale = sc, .palette = bo.palette};
        im_surface sr = {.pixels = pr, .width = sw, .height = sh, .stride = sw, .scale = sc, .palette = bo.palette};
        im_surface sb = {.pixels = pb, .width = sw, .height = sh, .stride = sw, .scale = sc, .palette = bo.palette};
        im_menu ms, mr, mb;
        im_menu_init(&ms); im_menu_init(&mr); im_menu_init(&mb);
        CHECK(im_menu_show(&ms, &bo, isrc, 2, rs, handle, NULL));
        CHECK(im_menu_show(&mr, &bo, iref, 2, rrf, handle, NULL));
        CHECK(im_menu_show(&mb, &bo, ibad, 2, rb, handle, NULL));
        CHECK(im_menu_draw(&ms, &ss, 0, 0, 0) && im_menu_draw(&mr, &sr, 0, 0, 0) && im_menu_draw(&mb, &sb, 0, 0, 0));
        CHECK(!memcmp(ps, pr, px_bytes));
        CHECK(memcmp(ps, pb, px_bytes) != 0);
        im_menu_close(&ms); im_menu_close(&mr); im_menu_close(&mb);
        free(ps); free(pr); free(pb);
    }

    /* Round 5 Finding 1: Parent wheel scrolling repositions and closes an open submenu. */
    {
        im_menu_item leaf = {.kind = IM_MENU_COMMAND, .label = "Leaf"};
        im_menu_item sitems[6] = {
            {.kind = IM_MENU_COMMAND, .label = "Item 0"},
            {.kind = IM_MENU_SUBMENU, .label = "Sub 1", .children = &leaf, .count = 1},
            {.kind = IM_MENU_COMMAND, .label = "Item 2"},
            {.kind = IM_MENU_COMMAND, .label = "Item 3"},
            {.kind = IM_MENU_COMMAND, .label = "Item 4"},
            {.kind = IM_MENU_COMMAND, .label = "Item 5"}
        };
        im_peer_tree stree;
        im_peer_id sroot = IM_PEER_NONE;
        im_peer_desc sowner = {.role = IM_ROLE_WINDOW, .state_flags = IM_PEER_STATE_ENABLED | IM_PEER_STATE_KEYBOARD_FOCUSABLE};
        CHECK(im_peer_tree_init(&stree, alloc) == IM_PEER_OK);
        CHECK(im_peer_create(&stree, IM_PEER_NONE, &sowner, &sroot) == IM_PEER_OK);
        CHECK(im_peer_set_focus(&stree, sroot) == IM_PEER_OK);
        im_popup_manager smgr;
        im_popup_manager_init(&smgr, alloc, 1024 * 1024, &stree, sroot);
        im_menu_flyout sf = {
            .manager = &smgr,
            .options = {.alloc = alloc, .font = font, .max_width = D(180), .max_height = D(120),
                        .text_scale = 100, .palette = {.theme = IM_LIGHT}, .wrap_labels = true,
                        .keyboard_open = true, .reduced_motion = true},
            .work = {0, 0, D(400), D(200)},
            .source = sitems, .count = 6
        };
        CHECK(im_menu_flyout_open(&sf, (im_rect){0, 0, D(40), D(24)}, 100));
        CHECK(im_menu_activate(&sf.levels[0]->menu, 1, true));
        CHECK(sf.depth == 2);
        im_fixed top0 = sf.levels[1]->bounds.top;
        im_rect pb = sf.levels[0]->bounds;
        im_input_event wheel_small = {.kind = IM_INPUT_POINTER_WHEEL,
                                      .dev_x = (pb.left + pb.right) / 2,
                                      .dev_y = (pb.top + pb.bottom) / 2,
                                      .wheel_dy = -30};
        CHECK(im_menu_flyout_input(&sf, &wheel_small, IM_ONE));
        CHECK(sf.depth == 2 && sf.levels[0]->menu.offset > 0 && sf.levels[1]->bounds.top < top0);
        im_peer_info cinfo = {0};
        CHECK(im_peer_get_info(&stree, sf.levels[1]->menu.peer, &cinfo) == IM_PEER_OK);
        CHECK(cinfo.bounds.top == sf.levels[1]->bounds.top);
        im_input_event wheel_far = wheel_small;
        wheel_far.wheel_dy = -240;
        CHECK(im_menu_flyout_input(&sf, &wheel_far, IM_ONE));
        CHECK(sf.depth == 1 && sf.levels[0]->menu.open && sf.levels[0]->menu.expanded == SIZE_MAX);
        im_menu_flyout_close(&sf);
        im_popup_manager_destroy(&smgr);
        im_peer_tree_destroy(&stree);
    }

    /* Round 5 Finding 2: Growing submenu near a monitor edge flips to the opposite side without overlapping parent. */
    for (int rtl = 0; rtl <= 1; ++rtl) {
        im_command sub_cmd = {0};
        bool sallow = true;
        im_command_init(&sub_cmd, alloc);
        im_command_set_handlers(&sub_cmd, execute, &runs, permitted, &sallow);
        CHECK(im_command_set_label(&sub_cmd, "Go"));
        im_menu_item sub_leaf = {.kind = IM_MENU_COMMAND, .label = "Go"};
        im_menu_item ritems[1] = {{.kind = IM_MENU_SUBMENU, .label = "Menu", .children = &sub_leaf, .count = 1}};
        im_menu_binding rbinds[1] = {{.item = &sub_leaf, .command = &sub_cmd, .parameter = &runs}};
        im_menu_options mopt = {.alloc = alloc, .font = font, .max_width = D(400), .max_height = D(300),
                                .text_scale = 100, .rtl = rtl != 0, .palette = {.theme = IM_LIGHT},
                                .wrap_labels = true, .keyboard_open = true, .reduced_motion = true};
        im_menu_layout pl = {0}, sl = {0};
        im_menu_row pr = {0}, sr = {0};
        CHECK(im_menu_measure(&mopt, ritems, 1, &pl, &pr));
        CHECK(im_menu_measure(&mopt, &sub_leaf, 1, &sl, &sr));
        im_fixed work_w = D(500);
        im_fixed anchor_x = rtl ? sl.width + D(4) : work_w - pl.width - sl.width - D(4);
        im_peer_tree rtree;
        im_peer_id rroot = IM_PEER_NONE;
        im_peer_desc rowner = {.role = IM_ROLE_WINDOW, .state_flags = IM_PEER_STATE_ENABLED | IM_PEER_STATE_KEYBOARD_FOCUSABLE};
        CHECK(im_peer_tree_init(&rtree, alloc) == IM_PEER_OK);
        CHECK(im_peer_create(&rtree, IM_PEER_NONE, &rowner, &rroot) == IM_PEER_OK);
        CHECK(im_peer_set_focus(&rtree, rroot) == IM_PEER_OK);
        im_popup_manager rmgr;
        im_popup_manager_init(&rmgr, alloc, 1024 * 1024, &rtree, rroot);
        im_menu_flyout rf = {
            .manager = &rmgr,
            .options = mopt,
            .work = {0, 0, work_w, D(300)},
            .source = ritems, .count = 1, .bindings = rbinds, .binding_count = 1
        };
        CHECK(im_menu_flyout_open(&rf, (im_rect){anchor_x, D(10), anchor_x + pl.width, D(34)}, 100));
        CHECK(im_menu_activate(&rf.levels[0]->menu, 0, true));
        CHECK(rf.depth == 2);
        im_rect pb = rf.levels[0]->bounds, cb = rf.levels[1]->bounds;
        CHECK(rtl ? cb.right <= pb.left : cb.left >= pb.right);
        CHECK(im_command_set_label(&sub_cmd, "Much wider submenu command label"));
        CHECK(rf.depth == 2);
        cb = rf.levels[1]->bounds;
        CHECK(rtl ? cb.left >= pb.right : cb.right <= pb.left);
        im_menu_flyout_close(&rf);
        im_popup_manager_destroy(&rmgr);
        im_peer_tree_destroy(&rtree);
        im_command_destroy(&sub_cmd);
    }

    /* Round 5 Finding 3: Margin-only intersection closes submenu in lockstep with IM_PEER_STATE_OFFSCREEN. */
    {
        im_command mc0 = {0};
        bool mallow = true;
        im_command_init(&mc0, alloc);
        im_command_set_handlers(&mc0, execute, &runs, permitted, &mallow);
        CHECK(im_command_set_label(&mc0, "a"));
        im_menu_item sub_leaf = {.kind = IM_MENU_COMMAND, .label = "Leaf"};
        im_menu_item mitems[3] = {
            {.kind = IM_MENU_COMMAND, .label = "a"},
            {.kind = IM_MENU_SUBMENU, .label = "Sub", .children = &sub_leaf, .count = 1},
            {.kind = IM_MENU_COMMAND, .label = "Tail"}
        };
        im_menu_item mgrown[3] = {
            {.kind = IM_MENU_COMMAND, .label = "a\nb\nc\nd\ne"},
            mitems[1],
            mitems[2]
        };
        im_menu_options ref_mo = {.alloc = alloc, .font = font, .max_width = D(180), .max_height = D(600),
                                  .text_scale = 100, .palette = {.theme = IM_LIGHT}, .wrap_labels = true};
        im_menu_layout ml_ref = {0};
        im_menu_row mr_ref[3] = {0};
        CHECK(im_menu_measure(&ref_mo, mgrown, 3, &ml_ref, mr_ref));
        im_fixed vp_pad = ml_ref.height - (ml_ref.viewport.bottom - ml_ref.viewport.top);
        im_fixed row0_grown_h = mr_ref[0].bounds.bottom - mr_ref[0].bounds.top;
        /* Only 1 DIP of row 1's 2 DIP top margin overlaps visible_viewport (below the 16 DIP bottom indicator). */
        im_fixed max_h = vp_pad + row0_grown_h + D(16) + D(1);
        CHECK(max_h < ml_ref.extent);
        im_menu_binding mbinds[1] = {{.item = &mitems[0], .command = &mc0, .parameter = &runs}};
        im_peer_tree mtree;
        im_peer_id mroot = IM_PEER_NONE;
        im_peer_desc mowner = {.role = IM_ROLE_WINDOW, .state_flags = IM_PEER_STATE_ENABLED | IM_PEER_STATE_KEYBOARD_FOCUSABLE};
        CHECK(im_peer_tree_init(&mtree, alloc) == IM_PEER_OK);
        CHECK(im_peer_create(&mtree, IM_PEER_NONE, &mowner, &mroot) == IM_PEER_OK);
        CHECK(im_peer_set_focus(&mtree, mroot) == IM_PEER_OK);
        im_popup_manager mmgr;
        im_popup_manager_init(&mmgr, alloc, 1024 * 1024, &mtree, mroot);
        im_menu_flyout mfly = {
            .manager = &mmgr,
            .options = {.alloc = alloc, .font = font, .max_width = D(180), .max_height = max_h,
                        .text_scale = 100, .palette = {.theme = IM_LIGHT}, .wrap_labels = true,
                        .keyboard_open = false, .pointer_open = true, .reduced_motion = true},
            .work = {0, 0, D(400), max_h},
            .source = mitems, .count = 3, .bindings = mbinds, .binding_count = 1
        };
        CHECK(im_menu_flyout_open(&mfly, (im_rect){0, 0, D(40), D(24)}, 100));
        CHECK(im_menu_activate(&mfly.levels[0]->menu, 1, true));
        CHECK(mfly.depth == 2);
        CHECK(im_command_set_label(&mc0, "a\nb\nc\nd\ne"));
        CHECK(mfly.depth == 1 && mfly.levels[0]->menu.open && mfly.levels[0]->menu.expanded == SIZE_MAX);
        CHECK(mfly.levels[0]->menu.offset == 0 && !im_menu_visible_row(&mfly.levels[0]->menu, 1, NULL));
        im_peer_info pinfo = {0};
        CHECK(im_peer_get_info(&mtree, mfly.levels[0]->rows[1].peer, &pinfo) == IM_PEER_OK);
        CHECK((pinfo.state_flags & IM_PEER_STATE_OFFSCREEN) != 0);
        /* Round 7 Finding 2: Dismissing an offscreen submenu keeps presenter focus instead of selecting row 0. */
        CHECK(mfly.levels[0]->menu.focus == SIZE_MAX && mtree.focused_peer == mfly.levels[0]->menu.peer);
        int before_runs = runs;
        int mkeys[2] = {IM_VK_RETURN, IM_VK_SPACE};
        for (int ki = 0; ki < 2; ++ki) {
            im_input_event kd = {.kind = IM_INPUT_KEY_DOWN, .key = mkeys[ki]};
            im_input_event ku = {.kind = IM_INPUT_KEY_UP, .key = mkeys[ki]};
            (void)im_menu_flyout_input(&mfly, &kd, IM_ONE);
            (void)im_menu_flyout_input(&mfly, &ku, IM_ONE);
            CHECK(runs == before_runs && mfly.depth == 1 && mfly.levels[0]->menu.open);
        }
        im_menu_flyout_close(&mfly);
        im_popup_manager_destroy(&mmgr);
        im_peer_tree_destroy(&mtree);
        im_command_destroy(&mc0);
    }

    /* Round 6 Finding 1: Offscreen split owner cannot be activated by Enter or Space after scrolling closes its submenu. */
    {
        im_command sp_cmd = {0};
        bool sp_allow = true;
        int sp_runs = 0;
        im_command_init(&sp_cmd, alloc);
        im_command_set_handlers(&sp_cmd, count_execute, &sp_runs, permitted, &sp_allow);
        CHECK(im_command_set_label(&sp_cmd, "Split 1"));
        im_menu_item leaf = {.kind = IM_MENU_COMMAND, .label = "Leaf"};
        im_menu_item sp_items[6] = {
            {.kind = IM_MENU_COMMAND, .label = "Item 0"},
            {.kind = IM_MENU_SPLIT, .label = "Split 1", .children = &leaf, .count = 1},
            {.kind = IM_MENU_COMMAND, .label = "Item 2"},
            {.kind = IM_MENU_COMMAND, .label = "Item 3"},
            {.kind = IM_MENU_COMMAND, .label = "Item 4"},
            {.kind = IM_MENU_COMMAND, .label = "Item 5"}
        };
        im_menu_binding sp_binds[1] = {{.item = &sp_items[1], .command = &sp_cmd, .parameter = &sp_runs}};
        im_peer_tree sp_tree;
        im_peer_id sp_root = IM_PEER_NONE;
        im_peer_desc sp_owner = {.role = IM_ROLE_WINDOW, .state_flags = IM_PEER_STATE_ENABLED | IM_PEER_STATE_KEYBOARD_FOCUSABLE};
        CHECK(im_peer_tree_init(&sp_tree, alloc) == IM_PEER_OK);
        CHECK(im_peer_create(&sp_tree, IM_PEER_NONE, &sp_owner, &sp_root) == IM_PEER_OK);
        CHECK(im_peer_set_focus(&sp_tree, sp_root) == IM_PEER_OK);
        im_popup_manager sp_mgr;
        im_popup_manager_init(&sp_mgr, alloc, 1024 * 1024, &sp_tree, sp_root);
        im_menu_flyout sp_f = {
            .manager = &sp_mgr,
            .options = {.alloc = alloc, .font = font, .max_width = D(180), .max_height = D(120),
                        .text_scale = 100, .palette = {.theme = IM_LIGHT}, .wrap_labels = true,
                        .keyboard_open = true, .reduced_motion = true},
            .work = {0, 0, D(400), D(200)},
            .source = sp_items, .count = 6, .bindings = sp_binds, .binding_count = 1
        };
        CHECK(im_menu_flyout_open(&sp_f, (im_rect){0, 0, D(40), D(24)}, 100));
        CHECK(im_menu_activate(&sp_f.levels[0]->menu, 1, true));
        CHECK(sp_f.depth == 2);
        im_rect pb = sp_f.levels[0]->bounds;
        im_input_event wheel = {.kind = IM_INPUT_POINTER_WHEEL,
                                .dev_x = (pb.left + pb.right) / 2,
                                .dev_y = (pb.top + pb.bottom) / 2,
                                .wheel_dy = -240};
        CHECK(im_menu_flyout_input(&sp_f, &wheel, IM_ONE));
        CHECK(sp_f.depth == 1 && sp_f.levels[0]->menu.focus == SIZE_MAX);
        CHECK(sp_tree.focused_peer == sp_f.levels[0]->menu.peer);
        int keys[2] = {IM_VK_RETURN, IM_VK_SPACE};
        for (int ki = 0; ki < 2; ++ki) {
            im_input_event kd = {.kind = IM_INPUT_KEY_DOWN, .key = keys[ki]};
            im_input_event ku = {.kind = IM_INPUT_KEY_UP, .key = keys[ki]};
            (void)im_menu_flyout_input(&sp_f, &kd, IM_ONE);
            (void)im_menu_flyout_input(&sp_f, &ku, IM_ONE);
            CHECK(sp_runs == 0 && sp_f.depth == 1 && sp_f.levels[0]->menu.open);
        }
        im_menu_flyout_close(&sp_f);
        im_popup_manager_destroy(&sp_mgr);
        im_peer_tree_destroy(&sp_tree);
        im_command_destroy(&sp_cmd);
    }

    /* Round 6 Finding 2: Tiny 33, 34, and 40 DIP viewports keep keyboard-focused submenu owner interactive and expandable. */
    {
        static const int vp_targets[3] = {33, 34, 40};
        im_menu_item leaf = {.kind = IM_MENU_COMMAND, .label = "Leaf"};
        im_menu_item titems[4] = {
            {.kind = IM_MENU_COMMAND, .label = "Item 0"},
            {.kind = IM_MENU_SUBMENU, .label = "Sub 1", .children = &leaf, .count = 1},
            {.kind = IM_MENU_COMMAND, .label = "Item 2"},
            {.kind = IM_MENU_COMMAND, .label = "Item 3"}
        };
        im_menu_options ref_to = {.alloc = alloc, .font = font, .max_width = D(180), .max_height = D(400),
                                  .text_scale = 100, .palette = {.theme = IM_LIGHT}};
        im_menu_layout tl_ref = {0};
        im_menu_row tr_ref[4] = {0};
        CHECK(im_menu_measure(&ref_to, titems, 4, &tl_ref, tr_ref));
        im_fixed vp_pad = tl_ref.height - (tl_ref.viewport.bottom - tl_ref.viewport.top);
        for (int vi = 0; vi < 3; ++vi) {
            im_fixed max_h = vp_pad + D(vp_targets[vi]);
            im_peer_tree ttree;
            im_peer_id troot = IM_PEER_NONE;
            im_peer_desc towner = {.role = IM_ROLE_WINDOW, .state_flags = IM_PEER_STATE_ENABLED | IM_PEER_STATE_KEYBOARD_FOCUSABLE};
            CHECK(im_peer_tree_init(&ttree, alloc) == IM_PEER_OK);
            CHECK(im_peer_create(&ttree, IM_PEER_NONE, &towner, &troot) == IM_PEER_OK);
            CHECK(im_peer_set_focus(&ttree, troot) == IM_PEER_OK);
            im_popup_manager tmgr;
            im_popup_manager_init(&tmgr, alloc, 1024 * 1024, &ttree, troot);
            im_menu_flyout tf = {
                .manager = &tmgr,
                .options = {.alloc = alloc, .font = font, .max_width = D(180), .max_height = max_h,
                            .text_scale = 100, .palette = {.theme = IM_LIGHT},
                            .keyboard_open = true, .reduced_motion = true},
                .work = {0, 0, D(400), max_h},
                .source = titems, .count = 4
            };
            CHECK(im_menu_flyout_open(&tf, (im_rect){0, 0, D(40), D(24)}, 100));
            im_input_event down = {.kind = IM_INPUT_KEY_DOWN, .key = IM_VK_DOWN};
            CHECK(im_menu_flyout_input(&tf, &down, IM_ONE));
            im_menu *tm = &tf.levels[0]->menu;
            CHECK(tm->focus == 1 && im_menu_visible_row(tm, 1, NULL));
            CHECK(ttree.focused_peer == tm->rows[1].peer);
            im_input_event right = {.kind = IM_INPUT_KEY_DOWN, .key = IM_VK_RIGHT};
            CHECK(im_menu_flyout_input(&tf, &right, IM_ONE));
            CHECK(tf.depth == 2);
            im_menu_flyout_close(&tf);
            im_popup_manager_destroy(&tmgr);
            im_peer_tree_destroy(&ttree);
        }
    }

    /* Round 6 Finding 3: Fractional parent bounds round outward on the attachment axis so submenus never overlap. */
    for (int rtl = 0; rtl <= 1; ++rtl) {
        im_command fc = {0}, fsc = {0};
        bool fallow = true;
        im_command_init(&fc, alloc);
        im_command_init(&fsc, alloc);
        im_command_set_handlers(&fc, execute, &runs, permitted, &fallow);
        im_command_set_handlers(&fsc, execute, &runs, permitted, &fallow);
        CHECK(im_command_set_label(&fc, "Hi"));
        CHECK(im_command_set_label(&fsc, "Leaf"));
        im_menu_item leaf = {.kind = IM_MENU_COMMAND, .label = "Leaf"};
        im_menu_item fitems[2] = {
            {.kind = IM_MENU_COMMAND, .label = "Hi"},
            {.kind = IM_MENU_SUBMENU, .label = "Sub", .children = &leaf, .count = 1}
        };
        im_menu_binding fbinds[2] = {
            {.item = &fitems[0], .command = &fc, .parameter = &runs},
            {.item = &leaf, .command = &fsc, .parameter = &runs}
        };
        im_peer_tree ftree;
        im_peer_id froot = IM_PEER_NONE;
        im_peer_desc fowner = {.role = IM_ROLE_WINDOW, .state_flags = IM_PEER_STATE_ENABLED | IM_PEER_STATE_KEYBOARD_FOCUSABLE};
        CHECK(im_peer_tree_init(&ftree, alloc) == IM_PEER_OK);
        CHECK(im_peer_create(&ftree, IM_PEER_NONE, &fowner, &froot) == IM_PEER_OK);
        CHECK(im_peer_set_focus(&ftree, froot) == IM_PEER_OK);
        im_popup_manager fmgr;
        im_popup_manager_init(&fmgr, alloc, 1024 * 1024, &ftree, froot);
        im_menu_flyout ff = {
            .manager = &fmgr,
            .options = {.alloc = alloc, .font = font, .max_width = D(160) + IM_ONE / 2, .max_height = D(300),
                        .text_scale = 100, .rtl = rtl != 0, .palette = {.theme = IM_LIGHT},
                        .wrap_labels = true, .keyboard_open = true, .reduced_motion = true},
            .work = rtl ? (im_rect){-D(500), 0, 0, D(300)} : (im_rect){0, 0, D(600), D(300)},
            .source = fitems, .count = 2, .bindings = fbinds, .binding_count = 2
        };
        im_fixed ax = rtl ? -D(120) : D(180);
        CHECK(im_menu_flyout_open(&ff, (im_rect){ax, D(10), ax + D(40), D(34)}, 100));
        CHECK(im_menu_activate(&ff.levels[0]->menu, 1, true));
        CHECK(ff.depth == 2);
        CHECK(im_command_set_label(&fc, "Long label that saturates the fractional 160.5 DIP maximum menu width"));
        /* Round 10 Finding 5: Fractional child width matches child presenter peer bounds exactly. */
        CHECK(im_command_set_label(&fsc, "Long submenu label saturating the fractional 160.5 DIP maximum width"));
        CHECK(ff.depth == 2);
        im_rect pb = ff.levels[0]->bounds, cb = ff.levels[1]->bounds;
        CHECK((pb.right - pb.left) == D(160) + IM_ONE / 2);
        CHECK((cb.right - cb.left) == D(160) + IM_ONE / 2);
        im_peer_info cinfo = {0};
        CHECK(im_peer_get_info(&ftree, ff.levels[1]->menu.peer, &cinfo) == IM_PEER_OK);
        CHECK(cinfo.bounds.left == cb.left && cinfo.bounds.top == cb.top &&
              cinfo.bounds.right == cb.right && cinfo.bounds.bottom == cb.bottom);
        if (rtl) CHECK(pb.left == -D(160) - IM_ONE / 2);
        else CHECK((pb.right % IM_ONE) != 0);
        CHECK(rtl ? cb.right <= pb.left : cb.left >= pb.right);
        im_menu_flyout_close(&ff);
        im_popup_manager_destroy(&fmgr);
        im_peer_tree_destroy(&ftree);
        im_command_destroy(&fc);
        im_command_destroy(&fsc);
    }

    /* Round 8 Finding 1 & 2: Pointer focus / scrolled focus pushed offscreen clears, and margin-only hover cannot refocus. */
    for (int mode = 0; mode < 2; ++mode) {
        im_command r8c0 = {0}, r8c1 = {0};
        bool r8allow = true;
        int r8runs = 0, target_runs = 0;
        im_command_init(&r8c0, alloc);
        im_command_init(&r8c1, alloc);
        im_command_set_handlers(&r8c0, count_execute, &r8runs, permitted, &r8allow);
        im_command_set_handlers(&r8c1, count_execute, &target_runs, permitted, &r8allow);
        CHECK(im_command_set_label(&r8c0, "a"));
        CHECK(im_command_set_label(&r8c1, "Target"));
        im_menu_item r8items[4] = {
            {.kind = IM_MENU_COMMAND, .label = "a"},
            {.kind = IM_MENU_COMMAND, .label = "Target"},
            {.kind = IM_MENU_COMMAND, .label = "Row 2"},
            {.kind = IM_MENU_COMMAND, .label = "Row 3"}
        };
        im_menu_item r8grown[4] = {
            {.kind = IM_MENU_COMMAND, .label = "a\nb\nc\nd\ne"},
            r8items[1], r8items[2], r8items[3]
        };
        im_menu_options r8ref_o = {.alloc = alloc, .font = font, .max_width = D(180), .max_height = D(600),
                                   .text_scale = 100, .palette = {.theme = IM_LIGHT}, .wrap_labels = true};
        im_menu_layout r8l = {0};
        im_menu_row r8r[4] = {0};
        CHECK(im_menu_measure(&r8ref_o, r8grown, 4, &r8l, r8r));
        im_fixed vp_pad = r8l.height - (r8l.viewport.bottom - r8l.viewport.top);
        im_fixed row0_grown_h = r8r[0].bounds.bottom - r8r[0].bounds.top;
        /* Only 1 DIP of row 1's 2 DIP top margin overlaps visible_viewport after row 0 grows. */
        im_fixed max_h = vp_pad + row0_grown_h + D(16) + D(1);
        im_menu_binding r8binds[2] = {
            {.item = &r8items[0], .command = &r8c0, .parameter = &r8runs},
            {.item = &r8items[1], .command = &r8c1, .parameter = &target_runs}
        };
        im_peer_tree r8tree;
        im_peer_id r8root = IM_PEER_NONE;
        im_peer_desc r8owner = {.role = IM_ROLE_WINDOW, .state_flags = IM_PEER_STATE_ENABLED | IM_PEER_STATE_KEYBOARD_FOCUSABLE};
        CHECK(im_peer_tree_init(&r8tree, alloc) == IM_PEER_OK);
        CHECK(im_peer_create(&r8tree, IM_PEER_NONE, &r8owner, &r8root) == IM_PEER_OK);
        CHECK(im_peer_set_focus(&r8tree, r8root) == IM_PEER_OK);
        im_popup_manager r8mgr;
        im_popup_manager_init(&r8mgr, alloc, 1024 * 1024, &r8tree, r8root);
        im_menu_flyout r8f = {
            .manager = &r8mgr,
            .options = {.alloc = alloc, .font = font, .max_width = D(180), .max_height = max_h,
                        .text_scale = 100, .palette = {.theme = IM_LIGHT}, .wrap_labels = true,
                        .keyboard_open = mode != 0, .pointer_open = mode == 0, .reduced_motion = true},
            .work = {0, 0, D(400), max_h},
            .source = r8items, .count = 4, .bindings = r8binds, .binding_count = 2
        };
        CHECK(im_menu_flyout_open(&r8f, (im_rect){0, 0, D(40), D(24)}, 100));
        im_menu *r8m = &r8f.levels[0]->menu;
        if (mode == 0) {
            im_rect r1 = r8m->rows[1].bounds;
            im_input_event mv = {.kind = IM_INPUT_POINTER_MOVE, .device = IM_DEVICE_MOUSE,
                                 .dev_x = r8f.levels[0]->bounds.left + D(40),
                                 .dev_y = r8f.levels[0]->bounds.top + (r1.top + r1.bottom) / 2};
            CHECK(im_menu_flyout_input(&r8f, &mv, IM_ONE));
            CHECK(r8m->focus == 1 && !r8m->keyboard && r8tree.focused_peer == r8m->rows[1].peer);
        } else {
            im_input_event down = {.kind = IM_INPUT_KEY_DOWN, .key = IM_VK_DOWN};
            CHECK(im_menu_flyout_input(&r8f, &down, IM_ONE));
            CHECK(r8m->focus == 1);
            im_input_event wh = {.kind = IM_INPUT_POINTER_WHEEL,
                                 .dev_x = r8f.levels[0]->bounds.left + D(40),
                                 .dev_y = r8f.levels[0]->bounds.top + D(40),
                                 .wheel_dy = -10};
            CHECK(im_menu_flyout_input(&r8f, &wh, IM_ONE));
            CHECK(r8m->scrolled && r8m->offset > 0 && r8m->focus == 1);
        }
        im_fixed off_before = r8m->offset;
        CHECK(im_command_set_label(&r8c0, mode ? "a\nb\nc\nd\ne\nf" : "a\nb\nc\nd\ne"));
        CHECK(r8m->focus == SIZE_MAX && r8tree.focused_peer == r8m->peer);
        if (mode == 1) CHECK(r8m->offset == off_before);
        /* Round 8 Finding 2 & Round 9 Finding 3: Pointer leave then hovering the 1 DIP margin-only strip must not refocus row 1. */
        if (mode == 0) {
            im_input_event lv = {.kind = IM_INPUT_POINTER_LEAVE, .device = IM_DEVICE_MOUSE};
            (void)im_menu_flyout_input(&r8f, &lv, IM_ONE);
            im_fixed vis_bot = r8m->layout.viewport.bottom - D(16);
            im_input_event mv_margin = {.kind = IM_INPUT_POINTER_MOVE, .device = IM_DEVICE_MOUSE,
                                        .dev_x = r8f.levels[0]->bounds.left + D(40),
                                        .dev_y = r8f.levels[0]->bounds.top + vis_bot - IM_ONE / 2};
            (void)im_menu_flyout_input(&r8f, &mv_margin, IM_ONE);
            CHECK(r8m->hover == SIZE_MAX && r8m->focus == SIZE_MAX && r8tree.focused_peer == r8m->peer);
        }
        int r8keys[2] = {IM_VK_RETURN, IM_VK_SPACE};
        for (int ki = 0; ki < 2; ++ki) {
            im_input_event kd = {.kind = IM_INPUT_KEY_DOWN, .key = r8keys[ki]};
            im_input_event ku = {.kind = IM_INPUT_KEY_UP, .key = r8keys[ki]};
            (void)im_menu_flyout_input(&r8f, &kd, IM_ONE);
            (void)im_menu_flyout_input(&r8f, &ku, IM_ONE);
            CHECK(r8runs == 0 && target_runs == 0 && r8f.depth == 1 && r8m->open);
        }
        im_menu_flyout_close(&r8f);
        im_popup_manager_destroy(&r8mgr);
        im_peer_tree_destroy(&r8tree);
        im_command_destroy(&r8c0);
        im_command_destroy(&r8c1);
    }

    if (test_settle_pairs(font, alloc)) return 1;

    /* Finding 4: Exact allocation count sweep proving wrapped paragraph OOM is exercised with zero leaks. */
    wo.rtl = false;
    failures cnt_base = {0}, cnt_wrap = {0};
    im_allocator fa_base = {fault_alloc, fault_resize, fault_release, &cnt_base};
    im_allocator fa_wrap = {fault_alloc, fault_resize, fault_release, &cnt_wrap};
    im_menu_options ob = base;
    ob.alloc = fa_base;
    im_menu_options ow = wo;
    ow.alloc = fa_wrap;
    im_menu_layout tl0 = {0}, tl1 = {0};
    im_menu_row tr0[4] = {0}, tr1[4] = {0};
    CHECK(im_menu_measure(&ob, items, 4, &tl0, tr0) && !cnt_base.live);
    CHECK(im_menu_measure(&ow, items, 4, &tl1, tr1) && !cnt_wrap.live);
    CHECK(cnt_wrap.call > cnt_base.call);
    int wrap_oom_hits = 0;
    for (size_t k = 1; k <= cnt_wrap.call; ++k) {
        failures fault = {.fail_at = k};
        im_allocator fa = {fault_alloc, fault_resize, fault_release, &fault};
        im_menu_options fo = wo;
        fo.alloc = fa;
        im_menu_layout fl = {0};
        im_menu_row fr[4] = {0};
        bool ok = im_menu_measure(&fo, items, 4, &fl, fr);
        CHECK(!ok && !fault.live);
        if (k > cnt_base.call) ++wrap_oom_hits;
    }
    CHECK(wrap_oom_hits >= 1);
    {
        failures fault = {.fail_at = cnt_wrap.call + 1};
        im_allocator fa = {fault_alloc, fault_resize, fault_release, &fault};
        im_menu_options fo = wo;
        fo.alloc = fa;
        im_menu_layout fl = {0};
        im_menu_row fr[4] = {0};
        CHECK(im_menu_measure(&fo, items, 4, &fl, fr) && !fault.live);
    }
    return 0;
}

static int test_fallback_and_opening_focus(const im_font *font, im_allocator alloc) {
    const uint32_t calc_light = 0xfff9fbfd, calc_dark = 0xff2b323c;
    const uint32_t alt_light = 0xffd0e0f0, alt_dark = 0xff112233;
    const uint32_t sentinel = 0xff33aa55;

    /* 1. Zero-init and per-menu isolation. */
    im_menu_item single = {.label = "Copy", .hint = "Ctrl+C"};
    im_menu_row row_a, row_b, row_c;
    im_menu menu_a, menu_b, menu_c;
    im_menu_init(&menu_a);
    im_menu_init(&menu_b);
    im_menu_init(&menu_c);
    im_menu_options base = {.alloc = alloc, .font = font, .max_width = D(240), .max_height = D(200),
                            .text_scale = 100, .palette = {.theme = IM_LIGHT}};
    im_menu_options opt_calc = base;
    opt_calc.fallback_light = calc_light;
    opt_calc.fallback_dark = calc_dark;
    im_menu_options opt_alt = base;
    opt_alt.fallback_light = alt_light;
    opt_alt.fallback_dark = alt_dark;
    CHECK(im_menu_show(&menu_a, &base, &single, 1, &row_a, handle, NULL));
    CHECK(im_menu_show(&menu_b, &opt_calc, &single, 1, &row_b, handle, NULL));
    CHECK(im_menu_show(&menu_c, &opt_alt, &single, 1, &row_c, handle, NULL));
    const int w = 240, h = 120;
    uint32_t *pa = new_canvas(w, h, sentinel);
    uint32_t *pb = new_canvas(w, h, sentinel);
    uint32_t *pc = new_canvas(w, h, sentinel);
    CHECK(pa && pb && pc);
    im_surface sa = {.pixels = pa, .width = w, .height = h, .stride = w, .scale = IM_ONE, .palette = base.palette};
    im_surface sb = sa; sb.pixels = pb;
    im_surface sc = sa; sc.pixels = pc;
    CHECK(im_menu_draw(&menu_a, &sa, 0, 0, 0));
    CHECK(im_menu_draw(&menu_b, &sb, 0, 0, 0));
    CHECK(im_menu_draw(&menu_c, &sc, 0, 0, 0));
    /* Zero-init keeps the transparent theme brush so the sentinel shows through; custom menus paint their own colours. */
    CHECK((pa[2 * w + 12] & 0xffffffu) == (sentinel & 0xffffffu));
    CHECK((pb[2 * w + 12] & 0xffffffu) == (calc_light & 0xffffffu));
    CHECK((pc[2 * w + 12] & 0xffffffu) == (alt_light & 0xffffffu));
    free(pa); free(pb); free(pc);
    im_menu_close(&menu_a);
    im_menu_close(&menu_b);
    im_menu_close(&menu_c);

    /* 2. Scrolling menu: offset 0, midpoint and limit across light, dark, contrast, live_acrylic and zero-init fallback. */
    im_menu_item scroll_items[10];
    im_menu_row scroll_rows[10];
    const char *names[10] = {"One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten"};
    for (int i = 0; i < 10; ++i) scroll_items[i] = (im_menu_item){.label = names[i]};
    for (int mode = 0; mode < 5; ++mode) {
        im_menu_options so = opt_calc;
        so.max_height = D(110);
        uint32_t expected = calc_light;
        if (mode == 0) {
            so.palette.theme = IM_LIGHT;
            expected = calc_light;
        } else if (mode == 1) {
            so.palette.theme = IM_DARK;
            expected = calc_dark;
        } else if (mode == 2) {
            so.palette.theme = IM_CONTRAST;
            so.palette.slot[IM_SLOT_COLOR_WINDOW] = 0xff102030;
            so.palette.slot[IM_SLOT_COLOR_WINDOW_TEXT] = 0xffffffff;
            so.palette.slot[IM_SLOT_COLOR_HIGHLIGHT] = 0xffffff00;
            expected = 0xff102030; /* IM_CONTRAST preserves theme brush (IM_SLOT_COLOR_WINDOW) */
        } else if (mode == 3) {
            so.palette.theme = IM_DARK;
            so.live_acrylic = true;
            expected = sentinel; /* live acrylic keeps presenter transparent */
        } else {
            so.palette.theme = IM_LIGHT;
            so.fallback_light = 0;
            so.fallback_dark = 0;
            expected = sentinel; /* zero-init keeps transparent theme brush */
        }
        im_menu sm;
        im_menu_init(&sm);
        CHECK(im_menu_show(&sm, &so, scroll_items, 10, scroll_rows, handle, NULL));
        CHECK(sm.layout.extent > sm.layout.height);
        im_fixed max_off = sm.layout.extent - sm.layout.height;
        int mw = sm.layout.width / IM_ONE;
        int mh = sm.layout.height / IM_ONE;
        int vy0 = sm.layout.viewport.top / IM_ONE;
        int vy1 = sm.layout.viewport.bottom / IM_ONE;
        /* For transparent modes (live_acrylic / zero-init), keep edge samples left of row text (x < 16). */
        bool transparent = (mode == 3 || mode == 4);
        int edge_x0 = transparent ? 2 : 6;
        int edge_x1 = transparent ? 12 : 24;
        for (int pos = 0; pos < 3; ++pos) {
            sm.offset = pos == 0 ? 0 : pos == 1 ? max_off / 2 : max_off;
            uint32_t *px = new_canvas(w, 160, sentinel);
            CHECK(px);
            im_surface surf = {.pixels = px, .width = w, .height = 160, .stride = w, .scale = IM_ONE, .palette = so.palette};
            CHECK(im_menu_draw(&sm, &surf, 0, 0, 0));
            if (sm.offset > 0)
                CHECK(all_equal_pixel(px, w, edge_x0, vy0 + 4, edge_x1, vy0 + 12, expected));
            CHECK(all_equal_pixel(px, w, 2, mh / 2 - 4, 5, mh / 2 + 4, expected));
            if (sm.offset < max_off)
                CHECK(all_equal_pixel(px, w, edge_x0, vy1 - 12, edge_x1, vy1 - 4, expected));
            CHECK((px[(mh / 2) * w + (mw - 6)] & 0xffffffu) == (expected & 0xffffffu));
            free(px);
        }
        im_menu_close(&sm);
    }

    /* 2b. Scrolling reveal reserves the 1 DIP focus protrusion in both scroll directions. */
    {
        im_menu_options so = opt_calc;
        so.max_height = D(110);
        so.palette.theme = IM_LIGHT;
        im_menu sm;
        im_menu_init(&sm);
        CHECK(im_menu_show(&sm, &so, scroll_items, 10, scroll_rows, handle, NULL));
        im_fixed max_off = sm.layout.extent - sm.layout.height;
        im_input_event down = {.kind = IM_INPUT_KEY_DOWN, .key = IM_VK_DOWN};
        for (int step = 0; step < 10 && !sm.offset; ++step) CHECK(im_menu_input(&sm, &down, IM_ONE));
        CHECK(sm.offset > 0 && sm.offset < max_off);
        int vy0 = sm.layout.viewport.top / IM_ONE;
        int vy1 = sm.layout.viewport.bottom / IM_ONE;
        int rb_bot = (sm.rows[sm.focus].bounds.bottom - sm.offset) / IM_ONE;
        CHECK(rb_bot + 1 <= vy1 - 16);
        uint32_t *on = new_canvas(w, 160, sentinel);
        uint32_t *off = new_canvas(w, 160, sentinel);
        CHECK(on && off);
        im_surface s = {.pixels = on, .width = w, .height = 160, .stride = w, .scale = IM_ONE, .palette = so.palette};
        CHECK(im_menu_draw(&sm, &s, 0, 0, 0));
        sm.keyboard = false;
        s.pixels = off;
        CHECK(im_menu_draw(&sm, &s, 0, 0, 0));
        int mx = sm.layout.width / (2 * IM_ONE);
        CHECK(has_diff_pixel(off, on, w, mx - 8, rb_bot, mx + 8, rb_bot + 1));
        sm.keyboard = true;
        for (int step = 0; step < 10 && sm.offset < max_off; ++step) CHECK(im_menu_input(&sm, &down, IM_ONE));
        CHECK(sm.offset == max_off);
        im_input_event up = {.kind = IM_INPUT_KEY_DOWN, .key = IM_VK_UP};
        for (int step = 0; step < 10 && sm.offset == max_off; ++step) CHECK(im_menu_input(&sm, &up, IM_ONE));
        CHECK(sm.offset > 0 && sm.offset < max_off);
        int rb_top = (sm.rows[sm.focus].bounds.top - sm.offset) / IM_ONE;
        CHECK(rb_top - 1 >= vy0 + 16);
        memset(on, 0, (size_t)w * 160 * sizeof(uint32_t));
        memset(off, 0, (size_t)w * 160 * sizeof(uint32_t));
        s.pixels = on;
        CHECK(im_menu_draw(&sm, &s, 0, 0, 0));
        sm.keyboard = false;
        s.pixels = off;
        CHECK(im_menu_draw(&sm, &s, 0, 0, 0));
        CHECK(has_diff_pixel(off, on, w, mx - 8, rb_top - 1, mx + 8, rb_top));
        free(on); free(off);
        im_menu_close(&sm);
    }

    /* 3. Flyout + mock im_host transparency toggle. */
    im_host mock_host = {.version = IM_HOST_VERSION, .size = sizeof(im_host), .transparency_enabled = mock_transparency};
    im_popup_manager mgr;
    im_popup_manager_init(&mgr, alloc, 1024 * 1024, NULL, IM_PEER_NONE);
    im_popup_mgr_set_host(&mgr, &mock_host);
    for (int light = 0; light <= 1; ++light) {
        im_palette pal = {.theme = light ? IM_LIGHT : IM_DARK};
        im_menu_options fo = {.alloc = alloc, .font = font, .palette = pal,
                              .max_width = D(220), .max_height = D(160), .text_scale = 100,
                              .fallback_light = calc_light, .fallback_dark = calc_dark, .reduced_motion = true};
        im_menu_flyout f = {.manager = &mgr, .options = fo, .work = {0, 0, D(320), D(240)},
                            .source = &single, .count = 1, .fallback = handle};
        mock_trans_enabled = false;
        CHECK(im_menu_flyout_open(&f, (im_rect){D(10), D(10), D(10), D(10)}, 100));
        im_rect fb = f.levels[0]->bounds;
        int fx = fb.left / IM_ONE, fy = fb.top / IM_ONE;
        uint32_t *p_off = new_canvas(320, 240, sentinel);
        CHECK(p_off);
        im_surface s_off = {.pixels = p_off, .width = 320, .height = 240, .stride = 320, .scale = IM_ONE, .palette = pal};
        CHECK(im_popup_manager_paint(&mgr, &s_off, f.work, 100));
        CHECK((p_off[(fy + 2) * 320 + (fx + 12)] & 0xffffffu) == ((light ? calc_light : calc_dark) & 0xffffffu));
        mock_trans_enabled = true;
        uint32_t *p_on = new_canvas(320, 240, sentinel);
        CHECK(p_on);
        im_surface s_on = s_off; s_on.pixels = p_on;
        CHECK(im_popup_manager_paint(&mgr, &s_on, f.work, 100));
        /* With transparency on, live acrylic tint blends over sentinel instead of painting solid fallback. */
        CHECK((p_on[(fy + 2) * 320 + (fx + 12)] & 0xffffffu) != ((light ? calc_light : calc_dark) & 0xffffffu));
        CHECK((p_on[(fy + 2) * 320 + (fx + 12)] & 0xffffffu) != (sentinel & 0xffffffu));
        free(p_off); free(p_on);
        im_menu_flyout_close(&f);
    }
    im_popup_manager_destroy(&mgr);

    /* 4. Initial keyboard focus visual: VK_APPS, Shift+F10, 100%/200% scale, disabled skip, pointer open, theme switch. */
    im_menu_item pair[2] = {{.label = "Copy", .hint = "Ctrl+C"}, {.label = "Paste", .hint = "Ctrl+V"}};
    for (int scale_pct = 1; scale_pct <= 2; ++scale_pct) {
        im_fixed sc = D(scale_pct);
        int cw = 320 * scale_pct, ch = 200 * scale_pct;
        for (int light = 0; light <= 1; ++light) {
            im_palette pal = {.theme = light ? IM_LIGHT : IM_DARK};
            im_menu_options fo = {.alloc = alloc, .font = font, .palette = pal,
                                  .max_width = D(240), .max_height = D(160), .text_scale = 100,
                                  .fallback_light = calc_light, .fallback_dark = calc_dark, .reduced_motion = true};
            im_popup_manager fm;
            im_popup_manager_init(&fm, alloc, 1024 * 1024, NULL, IM_PEER_NONE);
            im_menu_flyout f = {.manager = &fm, .options = fo, .work = {0, 0, D(320), D(200)},
                                .source = pair, .count = 2, .fallback = handle};
            im_menu_context ctx;
            im_menu_context_init(&ctx, &f, (im_rect){D(40), D(20), D(40), D(20)});

            /* Pointer opening (right click) must keep keyboard=false and draw no focus ring. */
            im_input_event rdown = {.kind = IM_INPUT_SECONDARY_DOWN, .device = IM_DEVICE_MOUSE,
                                    .dev_x = 40 * sc, .dev_y = 20 * sc, .timestamp_ms = 10};
            im_input_event rup = rdown; rup.kind = IM_INPUT_SECONDARY_UP; rup.timestamp_ms = 20;
            CHECK(im_menu_context_input(&ctx, &rdown, sc) && im_menu_context_input(&ctx, &rup, sc));
            CHECK(f.depth == 1 && !f.levels[0]->menu.keyboard && f.levels[0]->menu.focus == 0);
            uint32_t *ptr_px = new_canvas(cw, ch, sentinel);
            CHECK(ptr_px);
            im_surface ps = {.pixels = ptr_px, .width = cw, .height = ch, .stride = cw, .scale = sc, .palette = pal};
            int ox = 20 * scale_pct, oy = 20 * scale_pct;
            CHECK(im_menu_draw(&f.levels[0]->menu, &ps, D(20), D(20), 20));
            im_menu_flyout_close(&f);

            /* Keyboard opening via VK_APPS (0x5d) and Shift+F10 (0x79) before any arrow key. */
            for (int which = 0; which < 2; ++which) {
                im_input_event k = {.kind = IM_INPUT_KEY_DOWN,
                                    .key = which ? 0x79 : 0x5d,
                                    .mods = which ? IM_INPUT_MOD_SHIFT : 0, .timestamp_ms = 30};
                CHECK(im_menu_context_input(&ctx, &k, sc));
                CHECK(f.depth == 1 && f.levels[0]->menu.keyboard && f.levels[0]->menu.focus == 0);
                uint32_t *kbd_px = new_canvas(cw, ch, sentinel);
                CHECK(kbd_px);
                im_surface ks = ps; ks.pixels = kbd_px;
                CHECK(im_menu_draw(&f.levels[0]->menu, &ks, D(20), D(20), 30));
                int mw = (f.levels[0]->menu.layout.width * scale_pct) / IM_ONE;
                int mh = (f.levels[0]->menu.layout.height * scale_pct) / IM_ONE;
                im_rect rb = f.levels[0]->menu.rows[0].bounds;
                int ry0 = oy + (rb.top * scale_pct) / IM_ONE;
                int ry1 = oy + (rb.bottom * scale_pct) / IM_ONE;
                int rmid_y = (ry0 + ry1) / 2;
                int rmid_x = ox + mw / 2;
                /* Focus ring sits inside the 1 DIP border on all four sides (2..4 DIP from outer edges). */
                int pad_in = 1 * scale_pct;
                int pad_out = 5 * scale_pct;
                CHECK(has_diff_pixel(ptr_px, kbd_px, cw, rmid_x - 8 * scale_pct, ry0 - 1 * scale_pct, rmid_x + 8 * scale_pct, ry0 + 3 * scale_pct)); /* top */
                CHECK(has_diff_pixel(ptr_px, kbd_px, cw, rmid_x - 8 * scale_pct, ry1 - 3 * scale_pct, rmid_x + 8 * scale_pct, ry1 + 2 * scale_pct)); /* bottom */
                CHECK(has_diff_pixel(ptr_px, kbd_px, cw, ox + pad_in, rmid_y - 4 * scale_pct, ox + pad_out, rmid_y + 4 * scale_pct)); /* left */
                CHECK(has_diff_pixel(ptr_px, kbd_px, cw, ox + mw - pad_out, rmid_y - 4 * scale_pct, ox + mw - pad_in, rmid_y + 4 * scale_pct)); /* right */
                /* Zero pixels leak outside the menu outer bounds. */
                CHECK(all_equal_pixel(kbd_px, cw, 0, 0, cw, oy, sentinel));
                CHECK(all_equal_pixel(kbd_px, cw, 0, oy + mh, cw, ch, sentinel));
                CHECK(all_equal_pixel(kbd_px, cw, 0, oy, ox, oy + mh, sentinel));
                CHECK(all_equal_pixel(kbd_px, cw, ox + mw, oy, cw, oy + mh, sentinel));
                free(kbd_px);
                im_menu_flyout_close(&f);
            }
            free(ptr_px);

            /* Touch hold opening keeps keyboard=false. */
            im_input_event tdown = {.kind = IM_INPUT_POINTER_DOWN, .device = IM_DEVICE_TOUCH, .pointer_id = 9,
                                    .dev_x = 40 * sc, .dev_y = 20 * sc, .timestamp_ms = 100};
            (void)im_menu_context_input(&ctx, &tdown, sc);
            CHECK(!f.depth && im_menu_context_frame(&ctx, 650));
            CHECK(f.depth == 1 && !f.levels[0]->menu.keyboard);
            im_menu_flyout_close(&f);
            im_popup_manager_destroy(&fm);
        }
    }

    /* Disabled first item skipped on keyboard open; ring around row 1, not row 0. */
    im_menu_item skip_items[2] = {{.label = "Disabled", .disabled = true}, {.label = "Enabled"}};
    im_popup_manager smgr;
    im_popup_manager_init(&smgr, alloc, 1024 * 1024, NULL, IM_PEER_NONE);
    im_menu_options sf = {.alloc = alloc, .font = font, .palette = {.theme = IM_LIGHT},
                          .max_width = D(220), .max_height = D(160), .text_scale = 100,
                          .fallback_light = calc_light, .fallback_dark = calc_dark, .reduced_motion = true};
    im_menu_flyout skip_f = {.manager = &smgr, .options = sf, .work = {0, 0, D(320), D(200)},
                             .source = skip_items, .count = 2, .fallback = handle};
    im_menu_context sctx;
    im_menu_context_init(&sctx, &skip_f, (im_rect){D(20), D(20), D(20), D(20)});
    im_input_event apps = {.kind = IM_INPUT_KEY_DOWN, .key = 0x5d, .timestamp_ms = 10};
    CHECK(im_menu_context_input(&sctx, &apps, IM_ONE));
    CHECK(skip_f.depth == 1 && skip_f.levels[0]->menu.keyboard && skip_f.levels[0]->menu.focus == 1);
    uint32_t *sp_on = new_canvas(240, 120, sentinel);
    uint32_t *sp_off = new_canvas(240, 120, sentinel);
    CHECK(sp_on && sp_off);
    im_surface sps = {.pixels = sp_on, .width = 240, .height = 120, .stride = 240, .scale = IM_ONE, .palette = sf.palette};
    CHECK(im_menu_draw(&skip_f.levels[0]->menu, &sps, 0, 0, 10));
    skip_f.levels[0]->menu.keyboard = false;
    sps.pixels = sp_off;
    CHECK(im_menu_draw(&skip_f.levels[0]->menu, &sps, 0, 0, 10));
    int r0_mid = (skip_f.levels[0]->menu.rows[0].bounds.top + skip_f.levels[0]->menu.rows[0].bounds.bottom) / (2 * IM_ONE);
    int r1_mid = (skip_f.levels[0]->menu.rows[1].bounds.top + skip_f.levels[0]->menu.rows[1].bounds.bottom) / (2 * IM_ONE);
    CHECK(!has_diff_pixel(sp_off, sp_on, 240, 1, r0_mid - 2, 5, r0_mid + 2));
    CHECK(has_diff_pixel(sp_off, sp_on, 240, 1, r1_mid - 2, 5, r1_mid + 2));
    free(sp_on); free(sp_off);
    im_menu_flyout_close(&skip_f);
    im_popup_manager_destroy(&smgr);

    /* Split menu item keyboard focus surrounds only its primary button, in both LTR and RTL. */
    im_menu_item split_child = {.label = "Sub"};
    im_menu_item split_item = {.label = "Action", .kind = IM_MENU_SPLIT, .children = &split_child, .count = 1};
    for (int rtl = 0; rtl <= 1; ++rtl) {
        im_popup_manager spm;
        im_popup_manager_init(&spm, alloc, 1024 * 1024, NULL, IM_PEER_NONE);
        im_menu_options spo = opt_calc;
        spo.rtl = rtl != 0;
        spo.reduced_motion = true;
        im_menu_flyout spf = {.manager = &spm, .options = spo, .work = {0, 0, D(320), D(200)},
                              .source = &split_item, .count = 1, .fallback = handle};
        im_menu_context spctx;
        im_menu_context_init(&spctx, &spf, (im_rect){D(20), D(20), D(20), D(20)});
        im_input_event apps_s = {.kind = IM_INPUT_KEY_DOWN, .key = 0x5d, .timestamp_ms = 10};
        CHECK(im_menu_context_input(&spctx, &apps_s, IM_ONE));
        CHECK(spf.depth == 1 && spf.levels[0]->menu.keyboard && spf.levels[0]->menu.focus == 0);
        uint32_t *sp_on = new_canvas(240, 120, sentinel);
        uint32_t *sp_off = new_canvas(240, 120, sentinel);
        CHECK(sp_on && sp_off);
        im_surface ss = {.pixels = sp_on, .width = 240, .height = 120, .stride = 240, .scale = IM_ONE, .palette = spo.palette};
        CHECK(im_menu_draw(&spf.levels[0]->menu, &ss, 0, 0, 10));
        spf.levels[0]->menu.keyboard = false;
        ss.pixels = sp_off;
        CHECK(im_menu_draw(&spf.levels[0]->menu, &ss, 0, 0, 10));
        im_rect pr = spf.levels[0]->menu.rows[0].primary;
        im_rect sec = spf.levels[0]->menu.rows[0].secondary;
        int pl = pr.left / IM_ONE, pright = pr.right / IM_ONE;
        int pmid_y = (pr.top + pr.bottom) / (2 * IM_ONE);
        int pmid_x = (pl + pright) / 2;
        CHECK(has_diff_pixel(sp_off, sp_on, 240, pmid_x - 6, pr.top / IM_ONE - 3, pmid_x + 6, pr.top / IM_ONE));
        CHECK(has_diff_pixel(sp_off, sp_on, 240, pmid_x - 6, pr.bottom / IM_ONE, pmid_x + 6, pr.bottom / IM_ONE + 3));
        CHECK(has_diff_pixel(sp_off, sp_on, 240, pl - 3, pmid_y - 4, pl, pmid_y + 4));
        CHECK(has_diff_pixel(sp_off, sp_on, 240, pright, pmid_y - 4, pright + 3, pmid_y + 4));
        /* Far side of the secondary button must have no focus ring pixels. */
        int sx0 = rtl ? sec.left / IM_ONE - 3 : sec.right / IM_ONE;
        int sx1 = rtl ? sec.left / IM_ONE + 6 : sec.right / IM_ONE + 3;
        CHECK(!has_diff_pixel(sp_off, sp_on, 240, sx0, pmid_y - 4, sx1, pmid_y + 4));
        free(sp_on); free(sp_off);
        im_menu_flyout_close(&spf);
        im_popup_manager_destroy(&spm);
    }

    /* Theme transitions (light -> dark -> contrast -> light) retain selection on an open menu and restore after disabling. */
    im_menu_item theme_items[4] = {{.label = "One"}, {.label = "Two"}, {.label = "Three"}, {.label = "Four"}};
    im_menu_row trow[4];
    im_menu tm;
    im_menu_init(&tm);
    im_menu_options to = opt_calc;
    to.palette.theme = IM_LIGHT;
    CHECK(im_menu_show(&tm, &to, theme_items, 4, trow, handle, NULL));
    im_input_event kdown = {.kind = IM_INPUT_KEY_DOWN, .key = IM_VK_DOWN};
    CHECK(im_menu_input(&tm, &kdown, IM_ONE) && im_menu_input(&tm, &kdown, IM_ONE));
    CHECK(tm.focus == 2);
    for (int t = 0; t < 4; ++t) {
        tm.options.palette.theme = (t == 1) ? IM_DARK : (t == 2) ? IM_CONTRAST : IM_LIGHT;
        if (t == 2) {
            tm.options.palette.slot[IM_SLOT_COLOR_WINDOW] = 0xff050505;
            tm.options.palette.slot[IM_SLOT_COLOR_WINDOW_TEXT] = 0xffffffff;
            tm.options.palette.slot[IM_SLOT_COLOR_HIGHLIGHT] = 0xffffff00;
        }
        CHECK(im_menu_restore_selection(&tm) && tm.focus == 2);
        uint32_t *tpx = new_canvas(240, 180, sentinel);
        CHECK(tpx);
        im_surface ts = {.pixels = tpx, .width = 240, .height = 180, .stride = 240, .scale = IM_ONE, .palette = tm.options.palette};
        CHECK(im_menu_draw(&tm, &ts, 0, 0, 0));
        uint32_t want = (t == 1) ? calc_dark : (t == 2) ? 0xff050505 : calc_light;
        CHECK((tpx[2 * 240 + 12] & 0xffffffu) == (want & 0xffffffu));
        free(tpx);
    }
    theme_items[2].disabled = true;
    CHECK(im_menu_restore_selection(&tm) && tm.focus == 3);
    im_menu_close(&tm);
    return 0;
}

/* An allocator that refuses all from now on. */
static bool refuse;
static void *maybe(void *ctx, size_t size) { (void)ctx; return refuse ? NULL : malloc(size); }
static void *maybe_more(void *ctx, void *p, size_t old, size_t size) { (void)ctx; (void)old; return refuse ? NULL : realloc(p,size); }

/* A menu on the heap, whose handler refuses the focus or ends the menu, and a listener that ends it as its rows go back to their places.
   Its memory is overwritten before it goes, so that a read of it afterwards does not look like the menu that it was. */
enum { BRIEF = 70 };
typedef struct brief {
    im_menu menu;
    im_menu_row rows[BRIEF];
    im_menu_item items[BRIEF];
    bool refuses, relabels, unforced, ends_on_way_back, ends_on_collapse;
} brief;
static brief *brief_one;
static int brief_ends;
static void end_brief(void) {
    brief *b=brief_one;
    if (!b) return;
    brief_one=NULL;
    brief_ends++;
    im_menu_close(&b->menu);
    memset(b,0xDD,sizeof *b);
    free(b);
}
static bool brief_acts(im_menu *menu, im_menu_action action, size_t index, void *ctx) {
    static char name[400];
    brief *b=ctx;
    (void)menu; (void)index;
    if (action==IM_MENU_COLLAPSE && b->ends_on_collapse) { end_brief(); return true; }
    if (action!=IM_MENU_FOCUS || !b->refuses) return true;
    if (b->relabels) {
        memset(name,'r',sizeof name-1);
        b->items[BRIEF/2].label=name;
        refuse=!b->unforced;
    }
    b->refuses=false;
    b->ends_on_way_back=!b->relabels;
    return false;
}
static void brief_hears(im_peer_tree *tree, const im_peer_event *e, void *ctx) {
    (void)tree; (void)ctx;
    if (brief_one && brief_one->ends_on_way_back && e->kind==IM_PEER_EVENT_PROPERTY_CHANGED && e->property==IM_PEER_PROP_BOUNDING_RECT) end_brief();
}
static bool new_brief(const im_menu_options *o, im_peer_tree *tree, im_peer_id *root) {
    brief *b=brief_one=calloc(1,sizeof *b);
    if (!b) return false;
    im_menu_init(&b->menu);
    static const im_menu_item below={.label="Below"};
    for (size_t i=0; i<BRIEF; ++i) b->items[i]=(im_menu_item){.label="Row"};
    b->items[0]=(im_menu_item){.kind=IM_MENU_SUBMENU,.label="More",.children=&below,.count=1};
    return im_menu_show(&b->menu,o,b->items,BRIEF,b->rows,brief_acts,b) && im_menu_create_peer(&b->menu,tree,IM_PEER_NONE,root)==IM_PEER_OK;
}
static int check_menu_that_ends_in_between(im_menu_options o) {
    im_peer_tree tree;
    im_peer_id root;
    im_peer_info info;
    uint64_t listener;
    im_input_event end={.kind=IM_INPUT_KEY_DOWN,.key=0x23};
    CHECK(im_peer_tree_init(&tree,(im_allocator){maybe,maybe_more,release,NULL})==IM_PEER_OK && im_peer_add_listener(&tree,brief_hears,NULL,&listener)==IM_PEER_OK);
    /* The focus is refused, and a listener ends the menu while the rows go back. */
    CHECK(new_brief(&o,&tree,&root));
    brief_one->refuses=true;
    brief_ends=0;
    CHECK(!im_menu_input(&brief_one->menu,&end,IM_ONE) && brief_ends==1 && !im_peer_is_alive(&tree,root));
    /* The handler ends the whole menu as a client closes a row of it. */
    CHECK(new_brief(&o,&tree,&root));
    CHECK(im_peer_expand(&tree,brief_one->rows[0].peer)==IM_PEER_OK && brief_one->menu.expanded==0);
    brief_one->ends_on_collapse=true;
    CHECK(im_peer_collapse(&tree,brief_one->rows[0].peer)==IM_PEER_OK && brief_ends==2 && !im_peer_is_alive(&tree,root));
    /* The handler refuses and leaves a label that finds no memory: the rows go back all the same. */
    CHECK(new_brief(&o,&tree,&root));
    brief *b=brief_one;
    b->refuses=b->relabels=true;
    CHECK(!im_menu_input(&b->menu,&end,IM_ONE) && refuse && b->menu.offset==0);
    CHECK(im_peer_get_info(&tree,b->rows[1].peer,&info)==IM_PEER_OK && !(info.state_flags&IM_PEER_STATE_OFFSCREEN));
    CHECK(im_peer_get_info(&tree,b->rows[BRIEF-1].peer,&info)==IM_PEER_OK && (info.state_flags&IM_PEER_STATE_OFFSCREEN));
    /* A wheel that found no memory did not scroll, so a focused row that goes away gives the focus to the next one. */
    im_input_event wheel={.kind=IM_INPUT_POINTER_WHEEL,.wheel_dy=-120};
    const size_t had=b->menu.focus;
    CHECK(had==0 && !im_menu_input(&b->menu,&wheel,IM_ONE) && b->menu.offset==0 && !b->menu.scrolled);
    b->menu.edge=1;
    b->menu.due=0;
    CHECK(!im_menu_tick(&b->menu,b->menu.generation,100) && b->menu.offset==0 && !b->menu.scrolled);
    refuse=false;
    b->items[0].disabled=true;
    CHECK(im_menu_restore_selection(&b->menu) && b->menu.focus==1);
    /* With memory the new label is told as well, though the focus was refused. */
    b->items[BRIEF/2].label="Row";
    b->refuses=b->relabels=true;
    b->unforced=true;
    CHECK(im_menu_sync_peers(&b->menu,0,0)==IM_PEER_OK && !im_menu_input(&b->menu,&end,IM_ONE) && b->menu.offset==0);
    char heard[8]={0};
    CHECK(im_peer_compute_name(&tree,b->rows[BRIEF/2].peer,heard,sizeof heard,NULL)==IM_PEER_OK && !strcmp(heard,"rrrrrrr"));
    end_brief();
    im_peer_tree_destroy(&tree);
    return 0;
}

/* What the program changes in an open menu reaches its peers as a whole, or not at all. */
static int check_peers_of_changed_rows(im_menu_options o) {
    enum { MANY = 70 };
    static im_menu_item many[MANY];
    static im_menu_row rows[MANY];
    static im_peer_info was[MANY];
    im_peer_tree tree;
    im_peer_id root;
    im_peer_info info;
    im_menu m;
    im_menu_init(&m);
    for (size_t i=0; i<MANY; ++i) many[i]=(im_menu_item){.label="Row"};
    CHECK(im_peer_tree_init(&tree,(im_allocator){maybe,maybe_more,release,NULL})==IM_PEER_OK);
    CHECK(im_menu_show(&m,&o,many,MANY,rows,handle,NULL));
    CHECK(im_menu_create_peer(&m,&tree,IM_PEER_NONE,&root)==IM_PEER_OK && tree.live_count>64);
    /* A row has nothing below it, so that a menu goes to its end and back without memory, however large the tree is. */
    refuse=true;
    im_input_event end={.kind=IM_INPUT_KEY_DOWN,.key=0x23}, home={.kind=IM_INPUT_KEY_DOWN,.key=0x24};
    CHECK(im_menu_input(&m,&end,IM_ONE) && m.focus==MANY-1 && m.offset>0);
    CHECK(im_peer_get_info(&tree,rows[MANY-1].peer,&info)==IM_PEER_OK && !(info.state_flags&IM_PEER_STATE_OFFSCREEN));
    CHECK(im_peer_get_info(&tree,rows[0].peer,&info)==IM_PEER_OK && (info.state_flags&IM_PEER_STATE_OFFSCREEN));
    CHECK(im_menu_input(&m,&home,IM_ONE) && m.focus==0 && m.offset==0);
    /* A name that finds no memory: no row has moved or changed, the last neither the first, and the menu stands where its peers are. */
    static char name[400];
    memset(name,'n',sizeof name-1);
    many[MANY/2].label=name;
    many[1].disabled=true;
    for (size_t i=0; i<MANY; ++i) CHECK(im_peer_get_info(&tree,rows[i].peer,&was[i])==IM_PEER_OK);
    CHECK(!im_menu_input(&m,&end,IM_ONE) || m.focus==0);
    CHECK(m.focus==0 && m.offset==0 && im_menu_sync_peers(&m,D(5),D(5))==IM_PEER_ERR_NO_MEMORY);
    for (size_t i=0; i<MANY; ++i) {
        CHECK(im_peer_get_info(&tree,rows[i].peer,&info)==IM_PEER_OK && info.state_flags==was[i].state_flags);
        CHECK(!memcmp(&info.bounds,&was[i].bounds,sizeof info.bounds));
    }
    im_input_event wheel={.kind=IM_INPUT_POINTER_WHEEL,.wheel_dy=-120};
    CHECK(!im_menu_input(&m,&wheel,IM_ONE) && m.offset==0);
    im_input_event below={.kind=IM_INPUT_POINTER_MOVE,.dev_x=D(20),.dev_y=m.layout.viewport.bottom-D(2),.timestamp_ms=1};
    CHECK(im_menu_input(&m,&below,IM_ONE) && m.edge==1 && !im_menu_tick(&m,m.generation,200) && m.offset==0);
    m.edge=0;
    refuse=false;
    CHECK(im_menu_input(&m,&end,IM_ONE) && m.focus==MANY-1);
    /* The long name is known now: told again it needs no memory. */
    refuse=true;
    CHECK(im_menu_sync_peers(&m,D(5),D(5))==IM_PEER_OK && im_menu_restore_selection(&m));
    refuse=false;
    CHECK(im_peer_get_info(&tree,rows[1].peer,&info)==IM_PEER_OK && !(info.state_flags&IM_PEER_STATE_ENABLED));
    CHECK(im_menu_input(&m,&home,IM_ONE) && m.focus==0);
    /* The row that has the focus is taken away and one beside it given back: the peer is enabled when the focus comes to it. */
    many[0].disabled=true;
    many[1].disabled=false;
    CHECK(im_menu_restore_selection(&m) && m.focus==1);
    CHECK(im_peer_get_info(&tree,rows[1].peer,&info)==IM_PEER_OK && (info.state_flags&IM_PEER_STATE_ENABLED));
    CHECK(im_peer_get_info(&tree,rows[0].peer,&info)==IM_PEER_OK && !(info.state_flags&IM_PEER_STATE_ENABLED));
    CHECK(im_peer_set_focus(&tree,rows[1].peer)==IM_PEER_OK);
    im_menu_close(&m);
    im_peer_tree_destroy(&tree);
    return 0;
}

int main(int argc, char **argv) {
    CHECK(argc == 2);
    CHECK(!strcmp(im_template_menu(),IM_MENU_TEMPLATE_KEY));
    CHECK(!strcmp(im_template_menu(),im_templates[IM_TEMPLATE_MENU_PRESENTER].key));
    FILE *file = fopen(argv[1],"rb");
    CHECK(file && !fseek(file,0,SEEK_END));
    long bytes = ftell(file);
    CHECK(bytes > 0 && !fseek(file,0,SEEK_SET));
    unsigned char *data = malloc((size_t)bytes);
    CHECK(data && fread(data,1,(size_t)bytes,file)==(size_t)bytes);
    fclose(file);
    im_font font;
    CHECK(im_font_init(&font,data,(size_t)bytes));
    im_menu_item child = {.label="Child"};
    im_menu_item items[] = {
        {.label="Open",.access_key='O',.hint="Ctrl+O",.icon=IM_ICON_CALCULATOR},
        {.label="Checked",.kind=IM_MENU_TOGGLE,.checked=true},
        {.label="More",.kind=IM_MENU_SPLIT,.children=&child,.count=1},
        {.kind=IM_MENU_SEPARATOR},
        {.label="Quit",.hint="Alt+F4"}
    };
    im_menu_options o = {.alloc={allocate,resize,release,NULL},.font=&font,
        .max_width=D(600),.max_height=D(120),.text_scale=100,.palette={.theme=IM_LIGHT}};
    im_menu_layout l;
    im_menu_row rows[5];
    im_menu_item single={.label="Open"};
    if (check_ground_and_opening(o)) return 1;
    if (check_peers_of_changed_rows(o)) return 1;
    if (check_menu_that_ends_in_between(o)) return 1;
    CHECK(im_menu_measure(&o,&single,1,&l,rows));
    CHECK(l.width==D(98) && l.viewport.right-l.viewport.left==D(96));
    CHECK(l.height==D(36) && rows[0].label.left==D(16) && rows[0].label.top==D(9));
    CHECK(rows[0].label.right>D(50) && rows[0].label.right<D(51));
    /* The shortcut uses the same Selawik face at caption size. The two
       separately rounded columns determine the mirrored label origin. */
    single.hint="Ctrl+O";
    o.rtl=true;
    CHECK(im_menu_measure(&o,&single,1,&l,rows));
    CHECK(l.width==D(127) && l.height==D(38));
    CHECK(rows[0].label.left>D(76) && rows[0].label.left<D(77) && rows[0].label.top==D(10));
    CHECK(rows[0].hint.top==D(13) && rows[0].hint.bottom-rows[0].hint.top==
          im_font_scale_units(&font,font.hhea_height,D(12)));
    single.hint=NULL;
    o.rtl=false;
    o.palette.theme=IM_CONTRAST;
    CHECK(im_menu_measure(&o,&single,1,&l,rows) && l.width==D(100));
    o.palette.theme=IM_LIGHT;
    single=(im_menu_item){.label="Open",.kind=IM_MENU_SUBMENU,.children=&child,.count=1};
    CHECK(im_menu_measure(&o,&single,1,&l,rows));
    im_fixed submenu_width=l.width;
    single.kind=IM_MENU_SPLIT;
    CHECK(im_menu_measure(&o,&single,1,&l,rows));
    CHECK(l.width==submenu_width && (rows[0].label.right+IM_ONE-1)/IM_ONE+24==rows[0].chevron.left/IM_ONE);
    im_menu_options hold=o;
    hold.touch=true;
    hold.max_width=D(208);
    CHECK(im_menu_measure(&hold,&single,1,&l,rows));
    CHECK(l.width==D(208) && l.height==D(44));
    CHECK(rows[0].bounds.right==l.viewport.right);
    im_menu_options fixed_minimum=hold;
    fixed_minimum.keep_touch_minimum=true;
    CHECK(im_menu_measure(&fixed_minimum,&single,1,&l,rows));
    CHECK(rows[0].bounds.right==D(241) && rows[0].secondary.left==D(199) && rows[0].secondary.right==D(237));
    im_menu held;
    im_menu_init(&held);
    for (int rtl=0;rtl<=1;++rtl) for (int width=190;width<=208;width+=18) {
        im_menu_options narrow=hold;
        narrow.rtl=rtl;
        narrow.max_width=D(width);
        CHECK(im_menu_show(&held,&narrow,&single,1,rows,handle,NULL));
        CHECK(rows[0].secondary.left>=held.layout.viewport.left && rows[0].secondary.right<=held.layout.viewport.right);
        CHECK(rows[0].chevron.left>=rows[0].secondary.left && rows[0].chevron.right<=rows[0].secondary.right);
        uint32_t pixels[208*44];
        for (size_t n=0;n<208*44;++n) pixels[n]=0xffffff;
        im_surface shot={.pixels=pixels,.width=width,.height=44,.stride=208,.scale=IM_ONE,.palette=hold.palette};
        CHECK(im_menu_draw(&held,&shot,0,0,0));
        int divider=rtl ? rows[0].secondary.right/IM_ONE : rows[0].secondary.left/IM_ONE-1;
        CHECK(pixels[22*208+divider]!=pixels[22*208+width/2]);
        for (int secondary=0;secondary<2;++secondary) {
            im_input_event tap={.device=IM_DEVICE_TOUCH,.kind=IM_INPUT_POINTER_DOWN,.pointer_id=4,
                .dev_x=secondary ? (rtl ? D(20) : D(width-20)) : D(width/2),.dev_y=D(20)};
            im_rect button=secondary ? rows[0].secondary : rows[0].primary;
            CHECK(tap.dev_x>=button.left && tap.dev_x<button.right);
            CHECK(im_menu_input(&held,&tap,IM_ONE) && held.captured && held.secondary==secondary);
            invoked=expanded=0;
            tap.kind=IM_INPUT_POINTER_UP;
            CHECK(im_menu_input(&held,&tap,IM_ONE));
            CHECK(expanded==(size_t)secondary && invoked==(size_t)!secondary);
        }
        invoked=expanded=0;
        im_menu_close(&held);
    }
    CHECK(im_menu_show(&held,&hold,&single,1,rows,handle,NULL));
    CHECK(held.focus==SIZE_MAX);
    for (int rtl=0; rtl<=1; ++rtl) {
        hold.rtl=rtl;
        if (rtl) CHECK(im_menu_show(&held,&hold,&single,1,rows,handle,NULL));
        for (int k=0;k<2;++k) {
            im_input_event tap={.device=IM_DEVICE_TOUCH,.kind=IM_INPUT_POINTER_DOWN,.pointer_id=4,
                .dev_x=rtl ? D(41)-1 : D(167),.dev_y=k ? D(42)-1 : D(2)};
            CHECK(im_menu_input(&held,&tap,IM_ONE) && held.captured && held.secondary);
            tap.kind=IM_INPUT_POINTER_CANCEL;
            CHECK(im_menu_input(&held,&tap,IM_ONE));
        }
        im_menu_close(&held);
    }
    hold.keep_touch_minimum=true;
    /* Switch from touch to a precise pointer with a fully or partly clipped split button. */
    for (int rtl=0;rtl<=1;++rtl) for (int width=190;width<=208;width+=18) {
        hold.rtl=rtl;
        hold.max_width=D(width);
        for (int pen=0;pen<2;++pen) {
            CHECK(im_menu_show(&held,&hold,&single,1,rows,handle,NULL));
            im_input_event point={.device=pen ? IM_DEVICE_PEN : IM_DEVICE_MOUSE,.pointer_id=5,
                .dev_x=rtl ? D(20) : D(width-20),.dev_y=D(20),.kind=IM_INPUT_POINTER_MOVE};
            im_input_event tap=point;
            tap.kind=IM_INPUT_POINTER_DOWN;
            tap.device=IM_DEVICE_TOUCH;
            CHECK(im_menu_input(&held,&tap,IM_ONE) && held.captured && !held.secondary);
            tap.kind=IM_INPUT_POINTER_CANCEL;
            CHECK(im_menu_input(&held,&tap,IM_ONE));
            /* Without a hover, a press still belongs to the painted primary button. */
            point.kind=IM_INPUT_POINTER_DOWN;
            CHECK(im_menu_input(&held,&point,IM_ONE) && held.captured && !held.secondary);
            point.kind=IM_INPUT_POINTER_CANCEL;
            CHECK(im_menu_input(&held,&point,IM_ONE));
            point.kind=IM_INPUT_POINTER_MOVE;
            CHECK(im_menu_input(&held,&point,IM_ONE) && held.hover==0 && held.secondary);
            CHECK(point.dev_x>=rows[0].secondary.left && point.dev_x<rows[0].secondary.right);
            CHECK(rows[0].chevron.left>=rows[0].secondary.left && rows[0].chevron.right<=rows[0].secondary.right);
            CHECK(rows[0].secondary.left>=held.layout.viewport.left && rows[0].secondary.right<=held.layout.viewport.right);
            uint32_t pixels[208*44];
            for (size_t n=0;n<208*44;++n) pixels[n]=0xffffff;
            im_surface shot={.pixels=pixels,.width=width,.height=44,.stride=208,.scale=IM_ONE,.palette=hold.palette};
            CHECK(im_menu_draw(&held,&shot,0,0,0));
            int divider=rtl ? rows[0].secondary.right/IM_ONE : rows[0].secondary.left/IM_ONE-1;
            int sample=rtl ? 10 : width-10;
            CHECK(pixels[22*208+divider]!=pixels[22*208+width/2]);
            CHECK(pixels[22*208+sample]!=pixels[22*208+width/2]);
            point.kind=IM_INPUT_POINTER_DOWN;
            CHECK(im_menu_input(&held,&point,IM_ONE) && held.captured && held.secondary);
            expanded=0;
            point.kind=IM_INPUT_POINTER_UP;
            CHECK(im_menu_input(&held,&point,IM_ONE) && expanded==1);
            point.dev_x=D(width/2);
            point.kind=IM_INPUT_POINTER_DOWN;
            CHECK(im_menu_input(&held,&point,IM_ONE) && held.captured && !held.secondary);
            point.kind=IM_INPUT_POINTER_CANCEL;
            CHECK(im_menu_input(&held,&point,IM_ONE));
            im_menu_close(&held);
        }
    }
    expanded=0;
    /* MenuFlyoutKeyPressProcess does not bind bare Home/End or typeahead. */
    im_menu_options native=o;
    native.winui_navigation=true;
    CHECK(im_menu_show(&held,&native,items,5,rows,handle,NULL));
    im_input_event bare={.kind=IM_INPUT_KEY_DOWN,.key=0x23};
    (void)im_menu_input(&held,&bare,IM_ONE);
    CHECK(held.focus==0);
    bare=(im_input_event){.kind=IM_INPUT_TEXT,.codepoint='q'};
    (void)im_menu_input(&held,&bare,IM_ONE);
    CHECK(held.focus==0);
    im_menu_close(&held);
    /* Zero-initialized callers keep their complete keyboard navigation. */
    CHECK(im_menu_show(&held,&o,items,5,rows,handle,NULL));
    bare=(im_input_event){.kind=IM_INPUT_KEY_DOWN,.key=0x23};
    CHECK(im_menu_input(&held,&bare,IM_ONE) && held.focus==4);
    bare.key=0x24;
    CHECK(im_menu_input(&held,&bare,IM_ONE) && held.focus==0);
    bare=(im_input_event){.kind=IM_INPUT_TEXT,.codepoint='q'};
    CHECK(im_menu_input(&held,&bare,IM_ONE) && held.focus==4);
    im_menu_close(&held);
    items[0].access_key=0xd800;
    CHECK(!im_menu_measure(&o,items,5,&l,rows));
    items[0].access_key=0x110000;
    CHECK(!im_menu_measure(&o,items,5,&l,rows));
    items[0].access_key='O';
    /* Eight arrays, four references per branch. Small shared models remain valid. */
    im_menu_item levels[8][4];
    for (size_t k=0; k<8; ++k)
        for (size_t j=0; j<4; ++j)
            levels[k][j]=(im_menu_item){.label="More",.kind=IM_MENU_SUBMENU,
                                        .children=k ? levels[k-1] : &child,.count=k ? 4 : 1};
    CHECK(im_menu_measure(&o,levels[2],4,&l,rows));
    CHECK(!im_menu_measure(&o,levels[7],4,&l,rows));
    CHECK(im_menu_measure(&o,items,5,&l,rows));
    CHECK(l.height==D(120) && l.extent>l.height && l.width<=D(600));
    CHECK(rows[0].label.left==rows[1].label.left && rows[1].label.left==rows[2].label.left);
    CHECK(rows[0].hint.left==rows[4].hint.left && rows[0].icon.left>rows[1].check.left);
    CHECK(rows[2].secondary.left==rows[2].primary.right && rows[2].secondary.right==rows[2].bounds.right-D(4));
    CHECK(rows[2].primary.left==rows[2].bounds.left+D(4) && rows[2].primary.top==rows[2].bounds.top+D(2));
    CHECK(rows[2].secondary.bottom==rows[2].bounds.bottom-D(2) && rows[2].secondary.right-rows[2].secondary.left==D(38));
    CHECK(rows[0].label.left>=rows[0].icon.right && rows[0].label.right<rows[0].hint.left);
    im_fixed left=rows[0].label.left, width=l.width, height=rows[0].bounds.bottom-rows[0].bounds.top;
    o.density=IM_MENU_STANDARD;
    CHECK(im_menu_measure(&o,items,5,&l,rows));
    im_fixed normal_height=rows[0].bounds.bottom-rows[0].bounds.top;
    o.density=IM_MENU_COMPACT;
    CHECK(im_menu_measure(&o,items,5,&l,rows));
    CHECK(normal_height==rows[0].bounds.bottom-rows[0].bounds.top+D(8));
    items[1].hint="Ctrl+O";
    CHECK(im_menu_measure(&o,items,5,&l,rows));
    /* The caption is centered inside the space remaining below its top margin. */
    CHECK(rows[0].hint.top-rows[0].label.top==D(3) && rows[1].hint.top-rows[1].label.top==D(1));
    items[1].hint=NULL;
    o.density=IM_MENU_STANDARD;
    o.rtl=true;
    CHECK(im_menu_measure(&o,items,5,&l,rows));
    CHECK(rows[0].label.right==width-left && rows[2].primary.left==rows[2].secondary.right);
    o.touch=true;
    CHECK(im_menu_measure(&o,items,5,&l,rows));
    CHECK(rows[2].secondary.right-rows[2].secondary.left>=D(40));
    CHECK(rows[2].bounds.bottom-rows[2].bounds.top>=D(40) && rows[0].bounds.bottom-rows[0].bounds.top>height);
    im_fixed unscaled=rows[0].label.bottom-rows[0].label.top;
    /* Above the 40 DIP touch floor, the two pinned paddings differ by 8 DIPs. */
    o.text_scale=200;
    CHECK(im_menu_measure(&o,items,5,&l,rows));
    im_fixed standard=rows[0].bounds.bottom-rows[0].bounds.top;
    o.density=IM_MENU_COMPACT;
    CHECK(im_menu_measure(&o,items,5,&l,rows) && rows[0].bounds.bottom-rows[0].bounds.top>=D(40));
    CHECK(rows[0].bounds.bottom-rows[0].bounds.top==standard-D(8));
    o.density=IM_MENU_STANDARD;
    o.text_scale=300;
    CHECK(im_menu_measure(&o,items,5,&l,rows) && l.width>width);
    CHECK(rows[0].label.bottom-rows[0].label.top>2*unscaled);
    im_menu menu;
    im_menu_init(&menu);
    items[1].disabled=true;
    o.rtl=false; o.touch=false; o.text_scale=100; o.density=IM_MENU_AUTO;
    CHECK(im_menu_show(&menu,&o,items,5,rows,handle,NULL));
    CHECK(menu.focus==0);
    uint32_t *canvas=calloc(800*500,sizeof(uint32_t));
    CHECK(canvas);
    im_surface surface={.pixels=canvas,.width=800,.height=500,.stride=800,.scale=IM_ONE,.palette=o.palette};
    /* A clipped label retains the wide rendering up to the right edge. */
    im_menu_item long_label={.label="WWWWWWWWWWWWWWWWWWWWWWWWWWWWWWW"};
    im_menu clipped={0};
    im_menu_row clip_row;
    im_menu_options constrained=o;
    uint32_t *wide=calloc(800*500,sizeof(uint32_t));
    CHECK(wide && im_menu_show(&clipped,&constrained,&long_label,1,&clip_row,handle,NULL));
    im_surface full=surface;
    full.pixels=wide;
    for (size_t k=0; k<800*500; ++k) wide[k]=canvas[k]=0xffffff;
    CHECK(im_menu_draw(&clipped,&full,0,0,0));
    im_menu_close(&clipped);
    constrained.max_width=D(120);
    CHECK(im_menu_show(&clipped,&constrained,&long_label,1,&clip_row,handle,NULL));
    CHECK(im_menu_draw(&clipped,&surface,0,0,0));
    size_t ink_pixels=0;
    for (int y=clip_row.label.top/IM_ONE; y<clip_row.label.bottom/IM_ONE; ++y) {
        size_t start=y*800+clip_row.label.left/IM_ONE;
        for (int x=0; x<(clip_row.label.right-clip_row.label.left)/IM_ONE; ++x)
            ink_pixels+=canvas[start+x]!=canvas[y*800+8];
        CHECK(!memcmp(canvas+start,wide+start,(clip_row.label.right-clip_row.label.left)/IM_ONE*sizeof(uint32_t)));
    }
    CHECK(ink_pixels>30);
    free(wide);
    im_menu_close(&clipped);
    memset(canvas,0,800*500*sizeof(uint32_t));
    im_rect backdrop={0,0,menu.layout.width,menu.layout.height};
    CHECK(im_material_draw(&surface,NULL,backdrop,(im_radii){0},IM_MATERIAL_ACRYLIC_BACKDROP,NULL,&o.palette,false,false));
    CHECK(im_menu_draw(&menu,&surface,0,0,0));
    CHECK(canvas[40*800+20]!=0 && !canvas[200*800+10]);
    im_fixed sample_y=rows[0].bounds.top+D(8);
    size_t sample=(sample_y/IM_ONE)*800+12;
    uint32_t idle=canvas[sample];
    im_input_event over={.kind=IM_INPUT_POINTER_MOVE,.dev_x=D(12),.dev_y=sample_y};
    CHECK(im_menu_input(&menu,&over,IM_ONE));
    CHECK(im_material_draw(&surface,NULL,backdrop,(im_radii){0},IM_MATERIAL_ACRYLIC_BACKDROP,NULL,&o.palette,false,false));
    CHECK(im_menu_draw(&menu,&surface,0,0,200) && canvas[sample]!=idle);
    over.kind=IM_INPUT_POINTER_LEAVE;
    CHECK(im_menu_input(&menu,&over,IM_ONE) && menu.hover==SIZE_MAX);
    CHECK(im_material_draw(&surface,NULL,backdrop,(im_radii){0},IM_MATERIAL_ACRYLIC_BACKDROP,NULL,&o.palette,false,false));
    CHECK(im_menu_draw(&menu,&surface,0,0,400) && canvas[sample]==idle);

    im_input_event key={.kind=IM_INPUT_KEY_DOWN,.key=IM_VK_DOWN};
    CHECK(im_menu_input(&menu,&key,IM_ONE) && menu.focus==2);
    key.key=IM_VK_RIGHT;
    CHECK(im_menu_input(&menu,&key,IM_ONE) && expanded==3 && !invoked);
    key.key=IM_VK_RETURN;
    CHECK(im_menu_input(&menu,&key,IM_ONE) && !invoked && menu.pressed==2);
    key.key_repeat=true;
    CHECK(im_menu_input(&menu,&key,IM_ONE) && !invoked);
    key.key_repeat=false;
    key.kind=IM_INPUT_KEY_UP;
    CHECK(im_menu_input(&menu,&key,IM_ONE) && invoked==3 && menu.pressed==SIZE_MAX);
    invoked=0;
    CHECK(!im_menu_input(&menu,&key,IM_ONE) && !invoked);
    key.kind=IM_INPUT_KEY_DOWN;
    key.key=IM_VK_SPACE;
    CHECK(im_menu_input(&menu,&key,IM_ONE) && !invoked);
    key.key=0x23;
    CHECK(im_menu_input(&menu,&key,IM_ONE) && menu.focus==4 && menu.offset>0);
    key.key=IM_VK_SPACE;
    key.kind=IM_INPUT_KEY_UP;
    CHECK(!im_menu_input(&menu,&key,IM_ONE) && !invoked && menu.pressed==SIZE_MAX);
    key.kind=IM_INPUT_KEY_DOWN;
    key.key=IM_VK_DOWN;
    CHECK(im_menu_input(&menu,&key,IM_ONE) && menu.focus==0 && menu.offset==0);
    CHECK(!im_menu_activate(&menu,1,false));
    im_input_event letter={.kind=IM_INPUT_TEXT,.codepoint='q'};
    CHECK(im_menu_input(&menu,&letter,IM_ONE) && menu.focus==4);
    items[0].label="Édition";
    letter.codepoint=0xe9;
    CHECK(im_menu_input(&menu,&letter,IM_ONE) && menu.focus==0);
    items[0].label="Open";
    key.key='O'; key.mods=IM_INPUT_MOD_ALT;
    CHECK(im_menu_input(&menu,&key,IM_ONE) && invoked==1);
    key.mods=0;
    /* Use five full rows to leave room for several edge ticks and a 20 DIP drag. */
    im_menu_close(&menu);
    items[3]=(im_menu_item){.label="Save"};
    CHECK(im_menu_show(&menu,&o,items,5,rows,handle,NULL));
    CHECK(menu.layout.extent-menu.layout.height>D(20));
    expanded=0;
    im_input_event move={.kind=IM_INPUT_POINTER_MOVE,.device=IM_DEVICE_MOUSE,
        .dev_x=rows[2].secondary.left+D(3),.dev_y=rows[2].bounds.top+D(2),.timestamp_ms=100};
    CHECK(im_menu_input(&menu,&move,IM_ONE));
    uint64_t generation=menu.generation;
    CHECK(!im_menu_tick(&menu,generation,499) && !expanded);
    CHECK(im_menu_tick(&menu,generation,500) && expanded==3);
    move.dev_y=menu.layout.viewport.bottom-IM_ONE;
    move.timestamp_ms=600;
    CHECK(im_menu_input(&menu,&move,IM_ONE) && menu.edge==1);
    CHECK(!im_menu_tick(&menu,generation,679) && menu.offset==0);
    CHECK(im_menu_tick(&menu,generation,680) && menu.offset>0);
    im_fixed saved=menu.offset;
    move.kind=IM_INPUT_POINTER_LEAVE;
    CHECK(im_menu_input(&menu,&move,IM_ONE) && !im_menu_tick(&menu,generation,800) && menu.offset==saved);
    move.kind=IM_INPUT_POINTER_MOVE;
    move.timestamp_ms=810;
    CHECK(im_menu_input(&menu,&move,IM_ONE) && menu.edge==1);
    for (int j=0; j<30 && menu.edge; ++j) (void)im_menu_tick(&menu,generation,890+j*60);
    CHECK(!menu.edge && menu.offset==menu.layout.extent-menu.layout.height);
    move.dev_y=menu.layout.viewport.top+IM_ONE;
    move.timestamp_ms=3000;
    CHECK(im_menu_input(&menu,&move,IM_ONE) && menu.edge==-1);
    for (int j=0; j<30 && menu.edge; ++j) (void)im_menu_tick(&menu,generation,3080+j*60);
    CHECK(!menu.edge && !menu.offset);
    move.dev_y=menu.layout.viewport.bottom-IM_ONE;
    CHECK(im_menu_input(&menu,&move,IM_ONE) && menu.edge==1);
    im_menu_close(&menu);
    CHECK(im_menu_show(&menu,&o,items,5,rows,handle,NULL));
    CHECK(!im_menu_tick(&menu,generation,900));
    im_input_event drag={.kind=IM_INPUT_POINTER_DOWN,.device=IM_DEVICE_TOUCH,.pointer_id=17,
                         .dev_x=2*rows[2].primary.right-D(12),.dev_y=2*rows[2].bounds.top+D(8)};
    CHECK(im_menu_input(&menu,&drag,D(2)) && menu.pressed==2 && !menu.secondary);
    drag.kind=IM_INPUT_POINTER_MOVE;
    drag.dev_y-=D(40);
    CHECK(im_menu_input(&menu,&drag,D(2)) && menu.offset==D(20) && menu.panning);
    drag.kind=IM_INPUT_POINTER_UP;
    invoked=0;
    CHECK(!im_menu_input(&menu,&drag,D(2)) && !invoked && !menu.captured);
    drag.kind=IM_INPUT_POINTER_WHEEL;
    drag.wheel_dy=120;
    CHECK(im_menu_input(&menu,&drag,D(2)) && !menu.offset);
    /* Scroll to the last command and activate it through each input route. */
    for (int touch=0; touch<2; ++touch) {
        im_input_event scroll_event={.device=touch ? IM_DEVICE_TOUCH : IM_DEVICE_MOUSE,.pointer_id=3,
                                     .dev_x=D(24),.dev_y=D(85),.wheel_dy=-120};
        if (touch) {
            scroll_event.kind=IM_INPUT_POINTER_DOWN;
            CHECK(im_menu_input(&menu,&scroll_event,IM_ONE));
        }
        for (int n=0; n<3; ++n) {
            scroll_event.kind=touch ? IM_INPUT_POINTER_MOVE : IM_INPUT_POINTER_WHEEL;
            scroll_event.dev_y-=D(30);
            CHECK(im_menu_input(&menu,&scroll_event,IM_ONE));
        }
        if (touch) {
            scroll_event.kind=IM_INPUT_POINTER_UP;
            (void)im_menu_input(&menu,&scroll_event,IM_ONE);
        }
        CHECK(menu.offset==menu.layout.extent-menu.layout.height && !menu.captured && !invoked);
        scroll_event.dev_y=rows[4].bounds.bottom-menu.offset-D(10);
        scroll_event.kind=IM_INPUT_POINTER_DOWN;
        CHECK(im_menu_input(&menu,&scroll_event,IM_ONE) && menu.pressed==4);
        scroll_event.kind=IM_INPUT_POINTER_UP;
        CHECK(im_menu_input(&menu,&scroll_event,IM_ONE) && invoked==5);
        invoked=0;
        key.key=0x24;
        CHECK(im_menu_input(&menu,&key,IM_ONE) && !menu.offset);
    }
    im_peer_tree tree;
    im_peer_id root;
    CHECK(im_peer_tree_init(&tree,o.alloc)==IM_PEER_OK);
    CHECK(im_menu_create_peer(&menu,&tree,IM_PEER_NONE,&root)==IM_PEER_OK);
    im_peer_info info;
    CHECK(im_peer_get_info(&tree,root,&info)==IM_PEER_OK && info.role==IM_ROLE_MENU && info.child_count==5);
    CHECK(im_peer_get_info(&tree,rows[0].peer,&info)==IM_PEER_OK && !strcmp(info.access_key,"O"));
    im_peer_id old=rows[2].peer;
    CHECK(im_peer_toggle(&tree,rows[1].peer)==IM_PEER_ERR_DISABLED);
    invoked=expanded=0;
    CHECK(im_peer_invoke(&tree,rows[0].peer)==IM_PEER_OK && invoked==1);
    CHECK(im_peer_expand(&tree,old)==IM_PEER_OK && expanded==3);
    CHECK(im_peer_collapse(&tree,old)==IM_PEER_OK && menu.expanded==SIZE_MAX);
    key.key=IM_VK_ESCAPE;
    CHECK(im_menu_input(&menu,&key,IM_ONE) && !menu.open);
    CHECK(!im_peer_is_alive(&tree,old) && im_peer_invoke(&tree,old)!=IM_PEER_OK);
    im_peer_tree_destroy(&tree);
    items[3]=(im_menu_item){.kind=IM_MENU_SEPARATOR};
    child=(im_menu_item){.label="Cycle",.kind=IM_MENU_SUBMENU,.children=items,.count=5};
    CHECK(!im_menu_measure(&o,items,5,&l,rows));
    child=(im_menu_item){.label="Bad\xff"};
    CHECK(!im_menu_measure(&o,items,5,&l,rows));
    child=(im_menu_item){.label="Nested"};
    im_command command;
    CHECK(im_command_init_standard(&command,o.alloc,IM_STD_CMD_OPEN));
    im_command_set_handlers(&command,execute,&runs,NULL,NULL);
    im_menu_binding binding={.item=&items[0],.command=&command,.parameter=&runs};
    CHECK(im_peer_tree_init(&tree,o.alloc)==IM_PEER_OK);
    im_peer_desc owner={.role=IM_ROLE_WINDOW,.state_flags=IM_PEER_STATE_ENABLED|IM_PEER_STATE_KEYBOARD_FOCUSABLE};
    CHECK(im_peer_create(&tree,IM_PEER_NONE,&owner,&root)==IM_PEER_OK);
    CHECK(im_peer_set_focus(&tree,root)==IM_PEER_OK);
    im_popup_manager manager;
    im_popup_manager_init(&manager,o.alloc,1024*1024,&tree,root);
    im_menu_flyout f={.manager=&manager,.options=o,.work={0,0,D(700),D(500)},.source=items,.count=5,
        .bindings=&binding,.binding_count=1,.fallback=handle};
    im_rect anchor={D(640),D(450),D(675),D(488)};
    CHECK(im_menu_flyout_open(&f,anchor,100));
    CHECK(f.depth==1 && manager.count==1 && command.observer_count==1);
    CHECK(im_popup_open_progress(&manager,f.levels[0]->popup,100)==0);
    im_menu_level *first=f.levels[0];
    CHECK(first->rows[3].peer==IM_PEER_NONE);
    CHECK(im_peer_get_info(&tree,first->menu.peer,&info)==IM_PEER_OK && info.child_count==4);
    CHECK(im_peer_get_info(&tree,first->rows[0].peer,&info)==IM_PEER_OK);
    CHECK(info.bounds.left==first->bounds.left+first->rows[0].bounds.left+D(4));
    CHECK(info.bounds.top==first->bounds.top+first->rows[0].bounds.top+D(2));
    CHECK(im_popup_manager_paint(&manager,&surface,f.work,300) && f.levels[0]->painted);
    free(canvas);
    im_menu *view=&f.levels[0]->menu;
    CHECK(tree.focused_peer==view->rows[0].peer && f.levels[0]->bounds.right<=f.work.right);
    CHECK(im_command_set_label(&command,"Open document"));
    CHECK(!strcmp(view->items[0].label,"Open document"));
    CHECK(im_command_set_label(&command,"Open the previous document using the default application"));
    CHECK(im_peer_get_info(&tree,manager.stack[0].peer_id,&info)==IM_PEER_OK);
    CHECK(info.bounds.left==f.levels[0]->bounds.left && info.bounds.right-info.bounds.left==view->layout.width);
    CHECK(!im_popup_mgr_set_overlay_bounds(&manager,f.levels[0]->popup,(im_rect){0}));
    CHECK(im_command_set_label(&command,"Open"));
    im_command_set_enabled(&command,false);
    CHECK(!im_menu_activate(view,0,false) && !runs && f.depth==1);
    CHECK(view->focus==2 && tree.focused_peer==view->rows[2].peer);
    im_command_set_enabled(&command,true);
    key.key=0x24;
    CHECK(im_menu_flyout_input(&f,&key,IM_ONE));
    key.key=IM_VK_DOWN;
    CHECK(im_menu_flyout_input(&f,&key,IM_ONE) && view->focus==2);
    key.key=IM_VK_RIGHT;
    CHECK(im_menu_flyout_input(&f,&key,IM_ONE) && f.depth==2);
    CHECK(tree.focused_peer==f.levels[1]->menu.rows[0].peer);
    key.key=IM_VK_ESCAPE;
    CHECK(im_menu_flyout_input(&f,&key,IM_ONE) && f.depth==1);
    CHECK(tree.focused_peer==view->rows[2].peer);
    key.key=IM_VK_RIGHT;
    CHECK(im_menu_flyout_input(&f,&key,IM_ONE) && f.depth==2);
    im_input_event click={.kind=IM_INPUT_POINTER_DOWN,.device=IM_DEVICE_MOUSE,
        .dev_x=f.levels[0]->bounds.left+D(24),.dev_y=f.levels[0]->bounds.top+view->rows[0].bounds.top+D(8)};
    CHECK(im_menu_flyout_input(&f,&click,IM_ONE) && f.depth==1 && view->captured);
    click.kind=IM_INPUT_POINTER_UP;
    CHECK(im_menu_flyout_input(&f,&click,IM_ONE) && runs==1);
    CHECK(!f.depth && !manager.count && !command.observer_count && tree.focused_peer==root);
    f.options.reduced_motion=true;
    CHECK(im_menu_flyout_open(&f,anchor,200));
    CHECK(im_popup_open_progress(&manager,f.levels[0]->popup,200)==IM_ONE);
    im_popup_id stale=f.levels[0]->popup;
    old=view->rows[0].peer;
    im_command_set_handlers(&command,reopen,&f,NULL,NULL);
    CHECK(im_menu_activate(view,0,false) && runs==2);
    CHECK(f.depth==1 && command.observer_count==1 && !im_peer_is_alive(&tree,old));
    CHECK(tree.focused_peer==view->rows[0].peer && !im_menu_flyout_tick(&f,stale,500));
    im_command_destroy(&command);
    CHECK(view->items[0].disabled && !im_menu_activate(view,0,false));
    im_input_event outside={.kind=IM_INPUT_POINTER_DOWN,.dev_x=D(5),.dev_y=D(5)};
    CHECK(im_menu_flyout_input(&f,&outside,IM_ONE) && !manager.count);
    CHECK(!binding.command);
    CHECK(im_command_init_standard(&command,o.alloc,IM_STD_CMD_OPEN));
    binding.command=&command;
    im_command_set_handlers(&command,reopen_and_destroy,&f,NULL,NULL);
    CHECK(im_menu_flyout_open(&f,anchor,260));
    CHECK(im_menu_activate(view,0,false) && runs==3 && f.depth==1);
    CHECK(!binding.command && !command.observer_count && view->items[0].disabled);
    CHECK(!im_menu_activate(view,0,false));
    im_menu_flyout_close(&f);
    runs=2;
    im_menu_context context;
    im_menu_context_init(&context,&f,anchor);
    request_log log={0};
    context.on_requested=requested;
    context.ctx=&log;
    im_input_event trigger={.kind=IM_INPUT_SECONDARY_UP,.dev_x=D(80),.dev_y=D(100)};
    CHECK(!im_menu_context_input(&context,&trigger,D(2)) && !f.depth);
    trigger.kind=IM_INPUT_SECONDARY_DOWN;
    CHECK(im_menu_context_input(&context,&trigger,D(2)) && !f.depth);
    trigger.kind=IM_INPUT_POINTER_CANCEL;
    im_menu_context_input(&context,&trigger,D(2));
    trigger.kind=IM_INPUT_SECONDARY_UP;
    CHECK(!im_menu_context_input(&context,&trigger,D(2)) && !f.depth);
    trigger.kind=IM_INPUT_SECONDARY_DOWN;
    CHECK(im_menu_context_input(&context,&trigger,D(2)));
    trigger.kind=IM_INPUT_SECONDARY_UP;
    CHECK(im_menu_context_input(&context,&trigger,D(2)) && f.depth==1);
    CHECK(f.levels[0]->bounds.left==D(40) && f.levels[0]->bounds.top==D(50));
    CHECK(!im_menu_context_input(&context,&trigger,D(2)));
    im_menu_flyout_close(&f);
    trigger=(im_input_event){.kind=IM_INPUT_POINTER_DOWN,.device=IM_DEVICE_TOUCH,.timestamp_ms=100,
                              .pointer_id=7,.dev_x=D(20),.dev_y=D(30)};
    im_menu_context_input(&context,&trigger,IM_ONE);
    CHECK(!im_menu_context_frame(&context,599) && !f.depth);
    CHECK(im_menu_context_frame(&context,600) && f.depth==1 && view->options.touch);
    CHECK(f.levels[0]->bounds.left==D(20) && f.levels[0]->bounds.top==D(30));
    trigger.kind=IM_INPUT_POINTER_UP;
    trigger.timestamp_ms=650;
    CHECK(im_menu_context_input(&context,&trigger,IM_ONE));
    im_menu_flyout_close(&f);
    CHECK(!im_menu_context_frame(&context,900) && !f.depth);
    trigger=(im_input_event){.kind=IM_INPUT_KEY_DOWN,.key=0x5d};
    for (int k=0; k<2; ++k) {
        CHECK(im_menu_context_input(&context,&trigger,IM_ONE) && f.depth==1 && !view->options.touch);
        CHECK(f.levels[0]->bounds.bottom==anchor.top);
        im_menu_flyout_close(&f);
        trigger.key_repeat=true;
        CHECK(!im_menu_context_input(&context,&trigger,IM_ONE) && !f.depth);
        trigger.key_repeat=false;
        trigger.key=0x79; trigger.mods=0;
        CHECK(!im_menu_context_input(&context,&trigger,IM_ONE));
        trigger.mods=IM_INPUT_MOD_SHIFT;
    }
    CHECK(context.requests==4 && log.count==4 && tree.focused_peer==root);
    CHECK(log.origins[0]==IM_MENU_RIGHT_CLICK && log.anchors[0].left==D(40) && log.anchors[0].top==D(50));
    CHECK(log.origins[1]==IM_MENU_HOLD && log.anchors[1].left==D(20) && log.anchors[1].top==D(30));
    CHECK(log.origins[2]==IM_MENU_KEY && log.origins[3]==IM_MENU_SHIFT_F10);
    CHECK(!memcmp(&log.anchors[2],&anchor,sizeof(anchor)) && !memcmp(&log.anchors[3],&anchor,sizeof(anchor)));
    CHECK(im_menu_context_input(&context,&trigger,IM_ONE) && log.count==5 && !f.depth);
    im_menu_item leaf={.label="Open"};
    im_menu_item middle={.label="Type",.kind=IM_MENU_SUBMENU,.children=&leaf,.count=1};
    im_menu_item top[]={{.label="New",.kind=IM_MENU_SUBMENU,.children=&middle,.count=1},
                        {.label="Close",.access_key='C'}, {.label="Copy"}};
    f.bindings=NULL; f.binding_count=0; f.source=top; f.count=3;
    anchor=(im_rect){D(300),D(90),D(300),D(90)};
    /* WinUI mirrors the popup but CascadingMenuHelper still opens on Right. */
    f.options.rtl=true;
    f.options.winui_navigation=true;
    CHECK(im_menu_flyout_open(&f,anchor,100));
    key=(im_input_event){.kind=IM_INPUT_KEY_DOWN,.key=IM_VK_LEFT};
    (void)im_menu_flyout_input(&f,&key,IM_ONE);
    CHECK(f.depth==1);
    key.key=IM_VK_RIGHT;
    CHECK(im_menu_flyout_input(&f,&key,IM_ONE) && f.depth==2);
    CHECK(f.levels[1]->bounds.left<f.levels[0]->bounds.left);
    key.key=IM_VK_LEFT;
    CHECK(im_menu_flyout_input(&f,&key,IM_ONE) && f.depth==1);
    im_menu_flyout_close(&f);
    f.options.winui_navigation=false;
    for (int rtl=0; rtl<=1; ++rtl) {
        f.options.rtl=rtl!=0;
        CHECK(im_menu_flyout_open(&f,anchor,100));
        key=(im_input_event){.kind=IM_INPUT_KEY_DOWN,.key=rtl ? IM_VK_LEFT : IM_VK_RIGHT};
        CHECK(im_menu_flyout_input(&f,&key,IM_ONE) && f.depth==2);
        CHECK(im_peer_get_info(&tree,view->rows[0].peer,&info)==IM_PEER_OK && (info.state_flags&IM_PEER_STATE_EXPANDED));
        CHECK(im_menu_flyout_input(&f,&key,IM_ONE) && f.depth==3);
        key.key=rtl ? IM_VK_RIGHT : IM_VK_LEFT;
        CHECK(im_menu_flyout_input(&f,&key,IM_ONE) && f.depth==2);
        CHECK(im_menu_flyout_input(&f,&key,IM_ONE) && f.depth==1 && tree.focused_peer==view->rows[0].peer);
        CHECK(im_peer_get_info(&tree,view->rows[0].peer,&info)==IM_PEER_OK && !(info.state_flags&IM_PEER_STATE_EXPANDED));
        im_rect parent=f.levels[0]->bounds;
        im_popup_id pid=f.levels[0]->popup;
        key.key=IM_VK_DOWN;
        CHECK(im_menu_flyout_input(&f,&key,IM_ONE) && tree.focused_peer==view->rows[1].peer);
        move=(im_input_event){.kind=IM_INPUT_POINTER_MOVE,.device=IM_DEVICE_MOUSE,
            .dev_x=parent.left+D(44),.dev_y=parent.top+D(16),.timestamp_ms=100};
        CHECK(im_menu_flyout_input(&f,&move,IM_ONE));
        CHECK(!im_menu_flyout_tick(&f,pid,499) && f.depth==1);
        CHECK(tree.focused_peer==view->rows[1].peer && view->focus==1);
        CHECK(im_menu_flyout_tick(&f,pid,500) && f.depth==2);
        im_rect popup=f.levels[1]->bounds;
        move.dev_y=parent.top+D(39);
        move.dev_x=rtl ? parent.left+D(4) : parent.right-D(4);
        move.timestamp_ms=520;
        CHECK(im_menu_flyout_input(&f,&move,IM_ONE) && f.depth==2);
        CHECK(tree.focused_peer==f.levels[1]->rows[0].peer);
        move.dev_x=popup.left+D(20); move.dev_y=popup.top+D(16); move.timestamp_ms=565;
        CHECK(im_menu_flyout_input(&f,&move,IM_ONE));
        CHECK(!im_menu_flyout_tick(&f,pid,960) && f.depth==2);
        move.dev_x=parent.left+D(44); move.dev_y=parent.top+D(50); move.timestamp_ms=1000;
        CHECK(im_menu_flyout_input(&f,&move,IM_ONE));
        CHECK(!im_menu_flyout_tick(&f,pid,1399) && f.depth==2);
        im_input_event leave={.kind=IM_INPUT_POINTER_LEAVE,.device=move.device};
        CHECK(im_menu_flyout_input(&f,&leave,IM_ONE));
        CHECK(!im_menu_flyout_tick(&f,pid,1400) && f.depth==2);
        move.timestamp_ms=1500;
        CHECK(im_menu_flyout_input(&f,&move,IM_ONE));
        CHECK(im_menu_flyout_tick(&f,pid,1900) && f.depth==1 && view->focus==1);
        CHECK(tree.focused_peer==view->rows[1].peer);
        letter=(im_input_event){.kind=IM_INPUT_TEXT,.codepoint='c'};
        CHECK(im_menu_flyout_input(&f,&letter,IM_ONE) && view->focus==2);
        CHECK(im_menu_flyout_input(&f,&letter,IM_ONE) && view->focus==1);
        key.key=rtl ? IM_VK_RIGHT : IM_VK_LEFT;
        (void)im_menu_flyout_input(&f,&key,IM_ONE);
        CHECK(f.depth==1 && tree.focused_peer==view->rows[1].peer);
        key.key=IM_VK_TAB;
        CHECK(im_menu_flyout_input(&f,&key,IM_ONE) && f.depth==1 && tree.focused_peer==view->rows[1].peer);
        key.key=IM_VK_ESCAPE;
        CHECK(im_menu_flyout_input(&f,&key,IM_ONE) && !f.depth && tree.focused_peer==root);
    }
    im_command toggle;
    CHECK(im_command_init_standard(&toggle,o.alloc,IM_STD_CMD_OPEN));
    im_command_set_handlers(&toggle,execute,&runs,NULL,NULL);
    CHECK(im_command_set_access_key(&toggle,"OP"));
    im_menu_item check={.kind=IM_MENU_TOGGLE,.label="Open"};
    binding=(im_menu_binding){.item=&check,.command=&toggle,.parameter=&runs};
    f.source=&check; f.count=1; f.bindings=&binding; f.binding_count=1;
    failures traffic={0};
    f.options.alloc=(im_allocator){fault_alloc,fault_resize,fault_release,&traffic};
    CHECK(im_menu_flyout_open(&f,anchor,90));
    CHECK(im_peer_get_info(&tree,view->rows[0].peer,&info)==IM_PEER_OK && !strcmp(info.access_key,"OP"));
    CHECK(im_command_set_access_key(&toggle,"GO"));
    CHECK(im_peer_get_info(&tree,view->rows[0].peer,&info)==IM_PEER_OK && !strcmp(info.access_key,"GO"));
    CHECK(im_command_set_access_key(&toggle,"OP"));
    size_t before_check=traffic.call;
    im_command_set_checked(&toggle,true);
    CHECK(view->items[0].checked && traffic.call==before_check);
    CHECK(im_peer_get_info(&tree,view->rows[0].peer,&info)==IM_PEER_OK && (info.state_flags&IM_PEER_STATE_SELECTED));
    im_command_set_checked(&toggle,false);
    im_menu_flyout_close(&f);
    CHECK(!traffic.live);
    f.options.alloc=o.alloc;
    CHECK(im_menu_flyout_open(&f,anchor,100));
    key=(im_input_event){.kind=IM_INPUT_KEY_DOWN,.key='O',.mods=IM_INPUT_MOD_CTRL};
    CHECK(im_menu_flyout_input(&f,&key,IM_ONE) && toggle.checked && runs==3 && f.depth==1);
    key.key_repeat=true;
    CHECK(!im_menu_flyout_input(&f,&key,IM_ONE) && runs==3);
    key.key_repeat=false;
    im_key_chord replacement={'J',IM_INPUT_MOD_CTRL};
    CHECK(im_command_set_keys(&toggle,&replacement,1));
    CHECK(!im_menu_flyout_input(&f,&key,IM_ONE) && runs==3);
    key.key='J';
    CHECK(im_menu_flyout_input(&f,&key,IM_ONE) && !toggle.checked && runs==4);
    key.mods=IM_INPUT_MOD_ALT; key.key=IM_VK_MENU;
    CHECK(im_menu_flyout_input(&f,&key,IM_ONE) && f.depth==1 && runs==4);
    key.key='O';
    CHECK(im_menu_flyout_input(&f,&key,IM_ONE) && runs==4);
    im_input_event syschar={.kind=IM_INPUT_TEXT,.mods=IM_INPUT_MOD_ALT,.codepoint='o'};
    CHECK(im_menu_flyout_input(&f,&syschar,IM_ONE) && runs==4 && im_access_key_is_active(&f.levels[0]->access));
    key.key='P';
    CHECK(im_menu_flyout_input(&f,&key,IM_ONE) && toggle.checked && runs==5);
    syschar.codepoint='p';
    CHECK(im_menu_flyout_input(&f,&syschar,IM_ONE) && runs==5 && toggle.checked);
    im_command_set_enabled(&toggle,false);
    CHECK(view->focus==SIZE_MAX && tree.focused_peer==view->peer);
    key.mods=IM_INPUT_MOD_CTRL; key.key='J';
    CHECK(!im_menu_flyout_input(&f,&key,IM_ONE) && runs==5);
    im_menu_flyout_close(&f);
    im_command_set_enabled(&toggle,true);
    binding.item=&leaf;
    CHECK(!im_menu_flyout_open(&f,anchor,300) && !toggle.observer_count && !f.links);
    binding.item=&check;
    im_command_destroy(&toggle);
    size_t failed=0;
    for (size_t k=1; k<=64; ++k) {
        failures fault={.fail_at=k};
        f.options.alloc=(im_allocator){fault_alloc,fault_resize,fault_release,&fault};
        CHECK(im_command_init_standard(&toggle,f.options.alloc,IM_STD_CMD_OPEN));
        im_command_set_handlers(&toggle,execute,&runs,NULL,NULL);
        CHECK(im_command_set_access_key(&toggle,"OP"));
        binding.command=&toggle;
        bool opened=im_menu_flyout_open(&f,anchor,300);
        if (opened) im_menu_flyout_close(&f);
        else ++failed;
        CHECK(!toggle.observer_count && !f.links && !manager.count && !f.depth && tree.focused_peer==root);
        im_command_destroy(&toggle);
        CHECK(!fault.live);
        if (fault.call<k) break;
    }
    CHECK(failed>=6);
    f.options.alloc=o.alloc;
    f.bindings=NULL; f.binding_count=0; f.source=top; f.count=3;
    CHECK(im_menu_flyout_open(&f,anchor,500));
    CHECK(im_menu_activate(view,0,true) && f.depth==2);
    uint64_t listener;
    CHECK(im_peer_add_listener(&tree,close_parent,&f,&listener)==IM_PEER_OK);
    key=(im_input_event){.kind=IM_INPUT_KEY_DOWN,.key=IM_VK_ESCAPE};
    CHECK(im_menu_flyout_input(&f,&key,IM_ONE));
    CHECK(!manager.count && !f.depth && !view->open && tree.focused_peer==root);
    CHECK(im_peer_remove_listener(&tree,listener)==IM_PEER_OK);
    for (int i=0; i<2; ++i) {
        CHECK(im_menu_flyout_open(&f,anchor,600) && im_menu_activate(view,0,true));
        CHECK(im_menu_activate(&f.levels[1]->menu,0,true) && f.depth==3);
        im_input_event dismiss={.kind=i ? IM_INPUT_FOCUS_LOST : IM_INPUT_POINTER_DOWN};
        CHECK(im_menu_flyout_input(&f,&dismiss,IM_ONE) && !manager.count && !f.depth && tree.focused_peer==root);
    }
    im_menu_item actions[]={
        {.kind=IM_MENU_RADIO,.group=1,.label="First"},
        {.kind=IM_MENU_RADIO,.group=1,.label="Second"},
        {.kind=IM_MENU_RADIO,.group=2,.label="Third"},
        {.kind=IM_MENU_SPLIT,.label="Split",.children=&leaf,.count=1}
    };
    bool allow=true;
    im_command commands[4];
    im_menu_binding binds[4];
    for (size_t i=0; i<4; ++i) {
        im_command_init(&commands[i],o.alloc);
        im_command_set_handlers(&commands[i],execute,&runs,permitted,&allow);
        im_command_set_checked(&commands[i],i==0 || i==2);
        binds[i]=(im_menu_binding){.item=actions+i,.command=commands+i,.parameter=&runs};
    }
    f.options.max_height=D(300);
    f.bindings=binds; f.binding_count=4; f.source=actions; f.count=4;
    im_command_set_handlers(&commands[3],execute,&runs,disable_earlier,&commands[0]);
    CHECK(im_menu_flyout_open(&f,anchor,690));
    CHECK(view->items[0].disabled && view->focus==1 && tree.focused_peer==view->rows[1].peer);
    im_menu_flyout_close(&f);
    im_command_set_handlers(&commands[3],execute,&runs,permitted,&allow);
    im_command_set_enabled(&commands[0],true);
    CHECK(im_menu_flyout_open(&f,anchor,700));
    unsigned changes=0;
    CHECK(im_peer_add_listener(&tree,changed_property,&changes,&listener)==IM_PEER_OK);
    im_peer_id second=view->rows[1].peer, split=view->rows[3].peer;
    im_peer_toggle_state state;
    allow=false;
    CHECK(im_peer_toggle(&tree,second)==IM_PEER_ERR_DISABLED && runs==5);
    CHECK(commands[0].checked && !commands[1].checked && commands[2].checked);
    CHECK(im_peer_invoke(&tree,split)==IM_PEER_ERR_DISABLED && f.depth==1);
    allow=true;
    CHECK(im_peer_toggle(&tree,second)==IM_PEER_OK && runs==6 && changes);
    CHECK(!commands[0].checked && commands[1].checked && commands[2].checked);
    CHECK(im_peer_get_toggle_state(&tree,second,&state)==IM_PEER_OK && state==IM_TOGGLE_STATE_ON);
    CHECK(im_peer_toggle(&tree,second)==IM_PEER_OK && commands[1].checked && runs==7);
    CHECK(im_peer_expand(&tree,split)==IM_PEER_OK && f.depth==2 && runs==7);
    im_command_set_enabled(&commands[3],false);
    CHECK(f.depth==1 && im_peer_invoke(&tree,split)==IM_PEER_ERR_DISABLED);
    im_command_set_enabled(&commands[3],true);
    CHECK(im_peer_expand(&tree,split)==IM_PEER_OK && f.depth==2 && runs==7);
    CHECK(im_peer_collapse(&tree,split)==IM_PEER_OK && f.depth==1);
    /* Invoke reports mid-callback removal when the action dismisses its popup. */
    CHECK(im_peer_invoke(&tree,split)==IM_PEER_ERR_REMOVED && runs==8 && !f.depth && !manager.count);
    CHECK(im_peer_toggle(&tree,second)!=IM_PEER_OK && im_peer_invoke(&tree,split)!=IM_PEER_OK && runs==8);
    CHECK(im_peer_remove_listener(&tree,listener)==IM_PEER_OK);
    for (size_t i=0; i<4; ++i) {
        CHECK(!commands[i].observer_count);
        im_command_destroy(&commands[i]);
    }
    f.source=top; f.count=3; f.bindings=NULL; f.binding_count=0;
    CHECK(im_menu_flyout_open(&f,anchor,2000));
    im_popup_id root_popup=f.levels[0]->popup;
    im_input_event pen={.device=IM_DEVICE_PEN,.kind=IM_INPUT_POINTER_MOVE,.pointer_id=55,.timestamp_ms=2010,
                        .dev_x=f.levels[0]->bounds.left+D(30),.dev_y=f.levels[0]->bounds.top+D(16)};
    CHECK(im_menu_flyout_input(&f,&pen,IM_ONE) && view->pending==0);
    pen.kind=IM_INPUT_POINTER_LEAVE;
    CHECK(im_menu_flyout_input(&f,&pen,IM_ONE) && !im_menu_flyout_tick(&f,root_popup,2500));
    pen.kind=IM_INPUT_POINTER_DOWN;
    pen.pointer_valid_mask=IM_POINTER_HAS_PEN_FLAGS;
    const uint32_t no_tip[]={IM_PEN_FLAG_BARREL,IM_PEN_FLAG_ERASER,IM_PEN_FLAG_INVERTED};
    for (int i=0;i<3;i++) {
        pen.pen_flags=no_tip[i];
        (void)im_menu_flyout_input(&f,&pen,IM_ONE);
        CHECK(!view->captured && view->pressed==SIZE_MAX);
    }
    pen.pen_flags=0;
    CHECK(im_menu_flyout_input(&f,&pen,IM_ONE) && view->captured);
    pen.kind=IM_INPUT_POINTER_CANCEL;
    CHECK(im_menu_flyout_input(&f,&pen,IM_ONE) && !view->captured && view->pressed==SIZE_MAX);
    pen.kind=IM_INPUT_POINTER_UP;
    CHECK(!im_menu_flyout_input(&f,&pen,IM_ONE) && f.depth==1);
    im_menu_flyout_close(&f);
    CHECK(im_command_init_standard(&toggle,o.alloc,IM_STD_CMD_OPEN));
    im_command_set_handlers(&toggle,execute,&runs,replace_on_query,&f);
    binding=(im_menu_binding){.item=&middle,.command=&toggle,.parameter=&runs};
    f.bindings=&binding; f.binding_count=1;
    CHECK(im_menu_flyout_open(&f,anchor,2000));
    root_popup=f.levels[0]->popup;
    old=view->rows[0].peer;
    pen.kind=IM_INPUT_POINTER_MOVE;
    pen.timestamp_ms=2100;
    CHECK(im_menu_flyout_input(&f,&pen,IM_ONE) && view->pending==0);
    (void)im_menu_flyout_tick(&f,root_popup,2600);
    CHECK(f.depth==1 && manager.count==1 && f.levels[0]->popup!=root_popup);
    CHECK(tree.focused_peer==view->rows[0].peer && !im_peer_is_alive(&tree,old));
    CHECK(!view->captured && !f.levels[1]->items && toggle.observer_count==1);
    CHECK(!im_menu_flyout_tick(&f,root_popup,3000) && f.depth==1);
    im_menu_flyout_close(&f);
    CHECK(!toggle.observer_count);
    im_command_destroy(&toggle);
    f.bindings=NULL; f.binding_count=0;
    f.source=&items[2]; f.count=1;
    f.options.pointer_open=true;
    CHECK(im_menu_flyout_open(&f,anchor,3000));
    CHECK(tree.focused_peer!=view->rows[0].peer);
    im_menu_flyout_close(&f);
    f.options.pointer_open=false;
    CHECK(im_menu_flyout_open(&f,anchor,3000));
    CHECK(tree.focused_peer==view->rows[0].peer);
    im_menu_flyout_close(&f);
    f.options.touch=true;
    for (int part=0; part<=1; ++part) {
        CHECK(im_menu_flyout_open(&f,anchor,3000));
        im_rect b=f.levels[0]->bounds;
        im_rect region=part ? view->rows[0].secondary : view->rows[0].primary;
        im_input_event tap={.kind=IM_INPUT_POINTER_DOWN,.device=IM_DEVICE_TOUCH,.pointer_id=78,
            .dev_x=b.left+(region.left+region.right)/2,.dev_y=b.top+(region.top+region.bottom)/2};
        invoked=0;
        CHECK(im_menu_flyout_input(&f,&tap,IM_ONE) && view->captured);
        tap.kind=IM_INPUT_POINTER_UP;
        CHECK(im_menu_flyout_input(&f,&tap,IM_ONE) && !view->captured);
        CHECK(part ? (!invoked && f.depth==2) : (invoked==1 && !f.depth));
        im_menu_flyout_close(&f);
    }
    f.options.touch=false;
    im_menu_item malformed[]={{.label="Invalid\xff"},{.label="Loop",.kind=IM_MENU_SUBMENU,.count=1}};
    malformed[1].children=&malformed[1];
    for (size_t k=0; k<3; ++k) {
        f.source=k<2 ? &malformed[k] : NULL; f.count=k<2 ? 1 : 0;
        CHECK(!im_menu_flyout_open(&f,anchor,3100) && !f.depth && !manager.count);
        CHECK(!f.levels[0]->items && !f.levels[0]->rows && tree.focused_peer==root);
        f.source=top; f.count=3;
        CHECK(im_menu_flyout_open(&f,anchor,3200));
        old=view->rows[0].peer;
        CHECK(!im_menu_flyout_open(&f,anchor,3201) && f.depth==1 && tree.focused_peer==old);
        im_menu_flyout_close(&f);
    }
    im_menu_item long_list[12];
    for (size_t k=0; k<11; ++k) long_list[k]=leaf;
    long_list[11]=middle;
    f.source=long_list; f.count=12;
    im_rect work=f.work;
    f.work=(im_rect){0,D(32000),D(700),D(32767)};
    im_rect bottom={D(200),D(32760),D(200),D(32760)};
    for (size_t k=0; k<10; ++k) long_list[k].disabled=true;
    CHECK(im_menu_flyout_open(&f,bottom,3290));
    CHECK(view->focus==10 && view->offset>0 && tree.focused_peer==view->rows[10].peer);
    CHECK(im_peer_get_info(&tree,view->rows[10].peer,&info)==IM_PEER_OK &&
          !(info.state_flags&IM_PEER_STATE_OFFSCREEN));
    im_menu_flyout_close(&f);
    for (size_t k=0; k<10; ++k) long_list[k].disabled=false;
    CHECK(im_menu_flyout_open(&f,bottom,3300));
    view->offset=view->rows[0].bounds.bottom-view->layout.viewport.top-D(12);
    CHECK(im_menu_sync_peers(view,0,0)==IM_PEER_OK);
    CHECK(im_peer_get_info(&tree,view->rows[0].peer,&info)==IM_PEER_OK && (info.state_flags&IM_PEER_STATE_OFFSCREEN));
    CHECK(im_peer_get_info(&tree,view->rows[1].peer,&info)==IM_PEER_OK && info.bounds.top==view->layout.viewport.top+D(16));
    view->offset=0;
    CHECK(im_menu_sync_peers(view,f.levels[0]->bounds.left,f.levels[0]->bounds.top)==IM_PEER_OK);
    CHECK(im_peer_get_info(&tree,view->rows[11].peer,&info)==IM_PEER_OK && (info.state_flags&IM_PEER_STATE_OFFSCREEN));
    CHECK(im_peer_expand(&tree,view->rows[11].peer)==IM_PEER_OK && f.depth==2);
    CHECK(view->offset>0 && view->focus==11 && f.levels[1]->bounds.top>=f.levels[0]->bounds.top);
    CHECK(im_peer_get_info(&tree,view->rows[11].peer,&info)==IM_PEER_OK && !(info.state_flags&IM_PEER_STATE_OFFSCREEN));
    im_menu_flyout_close(&f);
    f.work=work;
    f.source=top; f.count=3;
    im_popup_manager_destroy(&manager);
    im_peer_tree_destroy(&tree);
    /* Fail each allocation during presenter, row and popup peer publication. */
    failed=0;
    for (size_t k=1; k<=128; ++k) {
        failures fault={0};
        im_allocator peers={fault_alloc,fault_resize,fault_release,&fault};
        CHECK(im_peer_tree_init(&tree,peers)==IM_PEER_OK);
        CHECK(im_peer_create(&tree,IM_PEER_NONE,&owner,&root)==IM_PEER_OK);
        CHECK(im_peer_set_focus(&tree,root)==IM_PEER_OK);
        im_popup_manager_init(&manager,o.alloc,1024*1024,&tree,root);
        fault.fail_at=fault.call+k;
        bool opened=im_menu_flyout_open(&f,anchor,3000);
        bool hit=fault.call>=fault.fail_at;
        fault.fail_at=0;
        if (opened) im_menu_flyout_close(&f);
        else ++failed;
        CHECK(!manager.count && !f.depth && !view->open && tree.focused_peer==root);
        CHECK(im_peer_get_info(&tree,root,&info)==IM_PEER_OK && !info.child_count);
        CHECK(im_menu_flyout_open(&f,anchor,3100) && tree.focused_peer==view->rows[0].peer);
        im_menu_flyout_close(&f);
        im_popup_manager_destroy(&manager);
        im_peer_tree_destroy(&tree);
        CHECK(!fault.live);
        if (!hit) break;
    }
    CHECK(failed>=3);
    /* Replacement must preserve the first branch through every failed allocation. */
    im_menu_item shared={.kind=IM_MENU_TOGGLE,.label="Shared"};
    im_menu_item siblings[]={middle,middle};
    siblings[0].children=siblings[1].children=&shared;
    CHECK(im_command_init_standard(&toggle,o.alloc,IM_STD_CMD_OPEN));
    im_command_set_handlers(&toggle,execute,&runs,NULL,NULL);
    binding=(im_menu_binding){.item=&shared,.command=&toggle,.parameter=&runs};
    f.bindings=&binding; f.binding_count=1;
    f.source=siblings; f.count=2;
    failed=0;
    for (size_t k=1; k<=128; ++k) {
        failures fault={0};
        im_allocator alloc={fault_alloc,fault_resize,fault_release,&fault};
        f.options.alloc=alloc;
        CHECK(im_peer_tree_init(&tree,alloc)==IM_PEER_OK);
        CHECK(im_peer_create(&tree,IM_PEER_NONE,&owner,&root)==IM_PEER_OK);
        CHECK(im_peer_set_focus(&tree,root)==IM_PEER_OK);
        im_popup_manager_init(&manager,alloc,1024*1024,&tree,root);
        CHECK(im_menu_flyout_open(&f,anchor,3500));
        CHECK(im_peer_expand(&tree,view->rows[0].peer)==IM_PEER_OK);
        im_popup_id original=f.levels[1]->popup;
        old=tree.focused_peer;
        fault.fail_at=fault.call+k;
        bool replaced=im_peer_expand(&tree,view->rows[1].peer)==IM_PEER_OK;
        bool hit=fault.call>=fault.fail_at;
        fault.fail_at=0;
        if (!replaced) {
            ++failed;
            CHECK(f.depth==2 && manager.count==2 && view->expanded==0 && f.levels[1]->popup==original);
            CHECK(tree.focused_peer==old && im_peer_is_alive(&tree,old));
            key=(im_input_event){.kind=IM_INPUT_KEY_DOWN,.key='O',.mods=IM_INPUT_MOD_CTRL};
            bool before=toggle.checked;
            CHECK(im_menu_flyout_input(&f,&key,IM_ONE) && toggle.checked!=before);
            CHECK(im_peer_expand(&tree,view->rows[1].peer)==IM_PEER_OK);
        }
        CHECK(f.depth==2 && view->expanded==1 && !im_peer_is_alive(&tree,old));
        CHECK(tree.focused_peer==f.levels[1]->menu.rows[0].peer);
        CHECK(im_peer_collapse(&tree,view->rows[1].peer)==IM_PEER_OK && tree.focused_peer==view->rows[1].peer);
        im_menu_flyout_close(&f);
        im_popup_manager_destroy(&manager);
        im_peer_tree_destroy(&tree);
        CHECK(!fault.live);
        if (!hit) break;
    }
    CHECK(failed>=3);
    CHECK(!test_wrap_labels(&font, o.alloc));
    CHECK(!test_fallback_and_opening_focus(&font, o.alloc));
    CHECK(!check_device_of_an_opening(o) && !check_gallery_page(o));
    im_command_destroy(&toggle);
    free(data);
    return 0;
}
