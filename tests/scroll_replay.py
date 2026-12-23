"""What each run of reference/scroll_trace.json did to a real ScrollView, played to ui/controls/scroll_view.c."""
import subprocess

ONE = 65536
SHIFT, CTRL = 1, 2  # IM_INPUT_MOD_SHIFT and IM_INPUT_MOD_CTRL
KEYS = {"Down": 0x28, "Up": 0x26, "Left": 0x25, "Right": 0x27, "PageDown": 0x22, "PageUp": 0x21, "Home": 0x24, "End": 0x23}
CHAINS = {"Auto": 0, "Always": 1, "Never": 2}
LATEST = 90  # ms that Windows' compositor may take from an input to the first frame of its answer

# name: deltas of each notch, whether the wheel lies on its side, the keys held
WHEEL = {"wheel_down": ([-120], 0, 0), "wheel_up": ([120], 0, 0), "wheel_half": ([-60], 0, 0), "wheel_small": ([-15], 0, 0),
         "wheel_three": ([-120] * 3, 0, 0), "wheel_eight": ([-120] * 8, 0, 0), "wheel_turns": ([-120, 120], 0, 0), "wheel_edge": ([120], 0, 0),
         "wheel_sideways": ([120], 1, 0), "wheel_shift": ([-120], 0, SHIFT), "wheel_zoom_in": ([120], 0, CTRL),
         "wheel_zoom_out": ([-120], 0, CTRL), "wheel_zoom_three": ([120] * 3, 0, CTRL),
         "snap_wheel": ([-120], 0, 0), "snap_wheel_two": ([-120] * 2, 0, 0)}
# name: the first place of the finger or pen and what each step adds
TOUCH = {"touch_slow": (300, 255, 0, -2), "touch_fast": (300, 255, 0, -8), "touch_faster": (300, 255, 0, -14), "touch_rail_10": (300, 255, -1, -6),
         "touch_rail_20": (300, 255, -2, -6), "touch_rail_30": (300, 255, -3, -5), "touch_free_45": (300, 255, -4, -4), "touch_side": (300, 255, -6, -1),
         "touch_over_the_top": (300, 40, 0, 8), "touch_to_the_end": (300, 255, 0, -14), "pen_drag": (300, 255, 0, -8),
         "snap_touch": (300, 255, 0, -8), "snap_touch_slow": (300, 255, 0, -2)}
NEST_TOUCH = {"drag_at_end": -8, "drag_near_end": -8, "fling_to_end": -14, "disabled_drag": -8}

SNAP = False


class Player:
    """The driver of tests/fixtures/scroll_replay.c."""

    def __init__(self, exe):
        self.pipe = subprocess.Popen([str(exe)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)

    def say(self, word, *numbers):
        self.pipe.stdin.write(" ".join(map(str, (word, *(int(n) for n in numbers)))) + "\n")
        self.pipe.stdin.flush()
        taken, x, y, zoom, outer = map(int, self.pipe.stdout.readline().split())
        self.taken = bool(taken)
        return x / ONE, y / ONE, zoom / ONE, outer / ONE

    def close(self):
        self.pipe.stdin.close()
        self.pipe.stdout.close()
        self.pipe.wait(10)


def steps(run):
    """[(time, command, numbers)] of a run: its inputs, at the times at which the recorder sent them."""
    name, inputs = run["name"], run["inputs"]
    nested = name.startswith("nest_")
    act = name.split("_", 2)[2] if nested and name.split("_")[1] in CHAINS else name.removeprefix("nest_")
    if nested and "wheel" in act:
        return [(at, "wheel", (0, -120, 0, 150 * ONE, 100 * ONE)) for at in inputs]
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
        return [(at, "key", (key, CTRL if "ctrl" in words else 0)) for at in inputs]
    if name.startswith("scroll_"):
        return [(inputs[0], "to", (500 * ONE, (1000 + int(name.split("_")[1])) * ONE))]
    if name.startswith("snap_scroll"):
        return [(inputs[0], "to", (500 * ONE, 1130 * ONE))]
    if name == "zoom_2":
        return [(inputs[0], "zoom", (2 * ONE, 100 * ONE, 50 * ONE))]
    return [(inputs[0], "throw", (0, -1000 * ONE))]  # velocity_1000 and velocity_edge


def replay(exe, trace, run, late):
    """Where our view stands at each frame of a run, when Windows shows an answer `late` ms after its cause."""
    name, player, start = run["name"], Player(exe), 1000
    try:
        x, y = run["frames"][0][1:3]
        if name.startswith("nest_"):
            player.say("size", 0, 300 * ONE, 200 * ONE, 300 * ONE, 1000 * ONE)
            player.say("outer", 0, 400 * ONE, 300 * ONE, 380 * ONE, 2000 * ONE, 350 * ONE)
            player.say("set", 0, 0, 1, "disabled" not in name, CHAINS.get(name.split("_")[1], 0), 0, 0)
            player.say("place", 0, 0, y * ONE, run["frames"][0][4] * ONE)
        else:
            player.say("size", 0, *(trace[k] * ONE for k in ("width", "height", "content_width", "content_height")))
            player.say("set", 0, 1, 1, "sideways_" not in name or not name.startswith("key"), 0, "rtl" in name,
                       100 * ONE if name.startswith("snap_") and not name.endswith("Ignore") else 0)
            player.say("place", 0, x * ONE, y * ONE, 0)
        todo, stood = steps(run), []
        for frame in run["frames"]:
            now = frame[0] - late
            while todo and todo[0][0] <= now:
                at, word, numbers = todo.pop(0)
                player.say(word, start + (now if SNAP and at else at), *numbers)
            stood.append(player.say("at", start + max(now, 0)))
        return stood
    finally:
        player.close()


def compare(exe, trace, run, within=2.0):
    """(worst difference in units, lateness, its frame) at the lateness that fits best. A zoom counts as the way of the far corner."""
    best = None
    for late in range(0, LATEST, 3):
        stood = replay(exe, trace, run, late)
        worst, where = 0.0, None
        for ours, frame in zip(stood, run["frames"], strict=True):
            away = max(abs(ours[0] - frame[1]), abs(ours[1] - frame[2]), 400 * abs(ours[2] - frame[3]), abs(ours[3] - frame[4]) if len(frame) > 4 else 0)
            if away > worst:
                worst, where = away, (frame, ours)
        if best is None or worst < best[0]:
            best = (worst, late, where)
    return best
