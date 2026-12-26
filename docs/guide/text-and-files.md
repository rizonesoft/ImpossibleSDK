<!-- page: group="Guide" order=3 sources=include/impossible/text.h,include/impossible/file.h,include/impossible/file_test.h,include/impossible/clipboard.h,src/file.c,src/file_open.c,src/text.c,src/clipboard.c,tests/fixtures/test_clipboard_isolated.c reviewed=2026-12-26 -->
# Text and files

How do you read, build and save text? Paths and text are UTF-8 everywhere, `im_read` reads a whole file into memory, `im_file_reader` streams a file in bounded chunks, and a file you save with `im_write` is there complete or not at all. The step by step calls further down write in place, so there you order the steps yourself.

## What does it look like together?

This program reads a file, says how long it is, and keeps a copy.

```c program=copy_file tier=0
#include <impossible/file.h>
#include <impossible/text.h>

int im_main(void) {
    int count;
    char **args = im_args(&count);
    if (!args || count != 3) {
        im_print("copy_file <from> <to>\n");
        return 2;
    }
    char *data;
    size_t length;
    if (im_read(args[1], 64 << 20, &data, &length) != IM_OK) return 1;

    im_text said = {0};
    im_add_number(&said, length, 1);
    im_add(&said, " bytes\n");
    bool told = !said.failed && im_print(said.data);
    im_text_free(&said);

    im_result kept = im_write(args[2], data, length, true, "copy");
    im_free(data);
    im_args_free(args);
    return told && kept == IM_OK ? 0 : 1;
}
```

## Why does im_read ask for a limit?

So that a huge or endless file cannot take all the memory. It returns `IM_TOO_LARGE` and reads nothing more.

## How is a write safe?

`im_write` writes a temporary file beside the real one and renames it over. A program that is stopped in the middle leaves the old file whole. The last argument is part of the temporary name, so two writers at once need different ones (and must not start with `imtx-` or collide with the guarded transaction namespace). Check `im_is_link` when a tool must refuse symbolic links, junctions or mount points at a destination or ancestor path.

> [!TIP]
> With `replace` false, only one of several writers makes the file; the others get `IM_EXISTS`. That is a create-only race guard; for read-modify-write transactions, version checks, damaged-file quarantine and recovery after abandoned writes, use `im_file_lock_acquire` instead.

## How do programs store per-user data and coordinate safe saves?

Call `im_app_data_dir(app_name, &dir)` to resolve and create an isolated per-user local application folder (`<LOCALAPPDATA>\<app_name>`, falling back to `<USERPROFILE>\AppData\Local\<app_name>` when `LOCALAPPDATA` is unset or empty, never falling back to the current directory; free `dir` with `im_free(dir)`). It rejects invalid, reserved-device, short-name (`~N`), malformed-UTF-8 or traversal names with `IM_INVALID`, and refuses reparse points or ordinary files along the path.

Wrap multi-step save and recovery sequences in `im_file_lock_acquire(path, timeout_ms, &lock)` and `im_file_lock_release(lock)`. The guard opens a non-inheritable exclusive sidecar (`<resolved>.lock`) that Windows releases automatically if the holder crashes or is killed, resolves relative paths against the working directory at acquisition time (exposed via `im_file_lock_path(lock)` for `im_read` and `im_move`), refuses target path aliases (normalized target 8.3 short names, trailing spaces/dots, `..`), reserved names (`*.lock`, `*.imtx-*.part`) and ancestor/target/sidecar reparse points (note: under the fixed Tier 0 import budget without handle-relative NT opens, concurrent directory substitution between attribute inspection and opening remains outside the guarantee), and retries only sharing violations up to `timeout_ms` (`IM_BUSY` on expiry; permanent errors return immediately). Inside the lock, call `im_file_lock_clean_abandoned(lock, &removed)` to remove exact leftover `<basename>.imtx-<8hex>-<16hex>-<8hex>.part` staging files from crashed writers without touching overlapping basenames or unrelated files, and call `im_file_lock_write(lock, data, length, replace)` to stage, flush and replace atomically with unique per-process names.

To publish multiple related files together (for example a rendered PNG and its `layout.json` metadata) atomically into a fresh nonexistent output directory, pass an array of `im_publish_entry` records to `im_publish_dir(dir_path, entries, count)`. It validates `dir_path`, every ancestor, and every entry name (single safe component, no traversal/reserved/short/duplicate names) before touching the filesystem, stages all entries into a unique sibling directory (`<resolved>.imtx-<8hex>-<16hex>-<8hex>.dir`), writes and flushes every file, and publishes the directory with a single create-only `MoveFileExW` (`MOVEFILE_WRITE_THROUGH`, never `MOVEFILE_REPLACE_EXISTING`). Existing destinations or concurrent foreign replacements fail with `IM_EXISTS` without deleting or altering them, and ordinary failures remove only the private staging directory (preserving the same Tier 0 path-based reparse-point scope as `im_file_lock_write`). Call `im_publish_dir_clean_abandoned(dir_path, &removed)` to remove crash-leftover `<basename>.imtx-<8hex>-<16hex>-<8hex>.dir` staging folders without touching reparse points or unrelated entries.

