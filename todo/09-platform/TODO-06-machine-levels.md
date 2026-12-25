---
schema_version: 1
id: machine-levels
domain: 09-platform
status: active
title: "TODO-06 -- Machine Levels"
---

# TODO-06 -- Machine Levels

> **Goal:** A program costs less on a small, hot or empty machine and more on a strong one, without code of its own: the SDK knows one of three levels, Light, Balanced or Full, its drawing, animation and caches follow it, and what a person can do is the same at each.

> **Current state:** Measured 2026-12-23 at `62b7e65b`. The SDK has no level. `src/appearance.c` reads reduced animation and transparency as the person set them, `ui/animate.c` and `ui/material.c` follow those two, and nothing reads memory, battery or a remote session: `abi/tiers.json` has no `GlobalMemoryStatusEx`, `GetSystemPowerStatus` or `RegisterPowerSettingNotification`. `tools/program_limits.py` measures on the machine as it is, with one set of limits. Impossible OS plans the same three levels in its `todo/10-platform-services/TODO-14-machine-levels.md`.

## Inputs

- Requests `1798038581743748-c0a08f` (cadence/oliver-grant, the two decisions of the operator of 2026-12-23) and `1798038859201015-ef5f53` (impossible/watcher, the interface with Impossible OS).
- `src/appearance.c` and `include/impossible/appearance.h`: how a setting of Windows is read and its change is told; §1 and §2 take the same way.
- `ui/animate.c`, `ui/material.c`, `ui/shadow.c`, `ui/picture.c`, `ui/glyphs.c`: what §4 and §5 make cheaper.
- `tools/program_limits.py`: the limits that §6 gives a second leg.
- -> XREF: D09 T04 §1 -- the oldest arm64 processor, which is the small machine of §6
- -> XREF: D01 T01 §25 -- how a program names its limits

## Outcome

- One call gives the level and one event tells a change, on Windows and on Impossible OS, and a program that calls neither still costs less where the level is Light.
- Reduced motion and transparency that a person set win over the level, both ways.
- The limits of a program hold on a machine with little memory, two processor cores and no graphics card.

**Adjacency:** all=not-applicable (a level is read and never stored; the setting that fixes one belongs to Impossible OS)

**Adjacency rationale:** The level belongs to the machine. A program keeps nothing of it, and what a person chooses about it stands in the settings of the system.

## Implementation Order

| Order | Section | Deliverable | Depends On | Status |
| ----- | ------- | ----------- | ---------- | ------ |
| 1 | §1 | The level that the system tells | -- | [ ] |
| 2 | §2 | The level that Windows does not tell | §1 | [ ] |
| 3 | §3 | Animation, material and shadow follow the level | §2 | [ ] |
| 4 | §4 | Caches follow the level | §2 | [ ] |
| 5 | §5 | The limits hold on a small machine | §3, §4 | [ ] |
| 6 | §6 | Guide of the levels, and the programs hear of them | §5 | [ ] |

## 1. The level that the system tells

Impossible OS tells the level as a power setting with a GUID of its own, so no function is new. This header owns the GUID and the values, and the OS takes them with its pin.

**Phase:** 4
**Needs:** windows-host
**Surface:** no

**Threat model:** Any program can send a window message, so a level that comes from one is a hint about cost and never decides what is allowed. A value above 2, a wrong length or a wrong GUID is left alone. A system that knows no such setting may refuse the registration or accept it and stay silent; both mean that nobody told a level.

**Build order:**

1. Write `include/impossible/machine.h`. Done when: it holds the GUID, the three values and the call.
2. Register each window in `src/window.c`. Done when: a message of the system changes the level and is told once.

- [ ] Write `include/impossible/machine.h` with `im_machine_level` (`IM_MACHINE_LIGHT` 0, `IM_MACHINE_BALANCED` 1, `IM_MACHINE_FULL` 2), the bytes of `GUID_IMPOSSIBLE_MACHINE_LEVEL` and `im_machine_level_now()`. Done when: `tools/header_check.py` passes and C and C++ both compile it. Cheaper substitute: numbers in the text of the guide.
- [ ] Add `RegisterPowerSettingNotification` and `UnregisterPowerSettingNotification` to `abi/tiers.json`. Done when: a window program at tier 1 links and passes `tools/check_imports.py`. Cheaper substitute: a lookup by name.
- [ ] Register in `src/window.c` when a window opens and take it back when it closes. Done when: 100 windows leave no registration behind, and a refusal opens the window all the same. Cheaper substitute: one registration that is never taken back.
- [ ] Read `PBT_POWERSETTINGCHANGE` in `src/window.c` and send `IM_MACHINE_LEVEL_CHANGED` once for each change. Done when: the present value at the start, a repeated value, a value of 3, a short length and another GUID are each tested in `tests/fixtures/test_windows.c`. Cheaper substitute: an event for each message.
- [ ] Commit: `sdk: the level that the system tells`

