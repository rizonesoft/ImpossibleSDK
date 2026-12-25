/* Impossible SDK: the names, the patterns and the first day of the week of a language, for a calendar. Tier 1. */
#pragma once
#include <stdbool.h>
#include <impossible/base.h>

#ifdef __cplusplus
extern "C" {
#endif

/* The words of ui/calendar_text.h, which im_calendar_write and the calendar view take. */
struct im_calendar_names;

/* Read them from Windows, as WinUI's own CalendarView shows them. `locale` is a name such as "de-AT", or NULL for the user's own
   settings. `calendar` is an im_calendar, or below 0 for the one that this language uses. A calendar that the language has no
   names for gets those of the language that it comes from, with its days of the week, so a Hebrew page is Hebrew everywhere. Each name that Windows does not
   tell stays English. False, with the names of im_calendar_names_default, where Windows knows no such language. */
bool im_calendar_names_read(struct im_calendar_names *names, const char *locale, int calendar);

#ifdef __cplusplus
}
#endif
