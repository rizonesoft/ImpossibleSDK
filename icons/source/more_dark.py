"""The second part of the set: more of what is off, the fifty-third batch. The symbols are struck through as those of more_struck.py."""
import glyphs2
from more import MORE, glyph
from more_struck import off

OFF = (("CodeText", "CodeText", "code in text"),)
for _head, _base, _what in OFF:
    _styles = {**glyphs2.GLYPHS, **MORE}[_base]["styles"]
    glyph(_head + "Off", f"{_what}: off", styles=("regular", "filled", "accent") if "filled" in _styles else ("regular", "accent"), offcentre=True)(off(_base))
