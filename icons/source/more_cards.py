"""The second part of the set: chats, pages and films with one thing inside, and dashed outlines, the fifty-seventh batch."""
import math

from core import Part, Path, arc, poly
from glyphs2 import S, bx, sq
from more import glyph
from more_arrows import RA
from more_clear import plus
from more_fair import head, ring
from more_mixed import dot
from more_nodes import wire
from more_sparks import caller, sparkle, star


def chat(n):
    """One chat over the whole square, with its tail at the lower left."""
    e = n - 1.5
    y0, y1 = S(n, (1.5, 11.5), (1.5, 14.5))
    k = S(n, 3, 4)
    a = S(n, 3.5, 4.5)
    return [Part(poly([(1.5, y0), (e, y0), (e, y1), (a + k, y1), (a, y1 + k), (a, y1), (1.5, y1)], closed=True, r={0: 0.5, 1: 0.5, 2: 0.5, 6: 0.5}), name="bubble", closed=True, join=("tip",)), sq((a - 0.5, y1 + k - 0.5, a + 0.5, y1 + k + 0.5), "tip", inner=False, join=("bubble",))]


@glyph("GameChat", "talk while you play", styles=RA)
def gamechat(n):
    x, y, k = S(n, (5.5, 6.5, 2), (6.5, 8.5, 3))
    return [*chat(n), *plus(n, x, y, k), sq(S(n, (10, 7, 12, 9), (12, 9, 14, 11)), "key0"), sq(S(n, (11, 4, 13, 6), (14, 6, 16, 8)), "key1")]


@glyph("SettingsChat", "how a chat behaves", styles=RA)
def settingschat(n):
    a, b = S(n, (3.5, 12.5), (4.5, 15.5))
    rows = S(n, ((4.5, 8), (8.5, 6)), ((5.5, 10), (10.5, 8)))
    out = chat(n)
    for i, (y, x) in enumerate(rows):
        out += [wire(f"left{i}", (a, y), (x - 1.5, y)), wire(f"right{i}", (x + 3.5, y), (b, y)), sq((x, y - 1.5, x + 2, y + 1.5), f"knob{i}", acc=True)]
    return out


@glyph("CommunicationPerson", "talk with someone", styles=RA)
def talkperson(n):
    c = n / 2
    w, t, h, f = S(n, (8, 3, 4, 10), (10, 3, 6, 13))
    x = c
    return [*chat(n), dot(x, t + h / 2, h / 2, "face", acc=True), Part(Path().M(x - w / 2, f).C(x - w / 2, t + h + 1.4, x - w / 4, t + h + 1, x, t + h + 1).C(x + w / 4, t + h + 1, x + w / 2, t + h + 1.4, x + w / 2, f).Z().s(), role="solid", name="body", acc=True)]


@glyph("CommunicationShield", "a chat that is protected", styles=RA)
def talkshield(n):
    x, y0, y1, w = S(n, (8, 3, 10, 3), (10, 3, 13, 4))
    return [*chat(n), Part(Path().M(x, y0).L(x + w, y0 + 1).V(y0 + S(n, 3.5, 5)).C(x + w, y1 - 1.5, x + w * 0.5, y1 - 0.6, x, y1).C(x - w * 0.5, y1 - 0.6, x - w, y1 - 1.5, x - w, y0 + S(n, 3.5, 5)).V(y0 + 1).Z().s(), role="solid", name="shield", acc=True)]


@glyph("ChatHintHalf", "a chat that is still to come", styles=RA)
def chathint(n):
    e = n - 1.5
    y0, y1 = S(n, (1.5, 11.5), (1.5, 14.5))
    k = S(n, 3, 4)
    m = S(n, 7.5, 9.5)
    return [Part(poly([(m, y0), (1.5, y0), (1.5, y1), (S(n, 4.5, 5.5), y1), (S(n, 4.5, 5.5), y1 + k), (m, y1)], r={1: 1.0, 2: 1.0}), name="chat"), Part(poly([(S(n, 11.5, 14.5), y0), (e, y0), (e, S(n, 4.5, 5.5))], r=1.0), name="dash0", acc=True), Part(poly([(S(n, 11.5, 14.5), y1), (e, y1), (e, S(n, 8.5, 10.5))], r=1.0), name="dash1", acc=True)]


@glyph("FolderHint", "a folder that is still to come", styles=RA)
def folderhint(n):
    e = n - 1.5
    y0, t, y1 = S(n, (2.5, 4.5, 13.5), (3.5, 5.5, 16.5))
    return [Part(poly([(1.5, S(n, 6.5, 7.5)), (1.5, y0), (S(n, 5.5, 6.5), y0), (S(n, 7.5, 8.5), t), (S(n, 9.5, 11.5), t)], r={1: 1.0}), name="tab", acc=True), Part(poly([(S(n, 12.5, 14.5), t), (e, t), (e, S(n, 7.5, 9.5))], r=1.0), name="dash0"), Part(poly([(e, S(n, 10.5, 12.5)), (e, y1), (S(n, 11.5, 14.5), y1)], r=1.0), name="dash1"), wire("dash2", (S(n, 6.5, 8.5), y1), (S(n, 8.5, 11.5), y1)), Part(poly([(1.5, S(n, 9.5, 10.5)), (1.5, y1), (S(n, 3.5, 5.5), y1)], r=1.0), name="dash3")]


