/* The source of a portable part, parts/planted in the copy of the SDK, that knows the private name of a function. */
unsigned long planted(void);
extern unsigned long last_error(void) __asm__("im$GetLastError");

unsigned long planted(void) {
    return last_error();
}
