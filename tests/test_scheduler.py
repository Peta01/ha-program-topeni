from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

import scheduler as s

TZ = ZoneInfo("Europe/Prague")


def at(y, mo, d, h=0, mi=0):
    return datetime(y, mo, d, h, mi, tzinfo=TZ)


def day(*pairs):
    return [{"time": t, "temp": v} for t, v in pairs]


WORK = day(("00:00", 18.0), ("06:00", 21.0), ("08:00", 19.0), ("16:00", 21.5), ("22:00", 18.0))
FREE = day(("00:00", 18.0), ("08:00", 21.0), ("23:00", 18.0))


def week_data(**days):
    data = s.default_data()
    for key, program in days.items():
        data["week"][key] = program
    return data


def work_free_week():
    """Po–Pá pracovní den, So–Ne volný den (jak týden vyplní karta ze šablon)."""
    return week_data(**{d: (WORK if i < 5 else FREE) for i, d in enumerate(s.DAYS)})


# ------------------------------------------------------------------ svátky


@pytest.mark.parametrize(
    ("year", "easter"),
    [(2024, date(2024, 3, 31)), (2025, date(2025, 4, 20)), (2026, date(2026, 4, 5)), (2027, date(2027, 3, 28))],
)
def test_easter(year, easter):
    assert s.easter_sunday(year) == easter


def test_cz_holidays_2027():
    hol = s.cz_holidays(2027)
    assert len(hol) == 13
    assert date(2027, 3, 26) in hol  # Velký pátek
    assert date(2027, 3, 29) in hol  # Velikonoční pondělí
    assert date(2027, 12, 24) in hol


def test_no_good_friday_before_2016():
    assert date(2015, 4, 3) not in s.cz_holidays(2015)


# ------------------------------------------------------------------ validace


def test_validate_day_ok_and_normalizes():
    assert s.validate_day(day(("00:00", 20), ("06:30", 21.5)), 5, 30) == day(("00:00", 20.0), ("06:30", 21.5))


@pytest.mark.parametrize(
    "program",
    [
        [],
        day(("01:00", 20)),
        day(("00:00", 20), ("06:00", 21), ("06:00", 22)),
        day(("00:00", 20), ("08:00", 21), ("06:00", 22)),
        day(("00:00", 20), ("6:00", 21)),
        day(("00:00", 20), ("24:00", 21)),
        day(("00:00", 20.3)),
        day(("00:00", 31)),
        day(("00:00", True)),
        day(("00:00", "20")),
        [{"time": "00:00", "temp": 20, "x": 1}],
        day(*[(f"{h:02d}:00", 20) for h in range(9)]),
    ],
)
def test_validate_day_errors(program):
    with pytest.raises(s.ScheduleError):
        s.validate_day(program, 5, 30)


def test_validate_programs_requires_all_days():
    data = s.default_data()
    del data["week"]["sun"]
    with pytest.raises(s.ScheduleError):
        s.validate_programs(data, 5, 30)


def test_validate_vacation():
    assert s.validate_vacation("away", at(2026, 12, 20), None)["end"] is None
    with pytest.raises(s.ScheduleError):
        s.validate_vacation("away", at(2026, 12, 20), at(2026, 12, 19))
    with pytest.raises(s.ScheduleError):
        s.validate_vacation("pryc", at(2026, 12, 20), None)
    with pytest.raises(s.ScheduleError):
        s.validate_vacation("home", datetime(2026, 12, 20), None)


# ------------------------------------------------------------------ režim Po–Ne


def test_week_state_and_next_change_same_day():
    data = week_data(mon=WORK)
    # 2026-12-14 je pondělí
    assert s.state_at(data, at(2026, 12, 14, 7), TZ) == s.State(21.0, s.DAY_WEEK)
    change = s.next_change(data, at(2026, 12, 14, 7), TZ)
    assert change == s.Change(at(2026, 12, 14, 8), 19.0)


def test_week_change_exactly_at_transition_is_next_one():
    data = week_data(mon=WORK)
    assert s.next_change(data, at(2026, 12, 14, 6), TZ).when == at(2026, 12, 14, 8)