@glyph("ContentSettings", "how the content looks", styles=RA)
def contentsettings(n):
    e = n - 1.5
    a, b = S(n, (3.5, 12.5), (4.5, 15.5))
    out = [bx((1.5, 1.5, e, e), "page", 1.0), wire("title", (a, S(n, 3.5, 4.5)), (S(n, 8.5, 11.5), S(n, 3.5, 4.5)))]
    for i, (y, x) in enumerate(S(n, ((7.5, 8), (11.5, 6)), ((9.5, 11), (14.5, 7)))):
        out += [wire(f"left{i}", (a, y), (x - 1.5, y)), wire(f"right{i}", (x + 3.5, y), (b, y)), sq((x, y - 1.5, x + 2, y + 1.5), f"knob{i}", acc=True)]
    return out


@glyph("MailRewind", "take a mail back", styles=RA, offcentre=True)
def mailrewind(n):
    y0, y1 = S(n, (2.5, 11.5), (3.5, 14.5))
    e = n - 1.5
    c = n / 2
    k = c - 1.5
    a, y, h = S(n, (8.5, 11.5, 3), (9.5, 14.5, 4))
    return [Part(poly([(S(n, 5.5, 7.5), y1), (1.5, y1), (1.5, y0), (e, y0), (e, S(n, 6.5, 8.5))], r=1.0), name="letter", join=("flap",)), Part(poly([(2.5, y0 + 1), (c - 0.5, y0 + S(n, 5, 6)) if False else (S(n, 6.5, 8.5), y0 + S(n, 5, 7)), (S(n, 7.5, 10.5) + S(n, 1, 0), y0 + S(n, 3, 5))]), name="flap", join=("letter",)),
            *[Part(poly([(u + h, y - h), (u, y), (u + h, y + h)]), name=f"back{i}", acc=True) for i, u in enumerate((a, n - 1.5 - h))]]


@glyph("BoxQuestionMark", "what is in the box", styles=RA)
def boxwhat(n):
    e = n - 1.5
    t, m = S(n, (1.5, 4.5), (1.5, 5.5))
    x = S(n, 7.5, 9.5)
    q = S(n, "M5.5 8.5A2 1.5 0 1 1 8.5 9.8C7.8 10 7.5 10.2 7.5 10.5", "M7 10A2.5 2.5 0 1 1 10.6 12.2C9.8 12.6 9.5 12.8 9.5 13.5")
    return [bx((1.5, t, e, m), "lid", 0.5, join=("box",)), Part(poly([(2.5, m), (2.5, e), (n - 2.5, e), (n - 2.5, m)], r={1: 1.0, 2: 1.0}), name="box", join=("lid",)), Part(q, name="hook", acc=True), sq((x - 0.5, S(n, 12, 15), x + 0.5, S(n, 13, 16)), "dot", acc=True)]


@glyph("FilmstripMusicNote2", "a film and its music", styles=RA)
def filmmusic(n):
    e = n - 1.5
    holes = S(n, (4, 7, 10), (4, 9, 14))
    a, b, t, f = S(n, (6.5, 10.5, 4.5, 10.5), (8.5, 12.5, 5.5, 13.5))
    d = S(n, 1, 1.5)
    return [bx((1.5, 1.5, e, e), "film", 1.0), *[sq((x, y, x + 1, y + 2), f"hole{i}{j}") for i, x in enumerate((3, n - 4)) for j, y in enumerate(holes)], Part(poly([(a, f), (a, t), (b, t), (b, f)]), name="stems", acc=True, join=("note0", "note1")), sq((a - S(n, 1.5, 1.5), f - S(n, 0.5, 1.5), a + 0.5, f + S(n, 1.5, 1.5)), "note0", acc=True, join=("stems",)), sq((b - S(n, 1.5, 1.5), f - S(n, 0.5, 1.5), b + 0.5, f + S(n, 1.5, 1.5)), "note1", acc=True, join=("stems",))]


# People.

@glyph("PersonBoardAdd", "add someone to the board", styles=RA)
def boardadd(n):
    return caller(n) + plus(n, S(n, 11.5, 14.5), S(n, 4.5, 5.5))


@glyph("VideoPersonPulse", "how someone's video is doing", styles=RA)
def callerpulse(n):
    pts = S(n, [(8.5, 4.5), (9.5, 4.5), (11.5, 2.5), (11.5, 6.5), (13.5, 4.5), (14.5, 4.5)], [(10.5, 5.5), (12.5, 5.5), (14.5, 3.5), (14.5, 7.5), (16.5, 5.5), (18.5, 5.5)])
    return caller(n) + [Part(poly(pts), name="pulse", acc=True)]


