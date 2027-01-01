"""Zero98 Alarm: python3 tests/test_app.py (stand-in pins, speaker and wall clock)."""
import datetime as dt
import os
import sys

import harness as hz
from harness import K, L, SH, w
import keymap
import output as O
import alarms as A


class Wall:
    t = dt.datetime(2026, 12, 28, 6, 0, 0)      # Monday 06:00
    def __call__(s): return s.t


class FakeSpeaker:
    cmd, error = ["pw-play"], None
    def __init__(s): s.playing = None
    def available(s): return True
    def play(s, p): s.playing = p
    def tick(s): pass
    def stop(s): s.playing = None


class FakePins:
    def __init__(s): s.error, s.fast, s.playing = None, True, None
    def play(s, segs): s.playing = segs
    def stop(s): s.playing = None
    def close(s): pass


class FakePort:
    def __init__(s): s.warning, s.closed = None, False
    def close(s): s.closed = True


O.PinDriver, O.GrovePort, O.Speaker = FakePins, FakePort, FakeSpeaker
import main as M                                 # noqa: E402

results = []


def check(name, cond, detail=""):
    results.append(bool(cond))
    print(("ok   " if cond else "FAIL ") + name + (f"  ({detail})" if detail and not cond else ""))


wall = Wall()
app = hz.make(M.APP)
app.wall, app.last_check = wall, wall.t
spk = app.speaker
notice = os.path.join(SH.NOTIFY_DIR, "zero98-alarm.ring")
D = {v: k for k, v in M.DIGIT.items()}


def tick(**kw):
    wall.t += dt.timedelta(**kw); app.tick(); hz.frame(app)


hz.frame(app)
hz.key(app, L["a"], K["ENTER"]); hz.frame(app)
check("A, then OK on + New alarm: editing", app.view == "edit")
hz.key(app, D[0], D[7], D[3], D[0])
hz.key(app, L["x"], L["c"])                      # Repeat: next preset
hz.key(app, L["x"], K["ENTER"])
check("label edit uses the shared text box", app.entry is not None)
hz.key(app, K["BKSP"], K["LSHIFT"], L["w"], L["a"], L["k"], L["e"], K["SPACE"], L["u"], L["p"],
       next(c for c, x in keymap.SYM.items() if x == "!"), K["ENTER"])
a = app.s["alarms"][0]
check("time typed, repeat set, label with a Sym-layer symbol",
      (a["hour"], a["minute"]) == (7, 30) and A.repeat_text(a["days"]) == "Every day" and a["label"] == "Wake up!",
      (a["hour"], a["minute"], A.repeat_text(a["days"]), a["label"]))
hz.key(app, K["ESC"])
check("Esc back to the list, says when", app.view == "list" and "Rings" in app.tip)
hz.key(app, K["ESC"])

hz.key(app, L["t"])
check("T turns the screen off now (12/24 h moved to H)", app.dark)
tick(minutes=89, seconds=59)
check("not yet at 07:29:59", app.ringing is None)
tick(seconds=1)
check("rings at 07:30, screen back on", app.ringing is not None and not app.dark)
check("speaker plays, notice posted", spk.playing is not None and os.path.exists(notice))
check("ringing keeps the screen on, and flashes", app.keep_awake() and app.animated())
app.view = "options"
check("ringing shows over any screen", hz.frame(app).getpixel((160, 5)) == w.T["desktop"])
hz.key(app, L["o"])
check("other keys don't leave the alarm", app.ringing is not None)
hz.key(app, K["SPACE"])
check("Space snoozes", app.ringing is None and spk.playing is None and not os.path.exists(notice) and "Snoozed" in app.tip)
app.view = "main"
tick(minutes=8, seconds=59)
check("not before the snooze ends", app.ringing is None)
tick(seconds=1)
check("rings again after 9 minutes", app.ringing is not None)
hz.key(app, K["ENTER"])
check("OK stops; a daily alarm stays on", app.ringing is None and a["enabled"])

