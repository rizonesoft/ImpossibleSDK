---
schema_version: 1
id: gpu-tier
domain: 09-platform
status: done
title: "TODO-03 -- The GPU Tier"
---

# TODO-03 -- The GPU Tier

> **Goal:** A program that needs the GPU gets a Direct3D 11 and DXGI subset through a `gpu` part, listed in a GPU tier as functions, resolved names and methods; it still starts and still draws on the CPU when there is no GPU, and it survives losing the device while running.

> **Current state:** Measured 2026-11-27 at `8d5bf9a`. `abi/tiers.json` has tiers 0 to 5 and no Direct3D or DXGI entry, no `gpu` part exists in `parts.json`, and no code in `src/` or `ui/` touches the GPU. Recto's page tiles use Direct3D and DirectComposition today (9 source files include Direct2D, DirectWrite, Direct3D or DirectComposition headers), and Isotone plans a layered canvas. Impossible OS owns the Direct3D 11 implementation; this file publishes the list it must implement and never implements a call for it.

## Inputs

- `docs/specs/2026-11-27-sdk-as-platform-design.md`: "What does the SDK add?" item 2, rules 7 and 8, and the GPU planted cases.
- `todo/09-platform/TODO-02-boundary.md` §5 (record kinds), §6 (private import library), §8 (private names), §13 (effective tier).
- `src/window.c`: the pattern for a run-time lookup (`LoadLibraryW`, `GetProcAddress`) listed in `resolved`.
- -> XREF: D09 T02 §5 -- the `resolved` and `methods` record kinds this tier uses
- -> XREF: D09 T02 §13 -- the effective tier that makes a Desktop-tier program linking `gpu` fail
- -> XREF: D09 T05 §6 -- the guide that shows the GPU sample
- `impossible-os` `todo/10-platform-services/TODO-13-program-needs.md` §7, §8, §9 -- Impossible OS implements this tier's functions, resolved names and methods, shared with Inkeys; it reads them from `abi/tiers.json` and never edits the list
- Consumers: Recto `todo/00-workspace/TODO-06-impossible-sdk-platform.md` §9 (page tiles), Isotone `todo/01-core/TODO-28-foundation-sdk-platform.md` §2 and §3 (the canvas)

## Outcome

- A GPU sample draws a canvas on the GPU, and the same executable reaches the same canvas on the CPU in three start-up failure cases and two device-loss cases.
- Impossible OS has the tier's functions, resolved names and methods in `abi/tiers.json` and the page that explains them, and a `gpu` call never needs a Windows header.

**Adjacency:** all=not-applicable (a graphics subset holds no records, settings, reports or notices)

**Adjacency rationale:** Programs own their canvases; the part draws and presents and keeps nothing.

## Implementation Order

| Order | Section | Deliverable | Depends On | Status |
| ----- | ------- | ----------- | ---------- | ------ |
| 1 | §1 | The GPU tier entry in the tier list | D09 T02 §5 | [x] |
| 2 | §2 | Method list set by the two workloads | §1 | [x] |
| 3 | §3 | Shader bytecode format and its compiler | §1 | [x] |
| 4 | §4 | Generated header of the listed methods | §2, D09 T02 §6 | [x] |
| 5 | §5 | The `gpu` part and its run-time loading | §4, D09 T02 §8 | [x] |
| 6 | §6 | GPU devices, resources and draw calls | §3, §5 | [x] |
| 7 | §7 | Lost status on every call that can see it | §6 | [x] |
| 8 | §8 | Test hook for removing the device | §6, §7 | [x] |
| 9 | §9 | GPU proof sample and start-up failures | §6, §7, D01 T01 §9 | [x] |
| 10 | §10 | Device loss at present and on resize | §8, §9 | [x] |
| 11 | §11 | Effective tier and the GPU planted cases | §5, §10, D09 T02 §13, D09 T02 §14 | [x] |
| 12 | §12 | GPU tier docs and the OS need | §2, §11 | [x] |
| 13 | §13 | A hidden canvas asks nothing until it is seen | §7, §9 | [x] |

## 1. The GPU tier entry in the tier list

> **Started:** 2026-12-01T12:22Z

**Corrected 2026-12-01:** re-planned with `todo-graph.py replan`; the build first began at 2026-12-01T11:46Z; its review chain is kept as `docs/reviews/09-platform/D09-T03-s1-chain1.md`.

A new tier after Desktop that lists the Direct3D 11 and DXGI calls allowed. The tier's number is the next free one in `abi/tiers.json`.

**Phase:** 1
**Needs:** windows-host
**Surface:** no

**Build order:**

1. Add the tier to `abi/tiers.json` with empty `functions`, `resolved` and `methods` kinds. Done when: `tools/tiers.py` reads it. **Corrected 2026-12-01:** §1 populates Tier 6's `functions` (`kernel32.dll`: `GetProcAddress`, `LoadLibraryW`) and `resolved` (`d3d11.dll`: `D3D11CreateDevice`, `dxgi.dll`: `CreateDXGIFactory1`) while leaving `methods` empty for §2; any additional workload-derived resolved entry points and methods belong to §2.
2. Fill the kinds in §2. Done when: the first sample's calls are all listed. **Corrected 2026-12-01:** §2 fills `methods` (and any extra workload-derived entry points) from Recto and the layered canvas sample.

- [x] Add a tier named GPU after Desktop in `abi/tiers.json`. Done when: `tools/check_imports.py --tier` accepts its number and the tiers before it still pass unchanged. Cheaper substitute: adding the calls to Desktop.
- [x] List `LoadLibraryW` and `GetProcAddress` as the tier's `functions`, and `D3D11CreateDevice`, `CreateDXGIFactory1` and the other entry points in `resolved`. Done when: `tools/tiers.py` reports each under its kind and DLL. Cheaper substitute: importing `d3d11.dll`.
- [x] State in the tier's `about` that programs never import `d3d11.dll` or `dxgi.dll` and that every GPU feature has a CPU path. Done when: `tools/site/build.py` shows the text. Cheaper substitute: a comment.
- [x] Index declared export and resolved names in `docs/search.json` independently of the 240-character display excerpt and match them in `site/app.js`. Done when: `tests/test_site.py` runs `D3D11CreateDevice` and `CreateDXGIFactory1` through the search handler and both return `docs/tiers.html#tier-6`. Cheaper substitute: relying on the truncated excerpt.
- [x] Test that a program importing `d3d11.dll` fails at every tier in `tests/test_seed.py`, and that `tools/check_imports.py --tier 6` passes on both `hello-console.exe` and `hello-window.exe`. Done when: the diagnostic names the DLL and the tier and both built samples exit 0 at Tier 6. Cheaper substitute: reading the table.
- [x] Commit: `abi: the GPU tier`

**Test checkpoint:** `python3 tools/build.py` exits 0 and the import test fails when `d3d11.dll` is added to the tier's `functions`.

> **Verified:** 2026-12-01 | §1 | 4ebce2fa17a7898ad0569052906594a24c44082a
> **Review:** `docs/reviews/d09-t03-s1.json`

## 2. Method list set by the two workloads

> **Started:** 2026-12-01T12:56Z

The exact method list is the union of what two workloads need and nothing more: Recto's page tiles (its Direct3D and DirectComposition use) and a layered canvas sample shaped like Isotone's planned one.

**Phase:** 1
**Needs:** none
**Surface:** no

**Build order:**

