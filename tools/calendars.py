#!/usr/bin/env python3
"""What Windows answers about its eleven calendars, and the tables that parts/calendar takes from it. Stdlib only.

    python3 tools/calendars.py record    ask Windows (from Windows or WSL) and write tests/data/calendars.json
    python3 tools/calendars.py names     the same for the names of 40 languages, into tests/data/calendar_names.json
    python3 tools/calendars.py table     write parts/calendar/calendar_data.h from that record
    python3 tools/calendars.py check     exit code 1 when the tables are not those of the record

The answers are those of Windows.Globalization.Calendar, which WinUI's own CalendarView asks. The months of the Chinese lunar
calendar come from System.Globalization.ChineseLunisolarCalendar of .NET, because the other one misplaces the last month of
1984 and of 2014 and does not tell which month is the leap one; tests/test_calendar.py names the days where the two differ.
The record of the names holds two things for each language: what the kernel answers, which src/calendar.c reads, and what
WinUI's own words are, which have to come out of it.
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RECORD, NAMES, TABLE = ROOT / "tests/data/calendars.json", ROOT / "tests/data/calendar_names.json", ROOT / "parts/calendar/calendar_data.h"
# In the order of im_calendar, with the first and the last day that Windows takes, counted from 1970-01-01.
CALENDARS = {"GregorianCalendar": (-134774, 2932896), "JulianCalendar": (-134774, 2932896), "JapaneseCalendar": (-37255, 2932896),
             "KoreanCalendar": (-134774, 2932896), "TaiwanCalendar": (-21185, 2932896), "ThaiCalendar": (-134774, 2932896),
             "HebrewCalendar": (-134774, 98521), "HijriCalendar": (-134774, 2932896), "UmAlQuraCalendar": (-25448, 39401),
             "PersianCalendar": (-134774, 2932896), "ChineseLunarCalendar": (-25153, 47874)}
# Every month of 60 years, of all years where the months come from a table, and from before the last seam of the others.
MONTHS = {"JapaneseCalendar": (-37255, 25567), "TaiwanCalendar": (-21185, 25567), "ThaiCalendar": (-12784, 25567), "UmAlQuraCalendar": (-25448, 39401)}
SCRIPT = r"""
$ErrorActionPreference='Stop'
[void][Windows.Globalization.Calendar,Windows.Globalization,ContentType=WindowsRuntime]
$languages=New-Object 'System.Collections.Generic.List[string]'; $languages.Add('en-US')
$epoch=New-Object DateTime 1970,1,1,12,0,0,([DateTimeKind]::Utc)
function put($c,[int]$d){ $c.SetDateTime([DateTimeOffset]$epoch.AddDays($d)) }
function day($c){ [int][math]::Floor(($c.GetDateTime().UtcDateTime-$epoch).TotalDays+0.25) }
function add($c,$d,$w,$k){ put $c $d; try{ if($w -eq 'm'){[void]$c.AddMonths($k)}else{[void]$c.AddYears($k)}; "A $d,$w,$k,$(day $c)" }catch{ "A $d,$w,$k," } }
foreach($line in $ask){ $n,$first,$last,$a,$b=$line; "C $n"
 $c=New-Object Windows.Globalization.Calendar -ArgumentList $languages,$n,'24HourClock'; $c.ChangeTimeZone('UTC')
 foreach($d in ($first-1),($last+1)){ $taken=$true; try{ put $c $d; $y=$c.Year; if($y -eq $null){$taken=$false} }catch{ $taken=$false }; "O $d,$taken" }
 for($d=$a;$d -le $b;){ put $c $d; $f=$c.FirstDayInThisMonth; $l=$c.LastDayInThisMonth; $s=$d-($c.Day-$f); "M $($c.Era),$($c.Year),$($c.Month),$s,$f,$l,$($c.NumberOfMonthsInThisYear)"; $d=$s+$l-$f+1 }
 if($n -eq 'PersianCalendar'){ for($d=$first;$d -le $last;){ put $c $d; $m=$c.Month; $q=if($m -le 7){31*($m-1)}else{186+30*($m-7)}; $s=$d-$q-($c.Day-1); "Y $s"; $d=$s+370 } }
 $r=New-Object Random 2412
 for($i=0;$i -lt 1000;$i++){ $d=$r.Next($first,$last+1); put $c $d; "D $d,$($c.Era),$($c.Year),$($c.Month),$($c.Day)" }
 foreach($d in $first,$last){ put $c $d; "D $d,$($c.Era),$($c.Year),$($c.Month),$($c.Day)" }
 for($i=0;$i -lt 200;$i++){ add $c ($r.Next($first,$last+1)) 'my'[$i%2] ($r.Next(-40,41)) }
 # Round the seams of the Japanese eras and of the Thai year that has nine months.
 if($n -in 'JapaneseCalendar','ThaiCalendar'){ foreach($t in -20988,-20980,-20975,-20974,-20953,-21451,-21112,-20747,-16312,-15947,-15743,-15715,-15714,-15713,-15697,6939,6942,6946,6947,6975,17901,18016,18017,-11278,-10913,-10868,-10867,-10731,-10609,-10547,-10436,-10195){ foreach($k in -2,-1,1,2){ add $c $t 'm' $k; add $c $t 'y' $k } } }
}
"C Lunar"
$c=New-Object Globalization.ChineseLunisolarCalendar
for($y=1901;$y -le 2100;$y++){ $n=$c.GetMonthsInYear($y); $s=[int]($c.ToDateTime($y,1,1,12,0,0,0)-$epoch).TotalDays; $l=(1..$n|%{$c.GetDaysInMonth($y,$_)-29}) -join ''; "L $y,$s,$($c.GetLeapMonth($y)),$l" }
"""


# Forty languages with their Gregorian calendar, and each other calendar in a language of its own and in one that has no names for it.
LANGUAGES = ("en-US en-GB en-ZA af-ZA de-DE de-AT fr-FR fr-CA es-ES es-MX it-IT pt-BR pt-PT nl-NL sv-SE fi-FI cs-CZ pl-PL ru-RU uk-UA el-GR tr-TR hu-HU ja-JP ko-KR zh-CN zh-TW "
             "ar-SA ar-EG he-IL fa-IR th-TH hi-IN bn-BD vi-VN zu-ZA mr-IN ur-PK lt-LT ca-ES").split()
OTHERS = {"UmAlQuraCalendar": "ar-SA en-US", "HijriCalendar": "ar-SA en-US", "PersianCalendar": "fa-IR en-US", "ThaiCalendar": "th-TH en-US", "JapaneseCalendar": "ja-JP en-US",
          "HebrewCalendar": "he-IL en-US", "KoreanCalendar": "ko-KR en-US", "TaiwanCalendar": "zh-TW en-US", "JulianCalendar": "en-US de-DE"}
NAMES_SCRIPT = r"""
$ErrorActionPreference='Stop'
[Console]::OutputEncoding=New-Object Text.UTF8Encoding $false
[void][Windows.Globalization.Calendar,Windows.Globalization,ContentType=WindowsRuntime]
[void][Windows.Globalization.DateTimeFormatting.DateTimeFormatter,Windows.Globalization,ContentType=WindowsRuntime]
Add-Type -TypeDefinition @'
using System;using System.Text;using System.Runtime.InteropServices;
public static class N{[DllImport("kernel32",CharSet=CharSet.Unicode)]public static extern int GetLocaleInfoEx(string l,int t,StringBuilder b,int n);
[DllImport("kernel32",CharSet=CharSet.Unicode)]public static extern int GetCalendarInfoEx(string l,int c,IntPtr r,int t,StringBuilder b,int n,IntPtr v);
public static string L(string l,int t){var b=new StringBuilder(300);return GetLocaleInfoEx(l,t,b,300)>0?b.ToString():null;}
public static string C(string l,int c,int t){var b=new StringBuilder(300);return GetCalendarInfoEx(l,c,IntPtr.Zero,t,b,300,IntPtr.Zero)>0?b.ToString():null;}}
'@
$epoch=New-Object DateTime 1970,1,1,12,0,0,([DateTimeKind]::Utc)
$tab=[string][char]9
$kernel=@{}
foreach($p in $ask){ $l,$n,$id=$p
 if(-not $kernel[$l]){ $kernel[$l]=1
  foreach($t in @(0x100c,0x1009,0x13,0x1014,0x59,0x20,0x1006)+(0x2a..0x30)+(0x60..0x66)+(0x38..0x43)+(0x44..0x4f)+(0x10000038..0x10000043)+(0x10000044..0x1000004f)){ $v=[N]::L($l,$t); if($v){ 'K',$l,('{0:x}' -f $t),$v -join $tab } } }
 if($id -ne 1){ foreach($t in @(4,6,0x2f)+(0x15..0x21)+(0x22..0x2e)+(0x10000015..0x10000021)+(0x10000022..0x1000002e)){ $v=[N]::C($l,$id,$t); if($v){ 'C',$l,$id,('{0:x}' -f $t),$v -join $tab } } }
 $langs=New-Object 'System.Collections.Generic.List[string]'; $langs.Add($l)
 $own=(New-Object Windows.Globalization.DateTimeFormatting.DateTimeFormatter -ArgumentList 'year',$langs).Calendar
 $c=New-Object Windows.Globalization.Calendar -ArgumentList $langs,$n,'24HourClock'; $c.ChangeTimeZone('UTC')
 $f=New-Object Windows.Globalization.DateTimeFormatting.DateTimeFormatter -ArgumentList 'month year',$langs,'ZZ',$n,'24HourClock'
 $g=New-Object Windows.Globalization.DateTimeFormatting.DateTimeFormatter -ArgumentList 'day month.full year',$langs,'ZZ',$n,'24HourClock'
 $w=0..6|%{ $c.SetDateTime([DateTimeOffset]$epoch.AddDays(3+$_)); $c.DayOfWeekAsString(1) }
 $v=0..6|%{ $c.SetDateTime([DateTimeOffset]$epoch.AddDays(3+$_)); $c.DayOfWeekAsString() }
 (@('W',$l,$n,$own)+$w+$v) -join $tab
 # Each month of one year, on its fifth day: the Hebrew one is a leap year.
 $c.SetDateTime([DateTimeOffset]$epoch.AddDays($(if($n -eq 'HebrewCalendar'){19700}else{20454}))); $c.Month=$c.FirstMonthInThisYear; $c.Day=5
 $k=$c.NumberOfMonthsInThisYear
 for($m=0;$m -lt $k;$m++){ $t=$c.GetDateTime(); 'D',[int][math]::Floor(($t.UtcDateTime-$epoch).TotalDays),$c.DayAsString(),$c.MonthAsString(),$c.MonthAsString(0),$c.YearAsString(),$f.Format($t),$g.Format($t) -join $tab; [void]$c.AddMonths(1) }
}
"""


def _powershell(text):
    with tempfile.TemporaryDirectory(prefix="calendars-", dir=ROOT / "build" if (ROOT / "build").is_dir() else None) as folder:
        script = Path(folder) / "ask.ps1"
        script.write_text(text, encoding="ascii")
        path = str(script) if sys.platform == "win32" else subprocess.run(["wslpath", "-w", str(script)], capture_output=True, text=True, check=True).stdout.strip()
        said = subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", path], capture_output=True, encoding="utf-8", timeout=600)
    if said.returncode or said.stderr.strip():
        raise SystemExit(said.stderr or said.stdout[-2000:])
    return said.stdout


def names():
    """What Windows on this computer says: {"kernel": lines for src/calendar.c, "winui": the words of each language and calendar}."""
    ids = dict(zip(CALENDARS, (1, 13, 3, 5, 4, 7, 8, 6, 23, 22, 15)))
    ask = [(language, "GregorianCalendar") for language in LANGUAGES] + [(language, name) for name, some in OTHERS.items() for language in some.split()]
    said = _powershell("$ask=" + ",".join(f"@('{language}','{name}',{ids[name]})" for language, name in ask) + "\n" + NAMES_SCRIPT)
    found = {"kernel": [], "winui": []}
    for line in said.splitlines():
        kind, *words = line.split("\t")
        if kind in "KC":
            found["kernel"].append(line)
            continue
        words = [word.replace("\u200e", "").replace("\u200f", "") for word in words]  # marks for the direction, which the text of the SDK finds by itself
        if kind == "W":
            found["winui"].append({"locale": words[0], "calendar": words[1], "own": words[2], "weekdays": words[3:10], "full": words[10:], "months": []})
        elif kind == "D":
            found["winui"][-1]["months"].append([int(words[0]), *words[1:]])
    return found


def record():
    ask = []
    for name, (first, last) in CALENDARS.items():
        a, b = MONTHS.get(name, (3652, 25567) if name != "ChineseLunarCalendar" else (1, 0))
        ask.append(f"@('{name}',{first},{last},{a},{b})")
    said = _powershell(f"$ask={','.join(ask)}\n{SCRIPT}")
    found, now = {}, None
    kinds = {"M": "months", "D": "days", "A": "adds", "O": "outside", "Y": "years", "L": "lunar"}
    for line in said.splitlines():
        kind, _, rest = line.partition(" ")
        if kind == "C":
            now = found.setdefault(rest, {})
        elif kind in kinds:
            now.setdefault(kinds[kind], []).append(rest)
    data = {"source": "Windows.Globalization.Calendar and System.Globalization.ChineseLunisolarCalendar, by tools/calendars.py record; days are counted from 1970-01-01",
            "months": "era,year,month,first day,its number,number of the last,months in the year", "days": "day,era,year,month,day of month", "adds": "day,months or years,how many,day after it"}
    data = {"about": data, "calendars": {}}
    for name, (first, last) in CALENDARS.items():
        one = found[name]
        years = [int(y) for y in one.pop("years", [])]
        data["calendars"][name] = {"first": first, "last": last, **{key: " ".join(value) for key, value in one.items()}}
        if years:  # Persian: the first day of the first year, and which years have 366 days
            data["calendars"][name] |= {"year_start": years[0], "leap": "".join(str(b - a - 365) for a, b in zip(years, years[1:]))}
    data["calendars"]["ChineseLunarCalendar"]["lunar"] = " ".join(found["Lunar"]["lunar"])
    RECORD.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8", newline="\n")


def table():
    data = json.loads(RECORD.read_text(encoding="utf-8"))["calendars"]

    def rows(values, wide):
        lines, line = [], "   "
        for value in values:
            word = f" 0x{value:0{wide}X}u,"
            if len(line) + len(word) > 140:
                lines, line = [*lines, line], "   "
            line += word
        return "\n".join([*lines, line])
    um = [m.split(",") for m in data["UmAlQuraCalendar"]["months"].split()]
    um = [sum((int(m[5]) - 29) << i for i, m in enumerate(um[at:at + 12])) for at in range(0, len(um), 12)]
    leap = data["PersianCalendar"]["leap"]
    persian = [sum(int(bit) << i for i, bit in enumerate(leap[at:at + 32])) for at in range(0, len(leap), 32)]
    lunar = []
    for one in data["ChineseLunarCalendar"]["lunar"].split():
        _, _, month, lengths = one.split(",")
        lunar.append(sum(int(bit) << i for i, bit in enumerate(lengths)) | int(month) << 13)
    return f"""/* Written by tools/calendars.py table from tests/data/calendars.json. Do not edit. */
