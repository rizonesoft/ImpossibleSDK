/* file_open_test <folder>: the step by step calls of include/impossible/file.h on Windows, in an empty folder. Refusals are real ones where Windows
   can be made to give them. A write that takes a part, a listing that breaks off, a place without a flush and memory
   that runs out are planted at the calls below src/file_open.c. Prints the line of the first check that fails and exits 1.
   file_open_test --link <folder> looks at a junction in it, --exit <code> ends through im_exit, and --error <text> writes to standard error. */
#include <impossible/file.h>
#include <impossible/text.h>
#include <windows.h>

static DWORD planted;      /* the error of the next planted call, 0 for none */
static DWORD last_planted; /* what GetLastError says after it */
static DWORD part;         /* the most a planted write takes */
static bool take_part, no_text;
static const wchar_t *env_later; /* what the variable is set to between its size and its value; L"-" removes it */

static bool fails(void) { return last_planted = planted, planted = 0, last_planted != 0; }
static DWORD planted_error(void) {
    DWORD error = last_planted ? last_planted : GetLastError();
    last_planted = 0;
    return error;
}
static BOOL planted_write(HANDLE file, const void *data, DWORD length, DWORD *wrote, OVERLAPPED *overlapped) {
    if (fails()) return *wrote = 0, FALSE;
    if (take_part && length > part) length = part;
    if (!length) return *wrote = 0, TRUE;
    return WriteFile(file, data, length, wrote, overlapped);
}
static BOOL planted_flush(HANDLE file) { return fails() ? FALSE : FlushFileBuffers(file); }
static HANDLE planted_first(const wchar_t *pattern, WIN32_FIND_DATAW *found) {
    return fails() ? INVALID_HANDLE_VALUE : FindFirstFileW(pattern, found);
}
static BOOL planted_next(HANDLE search, WIN32_FIND_DATAW *found) { return fails() ? FALSE : FindNextFileW(search, found); }
static DWORD planted_env(const wchar_t *name, wchar_t *value, DWORD room) {
    if (value && env_later) SetEnvironmentVariableW(name, env_later[0] == L'-' ? NULL : env_later), env_later = NULL;
    return GetEnvironmentVariableW(name, value, room);
}
static char *planted_utf8(const wchar_t *text) { return no_text ? (no_text = false, NULL) : im_utf8(text); }

#define WriteFile planted_write
#define FlushFileBuffers planted_flush
#define FindFirstFileW planted_first
#define FindNextFileW planted_next
#define GetLastError planted_error
#define GetEnvironmentVariableW planted_env
#define im_utf8 planted_utf8
#include "../../src/file_open.c"
#undef WriteFile
#undef FlushFileBuffers
#undef FindFirstFileW
#undef FindNextFileW
#undef GetLastError
#undef GetEnvironmentVariableW
#undef im_utf8

static int fail_at(int line) {
    im_text t = {0};
    im_add(&t, "line "), im_add_number(&t, (uint64_t)line, 0), im_add(&t, "\n");
    if (!t.failed) im_print(t.data);
    return 1;
}
#define CHECK(good) do { if (!(good)) return fail_at(__LINE__); } while (0)

static char *in_folder(const char *folder, const char *name) {
    im_text t = {0};
    im_add(&t, folder), im_add(&t, "/"), im_add(&t, name);
    return t.data;
}

static im_result open_plain(const char *path, uint32_t access, uint32_t share, im_open_how how, im_file **out) {
    return im_file_open(path, access, share, how, 0, out);
}