1. Measure each workload's calls. Done when: `docs/gpu-workloads.md` lists them with a source for each.
2. Write the union into `methods` in `abi/tiers.json`. Done when: every method has a workload that needs it.

- [x] Record Recto's page tile calls from its pinned source in `docs/gpu-workloads.md` (interface, method, why). Done when: the list cites the file and line of each use at the pinned commit. Cheaper substitute: a guess from the API. **Corrected 2026-12-01:** at pinned Recto commit `e4cb80a4251714159058d1603ebef0c18ef3c274`, `src/services/presentation.*` and `src/services/tile_cache.*` are not yet compiled C++; citations reference Recto's committed presenter/cache contracts in `docs/plans/2026-10-13-recto-foundation.md`, `todo/02-viewer/TODO-02-document-view.md`, `docs/specs/2026-10-22-recto-ui-toolkit-design.md`, and `docs/reference-machines.md`, and `docs/gpu-workloads.md` documents the boundary where SDK `draw`/`window`/`gpu` replace Direct2D and DirectComposition.
- [x] Record the layered canvas sample's calls from `samples/gpu/` in `docs/gpu-workloads.md`. Done when: each method is one the sample's source calls. Cheaper substitute: the full API. **Corrected 2026-12-01:** `samples/gpu/main.c` is built in §9 after `include/impossible/gpu.h` and `src/gpu/` exist in §5 and §6; §2 records the planned call site in `src/gpu/` and `samples/gpu/main.c` for every method (citing `docs/specs/2026-11-27-sdk-as-platform-design.md:89` and §6 to §10), and §9 reconciles `docs/gpu-workloads.md` against the compiled sample and backend.
- [x] Write the union into `methods` in `abi/tiers.json`, by interface, with the feature level the tier requires. Done when: `tools/tiers.py` lists each method under its interface and a method with no workload fails the check. Cheaper substitute: all of `ID3D11DeviceContext`.
- [x] Add a test that a method is dropped from `methods` only when no workload needs it, in `tests/test_seed.py`. Done when: removing a needed method fails the test. Cheaper substitute: review.
- [x] Commit: `abi: the GPU tier's method list`

**Test checkpoint:** `python3 tools/build.py` exits 0 and the workload test fails when `methods` lists a method no workload calls.

> **Verified:** 2026-12-01 | §2 | 769062035e80f805aa0cb4c81e83eedf2655bb0d
> **Review:** `docs/reviews/d09-t03-s2.json`

## 3. Shader bytecode format and its compiler

> **Started:** 2026-12-01T21:24Z

Shaders are compiled when the program is built, and the tier fixes the bytecode format, so no compiler runs on the user's machine and Impossible OS knows what to load.

**Phase:** 1
**Needs:** windows-host
**Surface:** no

**Build order:**

1. Choose and record the format in `docs/gpu-workloads.md` and `abi/tiers.json`. Done when: the tier names it.
2. Add `tools/shaders.py` that builds shaders in the program's build. Done when: a `.hlsl` file becomes a checked byte array.

- [x] Fix the bytecode format and shader model in `abi/tiers.json` `about` and `docs/gpu-workloads.md`. Done when: both state the same format and `tools/tiers.py` exposes it. Cheaper substitute: leaving it to the compiler.
- [x] Write `tools/shaders.py` that compiles `.hlsl` with the pinned compiler in `toolchain.json` and writes a generated `.c` array. Done when: the output is identical across two builds and `build/objects.json` records it. Cheaper substitute: a prebuilt blob.
- [x] Add `impossible_add_shader` to `cmake/ImpossibleSDK.cmake`. Done when: the sample builds its shaders through it. Cheaper substitute: running the tool by hand. **Corrected 2026-12-01:** `samples/gpu/` is created in §9; §3 proves `impossible_add_shader` end to end through a real CMake shipping-target test (reproducibility across two independent build dirs, `build/objects.json` recording, depfile incremental rebuild, and Windows WARP `D3D_FEATURE_LEVEL_11_0` shader creation), and §9 wires `samples/gpu/`'s shaders through `impossible_add_shader`.
- [x] Refuse a shader whose bytecode is not in the tier's format in `tools/shaders.py`. Done when: a bytecode of another version fails with the version named. Cheaper substitute: loading and seeing.
- [x] Commit: `tools: build-time shaders in the tier's format`

**Test checkpoint:** `python3 tools/build.py` exits 0 and the shader test fails when the format in `abi/tiers.json` changes.

> **Verified:** 2026-12-02 | §3 | 9ad99403eb8879ae1011d80319a79e2e0d01add3
> **Review:** `docs/reviews/d09-t03-s3.json`

## 4. Generated header of the listed methods

> **Started:** 2026-12-01T23:16Z

The `gpu` part reaches Direct3D only through a generated header that declares the listed methods and no others.

**Phase:** 1
**Needs:** windows-host
**Surface:** no

**Build order:**

1. Extend `tools/gen_imports.py` to emit `src/gpu/im_d3d.h`. Done when: it declares each listed method.
2. Make the header the only declaration the part sees. Done when: the part builds without the Windows SDK headers.

- [x] Emit the interfaces, vtable layouts and GUIDs of the listed methods into `src/gpu/im_d3d.h` from `abi/tiers.json`. Done when: calling a method not in `methods` does not compile. Cheaper substitute: including `<d3d11.h>`.
- [x] Check each vtable slot against the real layout in `tests/test_boundary.py` on a Windows host. Done when: every slot index equals the one in the pinned headers. Cheaper substitute: trusting the generator.
- [x] Keep the header out of every part but the Windows half of `gpu`, in `tools/check_parts.py`. Done when: including it elsewhere fails. Cheaper substitute: a comment.
- [x] Commit: `gpu: the generated method header`

**Test checkpoint:** `python3 tools/build.py` exits 0 and a call to an unlisted method fails to compile.

> **Verified:** 2026-12-02 | §4 | 9ff1f513ef91f709ba31963fa21d5784f988149b
> **Review:** `docs/reviews/d09-t03-s4.json`

## 5. The `gpu` part and its run-time loading

> **Started:** 2026-12-08T01:33Z

The `gpu` part loads `d3d11.dll` and `dxgi.dll` at run time, so a system without them still starts the program.

**Phase:** 1
**Needs:** windows-host
**Surface:** no

**Build order:**

1. Write `include/impossible/gpu.h`, `parts/gpu/gpu.c`, and `src/gpu/gpu_win.c` (with ABI-correct `__declspec(dllimport)` `__stdcall` declarations for `LoadLibraryW` and `GetProcAddress`, bounded process-lifetime module/export caching, and balanced COM `Release()` ownership), then declare `gpu` in `parts.json` with `tier: 6` and `src/gpu/gpu_win.c` in `windows_layer`. Done when: `tools/check_parts.py` accepts `parts.json`, `tools/header_check.py` passes, and `tests/test_parts.py` stages virtual `base` headers and compiles `parts/gpu/gpu.c` alone with OS portable flags.
2. Wire optional `ImpossibleGpu` / `ImpossibleGpuTest` and the `GPU` keyword in `cmake/ImpossibleSDK.cmake`, update `tests/test_seed.py` to scan `src/**/*.c` and require both GPU resolved pairs, and prove the loader, status helpers, ownership/reopen, and C++23 shipping consumer in `tests/test_gpu.py`. Done when: all failure and success paths pass and a C++23 shipping caller linking `GPU` passes `check_imports.py --tier 6` with no `d3d11.dll` or `dxgi.dll` static import.