For Windows test harnesses that need to verify failed read or move allocations, writes, partial-write disk-full (`IM_FILE_FAULT_DISK_FULL`), flushes, replacements, abandoned staging files, per-output faults in `im_publish_dir` (`im_file_test_fail_next_output`), or synchronized multi-process kills at transaction boundaries (`im_file_test_set_observer`), include [file_test.h](site:api-file_test.html) and link `ImpossibleFileTest` (available in `cmake/ImpossibleSDK.cmake` with `EXCLUDE_FROM_ALL`) in a separate test executable. `ImpossibleFileTest` embeds and forces the `.imtest` section so `tools/check_imports.py` and `tools/app_build.py` refuse to ship any binary linked with test hooks, while shipping `ImpossibleSDK` omits the hook symbols completely.

## How do I stream a large or live file?

Use `im_file_reader_open`, `im_file_reader_read` and `im_file_reader_close` when a file may be too large for memory or is still open for append by another writer. Consume only `*bytes_read` bytes per call, stop at end of file when `im_file_reader_read` returns `IM_OK` with `got == 0`, and treat any non-`IM_OK` return as an error rather than end of file:

```c program=stream_file tier=0
#include <impossible/file.h>
#include <impossible/text.h>

int im_main(void) {
    int count;
    char **args = im_args(&count);
    if (!args || count != 2) {
        if (args) im_args_free(args);
        return 2;
    }
    im_file_reader *reader = NULL;
    im_result opened = im_file_reader_open(args[1], &reader);
    im_args_free(args);
    if (opened != IM_OK) return opened == IM_SHARING_VIOLATION ? 3 : 1;
    char chunk[4096];
    size_t got = 0, lines = 0;
    im_result status = IM_OK;
    while ((status = im_file_reader_read(reader, chunk, sizeof chunk, &got)) == IM_OK && got > 0) {
        for (size_t i = 0; i < got; i++) {
            if (chunk[i] == '\n') lines++;
        }
    }
    im_file_reader_close(reader);
    if (status != IM_OK) return 1;
    im_text out = {0};
    im_add_number(&out, lines, 0), im_add(&out, "\n");
    bool printed = !out.failed && im_print(out.data);
    im_text_free(&out);
    return printed ? 0 : 1;
}
```

## What if my program decides for itself how to open, write and rename?

[file.h](site:api-file.html) has step by step calls for when the ones above decide too much: a lock file that one program makes and holds, a log that several programs append to, a listing with times and sizes, or a save with a wait of your own. `im_file_open` takes what you do with the file, what others may do meanwhile and whether it is made. Each call is one try and says why it was refused, so your program chooses what to wait for. This makes a file that only one program can have at a time:

```c program=one_holder tier=0
#include <impossible/file.h>

int im_main(void) {
    im_file *mine = NULL;
    im_result opened = im_file_open("holder.lock", IM_ACCESS_WRITE, 0, IM_OPEN_ALWAYS, 0, &mine);
    if (opened == IM_SHARING_VIOLATION) return im_print("Another program has it.\n") ? 3 : 1;
    if (opened != IM_OK) return 1;
    size_t wrote = 0;
    im_result written = im_file_write(mine, "held", 4, &wrote);
    if (written == IM_OK) written = im_file_flush(mine);
    im_file_close(mine);
    return written == IM_OK && wrote == 4 ? 0 : 1;
}
```

`im_file_write` may take a part of the bytes: go on with the rest. `im_listing_next` gives `IM_END` when no name is left, never for a listing that broke off. After a failure other than `IM_NO_MEMORY` a name may be left out, so start the listing again where every name counts. `IM_INVALID` is a name that UTF-8 cannot spell: the next call goes on after it.

## What if another program has the file open?

An indexer, an antivirus or a rename in progress can hold a file for a moment, or lock part of it. `im_read` and `im_write` wait that out, trying again every few milliseconds for up to 2 seconds from the first refusal, then give `IM_FAILED`. A write with `replace` false that finds its name taken is not held: it gives `IM_EXISTS` and does not wait. `im_file_reader_open` and `im_file_reader_read` never retry after a refusal: they return `IM_SHARING_VIOLATION`, `IM_ACCESS_DENIED`, `IM_MISSING` or `IM_FAILED` immediately (though `im_file_reader_read` still performs a synchronous read on the underlying handle).

## What does each result mean?

