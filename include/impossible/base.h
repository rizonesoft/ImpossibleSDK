/* Impossible SDK: start-up, memory and console. Tier 0. */
#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* Marks an untyped pointer to bytes the program owns or asked for; expands to nothing in C and C++. */
#ifndef IM_MEMORY
#define IM_MEMORY
#endif

/* Marks an untyped context pointer the caller or SDK passes back to itself; expands to nothing in C and C++. */
#ifndef IM_CONTEXT
#define IM_CONTEXT
#endif

/* Every program defines this. Its result is the exit code. */
int im_main(void);

/* Zeroed memory, or NULL when there is none. */
IM_MEMORY void *im_alloc(size_t bytes);

/* Gives memory of im_alloc back. im_free(NULL) does nothing. */
void im_free(IM_MEMORY void *memory);

/* True when the command line has this exact argument, unquoted. */
bool im_has_argument(const wchar_t *argument);

/* Writes UTF-8 text to standard output; false when it could not all be written. */
bool im_print(const char *text);

/* The four memory routines are as C defines them, and the compiler calls them too. This one copies between places that do not overlap. */
#ifdef __cplusplus
IM_MEMORY void *memcpy(IM_MEMORY void *to, const IM_MEMORY void *from, size_t bytes);
#else
IM_MEMORY void *memcpy(IM_MEMORY void *restrict to, const IM_MEMORY void *restrict from, size_t bytes);
#endif
IM_MEMORY void *memmove(IM_MEMORY void *to, const IM_MEMORY void *from, size_t bytes); /* Copies between places that may overlap. */
IM_MEMORY void *memset(IM_MEMORY void *to, int value, size_t bytes); /* Fills with one byte. */
int memcmp(const IM_MEMORY void *a, const IM_MEMORY void *b, size_t bytes); /* Compares byte by byte: below, at or above 0. */

#ifdef __cplusplus
}
#endif
