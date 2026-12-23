"""The second part of the set: marks on symbols that have another name in the second part, the twenty-third batch."""
from more import marks

HEADS = {"TextBulletList": ("BulletedList", "a list"), "Speaker": ("Volume", "the speaker"), "DataUsage": ("DataSense", "the use of data"), "BuildingGovernment": ("Courthouse", "a public office"),
         "TaskList": ("CheckList", "a list of tasks"), "Gauge": ("SpeedHigh", "a gauge"), "LockClosed": ("Lock", "a lock"), "DeveloperBoard": ("CPU", "a board"), "ArrowTrending": ("Market", "a trend"),
         "Accessibility": ("EaseOfAccess", "accessibility"), "PuzzlePiece": ("Puzzle", "an extension"), "BookContacts": ("PhoneBook", "the contacts"),
         "Sidebar": ("DockLeft", "the panel at the side"), "TableAlt": ("Table", "a table")}
marks((("TextBulletList", "Add Checkmark Dismiss Edit"), ("Speaker", "Edit"), ("DataUsage", "Checkmark Edit Sparkle Toolbox"), ("BuildingGovernment", "Search"), ("TaskList", "Add"), ("Gauge", "Add"),
       ("LockClosed", "Key"), ("DeveloperBoard", "Lightning Search"), ("ArrowTrending", "Checkmark"), ("Accessibility", "Error"), ("PuzzlePiece", "Shield"), ("BookContacts", "ArrowDown"),
       ("Sidebar", "Search"), ("TableAlt", "Text")), HEADS)