- [x] Write `include/impossible/gpu.h` (opaque `im_gpu`, `im_gpu_status` enum `IM_GPU_OK`, `IM_GPU_NO_DLL`, `IM_GPU_NO_EXPORT`, `IM_GPU_NO_FEATURE_LEVEL`, `IM_GPU_NO_MEMORY`, `IM_GPU_INVALID`, `im_gpu_open`, `im_gpu_close`, and portable helpers `im_gpu_status_name` and `im_gpu_status_is_no_gpu`, with `extern "C"` guards, `D09 T02 §10` pointer discipline, and doc comments) and `parts/gpu/gpu.c` (portable helper implementations with zero OS calls or FP). Done when: `tools/header_check.py` and `tools/site/build.py --check` pass, the header compiles as C23 and C++23, and `tests/test_gpu.py` exercises `im_gpu_status_name` and `im_gpu_status_is_no_gpu` for every declared status (plus an out-of-range value). Cheaper substitute: handles in the header or untested helpers. **Corrected 2026-12-08:** incorporated Plan review P1 #3 and P3 #7 (create sources before manifest check; test both helpers for every status).
- [x] Write `src/gpu/gpu_win.c` including `<impossible/gpu.h>` and `"im_d3d.h"` (never `<windows.h>` or `FreeLibrary`), declaring ABI-correct `__declspec(dllimport)` `__stdcall` prototypes for `LoadLibraryW` and `GetProcAddress` (remapped via `-include im_private.h` applied only to `src/gpu/gpu_win.c`), caching loaded `d3d11.dll`/`dxgi.dll` modules and resolved `D3D11CreateDevice`/`CreateDXGIFactory1` pointers for bounded process lifetime, acquiring an `IM_ID3D11Device` and `IM_ID3D11DeviceContext` at `IM_D3D_FEATURE_LEVEL_11_0` (plus verifying `CreateDXGIFactory1` produces an `IM_IDXGIFactory2` owned by `im_gpu`), releasing owned COM objects on `im_gpu_close` and partial failure, and clearing `*out = NULL` on every error path (`IM_GPU_INVALID` on `out == NULL`, `IM_GPU_NO_MEMORY` on alloc failure, `IM_GPU_NO_DLL`, `IM_GPU_NO_EXPORT`, `IM_GPU_NO_FEATURE_LEVEL`), with no-op `im_gpu_close(NULL)`. Done when: `tests/test_seed.py` scans `src/**/*.c`, requires both `("d3d11.dll", "D3D11CreateDevice")` and `("dxgi.dll", "CreateDXGIFactory1")`, and passes. Cheaper substitute: import-table linking, leaking module/COM references, or stubbing creation. **Corrected 2026-12-08:** incorporated Plan review P1 #1, P2 #5, and P2 #6.
- [x] Declare `gpu` in `parts.json` with `"tier": 6`, `"folder": "parts/gpu"`, `"depends": ["base"]`, `"sources": ["parts/gpu/gpu.c"]`, and `"src/gpu/gpu_win.c"` in `windows_layer`; validate optional `tier` against `abi/tiers.json` in `tools/check_parts.py`; teach `tests/test_parts.py` `_dependency_closure` / isolated staging to stage `include/` for virtual `base`; and add optional `ImpossibleGpu` (shipping, no test hooks) / `ImpossibleGpuTest` (`IM_GPU_TEST_HOOKS`) + `GPU` keyword in `cmake/ImpossibleSDK.cmake` (with `-include im_private.h` only on `src/gpu/gpu_win.c`, never `parts/gpu/gpu.c`). Done when: `tools/check_parts.py` accepts `parts.json` and rejects an invalid part `tier`, `tests/test_parts.py` compiles real `parts/gpu/gpu.c` alone with OS portable flags, and non-GPU targets omit `ImpossibleGpu` from their link inputs. Cheaper substitute: one folder or linking `gpu` into every program. **Corrected 2026-12-08:** incorporated Plan review P2 #4 and P2 #6.
- [x] Prove all loader, ownership, retry, and shipping-consumer contracts in `tests/test_gpu.py` and `tests/fixtures/gpu_loader_test.c`: inject faults at the load, lookup, device-create, factory-create, and alloc operations (via `IM_GPU_TEST_HOOKS` compiled only into `ImpossibleGpuTest`), exercising `d3d11.dll` and `dxgi.dll` load failures, `D3D11CreateDevice` and `CreateDXGIFactory1` lookup failures, feature-level/device-create failure, factory-create partial failure, `im_gpu_open(NULL)`, alloc failure, and `im_gpu_close(NULL)`; assert every error clears a pre-set non-null `*out` to `NULL` and stops before the next operation; assert balanced COM `Release()` counts on close and partial failure; assert real Windows `D3D11CreateDevice` (`IM_D3D_FEATURE_LEVEL_11_0`, hardware or WARP) produces an owned device+context+factory and repeated open/close + reopen after device-creation failure succeed with bounded module loads; and build a real C++23 shipping caller via `impossible_add_program(... CXX GPU ...)` calling `im_gpu_open` and `im_gpu_close`, proving it passes `check_imports.py --tier 6` with no `d3d11.dll`/`dxgi.dll` import and fails to link naming the hook symbol when calling the test hook. Done when: `tests/test_gpu.py` passes all cases. Cheaper substitute: early-return hooks or shipping fixture that drops `gpu` under `--gc-sections`. **Corrected 2026-12-08:** incorporated Plan review P1 #1, P1 #2, P1 #3, and P2 #5.
- [x] Commit: `gpu: the part and its run-time loading`

**Test checkpoint:** `python3 tools/build.py` exits 0, `tests/test_gpu.py` proves every status, operation-boundary failure, balanced release/reopen, and C++23 shipping consumer, and `tools/check_imports.py --tier 6` on that shipping executable shows no `d3d11.dll` or `dxgi.dll` import.

> **Verified:** 2026-12-08 | §5 | 4929000a3aaa384e431fb3c5fa5cbf265e999dac
> **Review:** `docs/reviews/d09-t03-s5.json`

## 6. GPU devices, resources and draw calls

What the workloads use, behind a small C interface in `include/impossible/gpu.h`. Includes Screensavers workload 3 D3D11 calls (`ID3D11Device`: `CreateTexture3D`, `CreateDepthStencilView`, `CreateDepthStencilState`, `CheckMultisampleQualityLevels`; `ID3D11DeviceContext`: `ClearDepthStencilView`, `OMSetDepthStencilState`, `ResolveSubresource`, `GenerateMips`, `DrawIndexedInstanced`, `VSSetShaderResources`, `VSSetSamplers`; `Release` of `ID3D11Texture3D`, `ID3D11DepthStencilView`, `ID3D11DepthStencilState`) and GPU-part support for `R16G16B16A16_FLOAT` targets (including 4x MSAA + depth + resolve), full mip generation on GPU, rendering into one 3D texture slice, per-instance instanced draws, additive blending and alpha-to-coverage, vertex-shader texture reads, and frame readback for tests.

**Requested-by:** impossible/screensavers 1797466157632118-df992e
**Decided 2026-12-23 00:42 (operator, through the Watcher):** the screensaver import needs the graphics card too, so sections 6 to 12 come after the speed checks and the program pages (`D01 T01 §22` to `§32`) and before new controls. A program always starts without a graphics card: no device means the processor painter, never an error. Impossible OS gets its Direct3D rows from its own session.

**Phase:** 1
**Needs:** windows-host, display-session
**Surface:** no

