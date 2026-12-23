/* Impossible SDK: files and folders, with UTF-8 paths. Tier 0. */
#pragma once
#include <impossible/base.h>

#ifdef __cplusplus
extern "C" {
#endif

/* What became of a file operation. */
typedef enum im_result {
    IM_OK = 0,
    IM_EXISTS = 1,
    IM_MISSING = 2,
    IM_TOO_LARGE = 3,
    IM_FAILED = 4,
    IM_SHARING_VIOLATION = 5,
    IM_ACCESS_DENIED = 6,
    IM_NO_MEMORY = 7,
    IM_BUSY = 8,
    IM_INVALID = 9,
    IM_LOCKED = 10,      /* Another program locks this part of the file. */
    IM_UNSUPPORTED = 11, /* The place of the file has no such call, as a network share. */
    IM_END = 12          /* A listing has no more entries, or a pipe was closed. */
} im_result;

/* An open sequential file reader. Closed with im_file_reader_close. */
typedef struct im_file_reader im_file_reader;

/* An exclusive, crash-released cross-process file transaction guard. Released with im_file_lock_release. */
typedef struct im_file_lock im_file_lock;

/* The whole file in new memory, with a zero after it. Zeroes *data and *length on entry when non-NULL and leaves them
   NULL/0 on every failure. Refuses more than most bytes with IM_TOO_LARGE, returns IM_NO_MEMORY when path or buffer
   allocation fails, and IM_INVALID when path, data or length is NULL. A file another program holds or locks for a
   moment is waited out, for up to 2 s from the first refusal. */
im_result im_read(const char *path, size_t most, char **data, size_t *length);

/* Opens a file for sequential streaming reads with read, write and delete sharing. Zeroes *out when out is not NULL
   and leaves *out NULL on every failure. Refusals such as IM_SHARING_VIOLATION, IM_ACCESS_DENIED and IM_MISSING are
   returned immediately without waiting. */
im_result im_file_reader_open(const char *path, im_file_reader **out);

/* Reads up to capacity bytes into buffer and writes the byte count to *bytes_read (zeroed on entry when not NULL).
   Returns IM_OK with *bytes_read > 0 on data, IM_OK with *bytes_read == 0 at end of file or when capacity is zero,
   and a non-IM_OK status with *bytes_read == 0 immediately on read failure or invalid arguments. */
im_result im_file_reader_read(im_file_reader *reader, IM_MEMORY void *buffer, size_t capacity, size_t *bytes_read);

/* Closes the file handle and frees reader. Safe to call with NULL. */
void im_file_reader_close(im_file_reader *reader);

/* Writes a file so that it is there complete or not at all. With replace false
   it makes the file once: whoever is second gets IM_EXISTS, and a taken name found
   is not waited for. The unique part names the temporary file and must differ
   between callers; target or temporary names in the guarded transaction namespace
   (*.imtx-<hex>-<hex>-<hex>.part or *.lock) are refused with IM_INVALID. A name
   another program holds for a moment is waited out, for up to 2 s from the first refusal. */
im_result im_write(const char *path, const IM_MEMORY void *data, size_t length, bool replace, const char *unique);

/* Resolves and creates an isolated per-user local application data folder (<LOCALAPPDATA>\<app_name>, falling back
   to <USERPROFILE>\AppData\Local\<app_name> when LOCALAPPDATA is unset or empty). Zeroes *out_path on entry when
   non-NULL. Returns newly allocated UTF-8 memory in *out_path (freed with im_free) on IM_OK, IM_INVALID on invalid,
   reserved, short-name or traversal app_name or relative root, IM_MISSING when neither root variable is set,
   IM_ACCESS_DENIED on reparse points or permission refusal, or IM_NO_MEMORY on allocation failure. */
im_result im_app_data_dir(const char *app_name, char **out_path);

/* Acquires a cross-process, crash-released exclusive transaction guard keyed by path (using sidecar <resolved>.lock).
   Zeroes *out on entry when non-NULL. Resolves relative paths against the current directory, refuses path aliases
   (8.3 short names, trailing spaces/dots, ..), reserved names (*.lock, *.imtx-*.part), and reparse points along every
   ancestor, target or sidecar. Retries only sharing violations up to timeout_ms (0 attempts once with no sleep) and
   returns IM_BUSY on timeout. */
im_result im_file_lock_acquire(const char *path, uint32_t timeout_ms, im_file_lock **out);

/* Returns the guard's resolved absolute UTF-8 target path, valid until im_file_lock_release(lock), or NULL if lock
   is NULL. Pass this path to im_read or im_move inside a transaction so working-directory changes cannot redirect it. */
const char *im_file_lock_path(const im_file_lock *lock);

/* Atomically stages, flushes and replaces the locked target using a unique per-process reserved staging name
   (<resolved>.imtx-<tid>-<qpc>-<seq>.part) with CREATE_NEW collision retry. With replace false, returns IM_EXISTS
   without modifying an existing target. */
im_result im_file_lock_write(im_file_lock *lock, const IM_MEMORY void *data, size_t length, bool replace);

/* Removes abandoned staging files (<basename>.imtx-<8hex>-<16hex>-<8hex>.part) for the locked target while skipping
   directories, reparse points, overlapping basenames and unrelated files. Sets *removed_count (when non-NULL) to the
   number of files deleted; if any deletion fails, continues removing remaining matches and returns the first error. */
im_result im_file_lock_clean_abandoned(im_file_lock *lock, size_t *removed_count);

/* Releases the exclusive lock handle and frees lock. Safe to call with NULL. */
void im_file_lock_release(im_file_lock *lock);

/* One output file in an atomic directory publication (im_publish_dir). */
typedef struct im_publish_entry {
    const char *name;
    const IM_MEMORY void *data;
    size_t length;
} im_publish_entry;

/* Atomically publishes all count entries together into a fresh nonexistent destination directory dir_path.
   Validates dir_path, all ancestors, and every entry name (single safe component, no duplicates) before touching
   the filesystem, stages all entries into a unique private sibling directory (<resolved>.imtx-<tid>-<qpc>-<seq>.dir),
   writes and flushes each file (supporting per-output ImpossibleFileTest faults), and atomically renames the staging
   directory to dir_path without replacing an existing file, directory, or foreign replacement. On any failure before
   publication, cleans up only the private staging directory (preserving any existing dir_path untouched). Returns
   IM_OK on atomic publication, IM_EXISTS when dir_path already exists, IM_INVALID on invalid/duplicate arguments,
   IM_ACCESS_DENIED on reparse points or permission refusal, IM_MISSING if the parent directory is absent,
   IM_SHARING_VIOLATION on sharing refusal, IM_NO_MEMORY on allocation failure, or IM_FAILED on I/O failure. */
im_result im_publish_dir(const char *dir_path, const im_publish_entry *entries, size_t count);

/* Removes abandoned staging directories (<basename>.imtx-<8hex>-<16hex>-<8hex>.dir) for dir_path left by an
   interrupted or locked im_publish_dir call, skipping reparse points, non-directories, and unrelated entries.
   Sets *removed_count (when non-NULL) to the number of staging directories removed; if any removal fails,
   continues removing remaining matches and returns the first error. */
im_result im_publish_dir_clean_abandoned(const char *dir_path, size_t *removed_count);

/* Makes one folder; IM_OK too when it is there. */
im_result im_make_folder(const char *path);

/* Moves a file or folder within a disk. Never replaces: IM_EXISTS when the new path is taken, IM_INVALID when either
   path is NULL, and IM_NO_MEMORY without moving when wide-path allocation fails. */
im_result im_move(const char *from, const char *to);

/* Deletes a file, not a folder. */
im_result im_delete(const char *path);

/* Whether anything is at the path, file or folder. */
bool im_exists(const char *path);

/* Whether the path names a reparse point (symbolic link, junction or mount point). Returns false when the path is
   NULL, missing or cannot be queried. */
bool im_is_link(const char *path);

/* Calls each for every entry but . and .., until it gives false. */
im_result im_list(const char *path, bool (*each)(IM_CONTEXT void *user, const char *name, bool folder), IM_CONTEXT void *user);

/* All of standard input; IM_TOO_LARGE above most bytes, and IM_FAILED when it
   cannot be read or there is no memory. */
im_result im_read_input(size_t most, char **data, size_t *length);

/* Microseconds since 1970, UTC. */
uint64_t im_now(void);

/* The calls below open, write, rename and list step by step, for a program that decides itself how long it waits for a
   file and in which order it writes, flushes and renames. Each is one try, never repeated for a held file, and says why
   it was refused: a held file (IM_SHARING_VIOLATION) apart from a missing permission. The calls above wait or do a whole
   save. A path that is not whole UTF-8 is IM_INVALID, so it never means another file's name; so are a NULL argument, an
   empty path and a flag that is not named here. IM_NO_MEMORY is given before anything is done. */

/* An open file or folder. Closed with im_file_close. */
typedef struct im_file im_file;

/* What the program does with what it opens; put together with |. */
typedef enum im_access {
    IM_ACCESS_READ = 1,       /* Reads the bytes. */
    IM_ACCESS_WRITE = 2,      /* Writes and flushes; needed to flush a folder too. */
    IM_ACCESS_APPEND = 4,     /* Writes at the end only, also while others append, and flushes. IM_INVALID with WRITE. */
    IM_ACCESS_DELETE = 8,     /* May delete or rename, and is refused while someone does not share that. */
    IM_ACCESS_ATTRIBUTES = 16, /* Looks at it alone. Such a handle holds nothing: im_share does not count for it. */
    IM_ACCESS_LIST = 32,      /* Lists a folder. */
    IM_ACCESS_HOLD = 64       /* Keeps the name under im_share with the least right: to pass through the folder. */
} im_access;

/* What others may do meanwhile; put together with |. 0 lets nobody else open it. Alone with IM_ACCESS_ATTRIBUTES it
   holds nothing. */
typedef enum im_share {
    IM_SHARE_READ = 1,  /* Others may read. */
    IM_SHARE_WRITE = 2, /* Others may write. */
    IM_SHARE_DELETE = 4 /* Without it the name cannot be renamed or deleted while the handle is open. */
} im_share;

/* Whether the file is made. */
typedef enum im_open_how {
    IM_OPEN_EXISTING = 0, /* It has to be there: IM_MISSING when it is not. */
    IM_OPEN_NEW = 1,      /* Makes it, for one caller only: whoever is second gets IM_EXISTS. */
    IM_OPEN_ALWAYS = 2    /* Opens it, or makes it when it is not there. */
} im_open_how;

/* What may be opened; put together with |. */
typedef enum im_open_flag {
    IM_OPEN_FOLDER = 1, /* A folder too. */
    IM_OPEN_LINK = 2    /* A link or junction as itself, never what it leads to. */
} im_open_flag;

/* Opens or makes a file, or opens a folder. *out is NULL on every failure. IM_SHARING_VIOLATION: another program holds
   it. IM_ACCESS_DENIED: no permission, or the file is just being deleted. IM_LOCKED, IM_EXISTS, IM_MISSING (the folder
   above it too) and IM_FAILED as they say. */
im_result im_file_open(const char *path, uint32_t access, uint32_t share, im_open_how how, uint32_t flags, im_file **out);

/* Reads up to capacity bytes (at most 1 GB in one call). IM_OK with *got 0 is the end of the file. A pipe is waited
   for while its other end is open: IM_END says that it was closed and all was read, and *got 0 only that a write of
   nothing came. IM_LOCKED: another program locks this part; the same call may be made again. */
im_result im_file_read(im_file *file, IM_MEMORY void *buffer, size_t capacity, size_t *got);

/* Writes in one call to the system, which may take a part of the bytes: *wrote says how many. IM_OK takes at least one
   when length is not 0. After a failure *wrote is 0 and nothing is known of the bytes of this call. */
im_result im_file_write(im_file *file, const IM_MEMORY void *data, size_t length, size_t *wrote);

/* Has the disk hold what was written, or the names of a folder. IM_UNSUPPORTED where the place has no flush for it, as
   a folder of WSL opened from Windows. */
im_result im_file_flush(im_file *file);

/* Closes it. Safe to call with NULL. */
void im_file_close(im_file *file);

/* What a move may do; put together with |. */
typedef enum im_move_flag {
    IM_MOVE_REPLACE = 1, /* Takes the place of a file that is there; without it that is IM_EXISTS. */
    IM_MOVE_THROUGH = 2  /* Returns once the disk holds the move. */
} im_move_flag;

/* Renames a file or folder within a disk, in one step. */
im_result im_file_move(const char *from, const char *to, uint32_t flags);

/* Deletes a file, or a link to a file as itself. A folder, a junction and a link to a folder stay: IM_ACCESS_DENIED. */
im_result im_file_delete(const char *path);

/* What is at a path. */
typedef enum im_file_kind {
    IM_FILE_FOLDER = 1, /* A folder. */
    IM_FILE_LINK = 2    /* A link or junction, with IM_FILE_FOLDER when it leads to a folder. */
} im_file_kind;

/* Looks at a path without opening it, a link as itself. *kind is 0 for a plain file and on every failure. */
im_result im_file_look(const char *path, uint32_t *kind);

/* One name of a folder. */
typedef struct im_entry {
    const char *name;     /* Without its folder; good until the next call with the same listing. */
    uint32_t kind;        /* As im_file_look. */
    uint64_t modified_us; /* When it was last written, in microseconds since 1970 UTC; 0 for anything earlier. */
    uint64_t size;        /* In bytes. */
} im_entry;

/* A listing of a folder. Closed with im_listing_close. */
typedef struct im_listing im_listing;

/* Starts to list a folder. *out is NULL on every failure. */
im_result im_listing_open(const char *folder, im_listing **out);

/* The next name but . and .., with its details, for which no file is opened. IM_END when there is none left, which is
   never the answer to a listing that broke off. IM_INVALID: this one has no spelling in UTF-8 (half of a surrogate pair),
   and the next call goes on after it. After IM_NO_MEMORY the same call may be made again and gives the name it could not. After another failure it may be made again too, but whether a name is then left out is up to the place of
   the folder: start again where every name counts. *entry is empty unless IM_OK. */
im_result im_listing_next(im_listing *listing, im_entry *entry);

/* Closes it. Safe to call with NULL. */
void im_listing_close(im_listing *listing);

/* When the file, folder or link at a path was last written, as in im_entry, without opening it. A * or ? in its name is
   IM_INVALID. */
im_result im_file_modified(const char *path, uint64_t *modified_us);

/* The current folder, in new memory (im_free). This and the two below: IM_INVALID when it has no spelling in UTF-8. */
im_result im_current_folder(char **path);

/* The path of the running program, in new memory (im_free). */
im_result im_program_path(char **path);

/* A variable of the environment, in new memory (im_free). IM_MISSING when it is not set; one that is set to nothing is
   IM_OK and "". */
im_result im_environment(const char *name, char **value);

#ifdef __cplusplus
}
#endif