| Result | Meaning |
| --- | --- |
| `IM_OK` | Done |
| `IM_EXISTS` | There is one already |
| `IM_MISSING` | The file or its folder is not there |
| `IM_TOO_LARGE` | More than the limit you gave |
| `IM_FAILED` | Windows refused, or `im_read_input` ran out of memory |
| `IM_SHARING_VIOLATION` | Another program holds the file without sharing |
| `IM_ACCESS_DENIED` | Permission was refused, or a reparse point blocked isolation |
| `IM_NO_MEMORY` | Allocation failed (such as `im_read` path or buffer allocation) |
| `IM_BUSY` | Exclusive file transaction guard stayed held past `timeout_ms` |
| `IM_INVALID` | Invalid argument, a path that is not whole UTF-8 or a name that UTF-8 cannot spell, reserved/alias filename, or relative app-data root |
| `IM_LOCKED` | Another program locks this part of the file |
| `IM_UNSUPPORTED` | The place of the file has no such call |
| `IM_END` | A listing has no more names, or the other end of a pipe was closed and all was read |

## How do texts grow?

Start an `im_text` as `{0}` and add to it. When memory runs out it stays as it was and `failed` is set, so you can add many times and look once at the end. [text.h](site:api-text.html) has the rest.

## How do I read and write the clipboard?

Clipboard support lives in [clipboard.h](site:api-clipboard.html) at Tier 2, separate from Tier 1 `im_win_host_init` so Tier 1 window programs never pull Tier 2 imports. Use `im_clipboard_set_text` and `im_clipboard_get_text` for UTF-8 Unicode text, `im_clipboard_sequence`, `im_clipboard_try_set_text_if_seq`, and `im_clipboard_try_get_text_bounded` for single-attempt retries with zero-wait `OpenClipboard` acquisition guarded by sequence number and `cancel_flag` under the clipboard lock (reporting `IM_CLIPBOARD_ERR_CHANGED` when another program published first, `IM_CLIPBOARD_ERR_CANCELLED` when cancelled before the final atomic load preceding `EmptyClipboard()`, and writing directly into caller-owned memory with zero SDK heap allocation; non-NULL `owner` is UI-thread-only so worker-thread calls to both `im_clipboard_try_set_text_if_seq` and `im_clipboard_try_get_text_bounded` must pass `owner == NULL` to avoid racing with concurrent window close; reading a delayed-rendered `CF_UNICODETEXT` entry still synchronously invokes `WM_RENDERFORMAT` on the owning process via `GetClipboardData`, so callers that must never block on an unresponsive owner should run reads on a worker thread with `owner == NULL`), `im_clipboard_list_formats` to enumerate every offered format ID and complete name without triggering delayed rendering, `im_clipboard_get_format_size` to query one format's memory size, `im_clipboard_set_files` and `im_clipboard_get_files` for validated `CF_HDROP` file lists, `im_clipboard_set_private_with_text` and `im_clipboard_get_private` for a private format paired with a plain-text fallback, and `im_win_host_add_clipboard` to attach the Tier 2 clipboard callbacks onto an initialized `im_host` table. Busy clipboards wait a bounded time (under 1 second) before reporting `IM_CLIPBOARD_ERR_BUSY`. A copy that fails leaves the old content, but for two results of `im_clipboard_last_error`. `IM_CLIPBOARD_ERR_LOST`: Windows cleared the clipboard and refused the new content, so tell the person that both are gone. `IM_CLIPBOARD_ERR_PARTIAL`: the private format is there and its text is not. Try again by yourself only after `IM_CLIPBOARD_ERR_BUSY`, and not for ever. To test copy and paste without touching what a person copied, run the program with `tools/private_station.py`, which gives it and all that it starts a clipboard of their own. Malformed blocks are refused with `IM_CLIPBOARD_ERR_MALFORMED`.

This copies a text and says what became of it. Windows' own calls leave it to you to find out which of these happened:

```c from=tests/fixtures/test_clipboard_isolated.c
static const char *copy_and_say(im_window *window, const char *text, size_t length) {
    for (int attempt = 0; attempt < 2; attempt++) { /* each waits for about half a second */
        if (im_clipboard_set_text(window, text, length)) return "Copied.";
        if (im_clipboard_last_error() != IM_CLIPBOARD_ERR_BUSY) break;
    }
    switch (im_clipboard_last_error()) {
        case IM_CLIPBOARD_ERR_BUSY: return "Another program is using the clipboard. Try again.";
        case IM_CLIPBOARD_ERR_LOST: return "Nothing was copied, and what was on the clipboard before is gone. Copy again.";
        default: return "Nothing was copied. What was on the clipboard before is still there.";
    }
}
```

Nothing brings back what was there before an `IM_CLIPBOARD_ERR_LOST`: Windows gives a cleared clipboard to nobody. After an `IM_CLIPBOARD_ERR_PARTIAL` the private format can be pasted, so ask the person before you copy again.
