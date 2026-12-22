"""The im_icon_id name of each Impossible Symbols drawing: the one rule tools/winui/icons.py and templates.py share."""
import re

# Existing public im_icon_id values, kept at the front of the enum: symbol, identifier, intrinsic size in DIPs.
PINNED_ENUM_SLOTS = [
    ("Clear", "IM_ICON_DISMISS", 16),
    ("CheckMark", "IM_ICON_CHECKMARK", 16),
    ("ChromeMaximize", "IM_ICON_WINDOW_MAXIMIZE", 10),
    ("ChromeRestore", "IM_ICON_WINDOW_RESTORE", 10),
]
_PINNED = {name: enum for name, enum, _ in PINNED_ENUM_SLOTS}


def upper_snake(name: str) -> str:
    s = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", name)
    s = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1_\2", s)
    return "IM_ICON_" + re.sub(r"([A-Za-z])([0-9])", r"\1_\2", s).upper()


def enum_name(name: str) -> str:
    return _PINNED.get(name) or upper_snake(name)
