#!/usr/bin/env python3
"""Make the kernel of parts/mix/resample.c: a sinc under a Kaiser window, in 2.30 fixed point.

    python3 tools/make_resample.py          writes parts/mix/resample_data.c and .h
    python3 tools/make_resample.py --check  exits 1 when they are not what it would write

The kernel lets everything through to 0.8 of half the slower rate and nothing, to minus 100 dB, from that half on.
It is symmetric, so one side is kept.
"""
import argparse
import math
import sys
from pathlib import Path

FOLDER = Path(__file__).resolve().parents[1] / "parts/mix"
ZEROS, STEPS, CUT, BETA = 32, 512, 0.9, 10.06


def bessel(x):
    total = term = 1.0
    k = 1
    while term > total * 1e-18:
        term *= (x / 2 / k) ** 2
        total += term
        k += 1
    return total


def table():
    values = []
    for i in range(ZEROS * STEPS + 1):
        x = i / STEPS
        sinc = CUT if i == 0 else math.sin(math.pi * CUT * x) / (math.pi * x)
        values.append(round(sinc * bessel(BETA * math.sqrt(1 - (x / ZEROS) ** 2)) / bessel(BETA) * 2 ** 30))
    values[-1] = 0
    return values


def files():
    values = table()
    head = "/* Made by tools/make_resample.py. */\n"
    lines = [", ".join(map(str, values[i:i + 10])) for i in range(0, len(values), 10)]
    return {
        "resample_data.h": head + "#pragma once\n#include \"mix.h\"\n\n"
        f"/* The places between two zeros of the kernel. */\n#define IM_RESAMPLE_STEPS {STEPS}u\n\n"
        f"/* The places from its middle to its end, where it is 0. */\n#define IM_RESAMPLE_SIZE {ZEROS * STEPS}u\n\n"
        "#ifdef __cplusplus\nextern \"C\" {\n#endif\n\n"
        "/* One side of the kernel in 2.30 fixed point, from its middle on. */\n"
        "extern const int32_t im_resample_table[IM_RESAMPLE_SIZE+1];\n\n"
        "#ifdef __cplusplus\n}\n#endif\n",
        "resample_data.c": head + "#include \"resample_data.h\"\n\n"
        "const int32_t im_resample_table[IM_RESAMPLE_SIZE+1] = {\n    " + ",\n    ".join(lines) + "\n};\n",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true")
    check = parser.parse_args().check
    wrong = []
    for name, text in files().items():
        path = FOLDER / name
        if check:
            if not path.is_file() or path.read_text(encoding="utf-8") != text:
                wrong.append(name)
        else:
            path.write_text(text, encoding="utf-8", newline="\n")
    if wrong:
        print("not as made by tools/make_resample.py: " + ", ".join(wrong))
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
