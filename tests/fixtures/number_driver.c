/* Reads, calculates and writes the numbers that tests/test_number.py sends. Each line is a letter and its values, texts as hex:
   form <decimal> <group> <minus> <0 to 9 with commas> <first group> <other groups>, look <whole> <part> <grouped> <step digits> <step power>,
   read <text>, sum <text>, write <digits> <power>, do <+ - * / c r f> <digits> <power> <digits> <power>. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "host.h"
#include "number.h"

static char text[8192];
static size_t text_len;

static bool unhex(const char *s, char *to, size_t cap) {
    size_t n = 0;
    for (; s && s[0] && s[1] && n + 1u < cap; s += 2) {
        const char pair[3] = {s[0], s[1], 0};
        to[n++] = (char)strtoul(pair, NULL, 16);
    }
    to[n] = 0;
    if (to == text) text_len = n;
    return s && !*s;
}

static void say(im_number v, const im_number_look *look, const im_number_format *format) {
    char buf[IM_NUMBER_TEXT_BYTES];
    const size_t n = im_number_write(v, look, format, buf, sizeof buf);
    printf("%d %lld %d ", v.none, (long long)v.digits, v.power);
    for (size_t i = 0; i < n; i++) printf("%02x", (unsigned char)buf[i]);
    putchar('\n');
}

int main(void) {
    im_number_format format;
    im_number_look look = {0};
    static char line[20000], hex[16384];
    im_number_format_default(&format);
    while (fgets(line, sizeof line, stdin)) {
        im_number v;
        long long a = 0, b = 0;
        int p = 0, q = 0;
        char op = 0;
        hex[0] = 0;
        if (!strncmp(line, "form ", 5)) {
            char d[64], g[64], m[64], all[256], digits[128];
            unsigned one, two;
            if (sscanf(line + 5, "%63s %63s %63s %255s %u %u", d, g, m, all, &one, &two) != 6) return 3;
            (void)unhex(d, format.decimal_sep, sizeof format.decimal_sep);
            (void)unhex(g, format.grouping_sep, sizeof format.grouping_sep);
            (void)unhex(m, format.negative_sign, sizeof format.negative_sign);
            (void)unhex(all, digits, sizeof digits);
            int i = 0;
            for (char *t = strtok(digits, ","); t && i < 10; t = strtok(NULL, ",")) snprintf(format.digits[i++], sizeof format.digits[0], "%s", t);
            format.digit_sub = strcmp(format.digits[0], "0") ? IM_DIGIT_SUB_NATIONAL : IM_DIGIT_SUB_NONE;
            format.primary_group = (uint8_t)one;
            format.secondary_group = (uint8_t)two;
            continue;
        }
        if (!strncmp(line, "look ", 5)) {
            int whole, part, grouped;
            if (sscanf(line + 5, "%d %d %d %lld %d", &whole, &part, &grouped, &a, &p) != 5) return 3;
            look = (im_number_look){(uint8_t)whole, (uint8_t)part, grouped != 0, im_number_make(a, p)};
            continue;
        }
        if (!strncmp(line, "read ", 5) || !strncmp(line, "sum ", 4)) {
            (void)sscanf(strchr(line, ' ') + 1, "%16383s", hex);
            (void)unhex(hex, text, sizeof text);
            if (line[0] == 'r' ? im_number_read(text, text_len, &format, &v) : im_number_calculate(text, text_len, &format, &v)) say(v, &look, &format);
            else puts(v.none ? "refused" : "refused with a value");
        } else if (!strncmp(line, "write ", 6)) {
            if (sscanf(line + 6, "%lld %d", &a, &p) != 2) return 3;
            say(im_number_make(a, p), &look, &format);
        } else if (!strncmp(line, "do ", 3)) {
            if (sscanf(line + 3, "%c %lld %d %lld %d", &op, &a, &p, &b, &q) != 5) return 3;
            const im_number x = im_number_make(a, p), y = im_number_make(b, q);
            if (op == 'c') printf("%d\n", im_number_compare(x, y));
            else if (op == 'f') printf("%d\n", (int)im_number_to_fixed(x));
            else say(op == '+' ? im_number_add(x, y) : op == '-' ? im_number_subtract(x, y) : op == '*' ? im_number_multiply(x, y) :
                     op == '/' ? im_number_divide(x, y) : op == 'x' ? im_number_of_fixed((im_fixed)a) : im_number_round(x, (int)b), &look, &format);
        } else return 3;
        fflush(stdout);
    }
    return 0;
}