#pragma once
#include <stdint.h>

#ifdef __cplusplus
extern "C" {{
#endif

/* Um al-Qura, one word for each year from 1318: bit n is set where month n + 1 has 30 days and not 29. */
#define IM_UM_AL_QURA_YEARS {len(um)}
static const uint16_t im_um_al_qura_months[IM_UM_AL_QURA_YEARS] = {{
{rows(um, 3)}
}};

/* Persian, one bit for each year from 979: set where it has 366 days. */
#define IM_PERSIAN_YEARS {len(leap)}
static const uint32_t im_persian_leaps[{len(persian)}] = {{
{rows(persian, 8)}
}};

/* Chinese lunar, one word for each year from 1901: bit n is set where month n + 1 has 30 days and not 29, and bits 13 to 16
   give the place of the leap month, or 0. */
#define IM_CHINESE_YEARS {len(lunar)}
static const uint32_t im_chinese_years[IM_CHINESE_YEARS] = {{
{rows(lunar, 5)}
}};

#ifdef __cplusplus
}}
#endif
"""


def main(said):
    if said == ["record"]:
        record()
    elif said == ["names"]:
        about = "The kernel's answers (K locale, type, text; C locale, calendar, type, text) and Windows.Globalization's words, by tools/calendars.py names; a month is its day, the day, the month, short, the year, over a page, in a date"
        NAMES.write_text(json.dumps({"about": about, **names()}, indent=0, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    elif said == ["table"]:
        TABLE.write_text(table(), encoding="utf-8", newline="\n")
    elif said == ["check"]:
        return 0 if TABLE.is_file() and TABLE.read_text(encoding="utf-8") == table() else "parts/calendar/calendar_data.h is not the table of the record: python3 tools/calendars.py table"
    else:
        return __doc__
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
