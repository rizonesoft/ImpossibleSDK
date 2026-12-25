"""What each run of reference/calendar_trace.json did to a real CalendarView, played to ui/controls/calendar_view.c."""
import datetime
import json
import struct
import subprocess
import threading
from pathlib import Path

import private_desktop

ONE = 65536
STEP = 4  # ms between two samples of a motion
SHIFT, CTRL = 1, 2  # IM_INPUT_MOD_SHIFT and IM_INPUT_MOD_CTRL
KEYS = {"Tab": 0x09, "Enter": 0x0D, "Escape": 0x1B, "Space": 0x20, "PageUp": 0x21, "PageDown": 0x22, "End": 0x23, "Home": 0x24, "Left": 0x25, "Up": 0x26, "Right": 0x27, "Down": 0x28}
MOVE, DOWN, UP, WHEEL = 0, 1, 2, 4  # im_input_event_kind
MOUSE, TOUCH, PEN = 0, 1, 2  # im_pointer_device
FINGER = 27  # units: a throw is as long as the last few places of the finger make it, which Windows weighs in its own way
PARTS = {"header": 0, "previous": 1, "next": 2}
CALENDARS = {"GregorianCalendar": 0, "JapaneseCalendar": 2, "ThaiCalendar": 5, "HebrewCalendar": 6}  # im_calendar
FOCUS = {"HeaderButton": 0, "PreviousButton": 1, "NextButton": 2}
ZOOMS = {"Month": 0, "Year": 1, "Decade": 2}
SELECTIONS = {"None": 0, "Single": 1, "Multiple": 2, "Range": 3}
RIGHT_TO_LEFT = {"ar-SA": "\u064a\u0646\u0627\u064a\u0631", "he-IL": "\u05ea\u05e9\u05e8\u05d9"}  # a first month
EPOCH = datetime.date(1970, 1, 1)
RECORDED = 20812  # the day of the recording, from which WinUI counts the ten years whose names it measures
MONTHS = [datetime.date(2000, m, 1).strftime("%B") for m in range(1, 13)]


def day(year, month, date):
    return (datetime.date(year, month, date) - EPOCH).days


def date(number):
    return EPOCH + datetime.timedelta(number)


def label(number, zoom):
    """What an item of the Gregorian calendar in English is called in the recording."""
    return str(number) if zoom == 0 else MONTHS[date(number).month - 1] if zoom == 1 else str(date(number).year)


def item(name, zoom, page, most):
    """The first day of an item that is on the page, by its name in the recording."""
    if zoom == 0:
        return int(name)
    if zoom == 2:
        return day(int(name), 1, 1)
    year, month = date(page[0]).year, MONTHS.index(name) + 1
    return day(year, month, 1) if day(year, month, 1) <= most else day(year - 1, month, 1)


def with_lines_of_segoe(font, folder):
    """A copy of a Selawik font whose lines are as high as those of Segoe UI, in which real WinUI was recorded: 1.33 of the size and not 1.20.
    Selawik has these numbers too, as its Windows metrics."""
    data = bytearray(Path(font).read_bytes())
    tables = {bytes(data[at:at + 4]): struct.unpack_from(">I", data, at + 8)[0] for at in range(12, 12 + 16 * struct.unpack_from(">H", data, 4)[0], 16)}
    rise, fall = struct.unpack_from(">HH", data, tables[b"OS/2"] + 74)
    struct.pack_into(">hhh", data, tables[b"hhea"] + 4, rise, -fall, 0)
    copy = Path(folder) / Path(font).name
    copy.write_bytes(data)
    return copy