static int files(const char *folder) {
    enum { ALL = IM_SHARE_READ | IM_SHARE_WRITE | IM_SHARE_DELETE };
    char *a = in_folder(folder, "a"), *b = in_folder(folder, "b"), *deep = in_folder(folder, "none/a"), bytes[8];
    im_file *h = (im_file *)1, *other = NULL;
    size_t n = 99;
    CHECK(a && b && deep);
    CHECK(open_plain(a, IM_ACCESS_READ, ALL, IM_OPEN_EXISTING, &h) == IM_MISSING && !h);
    CHECK(open_plain(deep, IM_ACCESS_WRITE, 0, IM_OPEN_NEW, &h) == IM_MISSING && !h);
    CHECK(open_plain(a, IM_ACCESS_WRITE, IM_SHARE_READ, IM_OPEN_NEW, &h) == IM_OK && h);
    /* held: reading is shared, writing and deleting are not */
    CHECK(open_plain(a, IM_ACCESS_WRITE, ALL, IM_OPEN_EXISTING, &other) == IM_SHARING_VIOLATION && !other);
    CHECK(im_file_delete(a) == IM_SHARING_VIOLATION && im_file_move(a, b, 0) == IM_SHARING_VIOLATION);
    CHECK(open_plain(a, IM_ACCESS_WRITE, ALL, IM_OPEN_NEW, &other) == IM_EXISTS && !other);
    CHECK(im_file_write(h, "abcdef", 6, &n) == IM_OK && n == 6);
    CHECK(im_file_write(h, NULL, 0, &n) == IM_OK && n == 0);
    /* a part: the caller goes on with the rest */
    take_part = true, part = 2;
    CHECK(im_file_write(h, "ghi", 3, &n) == IM_OK && n == 2);
    part = 0;
    CHECK(im_file_write(h, "i", 1, &n) == IM_FAILED && n == 0);
    take_part = false, planted = ERROR_DISK_FULL;
    CHECK(im_file_write(h, "i", 1, &n) == IM_FAILED && n == 0);
    CHECK(im_file_flush(h) == IM_OK);
    planted = ERROR_DISK_FULL;
    CHECK(im_file_flush(h) == IM_FAILED);
    planted = ERROR_INVALID_FUNCTION;
    CHECK(im_file_flush(h) == IM_UNSUPPORTED);
    planted = ERROR_NOT_SUPPORTED;
    CHECK(im_file_flush(h) == IM_UNSUPPORTED);
    im_file_close(h);
    CHECK(open_plain(a, IM_ACCESS_APPEND, ALL, IM_OPEN_ALWAYS, &h) == IM_OK && im_file_write(h, "i", 1, &n) == IM_OK);
    CHECK(im_file_flush(h) == IM_OK);
    im_file_close(h);
    CHECK(open_plain(a, IM_ACCESS_READ, ALL, IM_OPEN_EXISTING, &h) == IM_OK);
    CHECK(im_file_read(h, bytes, 0, &n) == IM_OK && n == 0);
    CHECK(im_file_read(h, bytes, 8, &n) == IM_OK && n == 8 && !memcmp(bytes, "abcdefgh", 8));
    wchar_t *wide = im_wide(a);
    HANDLE locks = CreateFileW(wide, GENERIC_READ | GENERIC_WRITE, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE, NULL, OPEN_EXISTING, 0, NULL);
    im_free(wide);
    CHECK(locks != INVALID_HANDLE_VALUE && LockFile(locks, 8, 0, 1, 0));
    CHECK(im_file_read(h, bytes, 8, &n) == IM_LOCKED && n == 0);
    CHECK(UnlockFile(locks, 8, 0, 1, 0) && CloseHandle(locks));
    CHECK(im_file_read(h, bytes, 8, &n) == IM_OK && n == 1 && bytes[0] == 'i');
    CHECK(im_file_read(h, bytes, 8, &n) == IM_OK && n == 0);
    CHECK(im_file_write(h, "x", 1, &n) == IM_ACCESS_DENIED && n == 0);
    im_file_close(h), im_file_close(NULL);
    /* moves: b is another file */
    CHECK(open_plain(b, IM_ACCESS_WRITE, 0, IM_OPEN_NEW, &h) == IM_OK);
    im_file_close(h);
    CHECK(im_file_move(a, b, IM_MOVE_THROUGH) == IM_EXISTS);
    CHECK(im_file_move(a, b, IM_MOVE_THROUGH | IM_MOVE_REPLACE) == IM_OK);
    CHECK(im_file_move(a, b, 0) == IM_MISSING && im_file_delete(a) == IM_MISSING);
    CHECK(im_file_delete(b) == IM_OK);
    /* a path that is not UTF-8 is refused by every call, and the file whose name it would turn into stays */
    char *whole = in_folder(folder, "q\xEF\xBF\xBDz"), *torn = in_folder(folder, "q\xFFz");
    uint32_t kind;
    uint64_t when;
    im_listing *listing;
    CHECK(whole && torn && open_plain(whole, IM_ACCESS_WRITE, 0, IM_OPEN_NEW, &h) == IM_OK);
    im_file_close(h);
    CHECK(im_file_delete(torn) == IM_INVALID && im_file_move(torn, b, 0) == IM_INVALID && im_file_move(whole, torn, IM_MOVE_REPLACE) == IM_INVALID);
    CHECK(open_plain(torn, IM_ACCESS_READ, ALL, IM_OPEN_EXISTING, &h) == IM_INVALID && im_file_look(torn, &kind) == IM_INVALID);
    CHECK(im_file_modified(torn, &when) == IM_INVALID && im_listing_open(torn, &listing) == IM_INVALID);
    CHECK(im_file_look(whole, &kind) == IM_OK && im_file_delete(whole) == IM_OK);
    im_free(whole), im_free(torn);
    im_free(a), im_free(b), im_free(deep);
    return 0;
}

