"""The second part of the set: symbols that take a mark which both exist, the forty-third batch."""
from more import glyph, with_mark
from more_arrows import RA, RFA

for _name, _base, _kind, _say, _styles in (
        ("AgentsAdd", "Agents", "plus", "add an agent", RA),
        ("AgentsPerson", "Agents", "person", "an agent that works for a person", RA),
        ("AgentsSync", "Agents", "sync", "agents that stay the same everywhere", RFA),
        ("CursorProhibited", "Cursor", "ban", "you cannot point here", RFA),
        ("DeskCheckmark", "Desk", "check", "a desk that is yours", RA),
        ("PuzzleCube", "Puzzle", "cube", "a part that is a thing of its own", RFA),
        ("CircleHintCursor", "CircleHint", "cursor", "point at the place", RA),
        ("CodeTextEdit", "CodeText", "pencil", "change code and text", RA)):
    glyph(_name, _say, styles=_styles, offcentre=True)(with_mark(_base, _kind))