**Test checkpoint:** `python3 -m unittest tests.test_private_desktop tests.test_seed` exits 0, and the case of a value of 3 fails when the check of the range is taken out.

## 2. The level that Windows does not tell

Windows has no such setting. There the SDK chooses from what Windows reports, never from the name of a machine.

**Phase:** 4
**Needs:** windows-host
**Surface:** no

**Threat model:** Not an attack: a wrong choice makes a program look cheaper than it needs to or cost too much. The numbers can fail to be read, and then the level is Balanced. A machine at a border must not go up and down, because each step repaints.

**Build order:**

1. Write the rule as one function without Windows in `ui/machine.c`. Done when: a table of machines gives the level of each.
2. Read its numbers in `src/machine.c`. Done when: a change of the battery or of the session is told.

- [ ] Write the rule in `ui/machine.c`: memory, processor cores, a graphics card, battery saver, a remote session and memory that is short now. Done when: a table in `tests/test_ui.py` names at least twelve machines and the level of each, a virtual machine and a PC of 2012 among them. Cheaper substitute: a rule inside the Windows code.
- [ ] Read `GlobalMemoryStatusEx`, `GetSystemPowerStatus`, `GetSystemMetrics(SM_REMOTESESSION)` and the processor count in `src/machine.c`, with their entries in `abi/tiers.json`. Done when: each one that fails is planted and gives Balanced or the rest of the rule. Cheaper substitute: memory alone.
- [ ] Step down at once and up only after 60 s in which every number allowed it. Done when: a clock in the test shows that numbers that change each second bring one step down and none up. Cheaper substitute: no wait.
- [ ] Look again only at a message of Windows (power, session, memory) in `src/window.c`, never by a clock at rest. Done when: `own_idle_ms` of `hello-window.exe` is what it was. Cheaper substitute: a look each second.
- [ ] Let the level of the system win over the rule as soon as it is told. Done when: both orders of the two are tested. Cheaper substitute: the last one that came.
- [ ] Commit: `sdk: a level of its own where Windows tells none`

**Test checkpoint:** `python3 -m unittest tests.test_ui tests.test_private_desktop` exits 0, and `tools/program_limits.py` finds `hello-window.exe` inside its limits.

## 3. Animation, material and shadow follow the level

What costs most on a small processor is what a person misses least.

**Phase:** 4
**Needs:** windows-host
**Surface:** yes

**Job:** A person with a small machine gets a window that answers at once, with every control and every state that the others have.

**Treatment:** Light shows end states without movement, a solid fallback in place of a material, and shadows of one layer. Balanced and Full look as today.

**Chrome:** none of its own; every control keeps its size, its place and its colours of text.

**Fidelity:** WinUI 3 with transparency effects off and animation effects off is the reference of Light; today's references hold for Balanced and Full.

**Threat model:** Not an attack: a cheaper look may hide something. A state that only a movement showed would be lost at Light, so every end state is drawn. What a person set wins: reduced motion stays reduced at Full, and a person who turned animation on keeps it at Light.

**Build order:**

1. Let `ui/animate.c` ask the level where it asks for reduced motion. Done when: Light ends each transition in its first frame.
2. Let `ui/material.c` and `ui/shadow.c` take the cheap way at Light. Done when: the pictures of Light equal the references.

- [ ] Take the level into the one place that decides reduced motion in `ui/host.c`. Done when: the four combinations of level and setting are tested. Cheaper substitute: a check in each control.
- [ ] Use the fallback of a material at Light in `ui/material.c`. Done when: contrast of text is measured against the fallback in both themes. Cheaper substitute: a flat grey.
- [ ] Draw shadows with one layer at Light in `ui/shadow.c`. Done when: `tools/bench.py` shows the scene with pop-ups at least a third cheaper. Cheaper substitute: no shadow, which hides where a menu ends.
- [ ] Repaint once when the level changes in `ui/tree.c`. Done when: a change with an open menu keeps the menu, the focus and the text that was typed. Cheaper substitute: the next start.
- [ ] Commit: `ui: animation, material and shadow follow the level`

**Test checkpoint:** `python3 -m unittest tests.test_ui` exits 0, and a control that is missing at Light, planted in the test, fails it.

## 4. Caches follow the level

Pictures and glyphs are kept so that the next frame is cheap. On a machine with little memory that is the wrong way round.

**Phase:** 4
**Needs:** none
**Surface:** no

