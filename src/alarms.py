"""Alarm times, repeats and snoozes. Pure logic, no hardware, easy to test."""
import datetime as dt
import uuid

DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
REPEATS = {"once": [], "daily": list(range(7)), "weekdays": [0, 1, 2, 3, 4], "weekends": [5, 6]}
SOUNDS = ["Beeps", "Chirp", "Rising", "Tune"]


def new_alarm(hour=7, minute=0):
    return {"id": uuid.uuid4().hex[:8], "hour": hour, "minute": minute, "days": [],
            "label": "Alarm", "enabled": True, "sound": "Beeps", "speaker": True,
            "buzzer": True, "vibrate": True, "snooze": 9, "snooze_until": None}


def repeat_text(days):
    days = sorted(set(days))
    for name, ds in REPEATS.items():
        if days == ds:
            return {"once": "Once", "daily": "Every day", "weekdays": "Weekdays", "weekends": "Weekends"}[name]
    return " ".join(DAY_NAMES[d] for d in days)


def next_ring(alarm, now):
    """The next datetime this alarm rings strictly after `now`, or None."""
    if not alarm.get("enabled"):
        return None
    snooze = alarm.get("snooze_until")
    if snooze:
        t = dt.datetime.fromisoformat(snooze)
        if t > now:
            return t
    days = alarm.get("days") or []
    base = now.replace(second=0, microsecond=0)
    for add in range(0, 8):
        day = base.date() + dt.timedelta(days=add)
        cand = dt.datetime.combine(day, dt.time(alarm["hour"], alarm["minute"]))
        if cand <= now:
            continue
        if days and day.weekday() not in days:
            continue
        return cand
    return None


def due(alarms, last_check, now):
    """Alarms whose ring time falls in (last_check, now]. Catches up after a
    short stall but not after a long absence (the app was closed)."""
    if now - last_check > dt.timedelta(minutes=2):
        last_check = now - dt.timedelta(seconds=2)
    out = []
    for a in alarms:
        t = next_ring(a, last_check)
        if t and t <= now:
            out.append(a)
    return out


def after_ring(alarm):
    """Called when a ringing alarm is stopped: a one-off switches itself off."""
    alarm["snooze_until"] = None
    if not alarm.get("days"):
        alarm["enabled"] = False


def snooze(alarm, now):
    t = now.replace(microsecond=0) + dt.timedelta(minutes=alarm.get("snooze", 9))
    alarm["snooze_until"] = t.isoformat()
    return t


def until_text(t, now):
    mins = max(1, -(-int((t - now).total_seconds()) // 60))    # round partial minutes up
    if mins < 60:
        return f"in {mins} min"
    h, m = divmod(mins, 60)
    if h < 24:
        return f"in {h} h {m} min" if m else f"in {h} h"
    return f"in {h // 24} d {h % 24} h"


def next_of_all(alarms, now):
    best = None
    for a in alarms:
        t = next_ring(a, now)
        if t and (best is None or t < best[0]):
            best = (t, a)
    return best
