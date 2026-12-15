"""Čistá logika programu topení – bez závislosti na Home Assistantu.

Všechny časy jsou aware ``datetime``; přes ``tz`` se převádí na místní čas.
Porovnání okamžiků se dělá v UTC (porovnání v rámci jedné zóny by ignorovalo offset).
"""

from __future__ import annotations

import copy
import re
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone, tzinfo
from typing import Any

DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")

# Topí se vždy podle týdne Po–Ne. Šablony slouží jen k jeho rychlému vyplnění v kartě.
TPL_WORKDAY = "workday"
TPL_FREEDAY = "freeday"
TEMPLATES = (TPL_WORKDAY, TPL_FREEDAY)

VAC_AWAY = "away"
VAC_HOME = "home"
VACATION_TYPES = (VAC_AWAY, VAC_HOME)

DAY_WEEK = "week"  # běžný den podle týdne
DAY_HOLIDAY = "holiday"  # státní svátek: program neděle
DAY_VACATION_HOME = "vacation_home"  # dovolená doma: program neděle
DAY_VACATION_AWAY = "vacation_away"

MAX_TRANSITIONS = 8
TEMP_STEP = 0.5
DEFAULT_TEMP = 20.0
DEFAULT_AWAY_TEMP = 16.0

# Jak daleko dopředu hledat příští změnu. Týdenní program se opakuje po 7 dnech,
# takže když se do 8 dnů nic nezmění, nezmění se už nikdy (kromě konce dovolené).
_HORIZON_DAYS = 8

_TIME_RE = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")


class ScheduleError(ValueError):
    """Neplatný program nebo dovolená."""


@dataclass(frozen=True)
class State:
    """Stav programu v daném okamžiku."""

    temperature: float
    day_type: str


@dataclass(frozen=True)
class Change:
    """Příští změna teploty."""

    when: datetime
    temperature: float


# --------------------------------------------------------------------------- výchozí data


def _flat_day(temp: float = DEFAULT_TEMP) -> list[dict[str, Any]]:
    return [{"time": "00:00", "temp": temp}]


def default_data() -> dict[str, Any]:
    """Výchozí data při prvním spuštění."""
    return {
        "enabled": True,
        "week": {day: _flat_day() for day in DAYS},
        "templates": {tpl: _flat_day() for tpl in TEMPLATES},
        "away_temp": DEFAULT_AWAY_TEMP,
        "vacation": None,
    }


# --------------------------------------------------------------------------- svátky ČR


def easter_sunday(year: int) -> date:
    """Velikonoční neděle (gregoriánský kalendář, anonymní algoritmus)."""
    a = year % 19
    b, c = divmod(year, 100)
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month, day = divmod(h + l - 7 * m + 114, 31)
    return date(year, month, day + 1)


_FIXED_HOLIDAYS = (
    (1, 1),    # Den obnovy samostatného českého státu, Nový rok
    (5, 1),    # Svátek práce
    (5, 8),    # Den vítězství
    (7, 5),    # Cyril a Metoděj
    (7, 6),    # Jan Hus
    (9, 28),   # Den české státnosti
    (10, 28),  # Vznik samostatného československého státu
    (11, 17),  # Den boje za svobodu a demokracii
    (12, 24),  # Štědrý den
    (12, 25),  # 1. svátek vánoční
    (12, 26),  # 2. svátek vánoční
)


def cz_holidays(year: int) -> set[date]:
    """Státní svátky a ostatní svátky ČR (dny pracovního klidu) v daném roce."""
    days = {date(year, month, day) for month, day in _FIXED_HOLIDAYS}
    easter = easter_sunday(year)
    days.add(easter + timedelta(days=1))  # Velikonoční pondělí
    if year >= 2016:
        days.add(easter - timedelta(days=2))  # Velký pátek
    return days


def is_cz_holiday(day: date) -> bool:
    return day in cz_holidays(day.year)


# --------------------------------------------------------------------------- validace


