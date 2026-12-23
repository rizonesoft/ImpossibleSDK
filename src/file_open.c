#include <impossible/file.h>
#include <impossible/text.h>
#include <windows.h>

#ifdef IM_FILE_TEST_HOOKS
#include <impossible/file_test.h>
bool im_file_test_take(im_file_fault_kind kind); /* both in src/file.c */
im_file_test_stats *im_file_test_count(void);
#endif

enum { MOST_AT_ONCE = 1 << 30, LONGEST_PATH = 32768 };

/* Every reason apart. why() of file.c stays as it is: the calls there wait for a held file themselves and then fail. */
static im_result reason(DWORD error) {
    switch (error) {
    case ERROR_FILE_NOT_FOUND:
    case ERROR_PATH_NOT_FOUND: return IM_MISSING;
    case ERROR_FILE_EXISTS:
    case ERROR_ALREADY_EXISTS: return IM_EXISTS;
    case ERROR_SHARING_VIOLATION: return IM_SHARING_VIOLATION;
    case ERROR_LOCK_VIOLATION: return IM_LOCKED;
    case ERROR_ACCESS_DENIED: return IM_ACCESS_DENIED;
    case ERROR_INVALID_FUNCTION:
    case ERROR_NOT_SUPPORTED: return IM_UNSUPPORTED;
    default: return IM_FAILED;
    }
}

/* im_wide puts U+FFFD for each malformed byte, which could be the name of another file: a path with more of them than it
   spells out itself is refused. */
static im_result wide_path(const char *path, wchar_t **wide) {
    *wide = NULL;
    if (!path || !*path) return IM_INVALID;
    wchar_t *made = im_wide(path);
    if (!made) return IM_NO_MEMORY;
    size_t replaced = 0;
    for (const wchar_t *c = made; *c; c++) replaced += *c == 0xFFFD;
    for (const unsigned char *c = (const unsigned char *)path; replaced && *c; c++)
        if (c[0] == 0xEF && c[1] == 0xBF && c[2] == 0xBD) replaced--;
    if (replaced) return im_free(made), IM_INVALID;
    *wide = made;
    return IM_OK;
}

im_result im_file_open(const char *path, uint32_t access, uint32_t share, im_open_how how, uint32_t flags, im_file **out) {
    if (!out) return IM_INVALID;
    *out = NULL;
    static const struct { uint32_t ours; DWORD theirs; } rights[] = {
        {IM_ACCESS_READ, GENERIC_READ}, {IM_ACCESS_WRITE, GENERIC_WRITE}, {IM_ACCESS_APPEND, FILE_APPEND_DATA},
        {IM_ACCESS_DELETE, DELETE}, {IM_ACCESS_ATTRIBUTES, FILE_READ_ATTRIBUTES}, {IM_ACCESS_LIST, FILE_LIST_DIRECTORY},
        {IM_ACCESS_HOLD, FILE_TRAVERSE | FILE_READ_ATTRIBUTES}};
    if ((access & IM_ACCESS_APPEND) && (access & IM_ACCESS_WRITE)) return IM_INVALID; /* it could write anywhere */
    DWORD wanted = 0, make;
    for (size_t i = 0; i < sizeof rights / sizeof *rights; i++)
        if (access & rights[i].ours) wanted |= rights[i].theirs, access &= ~rights[i].ours;
    if (access || !wanted || share & ~7u || flags & ~3u) return IM_INVALID;
    switch (how) {
    case IM_OPEN_EXISTING: make = OPEN_EXISTING; break;
    case IM_OPEN_NEW: make = CREATE_NEW; break;
    case IM_OPEN_ALWAYS: make = OPEN_ALWAYS; break;
    default: return IM_INVALID;
    }
    DWORD shared = (share & IM_SHARE_READ ? FILE_SHARE_READ : 0u) | (share & IM_SHARE_WRITE ? FILE_SHARE_WRITE : 0u)
        | (share & IM_SHARE_DELETE ? FILE_SHARE_DELETE : 0u);
    DWORD special = (flags & IM_OPEN_FOLDER ? FILE_FLAG_BACKUP_SEMANTICS : 0u) | (flags & IM_OPEN_LINK ? FILE_FLAG_OPEN_REPARSE_POINT : 0u);
    wchar_t *wide;
    im_result result = wide_path(path, &wide);
    if (result != IM_OK) return result;
    HANDLE file = CreateFileW(wide, wanted, shared, NULL, make, FILE_ATTRIBUTE_NORMAL | special, NULL);
    if (file == INVALID_HANDLE_VALUE) result = reason(GetLastError());
    else *out = (im_file *)file;
    im_free(wide);
    return result;
}

