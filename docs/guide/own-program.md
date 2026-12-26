<!-- page: group="Start here" order=3 sources=tools/new_app.py,tools/program_pages.py,tools/app_build.py,tools/app_icon.py,tools/app_json.py,cmake/ImpossibleSDK.cmake reviewed=2026-12-26 -->
# A program of your own

Where does your program live? In its own folder and repository, pinned to one commit of the SDK.

## What is in it?

Two files are enough. `im_main` is where the program starts, and its result is the exit code.

```c project=Hello
#include <impossible/base.h>

int im_main(void) {
    return im_print("Hello from Impossible SDK\n") ? 0 : 1;
}
```

```cmake project=Hello
cmake_minimum_required(VERSION 4.0)
project(Hello LANGUAGES C)
include("${IMPOSSIBLE_SDK_DIR}/cmake/ImpossibleSDK.cmake")
impossible_add_program(Hello CONSOLE TIER 0 SOURCES src/main.c)
```

`impossible_add_program` takes `CONSOLE` or `WINDOW`, optional `CXX` for C++23 programs, the highest [tier](site:tiers.html) (validated through `tools/tiers.py`) the program needs, and its source files. A window that never ships, such as one that takes pictures for the tests, also gets `NOT_SHIPPED`: every other window needs its limits in `app.json`. Separate external test harnesses that exercise file fault boundaries via [file_test.h](site:api-file_test.html) may link the `EXCLUDE_FROM_ALL` target `ImpossibleFileTest` (which embeds `.imtest` so shipping checks refuse it).

## C++ programs and MSVC developer tools

Add `CXX` to `impossible_add_program` to build a C++23 program (including `.cppm` C++23 modules, in-tree or nested out-of-tree, via the pinned `clang-scan-deps`) against `ImpossibleCxx` (`-std=c++23 -fexceptions -frtti -femulated-tls -nostdinc++`) with the same `check_imports.py` tier gate and pinned `llvm-mingw` compiler enforcement as C programs. See `samples/cxx/` for a complete Tier 0 C++23 proof sample.

An app may keep a separate MSVC build (for example in its own `build/msvc/` folder or IDE preset) for its own developer tools, tests, or debugging, but the MSVC build never ships. Shipping targets require `cmake/toolchain.cmake` and the pinned `llvm-mingw` toolchain (including `x86_64-w64-mingw32-clang++`, `llvm-dlltool`, and its verified compiler libraries), link only the SDK's generated private-name import library (`generated/libim_win.a`, never system import libraries), and `tools/app_build.py` builds and outputs only the SDK toolchain target (default `<program>/build/<host>/<target>.exe`), ignoring any sibling MSVC build and refusing any `.imtest`-marked test-only PE executable in its output tree regardless of filename.

## Third-party libraries

Build every third-party library from source inside the same CMake build (for example with `add_library(mylib STATIC ...)` linked by your shipping target), using the pinned toolchain just like the app itself. Prebuilt vendor archives (`.lib` or `.a`), prebuilt objects (`.obj` or `.o`), thin archives, and external `-l`/`-L` library searches are refused before the linker runs by `tools/link_check.py`, because every object linked into a shipping program must be compiled in the current build and recorded with its source and SHA-256 in `build/<host>/objects.json` so opaque binaries cannot smuggle unlisted Windows imports or bypass the SDK boundary.

## How do you start one?

`new_app.py` makes the repository: the two files, an engine with its own tests, `sdk.json` with the commit of the SDK, and `app.json`.

```sh
python tools/new_app.py ../Hello --label Hello --tier 1 --window --license gpl-3.0.txt
python tools/app_build.py ../Hello
```

`--license` is the GPL-3.0 text to copy: programs of the Impossible OS project are GPL-3.0-only, and `new_app.py` writes that into the new repository. For a program of your own under another license, change the license and the README afterwards. Leave out `--window` for a console program. This writes no working rules for an agent. `--kits <a Conclave-SDK checkout>` together with `--goal "<one sentence>"` adds them: `AGENTS.md` and a brief for unattended work, which name Impossible Icons, Cursors, Wallpapers and Sounds, each with its address, as the source of the art. [Commands](site:commands.html) has every option.

## What is sdk.json?