**Corrected 2026-12-23 (plan review):** The twelve findings of `docs/reviews/09-platform/D09-T03-s6.md` are taken as its disposition says. Pixels are only given to a colour texture with one sample; four samples and depth are filled by drawing. Each upload and each read names the bytes that it may touch. Every made object has its own close call, in any order. Beside the threat model below: pixels shorter than their rows are refused too, and a pointer that is not NULL must lead to as many bytes as the call names; the container of a shader and each part of it are measured before Windows holds the checksum; what a graphics card cannot do is `IM_GPU_UNSUPPORTED`, and any other refusal of Windows, such as no memory of the card, is `IM_GPU_FAILED`, with a NULL output, nothing half made, and what was there before still working; a window may also be minimized; two `im_gpu` on two threads share only the loader and its lock; loss of the device is `§7`.

**Corrected 2026-12-23 (build):** No screen shows the private desktop, and Windows says so (`IM_GPU_HIDDEN`), so what a person sees after `Present` is read off the screen of the `live` job of `build.yml` instead. The driver of a graphics card keeps the memory of closed objects for the next ones, about 26 MB within the first 3,000 rounds on the card that was measured, so memory is compared after them; the count of objects holds from the first round.

**Threat model:** Every number, size, pointer and shader comes from the program that calls: a size of 0, one that overflows, a level or slice that is not there, a texture that is target and source of one draw, a buffer shorter than what is drawn, or an object of another `im_gpu` is refused with `IM_GPU_INVALID` before the driver sees it, for a driver may take the whole computer down. Shader bytes are read only within the size given. A window may change its size at any moment, and another one may cover it. One thread uses an `im_gpu` with all that belongs to it; two of them on two threads share nothing. Without a graphics card the same calls run on the software device of Windows, and without that `im_gpu_open` says so and the program paints on the processor. Sensitive data plays no part; reading back returns only pixels the program drew.

**Build order:**

1. List the methods of workload 3 in `docs/gpu-workloads.md`, `abi/tiers.json` and the catalogue of `tools/gen_imports.py`, and generate `src/gpu/im_d3d.h` again. Done when: `tests/test_boundary.py` finds each slot equal to that of the pinned toolchain's `d3d11.h`.
2. Move `struct im_gpu` to `src/gpu/gpu_state.h`, and write `src/gpu/resources.c` (`im_gpu_buffer_*`, `im_gpu_texture_*`, `im_gpu_program_*`) and `src/gpu/draw.c` (`im_gpu_clear`, `im_gpu_draw`). Done when: a textured quad is drawn into a texture and read back.
3. Write `src/gpu/device.c` (`im_gpu_canvas_open`, `im_gpu_canvas_resize`, `im_gpu_canvas_present`, `im_gpu_canvas_close`). Done when: the same quad is drawn into a window and its size follows the window.
4. Put the new files into `ImpossibleGpu`, `ImpossibleGpuTest` and `windows_layer` of `parts.json`. Done when: a program outside the SDK links a draw.

- [x] Add the methods of workload 3 to `abi/tiers.json`, `docs/gpu-workloads.md` and the catalogue in `tools/gen_imports.py`. Done when: `tests/test_seed.py` holds the list equal to the calls of all three workloads, and `tests/test_boundary.py` reads each slot out of the pinned headers. Cheaper substitute: numbers copied by hand.
- [x] Create the swap chain for an `im_window` through its Windows half in `src/gpu/device.c`. Done when: a cleared window presents its colour, read back before `Present` and off the screen of the `live` job after it. Cheaper substitute: a hidden device.
- [x] Create vertex, index, instance and constant buffers in `src/gpu/resources.c`. Done when: uploaded bytes of each kind read back equal, and a size of 0 or above 128 MB is refused. Cheaper substitute: one buffer kind.
- [x] Create textures in `src/gpu/resources.c`: 2D with one or all levels, 2D with four samples, 3D and depth, as `IM_GPU_BGRA8`, `IM_GPU_RGBA8`, `IM_GPU_R8`, `IM_GPU_RGBA16F` or `IM_GPU_DEPTH`. Done when: pixels given to each colour format, level and slice read back equal, also from a pitch wider than the row and with a last row that ends at its last pixel, the bytes between the rows of the reader stay untouched, and pixels for four samples or depth are refused. Cheaper substitute: one format.
- [x] Load compiled shaders from the bytes of §3 in `src/gpu/resources.c`. Done when: bytes that are cut short, of another format or profile, or with an offset or length that leads out of them are refused before Windows sees them, and one changed byte is refused by the checksum. Cheaper substitute: running it.
- [x] Draw in `src/gpu/draw.c`, with the whole state in the call so that no draw depends on the one before. Done when: a textured quad equals its CPU rendering within 1 step of 255 per channel, and draws in a row that differ in clip, sampling, blend, constants and target, one of which reads what the last one drew into, each give the pixels worked out for it alone. Cheaper substitute: a clear.
- [x] Draw as workload 3 asks in `src/gpu/draw.c`: instances with their own buffer, a texture read in the vertex shader, one slice of a 3D texture as target, adding and alpha to coverage. Done when: each has a case in `tests/fixtures/gpu_draw_test.c` whose pixels are worked out by hand and change when the state is left out, and the slices beside the target stay. Cheaper substitute: one picture of a scene.
- [x] Draw one `IM_GPU_RGBA16F` picture with four samples and a depth of its own in `tests/fixtures/gpu_draw_test.c`, resolve it and make all its levels on the card. Done when: the resolved edge has the mean of its samples, the nearer of two crossing shapes wins whatever comes first, and each level has the mean of the one above it. Cheaper substitute: each step alone, with another format.
- [x] Refuse what the threat model names in `src/gpu/draw.c` and `src/gpu/resources.c`. Done when: each refusal has a case that returns `IM_GPU_INVALID` with no call to Direct3D, counted in the test build. Cheaper substitute: the driver's own error.
- [x] Answer a refusal of Windows in `src/gpu/resources.c` and `src/gpu/device.c`. Done when: each call that makes something is failed once in the test build, returns `IM_GPU_FAILED` with NULL and nothing left behind, and the next one succeeds. Cheaper substitute: stopping the program.
- [x] Follow the window in `src/gpu/device.c`. Done when: 1,000 changes of size leave no object by the count of `Release` and less than 1 MB of private memory, a minimized window returns `IM_GPU_HIDDEN` and draws again after it is restored, and the picture has the pixels of the window after each step. Cheaper substitute: recreating the window.
- [x] Close in any order in `src/gpu/resources.c`. Done when: 1,000 rounds of make, draw and close leave as many objects as before, also when the `im_gpu` is closed first. Cheaper substitute: a rule that callers must keep.
- [x] Run `tests/fixtures/gpu_draw_test.c` from `tests/test_gpu.py` on the software device and on the graphics card. Done when: it prints which one it used and a run on the other fails the test, a computer without a card says so by name, and two threads with a device each draw different pictures at once. Cheaper substitute: whichever device opens.
- [x] Commit: `gpu: devices, resources and draw calls`

**Test checkpoint:** `python3 tools/build.py` exits 0, `python3 -m unittest tests.test_gpu` exits 0 on the graphics card and on the software device, and the pixel-compare test fails when `src/gpu/draw.c` swaps two channels.

> **Verified:** 2026-12-23 | §6 | bc7bf0a9c939d6b7cf75aba51270acd77255a677
> **Review:** `docs/reviews/d09-t03-s6.json`