static int pipes(void) {
    HANDLE from, to;
    char bytes[8];
    size_t n = 99;
    /* nothing, then more: not the end. A pipe of messages, for a plain one drops a queued write of nothing. */
    im_text name = {0};
    im_add(&name, "\\\\.\\pipe\\im-file-open-test-"), im_add_number(&name, GetCurrentProcessId(), 0);
    wchar_t *wide = im_wide(name.data);
    CHECK(wide);
    from = CreateNamedPipeW(wide, PIPE_ACCESS_INBOUND, PIPE_TYPE_MESSAGE | PIPE_READMODE_MESSAGE, 1, 64, 64, 0, NULL);
    to = CreateFileW(wide, GENERIC_WRITE, 0, NULL, OPEN_EXISTING, 0, NULL);
    DWORD none;
    CHECK(from != INVALID_HANDLE_VALUE && to != INVALID_HANDLE_VALUE);
    CHECK(WriteFile(to, "", 0, &none, NULL) && WriteFile(to, "cd", 2, &none, NULL));
    CHECK(im_file_read((im_file *)from, bytes, 8, &n) == IM_OK && n == 0);
    CHECK(im_file_read((im_file *)from, bytes, 8, &n) == IM_OK && n == 2 && bytes[0] == 'c');
    CHECK(CloseHandle(to) && im_file_read((im_file *)from, bytes, 8, &n) == IM_END && n == 0 && CloseHandle(from));
    im_free(wide), im_text_free(&name);
    CHECK(CreatePipe(&from, &to, NULL, 0));
    CHECK(im_file_write((im_file *)to, "ab", 2, &n) == IM_OK && n == 2 && CloseHandle(to));
    CHECK(im_file_read((im_file *)from, bytes, 8, &n) == IM_OK && n == 2);
    CHECK(im_file_read((im_file *)from, bytes, 8, &n) == IM_END && n == 0); /* closed: the end, no failure */
    CHECK(CloseHandle(from) && im_file_read((im_file *)from, bytes, 8, &n) == IM_FAILED);
    return 0;
}

