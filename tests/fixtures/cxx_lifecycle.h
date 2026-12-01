#pragma once
/* Shared lifecycle fixture declarations for D09 T01 §7 (constructors, destructors, atexit, exit, terminate). */
#include <cstddef>
#include <cstdint>

void lc_record_ctor(int id);
void lc_record_xcu(void);
void lc_record_event(const char *tag);
void lc_record_atexit_id(int id);
void lc_flush_log(const char *path);
void lc_set_log_path(const char *path);

void lc_tu1_register_atexit_batch(void);
void lc_tu2_register_atexit_batch(void);

extern "C" {
int atexit(void (*func)(void));
int __cxa_atexit(void (*func)(void *), void *arg, void *dso_handle);
void __cxa_finalize(void *dso_handle);
__attribute__((noreturn)) void exit(int status);
__attribute__((noreturn)) void _Exit(int status);
}