The commit the program is built with. `app_build.py` uses exactly that one: when your SDK checkout has moved on or has local changes, it copies the pinned commit out of the history and builds with the copy. Change the commit in `sdk.json` to move to a newer SDK. `--any-sdk` builds with the checkout as it is, for working on both at once.

The copies are folders named `sdk-<commit>` in `%LOCALAPPDATA%\ImpossibleSDK` on Windows and in `~/.cache/impossible-sdk` on Linux, or in the folder that `IMPOSSIBLE_TOOLS` names. A copy that no build took for 7 days is deleted when the next new one is made, or once a day, ten at a time. The one that was used last stays, and so does any that a running build uses or that somebody changed. A copy that is gone comes back by itself when a program needs it. When the build says that an old copy stays, it names the reason, and you may delete that folder yourself. A build that cannot write in the folder makes a copy for itself in the temporary folder and deletes it at its end.

## What is app.json?

What the program says about itself: its `name`, `label`, `version`, `tier`, the file types in `opens`, what it declares in `needs` (each with `id`, `what`, and an optional `fallback`), and optional `entry`, `icon`, and `publisher`. A package that ships more than one executable (such as a GUI and a CLI) declares a `programs` array instead of a top-level `tier`, giving each executable its own `name`, `entry`, `tier`, and `opens`. `tools/app_json.py` checks one manifest or every immediate program folder under a directory (`--all <folder>`), and `tools/app_build.py` validates `app.json` under the selected SDK pin and checks that each built executable's effective tier (`tools/tiers.py` `effective_tier(imports, parts)`: the highest of its static PE imports and its linked parts' declared tiers in `parts.json`) equals its declared `tier` (`docs/app-json.md`). `new_app.py` writes `TIER <n>` to `CMakeLists.txt` as the build ceiling and the tier that the starter itself reaches to `app.json`, 0 for a console and 1 for a window, so a freshly generated starter passes `app_build.py` immediately.

```json
{
  "name": "Photos",
  "label": "Photos",
  "version": "0.0.0",
  "tier": 2,
  "opens": [],
  "needs": []
}
```

## Who writes its README?

You write the prose, and `python tools/program_pages.py readme ../Hello` writes the rest from `page` in `app.json`: banner, badges, links of the family, status, highlights, screenshots, download or build, and licence. Each part stands between two marks such as `<!-- page:head -->` and `<!-- /page:head -->`. A new program has them already. A mark stands alone on its line, the parts keep their order, and what is between two marks is written over, so your words go outside them. The part is written by the SDK that `sdk.json` names, as the build checks it. Run it again after a change of `app.json`, or with `--check` to hear which part is old. It shows a screenshot as large as the window is, so the light and the dark picture must be equally wide. The facts are listed in [app.json](../app-json.md).

## Who makes its website?

`python tools/program_pages.py site ../Hello --out site` does, from the same facts. `--links` follows the links that leave it, and ends with 1 when one is gone or nobody answers. The home page has the words, highlights and screenshots of `app.json`, and its colour comes from `identity/icon-256.png`. Each `docs/guide/<name>.md` becomes a page: it begins with a title and one paragraph. A comment on lines of its own is left out. A `<picture>` like those of the README, with `../screenshots/<name>-dark.png` and `../screenshots/<name>-light.png`, is shown in the theme of the reader; other HTML is shown as text. A dead link, a picture that is no good or anything loaded from another host stops the build.

A new program has `.github/workflows/site.yml`, which builds, audits and publishes the site on every push to main. It waits until `page.address` in `app.json` is set. Choose GitHub Actions as the source and enter your domain under Pages in the settings of the repository.

## What if the pages and the program part ways?

`python tools/program_pages.py check ../Hello` names each part of the README, screenshot and dead link that is not what the program says, and `tools/app_build.py` ends with that check. A screenshot is old when the program no longer draws it byte for byte. The program that takes them has to heed the state, the theme and the scale it is asked for, and a picture that carries words or a date beside its pixels is refused. `--live` compares the About box on GitHub and the published website too, and follows the links that leave it; where nobody answers it says so and ends with 1, because nobody looked.

Your own words are read too, in the README and in each guide: a link or a file that is not there, a command or an option that the tool does not have, another version of your program than the one in `app.json`, and a setting written as `name = value` that a JSON or TOML source of the guide says otherwise.

