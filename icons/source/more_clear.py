"""The second part of the set: a thing that makes room for one large mark, and cards with their content, the fifty-fifth batch."""
import glyphs2
from core import Part, Path, arc, circle, poly, rrect
from glyphs2 import S, bx, sq
from more import glyph
from more_arrows import RA
from more_fair import head, ring
from more_mixed import dot
from more_nodes import wire


# Marks: about 6 of 16 and 8 of 20 pixels, in the lower right corner, always the accent.

def at(n):
    return S(n, 11.5, 14.5)


def plus(n, x=None, y=None, k=None):
    x, y, k = x or at(n), y or at(n), k or S(n, 3, 4)
    return [wire("plus0", (x - k, y), (x + k, y), acc=True, join=("plus1",)), wire("plus1", (x, y - k), (x, y + k), acc=True, join=("plus0",))]


def minus(n, x=None, y=None, k=None):
    x, y, k = x or at(n), y or at(n), k or S(n, 3, 4)
    return [wire("minus", (x - k, y), (x + k, y), acc=True)]


def tick(n, x=None, y=None):
    """A check mark whose corner stands left of the middle."""
    x, y = x or at(n), y or at(n)
    a, b = S(n, (1, 4), (2, 5))
    x0, y0 = x - S(n, 1, 1), y + S(n, 1, 2)
    return [Part(poly([(x0 - a, y0 - a), (x0, y0), (x0 + b, y0 - b)]), name="tick", acc=True)]


def cross(n, x=None, y=None, k=None):
    x, y, k = x or at(n), y or at(n), k or S(n, 2, 3)
    return [wire("cross0", (x - k, y - k), (x + k, y + k), acc=True, join=("cross1",)), wire("cross1", (x + k, y - k), (x - k, y + k), acc=True, join=("cross0",))]


def back(n, x=None, y=None):
    """An arrow to the left."""
    x, y, k = x or at(n), y or at(n), S(n, 3, 4)
    return [wire("shaft", (x - k, y), (x + k, y), acc=True, join=("head",)), head("head", x - k, y, S(n, 2, 3), -1, 0, "shaft", acc=True)]


def heart(n, x, y, k, **kw):
    """A solid heart 4k wide whose lobes have the radius k."""
    return Part(Path().M(x, y + 2.6 * k).L(x - 1.72 * k, y + 0.72 * k).A(k, x, y - 0.6 * k + 0.1).A(k, x + 1.72 * k, y + 0.72 * k).Z().s(), role="solid", name="heart", **kw)


def cut(n, y0, y1, x0=1.5, r=1.0):
    """An open frame that leaves its lower right corner to a mark."""
    e = n - 1.5
    g = S(n, 6.5, 8.5)
    return Part(poly([(g, y1), (x0, y1), (x0, y0), (n - x0, y0), (n - x0, g)], r=r), name="frame")


# Things with a mark.

@glyph("ReadingListAdd", "add to the reading list", styles=RA)
def readinglist(n):
    e = n - 1.5
    rows = S(n, (2.5, 6.5, 10.5), (2.5, 7.5, 12.5))
    ends = S(n, (14.5, 10.5, 6.5), (18.5, 12.5, 8.5))
    return [sq((1, y - 0.5, 2, y + 0.5), f"dot{i}") for i, y in enumerate(rows)] + [wire(f"line{i}", (4.5, y), (b, y)) for i, (y, b) in enumerate(zip(rows, ends))] + plus(n)


@glyph("SlideTopicAdd", "add a topic to the slides", styles=RA)
def slidetopic(n):
    y0, y1 = S(n, (2.5, 13.5), (3.5, 16.5))
    c = S(n, 7.5, 9.5)
    return [bx((1.5, y0, n - 1.5, y1), "slide", 1.0)] + plus(n, S(n, 8, 10) - 0.5, S(n, 8, 10) - 0.5)


