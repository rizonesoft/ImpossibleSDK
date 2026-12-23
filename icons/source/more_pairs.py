"""The second part of the set: symbols of the set with a mark at the lower right, the fifteenth batch."""
from more import marks
from more_grounds import SAY6

SAY15 = {**SAY6, **{h: (g, s) for h, g, s in (
    ("Edit", "Edit", "changes"), ("Microphone", "Microphone", "the microphone"), ("Cube", "Cube", "a cube"),
    ("Diamond", "Diamond", "a diamond"), ("Group", "Group", "a group of things"), ("Scan", "Scan", "a scan"), ("FolderMultiple", "FolderMultiple", "folders"),
    ("CommentMultiple", "CommentMultiple", "comments"), ("PhoneMultiple", "PhoneMultiple", "phones"), ("SlideMultiple", "SlideMultiple", "slides"), ("Dialpad", "Dialpad", "the dial pad"),
    ("BarcodeScanner", "BarcodeScanner", "a bar code reader"), ("CalligraphyPen", "CalligraphyPen", "the calligraphy pen"), ("Sticker", "Sticker2", "a sticker"),
    ("TabDesktopMultiple", "TabDesktopMultiple", "tabs"), ("TableCellCenter", "TableCellCenter", "the middle cell"), ("Desktop", "DeviceMonitorNoPic", "the desktop"))}}

marks((("Desktop", "Sync"), ("Cube", "Link"), ("Edit", "Lock"), ("Diamond", "Dismiss"), ("Group", "Dismiss"), ("Microphone", "Chat"), ("Scan", "Table Text"), ("FolderMultiple", "Checkmark"),
       ("TableCellCenter", "Search"), ("CommentMultiple", "Checkmark"), ("PhoneMultiple", "Settings"), ("SlideMultiple", "ArrowRight Search"), ("Dialpad", "QuestionMark"),
       ("BarcodeScanner", "Add Dismiss"), ("CalligraphyPen", "Error"), ("LayerDiagonal", "Add"), ("Sticker", "Add"), ("TabDesktopMultiple", "Add")), SAY15)
