"""The second part of the set: signs inside a calendar, a bubble, a book, a monitor, a frame of a scanner, a folder or a window, the twenty-first batch."""
import glyphs2
from core import Part, poly
from glyphs2 import S, bx, il, iv, rule, sq
from more import MORE, glyph
from more_arrows import RA, RFA, arrow
from more_inside import inside, low_bars, pulse, sign, text, tick


def room(base, keep, y16, y20, x16=8, x20=10, more=()):
    """The parts of a symbol that hold something, and the middle of what they hold."""
    def put(draw):
        def parts(n):
            raw = (MORE[base] if base in MORE else glyphs2.GLYPHS[base])["raw"](n)
            held = [glyphs2.copy_part(p) for p in raw if any(p.name.startswith(k) for k in keep)]
            for p in held:
                p.acc = False
            return held + inside(draw(n), S(n, x16, x20), S(n, y16, y20))
        return parts
    return put


# ---------------------------------------------------------------- signs of their own
def lines(n):
    a, b, s = S(n, (8, 5, 3), (10, 6, 4))
    return [il(0.5, a - 0.5, 0.5, "l0"), il(0.5, b - 0.5, 0.5 + s, "l1")]


def two_dots(n):
    k, s = S(n, (2, 6), (3, 7))
    return [sq((i * s, 0, i * s + k, k), f"dot{i}") for i in range(2)]


def board(n):
    """Every second day."""
    k = S(n, 3, 4)
    return [sq((x, y, x + 2, y + 2), f"d{x}") for x, y in S(n, ((0, 0), (5, 0), (3, k), (8, k)), ((0, 0), (6, 0), (4, k), (10, k)))]


def round_again(n):
    """An arrow that comes back to where it began."""
    w, h, k = S(n, (7, 6, 2), (10, 7, 2))
    return arrow([(w - S(n, 2.5, 3.5), h - 0.5), (w - 0.5, h - 0.5), (w - 0.5, k + 0.5), (0.5, k + 0.5)], k, r=0.5)


def quotes(n):
    """Two marks, each a block with a tail."""
    k = S(n, 3, 4)
    return [q for i in range(2) for q in (sq((i * (k + 1), 0, i * (k + 1) + k - 1, k - 1), f"q{i}"), sq((i * (k + 1) + k - 2, k - 1, i * (k + 1) + k - 1, k + 1), f"tail{i}"))]


def question(n):
    """Low enough for a bubble."""
    pts, dot = S(n, ([(0.5, 0.5), (3.5, 0.5), (3.5, 2.5), (2.5, 2.5), (2.5, 3.5)], (2, 5, 3, 6)), ([(0.5, 0.5), (4.5, 0.5), (4.5, 3.5), (2.5, 3.5), (2.5, 5.5)], (2, 7, 3, 8)))
    return [Part(poly(pts, r=0.5), name="hook"), sq(dot, "dot")]


def low_one(n):
    """A figure one that leaves air above it on a cover."""
    k = S(n, 5.5, 7.5)
    return [iv(2.5, 0.5, k, "stem"), Part(poly([(0.5, 2.5), (2.5, 0.5)]), name="flag", join=("stem",))]


def arrow_in(way):
    def draw(n):
        w, k = S(n, (7, 2), (9, 3))
        pts = [(0.5, k + 0.5), (w - 0.5, k + 0.5)]
        return arrow(pts if way == "right" else pts[::-1], k)
    return draw


def goal(n):
    """A ring with a dot in its middle."""
    k = S(n, 6, 8)
    return [bx((0.5, 0.5, k - 0.5, k - 0.5), "ring", 1.5), sq((k / 2 - 1, k / 2 - 1, k / 2 + 1, k / 2 + 1), "dot")]


def waves(n):
    """Bars that grow, as of a signal."""
    s, k = S(n, (3, 6), (4, 7))
    return [sq((i * s, k - h, i * s + 2, k), f"b{i}") for i, h in enumerate(S(n, (2, 4, 6), (3, 5, 7)))]


def diagonal(n):
    return arrow(*S(n, ([(0.5, 5.5), (5.5, 0.5)], 4), ([(0.5, 7.5), (7.5, 0.5)], 5)))


def keyhole(n):
    return [sq((0, 0, S(n, 4, 4), S(n, 3, 4)), "eye", r=1), sq((1, S(n, 3, 4), 3, S(n, 6, 8)), "slot")]


CALENDAR = room("Calendar", ("frame", "header"), 9.5, 12)
BUBBLE = room("Comment", ("bubble", "tip"), 7, 8.5)
BOOK = room("Dictionary", ("cover", "page"), 6.5, 8, 8, 10)
MONITOR = room("DeviceMonitorNoPic", ("screen", "foot", "neck"), 6, 7.5)
SCANNER = room("Scan", ("c",), 8, 10)
FOLDER = room("Folder", ("folder",), 9, 11.5)
SCREEN = room("ProjectionScreen", ("roll", "screen", "pull"), 6, 7.5)
SHIELD = room("Shield", ("shield",), 8, 10)


def window(draw):
    return lambda n: [bx((1.5, 1.5, n - 1.5, n - 1.5), "frame", 1.0), rule(1.5, n - 1.5, S(n, 4.5, 5.5), "bar", "frame"), *inside(draw(n), n / 2, S(n, 9.5, 12))]


ROOMS = (
    (CALENDAR, RFA, (("Calendar3Day", "three days", text("3", 5, 7, (4,), (5,))), ("CalendarDataBar", "a calendar with a chart", low_bars), ("CalendarTwoDots", "two events on a day", two_dots), ("CalendarAgenda", "the agenda", lines),
                     ("CalendarPattern", "a pattern of days", board), ("CalendarArrowRepeatAll", "an event that comes back", round_again),
                     ("CalendarCheckmarkCenter", "a day that is done", tick))),
    (BUBBLE, RFA, (("ChatHelp", "ask for help in a chat", question), ("CommentQuote", "a comment with a quotation", quotes), ("ChatArrowBack", "answer in the chat", arrow_in("left")))),
    (BOOK, RFA, (("BookNumber", "a book of numbers", low_one), ("BookPulse", "a book on health", pulse), ("BookExclamationMark", "a book with something to know", sign("bang")), ("BookLetter", "a book of letters", text("A", 6, 6, (3,), (5,))))),
    (MONITOR, RFA, (("DesktopPulse", "the health of the computer", pulse), ("DesktopSignal", "the signal of the computer", waves))),
    (SCANNER, RA, (("ScanType", "find the letters in a picture", text("T", 6, 8, (6,), (8,))), ("ScanObject", "find a thing in a picture", goal), ("ScanTypeCheckmark", "found and right", tick))),
    (FOLDER, RFA, (("FolderDataBar", "a folder with charts", low_bars),)),
    (SCREEN, RFA, (("ProjectionScreenText", "text on the big screen", text("T", 4, 6, (4,), (6,))),)),
    (SHIELD, RFA, (("ShieldKeyhole", "locked and safe", keyhole),)),
    (window, RFA, (("WindowLocationTarget", "a window with a target", goal), ("WindowDevEdit", "edit in a window", sign("pencil")), ("WindowArrowUpRight", "open in a window of its own", diagonal))))
for _put, _styles, _rows in ROOMS:
    for _name, _say, _draw in _rows:
        glyph(_name, _say, styles=_styles, offcentre=_put is not window, mirror=_name in ("ChatArrowBack", "WindowArrowUpRight", "CalendarAgenda"))(_put(_draw))