@glyph("VoicemailArrowSubtract", "one voicemail less", styles=RA)
def voiceless(n):
    r, y = S(n, (2.5, 5), (3.5, 7))
    a, b = S(n, (4, 12), (5, 15))
    return [ring(a, y, r, "reel0", join=("tape",)), ring(b, y, r, "reel1", join=("tape",)), sq((a, y + r - 0.5, b, y + r + 0.5), "tape", join=("reel0", "reel1"))] + minus(n, S(n, 8, 10), S(n, 12.5, 16.5), S(n, 2.5, 3.5))


@glyph("PersonArrowBack", "back to someone", styles=RA, mirror=True)
def personback(n):
    r, x, y = S(n, (2.5, 6, 4), (3.5, 8, 5))
    e = n - 1.5
    t = S(n, 9.5, 11.5)
    return [ring(x, y, r, "head"), Part(poly([(S(n, 6.5, 8.5), e), (1.5, e), (1.5, t), (S(n, 6.5, 8.5), t)], r={1: 0.75, 2: S(n, 2, 3)}), name="body")] + back(n)


@glyph("PersonAvailable", "someone who is there", styles=RA)
def available(n):
    r, x, y = S(n, (2.5, 6, 4), (3.5, 8, 5))
    e = n - 1.5
    t = S(n, 9.5, 11.5)
    return [ring(x, y, r, "head"), Part(poly([(S(n, 6.5, 8.5), e), (1.5, e), (1.5, t), (S(n, 6.5, 8.5), t)], r={1: 0.75, 2: S(n, 2, 3)}), name="body")] + tick(n)


@glyph("DocumentDataLock", "locked figures of a page", styles=RA, offcentre=True)
def datalock(n):
    a = S(n, 2.5, 3.5)
    b = n - a
    y = S(n, 6.5, 8.5)
    x, w, t = S(n, (12, 2.5, 11), (14.5, 4, 14))
    return [Part(poly([(S(n, 6.5, 8.5), n - 1.5), (a, n - 1.5), (a, 1.5), (b, 1.5), (b, S(n, 5.5, 6.5))], r=1.0), name="page"), *[wire(f"bar{i}", (u, v), (u, S(n, 10.5, 12.5))) for i, (u, v) in enumerate(S(n, ((5.5, 7.5), (7.5, 5.5)), ((6.5, 9.5), (9.5, 5.5))))],
            sq((x - w - 0.5 + S(n, 0, 0) + 0.0, t, x + w + 0.5 - 0.0, n - 1), "body", acc=True, r=0.5, join=("shackle",)), Part(Path().M(x - S(n, 1.5, 2), t).V(t - 1).A(S(n, 1.5, 2), x + S(n, 1.5, 2), t - 1).V(t).s(), name="shackle", acc=True, join=("body",))]


@glyph("CalendarAgendaClock", "the time of an appointment", styles=RA)
def agendaclock(n):
    x, y, r = S(n, (11, 11, 3.5), (14, 14, 4.5))
    h = S(n, (10.5, 9.5, 11.5), (13.5, 11.5, 14.5))
    e = n - 1.5
    b = S(n, 5.5, 6.5)
    return [Part(poly([(S(n, 5.5, 7.5), e), (1.5, e), (1.5, 1.5), (e, 1.5), (e, S(n, 5.5, 7.5))], r=1.0), name="calendar", join=("bar",)), wire("bar", (1.5, S(n, 4.5, 4.5)), (e, S(n, 4.5, 4.5)), join=("calendar",)), wire("line", (4.5, S(n, 7.5, 8.5)), (S(n, 5.5, 8.5), S(n, 7.5, 8.5))),
            ring(x, y, r, "clock", acc=True), Part(poly([(h[0], h[1]), (h[0], h[2]), (h[0] + 2, h[2])]), name="hands", acc=True)]


