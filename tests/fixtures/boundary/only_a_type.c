/* Takes a type of Windows and calls nothing, so that no symbol says so. */
#include <windows.h>
unsigned long planted(void);

unsigned long planted(void) {
    return (unsigned long)sizeof(HANDLE);
}