class Program:
    """tests/fixtures/calendar_view.c, which does one script after the other: a start takes longer than most scripts."""

    def __init__(self, exe, fonts):
        self.command, self.process = [str(exe), *map(str, fonts)], None

    def run(self, lines):
        if not self.process:
            self.process = private_desktop.popen(self.command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        process, text = self.process, "\n".join([*lines, "new", ""]).encode()

        def write():
            try:
                process.stdin.write(text)
                process.stdin.flush()
            except OSError:  # it has ended, which its answers tell
                pass
        writer, guard = threading.Thread(target=write, daemon=True), threading.Timer(300, process.kill)
        writer.start()
        guard.start()
        said = []
        for line in process.stdout:
            if line.strip() == b'{"new":1}':
                break
            said.append(line.decode())
        else:
            guard.cancel()
            code = process.wait()
            self.close()
            raise AssertionError(f"exit {code}: {''.join(said)[-900:]}")
        guard.cancel()
        writer.join()
        return [json.loads(line) for line in said]

    def close(self):
        process, self.process = self.process, None
        if process:
            for end in (process.stdin, process.stdout):
                try:
                    end.close()
                except OSError:
                    pass
            process.wait(timeout=60)


class View:
    """Commands for the program, with a clock of their own, and then what it answered."""

    def __init__(self, program):
        self.program, self.lines, self.now, self.peers = program, [], 100000, False

    def say(self, *words):
        self.lines.append(" ".join(str(int(w)) if isinstance(w, (int, float)) else w for w in words))
        return self

    def run(self):
        return self.program.run(self.lines)


def begin(view, run, calendar=0):
    """The view as the recorder made it, with the day that it showed first."""
    if calendar or run["language"] in RIGHT_TO_LEFT:
        view.say("language", calendar)
    if run["language"] in RIGHT_TO_LEFT:
        view.say("name", 0, RIGHT_TO_LEFT[run["language"]])
    view.say("make", calendar, RECORDED, 600).say("marks", 1, 0).say("today", RECORDED, 0)
    weekday = run["first_day"]
    view.say("select", 0, SELECTIONS[run.get("began", run["selection"])]).say("weeks", 0, run["weeks"]).say("first", 0, weekday)
    view.say("limits", 0, *run.get("limits", (run["least"], run["most"])))
    view.say("rtl", run["mirrored"]).say("fit", 1000, run["width"] * ONE, run["height"] * ONE).say("show", 2000, run["shown"]).say("at", 4000)


def commands(view, step, start, zoom, page, most):
    """One step of a run, at the times at which the recorder sent its inputs."""
    act, times = step["act"], step["inputs"]
    words = act.split(" ")
    if words[0] in PARTS:
        for at in times:
            view.say("tap", start + at, PARTS[words[0]])
    elif words[0] == "choose":
        view.say("tapday", start + times[0], item(words[1], zoom, page, most))
    elif words[0] == "wheel" and words[1] != "turned":
        for at in times:
            view.say("inview", start + at, WHEEL, MOUSE, 0, 0, int(words[1]))
    elif words[0] == "wheel":
        for at, delta in zip(times, (120, -120), strict=True):
            view.say("inview", start + at, WHEEL, MOUSE, 0, 0, delta)
    elif words[0] == "drag":
        way, count = float(words[1]), int(words[2][1:])
        for n, at in enumerate(times):
            view.say("inview", start + at, DOWN if n == 0 else UP if n == count + 1 else MOVE, TOUCH, 0, (way * min(n, count) - way * count / 2) * ONE, 0)
    elif words[0] in ("shown", "entered", "set"):
        raise ValueError(act)
    else:
        *held, key = act.split("-")
        view.say("key", start + times[0], KEYS[key], sum({"Ctrl": CTRL, "Shift": SHIFT}[h] for h in held), 0)


def settle(steps, n):
    """How long the recorder waited in a step: until the last frame that was another, and the 350 ms in which there was none."""
    return max([*steps[n]["inputs"], *(frame[0] for frames in steps[n]["frames"].values() for frame in frames), 0]) + 400


def replay(program, run, frames=False):
    """What ours says after each step: its state, and what its listener was told in the step. With `frames` also where it is at every
    millisecond of the step."""
    view, start = View(program), 10000
    begin(view, run, CALENDARS[run["calendar"]])
    marks = [len(view.lines)]
    zoom, page = 0, (run["shown"], run["shown"])
    for n, step in enumerate(run["steps"]):
        act = step["act"]
        if act.startswith("entered"):
            zoom = ZOOMS[step["state"]["mode"]]
            view.say("zoom", start, zoom)
        elif act == "set focus":
            view.say("focus", start, 1, run["name"] != "tab", 1)
        elif act.startswith("set shown"):
            view.say("show", start, day(*map(int, act.split(" ")[2].split("-"))))
        elif act != "shown":
            if ZOOMS[step["state"]["mode"]] != zoom and act.startswith("drag"):  # the recorder went there between two steps
                zoom = ZOOMS[step["state"]["mode"]]
                view.say("zoom", start, zoom).say("at", start + 2000)
                start += 2000
            if act.startswith(("drag", "wheel")) and run["steps"][n - 1]["state"]["mode"] == step["state"]["mode"]:
                view.say("place", start, run["steps"][n - 1]["state"]["offset"] * ONE)
            commands(view, step, start, zoom, page, run["most"])
        zoom = ZOOMS[step["state"]["mode"]]
        page = shown_page(step["state"]["header"], zoom, page)
        if frames:
            view.lines.extend(sampled(view.lines, marks[-1], start, int(settle(run["steps"], n))))
        start += int(settle(run["steps"], n))
        view.say("at", start).say("state")
        marks.append(len(view.lines))
    return view.run()


def sampled(lines, first, start, length):
    """The commands from line `first` on, taken out and given back with a sample every four milliseconds."""
    todo = lines[first:]
    del lines[first:]
    out = []
    for at in range(start - 40, start + length, STEP):
        while todo and int(todo[0].split()[1]) <= at:
            out.append(todo.pop(0))
        out.append(f"sample {at}")
    return out + todo


def shown_page(header, zoom, before):
    """The first day of the page that an English header names, for `item`."""
    words = "".join(c for c in header if c not in "\u200e\u200f").split(" ")
    try:
        return (day(int(words[-1] if zoom < 2 else words[0]), MONTHS.index(words[0]) + 1 if zoom == 0 else 1, 1),) * 2
    except ValueError:  # in another language, where no item is chosen by its name
        return before


def steps_said(said):
    """[(state, [what was told], [samples])] of each step."""
    found, told, samples = [], [], []
    for one in said:
        if "mode" in one:
            found.append((one, told, samples))
            told, samples = [], []
        elif "told" in one:
            told.append(one)
        elif "header opacity" in one:
            samples.append(one)
    return found


def days(runs):
    return [one for first, last in runs for one in range(first, last + 1)]


def apart(run, step, ours, told):
    """What ours shows or told after a step that the real one did not, as [(what, WinUI's, ours)]."""
    real, zoom, found = step["state"], ours["mode"], []
    english, moved = run["language"] == "en-US", step["act"].startswith("drag")

    def same(what, a, b, slack=0):
        if (abs(a - b) > slack) if slack else (a != b):
            found.append((what, a, b))

    def cut(at):
        """As much of a place as is not cut off at the right, where WinUI goes on and ours is clipped."""
        wide = min(at[0] + at[2], real["size"][0]) - at[0]
        return [at[0], at[1], wide, at[3]] if wide > 0 else [0, 0, 0, 0]

    def place(at):
        """What the recorder read is mirrored with the view."""
        left, top, wide, high = cut(at)
        return [real["size"][0] - left - wide if run["mirrored"] and wide else left, top, wide, high]

    same("zoom", ZOOMS[real["mode"]], zoom)
    if english and not moved:
        same("header", real["header"].replace("\u200e", ""), ours["header"])
    for part in ("up", "previous", "next"):
        same(part, real[part], bool(ours[part]))
    offset = min(max(ours["offset"], 0), max(ours["extent"] - ours["viewport"], 0))  # beyond an end WinUI tells the end
    same("offset", real["offset"], offset, FINGER if moved else .85)
    same("viewport", real["viewport"], ours["viewport"], .5)
    same("extent", real["extent"], max(ours["extent"], ours["viewport"]), .5)
    focus = "" if ours["focus"] < 0 else label(ours["day"], zoom) if ours["focus"] == 3 else next(name for name, part in FOCUS.items() if part == ours["focus"])
    same("focus", real["focus"], focus)
    same("chosen", sorted(set(real["chosen"])), days(ours["chosen"]))
    same("told", [(one["added"], one["removed"]) for one in step["told"]], [(days(one["added"]), days(one["removed"])) for one in told if one["told"] == "selected"])
    if moved:
        return found
    top, bottom = ours["view"][1] + 1, ours["view"][1] + ours["view"][3] - 1
    seen = [(first, at) for first, at in ours["items"] if at[1] + at[3] > top and at[1] < bottom]
    if (zoom == 0 or english) and run["language"] not in RIGHT_TO_LEFT:
        same("first", real["first"], label(seen[0][0], zoom))
        same("last", real["last"], label(seen[-1][0], zoom))
    if real["items"]:
        places = sorted((place(one["at"]) for one in real["items"]), key=lambda at: (round(at[1]), at[0]))
        ours_at = sorted((cut(at) for _, at in seen), key=lambda at: (round(at[1]), at[0]))
        same("places", len(places), len(ours_at))
        for a, b in zip(places, ours_at):
            if max(abs(x - y) for x, y in zip(a, b)) > .51:
                same("place", a, b)
        for name, at in zip(("HeaderButton", "PreviousButton", "NextButton"), ours["parts"]):
            if max(abs(x - y) for x, y in zip(place(real["parts"][name]), at)) > .51:
                same(name, place(real["parts"][name]), at)
    return found


def motion_apart(step, samples):
    """How far a motion is from the recorded one where it is furthest, as {what: (that, its whole way)}. The screen of the recording shows
    a change some milliseconds after its cause, one number for the whole step, so each kind is compared at the lateness that
    fits it best, and a frame may have been read up to half a frame before or after it was seen."""
    found = {}
    for what, frames in step["frames"].items():
        if what not in samples[0] or what == "header":
            continue
        hidden = [at for at, seen in step["frames"].get(what.split(" ")[0] + " seen", []) if not seen and at > 100]
        # A layer that has gone out is put back as it was once it is hidden.
        kept = [(at, value) for at, value in frames[1:] if not hidden or at < hidden[0]]
        values = [value for _, value in frames]
        if kept:
            def ours(at):
                return samples[min(max(int((at + 40) / STEP), 0), len(samples) - 1)][what]
            found[what] = min(max(min(abs(ours(at - late - slip) - value) for slip in (-2 * STEP, -STEP, 0, STEP, 2 * STEP)) for at, value in kept)
                              for late in range(-24, 76, STEP)), max(values) - min(values)
    return found