@glyph("CalendarSchedule", "a week that is planned", styles=RA)
def schedule(n):
    e = n - 1.5
    y = 4.5
    bars = S(n, ((4, 6, 9, 8), (7, 10, 12, 12)), ((4, 7, 10, 9), (7, 11, 13, 13), (10, 15, 16, 17)))
    return [bx((1.5, 1.5, e, e), "calendar", 1.0, join=("bar",)), wire("bar", (1.5, y), (e, y), join=("calendar",)), *[sq((a, b + 0.5 * 0, c, d - 0), f"task{i}", acc=True) for i, (a, b, c, d) in enumerate(bars)]]


@glyph("CalendarWeekNumbers", "the numbers of the weeks", styles=RA)
def weeks(n):
    e = n - 1.5
    x = 5.5
    rows = S(n, (7, 10), (7, 11, 15))
    dots = S(n, (7, 11), (7, 11, 15))
    return [bx((1.5, 1.5, e, e), "calendar", 1.0, join=("bar", "rule")), wire("bar", (1.5, 4.5), (e, 4.5), join=("calendar", "rule")), wire("rule", (x, 4.5), (x, e), join=("calendar", "bar")), *[sq((3, y, 4, y + 2), f"week{i}", acc=True) for i, y in enumerate(rows)], *[sq((u, y, u + S(n, 2, 2), y + 2), f"day{i}{j}") for i, y in enumerate(rows) for j, u in enumerate(dots)]]


# Cards, one before the other.

def chats(n, *join):
    """A chat, and behind it the edge of another one."""
    e = n - 1.5
    y = S(n, 9.5, 12.5)
    x = S(n, 11.5, 15.5)
    k = S(n, 2, 3)
    a = 4.5
    return [wire("back", (1.5, S(n, 4.5, 5.5)), (1.5, S(n, 14.5, 18.5) - 0), (1.5 + S(n, 2, 3), S(n, 12.5, 15.5)), (S(n, 9.5, 12.5), S(n, 12.5, 15.5)), join=("tip", "turn")), sq(S(n, (1, 14, 2, 15), (1, 18, 2, 19)), "tip", inner=False, join=("back",)), sq(S(n, (3, 12, 4, 13), (4, 15, 5, 16)), "turn", inner=False, join=("back",)), Part(poly([(a, 1.5), (e, 1.5), (e, y), (a, y)], closed=True, r=1.0), name="front", closed=True)]


@glyph("ChatMultipleCheckmark", "chats that are done", styles=RA)
def chatscheck(n):
    return chats(n) + [Part(poly(S(n, [(7.5, 5.5), (8.5, 6.5), (11.5, 3.5)], [(8.5, 7.5), (10.5, 9.5), (15.5, 4.5)])), name="tick", acc=True)]


@glyph("ChatMultipleMinus", "a chat less", styles=RA)
def chatsminus(n):
    return chats(n) + [wire("minus", (S(n, 7.5, 8.5), S(n, 5.5, 7.5)), (S(n, 11.5, 14.5), S(n, 5.5, 7.5)), acc=True)]


@glyph("ChatMultipleHeart", "chats that one likes", styles=RA)
def chatsheart(n):
    return chats(n) + [Part(Path().M(7, 3).H(9).V(4).H(10).V(3).H(12).V(6).H(11).V(7).H(10).V(8).H(9).V(7).H(8).V(6).H(7).Z().s(), role="solid", name="heart", acc=True) if n == 16 else Part(Path().M(8, 4).H(11).V(5).H(12).V(4).H(15).V(5).H(16).V(7).H(15).V(8).H(14).V(9).H(13).V(10).H(12).V(11).H(11).V(10).H(10).V(9).H(9).V(8).H(8).V(7).H(7).V(5).H(8).Z().s(), role="solid", name="heart", acc=True)]


# Folders and mail.