## 7. Lost status on every call that can see it

Windows takes the device away when the driver is updated, hangs or the card goes. Every `gpu` call that Windows tells about it returns `IM_GPU_LOST` on the calling thread; from then on the `im_gpu` and everything made with it answer the same without touching the dead device, until the program has closed what it made and calls `im_gpu_recreate`.

**Requested-by:** impossible/screensavers 1797466157632118-df992e
**Phase:** 1
**Needs:** windows-host
**Surface:** no

**Corrected 2026-12-23:** Direct3D tells only calls that make something, read back, present or change a size; a draw, a clear and an upload return nothing, so before one of those four has seen the loss they still answer `IM_GPU_OK`. Any other refusal of Windows may hide a loss as well, so `GetDeviceRemovedReason` is asked after each. The device lives in `src/gpu/gpu_win.c`, where `im_gpu_recreate` goes. It works on the same `im_gpu`, because every pointer that the program keeps stays right then, and it is refused while anything made with the lost device is open, because a window takes no second canvas before the first is gone.

**Threat model:** Windows may take the device at any moment, also between two calls of a frame and while something is being made: nothing half made stays, the output is NULL, and no call of Direct3D but `Release` follows on the dead device. A program that goes on drawing gets `IM_GPU_LOST` each time and never a picture that nobody drew. A refusal that is no loss stays `IM_GPU_FAILED`. Wrong arguments, objects of another `im_gpu` among them, are `IM_GPU_INVALID` as before, lost or not. When no new device is there, `im_gpu_recreate` says why and the program goes on with its CPU path or asks again later: the lost `im_gpu` stays lost, can be asked again and can be closed. Another `im_gpu` on another thread has a device of its own and notices its own loss.

**Corrected 2026-12-23 (plan review):** A draw makes its blend, depth, rasterizer and sampler states the first time it needs them, and each of those can be told of the loss: such a draw answers `IM_GPU_LOST` and draws nothing. A draw whose states are there is told nothing, as said above. The way back of a refused change of size is not taken after a loss, and a loss on that way back is a loss. `im_test_gpu_answer_next` in `src/gpu/gpu_win.c` takes the result of the call and the reason that `GetDeviceRemovedReason` gives after it, so that a test can make each kind of refusal; the removal by Windows itself comes with §8.

**Build order:**

1. Add the two missing results to `tools/gen_imports.py`, and define `IM_GPU_LOST` and `im_gpu_recreate` in `include/impossible/gpu.h` with the rule for coming back. Done when: `python3 tools/gen_imports.py --check` exits 0 and `tests/fixtures/gpu_loader_test.c`, which uses both names, compiles.
2. Map each result of Direct3D in `src/gpu/resources.c`, `src/gpu/device.c` and `src/gpu/draw.c`. Done when: the table of calls and loss points in `tests/fixtures/gpu_draw_test.c` passes.
3. Open a new device in `src/gpu/gpu_win.c`. Done when: the scene drawn after `im_gpu_recreate` has the pixels of the one before the loss.

- [x] Map `DXGI_ERROR_DEVICE_REMOVED`, `DXGI_ERROR_DEVICE_RESET`, `DXGI_ERROR_DEVICE_HUNG` and `DXGI_ERROR_DRIVER_INTERNAL_ERROR` to `IM_GPU_LOST` in `im_gpu_result` of `src/gpu/resources.c`, and ask `GetDeviceRemovedReason` after any other refusal. Done when: a table in `tests/fixtures/gpu_draw_test.c` loses the device at each call of Direct3D that returns a result, and the call of the program that made it returns `IM_GPU_LOST` with a NULL output on the calling thread. Cheaper substitute: a flag read later.
- [x] Tell a loss from any other refusal in `im_gpu_result` of `src/gpu/resources.c`. Done when: a table in `tests/fixtures/gpu_draw_test.c` gives a call each of the four results directly, an ordinary refusal with each of the four as the reason, and an ordinary refusal of a healthy device: the first eight are `IM_GPU_LOST`, the last is `IM_GPU_FAILED` and the next call works; a format that the card has not stays `IM_GPU_UNSUPPORTED`. Cheaper substitute: one result for all.
- [x] Take no way back after a loss in `im_gpu_canvas_resize` of `src/gpu/device.c`. Done when: a loss at the change of size makes no second one, a loss on the way back after an ordinary refusal answers `IM_GPU_LOST`, and neither makes a call of Direct3D but `Release` afterwards. Cheaper substitute: the way back in every case.
- [x] Name the status in `im_gpu_status_name` of `parts/gpu/gpu.c`. Done when: `tests/fixtures/gpu_loader_test.c` reads `lost`, and `im_gpu_status_is_no_gpu` is false for it, because the program had a device and may get one again. Cheaper substitute: `unknown`.
- [x] Mark the `im_gpu` lost in `src/gpu/resources.c`, and answer `IM_GPU_LOST` first in every call that takes it or an object made with it, in `src/gpu/resources.c`, `src/gpu/draw.c` and `src/gpu/device.c`. Done when: each public call that returns a status is made after a loss, returns `IM_GPU_LOST`, and the count of calls of Direct3D stays where it was; wrong arguments are `IM_GPU_INVALID` still. Cheaper substitute: undefined behaviour.
- [x] Close after a loss in `src/gpu/resources.c` and `src/gpu/device.c`. Done when: from the moment in which the loss is told, inside the call that hears of it too, nothing but `Release` is called: a loss while a canvas is opened, after a draw that left its resources bound, and at the end of the device itself in `src/gpu/gpu_win.c`; closing in any order leaves no object by the count. Cheaper substitute: leaving them to the end of the program.
- [x] Add `im_gpu_recreate` in `src/gpu/gpu_win.c`. Done when: after a loss and the closing of what was made, the same `im_gpu` draws the same pixels into a texture and into the window whose canvas was lost; an `im_gpu` that is not lost is left as it is with `IM_GPU_OK`; one with open objects is `IM_GPU_INVALID`; the device, the context and the factory are taken anew and the old ones given back, so that 100 losses one after the other leave as many given back as taken; and for each step of the opening that fails, the answer is the one that `im_gpu_open` gives for it, nothing half opened stays, the `im_gpu` stays lost, a later call works and closing it without one works too. Cheaper substitute: restarting the program.
- [x] Keep each loss to its own `im_gpu` in `src/gpu/gpu_win.c` and `src/gpu/gpu_state.h`: what a test makes fail belongs to the thread that asked for it. Done when: in `tests/fixtures/gpu_draw_test.c` one thread loses its device and opens it again 20 times while another draws and reads the right pixels, and then the other loses its own. Cheaper substitute: two healthy devices.
- [x] Document the rule in `include/impossible/gpu.h`: close everything, call `im_gpu_recreate`, make it again, or go on with the CPU path. Done when: the site build shows the rule above the function. Cheaper substitute: the design record.
- [x] Commit: `gpu: a lost status on every call`

**Test checkpoint:** `python3 tools/build.py --no-test` and `python3 -m unittest tests.test_gpu` exit 0, and `gpu-draw-test.exe` fails when `src/gpu/draw.c` returns success after a lost device.

> **Verified:** 2026-12-23 | §7 | bc7bf0a9c939d6b7cf75aba51270acd77255a677
> **Review:** `docs/reviews/d09-t03-s7.json`

## 8. Test hook for removing the device

> **Started:** 2026-12-23T07:31Z