## How does it get its icon in Explorer and on the taskbar?

Put the icon in `identity/icon.ico`. `app_build.py` writes it into every program of `app.json`, or the `.ico` that `icon` names there, so you need no resource script. A `.png` or `.bmp` in `icon` is for your pages and changes nothing here. The file needs a frame of 16, 24, 32, 48, 64 and 256 pixels, each a PNG or a bitmap: the build stops before it starts when one is missing or damaged, and names it. `python tools/app_icon.py <file>` names the frames of an `.ico` or of a built program.

A program that has a `.rc` file of its own among its `SOURCES` keeps exactly that, so take the icon out of there first when you want this one. A program without an icon file is built as before. The icon makes the program larger by about its own size, which `file_kb` in `limits` has to allow.

## How does it stay in step with the other repositories?

What one repository takes from another is a row in [`site/family.json`](../../site/family.json) of the SDK: a copy such as your icon, the commit in `sdk.json`, a part that a tool makes, a website or a folder of guides. `python tools/family_sync.py status` shows how each row stands, and so does [the page of the family](site:family.html). Where the `README.md` beside your copies gives their commit or their sums, put each value in a field that a reader does not see: `<!-- family sum banner.png -->` before the sum, `<!-- family commit banner.png icon.png -->` before the commit with every file that it is told of, and `<!-- /family -->` after it. The daily repair writes what stands in such a field and nothing else, so what the text tells of earlier versions stays. A value outside of every field goes to a person, unless `<!-- family past banner.png -->` says that the text only tells of the past. A copied picture or symbol without a row is reported too, so send a pull request with the row when you take one. So is a website of the family that no row compares, with its address and what to write. The row of a website that needs your own computer to build has `names`, your tool and the words that make it print the name of every file as a JSON list, and the site carries `site.json` with its commit and the SHA-256 of each file. A site of thousands of files also has `turns`: GitHub refuses who asks for all of them, so each daily look reads that many, and every file has its day. Such a row is `in part` when what was read fits, never `in step`, and an issue about it stays open until a person closes it. Compare the whole site where you publish it, or read it with `python tools/family_sync.py site <repository>`, which asks for every file of one website and names every fault. A repository that builds its site again by itself and compares every file with the live one has `"record": true` in place of `names`: its `site.json` is then taken for the list. A commit with `[skip ci]` in its message starts no workflow, so a site is never behind it.

