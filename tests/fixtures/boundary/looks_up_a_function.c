/* Asks Windows for a function by its name, which would open every other one. */
unsigned long planted(void);
void *GetProcAddress(void *module, const char *name);

unsigned long planted(void) {
    return GetProcAddress(0, "CreateFileW") ? 1 : 0;
}