**Threat model:** Not an attack: a cache that is made smaller while it is read would give away memory in use. So a cache lets go only between two frames.

**Build order:**

1. Give the caches of `ui/glyphs.c` and `ui/picture.c` a budget by level. Done when: a test reads the bytes of each.
2. Let go when the level steps down. Done when: the memory falls before the next frame.

- [ ] Set the budget of the glyph cache by level in `ui/glyphs.c`. Done when: text of 5,000 different glyphs draws the same pixels at each level. Cheaper substitute: one size for all.
- [ ] Set the budget of kept pictures and layers by level in `ui/picture.c` and `ui/layer.c`. Done when: a picture larger than the whole budget is still drawn. Cheaper substitute: refusing it.
- [ ] Let go of what is over the budget between two frames after a step down. Done when: a step down in the middle of a frame draws that frame right. Cheaper substitute: at once.
- [ ] Commit: `ui: caches follow the level`

**Test checkpoint:** `python3 -m unittest tests.test_ui` exits 0, and drawing the same scene at each level gives equal pixels.

## 5. The limits hold on a small machine

The limits of a program are measured on the machine at hand. A second leg gives it 1 GB of memory, two cores and no graphics card.

**Phase:** 4
**Needs:** windows-host
**Surface:** no

**Threat model:** A leg that measures nothing would pass. So the tool proves that the bounds were in force: it reads the memory limit, the cores and the painter back from the running program. No load is made on the computer of a person; the bounds belong to the one program.

**Build order:**

1. Start the program inside bounds in `tools/program_limits.py --small`. Done when: a program that takes more memory or cores is seen to be refused them.
2. Run it in the `build.yml` of the SDK and of a new program. Done when: a slow program fails there.

- [ ] Bound memory and cores with the job of the program in `tools/program_limits.py`. Done when: the tool reads both back, and a planted program that asks for 2 GB is refused. Cheaper substitute: a number in the report.
- [ ] Draw on the processor and set the level to Light in that leg. Done when: the report names both. Cheaper substitute: the card of the machine.
- [ ] Keep `file_kb`, `private_kb`, `idle_ms` and all growth limits as they are, and give `hover_ms`, `press_ms`, `key_ms` and `first_picture_ms` twice the time. Done when: `gallery.exe` and `hello-window.exe` hold them, or the number that they need stands in `docs/guide/own-program.md` with its reason. Cheaper substitute: no limits for the small leg.
- [ ] Read a limit of the small leg from `limits` of `app.json`, as `{"limit": N, "small": M, "why": "..."}`. Done when: `tools/app_json.py` refuses a small limit without a reason. Cheaper substitute: a second file.
- [ ] Measure a repeat, a toggle and a hyperlink button of WinUI (`reference/`) beside the SDK's with `tools/program_limits.py`, 100 presses each on the same machine (completion review of `D05 T01 §6`, gap 4). Done when: the report has the median and the 95th percentile from input to picture of both, and any that is slower than WinUI's has a section of its own. Cheaper substitute: the SDK's numbers alone.
- [ ] Commit: `tools: the limits of a small machine`

**Test checkpoint:** `python3 -m unittest tests.test_program_limits tests.test_apps.ProgramLimits` exits 0, and a planted program that is slow only with two cores fails the small leg and passes the other.

## 6. Guide of the levels, and the programs hear of them

A program needs no code for the levels. It may have work of its own that should cost less, and the guide shows how.

**Phase:** 4
**Needs:** none
**Surface:** no

**Threat model:** Not an attack: a program that takes a feature away at Light breaks the promise of the levels. The guide says it, and its example makes background work rarer and leaves every command in place.

**Build order:**

1. Write `docs/guide/machine-levels.md`. Done when: the site build compiles its program.
2. Tell each project that is switched on, once a released SDK has it. Done when: the adopt requests name the commit.

- [ ] Write `docs/guide/machine-levels.md`: what the SDK does by itself, how to read the level, what a program must never do with it. Done when: `python3 tools/site/build.py --check` builds its example. Cheaper substitute: a line in another guide.
- [ ] Send the adopt requests with `helio ask`, and the answers to `cadence/oliver-grant` and `impossible/watcher`. Done when: the run file names each message. Cheaper substitute: waiting for a pin to move.
- [ ] Commit: `docs: machine levels`

**Test checkpoint:** `python3 tools/site/build.py --check` exits 0.

## Verification

- `python3 -m unittest tests.test_ui tests.test_private_desktop tests.test_program_limits` passes with the level at each of its three values.
- `gallery.exe` holds the limits of the small machine.
- `python3 scripts/todo-graph.py validate` and `python3 scripts/todo-graph.py plan --check` pass.
