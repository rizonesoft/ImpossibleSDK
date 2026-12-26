"""ui/number.c against what a real WinUI NumberBox read, calculated and wrote, and against exact decimal arithmetic."""
import json
import pathlib
import random
import sys
import tempfile
import unittest
from decimal import ROUND_FLOOR, Context, Decimal, localcontext

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "tests"), str(ROOT / "tools")]
import private_desktop
from test_control_scroll_view import built

TRACE = {case["name"]: case for case in json.loads((ROOT / "reference/number_trace.json").read_text(encoding="utf-8"))["cases"]}


def digits(zero):
    return ",".join(chr(zero + n) for n in range(10))


# The separators, digits and groups of Windows for the languages of the recording.
FORMS = {
    "en-US": (".", ",", "-", digits(0x30), 3, 3), "de-DE": (",", ".", "-", digits(0x30), 3, 3), "fr-FR": (",", "\u202f", "-", digits(0x30), 3, 3),
    "sv-SE": (",", "\xa0", "-", digits(0x30), 3, 3), "en-ZA": (",", "\xa0", "-", digits(0x30), 3, 3), "de-CH": (".", "\u2019", "-", digits(0x30), 3, 3),
    "fa-IR": ("/", "\u066c", "-", digits(0x6f0), 3, 3), "hi-IN": (".", ",", "-", digits(0x30), 3, 2), "ar-EG": ("\u066b", "\u066c", "-", digits(0x660), 3, 3),
}
LOOKS = {"": (0, 0, 0, 0, 0), "grouped": (1, 0, 1, 0, 0), "2": (1, 2, 1, 0, 0), "3 whole": (3, 1, 0, 0, 0), "0.25": (1, 2, 0, 25, -2), "5": (1, 0, 0, 5, 0)}
# What a real one does otherwise, and why this does not: it goes on with no number or with infinity where nothing sensible was typed, and
# its numbers are binary. A power that is no whole number has no exact value.
OTHERWISE = {"NaN", "\u221e", "2^0.5", "10^400"}
# A double has some 16 digits, a number here has 18. The value of a long one and its text, there and here.
LONG = {"123456789012345678901234567890": (Decimal("1.2345678901234568E+29"), Decimal("123456789012345679e12"), "123456789000000010000000000000", "123456789000000000000000000000")}
# In Persian a real one refuses these; here they are read as in Arabic, whose digits are typed in the same ways. Its own minus stands behind
# the number, which im_host does not tell: here it stands in front.
PERSIAN = {"1.5": "1.5", "1,234.5": "1234.5", "\u0661\u066b\u0665": "1.5", "-5": "-5"}


def otherwise(case, step, typed):
    """The number and the text that are wanted in place of a real one's: (None, None) where it is refused. None where all is the same."""
    if typed in OTHERWISE:
        return None, None
    if typed in LONG:
        return LONG[typed][1::2]
    if case.endswith("fa-IR"):
        if step["what"] == "Enter" and typed in PERSIAN:
            value = Decimal(PERSIAN[typed])
            return value, "".join(chr(0x6f0 + int(c)) if c.isdigit() else {".": "/", "-": "-", ",": "\u066c"}[c] for c in f"{value:,}")
        if step["text"].endswith("-"):
            return Decimal(typed), "-" + step["text"][:-1]
    return None


class Numbers:
    def __init__(self, exe):
        self.exe, self.lines = exe, []

    def form(self, name):
        point, group, minus, ten, one, two = FORMS[name]
        self.lines.append(" ".join(["form", *(t.encode().hex() for t in (point, group, minus, ten)), str(one), str(two)]))

    def look(self, *look):
        self.lines.append("look " + " ".join(map(str, look)))

    def ask(self, word, *values):
        self.lines.append(" ".join([word, *(v.encode().hex() if word in ("read", "sum") else str(v) for v in values)]))

    def answers(self):
        done = private_desktop.run([str(self.exe)], input="".join(line + "\n" for line in self.lines), capture_output=True, text=True, timeout=300)
        assert done.returncode == 0, f"the driver ended with {done.returncode}"
        self.lines = []
        return [self.answer(line) for line in done.stdout.splitlines()]

    @staticmethod
    def answer(line):
        """None for what is refused, else its value, or None, and its text."""
        if line.startswith("refused"):
            assert line == "refused", line
            return None
        none, value, power, text = line.split(" ")
        return (None if none == "1" else Decimal(value).scaleb(int(power))), bytes.fromhex(text).decode()


