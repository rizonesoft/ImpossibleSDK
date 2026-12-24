"""What each run of reference/scroll_trace.json did to a real ScrollView, played to ui/controls/scroll_view.c."""
import itertools
import math
import statistics
import subprocess

ONE = 65536
SHIFT, CTRL = 1, 2  # IM_INPUT_MOD_SHIFT and IM_INPUT_MOD_CTRL
ANIMATE, PAST_POINTS = 1, 2  # IM_SCROLLER_ANIMATE and IM_SCROLLER_PAST_POINTS
KEYS = {"Down": 0x28, "Up": 0x26, "Left": 0x25, "Right": 0x27, "PageDown": 0x22, "PageUp": 0x21, "Home": 0x24, "End": 0x23}
CHAINS = {"Auto": 0, "Always": 1, "Never": 2}
LATEST = 120  # ms that the timers of the real bars may be later than ours
SLIP = 8  # ms: half a frame of the screen that was recorded

# name: deltas of each notch, whether the wheel lies on its side, the keys held
WHEEL = {"wheel_down": ([-120], 0, 0), "wheel_up": ([120], 0, 0), "wheel_half": ([-60], 0, 0), "wheel_small": ([-15], 0, 0),
         "wheel_three": ([-120] * 3, 0, 0), "wheel_eight": ([-120] * 8, 0, 0), "wheel_turns": ([-120, 120], 0, 0), "wheel_edge": ([120], 0, 0),
         **{f"edge_{end}_{way}": ([delta], 0, 0) for end, delta in (("first", 120), ("last", -120)) for way in (10, 20, 40)}, "edge_last_two": ([-120] * 2, 0, 0),
         "wheel_sideways": ([120], 1, 0), "wheel_shift": ([-120], 0, SHIFT), "wheel_zoom_in": ([120], 0, CTRL),
         "wheel_zoom_out": ([-120], 0, CTRL), "wheel_zoom_three": ([120] * 3, 0, CTRL),
         "snap_wheel_two": ([-120] * 2, 0, 0)}
# name: the first place of the finger or pen and what each step adds
TOUCH = {"touch_slow": (300, 255, 0, -2), "touch_fast": (300, 255, 0, -8), "touch_faster": (300, 255, 0, -14), "touch_rail_10": (300, 255, -1, -6),
         "touch_rail_20": (300, 255, -2, -6), "touch_rail_30": (300, 255, -3, -5), "touch_free_45": (300, 255, -4, -4), "touch_side": (300, 255, -6, -1),
         "touch_over_the_top": (300, 40, 0, 8), "touch_to_the_end": (300, 255, 0, -14), "pen_drag": (300, 255, 0, -8),
         "snap_touch": (300, 255, 0, -8), "snap_touch_slow": (300, 255, 0, -2)}
NEST_TOUCH = {"drag_at_end": -8, "drag_near_end": -8, "fling_to_end": -14, "disabled_drag": -8}


def over_and_back(count):
    """The places of touch_over_and_back: 14 steps of 8 down from 40, over the top, and the rest up again."""
    y, places = 40, [40]
    for n in range(count - 2):
        y += 8 if n < 14 else -8
        places.append(y)
    return places + [y]