The colour icon of your program comes from [Impossible Icons](https://github.com/rizonesoft/ImpossibleIcons): `icons/color/256/<name>.png` and `icons/color/64/<name>.png` become `identity/icon-256.png` and `identity/icon-64.png`, unchanged. The `.ico` that [icons.impossibleos.co](https://icons.impossibleos.co) offers for the icon becomes `identity/icon.ico`, or make it from the files of 16, 20, 24, 32, 40, 48, 64 and 256 pixels: a window at 125 percent asks for the small icon in 20 pixels and one at 250 percent in 40, and Windows scales what is not there, which looks soft. A sound comes from [Impossible Sounds](https://github.com/rizonesoft/ImpossibleSounds), a pointer from [Impossible Cursors](https://github.com/rizonesoft/ImpossibleCursors) and a wallpaper from [Impossible Wallpapers](https://github.com/rizonesoft/ImpossibleWallpapers), each with its row. The logo and the banners stay with [Impossible Brand](https://github.com/rizonesoft/ImpossibleBrand).

A pin is behind when a commit with a green Build has waited for more than seven days, or two releases have. Where the owner proves its main with another workflow than `build.yml`, the row names it, as in `"proof": "tests.yml"`. A guide is behind when a file that its first line names in `sources` changed after the day in `reviewed`. To mend a word does not make it new: read it against its sources and write the day.

The workflow of a new program also runs once a day. It takes your copies again and moves your pin, each only after your own build and tests pass with it; when they fail, everything stays as it is and the issue names the first test that failed. A row with `"review": true` never moves by itself. A repository that is no program says in the call of the workflow what has to pass, as `proof: python3 tools/check.py`; without it nothing is changed and the issue says what is behind. It commits the generated parts of `README.md` when they are old, nothing else is wrong with the pages and your build and tests pass with them, publishes the website again, and keeps one issue open with what a person has to do. Where somebody did not answer, such as GitHub or your website, the run ends as failed, because nobody looked. It never changes your own words.

## May it include a Windows header?

No. Windows is reached through the headers of the SDK, so that the program also runs on Impossible OS. A type such as `HANDLE` leaves no trace in the finished file, so the source itself is checked:

```sh
python tools/source_check.py ../Hello/src ../Hello/vendor --absent sys/mman.h
```

It names each line that includes a Windows, COM or DirectX header and ends with 1. A name that leads to no file is named too, because nobody can say what it stands for: give the folder that holds it, or `--absent` for a header of another system. `app_build.py` asks the same of every file that the compiler read for your programs, libraries of others included, and leaves out the programs that only your tests use. What you miss belongs in the SDK: see [Adding to the SDK](adding.md).

## How fast and how small must it be?

From a hover, a press or a key to the picture takes at most 50 ms, and from the start to the first picture 500 ms. A program that waits uses at most 10 ms of processor time in 10 seconds. Between 100 and 1,000 actions it keeps at most 256 KB of memory and 4 handles, and no drawing or window object: Windows itself moves that much in a quiet program. `app_build.py` measures all of it on the real window after the tests, on a private desktop that you do not see, and stops the build with the number and its limit. The time from an input to the picture is too long only when three rounds in a row say so, and the time to the first picture only when twelve starts do. Memory, handles and objects count as growing when they go on for 2,700 actions, so a busy moment or a cache that fills fails nobody. [app.json](../app-json.md) has every limit and how it is measured.

The limits are in `app.json` under `limits`, with the size of the file and its memory beside them. This prints them for a program that was just built:

```text
python tools/program_limits.py ../Hello/build/windows/Hello.exe --suggest
```

A program with a good reason may take longer: it writes the limit with its reason, `{"limit": 900, "why": "reads the whole font collection first"}`. A program that draws with Direct3D holds the driver of the graphics card in its own memory, so write the limit for a computer that has a card: it may stand far above what a computer without one needs.

## What is different from an ordinary C program?

There is no C runtime: no `printf`, no `malloc`, no `main`. Use [base.h](site:api-base.html), [text.h](site:api-text.html), [file.h](site:api-file.html), and any portable part header exported by `ImpossibleParts` (such as `deflate.h`, `inflate.h`, `png.h`, `bmp.h`, and `ico.h`). The compiler may still call `memcpy`, `memmove`, `memset` and `memcmp`; the kit supplies them alongside the on-demand static `ImpossibleCxx` C++23 runtime (`ImpossibleCxxThreading` with emulated TLS, PE `.pdata`/`.xdata` unwind validation, and `atexit`/`__cxa_atexit` teardown, plus `ImpossibleCxxLibc`, built with flags single-sourced from `parts/cxx/runtime_sources.json`), and builds every translation unit with function and data sections so `--gc-sections` drops unused SDK helpers. Every shipping executable runs `tools/link_check.py prepare-link` before linking (clearing any prior link receipt and checking `CMakeFiles/rules.ninja` so a deferred launcher override fails before the linker starts), stages only inputs recorded in `objects.json` (with versioned compile receipts and pinned SHA-256 verification of LLVM runtime `windows_sources`), scans every input with `llvm-nm -u` so private `im$` Windows import names appear only in files listed in `parts.json`'s `windows_layer` (or `parts/cxx/runtime_sources.json`'s `windows_sources`), and runs `tools/link_check.py verify-link` post-build against its `.objects/.link-verified/` receipt. `samples/gpu/main.c` is a program that draws with the graphics card, and with the processor where there is none. Tier 6 GPU programs opt into the `gpu` part via `impossible_add_program(... GPU TIER 6 ...)` (linking `ImpossibleGpu` so `include/impossible/gpu.h` loads `d3d11.dll` and `dxgi.dll` from System32 at run time without static imports) and compile `.hlsl` shaders at build time via `impossible_add_shader(<target> SOURCE ... PROFILE <vs_5_0|ps_5_0> SYMBOL ... [ENTRY ...])`, which invokes `tools/shaders.py` to emit validated DXBC Shader Model 5.0 C byte arrays (only rewriting the output on byte change so Ninja `restat` catches shadowing includes and retargeted symlinks without unnecessary relinks) and records them in `objects.json`.