im_result im_file_read(im_file *file, IM_MEMORY void *buffer, size_t capacity, size_t *got) {
    if (got) *got = 0;
    if (!file || !got || (!buffer && capacity)) return IM_INVALID;
    DWORD done = 0;
    if (!capacity) return IM_OK;
    do {
        if (!ReadFile((HANDLE)file, buffer, capacity > MOST_AT_ONCE ? MOST_AT_ONCE : (DWORD)capacity, &done, NULL)) {
            DWORD error = GetLastError();
            return error == ERROR_BROKEN_PIPE ? IM_OK : reason(error);
        }
    } while (!done && GetFileType((HANDLE)file) == FILE_TYPE_PIPE); /* a write of nothing to a pipe is not its end */
    *got = done;
    return IM_OK;
}

im_result im_file_write(im_file *file, const IM_MEMORY void *data, size_t length, size_t *wrote) {
    if (wrote) *wrote = 0;
    if (!file || !wrote || (!data && length)) return IM_INVALID;
    DWORD done = 0;
    if (!length) return IM_OK;
    DWORD part = length > MOST_AT_ONCE ? MOST_AT_ONCE : (DWORD)length;
#ifdef IM_FILE_TEST_HOOKS
    im_file_test_count()->write_calls++;
    if (im_file_test_take(IM_FILE_FAULT_WRITE) || im_file_test_take(IM_FILE_FAULT_WRITE_ZERO)) return IM_FAILED;
    if (im_file_test_take(IM_FILE_FAULT_DISK_FULL)) { /* half of the bytes still found room */
        if (part > 1 && WriteFile((HANDLE)file, data, part / 2, &done, NULL)) im_file_test_count()->disk_full_partial_bytes += done;
        return IM_FAILED;
    }
    if (part > 1 && im_file_test_take(IM_FILE_FAULT_WRITE_SHORT)) part /= 2;
#endif
    if (!WriteFile((HANDLE)file, data, part, &done, NULL)) return reason(GetLastError());
    *wrote = done;
    return done ? IM_OK : IM_FAILED;
}

im_result im_file_flush(im_file *file) {
    if (!file) return IM_INVALID;
#ifdef IM_FILE_TEST_HOOKS
    im_file_test_count()->flush_calls++;
    if (im_file_test_take(IM_FILE_FAULT_FLUSH)) return IM_FAILED;
#endif
    return FlushFileBuffers((HANDLE)file) ? IM_OK : reason(GetLastError());
}

void im_file_close(im_file *file) {
    if (file) CloseHandle((HANDLE)file);
}

im_result im_file_move(const char *from, const char *to, uint32_t flags) {
    if (flags & ~3u) return IM_INVALID;
    wchar_t *wide_from, *wide_to;
#ifdef IM_FILE_TEST_HOOKS
    im_file_test_count()->replace_calls++;
    if (im_file_test_take(IM_FILE_FAULT_REPLACE)) return IM_FAILED;
#endif
    im_result result = wide_path(from, &wide_from);
    if (result != IM_OK) return result;
    result = wide_path(to, &wide_to);
    if (result == IM_OK) {
        DWORD how = (flags & IM_MOVE_REPLACE ? MOVEFILE_REPLACE_EXISTING : 0u) | (flags & IM_MOVE_THROUGH ? MOVEFILE_WRITE_THROUGH : 0u);
        if (!MoveFileExW(wide_from, wide_to, how)) result = reason(GetLastError());
        im_free(wide_to);
    }
    im_free(wide_from);
    return result;
}