def test_week_over_midnight():
    # Po 22:00 → 18, Út celý den 20 → změna o půlnoci
    data = week_data(mon=WORK)
    assert s.next_change(data, at(2026, 12, 14, 23), TZ) == s.Change(at(2026, 12, 15), 20.0)


def test_week_midnight_without_change_is_skipped():
    # Po končí 18 °C, Út začíná 18 °C → půlnoc se přeskočí, další změna Út 06:00
    data = week_data(mon=WORK, tue=WORK)
    assert s.next_change(data, at(2026, 12, 14, 23), TZ) == s.Change(at(2026, 12, 15, 6), 21.0)


def test_week_over_end_of_week():
    data = week_data(sun=day(("00:00", 20.0), ("22:00", 17.0)), mon=day(("00:00", 17.0), ("05:00", 21.0)))
    # 2026-12-20 je neděle
    assert s.next_change(data, at(2026, 12, 20, 23), TZ) == s.Change(at(2026, 12, 21, 5), 21.0)


def test_holiday_uses_sunday():
    data = week_data(thu=day(("00:00", 22.0)), sun=day(("00:00", 19.0)))
    # 2026-12-24 je čtvrtek a svátek → program neděle
    assert s.state_at(data, at(2026, 12, 24, 12), TZ) == s.State(19.0, s.DAY_HOLIDAY)
    assert s.state_at(data, at(2026, 12, 17, 12), TZ) == s.State(22.0, s.DAY_WEEK)


def test_constant_program_has_no_change():
    assert s.next_change(s.default_data(), at(2026, 12, 14, 12), TZ) is None


# ------------------------------------------------------------------ pracovní a volné dny


def test_work_free_week():
    data = work_free_week()
    assert s.state_at(data, at(2026, 12, 15, 7), TZ) == s.State(21.0, s.DAY_WEEK)      # út
    assert s.state_at(data, at(2026, 12, 19, 7), TZ) == s.State(18.0, s.DAY_WEEK)      # so
    assert s.state_at(data, at(2026, 12, 24, 7), TZ) == s.State(18.0, s.DAY_HOLIDAY)   # čt, svátek


def test_friday_to_saturday():
    data = work_free_week()
    # pá 18.12. 22:00 → 18 °C; so začíná 18 °C, první změna so 08:00
    assert s.next_change(data, at(2026, 12, 18, 22, 30), TZ) == s.Change(at(2026, 12, 19, 8), 21.0)


def test_workday_before_holiday():
    data = work_free_week()
    # st 23.12. 22:00 → 18; čt 24.12. svátek → neděle, změna v 08:00 (ne v 06:00)
    assert s.next_change(data, at(2026, 12, 23, 22, 30), TZ) == s.Change(at(2026, 12, 24, 8), 21.0)


def test_templates_do_not_drive_heating():
    data = week_data(tue=WORK)
    data["templates"] = {"workday": FREE, "freeday": FREE}
    assert s.state_at(data, at(2026, 12, 15, 7), TZ) == s.State(21.0, s.DAY_WEEK)


# ------------------------------------------------------------------ dovolená


def test_vacation_away():
    data = work_free_week()
    data["away_temp"] = 16.0
    data["vacation"] = s.validate_vacation("away", at(2026, 12, 15, 10), at(2026, 12, 17, 18))
    assert s.state_at(data, at(2026, 12, 15, 9), TZ).temperature == 19.0
    # 08:00 → 19, další změna je začátek dovolené
    assert s.next_change(data, at(2026, 12, 15, 9), TZ) == s.Change(at(2026, 12, 15, 10), 16.0)
    assert s.state_at(data, at(2026, 12, 16, 7), TZ) == s.State(16.0, s.DAY_VACATION_AWAY)
    # během dovolené je další změna její konec (st 17.12. 18:00 je pracovní den 16:00–22:00 → 21,5)
    assert s.next_change(data, at(2026, 12, 16, 7), TZ) == s.Change(at(2026, 12, 17, 18), 21.5)


