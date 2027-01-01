"""Store screenshots: python3 tools/screenshots.py"""
import datetime as dt, os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tests")); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness as hz
from harness import w
from shots_common import theme, save
import alarms as A
import main as M
T = dt.datetime(2026, 12, 28, 6, 42, 15)
imgs = []


def make(mode):
    theme(w, mode); app = hz.make(M.APP); app.wall = lambda: T
    a = A.new_alarm(7, 30); a.update(label="Wake up", days=[0, 1, 2, 3, 4])
    b = A.new_alarm(9, 0); b.update(label="Bins out", enabled=False)
    app.s["alarms"] = [a, b]; app.speaker.stop = lambda: None
    return app, a


app, a = make("light"); imgs.append(hz.frame(app))
app, a = make("dark"); app.view = "list"; imgs.append(hz.frame(app))
app, a = make("light"); app.view, app.alarm = "edit", a; imgs.append(hz.frame(app))
app, a = make("light"); app.ringing = a; imgs.append(app.render())
app, a = make("dark"); app.s["bedside"] = True; imgs.append(hz.frame(app))
theme(w, "auto"); save(ROOT, imgs)
