"""Calendar (month) view."""
from datetime import date, timedelta

from app import repo
from app.routes.entries import _calendar

from .conftest import USER_PW, add_entry, create_user, login


def _entries(db, today):
    with db.tx() as c:
        return repo.list_entries(c, today)


def _day(cal, d):
    return next(day for day in cal["days"] if day["date"] == d)


def test_month_grid_and_events(db):
    today = date(2026, 12, 11)
    add_entry(db, date(2026, 12, 23), window=(1, "weeks"), title="ISO 9001")        # reminders start 16-12
    add_entry(db, date(2027, 1, 2), window=(4, "weeks"), title="Fire permit")      # starts 05-12, expiry in trailing days
    add_entry(db, date(2027, 3, 1), window=(1, "weeks"), title="Later")            # outside the grid
    add_entry(db, None, title="Undated")
    cal = _calendar(_entries(db, today), today, None)

    assert cal["label"] == "December 2026" and cal["prev"] == "2026-11" and cal["next"] == "2027-01"
    assert cal["is_current"]
    days = [d["date"] for d in cal["days"]]
    assert days[0] == date(2026, 11, 30) and days[0].weekday() == 0      # Monday before 1 December
    assert days[-1] == date(2027, 1, 3) and days[-1].weekday() == 6      # Sunday after 31 December
    assert len(days) % 7 == 0 and len(set(days)) == len(days)

    assert [(k, e.title) for k, e in _day(cal, date(2026, 12, 23))["events"]] == [("expiry", "ISO 9001 - Sub")]
    assert [(k, e.title) for k, e in _day(cal, date(2026, 12, 16))["events"]] == [("trigger", "ISO 9001 - Sub")]
    assert [k for k, _ in _day(cal, date(2026, 12, 5))["events"]] == ["trigger"]
    jan2 = _day(cal, date(2027, 1, 2))
    assert not jan2["in_month"] and [k for k, _ in jan2["events"]] == ["expiry"]
    assert _day(cal, today)["today"] and not _day(cal, date(2026, 12, 12))["today"]
    # counts are for December only: the 02-01 expiry in the trailing days is not counted
    assert cal["expiring"] == 1 and cal["starting"] == 2 and cal["nodate"] == 1
    assert all("Later" not in e.title for d in cal["days"] for _, e in d["events"])


def test_expiries_sort_before_reminder_starts(db):
    today = date(2026, 12, 1)
    add_entry(db, date(2026, 12, 10), window=(0, "days"), title="Zulu")             # window 0: no separate start
    add_entry(db, date(2026, 12, 17), window=(1, "weeks"), title="Alpha")           # starts on 10-12
    add_entry(db, date(2026, 12, 10), window=(1, "weeks"), title="Bravo")
    cal = _calendar(_entries(db, today), today, None)
    assert [(k, e.title.split(" ")[0]) for k, e in _day(cal, date(2026, 12, 10))["events"]] == [
        ("expiry", "Bravo"), ("expiry", "Zulu"), ("trigger", "Alpha")]


def test_other_month_and_year_wrap(db):
    today = date(2026, 12, 11)
    cal = _calendar([], today, date(2027, 1, 1))
    assert cal["label"] == "January 2027" and cal["prev"] == "2026-12" and cal["next"] == "2027-02"
    assert not cal["is_current"]
    assert not any(d["today"] for d in cal["days"])
    feb = _calendar([], today, date(2027, 2, 1))   # 1 February 2027 is a Monday, 28 days: exactly 4 weeks
    assert len(feb["days"]) == 28 and feb["days"][0]["date"] == date(2027, 2, 1)


def test_calendar_page(app, client):
    login(client)
    today = app.state.service.today()
    first = today.replace(day=1)
    target = date(first.year + (first.month + 2) // 12, (first.month + 2) % 12 + 1, 15)   # 3 months ahead
    add_entry(app.state.db, target, window=(1, "weeks"), title="Boiler cert")
    month = target.strftime("%Y-%m")

    html = client.get(f"/?view=calendar&month={month}").text
    assert target.strftime("%B %Y") in html and "Boiler cert" in html
    assert html.count("Boiler cert") >= 2            # expiry chip and reminders-start chip
    assert 'class="cal-ev st-' in html and " trigger" in html
    assert f'name="month" value="{month}"' in html   # filters keep the month
    prev = (target.replace(day=1) - timedelta(days=1)).strftime("%Y-%m")
    assert f"&month={prev}" in html and ">Today</a>" in html

    current = client.get("/?view=calendar").text
    assert today.strftime("%B %Y") in current and ">Today</a>" not in current
    # a bad month falls back to the current one
    for bad in ("2026-13", "abc", "0001-01", "2026-1-1"):
        r = client.get(f"/?view=calendar&month={bad}")
        assert r.status_code == 200 and today.strftime("%B %Y") in r.text, bad
    # filters apply
    assert "Boiler cert" not in client.get(f"/?view=calendar&month={month}&q=nothing-matches").text
    # the view is remembered like the others
    assert client.cookies.get("ct_view") == "calendar"


def test_calendar_is_private_and_escaped(app, client):
    create_user(app, "alice")
    create_user(app, "bob")
    d = app.state.service.today() + timedelta(days=40)
    add_entry(app.state.db, d, title="Alice cert", owner="alice")
    add_entry(app.state.db, d, title="Bob cert", owner="bob")
    add_entry(app.state.db, d, title='<img src=x onerror="alert(1)">', owner="alice")
    login(client, "alice", USER_PW)
    html = client.get(f"/?view=calendar&month={d.strftime('%Y-%m')}").text
    assert "Alice cert" in html and "Bob cert" not in html
    assert '<img src=x onerror="alert(1)">' not in html and "&lt;img src=x" in html