im_result im_file_delete(const char *path) {
    wchar_t *wide;
    im_result result = wide_path(path, &wide);
    if (result != IM_OK) return result;
    if (!DeleteFileW(wide)) result = reason(GetLastError());
    im_free(wide);
    return result;
}

/* A name of Windows may hold half of a surrogate pair, for which im_utf8 puts U+FFFD: that could be the name of another
   file, so it is refused. */
static im_result given(const wchar_t *wide, char **out) {
    *out = NULL;
    for (const wchar_t *c = wide; *c; c++) {
        if ((*c & 0xF800) != 0xD800) continue;
        if ((*c & 0x0400) || (c[1] & 0xFC00) != 0xDC00) return IM_INVALID;
        c++;
    }
    *out = im_utf8(wide);
    return *out ? IM_OK : IM_NO_MEMORY;
}

static uint32_t kind_of(DWORD attributes) {
    return (attributes & FILE_ATTRIBUTE_DIRECTORY ? IM_FILE_FOLDER : 0u) | (attributes & FILE_ATTRIBUTE_REPARSE_POINT ? IM_FILE_LINK : 0u);
}

im_result im_file_look(const char *path, uint32_t *kind) {
    if (!kind) return IM_INVALID;
    *kind = 0;
    wchar_t *wide;
    im_result result = wide_path(path, &wide);
    if (result != IM_OK) return result;
    DWORD attributes = GetFileAttributesW(wide);
    if (attributes == INVALID_FILE_ATTRIBUTES) result = reason(GetLastError());
    else *kind = kind_of(attributes);
    im_free(wide);
    return result;
}

static uint64_t since_1970(FILETIME time) {
    uint64_t us = ((uint64_t)time.dwHighDateTime << 32 | time.dwLowDateTime) / 10u, before = 11644473600000000u;
    return us > before ? us - before : 0;
}

struct im_listing {
    HANDLE search;
    WIN32_FIND_DATAW found;
    bool waiting; /* found holds a name that was not given yet */
    char *name;   /* what the last entry points at */
};

im_result im_listing_open(const char *folder, im_listing **out) {
    if (!out) return IM_INVALID;
    *out = NULL;
    if (!folder || !*folder) return IM_INVALID;
    im_text pattern = {0};
    bool drive = folder[1] == ':' && !folder[2]; /* C: is the current folder of the drive, C:\ its root */
    im_add(&pattern, folder), im_add(&pattern, drive ? "*" : "\\*");
    wchar_t *wide = NULL;
    im_result result = pattern.failed ? IM_NO_MEMORY : wide_path(pattern.data, &wide);
    im_text_free(&pattern);
    if (result != IM_OK) return result;
    im_listing *listing = im_alloc(sizeof *listing);
    if (!listing) return im_free(wide), IM_NO_MEMORY;
    listing->search = FindFirstFileW(wide, &listing->found);
    listing->waiting = listing->search != INVALID_HANDLE_VALUE;
    DWORD error = listing->waiting ? 0 : GetLastError();
    im_free(wide);
    /* ERROR_FILE_NOT_FOUND: the folder is there and holds no name, not even . and .., as the root of an empty disk */
    if (!listing->waiting && error != ERROR_FILE_NOT_FOUND) return im_free(listing), reason(error);
    *out = listing;
    return IM_OK;
}

static bool is_dots(const wchar_t *name) { return name[0] == L'.' && (!name[1] || (name[1] == L'.' && !name[2])); }

im_result im_listing_next(im_listing *listing, im_entry *entry) {
    if (entry) *entry = (im_entry){0};
    if (!listing || !entry) return IM_INVALID;
    if (listing->search == INVALID_HANDLE_VALUE) return IM_END;
    while (!listing->waiting || is_dots(listing->found.cFileName)) {
        listing->waiting = false; /* found was given, or is a dot name */
        if (!FindNextFileW(listing->search, &listing->found)) {
            DWORD error = GetLastError();
            return error == ERROR_NO_MORE_FILES ? IM_END : reason(error);
        }
        listing->waiting = true;
    }
    char *name;
    im_result result = given(listing->found.cFileName, &name);
    if (result == IM_INVALID) listing->waiting = false; /* without memory the name waits for the next call */
    if (result != IM_OK) return result;
    im_free(listing->name);
    listing->name = name, listing->waiting = false;
    *entry = (im_entry){.name = name, .kind = kind_of(listing->found.dwFileAttributes), .modified_us = since_1970(listing->found.ftLastWriteTime),
                        .size = (uint64_t)listing->found.nFileSizeHigh << 32 | listing->found.nFileSizeLow};
    return IM_OK;
}