def _validate_temp(value: Any, min_temp: float, max_temp: float, what: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ScheduleError(f"{what}: teplota musí být číslo")
    temp = float(value)
    if abs(temp / TEMP_STEP - round(temp / TEMP_STEP)) > 1e-9:
        raise ScheduleError(f"{what}: teplota {temp} není v kroku {TEMP_STEP} °C")
    if not min_temp <= temp <= max_temp:
        raise ScheduleError(f"{what}: teplota {temp} mimo rozsah {min_temp}–{max_temp} °C")
    return round(temp / TEMP_STEP) * TEMP_STEP


def validate_day(program: Any, min_temp: float, max_temp: float, what: str = "den") -> list[dict[str, Any]]:
    """Ověří a normalizuje program jednoho dne."""
    if not isinstance(program, list) or not program:
        raise ScheduleError(f"{what}: program musí být neprázdný seznam přechodů")
    if len(program) > MAX_TRANSITIONS:
        raise ScheduleError(f"{what}: nejvýš {MAX_TRANSITIONS} přechodů za den")
    result: list[dict[str, Any]] = []
    previous: str | None = None
    for item in program:
        if not isinstance(item, dict) or set(item) != {"time", "temp"}:
            raise ScheduleError(f"{what}: přechod musí mít právě položky time a temp")
        when = item["time"]
        if not isinstance(when, str) or not _TIME_RE.match(when):
            raise ScheduleError(f"{what}: čas {when!r} není ve tvaru HH:MM")
        if previous is None and when != "00:00":
            raise ScheduleError(f"{what}: první přechod musí být v 00:00")
        if previous is not None and when <= previous:
            raise ScheduleError(f"{what}: časy musí být seřazené a bez duplicit ({when})")
        previous = when
        result.append({"time": when, "temp": _validate_temp(item["temp"], min_temp, max_temp, f"{what} {when}")})
    return result


def validate_programs(data: Any, min_temp: float, max_temp: float) -> dict[str, Any]:
    """Ověří programy (část dat, kterou ukládá služba set_schedule)."""
    if not isinstance(data, dict):
        raise ScheduleError("program musí být objekt")
    week = data.get("week")
    if not isinstance(week, dict) or set(week) != set(DAYS):
        raise ScheduleError(f"týden musí obsahovat právě dny {DAYS}")
    templates = data.get("templates")
    if not isinstance(templates, dict) or set(templates) != set(TEMPLATES):
        raise ScheduleError(f"šablony musí obsahovat právě {TEMPLATES}")
    return {
        "week": {day: validate_day(week[day], min_temp, max_temp, day) for day in DAYS},
        "templates": {tpl: validate_day(templates[tpl], min_temp, max_temp, tpl) for tpl in TEMPLATES},
    }


def validate_away_temp(value: Any, min_temp: float, max_temp: float) -> float:
    return _validate_temp(value, min_temp, max_temp, "útlum")


def validate_vacation(kind: Any, start: datetime, end: datetime | None) -> dict[str, Any]:
    """Ověří dovolenou a vrátí ji ve tvaru pro uložení (ISO řetězce)."""
    if kind not in VACATION_TYPES:
        raise ScheduleError(f"typ dovolené musí být jeden z {VACATION_TYPES}")
    if start.tzinfo is None or (end is not None and end.tzinfo is None):
        raise ScheduleError("začátek a konec dovolené musí mít časovou zónu")
    if end is not None and end <= start:
        raise ScheduleError("konec dovolené musí být po jejím začátku")
    return {"type": kind, "start": start.isoformat(), "end": end.isoformat() if end else None}


# --------------------------------------------------------------------------- vyhodnocení


def _parse_time(value: str) -> time:
    hours, minutes = value.split(":")
    return time(int(hours), int(minutes))


def _vacation(data: dict[str, Any]) -> tuple[str, datetime, datetime | None] | None:
    vac = data.get("vacation")
    if not vac:
        return None
    end = datetime.fromisoformat(vac["end"]) if vac.get("end") else None
    return vac["type"], datetime.fromisoformat(vac["start"]), end


def vacation_at(data: dict[str, Any], moment: datetime) -> str | None:
    """Typ dovolené platné v daném okamžiku, nebo None."""
    vac = _vacation(data)
    if vac is None:
        return None
    kind, start, end = vac
    if start <= moment and (end is None or moment < end):
        return kind
    return None


def vacation_finished(data: dict[str, Any], moment: datetime) -> bool:
    """Dovolená je zadaná a už skončila."""
    vac = _vacation(data)
    return vac is not None and vac[2] is not None and vac[2] <= moment


def program_for_date(data: dict[str, Any], day: date) -> tuple[str, list[dict[str, Any]]]:
    """Typ dne a jeho program bez ohledu na dovolenou. Státní svátek jede podle neděle."""
    if is_cz_holiday(day):
        return DAY_HOLIDAY, data["week"]["sun"]
    return DAY_WEEK, data["week"][DAYS[day.weekday()]]


def _temp_in_program(program: list[dict[str, Any]], wall: time) -> float:
    temp = program[0]["temp"]
    for item in program:
        if _parse_time(item["time"]) <= wall:
            temp = item["temp"]
        else:
            break
    return temp


def state_at(data: dict[str, Any], moment: datetime, tz: tzinfo) -> State:
    """Teplota a typ dne v daném okamžiku."""
    kind = vacation_at(data, moment)
    if kind == VAC_AWAY:
        return State(data["away_temp"], DAY_VACATION_AWAY)
    local = moment.astimezone(tz)
    if kind == VAC_HOME:
        day_type, program = DAY_VACATION_HOME, data["week"]["sun"]
    else:
        day_type, program = program_for_date(data, local.date())
    return State(_temp_in_program(program, local.time()), day_type)


def _candidates(data: dict[str, Any], moment: datetime, tz: tzinfo) -> list[datetime]:
    """Všechny okamžiky po ``moment``, kdy se teplota může změnit (v UTC, seřazené)."""
    days: set[date] = set()
    start_day = moment.astimezone(tz).date()
    days.update(start_day + timedelta(days=i) for i in range(_HORIZON_DAYS + 1))
    found: set[datetime] = set()
    vac = _vacation(data)
    if vac is not None:
        _, vac_start, vac_end = vac
        found.add(vac_start)
        if vac_end is not None:
            found.add(vac_end)
            end_day = vac_end.astimezone(tz).date()
            days.update(end_day + timedelta(days=i) for i in range(_HORIZON_DAYS + 1))
    for day in days:
        times = {item["time"] for item in program_for_date(data, day)[1]}
        times.update(item["time"] for item in data["week"]["sun"])  # dovolená doma
        for value in times:
            found.add(datetime.combine(day, _parse_time(value), tzinfo=tz))
    utc_moment = moment.astimezone(timezone.utc)
    return sorted(c for c in (f.astimezone(timezone.utc) for f in found) if c > utc_moment)


def next_change(data: dict[str, Any], moment: datetime, tz: tzinfo) -> Change | None:
    """Nejbližší okamžik po ``moment``, kdy se změní teplota, nebo None, když už nikdy."""
    current = state_at(data, moment, tz).temperature
    for candidate in _candidates(data, moment, tz):
        temp = state_at(data, candidate, tz).temperature
        if temp != current:
            return Change(candidate.astimezone(tz), temp)
    return None


def next_refresh(data: dict[str, Any], moment: datetime, tz: tzinfo) -> datetime:
    """Nejbližší okamžik, kdy se může změnit typ dne (půlnoc, začátek/konec dovolené).

    Slouží jen k obnovení stavu entit, teplota se v tu chvíli neposílá.
    """
    local = moment.astimezone(tz)
    midnight = datetime.combine(local.date() + timedelta(days=1), time(0), tzinfo=tz)
    found = [midnight]
    vac = _vacation(data)
    if vac is not None:
        found.extend(b for b in vac[1:] if b is not None and b > moment)
    return min(found, key=lambda d: d.astimezone(timezone.utc)).astimezone(tz)


def merge_defaults(stored: dict[str, Any] | None) -> dict[str, Any]:
    """Doplní k uloženým datům chybějící klíče z výchozích dat.

    Starší verze měly režim šablon (``mode: templates``), kdy se topilo podle šablon.
    Ten se převede na týden: Po–Pá pracovní den, So–Ne volný den.
    """
    data = default_data()
    if stored:
        data.update(copy.deepcopy(stored))
    if data.pop("mode", None) == "templates":
        for i, day in enumerate(DAYS):
            data["week"][day] = copy.deepcopy(data["templates"][TPL_WORKDAY if i < 5 else TPL_FREEDAY])
    return data
