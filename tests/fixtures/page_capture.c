/* Impossible SDK: the capture program of a made-up program, for tests of tools/program_pages.py. It takes
   --design-state <state> --theme <dark|light> --scale <percent> --out <folder> and writes <state>-<theme>.png there. */
#include <impossible/base.h>
#include <impossible/file.h>
#include <impossible/text.h>
#include <windows.h>
#include "png.h"

static void *allocate(void *ctx, size_t size) { (void)ctx; return im_alloc(size); }
static void release(void *ctx, void *data, size_t size) { (void)ctx, (void)size; im_free(data); }

/* first-run is a good picture. The others are what the tool has to refuse. */
static const char *const states[] = {"first-run", "empty", "plain", "cut", "unsteady", "one-theme", "one-size", "twin", "stuck", "dark-size", "loud"};

static uint32_t at(int state, bool dark, int x, int y, int width, int height, unsigned unsteady) {
    if (state == 1) return 0;
    uint32_t ground = dark ? 0xFF202020u : 0xFFF3F3F3u, ink = dark ? 0xFFFFFFFFu : 0xFF1B1B1Bu;
    if (state == 2) return ground;
    if (state == 4 && x == 40 && y == 40) return 0xFF000000u | unsteady;
    int end = state == 3 ? height : height - 40; /* stripes that run over the edge, or stop before it */
    if (state == 6 && y < 60 && y >= 30 && x >= 100 && x < 200) return ink; /* unlike first-run; twin is the same */
    if (state >= 9 && y >= 30 && y < 36 && x >= 60 && x < 60 + state * 4) return ink;
    if (y >= 40 && y < end && x >= 40 && x < width - 40 && x / 8 % 2) return ink;
    return y < 20 && y > 2 ? ground - (uint32_t)(y / 2) * 0x010101u : ground;
}

int im_main(void) {
    int count = 0;
    char **args = im_args(&count);
    if (!args) return 1;
    if (count != 9 || !im_equal(args[1], "--design-state") || !im_equal(args[3], "--theme") || !im_equal(args[5], "--scale") ||
        !(im_equal(args[6], "200") || im_equal(args[6], "100")) || !im_equal(args[7], "--out"))
        return 2;
    int state = -1;
    for (int i = 0; i < (int)(sizeof states / sizeof *states); i++)
        if (im_equal(args[2], states[i])) state = i;
    if (state < 0) return 2;
    wchar_t home[512]; /* the settings of a real person would stand in the picture */
    DWORD n = GetEnvironmentVariableW(L"LOCALAPPDATA", home, 512);
    if (n < 5 || n >= 512 || home[n - 5] != L'\\' || home[n - 4] != L'h' || home[n - 3] != L'o' || home[n - 2] != L'm' || home[n - 1] != L'e') return 3;
    wchar_t who[8]; /* and so would their name */
    if (GetEnvironmentVariableW(L"USERNAME", who, 8) != 6 || who[0] != L'p' || who[5] != L'n') return 4;
    if (state == 8) Sleep(INFINITE);
    if (state == 10) { /* more words than anybody keeps */
        char line[1024];
        memset(line, 'x', sizeof line);
        for (int i = 0; i < 4096; i++) WriteFile(GetStdHandle(STD_OUTPUT_HANDLE), line, sizeof line, &(DWORD){0}, NULL);
    }
    bool half = im_equal(args[6], "100") && state != 6 && !(state == 9 && im_equal(args[4], "dark"));
    int width = half ? 200 : 400, height = half ? 150 : 300;
    uint32_t *pixels = im_alloc((size_t)width * (size_t)height * 4);
    if (!pixels) return 1;
    bool dark = im_equal(args[4], "dark") && state != 5;
    LARGE_INTEGER now;
    QueryPerformanceCounter(&now);
    unsigned unsteady = (unsigned)now.QuadPart & 0xFFFFFFu;
    for (int y = 0; y < height; y++)
        for (int x = 0; x < width; x++) pixels[y * width + x] = at(state, dark, x, y, width, height, unsteady);
    im_image image = {width, height, width * 4, IM_PIXEL_BGRA8, (uint8_t *)pixels, (size_t)width * (size_t)height * 4};
    im_png_alloc alloc = {allocate, release, NULL};
    uint8_t *png = NULL;
    size_t size = 0;
    im_text path = {0};
    im_add(&path, args[8]), im_add(&path, "\\"), im_add(&path, args[2]), im_add(&path, "-"), im_add(&path, args[4]), im_add(&path, ".png");
    if (path.failed || im_png_encode(&image, NULL, &alloc, &png, &size) != IM_IMAGE_OK) return 1;
    return im_write(path.data, png, size, false, "page") == IM_OK ? 0 : 1;
}