static int folders(const char *folder) {
    enum { HOLD = IM_SHARE_READ | IM_SHARE_WRITE, NAMES = 40 };
    char *sub = in_folder(folder, "sub"), *away = in_folder(folder, "away"), *star = in_folder(folder, "sub/f0*"), *none = in_folder(folder, "none"),
         *slash = in_folder(folder, "sub/");
    im_file *h = NULL;
    im_listing *listing = NULL;
    im_entry entry;
    uint32_t kind = 99;
    uint64_t when = 0, now = im_now();
    size_t n;
    CHECK(sub && away && star && none && slash && im_make_folder(sub) == IM_OK);
    CHECK(im_file_look(sub, &kind) == IM_OK && kind == IM_FILE_FOLDER);
    CHECK(im_file_look(none, &kind) == IM_MISSING && kind == 0);
    CHECK(im_file_open(sub, IM_ACCESS_READ, HOLD, IM_OPEN_EXISTING, 0, &h) == IM_ACCESS_DENIED && !h);
    CHECK(im_file_open(sub, IM_ACCESS_LIST | IM_ACCESS_ATTRIBUTES | IM_ACCESS_WRITE, HOLD, IM_OPEN_EXISTING, IM_OPEN_FOLDER | IM_OPEN_LINK, &h) == IM_OK);
    CHECK(im_file_move(sub, away, 0) == IM_SHARING_VIOLATION); /* held: it keeps its name */
    CHECK(im_file_flush(h) == IM_OK);
    im_file_close(h);
    CHECK(im_file_move(sub, away, 0) == IM_OK && im_file_move(away, sub, 0) == IM_OK);
    CHECK(im_file_open(sub, IM_ACCESS_HOLD, HOLD, IM_OPEN_EXISTING, IM_OPEN_FOLDER, &h) == IM_OK);
    CHECK(im_file_move(sub, away, 0) == IM_SHARING_VIOLATION);
    im_file_close(h); /* to look alone holds nothing */
    CHECK(im_file_open(sub, IM_ACCESS_ATTRIBUTES, HOLD, IM_OPEN_EXISTING, IM_OPEN_FOLDER, &h) == IM_OK);
    CHECK(im_file_move(sub, away, 0) == IM_OK && im_file_move(away, sub, 0) == IM_OK);
    im_file_close(h);
    CHECK(im_listing_open(none, &listing) == IM_MISSING && !listing);
    CHECK(im_listing_open(sub, &listing) == IM_OK && im_listing_next(listing, &entry) == IM_END && !entry.name);
    im_listing_close(listing), im_listing_close(NULL);
    for (int i = 0; i < NAMES; i++) {
        char name[] = "sub/f00";
        name[5] = (char)('0' + i / 10), name[6] = (char)('0' + i % 10);
        char *path = in_folder(folder, name);
        CHECK(path && open_plain(path, IM_ACCESS_WRITE, 0, IM_OPEN_NEW, &h) == IM_OK);
        CHECK(!i || (im_file_write(h, folder, (size_t)i % 7 + 1, &n) == IM_OK && n));
        im_file_close(h), im_free(path);
    }
    uint64_t seen = 0;
    CHECK(im_listing_open(sub, &listing) == IM_OK);
    for (int count = 0; count < NAMES; count++) {
        if (count == 5) no_text = true;                     /* no memory for a name */
        if (count == 5) CHECK(im_listing_next(listing, &entry) == IM_NO_MEMORY && !entry.name);
        if (count == 9) planted = ERROR_NETNAME_DELETED;    /* the share went away */
        if (count == 9) CHECK(im_listing_next(listing, &entry) == IM_FAILED && !entry.name);
        if (count == 12) planted = ERROR_SHARING_VIOLATION;
        if (count == 12) CHECK(im_listing_next(listing, &entry) == IM_SHARING_VIOLATION);
        CHECK(im_listing_next(listing, &entry) == IM_OK && im_length(entry.name) == 3 && entry.name[0] == 'f' && entry.kind == 0);
        int i = (entry.name[1] - '0') * 10 + entry.name[2] - '0';
        CHECK(i >= 0 && i < NAMES && !(seen >> i & 1) && entry.size == (i ? (uint64_t)i % 7 + 1 : 0));
        CHECK(entry.modified_us + 60000000u > now && entry.modified_us < now + 60000000u);
        seen |= (uint64_t)1 << i;
    }
    CHECK(im_listing_next(listing, &entry) == IM_END && im_listing_next(listing, &entry) == IM_END);
    im_listing_close(listing);
    CHECK(im_file_modified(sub, &when) == IM_OK && when + 60000000u > now && when < now + 60000000u);
    CHECK(im_file_modified(star, &when) == IM_INVALID && !when && im_file_modified(slash, &when) == IM_INVALID);
    CHECK(im_file_modified(none, &when) == IM_MISSING);
    im_free(sub), im_free(away), im_free(star), im_free(none), im_free(slash);
    return 0;
}