def parts(value):
    sign, number, power = Decimal(value).as_tuple()
    return int("".join(map(str, number))) * (-1 if sign else 1), power


class Number(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.exe = built("number_driver", folder.name)

    def test_what_a_real_one_reads_calculates_and_writes(self):
        for name, case in TRACE.items():
            first, _, rest = name.partition(" ")
            if first not in ("reads", "sums", "sums_off", "writes"):
                continue
            language, _, look = rest.partition(" ")
            numbers, real = Numbers(self.exe), []
            numbers.form(language or "en-US")
            numbers.look(*LOOKS[look or ("" if not language or language == "en-US" else "2" if language == "de-DE" else "grouped")])
            for step in case["steps"][2:]:
                if step["what"] == "Enter":
                    typed = step["more"]["typed"]
                    if not typed.strip():  # the control's own answer to an empty box
                        continue
                    numbers.ask("sum" if first == "sums" else "read", typed)
                    real.append((typed, step))
                elif first == "writes":
                    value = step["what"].removeprefix("value ")
                    numbers.ask("write", *parts(value))
                    real.append((value, step))
            answers = numbers.answers()
            self.assertEqual(len(answers), len(real))
            for (typed, step), answer in zip(real, answers):
                with self.subTest(case=name, typed=typed):
                    wanted = otherwise(name, step, typed)
                    if wanted:
                        self.assertNotEqual((step["value"], step["text"]), wanted)
                        self.assertEqual(answer or (None, None), wanted)
                    elif answer is None:
                        self.assertEqual(step["value"], "42")  # it kept what it had
                    elif step["value"] is None:
                        self.assertEqual(answer, (None, ""))
                    else:
                        self.assertLessEqual(abs(Decimal(step["value"]) - answer[0]), max(abs(answer[0]) * Decimal("1e-13"), Decimal("1e-15")))
                        self.assertEqual(answer[1], step["text"])

    def test_sums_are_exact_and_a_malformed_one_is_refused(self):
        numbers = Numbers(self.exe)
        right = {"2+3*4": "14", "0.1+0.2": "0.3", "100-99.9": "0.1", "1/8": "0.125", "2^10": "1024", "2^-2": "0.25", "1.1^2": "1.21", "(1+2)*(3+4)": "21",
                 "999999999999999999+0": "999999999999999999", "0.1*0.1*0.1": "0.001", "1/3*3": "0.999999999999999999", "(-1)^1000000000001": "-1",
                 "1^999999999999": "1", "0^5": "0", "0^0": "1", "10^39": "1e39", "-1/8": "-0.125", "10^-40": "1e-40", "10^-41": "0", "(1/4)^-2": "16", "0.1^-39": "1e39", "0.01^20": "1e-40",
                  "7/7/7*49": "6.99999999999999999"}
        wrong = ["2++3", "2+", "(", ")", "()", "2)", "((2)", "2 2", "", "+", "a", "2+a", "10^40", "10^39*10", "0^-1", "2^0.5", "1.2.3", "1,00", "--2", "2^99999",
                 "(" * 65 + "1" + ")" * 65, "2=", "\0", "\u00a02", "\xff"]
        for text in [*right, *wrong]:
            numbers.ask("sum", text)
        answers = numbers.answers()
        for text, answer in zip(right, answers):
            with self.subTest(text=text):
                self.assertEqual(answer[0], Decimal(right[text]))
        for text, answer in zip(wrong, answers[len(right):]):
            with self.subTest(text=text):
                self.assertIsNone(answer)

    def test_a_separator_that_is_also_a_sign(self):
        """Persian writes a half as 0/5, and what is written has to be read back."""
        numbers = Numbers(self.exe)
        numbers.form("fa-IR")
        asked = {"\u06f0/\u06f5": "0.5", "0/5": "0.5", "-0/5": "-0.5", "1/5*2": "3", "/5+1": "1.5", "6 / 3": "2", "6/(3)": "2", "(6)/3": "2", "1/5 / 0/5": "3", "2^-1/1": None, "6/": None}
        for text in asked:
            numbers.ask("sum", text)
        for (text, want), answer in zip(asked.items(), numbers.answers(), strict=True):
            with self.subTest(text=text):
                self.assertEqual(answer and answer[0], want and Decimal(want))

    def test_the_largest_numbers_are_written_and_too_large_ones_are_none(self):
        numbers = Numbers(self.exe)
        numbers.ask("write", 999999999999999999, 22), numbers.ask("write", -999999999999999999, 22)
        for digits, power in ((10, 2 ** 31 - 1), (1, 40), (-1, 2 ** 31 - 1), (999999999999999999, 23)):
            numbers.ask("write", digits, power)
        numbers.ask("write", 9223372036854775807, -2 ** 31)
        numbers.look(0, 2, 0, 25, -2)
        numbers.ask("write", 1, 39)
        most = "9" * 10 + "0" * 30
        self.assertEqual([text for _, text in numbers.answers()], [most, "-" + most, "", "", "", "", "0", "1" + "0" * 39 + ".00"])

    def test_arithmetic_is_that_of_decimal(self):
        chance = random.Random(7)
        numbers, asked = Numbers(self.exe), []
        for _ in range(6000):
            a, b = (chance.choice((1, -1)) * chance.randrange(10 ** chance.randrange(1, 19)) for _ in range(2))
            p, q = (chance.randrange(-18, 12) for _ in range(2))
            op = chance.choice("+-*/crfx")
            if op == "r":
                b, q = chance.randrange(1, 19), 0
            if op == "x":
                a, p = chance.randrange(-2 ** 31, 2 ** 31), 0
            numbers.ask("do", op, a, p, b, q)
            asked.append((op, a, p, b, q))
        done = private_desktop.run([str(self.exe)], input="".join(line + "\n" for line in numbers.lines), capture_output=True, text=True, timeout=300)
        self.assertEqual(done.returncode, 0)
        with localcontext(Context(prec=200)):
            for (op, a, p, b, q), line in zip(asked, done.stdout.splitlines(), strict=True):
                x, y = Decimal(a).scaleb(p), Decimal(b).scaleb(q)
                with self.subTest(op=op, x=x, y=y):
                    if op == "c":
                        self.assertEqual(int(line), (x > y) - (x < y))
                        continue
                    if op == "f":
                        want = min(max(x * 65536, Decimal(-2 ** 31)), Decimal(2 ** 31 - 1))
                        self.assertLessEqual(abs(int(line) - want), Decimal("0.5"))
                        continue
                    got = Numbers.answer(line)[0]
                    if op == "/" and not y:
                        self.assertIsNone(got)
                        continue
                    want = {"+": lambda: x + y, "-": lambda: x - y, "*": lambda: x * y, "/": lambda: x / y, "x": lambda: Decimal(a) / 65536, "r": lambda: x}[op]()
                    keep = b if op == "r" else 18
                    step = Decimal(1).scaleb(max(want.adjusted() - keep + 1, -40)) if want else Decimal(1)
                    if abs(want) >= Decimal("1e40"):
                        self.assertIsNone(got)
                    elif abs(want) < Decimal("1e-40"):
                        self.assertEqual(got, 0)
                    elif op == "r":
                        self.assertEqual(got, ((x / step + Decimal("0.5")).to_integral_value(ROUND_FLOOR)) * step)
                    else:
                        self.assertLessEqual(abs(got - want), step * Decimal("0.55"))  # the smallest ones are rounded twice

    def test_a_long_text_and_a_short_buffer_do_no_harm(self):
        numbers = Numbers(self.exe)
        for text in ("9" * 40, "9" * 41, "0" * 3000 + "7", "0." + "0" * 60 + "1", "1" * 25, "-" + "0" * 9, "," * 9, "1,", ",1", "1,234,", "1,234.5,6", "0,001", "1,234,567"):
            numbers.ask("read", text)
        got = [a and a[0] for a in numbers.answers()]
        self.assertEqual(got, [None, None, Decimal(7), Decimal(0), Decimal("111111111111111111e7"), Decimal(0), None, None, None, None, None, Decimal(1), Decimal(1234567)])


if __name__ == "__main__":
    unittest.main()