The test build of the `gpu` part takes the device of one `im_gpu` away on demand: at its next present, at its next change of size, or at once.

**Phase:** 1
**Needs:** windows-host
**Surface:** no

**Corrected 2026-12-23:** Direct3D 11 has no method that removes a device, so the hook gives `DXGI_ERROR_DEVICE_REMOVED` in place of the call of Direct3D, as the hooks of §7 do, and needs no method that `abi/tiers.json` does not list. Those work by the name of a call and by thread; this one belongs to one `im_gpu`, because §10 names the moment and not the call. The tests of the part stand in `tests/fixtures/gpu_draw_test.c`; there is no `tests/fixtures/test_gpu.c`.

**Threat model:** The hook is in no program that ships: a shipping target that names it does not link, and the shipping library holds neither its file nor its mark in `struct im_gpu`. What was asked for one `im_gpu` never strikes another, on the same thread or not. It strikes once, at the call it was asked for: other calls of Direct3D before it work, a present or a change of size that Windows is not asked for (a hidden window, the same size) leaves it waiting, and `im_gpu_recreate` and `im_gpu_close` take it back. After it strikes, the `im_gpu` is lost by the rules of §7.

**Corrected 2026-12-23 (plan review):** What was asked for waits as long as the device lives, not longer: `im_gpu_recreate` of a healthy `im_gpu` does nothing and leaves it waiting, a new device after another loss knows nothing of it, and an `im_gpu` that was closed while a canvas holds its device still loses it at that canvas. For the moment now there is no call before it: the `im_gpu` is lost when the function returns.

**Build order:**

1. Write `src/gpu/test_hook.c` and add it to `ImpossibleGpuTest` in `cmake/ImpossibleSDK.cmake`. Done when: a shipping target that references it fails to link.
2. Use it in `tests/fixtures/gpu_draw_test.c`. Done when: each moment loses the device there and nowhere else.

- [x] Add `im_test_gpu_remove_device(im_gpu *, im_test_gpu_moment)` in `src/gpu/test_hook.c`, declared in `src/gpu/gpu_hooks.h` and compiled only into `ImpossibleGpuTest`. Done when: the shipping consumer in `tests/test_gpu.py` that names it fails to link with its name in the message, and `ImpossibleGpu` has no `test_hook.c`. Cheaper substitute: an environment variable.
- [x] Choose the moment among the next present, the next change of size and now, by one line before `Present` and one before `ResizeBuffers` in `src/gpu/device.c` that is empty in a shipping build. Done when: a table in `tests/fixtures/gpu_draw_test.c` arms each moment, makes the other calls and those that Windows is not asked for (a minimized window, the same size) first and sees them answer as usual, and only the chosen call answers `IM_GPU_LOST`; after now the very next call does; after each moment the loss stays, no call of Direct3D is made, and after `im_gpu_recreate` the picture has its pixels. Cheaper substitute: now only.
- [x] Keep it to its `im_gpu` in `src/gpu/gpu_state.h`. Done when: with two of them on one thread and a window each, arming one leaves the present and the change of size of the other alone, two threads that both asked before either reached its call lose each their own, and a new device has nothing waiting. A test in `tests/test_gpu.py` finds no trace of the hook in what the preprocessor leaves of the shipping sources. Cheaper substitute: the next call of the thread.
- [x] Add no method: `src/gpu/test_hook.c` calls only wrappers of `src/gpu/im_d3d.h`. Done when: `python3 tools/gen_imports.py --d3d-header src/gpu/im_d3d.h --check` exits 0 with that file unchanged, and a test in `tests/test_gpu.py` finds no `lpVtbl` in any other file of `src/gpu/`. Cheaper substitute: killing the driver.
- [x] Commit: `gpu: a test hook to remove the device`

**Test checkpoint:** `python3 tools/build.py --no-test` and `python3 -m unittest tests.test_gpu` exit 0, and a shipping target that references the hook fails to link.

> **Verified:** 2026-12-23 | §8 | bc7bf0a9c939d6b7cf75aba51270acd77255a677
> **Review:** `docs/reviews/d09-t03-s8.json`

## 9. GPU proof sample and start-up failures

> **Started:** 2026-12-23T07:58Z

One executable draws a layered canvas in its window with the graphics card and, through the same start-up path, reaches the same picture on the processor when there is no Direct3D to use.

**Phase:** 1
**Needs:** windows-host, display-session
**Surface:** no

**Corrected 2026-12-23:** The three failures are there already: `im_test_gpu_set_open_fault` of `src/gpu/gpu_hooks.h` makes a DLL that does not load, an export that is missing and a device that no adapter gives, inside `im_gpu_open`. The sample needs no hook of its own: `tests/fixtures/gpu_sample_test.c` compiles `samples/gpu/main.c` itself with the test build of the part, puts the failure in place and starts it through its own `im_main`. The sample ships as `hello-gpu`, as `hello-window` does.

**Threat model:** A program always starts: without `d3d11.dll`, without its export or without an adapter the window opens and shows the picture that the card would show. A person who drags a layer sees it follow on both paths. A card that opens and then refuses a texture, a shader or the canvas leads to the processor too, with nothing left open. A window without pixels draws nothing and is no failure. The processor's picture may differ by 2 of 255 in a channel, because each side rounds each of the three layers once, and by nothing else: no layer missing, moved or in another order.

**Corrected after the plan review:** Both painters are held against numbers worked out by hand for each layer, each overlap, the ground and the place that a layer left, and then against each other. A drag comes in as pointer messages and ends with the button, with a lost capture and with a lost focus. A frame that nobody can see (`IM_GPU_HIDDEN`) is no failure: the card goes on. A refusal that is no loss, after a frame was shown, leads to the processor in a new window, as §10 does it.

**Build order:**

1. Write `samples/gpu/main.c` with one description of the layers, `samples/gpu/layer.hlsl` and both painters. Done when: `hello-gpu --one-frame` prints its path and exits 0.
2. Write `tests/fixtures/gpu_sample_test.c` and the cases in `tests/test_gpu.py`. Done when: each failure ends in the processor's picture.
3. Correct `docs/gpu-workloads.md`. Done when: its check passes.

- [x] Describe the canvas once in `samples/gpu/main.c`: a background and three layers, each a premultiplied picture with a place and an opacity. Done when: both painters read this description and neither holds a place, a colour or an order of its own. Cheaper substitute: two scenes.
- [x] Draw it with the graphics card through `im_gpu_canvas` in `samples/gpu/main.c`, with the two shaders of `samples/gpu/layer.hlsl` built by `impossible_add_shader` from §3. Done when: `samples/gpu/` holds no shader bytes and the frame read before it is shown has the three layers. Cheaper substitute: embedded bytes.
- [x] Draw it on the processor into the pixels of the window in `samples/gpu/main.c`. Done when: at two window sizes and with a layer dragged to another place the two frames differ by at most 2 in each channel. Cheaper substitute: a message that there is no card.
- [x] Go to the processor when `im_gpu_open` or anything after it fails in `samples/gpu/main.c`. Done when: `tests/test_gpu.py` starts the sample with a DLL that does not load, a missing export and no adapter, and with a refused canvas, shader and texture; each run prints `drawing on the processor: <status>`, shows the processor's picture, leaves no object and exits 0, and a sample without its processor path fails the test. Cheaper substitute: checking the exit code.
- [x] Say in `include/impossible/gpu.h` that a window which has shown a frame of a canvas takes no other drawing any more, also after the canvas is closed, so that a program goes on without the card in a new window. Done when: the header names it at `im_gpu_canvas` and at `im_gpu_recreate`. Cheaper substitute: finding a black window.
- [x] Make the sources in `docs/gpu-workloads.md` true: the shared table and those of the canvas and of the savers name the file of `src/gpu/` that makes each call, and the five methods that only Recto needs leave the table of the canvas. Done when: a test in `tests/test_seed.py` finds each call in the file its row names, and the union still equals `abi/tiers.json`. Cheaper substitute: planned call sites.
- [x] Commit: `samples: the GPU proof sample`