@glyph("MailReadMultiple", "mails that are read", styles=RA)
def mailsread(n):
    e = n - 1.5
    c = S(n, 9.5, 11.5)
    a, y0, y1 = 4.5, S(n, 5.5, 6.5), S(n, 11.5, 14.5)
    k = c - a
    return [wire("back", (1.5, S(n, 7.5, 9.5)), (1.5, e), (S(n, 11.5, 14.5), e), r=1.0), Part(poly([(a, y0), (c, y0 - S(n, 4, 5)), (e, y0), (e, y1), (a, y1)], closed=True, r={0: 0.5, 2: 0.5, 3: 1.0, 4: 1.0}), name="letter", closed=True, join=("flap",)), Part(poly([(a, y0), (c, y0 + S(n, 3, 4)), (e, y0)]), name="flap", acc=True, join=("letter",))]


@glyph("MailAlert", "a mail that is urgent", styles=RA)
def mailalert(n):
    y0, y1, b, k = S(n, (3.5, 12.5, 11.5, 5), (4.5, 15.5, 15.5, 7))
    x = n - 2
    return [bx((1.5, y0, b, y1), "letter", 1.0, join=("flap",)), Part(poly([(2.5, y0 + 1), (1.5 + k, y0 + k), (b - 1, y0 + 1)]), name="flap", join=("letter",)), wire("stroke", (x + 0.5, y0), (x + 0.5, S(n, 9.5, 11.5)), acc=True), sq((x, S(n, 12, 15), x + 1, S(n, 13, 16)), "dot", acc=True)]


@glyph("MailAllUnread", "every mail is new", styles=RA)
def allunread(n):
    y0, y1 = S(n, (5.5, 14.5), (6.5, 18.5))
    c = S(n, 7.5, 9.5)
    e = S(n, 13.5, 17.5)
    k = c - 1.5
    x, r = S(n, (13, 2), (16, 3))
    return [Part(poly([(S(n, 8.5, 10.5), y0), (1.5, y0), (1.5, y1), (e, y1), (e, S(n, 7.5, 9.5))], r=1.0), name="letter", join=("flap",)), Part(poly([(1.5, y0 + 1), (1.5 + S(n, 4, 5), y0 + 1 + S(n, 4, 5)), (S(n, 8.5, 10.5), y0 + 1 + S(n, 1, 1))]), name="flap", join=("letter",)), wire("behind", (3.5, S(n, 2.5, 3.5)), (S(n, 8.5, 10.5), S(n, 2.5, 3.5))), dot(x, x if False else S(n, 3, 4), r, "new", acc=True)]


# Whole things.

@glyph("HatGraduationAdd", "one more course", styles=RA)
def hatadd(n):
    c, y, w, h = S(n, (7.5, 5.5, 6, 3), (9.5, 6.5, 8, 4))
    return [Part(poly([(c, y - h), (c + w, y), (c, y + h), (c - w, y)], closed=True, r=0.4), name="cap", closed=True), Part(poly(S(n, [(3.5, 8.5), (3.5, 11.5), (6.5, 12.5)], [(4.5, 10.5), (4.5, 14.5), (8.5, 15.5)]), r=0.5), name="hood")] + plus(n, *S(n, (11.5, 11.5), (14.5, 14.5)))


@glyph("ShapesBrush", "paint shapes", styles=RA)
def shapesbrush(n):
    e = n - 1.5
    a = S(n, 6.5, 8.5)
    x0, y0, x1, y1 = S(n, (9.5, 9.5, 14.5, 4.5), (11.5, 11.5, 18.5, 4.5))
    return [ring(S(n, 4, 5), S(n, 4, 5), S(n, 2.5, 3.5), "circle"), bx((1.5, S(n, 9.5, 11.5), S(n, 6.5, 8.5), e), "square", 0.5), wire("handle", (x0 + 1, y0 - 1), (x1, y1), acc=True, join=("brush",)), Part(S(n, "M10 9C12 9.5 12.5 11 11.8 12.6C11 14.2 9.5 14.8 8 14.5C8.8 13.6 8.3 12.4 8.6 11C8.8 10 9.4 9.2 10 9Z", "M12.5 11C15 11.8 15.8 13.8 14.8 15.8C13.8 17.8 12 18.7 10 18.4C11 17.2 10.4 15.6 10.8 13.8C11 12.5 11.7 11.4 12.5 11Z"), role="solid", name="brush", acc=True, join=("handle",))]


