/* For a fixture that writes to the clipboard: it runs only where tools/private_station.py put it, whatever else it is told. */
#pragma once
#include <stdbool.h>
#include <windows.h>

/* tools/private_station.py put this process on the station that it is on: it named that one, and it has no screen. */
static bool on_private_station(void) {
    USEROBJECTFLAGS flags = {0};
    WCHAR named[128] = {0}, name[128] = {0};
    HWINSTA station = GetProcessWindowStation();
    DWORD length = GetEnvironmentVariableW(L"IMPOSSIBLE_PRIVATE_STATION", named, 128);
    if (!station || !length || length >= 128 ||
        !GetUserObjectInformationW(station, UOI_FLAGS, &flags, sizeof(flags), NULL) || (flags.dwFlags & WSF_VISIBLE) ||
        !GetUserObjectInformationW(station, UOI_NAME, name, sizeof(name), NULL)) return false;
    for (DWORD i = 0; i <= length; i++)
        if (name[i] != named[i]) return false;
    return true;
}
