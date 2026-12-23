/* A source of the gpu part outside the Windows half of it, parts/gpu/planted.c in the copy of the SDK. */
unsigned long planted(void);
extern unsigned long last_error(void) __asm__("im$GetLastError");

unsigned long planted(void) {
    return last_error();
}