/* A name with half of a surrogate pair, beside the name that it would be read as: only the second one is given. */
static int unspelled(const char *folder) {
    char *text = in_folder(folder, "odd"), *path = in_folder(folder, "odd/q\xEF\xBF\xBDz");
    im_file *h;
    im_listing *listing;
    im_entry entry;
    CHECK(text && path && im_make_folder(text) == IM_OK && open_plain(path, IM_ACCESS_WRITE, 0, IM_OPEN_NEW, &h) == IM_OK);
    im_file_close(h);
    wchar_t *wide = im_wide(path);
    CHECK(wide);
    wide[lstrlenW(wide) - 2] = 0xD800;
    HANDLE odd = CreateFileW(wide, GENERIC_WRITE, 0, NULL, CREATE_NEW, 0, NULL);
    CHECK(odd != INVALID_HANDLE_VALUE && CloseHandle(odd));
    int spelled = 0, refused = 0;
    CHECK(im_listing_open(text, &listing) == IM_OK);
    for (im_result r; (r = im_listing_next(listing, &entry)) != IM_END;) {
        CHECK(r == IM_INVALID ? !entry.name : r == IM_OK && im_equal(entry.name, "q\xEF\xBF\xBDz"));
        r == IM_OK ? spelled++ : refused++;
    }
    im_listing_close(listing);
    CHECK(spelled == 1 && refused == 1 && DeleteFileW(wide) && im_file_delete(path) == IM_OK);
    im_free(wide), im_free(path);
    /* a folder without any name, not even . and .., is empty and not missing */
    planted = ERROR_FILE_NOT_FOUND;
    CHECK(im_listing_open(text, &listing) == IM_OK && im_listing_next(listing, &entry) == IM_END && !entry.name);
    im_listing_close(listing), im_free(text);
    planted = ERROR_ACCESS_DENIED;
    CHECK(im_listing_open(folder, &listing) == IM_ACCESS_DENIED && !listing);
    /* C: is the current folder of the drive, which surroundings() set to the test's own, and not its root */
    char drive[] = {folder[0], ':', 0};
    bool own = false;
    CHECK(im_listing_open(drive, &listing) == IM_OK);
    im_result last;
    while ((last = im_listing_next(listing, &entry)) == IM_OK) own = own || im_equal(entry.name, "odd");
    im_listing_close(listing);
    CHECK(own && last == IM_END);
    wchar_t half[] = {L'a', 0xDC00, L'b', 0}, pair[] = {0xD83D, 0xDE00, 0};
    CHECK(SetEnvironmentVariableW(L"IM_FILE_OPEN_TEST", half) && im_environment("IM_FILE_OPEN_TEST", &text) == IM_INVALID && !text);
    CHECK(SetEnvironmentVariableW(L"IM_FILE_OPEN_TEST", pair) && im_environment("IM_FILE_OPEN_TEST", &text) == IM_OK && im_equal(text, "\xF0\x9F\x98\x80"));
    im_free(text);
    return 0;
}

static int surroundings(const char *folder) {
    char *text = NULL;
    wchar_t *wide = im_wide(folder);
    CHECK(wide && SetCurrentDirectoryW(wide) && im_current_folder(&text) == IM_OK && im_equal(text, folder));
    im_free(wide);
    im_free(text);
    CHECK(im_program_path(&text) == IM_OK && im_length(text) > 19 && im_equal(text + im_length(text) - 19, "\\file-open-test.exe"));
    im_free(text);
    CHECK(im_environment("IM_FILE_OPEN_TEST_NONE", &text) == IM_MISSING && !text);
    wchar_t large[1001];
    for (int i = 0; i < 1000; i++) large[i] = L'x';
    large[1000] = 0;
    CHECK(SetEnvironmentVariableW(L"IM_FILE_OPEN_TEST", large) && im_environment("IM_FILE_OPEN_TEST", &text) == IM_OK && im_length(text) == 1000);
    im_free(text);
    CHECK(SetEnvironmentVariableW(L"IM_FILE_OPEN_TEST", L"") && im_environment("IM_FILE_OPEN_TEST", &text) == IM_OK && text && !*text);
    im_free(text);
    /* changed between the two looks: removed is missing, never empty; emptied is empty; longer is whole */
    CHECK(SetEnvironmentVariableW(L"IM_FILE_OPEN_TEST", L"abc") && (env_later = L"-") && im_environment("IM_FILE_OPEN_TEST", &text) == IM_MISSING && !text);
    CHECK(SetEnvironmentVariableW(L"IM_FILE_OPEN_TEST", L"") && (env_later = L"-") && im_environment("IM_FILE_OPEN_TEST", &text) == IM_MISSING && !text);
    CHECK(SetEnvironmentVariableW(L"IM_FILE_OPEN_TEST", L"abc") && (env_later = L"") && im_environment("IM_FILE_OPEN_TEST", &text) == IM_OK && !*text);
    im_free(text);
    CHECK(SetEnvironmentVariableW(L"IM_FILE_OPEN_TEST", L"abc") && (env_later = L"longer") && im_environment("IM_FILE_OPEN_TEST", &text) == IM_OK && im_equal(text, "longer"));
    im_free(text);
    return 0;
}