@glyph("DocumentTextExtract", "take the text out of a page", styles=RA)
def textextract(n):
    a, e = S(n, 1.5, 1.5), n - 1.5
    b = S(n, 9.5, 12.5)
    y = S(n, 7.5, 9.5)
    k = S(n, 2, 3)
    return [Part(poly([(b, y - 3), (b, 1.5), (a, 1.5), (a, e), (b, e), (b, y + 3)], r=1.0), name="page"), wire("line0", (4.5, S(n, 4.5, 4.5)), (S(n, 6.5, 9.5), S(n, 4.5, 4.5))), wire("line1", (4.5, S(n, 10.5, 14.5)), (S(n, 6.5, 9.5), S(n, 10.5, 14.5))), wire("shaft", (S(n, 5.5, 6.5), y), (e, y), acc=True, join=("head",)), head("head", e, y, k, 1, 0, "shaft", acc=True)]


@glyph("TextReplace", "one text for another", styles=RA)
def textreplace(n):
    e = n - 1.5
    a = S(n, 6.5, 8.5)
    b = n - a
    k = S(n, 2, 2)
    return [bx((1.5, 1.5, a, a), "old", 1.0), sq((b - 0.5, b - 0.5, n - 1, n - 1), "new", r=1.0, acc=True), Part(poly([(S(n, 9.5, 11.5), 4.0 - 0.5), (e - k + 0, 3.5), (e - k, S(n, 6.5, 8.5))], r=1.0), name="to", join=("tohead",)), head("tohead", e - k, S(n, 7.5, 9.5), k, 0, 1, "to"), Part(poly([(S(n, 6.5, 8.5), n - 3.5), (3.5, n - 3.5), (3.5, S(n, 9.5, 11.5))], r=1.0), name="fro", join=("frohead",)), head("frohead", 3.5, S(n, 8.5, 10.5), k, 0, -1, "fro")]


@glyph("WindowNewRotate180", "a new window from below", styles=RA)
def windowturned(n):
    e = n - 1.5
    y = S(n, 11.5, 15.5)
    x = S(n, 8.5, 10.5)
    k = S(n, 4, 5)
    return [Part(poly([(1.5, S(n, 7.5, 9.5)), (1.5, 1.5), (e, 1.5), (e, e), (S(n, 8.5, 10.5), e)], r=1.0), name="window"), wire("shaft", (S(n, 8.5, 11.5), S(n, 7.5, 8.5)), (1.5, S(n, 14.5, 18.5)), acc=True, join=("head",)), Part(poly([(1.5, S(n, 14.5, 18.5) - k), (1.5, S(n, 14.5, 18.5)), (1.5 + k, S(n, 14.5, 18.5))]), name="head", acc=True, join=("shaft",))]


# Pages, plates and tables.

@glyph("LocalLanguageGlobe", "languages of the world", styles=RA)
def languages(n):
    c = S(n, 5.5, 7.5)
    r = c - 1.5
    x0, x1, y0, y1, m = S(n, (9.5, 14.5, 8.5, 14.5, 11.5), (11.5, 18.5, 9.5, 18.5, 14.5))
    return [Part(arc(c, c, r, 80, S(n, 370, 360)), name="globe", join=("meridian", "parallel")), wire("meridian", (c, c - r), (c, c + r), join=("globe", "parallel")), wire("parallel", (c - r, c), (c + r, c), join=("globe", "meridian")),
            Part(poly([(x0, y1), (x0, y0), (x1, y0), (x1, y1)], r=S(n, 1.5, 2.5)), name="a", acc=True, join=("bar",)), wire("bar", (x0, m), (x1, m), acc=True, join=("a",))]