def steps(run):
    """[(time, command, numbers)] of a run: its inputs, at the times at which the recorder sent them."""
    name, inputs = run["name"], run["inputs"]
    nested = name.startswith("nest_")
    act = name.split("_", 2)[2] if nested and name.split("_")[1] in CHAINS else name.removeprefix("nest_")
    if nested and ("wheel" in act or "edge" in act):
        return [(at, "wheel", (0, 120 if "first" in act else -120, 0, 150 * ONE, 100 * ONE)) for at in inputs]
    if name == "touch_over_and_back":
        return [(at, "touch", (0 if n == 0 else 2 if n == len(inputs) - 1 else 1, 300 * ONE, y * ONE)) for n, (at, y) in enumerate(zip(inputs, over_and_back(len(inputs)), strict=True))]
    if nested and "key" in act:
        return [(at, "key", (KEYS[act.split("_")[-1]], 0)) for at in inputs]
    if nested or name in TOUCH:
        x, y, dx, dy = (200, 180, 0, NEST_TOUCH[act]) if nested else TOUCH[name]
        last = len(inputs) - 1
        return [(at, "pen" if name.startswith("pen") else "touch",
                 (0 if n == 0 else 2 if n == last else 1, (x + dx * min(n, last - 1)) * ONE, (y + dy * min(n, last - 1)) * ONE)) for n, at in enumerate(inputs)]
    if name in WHEEL:
        deltas, side, held = WHEEL[name]
        return [(at, "wheel", (delta if side else 0, 0 if side else delta, held, 200 * ONE, 150 * ONE)) for at, delta in zip(inputs, deltas, strict=True)]
    if name.startswith(("key_", "snap_key_")):
        words = name.removeprefix("snap_").split("_")
        key = next(KEYS[w] for w in words if w in KEYS) if not name.startswith("snap") else KEYS["PageDown"]
        if "rtl" in words and key in (KEYS["Left"], KEYS["Right"]):  # WinUI's AddScrollVelocity goes the wrong way from the right; ours goes where the key points
            key = KEYS["Left"] + KEYS["Right"] - key
        return [(at, "key", (key, CTRL if "ctrl" in words else 0)) for at in inputs]
    if name.startswith("scroll_"):
        return [(inputs[0], "to", (500 * ONE, (1000 + int(name.split("_")[1])) * ONE, ANIMATE))]
    if name.startswith("snap_scroll"):
        return [(inputs[0], "to", (500 * ONE, 1130 * ONE, ANIMATE | (PAST_POINTS if name.endswith("Ignore") else 0)))]
    if name == "snap_wheel_after_rest":
        return [(inputs[0], "to", (500 * ONE, 1090 * ONE, ANIMATE)), (inputs[1], "wheel", (0, -120, 0, 150 * ONE, 100 * ONE))]
    if name == "zoom_2":
        return [(inputs[0], "zoom", (2 * ONE, 100 * ONE, 50 * ONE))]
    return [(inputs[0], "throw", (0, -1000 * ONE))]  # velocity_1000 and velocity_edge


def played(trace, run, late):
    """The commands for a view that is set up as the real one was, given its inputs and asked at each frame where it stands,
    when Windows shows an answer `late` ms after its cause."""
    name, start, (x, y) = run["name"], 1000, run["frames"][0][1:3]
    yield "init", ()
    if name.startswith("nest_"):
        yield "size", (0, 300 * ONE, 200 * ONE, 300 * ONE, 1000 * ONE)
        yield "outer", (0, 400 * ONE, 300 * ONE, 380 * ONE, 2000 * ONE, 350 * ONE)
        yield "set", (0, 0, 1, "disabled" not in name, CHAINS.get(name.split("_")[1], 0), 0, 0)
        yield "place", (0, 0, y * ONE, run["frames"][0][4] * ONE)
    else:
        yield "size", (0, *(trace[k] * ONE for k in ("width", "height", "content_width", "content_height")))
        yield "set", (0, 1, "upright" not in name, "sideways_" not in name or not name.startswith("key"), 0, "rtl" in name,
                      100 * ONE if name.startswith("snap_") else 0)
        yield "place", (0, x * ONE, y * ONE, 0)
    todo = steps(run)
    for frame in run["frames"]:
        now = frame[0] - late
        while todo and todo[0][0] <= now:
            at, word, numbers = todo.pop(0)
            yield word, (start + at, *numbers)
        yield "at", (start + max(now, 0),)


def replay(exe, trace, run, lates):
    """{lateness: [(x, y, zoom, offset of the outer view) at each frame]}, all from one run of tests/fixtures/scroll_replay.c."""
    said = "".join(" ".join(map(str, (word, *(int(n) for n in numbers)))) + "\n" for late in lates for word, numbers in played(trace, run, late))
    done = subprocess.run([str(exe)], input=said, capture_output=True, text=True, timeout=60, check=True)
    stood = [tuple(int(n) / ONE for n in line.split()[2:]) for line in done.stdout.splitlines() if line.startswith("at ")]
    count = len(run["frames"])
    if len(stood) != count * len(lates):
        raise ValueError(f"{run['name']}: {len(stood)} answers for {count} frames at {len(lates)} times")
    return {late: stood[n * count:(n + 1) * count] for n, late in enumerate(lates)}