void im_listing_close(im_listing *listing) {
    if (!listing) return;
    if (listing->search != INVALID_HANDLE_VALUE) FindClose(listing->search);
    im_free(listing->name);
    im_free(listing);
}

im_result im_file_modified(const char *path, uint64_t *modified_us) {
    if (!modified_us) return IM_INVALID;
    *modified_us = 0;
    if (!path || !*path) return IM_INVALID;
    size_t name = im_length(path);
    while (name && path[name - 1] != '\\' && path[name - 1] != '/') name--;
    if (!path[name]) return IM_INVALID;
    for (const char *c = path + name; *c; c++) /* the wildcards of a search: * ? and their older forms < > " */
        if (*c == '*' || *c == '?' || *c == '<' || *c == '>' || *c == '"') return IM_INVALID;
    wchar_t *wide;
    im_result result = wide_path(path, &wide);
    if (result != IM_OK) return result;
    WIN32_FIND_DATAW found;
    HANDLE search = FindFirstFileW(wide, &found);
    if (search == INVALID_HANDLE_VALUE) result = reason(GetLastError());
    else FindClose(search), *modified_us = since_1970(found.ftLastWriteTime);
    im_free(wide);
    return result;
}

im_result im_current_folder(char **path) {
    if (!path) return IM_INVALID;
    *path = NULL;
    for (DWORD room = GetCurrentDirectoryW(0, NULL);;) {
        if (!room) return reason(GetLastError());
        wchar_t *wide = im_alloc((size_t)room * sizeof *wide);
        if (!wide) return IM_NO_MEMORY;
        DWORD length = GetCurrentDirectoryW(room, wide);
        im_result result = !length ? reason(GetLastError()) : length < room ? given(wide, path) : IM_OK;
        im_free(wide);
        if (!length || length < room) return result;
        room = length; /* it grew meanwhile */
    }
}

im_result im_program_path(char **path) {
    if (!path) return IM_INVALID;
    *path = NULL;
    for (DWORD room = 512;; room *= 2) {
        wchar_t *wide = im_alloc((size_t)room * sizeof *wide);
        if (!wide) return IM_NO_MEMORY;
        DWORD length = GetModuleFileNameW(NULL, wide, room);
        im_result result = !length ? reason(GetLastError()) : length < room ? given(wide, path) : IM_FAILED;
        im_free(wide);
        if (!length || length < room || room >= LONGEST_PATH) return result;
    }
}

im_result im_environment(const char *name, char **value) {
    if (!value) return IM_INVALID;
    *value = NULL;
    wchar_t *key;
    im_result result = wide_path(name, &key);
    if (result != IM_OK) return result;
    for (DWORD room = GetEnvironmentVariableW(key, NULL, 0);;) { /* with its zero, so 1 for an empty value and 0 for none */
        if (!room) {
            DWORD error = GetLastError();
            result = error == ERROR_ENVVAR_NOT_FOUND ? IM_MISSING : reason(error);
            break;
        }
        wchar_t *wide = im_alloc((size_t)room * sizeof *wide);
        if (!wide) {
            result = IM_NO_MEMORY;
            break;
        }
        DWORD length = GetEnvironmentVariableW(key, wide, room);
        DWORD now = length ? 0 : GetEnvironmentVariableW(key, NULL, 0); /* no length: is it empty, or was it removed? */
        if (!length && now != 1) {
            im_free(wide);
            room = now;
            continue;
        }
        bool whole = length < room;
        if (whole) result = given(wide, value);
        im_free(wide);
        if (whole) break;
        room = length; /* it grew meanwhile */
    }
    im_free(key);
    return result;
}
