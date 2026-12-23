"""The second part of the set: symbols of the set struck through or with a mark, the eighteenth batch. The ground is a symbol of its own name."""
import glyphs2
from core import Part, circle, poly, rrect
from glyphs2 import S, bx, il, iv, raw, rule, sq
from more import GROUNDS, glyph, ground, marks, people_left
from more_frames import window
from more_grounds import tape
from more_struck import off



# ---------------------------------------------------------------- struck through
def note(n, y0, y1, marks_at, coin):
    """A bank note by its upper and lower edge. marks_at: the two marks of its value (left, top, right, bottom); coin: the picture in its middle."""
    return [bx((1.5, y0, n - 1.5, y1), "note"), *[sq(b, f"p{i}") for i, b in enumerate(marks_at)], *([sq(coin, "coin")] if coin else [])]


def clipboard_open(n):
    """The clipboard with no line behind its clip, which the line through it would leave a crumb of."""
    a, b, c = S(n, (5.5, 10.5, 4.5), (6.5, 13.5, 5.5))
    x, e = n - 2.5, n - 1.5
    ring = [(b, 3.5), (x, 3.5), (x, e), (2.5, e), (2.5, 3.5), (a, 3.5)]
    return [Part(poly(ring, r={1: 0.5, 2: 0.5, 3: 0.5, 4: 0.5}), name="board", only="outline", join=("clip", "body")),
            Part(rrect(2, 3, n - 2, n - 1, 1), name="body", role="solid", only="filled", join=("clip", "board")),
            bx((a, 1.5, b, c), "clip", 0.5, join=("board", "body"))]


def struck(draw):
    return lambda n: glyphs2.struck(draw(n), n)


STRUCK = {"Clipboard": ("the clipboard", clipboard_open),
          "Money": ("payment", lambda n: note(n, *S(n, (3.5, 12.5), (4.5, 15.5)), 
                                                  S(n, ((4, 9, 5, 11), (11, 5, 12, 7)), ((5, 11, 6, 13), (14, 7, 15, 9))), None)),
          "WindowHeaderHorizontal": ("the header of the window", lambda n: window(n, rule(S(n, 8.5, 9.5), n - 1.5, S(n, 4.5, 5.5), "header", "frame")))}
for _head, (_what, _draw) in STRUCK.items():
    glyph(_head + "Off", f"{_what}: off", styles=("regular", "filled", "accent"), offcentre=True)(struck(_draw))
glyph("DeleteOff", "deleting: off", styles=("regular", "filled", "accent"), offcentre=True)(off("Delete"))


# ---------------------------------------------------------------- with a mark, each on a ground that leaves it room
def ringed(n, *parts):
    return [Part(circle(n / 2, n / 2, (n - 3) / 2), name="ring", fill=True, closed=True), *parts]


def clock_high(y16, y20):
    """The clock for a high mark: at nine, both hands above it."""
    return lambda n: ringed(n, Part(poly(S(n, [(7.5, 3.5), (7.5, y16), (4.5, y16)], [(9.5, 4.5), (9.5, y20), (5.5, y20)])), name="hands", inner=True))


def shift_high(n):
    return [ground("Shifts", n)[0], clock_high(5.5, 7.5)(n)[1]]


def info_far(n):
    stem, dot = S(n, ((4, 7, 6, 11), (5, 5, 1)), ((6, 9, 8, 14), (7, 6, 1)))
    return ringed(n, Part(rrect(*stem, 0.5), role="solid", inner=True, name="stem"), Part(circle(*dot), role="solid", inner=True, name="dot"))


def rows(n):
    """The list for a high mark: two whole lines above it."""
    return [raw_frame(n)] + [
        part for i, y in enumerate(S(n, (3.5, 5.5), (4.5, 6.5))) for part in (sq(S(n, (4, y - 0.5, 5, y + 0.5), (4, y - 0.5, 5, y + 0.5)), f"b{i}"), il(S(n, 6.5, 7.5), S(n, 11.5, 15.5), y, f"line{i}"))]


def raw_frame(n):
    return bx((1.5, 1.5, n - 1.5, n - 1.5), "frame", 1.0)