static int refused_arguments(void) {
    im_file *h = (im_file *)1;
    size_t n = 1;
    uint32_t kind;
    CHECK(im_file_open(NULL, IM_ACCESS_READ, 0, IM_OPEN_EXISTING, 0, &h) == IM_INVALID && !h);
    CHECK(im_file_open("", IM_ACCESS_READ, 0, IM_OPEN_EXISTING, 0, &h) == IM_INVALID);
    CHECK(im_file_open("x", 0, 0, IM_OPEN_EXISTING, 0, &h) == IM_INVALID && im_file_open("x", 128, 0, IM_OPEN_EXISTING, 0, &h) == IM_INVALID);
    CHECK(im_file_open("x", IM_ACCESS_APPEND | IM_ACCESS_WRITE, 0, IM_OPEN_EXISTING, 0, &h) == IM_INVALID);
    CHECK(im_file_open("x", IM_ACCESS_READ, 8, IM_OPEN_EXISTING, 0, &h) == IM_INVALID);
    CHECK(im_file_open("x", IM_ACCESS_READ, 0, (im_open_how)3, 0, &h) == IM_INVALID);
    CHECK(im_file_open("x", IM_ACCESS_READ, 0, IM_OPEN_EXISTING, 4, &h) == IM_INVALID);
    CHECK(im_file_open("x", IM_ACCESS_READ, 0, IM_OPEN_EXISTING, 0, NULL) == IM_INVALID);
    CHECK(im_file_read(NULL, &n, 1, &n) == IM_INVALID && im_file_write(NULL, &n, 1, &n) == IM_INVALID && im_file_flush(NULL) == IM_INVALID);
    CHECK(im_file_move("x", NULL, 0) == IM_INVALID && im_file_move("x", "y", 4) == IM_INVALID && im_file_delete("") == IM_INVALID);
    CHECK(im_file_look("", &kind) == IM_INVALID && im_file_look("x", NULL) == IM_INVALID);
    CHECK(im_listing_open("", NULL) == IM_INVALID && im_listing_next(NULL, NULL) == IM_INVALID);
    CHECK(im_current_folder(NULL) == IM_INVALID && im_program_path(NULL) == IM_INVALID && im_environment("", NULL) == IM_INVALID);
    CHECK(!im_print_error(NULL));
    return 0;
}

/* folder holds one junction, link, that leads to a folder. */
static int links(const char *folder) {
    char *link = in_folder(folder, "link");
    uint32_t kind = 0;
    im_listing *listing = NULL;
    im_entry entry;
    im_file *h = NULL;
    CHECK(link && im_file_look(link, &kind) == IM_OK && kind == (IM_FILE_FOLDER | IM_FILE_LINK));
    CHECK(im_listing_open(folder, &listing) == IM_OK && im_listing_next(listing, &entry) == IM_OK);
    CHECK(im_equal(entry.name, "link") && entry.kind == (IM_FILE_FOLDER | IM_FILE_LINK) && im_listing_next(listing, &entry) == IM_END);
    im_listing_close(listing);
    CHECK(im_file_delete(link) == IM_ACCESS_DENIED && im_file_look(link, &kind) == IM_OK);
    CHECK(im_file_open(link, IM_ACCESS_ATTRIBUTES, IM_SHARE_READ | IM_SHARE_WRITE, IM_OPEN_EXISTING, IM_OPEN_FOLDER | IM_OPEN_LINK, &h) == IM_OK);
    BY_HANDLE_FILE_INFORMATION info;
    CHECK(GetFileInformationByHandle((HANDLE)h, &info) && info.dwFileAttributes & FILE_ATTRIBUTE_REPARSE_POINT);
    im_file_close(h);
    CHECK(im_file_open(link, IM_ACCESS_ATTRIBUTES, IM_SHARE_READ | IM_SHARE_WRITE, IM_OPEN_EXISTING, IM_OPEN_FOLDER, &h) == IM_OK);
    CHECK(GetFileInformationByHandle((HANDLE)h, &info) && !(info.dwFileAttributes & FILE_ATTRIBUTE_REPARSE_POINT));
    im_file_close(h), im_free(link);
    return 0;
}

int im_main(void) {
    int count;
    char **args = im_args(&count);
    if (!args || count < 2) return 104;
    if (count == 3 && im_equal(args[1], "--error")) return im_print_error(args[2]) ? 0 : 1;
    if (count == 3 && im_equal(args[1], "--exit")) im_exit((uint32_t)(args[2][0] - '0'));
    if (count == 3 && im_equal(args[1], "--link")) return links(args[2]);
    int bad = refused_arguments();
    if (!bad) bad = files(args[1]);
    if (!bad) bad = pipes();
    if (!bad) bad = folders(args[1]);
    if (!bad) bad = surroundings(args[1]);
    return bad ? bad : unspelled(args[1]);
}