@glyph("PremiumPerson", "someone with a plan of the best", styles=RA)
def premium(n):
    r, x, y = S(n, (2.5, 6, 4), (3.5, 8, 5))
    e = n - 1.5
    t = S(n, 9.5, 11.5)
    b = S(n, 5.5, 7.5)
    return [ring(x, y, r, "head"), Part(poly([(b, e), (1.5, e), (1.5, t), (b, t)], r={1: 0.75, 2: S(n, 2, 3)}), name="body"), star(n, S(n, 11.5, 14.5), S(n, 11.3, 14.4), S(n, 3.7, 4.8))]


# Things with a sparkle.

@glyph("TextEffectsSparkle", "letters with an effect", styles=RA)
def letterssparkle(n):
    x0, x1, y0, y1, m = S(n, (1.5, 6.5, 6.5, 14.5, 10.5), (1.5, 9.5, 7.5, 18.5, 13.5))
    return [Part(poly([(x0, y1), (x0, y0), (x1, y0), (x1, y1)], r=S(n, 2, 3)), name="a", join=("bar",)), wire("bar", (x0, m), (x1, m), join=("a",)), sparkle(n, S(n, 11, 14), S(n, 4, 5))]


# Ways and signs.

@glyph("Autocorrect", "letters that correct themselves", styles=RA)
def autocorrect(n):
    x0, x1, y0, y1, m = S(n, (1.5, 7.5, 1.5, 10.5, 6.5), (1.5, 9.5, 1.5, 13.5, 8.5))
    return [Part(poly([(x0, y1), (x0, y0), (x1, y0), (x1, y1)], r=S(n, 2, 3)), name="a", join=("bar",)), wire("bar", (x0, m), (x1, m), join=("a",)), Part(poly(S(n, [(7.5, 12.5), (9.5, 14.5), (14.5, 9.5)], [(9.5, 15.5), (12.5, 18.5), (18.5, 12.5)])), name="tick", acc=True)]


@glyph("CompassNorthwest", "a compass that points to the northwest", styles=RA)
def compassnw(n):
    c = n / 2
    a, b = S(n, (5.5, 10.5), (5.5, 13.5))
    k = S(n, 3, 4)
    return [ring(c, c, c - 1.5, "ring"), wire("needle", (b, b), (a, a), acc=True, join=("tip",)), Part(poly([(a, a + k), (a, a), (a + k, a)]), name="tip", acc=True, join=("needle",))]


@glyph("FastAcceleration", "faster and faster", styles=RA)
def faster(n):
    e = n - 1.5
    c = S(n, 7.5, 9.5)
    k = S(n, 4, 5)
    d = S(n, 3, 4)
    return [wire("line0", (S(n, 3.5, 4.5), c - d), (S(n, 6.5, 8.5), c - d)), wire("line1", (1.5, c), (S(n, 4.5, 6.5), c)) if False else wire("line1", (S(n, 3.5, 4.5), c + d), (S(n, 6.5, 8.5), c + d)), wire("shaft", (1.5, c), (e, c), acc=True, join=("head",)), head("head", e, c, k, 1, 0, "shaft", acc=True)]


def dashes(n, way):
    """A turn in dashes with the head of an arrow at its end."""
    c = n / 2
    r = c - 1.5
    spans = ((20, 70), (95, 145), (170, 220), (245, 315 if way > 0 else S(n, 300, 315)))
    out = []
    for i, (a, b) in enumerate(spans):
        if way < 0:
            a, b = 180 - b, 180 - a
        out.append(Part(arc(c, c, r, a, b), name=f"dash{i}", join=("arm0", "arm1") if i == 3 else ()))
    k = S(n, 3, 4)
    x, y = (n - 1.5, S(n, 5.5, 6.5)) if way > 0 else (1.5, S(n, 5.5, 6.5))
    out += [wire("arm0", (x, y - k), (x, y), acc=True, join=("arm1", "dash3")), wire("arm1", (x - way * k, y), (x, y), acc=True, join=("arm0", "dash3"))]
    return out


@glyph("ArrowClockwiseDashes", "turn step by step", styles=RA)
def dashescw(n):
    return dashes(n, 1)


@glyph("ArrowCounterclockwiseDashes", "turn back step by step", styles=RA)
def dashesccw(n):
    return dashes(n, -1)


@glyph("AppsAddIn", "a program that joins the others", styles=RA)
def addin(n):
    e = n - 1.5
    a = S(n, 6.5, 8.5)
    b = n - a
    x, y, k = S(n, (12, 4, 3), (15, 5, 4))
    q = []
    for i in range(k):  # the right side of a diamond in steps of whole pixels
        q += [(x + i + 1, y - k + i), (x + i + 1, y - k + i + 1)]
    q += [(u, 2 * y - v) for u, v in reversed(q)]
    q += [(2 * x - u, 2 * y - v) for u, v in q]
    return [bx((1.5, 1.5, a, a), "app0", 1.0), bx((1.5, b, a, e), "app1", 1.0), bx((b, b, e, e), "app2", 1.0), Part(poly(q, closed=True), role="solid", name="addin", acc=True)]