@glyph("DocumentFooterDismiss", "no footer on the page", styles=RA)
def nofooter(n):
    a = S(n, 2.5, 3.5)
    b = n - a
    y = S(n, 10.5, 13.5)
    return [Part(poly([(S(n, 6.5, 8.5), n - 1.5), (a, n - 1.5), (a, 1.5), (b, 1.5), (b, S(n, 7.5, 9.5))], r=1.0), name="page"), wire("footer", (S(n, 4.5, 5.5), y), (S(n, 7.5, 9.5), y))] + cross(n, S(n, 11.5, 14.5), S(n, 11.5, 14.5), S(n, 2, 3))


@glyph("PanelLeftKey", "a panel on the left, with a key", styles=RA)
def panelkey(n):
    y0, y1 = S(n, (2.5, 13.5), (3.5, 16.5))
    x = S(n, 4.5, 6.5)
    names = ("frame", "rule")
    a, y, k = S(n, (6, 8, 1.5), (8, 10, 2))
    return [bx((1.5, y0, n - 1.5, y1), "frame", 1.0, join=names), wire("rule", (x, y0), (x, y1), join=names), sq(S(n, (6, 6, 9, 9), (8, 8, 11, 11)), "bow", acc=True, r=0.5, join=("blade",)), sq(S(n, (9, 7, 13, 8), (11, 9, 17, 10)), "blade", acc=True, join=("bow", "bit")), sq(S(n, (11, 8, 12, 10), (14, 10, 15, 12)), "bit", acc=True, join=("blade",))]


@glyph("CheckmarkCircleWarning", "done, with a warning", styles=RA)
def donewarn(n):
    c = S(n, 6.5, 8.5)
    r = c - 1.5
    x, y = S(n, (12, 9), (15, 11))
    pts = S(n, [(4.5, 6.5), (6.5, 8.5), (9.5, 5.5)], [(5.5, 8.5), (7.5, 10.5), (11.5, 6.5)])
    return [Part(arc(c, c, r, 100, S(n, 315, 335)), name="ring"), Part(poly(pts), name="check"), wire("stroke", (S(n, 13.5, 17.5), S(n, 8.5, 9.5)), (S(n, 13.5, 17.5), S(n, 11.5, 14.5)), acc=True), sq((S(n, 13, 17), S(n, 14, 18), S(n, 14, 18), S(n, 15, 19)), "dot", acc=True)]


@glyph("ShareScreenPerson", "someone shows a screen", styles=RA)
def sharescreen(n):
    y1 = S(n, 9.5, 11.5)
    e = n - 1.5
    c = n / 2
    return [Part(poly([(S(n, 4.5, 5.5), y1), (1.5, y1), (1.5, 1.5), (e, 1.5), (e, y1), (S(n, 11.5, 14.5), y1)], r=1.0), name="screen"), dot(c, S(n, 8, 9), S(n, 2, 3), "head", acc=True), Part(S(n, "M4 15C4 12.6 5.6 11 8 11C10.4 11 12 12.6 12 15Z", "M5 19C5 15.4 7 13 10 13C13 13 15 15.4 15 19Z"), role="solid", name="body", acc=True)]


@glyph("LayerDiagonalPerson", "someone on a layer", styles=RA)
def layerperson(n):
    e = n - 1.5
    a = S(n, 4.5, 4.5)
    b = S(n, 11.5, 15.5)
    c = S(n, 9.5, 11.5)
    return [wire("back", (1.5, S(n, 4.5, 5.5)), (1.5, e), (S(n, 11.5, 14.5), e), r=1.0), bx((a, 1.5, e, S(n, 12.5, 15.5)), "layer", 1.0), sq((c - 1.5, 3, c + 1.5, 6), "head", acc=True, r=1.0) if n == 16 else sq((c - 1.5, 4, c + 1.5, 7), "head", acc=True, r=1.0), Part(S(n, "M7 11C7 8.4 8 7 9.5 7C11 7 12 8.4 12 11Z", "M8 13C8 9.8 9.6 8 11.5 8C13.4 8 15 9.8 15 13Z"), role="solid", name="body", acc=True)]


