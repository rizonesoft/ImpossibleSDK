/* file_step_faults <folder>: each fault of file_test.h at the step by step calls of file.h, through ImpossibleFileTest.
   Prints the line of the first check that fails and exits 1. */
#include <impossible/file.h>
#include <impossible/file_test.h>
#include <impossible/text.h>

#define CHECK(good) do { if (!(good)) return __LINE__; } while (0)

static int faults(const char *a, const char *b) {
    static const im_file_fault_kind failing[] = {IM_FILE_FAULT_WRITE, IM_FILE_FAULT_WRITE_ZERO, IM_FILE_FAULT_DISK_FULL};
    im_file *f = NULL;
    size_t n = 9, length;
    char *data;
    im_file_test_reset();
    CHECK(im_file_open(a, IM_ACCESS_WRITE, 0, IM_OPEN_NEW, 0, &f) == IM_OK);
    for (size_t i = 0; i < 3; i++) { /* the call armed for fails, and the one before it and after it succeed */
        im_file_test_fail_next(failing[i], 1);
        CHECK(im_file_write(f, "ab", 2, &n) == IM_OK && n == 2);
        CHECK(im_file_write(f, "cdef", 4, &n) == IM_FAILED && n == 0);
    }
    CHECK(im_file_test_get_stats().write_calls == 6 && im_file_test_get_stats().disk_full_partial_bytes == 2);
    im_file_test_fail_next(IM_FILE_FAULT_WRITE_SHORT, 0);
    CHECK(im_file_write(f, "ghij", 4, &n) == IM_OK && n == 2);
    im_file_test_fail_next(IM_FILE_FAULT_FLUSH, 1);
    CHECK(im_file_flush(f) == IM_OK && im_file_flush(f) == IM_FAILED && im_file_flush(f) == IM_OK);
    im_file_close(f);
    im_file_test_fail_next(IM_FILE_FAULT_REPLACE, 0);
    CHECK(im_file_move(a, b, 0) == IM_FAILED && im_exists(a) && !im_exists(b));
    CHECK(im_file_move(a, b, 0) == IM_OK && !im_exists(a));
    CHECK(im_file_test_get_stats().flush_calls == 3 && im_file_test_get_stats().replace_calls == 2);
    CHECK(im_read(b, 64, &data, &length) == IM_OK && im_equal(data, "abababcdgh")); /* a full disk took half of its four */
    im_free(data);
    return 0;
}

int im_main(void) {
    int count;
    char **args = im_args(&count);
    if (!args || count != 2) return 104;
    im_text a = {0}, b = {0}, line = {0};
    im_add(&a, args[1]), im_add(&a, "/a"), im_add(&b, args[1]), im_add(&b, "/b");
    int bad = a.failed || b.failed ? 1 : faults(a.data, b.data);
    if (bad) im_add(&line, "line "), im_add_number(&line, (uint64_t)bad, 0), im_print(line.data);
    return bad ? 1 : 0;
}
