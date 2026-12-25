"""parts/calendar against what Windows answered (tests/data/calendars.json, by tools/calendars.py)."""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import calendars
import private_desktop

NAMES = list(calendars.CALENDARS)
GREGORIAN, JULIAN, JAPANESE, KOREAN, TAIWAN, THAI, HEBREW, HIJRI, UM_AL_QURA, PERSIAN, CHINESE = range(11)
# Here Windows.Globalization.Calendar is wrong: it begins the Chinese years 1985 and 2015 a month early, on the 13th month of the year
# before, and then has a month 13 without a length in a year that has 12. Chinese New Year was on 1985-02-20 and on 2015-02-19.
WRONG = (range(5499, 5883), range(16456, 16840))


def lines(record, key):
    return [[int(n) if n.lstrip("-").isdigit() else n for n in one.split(",")] for one in record[key].split()]


class Calendars(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.record = json.loads(calendars.RECORD.read_text(encoding="utf-8"))["calendars"]
        cc = os.environ.get("CC") or shutil.which("cc") or shutil.which("clang") or shutil.which("gcc")
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.exe = pathlib.Path(folder.name) / ("driver.exe" if os.name == "nt" else "driver")
        done = subprocess.run([cc, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", "-I", ROOT / "parts/calendar", ROOT / "tests/fixtures/calendar_driver.c",
                               ROOT / "parts/calendar/calendar.c", "-o", cls.exe], capture_output=True, text=True, timeout=300)
        if done.returncode:
            raise AssertionError(done.stderr[-3000:])

    def ask(self, questions):
        """The answers to all of these at once."""
        text = "".join(f"{what} {' '.join(map(str, (numbers + (0, 0, 0, 0, 0))[:5]))}\n" for what, *numbers in questions for numbers in [tuple(numbers)])
        said = private_desktop.run([self.exe], input=text, capture_output=True, text=True, timeout=300)
        self.assertEqual(said.returncode, 0, said.stderr)
        answers = said.stdout.splitlines()
        self.assertEqual(len(answers), len(questions))
        return answers

    def test_the_tables_are_those_of_the_record(self):
        self.assertEqual(calendars.main(["check"]), 0)

    def test_dates_are_those_of_windows(self):
        for c, name in enumerate(NAMES):
            with self.subTest(name):
                days = [day for day in lines(self.record[name], "days") if c != CHINESE or not any(day[0] in span for span in WRONG)]
                self.assertGreater(len(days), 980)
                for want, got in zip(days, self.ask([("d", c, day[0]) for day in days])):
                    got = list(map(int, got.split(",")))
                    self.assertEqual((got[:4], got[5]), (want[1:], want[0]))

    def test_months_are_those_of_windows(self):
        for c, name in enumerate(NAMES[:-1]):
            with self.subTest(name):
                months = lines(self.record[name], "months")
                firsts = [int(a.split(",")[6]) for a in self.ask([("d", c, m[3]) for m in months])]
                self.assertEqual(firsts, list(range(firsts[0], firsts[0] + len(months))))  # each month is the next one, leap months and eras too
                for m, got in zip(months, self.ask([("s", c, 1, n) for n in firsts])):
                    self.assertEqual(list(map(int, got.split(",")))[:6], [m[3], m[3] + m[5] - m[4], m[0], m[1], m[2], m[4]])
        months = []
        for year, day, leap, lengths in ((int(y), int(d), int(p), n) for y, d, p, n in (one.split(",") for one in self.record["ChineseLunarCalendar"]["lunar"].split())):
            for at, long in enumerate(lengths, 1):
                months.append([day, day + 28 + int(long), 77 + (year - 1864) // 60, (year - 1864) % 60 + 1, at, 1, int(at == leap)])
                day += 29 + int(long)
        self.assertEqual([list(map(int, got.split(","))) for got in self.ask([("s", CHINESE, 1, n) for n in range(len(months))])], months)
        self.assertEqual((sum(m[6] for m in months), len(months)), (73, 200 * 12 + 73))

    def test_steps_are_those_of_windows(self):
        for c, name in enumerate(NAMES):
            with self.subTest(name):
                adds = [a for a in lines(self.record[name], "adds") if c != CHINESE or not any(isinstance(d, int) and d in span for d in (a[0], a[3]) for span in WRONG)]
                self.assertGreater(len(adds), 190)
                first, last = calendars.CALENDARS[name]
                for (day, unit, count, want), got in zip(adds, self.ask([("a", c, 1 if a[1] == "m" else 2, a[0], a[2]) for a in adds])):
                    if want == "" or not first <= want <= last:
                        want = "no"
                    self.assertEqual(got, str(want), (day, unit, count))

    def test_every_day_follows_the_one_before(self):
        walks = self.ask([("w", c) for c in range(len(NAMES))])
        for c, name in enumerate(NAMES):
            with self.subTest(name):
                bad, months, years = walks[c].split(",")
                self.assertEqual(bad, "0")
                edge = self.ask([("s", c, unit, n) for unit, count in ((1, int(months)), (2, int(years))) for n in (0, count - 1, count, -1)])
                first, last = calendars.CALENDARS[name]
                for at in (0, 4):
                    self.assertEqual((edge[at].split(",")[0], edge[at + 1].split(",")[1], edge[at + 2:at + 4]), (str(first), str(last), ["no", "no"]))

    def test_what_a_calendar_does_not_have(self):
        for c, name in enumerate(NAMES):
            first, last = calendars.CALENDARS[name]
            self.assertEqual(self.ask([("r", c), ("d", c, first - 1), ("d", c, last + 1), ("d", c, -2**31), ("d", c, 2**31 - 1), ("a", c, 1, last, 1), ("a", c, 2, first, -1),
                                       ("a", c, 0, last, 1), ("a", c, 0, first, 2**31 - 1), ("a", c, 1, first, -2**31), ("s", c, 3, 0)]),
                             [f"{first},{last}", *["no,-1"] * 4, *["no"] * 6], name)
        self.assertEqual(self.ask([("r", 11), ("r", -1), ("d", 11, 0), ("d", -1, 0), ("s", 11, 1, 0), ("n", 11, 1, 1, 1, 1)]), ["no", "no", "no,-1", "no,-1", "no", "no"])
        for c, date, want in ((GREGORIAN, (1, 2026, 2, 30), None), (GREGORIAN, (1, 2026, 2, 29), None), (GREGORIAN, (1, 2028, 2, 29), 21243), (GREGORIAN, (1, 1900, 2, 29), None),
                              (JULIAN, (1, 1900, 2, 29), -25496), (GREGORIAN, (1, 2026, 13, 1), None), (GREGORIAN, (1, 2026, 0, 1), None), (GREGORIAN, (1, 2026, 1, 0), None),
                              (GREGORIAN, (2, 2026, 1, 1), None), (GREGORIAN, (1, 1600, 12, 31), None), (GREGORIAN, (1, 10000, 1, 1), None), (GREGORIAN, (1, -2**31, 1, 1), None),
                              (GREGORIAN, (1, 2**31 - 1, 1, 1), None), (JAPANESE, (3, 64, 1, 7), 6946), (JAPANESE, (3, 64, 1, 8), None), (JAPANESE, (4, 1, 1, 7), None),
                              (JAPANESE, (4, 1, 1, 8), 6947), (JAPANESE, (4, 31, 4, 30), 18016), (JAPANESE, (5, 1, 4, 30), None), (JAPANESE, (5, 1, 5, 1), 18017),
                              (THAI, (1, 2483, 2, 1), None), (THAI, (1, 2483, 4, 1), -10867), (THAI, (1, 2482, 2, 29), -10899), (THAI, (1, 2484, 1, 1), -10592),
                              (HEBREW, (1, 5784, 13, 29), 19998), (HEBREW, (1, 5785, 13, 1), None), (HEBREW, (1, 5784, 6, 30), 19792), (UM_AL_QURA, (1, 1501, 1, 1), None),
                              (UM_AL_QURA, (1, 1317, 1, 1), None), (PERSIAN, (1, 1403, 12, 30), 20167), (PERSIAN, (1, 1404, 12, 30), None), (PERSIAN, (1, 9379, 1, 1), None),
                              (CHINESE, (79, 37, 13, 1), 18640), (CHINESE, (79, 38, 13, 1), None), (CHINESE, (79, 61, 1, 1), None), (CHINESE, (80, 58, 1, 1), None),
                              (CHINESE, (77, 37, 1, 1), None), (CHINESE, (2**31 - 1, 1, 1, 1), None), (CHINESE, (79, 2, 1, 1), 5529)):
            with self.subTest(NAMES[c], date=date):
                self.assertEqual(self.ask([("n", c, *date)]), [str(want) if want is not None else "no"])

    def test_the_day_of_the_week(self):
        self.assertEqual([a.split(",")[8] for a in self.ask([("d", GREGORIAN, day) for day in (0, 3, -4, -1, 20812, -134774, 2932896)])], ["4", "0", "0", "3", "5", "1", "5"])


if __name__ == "__main__":
    unittest.main()