# behind other apps: keeps checking every second, Stop from the notice
app.on_shell(["pause"])
check("behind: ticks once a second", abs(app.target_fps() - 1) < 1e-9)
wall.t = dt.datetime(2026, 12, 29, 7, 29, 59); app.last_check = wall.t
tick(seconds=1)
check("rings behind other apps, with a notice", app.ringing is not None and os.path.exists(notice))
app.on_shell(["action", "ring", "stop"])
check("Stop chip works", app.ringing is None and not os.path.exists(notice))
app.on_shell(["resume"])

# one-off alarm, auto-stop
hz.key(app, L["a"], L["n"], D[1], D[2], D[0], D[0], K["ESC"], K["ESC"])
b = app.s["alarms"][1]
wall.t = dt.datetime(2026, 12, 29, 11, 59, 59); app.last_check = wall.t
tick(seconds=1); hz.key(app, K["ENTER"])
check("a one-off alarm turns itself off", not b["enabled"])
b["enabled"] = True
wall.t = dt.datetime(2026, 12, 30, 11, 59, 59); app.last_check = wall.t
tick(seconds=1); app.ring_started -= 11 * 60; tick(seconds=1)
check("stops by itself after 10 minutes", app.ringing is None and "by itself" in app.tip)

# bedside, 12/24 h
hz.key(app, L["b"]); hz.frame(app)
app.clock.skip(1000); app.tick()
check("bedside keeps the screen on", app.s["bedside"] and not app.dark)
hz.key(app, L["b"]); hz.key(app, L["h"]); hz.frame(app)
check("H: 12-hour clock", not app.s["h24"] and app.fmt(19, 5) == "7:05 PM")
hz.key(app, L["h"])

# setup lives in Options now
hz.key(app, L["s"])
check("S opens the setup in Options", app.view == "options" and app.options()[0].label == "Grove units")
app.opt_sel = 0
hz.key(app, L["c"], L["c"], L["c"])
check("units: both on a hub, Grove port opened", app.s["units"] == "both" and app.pins is not None)
labels = [o.label for o in app.options()]
app.opt_sel = labels.index("Test buzzer (OK)"); hz.key(app, K["ENTER"])
check("test buzzer drives the pin", app.pins.playing)
app.opt_sel = labels.index("Test speaker (OK)"); hz.key(app, K["ENTER"])
check("test speaker plays, pins quiet", spk.playing is not None and not app.pins.playing)
app.opt_sel = 0; hz.key(app, L["c"])
check("units: none closes the port", app.pins is None)
hz.key(app, K["ESC"])
check("debug lines show the setup", any("units none" in s for s in app.debug_lines()))

# delete, quit
hz.key(app, L["a"]); app.sel = 1; hz.key(app, L["d"]); hz.frame(app); hz.key(app, K["ENTER"])
check("delete with the standard confirm", len(app.s["alarms"]) == 1)
hz.key(app, K["ESC"], K["ESC"]); hz.frame(app)
check("Esc asks first, warning alarms stop", app.confirm_quit and "Alarms only ring" in app.quit_lines()[0])
check("Esc again quits", app.handle(K["ESC"], 1) is False)
again = hz.make(M.APP)
check("settings survive a restart", len(again.s["alarms"]) == 1 and again.s["units"] == "none")

# the real speaker: a player that keeps failing is given up on
import importlib                                 # noqa: E402
out = importlib.reload(O)
sp = out.Speaker(); sp.cmd = ["false"]
sp.play(out.SOUND_PATTERNS["Beeps"])
import time                                      # noqa: E402
for _ in range(6):
    time.sleep(0.15); sp.tick()
check("a failing sound player stops being relaunched", sp.proc is None and sp.error and "false" in sp.error, sp.error)
check("text fits the house rules", not hz.problems(), hz.problems()[:3])
print(f"\nPython {sys.version.split()[0]}: {sum(results)}/{len(results)} passed")
sys.exit(0 if all(results) else 1)