**Test checkpoint:** `python3 tools/build.py --no-test`, `python3 -m unittest tests.test_gpu` and `python3 -m unittest tests.test_seed -k gpu` exit 0. `tests.test_gpu` fails when `samples/gpu/main.c` has no processor path or shows no frame.

> **Verified:** 2026-12-23 | §9 | bc7bf0a9c939d6b7cf75aba51270acd77255a677
> **Review:** `docs/reviews/d09-t03-s9.json`

## 10. Device loss at present and on resize

> **Started:** 2026-12-23T07:58Z

With the window of the sample open, Windows takes the device away, once while a frame is shown and once while the size changes, and the window goes on showing the canvas: with a new device, or on the processor when there is none.

**Phase:** 1
**Needs:** windows-host, display-session
**Surface:** no

**Corrected 2026-12-23:** After the first frame of a flip swap chain GDI no longer works with that window, also when the chain is gone (Microsoft, `DXGI_SWAP_EFFECT` remarks), and `im_window` shows the pixels of the processor through GDI. A sample that lost its device for good therefore opens a second window at the place of the first, closes the first and draws there. The loss is made with `im_test_gpu_remove_device` of §8, and no new device with `im_test_gpu_set_open_fault`.

> **Started:** 2026-12-23T08:24Z

**Threat model:** The device goes while a frame is shown or while the size changes: the sample closes what it made, asks for a new device once and draws the same frame again, so the person sees the canvas and not a hole. With no new device the canvas stands in a new window of the same size, place and state, on the processor, and the program does not end when the old window closes. A second loss is met as the first was. Nothing asks for a device without end: one attempt for each loss.

**Corrected after the plan review:** A new device may refuse a texture, a shader, a buffer or the canvas, or go before its first frame: what was made is closed and the processor takes over in a new window, without a third device. The loss comes while a layer is dragged, so the frame after it is the new one and not the one before. The new window works: it takes a drag, a change of size and a close, and a maximized one comes maximized with the place to return to. When Windows gives no second window the program says why and ends with 1. When only the place is refused the window opens where Windows puts it. A window that lay across two displays comes whole to one, which is the rule of `im_window_set_placement`.

**Build order:**

1. Come back from a loss in `samples/gpu/main.c`. Done when: the frame after it is drawn by the card.
2. Go on in a new window when no device comes. Done when: that window shows the processor's picture.
3. Add the cases to `tests/fixtures/gpu_sample_test.c` and `tests/test_gpu.py`. Done when: each fails when the sample ignores `IM_GPU_LOST`.

- [x] Come back after a loss at a present in `samples/gpu/main.c`: close the pictures, the shaders and the canvas, call `im_gpu_recreate`, make them again and draw the frame. Done when: `tests/test_gpu.py` takes the device at a present and the same paint shows the frame of the drag with the new device. Cheaper substitute: removing between frames.
- [x] Come back after a loss at a change of size in the same way. Done when: the device goes inside `im_gpu_canvas_resize`, the frame has the new size and the right pixels, and after 20 losses at each moment no object is left. Cheaper substitute: a resize without loss.
- [x] Go on without a card in a new window in `samples/gpu/main.c`. Done when: with no new device after either loss one window is open, it stands where the first stood with its size, it shows the processor's picture, the path is printed and the program runs on until that window closes. Cheaper substitute: drawing into the old window, which stays as it was.
- [x] Commit: `gpu: survive device loss at presentation and resize`

**Test checkpoint:** `python3 tools/build.py --no-test` and `python3 -m unittest tests.test_gpu` exit 0, the software device without a skip on Windows. The latter fails when `samples/gpu/main.c` ignores `IM_GPU_LOST` and when it stays in the old window.

> **Verified:** 2026-12-23 | §10 | d92877707c6cb1296ad824f9b35d85fc71ef23df
> **Review:** `docs/reviews/d09-t03-s10.json`

## 11. Effective tier and the GPU planted cases

> **Started:** 2026-12-24T16:15Z

**Corrected 2026-12-24:** re-planned with `todo-graph.py replan`; the build first began at 2026-12-23; its review chain is kept as `docs/reviews/09-platform/D09-T03-s11-chain1.md`. That chain's plan review saw a commit one minute after the one that planted the cases, and a plan is looked at before its build. The cases stand as they were built; the plan, a round and a completion look at them again as they are.

With the first GPU consumer, a Desktop-tier app linking `gpu` must fail, and a correctly declared GPU program must pass through packaging.

**Phase:** 1
**Needs:** windows-host
**Surface:** no

**Threat model:** A slip of somebody who writes a program or a source of the `gpu` part, not an attack on the build. A program that links the part and says it is a Desktop program would be offered to a system that has no graphics card to give it. The rule stands in two places, the build and the packaging, and each is asked by itself: the packaging gets the program that the build refused. A source of the part that calls Windows by hand is refused like that of every other part. Nothing that is planted is run.

**Build order:**

1. Keep the GPU tier that `parts.json` declares on the `gpu` part. Done when: the build and the packaging each refuse the Desktop program for it, and take it when the part has a lower tier.
2. Hold the cases that stand in the class `Planted` of `tests/test_boundary.py`, which `D09 T02 §14` made. Done when: each is asserted with every rule on, and gets through when its rule is off.

- [x] Plant a Desktop-tier program that links `gpu` in `tests/fixtures/boundary/gpu_desktop.c`. Done when: the build and `tools/app_build.py` both fail with the effective tier and the part named and say what to write and where, the packaging also as a command with a program that was built right and an `app.json` that says too little (`tests/test_apps.py`). Cheaper substitute: checking imports only.
- [x] Add a correctly declared GPU program to `tests/fixtures/boundary/gpu_ok.c`. Done when: it builds, passes `tools/check_imports.py` at the GPU tier and passes packaging. Cheaper substitute: the sample alone.
- [x] Plant a GPU-part object that names a private name outside the Windows half. Done when: it fails with the private-name diagnostic. Cheaper substitute: the portable-part case.
- [x] Commit: `tests: the GPU planted cases`

**Test checkpoint:** `python3 tests/test_boundary.py` and `python3 tests/test_apps.py EffectiveTier.test_effective_tier_end_to_end_reused_build_dir` exit 0, and the Desktop case fails (the planted program is wrongly accepted) when the tier is removed from the `gpu` entry in `parts.json`.

> **Verified:** 2026-12-24 | §11 | cd5b9e7ad98189353529eee5d1aa3bf03304c054
> **Review:** `docs/reviews/d09-t03-s11.json`

## 12. GPU tier docs and the OS need

The site documents the tier, and the OS gets what it needs to implement.

**Corrected 2026-12-23 (plan review):** `gen_imports.py --check` checks nothing yet, a generator that is compared with itself proves no whole list, and a recovery that is only compiled may be wrong. So the bare `--check` covers both generated files, a test reads the page back and compares it with the tier, the guide quotes the recovery from the tested sample, and its own program is a whole project that names the GPU part.