AMOUNT = {"LargeDecrement": 0, "SmallDecrement": 1, "NoAmount": 2, "LargeIncrement": 3, "SmallIncrement": 4}
# What the recorder asked of the real view's provider: 1 is SetScrollPercent, 2 is Scroll, and between them what was set before it.
ASKED = {
    "read": (0, 0, 0), "percent 50 25": (1, 50, 25), "percent none 75": (1, -1, 75), "percent 101 10": (1, 101, 10), "percent -2 10": (1, -2, 10),
    "scroll small down": (2, AMOUNT["NoAmount"], AMOUNT["SmallIncrement"]), "scroll large both": (2, AMOUNT["LargeIncrement"], AMOUNT["LargeDecrement"]),
    "disabled percent 10 10": (1, 10, 10), "across off percent 10 10": (1, 10, 10),
}


def provider(exe, trace):
    """For each question, what the real view answered 700 ms after it and what ours does: (refused, across, down, percents, sizes, offsets)."""
    said = ["init", "size 0 " + " ".join(str(int(trace[k] * ONE)) for k in ("width", "height", "content_width", "content_height")), f"place 0 {500 * ONE} {1000 * ONE} 0"]
    for n, one in enumerate(trace["provider"], 1):
        how, across, down = ASKED[one["what"]]
        off = one["what"].startswith("disabled")
        said += [f"enable {n * 1000} {int(not off)}", f"set 0 0 {int(not one['what'].startswith('across off'))} 1 0 0 0"]
        said += [f"ask {n * 1000} {how} {" ".join(str(x if how == 2 else -2**31 if x == -1 else x * ONE) for x in (across, down))}", f"at {n * 1000 + 700}", f"ask {n * 1000 + 700} 0 0 0"]
    done = subprocess.run([str(exe)], input="\n".join(said) + "\n", capture_output=True, text=True, timeout=60, check=True)
    answers = [[int(x) for x in line.split()[1:]] for line in done.stdout.splitlines() if line.startswith("ask")]
    for one, asked, after in zip(trace["provider"], answers[::2], answers[1::2], strict=True):
        real = bool(one["error"]), one["across"], one["down"], *one["percent"], *one["size"], *one["offset"]
        yield one["what"], real, (asked[0] != 0, bool(after[2]), bool(after[3]), *(x / ONE for x in after[4:]))


def bars(exe, trace):
    """([(time, change)] of the real view, the same of ours) from the pointer's first move on: which bars show, and the square between them.
    Then each fade of the real square as [(time, opacity)], and the opacity of ours by its time."""
    real, does, what, place, finger = [], [], "", (0, 0), 0
    for one in trace["states"]:
        at = one["at"]
        if "now" in one:
            now = dict(part.split("=") for part in one["now"].split(","))
            stands = {"NoIndicator": 0, "TouchIndicator": 1, "MouseIndicator": 2}[now["ScrollingIndicatorStates"]], 0 if now["square"] == "gone" else float(now["square"])
            real.append((at, stands))
        elif "what" in one:
            what = one["what"]
            place = (460 if "out of" in what else 394 if "bar" in what else 100, 120)
            if what in ("off", "on"):
                does.append((at, "enable", (what == "on",)))
        elif one["generated"] or "PART" in one["told"]:
            continue  # what WinUI makes of its own bars; ours finds out by the place
        elif one["touch"]:
            if not finger:
                does += [(at + 16 * n, "touch", (0 if n == 0 else 2 if n == 16 else 1, 300 * ONE, (250 - 6 * min(n, 15)) * ONE)) for n in range(17)]
            finger += 1
        else:
            place = (place[0], place[1] + 1)
            does.append((at, "mouse", (place[0] * ONE, place[1] * ONE)))
    said = ["init", "size 0 " + " ".join(str(int(trace[k] * ONE)) for k in ("width", "height", "content_width", "content_height")), f"place 0 {500 * ONE} {1000 * ONE} 0"]
    first, times = does[0][0], []
    for at in range(int(first), int(trace["states"][-1]["at"]) + 500, 4):
        while does and does[0][0] <= at:
            when, word, numbers = does.pop(0)
            said.append(" ".join(map(str, (word, int(when), *(int(n) for n in numbers)))))
        said.append(f"bars {at}")
        times.append(at)
    done = subprocess.run([str(exe)], input="\n".join(said) + "\n", capture_output=True, text=True, timeout=60, check=True)
    ours = [(at, (int(line.split()[1]), int(line.split()[2]) / ONE)) for at, line in zip(times, (line for line in done.stdout.splitlines() if line.startswith("bars")), strict=True)]

    def changes(seen):
        """When other bars show, and when the square begins and ends to come or go."""
        found, last = [], None
        for at, (indicator, square) in seen:
            now = (indicator, "none" if square < .02 else "whole" if square > .98 else "between")
            if last and now[0] != last[0]:
                found.append((at, ("none", "touch", "mouse")[now[0]]))
            if last and now[1] != last[1]:
                found.append((at, "square " + now[1]))
            last = now
        return found
    before = [one for one in real if one[0] < first][-1:]
    fades = [[]]
    for at, (_, square) in real:
        if 0 < square < 1:
            fades[-1].append((at, square))
        elif fades[-1]:
            fades.append([])
    return changes(before + [one for one in real if one[0] >= first]), changes(ours), [fade for fade in fades if fade], {at: square for at, (_, square) in ours}