def window_list(n):
    out = window(n, rule(1.5, n - 1.5, S(n, 4.5, 5.5), "bar", "frame"))
    for i, (y, e) in enumerate(S(n, ((6.5, 11.5), (9.5, 7.5)), ((8.5, 15.5), (12.5, 9.5)))):
        out += [sq((4, y - 0.5, 5, y + 0.5), f"b{i}"), il(6.5, e, y, f"line{i}")]
    return out


def slide_high(n):
    parts = ground("SlideTextTitle", n)
    return parts if n == 20 else [parts[0], sq((4, 4, 12, 6), "title"), parts[2]]


def wave_left(n):
    return ringed(n, *[iv(x, a, b, f"bar{x}") for x, a, b in S(n, ((3.5, 7.5, 8.5), (5.5, 5.5, 10.5), (7.5, 4.5, 5.5)), ((4.5, 8.5, 11.5), (6.5, 6.5, 13.5), (8.5, 5.5, 7.5)))])


def calendar_left(n):
    parts = raw("Calendar", n)
    return parts if n == 20 else [p for p in parts if not p.name.startswith("d")] + [sq((3, y, 5, y + 2), f"d{y}") for y in (6, 9)]


def group_high(n):
    """One person whole, and only the head of the other: the case has no room above it for shoulders."""
    return [p for p in people_left(n) if p.name != "shoulders"]


def note_high(n):
    return note(n, *S(n, (1.5, 10.5), (2.5, 13.5)), S(n, ((4, 4, 6, 6), (10, 4, 12, 6)), ((4, 5, 6, 7), (14, 5, 16, 7))), S(n, (7, 3, 9, 6), (9, 4, 11, 8)))


GROUNDS.update({"Clock/sparkle": clock_high(5.5, 7.5), "Clock/kit": clock_high(4.5, 7.5), "Shifts/ban": shift_high, "Shifts/question": shift_high,
                "Info/sparkle": info_far, "Lightbulb/sparkle": lambda n: glyphs2.moved(raw("Lightbulb", n), -2), "SoundWaveCircle/sparkle": wave_left, "SlideTextTitle/pencil": slide_high,
                "WindowBulletList": window_list, "Calendar/kit": calendar_left, "People/kit": group_high, "Money/gear": note_high, "Money/x": note_high,
                "Pen/ban": lambda n: glyphs2.moved(raw("Pen", n), S(n, -3, -4)), "Pen/x": lambda n: glyphs2.moved(raw("Pen", n), -2),
                "Voicemail/shield": lambda n: tape(n, S(n, 5, 6)), "Voicemail/right": lambda n: tape(n, S(n, 5, 6))})
GROUNDS.update({f"TextBulletListSquare/{_kind}": rows for _kind in ("pencil", "gear", "person")})

SAY = {"Clock": "a time", "Crop": "a crop", "Flow": "a flow of work", "Hexagon": "a hexagon", "Info": "information", "Lightbulb": "an idea",
       "DocumentOnePageMultiple": "pages", "CardUI": "a card", "SoundWaveCircle": "a sound", "Column": "a column",
       "TextBulletListSquare": "a list in a box", "SlideTextTitle": "a slide with a title", "Album": "an album", "Headset": "a headset",
       "WindowBulletList": "a window with a list", "Edit": "changes", "Money": "money", "Calendar": "the calendar", "People": "a group", "Link": "a link", "Pen": "the pen",
       "Shifts": "a shift", "DocumentMultiple": "documents", "NumberSymbol": "the number sign", "LineHorizontal4": "lines", "Voicemail": "voice mail",
       "SubtractCircle": "taking away"}
WITH = {"Sparkle": "Clock Crop Flow Hexagon Info Lightbulb DocumentOnePageMultiple CardUI SoundWaveCircle", "Edit": "TextBulletListSquare SlideTextTitle",
        "Add": "Album Headset SoundWaveCircle WindowBulletList", "Settings": "Money TextBulletListSquare", "Toolbox": "Calendar People Link Clock",
        "Prohibited": "Edit Pen Shifts DocumentMultiple", "ArrowRight": "Column", "Dismiss": "Pen Money NumberSymbol", "Person": "Edit TextBulletListSquare",
        "Search": "LineHorizontal4", "QuestionMark": "Shifts", "Shield": "Voicemail", "ArrowForward": "SubtractCircle Voicemail"}
marks([(head, tail) for tail, heads in WITH.items() for head in heads.split()], {head: (head, say) for head, say in SAY.items()})