def test_vacation_home_uses_sunday():
    data = week_data(tue=WORK, sun=FREE)
    data["vacation"] = s.validate_vacation("home", at(2026, 12, 15, 0), None)
    assert s.state_at(data, at(2026, 12, 15, 7), TZ) == s.State(18.0, s.DAY_VACATION_HOME)
    assert s.next_change(data, at(2026, 12, 15, 7), TZ) == s.Change(at(2026, 12, 15, 8), 21.0)


def test_vacation_far_end_beyond_horizon():
    data = week_data(**{d: WORK for d in s.DAYS})
    data["vacation"] = s.validate_vacation("away", at(2026, 12, 1), at(2027, 1, 4, 12))
    data["away_temp"] = 19.0  # stejná jako po 12:00 v pracovní den → změna až v 16:00
    assert s.next_change(data, at(2026, 12, 14, 12), TZ) == s.Change(at(2027, 1, 4, 16), 21.5)


def test_vacation_finished():
    data = s.default_data()
    data["vacation"] = s.validate_vacation("away", at(2026, 12, 1), at(2026, 12, 2))
    assert s.vacation_finished(data, at(2026, 12, 2))
    assert not s.vacation_finished(data, at(2026, 12, 1, 12))
    data["vacation"] = s.validate_vacation("away", at(2026, 12, 1), None)
    assert not s.vacation_finished(data, at(2030, 1, 1))


# ------------------------------------------------------------------ letní/zimní čas


def test_dst_spring_forward():
    # 2027-03-28 (ne): 02:00 → 03:00
    data = week_data(sun=day(("00:00", 18.0), ("02:30", 21.0), ("10:00", 19.0)))
    change = s.next_change(data, at(2027, 3, 28, 1), TZ)
    assert change.temperature == 21.0
    assert change.when.astimezone(ZoneInfo("UTC")) == datetime(2027, 3, 28, 1, 30, tzinfo=ZoneInfo("UTC"))
    nxt = s.next_change(data, change.when, TZ)
    assert nxt == s.Change(at(2027, 3, 28, 10), 19.0)


def test_dst_fall_back():
    # 2026-10-25 (ne): 03:00 → 02:00; přechod v 06:00 je 5 h UTC
    data = week_data(sun=day(("00:00", 18.0), ("06:00", 21.0)))
    change = s.next_change(data, at(2026, 10, 25, 1), TZ)
    assert change.when.astimezone(ZoneInfo("UTC")) == datetime(2026, 10, 25, 5, 0, tzinfo=ZoneInfo("UTC"))
    assert change.when - at(2026, 10, 25, 1).astimezone(ZoneInfo("UTC")) == timedelta(hours=6)


def test_next_refresh_midnight_or_vacation_boundary():
    data = s.default_data()
    assert s.next_refresh(data, at(2026, 12, 14, 23, 59), TZ) == at(2026, 12, 15)
    data["vacation"] = s.validate_vacation("home", at(2026, 12, 14, 18), at(2026, 12, 20, 12))
    assert s.next_refresh(data, at(2026, 12, 14, 12), TZ) == at(2026, 12, 14, 18)
    assert s.next_refresh(data, at(2026, 12, 20, 8), TZ) == at(2026, 12, 20, 12)


def test_merge_defaults_keeps_stored():
    data = s.merge_defaults({"away_temp": 15.0})
    assert data["away_temp"] == 15.0 and data["vacation"] is None and "mode" not in data


def test_merge_defaults_converts_templates_mode_to_week():
    stored = s.default_data()
    stored.update(mode="templates", templates={"workday": WORK, "freeday": FREE})
    data = s.merge_defaults(stored)
    assert "mode" not in data
    assert [data["week"][d] for d in s.DAYS] == [WORK] * 5 + [FREE] * 2
    assert data["templates"] == {"workday": WORK, "freeday": FREE}


def test_merge_defaults_week_mode_keeps_week():
    stored = s.default_data()
    stored.update(mode="week", week={d: FREE for d in s.DAYS}, templates={"workday": WORK, "freeday": WORK})
    assert s.merge_defaults(stored)["week"]["mon"] == FREE
