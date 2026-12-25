"""parts/calendar against what Windows answered (tests/data/calendars.json, by tools/calendars.py)."""
import datetime
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unicodedata
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import calendars
import private_desktop

BUILD = pathlib.Path(os.environ.get("IMPOSSIBLE_BUILD") or ROOT / "build" / ("windows" if os.name == "nt" else "linux"))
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
                              *((c, (0, *date), day) for c, date, day in ((GREGORIAN, (2028, 2, 29), 21243), (THAI, (2483, 4, 1), -10867), (HEBREW, (5784, 13, 29), 19998))),  # the only era
                              (JAPANESE, (0, 5, 1, 1), None), (CHINESE, (0, 37, 12, 1), None), (GREGORIAN, (-1, 2028, 2, 29), None), (JULIAN, (1, 1900, 2, 29), -25496), (GREGORIAN, (1, 2026, 13, 1), None), (GREGORIAN, (1, 2026, 0, 1), None), (GREGORIAN, (1, 2026, 1, 0), None),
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


@unittest.skipUnless(os.name == "nt" or private_desktop._is_wsl(), "the names come from Windows")
class Names(unittest.TestCase):
    """src/calendar.c and ui/calendar_text.c against the words of Windows.Globalization, which WinUI's own CalendarView shows."""
    def setUp(self):
        self.exe = BUILD / "test" / "test-calendar-names.exe"
        self.assertTrue(self.exe.is_file(), f"{self.exe} is not built")

    def ask(self, questions, kernel=()):
        """[(first line, its words, the names, the words of each day)] for each (locale, calendar, days)."""
        lines = [*kernel, *("\t".join(["R", locale, str(calendar), *map(str, days)]) for locale, calendar, days in questions)]
        with tempfile.TemporaryDirectory(prefix="names-", dir=ROOT / "build") as folder:
            path = pathlib.Path(folder) / "ask.txt"
            path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
            done = private_desktop.run([self.exe, os.path.relpath(path, ROOT).replace("/", "\\")], capture_output=True, timeout=300, cwd=str(ROOT))
        self.assertEqual(done.returncode, 0, done.stderr)
        found = []
        for line in done.stdout.decode("utf-8").splitlines():
            kind, *words = line.split("\t")
            if kind == "R":
                found.append([words, None, []])
            elif kind == "N":
                found[-1][1] = words
            else:
                found[-1][2].append(words)
        self.assertEqual(len(found), len(questions))
        return found

    def fits(self, said, kernel=()):
        """Every name, number, header and date is the one that WinUI shows."""
        questions = [(one["locale"], NAMES.index(one["calendar"]), [m[0] for m in one["months"]]) for one in said]
        for one, (head, names, days) in zip(said, self.ask(questions, kernel)):
            with self.subTest(locale=one["locale"], calendar=one["calendar"]):
                self.assertEqual((head[0], int(head[1])), ("yes", NAMES.index(one["calendar"])))
                self.assertEqual(head[-1], "rtl" if unicodedata.bidirectional(one["full"][0][0]) in ("R", "AL") else "ltr")
                self.assertEqual(names[42:49], one["weekdays"])
                self.assertEqual(names[49:56], one["full"])
                self.assertEqual([day[:6] for day in days], [[m[1], m[2], m[3], m[4], m[5], m[6]] for m in one["months"]])
        for one, (head, _, _) in zip(said, self.ask([(one["locale"], -1, []) for one in said], kernel)):
            self.assertEqual((one["locale"], NAMES[int(head[1])]), (one["locale"], one["own"]))

    def test_names_are_those_of_winui_in_forty_languages(self):
        record = json.loads(calendars.NAMES.read_text(encoding="utf-8"))
        self.assertGreaterEqual(len({one["locale"] for one in record["winui"]}), 40)
        self.fits(record["winui"], record["kernel"])

    def test_names_are_those_of_winui_on_this_computer(self):
        """The same comparison with the language data of the Windows that runs the test, which may be newer than the record."""
        if os.name != "nt" and not shutil.which("powershell.exe"):
            self.skipTest("asks Windows")
        self.fits(calendars.names()["winui"])

    def test_a_name_that_windows_does_not_tell_stays_english_alone(self):
        record = json.loads(calendars.NAMES.read_text(encoding="utf-8"))
        german = [line.split("\t") for line in record["kernel"] if line.startswith("K\tde-DE\t")]
        next(line for line in german if line[2] == "1006")[3] = "yyyy, MMMM"  # the German order is the English one
        whole = self.ask([("de-DE", GREGORIAN, [20517])], ["\t".join(line) for line in german])[0]
        self.assertEqual(whole[2], [["5", "März", "Mrz", "2026", "2026, März", "5. März 2026"]])
        english = self.ask([("de-DE", GREGORIAN, [20517])], ["K\tde-DE\t100c\t0"])[0]
        self.assertEqual((english[0][0], english[2]), ("yes", [["5", "March", "Mar", "2026", "March 2026", "March 5, 2026"]]))
        for what in (0x38, 0x4F, 0x66, 0x2A, 0x1006, 0x20):  # one of each kind: whatever is taken away, only that name is another one
            left = ["\t".join(line) for line in german if int(line[2], 16) & 0xFFFFFFF != what]
            names, told = self.ask([("de-DE", GREGORIAN, [])], left)[0][1], self.told_by(what)
            self.assertEqual([i for i in range(63) if names[i] != whole[1][i]], told, hex(what))
            self.assertEqual([names[i] for i in told], [english[1][i] for i in told])

    @staticmethod
    def told_by(what):
        """The names that one answer of the kernel gives, by the number of the question."""
        return ([what - 0x38, what - 0x38 + 14] if 0x38 <= what < 0x44 else [what - 0x44 + 28] if 0x44 <= what < 0x50 else [42 + (what - 0x5F) % 7] if 0x60 <= what < 0x67
                else [49 + (what - 0x29) % 7] if 0x2A <= what < 0x31 else [61] if what == 0x1006 else [62] if what == 0x20 else [])

    def test_a_name_of_eighty_letters_fits_and_a_longer_one_is_not_cut(self):
        kernel = ["K\txx\t100c\t0", "K\txx\t38\t" + "\u0e01" * 80, "K\txx\t39\t" + "\U0001f600" * 80, "K\txx\t3a\t" + "x" * 254, "K\txx\t3b\t" + "\u0e01" * 107]
        names = self.ask([("xx", GREGORIAN, [])], kernel)[0][1]
        self.assertEqual(names[:4], ["\u0e01" * 80, "\U0001f600" * 80, "x" * 254, "April"])

    def test_a_language_that_windows_does_not_know_is_refused_in_english(self):
        for kernel in ([], ["K\txx\t38\tone"]):  # Windows itself, and a kernel that does not say when a week begins
            (head, names, _), = self.ask([("no such language", GREGORIAN, [])], kernel)
            self.assertEqual((head[0], names[0], names[42]), ("no", "January", "Su"))
        (head, names, _), = self.ask([("en-US", 11, [])])
        self.assertEqual((head[0], names[0]), ("no", "January"))
        (head, names, _), = self.ask([("", -1, [])])  # the user's own
        self.assertEqual(head[0], "yes")

    def test_a_chinese_month_is_counted_as_people_do(self):
        """WinUI's formatter writes nothing for this calendar. Months have their number without the leap month, a leap month has that of the one before it."""
        def day(*date):
            return (datetime.date(*date) - datetime.date(1970, 1, 1)).days
        days = [day(2025, 1, 28), day(2025, 1, 29), day(2025, 6, 25), day(2025, 7, 25), day(2025, 8, 23), day(2026, 2, 17)]
        want = [("29", "12月", "甲辰", "甲辰年12月29日"), ("1", "1月", "乙巳", "乙巳年1月1日"), ("1", "6月", "乙巳", "乙巳年6月1日"), ("1", "闰6月", "乙巳", "乙巳年闰6月1日"),
                ("1", "7月", "乙巳", "乙巳年7月1日"), ("1", "1月", "丙午", "丙午年1月1日")]
        for _, _, said in self.ask([("en-US", CHINESE, days), ("zh-CN", CHINESE, days)]):
            self.assertEqual([(d[0], d[1], d[3], d[5]) for d in said], want)


if __name__ == "__main__":
    unittest.main()