def fades_apart(fade, ours):
    """How far our square is from a recorded fade where it is furthest. WinUI shows the first step of an animation a frame after it began
    it, and the recorder reads an opacity up to half a frame from the moment it stood at. No other time is tried."""
    def at(time):
        before = min(ours) + (int(time) - min(ours)) // 4 * 4
        return ours[before] + (ours[before + 4] - ours[before]) * (time - before) / 4
    return max(min(abs(at(time - 2 * SLIP - slip) - square) for slip in range(-SLIP, SLIP + 1)) for time, square in fade)


def apart(ours, frame):
    """The larger difference of the two directions; a zoom counts as the way of the far corner of the viewport."""
    return max(abs(ours[0] - frame[1]), abs(ours[1] - frame[2]), 400 * abs(ours[2] - frame[3]), abs(ours[3] - frame[4]) if len(frame) > 4 else 0)


def allowed(run):
    """2 units, or where the way is long a fiftieth of it, and a twentieth after a finger: its velocity comes from the clock of the
    recorder, which is some milliseconds beside that of Windows. That is about what two recordings of the same run differ by.
    From an edge outward the step that leaves it counts whole and the others a quarter; Windows takes one or two steps of the
    finger in a frame, so that first one is 8 or 16 long, and all that follows stands 6 further out."""
    first, last = run["frames"][0], run["frames"][-1]
    way = max(apart(last[1:], frame) for frame in run["frames"]) if len(last) > 4 else apart((*last[1:], 0), first)
    most = max(2, way * (.05 if any(word in ("touch", "pen") for _, word, _ in steps(run)) else .02))
    return most + (6 if run["name"] == "nest_Never_drag_at_end" else 0)


def way(one, other):
    """How far two frames of a recording are apart."""
    return apart((*other[1:], 0)[:4], one)


def held_up(run):
    """Whether a frame came late and the next one right behind it, by the rule with which reference/ScrollTrace.cs records a run again."""
    at = [frame[0] for frame in run["frames"]]
    return any(b - a > 24 and c - b < 8 for a, b, c in zip(at[1:], at[2:], at[3:]))


def period(trace):
    """How long a frame of the recorded screen took, in ms."""
    return statistics.median(b[0] - a[0] for run in trace["runs"] for a, b in zip(run["frames"][1:], run["frames"][2:]))


def pace(run):
    """How many ms the finger of a run takes for a unit."""
    (first, _, start), *_, (last, _, end), _ = steps(run)
    return (last - first) / max(abs(end[1] - start[1]) / ONE, abs(end[2] - start[2]) / ONE)


def behind_finger(run):
    """How much later than the finger a recorded view stood where the finger was: the time that suits the most of its frames. None where
    a view did not follow its finger one to one."""
    if run["name"] == "touch_over_and_back":
        return None
    inputs, first = steps(run), run["frames"][0]
    went = [max(abs(numbers[1] - inputs[0][2][1]), abs(numbers[2] - inputs[0][2][2])) / ONE for _, _, numbers in inputs]
    spans = []
    for frame in run["frames"][1:]:
        if frame[0] <= inputs[-1][0]:
            n = min(range(len(inputs) - 1), key=lambda i: abs(went[i] - way(frame, first)))
            spans.append((frame[0] - inputs[n + 1][0], frame[0] - inputs[n][0]))
    ends = sorted({end for span in spans for end in span})
    counted = [(sum(low <= time <= high for low, high in spans), time) for time in ((a + b) / 2 for a, b in zip(ends, ends[1:]))]
    most = max((count for count, _ in counted), default=0)
    return statistics.mean(time for count, time in counted if count == most) if spans and most >= .8 * len(spans) else None