**Phase:** 1
**Needs:** none
**Surface:** no

**Threat model:** A page that says something else than the tier does, not an attack. A program that is written after the guide would stop where there is no graphics card, or draw nothing after the card was lost; so the programs of the guide are built from the page itself, and the statuses and the order of closing are those of `include/impossible/gpu.h`. A list for the OS that leaves out a method would let a program in that then stops; so the list is generated from the same file as the build check, and a changed tier with an old page is refused. Nothing of the OS repository is written.

**Build order:**

1. Write `docs/guide/gpu.md`. Done when: the site build compiles its program, and its recovery is quoted from `samples/gpu/main.c`.
2. Generate the OS need as `docs/impossible-os-gpu.md`. Done when: a test reads every function, resolved name and method of `abi/tiers.json` back from it, each under its library or interface.

- [x] Write `docs/guide/gpu.md` with the tier, its rule that every feature has a CPU path, the lost status and the sample. It has one whole C and CMake project with `GPU TIER 6`, and quotes the recovery after a loss, the move to a new window and the shader line with `from=`, so that they are the lines the tests of `D09 T03 §9` run. Done when: `python3 tools/site/build.py --check` builds the project and finds the quotes in their files, and `tests.test_boundary.GpuNeedOfImpossibleOS` fails when the project, its `GPU` or a step of the recovery is gone. Cheaper substitute: the design record, or recovery code of the page's own that nothing runs.
- [x] Generate `docs/impossible-os-gpu.md` from `abi/tiers.json` with `tools/gen_imports.py --os-need`, and let the bare `--check` compare it and `src/gpu/im_d3d.h`. Done when: the test reads the page back into (kind, library or interface, name) and finds the tier's own set, a page without one function, one resolved name, one method or one `Release` of several is told apart, a changed tier with the old page exits 1 with "is missing or out of date", a new run makes the check exit 0, and the test runs in the normal build. Cheaper substitute: a hand list, or a generator compared with itself.
- [x] State in it that reading `resolved` and `methods` is a change to the OS's `scripts/imports.py --needs`, made in the OS import section of the tier and reporting an unprovided method under its interface. Done when: the page says so and the SDK edits nothing in the OS repository. Cheaper substitute: editing the OS repository.
- [x] Commit: `docs: the GPU tier and the OS need`

**Test checkpoint:** `python3 tools/site/build.py --check` exits 0, `python3 tools/gen_imports.py --check` exits 0 on the kept files and 1 with the page named when `abi/tiers.json` changes without regeneration, and `python3 -m unittest tests.test_boundary.GpuNeedOfImpossibleOS` passes.

> **Verified:** 2026-12-24 | §12 | d92877707c6cb1296ad824f9b35d85fc71ef23df
> **Review:** `docs/reviews/d09-t03-s12.json`

## 13. A hidden canvas asks nothing until it is seen

Behind the lock screen `im_gpu_canvas_present` answers `IM_GPU_HIDDEN`, and a program can only draw again later and ask. The sample does so twice a second, which takes 60 ms of processor time in 10 seconds, six times what a program at rest may take. Windows can say when the window is seen again.

**Corrected 2026-12-23 (plan review):** the threat model stands as it was accepted, and is met this way. The message carries nothing: it makes the whole window due for painting, which Windows joins into one paint, and the paint of the program draws on the canvas that it has then. So a message that is late, doubled or from another program costs one paint at most. Where Windows refuses to tell, a clock of the window of its own paints it every 500 ms until a frame is seen; where it refuses that clock too, a posted message takes its place. A window that comes back from minimized or from the lock screen is painted by what says so already, also when Windows told nothing.

**Phase:** 1
**Needs:** windows-host
**Surface:** no

**Threat model:** Windows may refuse to tell, tell twice, tell after the canvas or the window is closed, or tell a window that has a new canvas after a lost device. None of these may crash, draw for a canvas that is gone or leave the window without a frame: where Windows does not tell, the window gets a frame twice a second, as the sample asks for today. A message with the same number from another program causes one frame at most.

**Build order:**

1. Add both methods to the catalogue of `tools/gen_imports.py` and to `abi/tiers.json`. Done when: `--check` is clean.
2. Ask Windows in `src/gpu/device.c`, with `IDXGIFactory2::RegisterOcclusionStatusWindow`. Done when: a canvas registers its window and its close takes that back with the same number.
3. Take the message in `src/window.c` and make the window due. Done when: the sample needs no clock.
4. Start the clock of the window from the canvas where Windows refused. Done when: no program needs to know which of the two it is.

- [x] Add `RegisterOcclusionStatusWindow` (21) and `UnregisterOcclusionStatus` (23) to `tools/gen_imports.py` and `abi/tiers.json`, and generate `src/gpu/im_d3d.h`. Done when: `--check` is clean and a call through each reaches Windows. Cheaper substitute: a call through a number in the table.
- [x] Register in `src/gpu/device.c` when a canvas opens and take it back when it closes, also after a lost device. Done when: `tests/test_gpu.py` counts 100 and more registrations that worked, each taken back once with its own number, over 100 canvases and 20 losses. Cheaper substitute: leaving it to the factory.
- [x] Make the window due in `src/window.c` when the message comes, without the frame clock of the program. Done when: a window without `tick` and one with a frame already asked for are both painted once, two messages at once bring one paint, and one after the canvas closed, after the window closed or for a new canvas does no harm. Cheaper substitute: `im_window_request_frame`, which only calls `tick` and takes the place of the clock of the program.
- [x] Paint every 500 ms from a clock of the window while a canvas is hidden that Windows refused to watch. Done when: with a refused registration paints come one after another and end with the first frame that is seen or with the canvas, and with a refused clock too a posted message brings the next one. Cheaper substitute: leaving it to each program.
- [x] Hold the way back from minimized and from the lock screen. Done when: a minimized window that is restored presents again without any message of ours, and an unlocked session makes the window due. Cheaper substitute: trusting the message alone.
- [x] Say in `include/impossible/gpu.h` and `docs/guide/gpu.md` that the paint comes by itself. Done when: neither tells a program to ask. Cheaper substitute: the guide alone.
- [x] Drop the clock of `samples/gpu/main.c`, and lower `idle_ms` of `hello-gpu.exe` in `tests/program-limits.json` to what is left. Done when: `tools/program_limits.py` measures `own_idle_ms` under 10 for the sample on the private desktop, drawing with Direct3D and hidden, and measures more with the clock put back. Cheaper substitute: a longer wait.
- [x] Commit: `sdk: a hidden canvas is told when it is seen`

**Test checkpoint:** `python3 -m unittest tests.test_gpu tests.test_apps.ProgramLimits` exits 0, and the measure of the sample goes over its limit when its clock is put back. The way from hidden to seen is run on GitHub, whose machine has no person at it: a second desktop is shown there and taken away again, and the canvas presents by itself.

> **Verified:** 2026-12-23 | §13 | 2326b58a504032dc2af67a03d89f1ba7a320fa85
> **Review:** `docs/reviews/d09-t03-s13.json`

## Verification

- `tests/test_gpu.py` passes: three start-up failure cases and two device-loss cases reach a drawn canvas.
- A Desktop-tier program linking `gpu` fails the build and packaging, and a correctly declared GPU program passes both.
- `python3 scripts/todo-graph.py validate` and `python3 scripts/todo-graph.py plan --check` pass.
