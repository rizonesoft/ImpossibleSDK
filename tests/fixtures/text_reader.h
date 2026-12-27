/* A screen reader that follows a script: it asks a text box through UI Automation, presses keys, and writes what it hears, one line for each line of
   the script. text_reader.c is the program that does so to a window of another process (a real TextBox, reference/ReaderTrace.cs); text_reader_host.c
   shows it the kit's own box. Windows only. */
#ifndef TEXT_READER_H
#define TEXT_READER_H
#include <windows.h>
#include <stdio.h>

/* How a key reaches the box: a virtual key with TEXT_READER_CTRL and TEXT_READER_SHIFT, or a character when vk is 0. */
#define TEXT_READER_CTRL 1u
#define TEXT_READER_SHIFT 2u
typedef void (*text_reader_press)(void *ctx, int vk, unsigned mods, wchar_t ch);

/* Follow the script; false when the window has no such box or UI Automation is not there. */
bool text_reader_run(HWND hwnd, FILE *script, FILE *out, text_reader_press press, void *ctx);
#endif
