"""The second part of the set: a truck, a person on video, pipes, and marks for symbols of the first part, the forty-fourth batch."""
from core import Part, Path, circle, poly
from glyphs2 import S, bx
from more import GROUNDS, glyph, with_mark
from more_arrows import RA, RFA
from more_nodes import wire


def truck(n, colour=False):
    """The load at the left and the cab at the right, on two wheels."""
    m, r, y, z = S(n, (8.5, 14.5, 10.5, 5.5), (11.5, 18.5, 14.5, 7.5))
    t, q, a, b = S(n, (2.5, 2, 5, 12), (3.5, 2, 6, 15))
    ring = lambda x, name: Part(circle(x, y + 0.5, q), role="solid", name=name)
    return [Part(poly([(1.5, y), (1.5, t), (m, t), (m, y)], r=1.0), name="load", join=("cab",)),
            Part(Path().M(m, z).L(r - 2, z).L(r, z + 2).L(r, y - 2).s(), name="cab", acc=colour, join=("load",)), ring(a, "wheel0"), ring(b, "wheel1")]


def pipe(n):
    """A pipe with a collar at both ends."""
    a, b, h, k = S(n, (5.5, 10.5, 3.5, 12.5), (6.5, 13.5, 4.5, 15.5))
    e = n - 1.5
    return [bx((1.5, h, 4.5, k), "collar0", 1.0, join=("top", "low")), bx((e - 3, h, e, k), "collar1", 1.0, join=("top", "low")), wire("top", (4.5, a), (e - 3, a), join=("collar0", "collar1")), wire("low", (4.5, b), (e - 3, b), join=("collar0", "collar1"))]


GROUNDS.update(Truck=truck, Pipe=pipe)
glyph("VehicleTruck", "a truck, goods on the way", styles=RA)(lambda n: truck(n, True))
for _name, _base, _kind, _say, _styles in (
        ("DesktopToolbox", "DeviceMonitorNoPic", "kit", "tools for a computer", RFA),
        ("AccessibilityCheckmark", "EaseOfAccess", "check", "everybody can use it", RA),
        ("WrenchSettings", "Repair", "gear", "settings of a repair", RA),
        ("PipelineAdd", "Pipe", "plus", "add a pipeline", RFA), ("PipelinePlay", "Pipe", "play", "run the pipeline", RFA)):
    glyph(_name, _say, styles=_styles, offcentre=True)(with_mark(_base, _kind))
