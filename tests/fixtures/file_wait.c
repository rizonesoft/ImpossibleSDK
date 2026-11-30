/* file_wait <case>: src/file.c built with a controlled clock, Sleep and CreateFileW, so every try of a wait is seen.
   Each Sleep moves the clock on by a set step (no real time passes), and a hold this program keeps on its own file
   (an open with no sharing, which refuses every other open, its own too) can be released at a set clock time. Prints
   "<im_result> <opens of the file> <sleeps>" and exits 0, or exits 104 for an unknown case. */
#include <impossible/file.h>
#include <impossible/text.h>
#include <windows.h>

static uint64_t clock_ms, step_ms = 4, release_at;
static unsigned sleeps, opens;
static HANDLE held = INVALID_HANDLE_VALUE;
static const wchar_t *watched;

static void release_if_due(void) {
    if (held != INVALID_HANDLE_VALUE && release_at && clock_ms >= release_at) CloseHandle(held), held = INVALID_HANDLE_VALUE;
}
static void fake_sleep(DWORD ms) { (void)ms, sleeps++, clock_ms += step_ms, release_if_due(); }
static BOOL fake_counter(LARGE_INTEGER *count) { return count->QuadPart = (LONGLONG)(clock_ms * 1000u), TRUE; }
static BOOL fake_frequency(LARGE_INTEGER *frequency) { return frequency->QuadPart = 1000000, TRUE; }
static bool same_wide(const wchar_t *a, const wchar_t *b) {
    while (*a && *a == *b) a++, b++;
    return *a == *b;
}
static HANDLE counted_open(const wchar_t *name, DWORD access, DWORD share, SECURITY_ATTRIBUTES *security, DWORD how, DWORD flags,
                           HANDLE from) {
    if (watched && same_wide(name, watched)) opens++;
    return CreateFileW(name, access, share, security, how, flags, from);
}
#define Sleep fake_sleep
#define QueryPerformanceCounter fake_counter
#define QueryPerformanceFrequency fake_frequency
#define CreateFileW counted_open
#include "../../src/file.c"
#undef CreateFileW

static void hold(const char *path) {
    wchar_t *wide = im_wide(path);
    held = wide ? CreateFileW(wide, GENERIC_READ, 0, NULL, OPEN_EXISTING, 0, NULL) : INVALID_HANDLE_VALUE;
    im_free(wide);
}

static void put(const char *path, const char *text) {
    wchar_t *wide = im_wide(path);
    HANDLE file = wide ? CreateFileW(wide, GENERIC_WRITE, 0, NULL, CREATE_ALWAYS, 0, NULL) : INVALID_HANDLE_VALUE;
    DWORD wrote = 0;
    if (file != INVALID_HANDLE_VALUE) WriteFile(file, text, (DWORD)im_length(text), &wrote, NULL), CloseHandle(file);
    im_free(wide);
}

int im_main(void) {
    int count;
    char **args = im_args(&count);
    if (!args || count < 3) return 104;
    const char *which = args[1], *path = args[2]; /* path: a file in a fresh folder of the test's */
    wchar_t *wide = im_wide(path);
    watched = wide;
    put(path, "old bytes");
    char *data = NULL;
    size_t length = 0;
    im_result result;
    if (im_equal(which, "read-held")) hold(path), result = im_read(path, 100, &data, &length);
    else if (im_equal(which, "read-released")) hold(path), release_at = 1000, result = im_read(path, 100, &data, &length);
    else if (im_equal(which, "read-released-past-the-wait")) {
        /* Steps of 7 ms wake at 1995 and then 2002: the hold ends during the sleep that crosses the 2 s wait, so a try
           after waking would succeed, and none may be made. */
        step_ms = 7, release_at = 2001, hold(path), result = im_read(path, 100, &data, &length);
    } else if (im_equal(which, "read-missing")) {
        im_text other = {0};
        im_add(&other, path), im_add(&other, ".missing");
        result = im_read(other.data, 100, &data, &length);
        im_text_free(&other);
    } else if (im_equal(which, "replace-released")) hold(path), release_at = 1000, result = im_write(path, "new bytes", 9, true, "w");
    else if (im_equal(which, "create-taken")) hold(path), result = im_write(path, "new bytes", 9, false, "w");
    else if (im_equal(which, "replace-leftover")) {
        im_text part = {0};
        im_add(&part, path), im_add(&part, ".w.part");
        put(part.data, "left by a write a scanner held");
        im_text_free(&part);
        result = im_write(path, "new bytes", 9, true, "w");
    } else return 104;
    if (result == IM_OK && data && !(length == 9 && !memcmp(data, "old bytes", 9))) result = (im_result)99; /* read wrong bytes */
    im_free(data);
    if (held != INVALID_HANDLE_VALUE) CloseHandle(held);
    im_text out = {0};
    im_add_number(&out, (uint64_t)result, 0), im_add(&out, " "), im_add_number(&out, opens, 0), im_add(&out, " ");
    im_add_number(&out, sleeps, 0), im_add(&out, "\n");
    bool good = !out.failed && im_print(out.data);
    im_text_free(&out), im_free(wide), im_args_free(args);
    return good ? 0 : 3;
}
