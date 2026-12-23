/* The build gives it the private header, with -include. */
unsigned long planted(void);
unsigned long GetLastError(void);

unsigned long planted(void) {
    return (unsigned long)GetLastError();
}