def waits(trace):
    """{run: [(from when, how many ms the real view was behind its inputs)]}, from the recording alone: nothing of ours is asked.
    A key, a wheel and a call: the first frame that moved shows one frame of the way, so the movement began a frame before it. When that
    was is told by the first 15 frames together, for the recorder reads each a little early or late.
    A finger: a view follows it from where it is told from a tap, some units after it set down. So it is behind by the time of those units,
    which a slow finger takes longer for, and by what Windows takes. Both numbers are the same for all runs of a kind of view."""
    frame, found, fingers = period(trace), {}, {}
    for run in trace["runs"]:
        if len(run["frames"]) < 3:
            found[run["name"]] = [(-math.inf, 0)]
        elif any(word in ("touch", "pen") for _, word, _ in steps(run)):
            fingers[run["name"]] = pace(run), behind_finger(run)
        else:
            since = [(-math.inf, run["inputs"][0])]
            if run["name"] == "snap_wheel_after_rest":  # a call, and long after it a wheel
                since.append((run["inputs"][1], run["inputs"][1]))
            found[run["name"]] = []
            for (first, cause), last in zip(since, [at for at, _ in since[1:]] + [math.inf]):
                times = [one[0] for one in run["frames"][1:] if first <= one[0] < last][:15]
                due = statistics.median(at - round((at - times[0]) / frame) * frame for at in times)
                found[run["name"]].append((first, due - max(1, round((times[1] - times[0]) / frame)) * frame - cause))
    known = {name: one for name, one in fingers.items() if one[1] is not None and not name.endswith("at_end")}
    alone, nested = ([one for name, one in known.items() if name.startswith("nest_") == inside] for inside in (False, True))
    units = statistics.median((b[1] - a[1]) / (b[0] - a[0]) for a, b in itertools.combinations(alone, 2) if abs(b[0] - a[0]) > .3)
    takes = [statistics.median(late - units * slow for slow, late in kind) for kind in (alone, nested)]
    for name in fingers:
        found[name] = [(-math.inf, takes[name.startswith("nest_")])]
    return found


def compare(exe, trace, run, waited):
    """(worst difference in units, how late the real view was, its frame), with the one lateness that waits() took from the recording.
    The recorder reads a position up to half a frame from the moment it stood at, so for each frame the nearest place counts that ours
    passed within SLIP ms of it."""
    frames = run["frames"]
    if len(frames) == 1:  # it moved nothing, and ours has to stand still as long as the recorder looked
        frames = [[float(at), *frames[0][1:]] for at in range(0, 401, 100)]
        run = {**run, "frames": frames}
        return max((apart(place, frame), 0, (frame, place)) for frame, place in zip(frames, replay(exe, trace, run, [0])[0]))
    found = []
    for (first, late), last in zip(waited, [at for at, _ in waited[1:]] + [math.inf]):
        stood = list(replay(exe, trace, run, [late + slip for slip in range(-SLIP, SLIP + 1, SLIP // 2)]).values())
        for n, frame in enumerate(frames):
            if first <= frame[0] < last:
                passed = [one[n] for one in stood]
                passed = [tuple(a + (b - a) * k / 8 for a, b in zip(one, other)) for one, other in zip(passed, passed[1:]) for k in range(9)]
                away, ours = min((apart(place, frame), place) for place in passed)
                found.append((away, late, (frame, ours)))
    return max(found, key=lambda one: one[0])


def begins(exe, trace, run, first=-math.inf):
    """When ours moves for the first time after `first`, in ms from the first input, to 2 ms. None when it never does."""
    stood = run["frames"][0][1:]
    look = {**run, "frames": [[float(at), *stood] for at in range(-2, int(run["frames"][-1][0]) + 2, 2)]}
    places = [(frame[0], place) for frame, place in zip(look["frames"], replay(exe, trace, look, [0])[0]) if frame[0] >= first - 2]
    return next((at for at, place in places if max(abs(a - b) for a, b in zip(place, places[0][1])) > .001), None)
