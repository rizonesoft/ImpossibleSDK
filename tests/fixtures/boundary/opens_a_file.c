/* Calls Windows by hand, without a header of it. */
unsigned long planted(void);
void *CreateFileW(const unsigned short *name, unsigned long access, unsigned long share, void *security, unsigned long how, unsigned long flags, void *like);

unsigned long planted(void) {
    return CreateFileW((const unsigned short *)u"note.txt", 0, 0, 0, 3, 0, 0) ? 1 : 0;
}
