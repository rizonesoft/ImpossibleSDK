"""The second part of the set: what is off, the seventeenth batch. The symbols are struck through as those of more_struck.py."""
import glyphs2
from more import MORE, glyph
from more_struck import off

OFF = (("Open", "OpenInNewWindow", "opening in a new window"), ("Wifi", "Wifi", "the wireless network"),
       ("ImageMultiple", "PhotoCollection", "the pictures"), ("MicPulse", "MicrophoneListening", "listening"), ("DrinkBottle", "DrinkBottle", "bottles"),
       ("EyeTracking", "EyeTracking", "following the eyes"), ("RectangleLandscape", "RectangleLandscape", "the wide frame"))

for _head, _base, _what in OFF:
    _styles = {**glyphs2.GLYPHS, **MORE}[_base]["styles"]
    glyph(_head + "Off", f"{_what}: off", styles=("regular", "filled", "accent") if "filled" in _styles else ("regular", "accent"), offcentre=True)(off(_base))