@glyph("GuestAdd", "invite a guest", styles=RA)
def guest(n):
    e = n - 1.5
    a = S(n, 2.5, 2.5)
    b = S(n, 11.5, 14.5)
    x = (a + b) / 2
    y = S(n, 6, 7.5)
    return [Part(poly([(S(n, 6.5, 8.5), e), (a, e), (a, 1.5), (b, 1.5), (b, S(n, 6.5, 8.5))], r=1.0), name="badge"), sq((x - S(n, 1, 1.5) - 0.0, 4 - 0.0, x + S(n, 1, 1.5), S(n, 6, 7)), "face", r=S(n, 0.75, 1.0)), wire("name", S(n, (5.5, 7.5), (6.5, 9.5)), S(n, (8.5, 7.5), (10.5, 9.5)))] + plus(n, S(n, 11.5, 14.5), S(n, 11.5, 14.5))


@glyph("DataBarVerticalStar", "the best of the figures", styles=RA)
def barstar(n):
    import math
    e = n - 1.5
    cx, cy, R = S(n, (11.5, 5, 3.6), (14.5, 6, 4.8))
    pts = [(cx + (R if i % 2 == 0 else R * 0.45) * math.cos(math.radians(-90 + 36 * i)), cy + (R if i % 2 == 0 else R * 0.45) * math.sin(math.radians(-90 + 36 * i))) for i in range(10)]
    bars = S(n, ((1.5, 4.5, 6.5), (6.5, 9.5, 9.5), (11.5, 14.5, 11.5)), ((1.5, 4.5, 8.5), (7.5, 10.5, 11.5), (13.5, 16.5, 14.5)))
    return [bx((a, y, b, e), f"bar{i}", 0.5) for i, (a, b, y) in enumerate(bars)] + [Part(poly(pts, closed=True), role="solid", name="star", acc=True)]


@glyph("CropArrowRotate", "turn while cropping", styles=RA)
def croprotate(n):
    a, b = S(n, (4.5, 8.5), (5.5, 12.5))
    e = n - 1.5
    names = ("near", "far")
    return [Part(poly([(a, S(n, 3.5, 3.5)), (a, S(n, 11.5, 14.5)), (S(n, 12.5, 16.5), S(n, 11.5, 14.5))]), name="near", join=names), Part(poly([(1.5, S(n, 6.5, 7.5)), (b, S(n, 6.5, 7.5)), (b, e)]), name="far", join=names), Part(Path().M(S(n, 9.5, 11.5), S(n, 2.5, 2.5)).H(S(n, 10.5, 14.5)).A(2, S(n, 12.5, 16.5), 4.5).V(S(n, 8.5, 9.5)).s(), name="turn", acc=True, join=("head",)), head("head", S(n, 12.5, 16.5), S(n, 8.5, 9.5), 2, 0, 1, "turn", acc=True)]


@glyph("SpeakerBoxKeyboard", "sound of the keys", styles=RA)
def soundkeys(n):
    e = n - 1.5
    y = S(n, 9.5, 11.5)
    keys = S(n, ((3, 10, 5, 11), (7, 10, 9, 11), (11, 10, 13, 11), (5, 12, 11, 13)), ((4, 13, 6, 14), (9, 13, 11, 14), (14, 13, 16, 14), (6, 16, 14, 17)))
    x = S(n, 5, 6)
    return [bx((1.5, S(n, 8.5, 11.5), e, e), "keyboard", 1.0), *[sq(q, f"key{i}") for i, q in enumerate(keys)], Part(poly(S(n, [(5, 3), (7, 3), (8, 2), (8, 6), (7, 5), (5, 5)], [(6, 4), (8, 4), (10, 2), (10, 8), (8, 6), (6, 6)]), closed=True), role="solid", name="speaker", acc=True, join=("rim",)), sq(S(n, (8, 1, 9, 7), (10, 1, 11, 9)), "rim", acc=True, join=("speaker",)), wire("wave", (S(n, 11.5, 13.5), S(n, 2.5, 3.5)), (S(n, 11.5, 13.5), S(n, 5.5, 6.5)), acc=True)]
