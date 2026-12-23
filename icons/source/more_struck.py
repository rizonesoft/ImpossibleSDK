"""The second part of the set: what is off, a symbol struck through by a line from corner to corner."""
import glyphs2
from more import MORE, glyph

# ---------------------------------------------------------------- batch 6: off
OFF = (("Tag", "Tag", "tags"), ("Link", "Link", "links"), ("Comment", "Comment", "comments"), ("Location", "MapPin", "the location"),
       ("Heart", "Heart", "the favourite mark"), ("Flag", "Flag", "the flag"), ("Circle", "CircleRing", "the circle"), ("Desktop", "DeviceMonitorNoPic", "the computer"),
       ("Laptop", "DeviceLaptopNoPic", "the laptop"), ("Timer", "Stopwatch", "the timer"), ("Video", "Video", "video"), ("Pause", "Pause", "the pause"), ("Edit", "Edit", "editing"),
       ("Beaker", "Beaker", "experiments"), ("Briefcase", "Work", "work"), ("Dialpad", "Dialpad", "the keypad"), ("Eyedropper", "Eyedropper", "the colour picker"),
       ("Filmstrip", "Movies", "film"), ("Router", "GatewayRouter", "the router"), ("USB", "USB", "USB"), ("WindowMultiple", "ChromeRestore", "more windows"),
       ("TooltipQuote", "ToolTip", "the tip"))
CRUMBS = {"Link": ("bar",), "MicrophoneListening": ("wave1",)}      # what the line would leave a crumb of


def off(base):
    """The symbol itself, struck through: not its drawing for marks, which leaves room at the lower right."""
    def draw(n):
        parts = [glyphs2.copy_part(p) for p in (MORE[base]["raw"](n) if base in MORE else glyphs2.GLYPHS[base]["raw"](n))]
        parts = [p for p in parts if p.name not in CRUMBS.get(base, ())]
        for p in parts:
            p.acc = False
        return glyphs2.struck(parts, n)
    return draw


for _head, _base, _what in OFF:
    _styles = {**glyphs2.GLYPHS, **MORE}[_base]["styles"]
    glyph(_head + "Off", f"{_what}: off", styles=("regular", "filled", "accent") if "filled" in _styles else ("regular", "accent"), offcentre=True)(off(_base))
