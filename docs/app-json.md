# The `app.json` Format

Every program built on Impossible SDK carries an `app.json` file at the root of its repository. It states the program's identity, version, Windows API tier, file associations, and operating-system needs in one checked format.

`tools/app_json.py` validates a single file (`python3 tools/app_json.py <path/to/app.json>`) or every immediate program folder under a directory (`python3 tools/app_json.py --all <folder>`). `tools/app_build.py` validates `app.json` during a build and measures each declared executable's imports against its declared tier.

## Forms

An `app.json` file is a UTF-8 JSON object with no duplicate keys and no unknown keys. It takes one of two forms.

### Single-program form

Used when a repository ships one executable (default `<name>.exe`).

| Field | Required | Type | Rule |
| --- | --- | --- | --- |
| `name` | yes | string | Package identifier: `^[A-Z][A-Za-z0-9]{1,39}$` (matches `tools/new_app.py`). |
| `label` | yes | string | Display name: 1 to 80 trimmed printable characters, no control characters. |
| `version` | yes | string | Strict `major.minor.patch` semver without leading zeros (for example `0.0.0`, `1.2.3`). |
| `tier` | yes | integer | Known tier number in `abi/tiers.json` (JSON boolean is rejected). |
| `opens` | yes | array | File types owned by this executable (may be empty `[]`). |
| `needs` | yes | array | Operating-system needs (may be empty `[]`). |
| `entry` | no | string | Explicit Windows executable filename ending in `.exe` (defaults to `<name>.exe`). |
| `icon` | no | string | Safe relative path to a `.ico`, `.png`, or `.bmp` icon file. |
| `publisher` | no | string | Publisher name: 1 to 120 trimmed printable characters, no control characters. |
| `limits` | with a window | object | What the program may take of time, memory and size (see `limits` below). |
| `page` | for public pages | object | What the README and the website of the program say (see `page` below). |

`programs` is forbidden in the single-program form.

### Multi-program form

Used when one package ships more than one executable (for example `Recto.exe` and `recto-cli.exe`).

| Field | Required | Type | Rule |
| --- | --- | --- | --- |
| `name` | yes | string | Package identifier: `^[A-Z][A-Za-z0-9]{1,39}$`. |
| `label` | yes | string | Package display name: 1 to 80 trimmed printable characters. |
| `version` | yes | string | Strict `major.minor.patch` semver without leading zeros. |
| `programs` | yes | array | Non-empty list of program objects (unique `name`, unique case-insensitive `entry`). |
| `opens` | no | array | Must be omitted or empty `[]` (file associations belong on each program entry). |
| `needs` | yes | array | Operating-system needs shared by the package (may be empty `[]`). |
| `icon` | no | string | Optional package icon path (`.ico`, `.png`, or `.bmp`). |
| `publisher` | no | string | Optional publisher name (1 to 120 trimmed printable characters). |
| `page` | for public pages | object | What the README and the website of the program say (see `page` below). |

Top-level `tier` and `entry` are forbidden when `programs` is present so every executable's tier is unambiguous.

Each object in `programs` has:

| Field | Required | Type | Rule |
| --- | --- | --- | --- |
| `name` | yes | string | Program identifier: `^[A-Za-z][A-Za-z0-9-]{1,39}$`, no `--` and no trailing `-`. |
| `entry` | yes | string | Safe Windows executable filename ending in `.exe`. |
| `tier` | yes | integer | Known tier number in `abi/tiers.json` (JSON boolean is rejected). |
| `label` | no | string | Optional display name for this executable (1 to 80 trimmed printable characters). |
| `opens` | no | array | Optional list of file types owned by this executable (defaults to `[]`). |
| `icon` | no | string | Optional icon path for this executable (`.ico`, `.png`, or `.bmp`). |
| `limits` | with a window | object | What this executable may take of time, memory and size (see `limits` below). |

## Field Rules

### `opens` (file associations)

Every file association has a single owning executable: the single program's `entry` in single-program form, or the declaring program's `entry` in multi-program form. Each item in `opens` is either:

- A lowercase extension string matching `^\.[a-z0-9](?:[a-z0-9._-]{0,30}[a-z0-9])?$` (no `..`, no trailing `.`, no path or registry-key separators `/`, `\`, `:`, `*`, `?`, `"`, `<`, `>`, `|`).
- An object with required `ext` (same grammar), optional `label` (1 to 80 trimmed printable characters), and optional `icon` (safe relative icon path). Unknown keys are rejected.

Duplicate extensions (compared case-insensitively across both string and object forms) are rejected within a program and across all entries in `programs`.

### `needs` (operating-system needs)

Each item in `needs` is an object matching `tools/new_app.py` and Impossible OS's `scripts/imports.py` consumer:

- `id` (required): lowercase ASCII letters, digits, and single dashes, 4 to 120 characters, containing at least one dash (`^[a-z0-9]+(?:-[a-z0-9]+)+$`), starting with `<package-name-lowercase>-` (matching `tools/new_app.py`'s `<program>-<thing>` convention so IDs never collide across packages in Impossible OS's global ledger), and unique within the file.
- `what` (required): 4 to 120 trimmed printable UTF-8 characters containing no Unicode control/format/surrogate characters, pipe (`|`), or backtick (`` ` ``).
- `fallback` (optional): 4 to 200 trimmed printable UTF-8 characters containing no Unicode control/format/surrogate characters, pipe (`|`), or backtick (`` ` ``).

Unknown keys in a `needs` item are rejected.

### `page` (public pages)

`tools/program_pages.py` writes the README parts of a program from these facts. All but `unreleased` are required once `page` is there. Text may not contain `<`, `>`, `[`, `]`, `|`, `` ` ``, `*`, `_`, `~` or `\`, holds no address and begins with a letter or a number, so that none of it becomes Markdown or HTML.

- `line`: what the program is, in one sentence of 20 to 160 characters.
- `topics`: 1 to 20 different GitHub topics of small letters, digits and dashes, 50 characters at most.
- `address`: the `https://` address of its website, or `null` while it has none.
- `repository`: its public `https://github.com/<owner>/<name>`, or `null` while it is not public.
- `highlights`: up to 8 sentences of 10 to 200 characters. May be empty.
- `screenshots`: up to 8 objects with `name` (small letters, digits and single dashes, 40 characters at most) and `alt` (what the picture shows, 20 to 300 characters). Each is stored as `docs/screenshots/<name>-light.png` and `docs/screenshots/<name>-dark.png`. The README shows each as large as the window is, half the size of the picture, or as wide as a narrower page. May be empty.
- `unreleased` (optional): `true` while the version is made and tested but not out. The pages then say that there is no release and offer no download. A text that names this version is refused, and a guide or the README that names it is found by the check. Take it out with the release: the look at the live pages names one that is out while this stands here.

The build makes the pictures with a window that never ships, `<name>-capture.exe` (`NOT_SHIPPED` in `CMakeLists.txt`). `tools/program_pages.py screenshots` starts it once for each picture as `<name>-capture.exe --design-state <screenshot> --theme light|dark --scale 200 --out <folder>`, in an empty folder for its settings. It writes `<screenshot>-<theme>.png` there within a minute and ends with 0, or with another code for a state it does not have. It is refused when the picture is empty, of one colour, cut at an edge, another one the second time, the same in both themes or in two states, not half as large at scale 100, or carries words or a date beside its pixels.

The version, the status, counts, the licence and the commit are computed and are refused here. Version `0.0.0` means that nothing is released; any other is the release with the tag `v<version>`, unless `unreleased` stands beside it.

### `limits` (speed and resources)

Every program with a window states all of these. `tools/app_build.py` measures the program it built after the tests and stops the build when one is missing or exceeded; a console program needs none.

| Limit | Every program holds | What is measured |
| --- | --- | --- |
| `hover_ms`, `press_ms`, `key_ms` | 50 | Milliseconds from the message to the picture, the median of up to 40 answers. |
| `first_picture_ms` | 500 | Milliseconds from the start of the process to its first picture. |
| `idle_ms` | 10 | Milliseconds of processor time in 10 seconds without input. |
| `memory_growth_kb` | 256 | Private memory after 1,000 actions, above that after 100. |
| `handle_growth`, `gdi_growth`, `user_growth` | 4, 0, 0 | Handles, drawing and window objects, the same way. |
| `file_kb`, `private_kb` | its own | Size of the file, and memory after the first picture, plus a tenth. |

A program that opens a window only with arguments, such as a screensaver that Windows starts with `/s`, has nothing to measure at a plain start. It writes `"limits": {"no_window": "Windows starts it with /s or /p", "file_kb": 300}`. The build then starts it once and stops when a window appears or when it does not end with 0, so the entry holds only as long as it is true. Like every limit it is proved on Windows and in WSL: a Linux computer that runs no Windows programs says that nothing was measured.

The window has its size at 150 percent. The small allowances above zero are what Windows itself moves in a quiet program: a program that loses 4 KB or one handle for each action is far above them. A program that draws without end while nothing happens fails too. A limit of size or memory that is more than twice what the program takes, and 512 KB or 8 MB above that, is refused with the number to write.

A limit is a whole number. One above what every program holds needs its reason beside it: `"first_picture_ms": {"limit": 900, "why": "reads the whole font collection first"}`. `python3 tools/program_limits.py <program.exe> --suggest` measures a program and prints its `limits`. A control that is drawn late, by a timer or by another thread, counts with its whole time. In WSL the build measures a copy of every program that `app.json` names on a disk of Windows, because the file share between the two would add seconds to each start. The program is started with empty user folders, so it neither reads nor writes the settings of a person. A window that never ships, such as an aid of the tests, has `NOT_SHIPPED` in its `impossible_add_program`; every other window that is not in `app.json` stops the build. The time limits are counted as exceeded only when three rounds of 40 answers in a row are above them, or twelve starts, so a busy computer does not fail a fast program. Where a thread that is ready waits longer than 10 ms for the processor, a time above its limit is no verdict at all: the build stops with "not measured", and has to run again. Growth of memory, handles, drawing objects and window objects counts when three times 900 actions in a row bring as much again.

### Windows path rules (`entry` and `icon`)

All path fields obey Windows naming rules even when validated in WSL:

- `entry` is a single ASCII filename matching `^[A-Za-z0-9][A-Za-z0-9._-]{0,63}\.exe$` (no spaces, no `/` or `\`, no `:`, no `< > " | ? *`, no control or non-printable characters, no trailing dot or space), ending in lowercase `.exe`, and its stem is not a Windows reserved device name (`CON`, `PRN`, `AUX`, `NUL`, `COM1` to `COM9`, `LPT1` to `LPT9`, and their Windows superscript aliases, checked via `ntpath.isreserved()`). The same policy applies to the default `<name>.exe`. Lookup against built executables matches filenames case-insensitively (Windows semantics).
- `icon` is a forward-slash relative path (`/` separators only; no `\`, no leading `/`, no empty segment, no `.` or `..`, no `:`, no `< > " | ? *`, no control or non-printable characters), with no trailing dot or space and no reserved Windows device name (including superscript aliases) on any path component, ending in lowercase `.ico`, `.png`, or `.bmp`. `tools/app_build.py` puts the `.ico` it names, or `identity/icon.ico` when it names none, into the executable (`tools/app_icon.py`). A program with a `.rc` file of its own keeps that instead, and its icon file is not read.

## Tier Measurement in `tools/app_build.py`

When `<program>/app.json` is present, `tools/app_build.py` validates it under the selected SDK pin and inspects every declared executable produced by the current CMake build:

- The declared `entry` must match (case-insensitively) a single executable artifact configured by CMake AND brought up to date by the default `all` build (stale executables from removed or `EXCLUDE_FROM_ALL` targets and symlinks resolving outside the output directory are refused).
- The executable must pass `tools/check_imports.py` structural checks (no ordinal imports, bound imports, delay-loaded DLLs, TLS directory, or `.imtest` test-only marker) and import only statically importable functions from `abi/tiers.json`.
- Its effective tier (measured via `tools/tiers.py` `effective_tier(imports, parts)` as the highest of its static PE import tier and the tiers declared by its linked parts in `parts.json`) must equal its declared `tier` exactly. Programs above or below their declared tier fail with the program name, executable name, declared tier, measured tier, and (when above) the offending imports and linked parts relative to the declared tier.

`tools/new_app.py` writes `TIER <n>` to `CMakeLists.txt` as the build ceiling and `"tier": 0` to `app.json` so a freshly generated starter passes `tools/app_build.py` immediately; raise `app.json`'s `tier` when the program begins importing higher-tier functions or linking higher-tier parts.

## Batch Reporting (`--all`)

`python3 tools/app_json.py --all <folder>` scans `<folder>/app.json` (if present) and immediate child folders `<folder>/*/app.json` in sorted order without recursing into nested trees. Subdirectories without `app.json` are skipped. Every fault is printed as `<file>: <field>: <message>` (using `$` as the field marker for file read, directory inspection, UTF-8, JSON syntax, or duplicate-key errors). The tool continues across all readable siblings and exits 0 only when zero faults are found.
