"""The second part of the set: symbols that take a mark of the set, the forty-sixth batch."""
from more import glyph, with_mark
from more_arrows import RA

for _name, _base, _kind, _say in (
        ("DocumentMultipleSync", "DocumentMultiple", "sync", "documents kept the same"),
        ("SeatAdd", "Seat", "plus", "one more seat"),
        ("DeskSparkle", "Desk", "sparkle", "a desk with the assistant"),
        ("MentionArrowDown", "Accounts", "down", "go to the next mention")):
    glyph(_name, _say, styles=RA, offcentre=True)(with_mark(_base, _kind))
