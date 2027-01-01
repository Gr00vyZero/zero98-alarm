#!/usr/bin/env python3
"""
Zero98 Alarm: a clock and alarms for the CardputerZero that ring on the built-in
speaker, an M5Stack Buzzer unit and/or a Vibrator unit on the Grove port.

Clock:    A alarms   B bedside (screen stays on)   S setup   H 12/24 h   Esc quit
Alarms:   OK edit   N new   Space on/off   D delete   Esc back
Ringing:  OK stop   Space snooze
          O options  W theme  T screen off  Ctrl+D debug

Alarms ring behind other apps too, with Snooze and Stop in a notice.
"""
import datetime as dt
import math
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import alarms as A      # noqa: E402
import output as O      # noqa: E402
import shell as S       # noqa: E402
import win98 as w       # noqa: E402
import zero98 as Z      # noqa: E402
from zero98 import K, L, UP, DOWN, LEFT, RIGHT, OK, DIGIT   # noqa: E402

w.use_icon(os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "icon16.png"))
W = Z.W
UNITS = [("none", "None (speaker only)"), ("buzzer", "Buzzer"), ("vibrator", "Vibrator"),
         ("both", "Both, on a hub")]
SNOOZES = [5, 9, 10, 15, 20]
RING_FOR = [5, 10, 15, 30]
NIGHT = (150, 70, 40)            # bedside clock colour: easy on dark-adapted eyes


class BuzzAlarm(Z.App):
    APP_ID = "zero98-alarm"
    OLD_IDS = ("buzz-alarm",)         # its name before Zero98: settings move over once
    NAME = "Zero98 Alarm"
    DEFAULTS = {"alarms": [], "units": "none", "strength": 0.45, "h24": True, "bedside": False, "ring_for": 10}
    BACKGROUND = True                  # alarms ring while you use other apps
    CONFIRM_QUIT = True
    HEARTBEAT = 1                      # behind other apps, check the alarms every second
    FPS, FPS_LOW = 4, 2                # the ringing dialog flashes
    EDIT_ROWS = ["time", "repeat", "label", "sound", "speaker", "buzzer", "vibrate", "snooze"]
    HELP = [("Clock", None), ("A", "Alarms"), ("B", "Bedside: dim clock, screen stays on"), ("S", "Setup (in Options)"),
            ("H", "12 / 24 hour clock"),
            ("Alarms", None), ("OK", "Edit"), ("N", "New alarm"), ("Space", "On / off"), ("D", "Delete"),
            ("Editing", None), ("Z / C", "Change (hold: 5 min steps)"), ("0-9", "Type a time: 0730"),
            ("1-7", "On Repeat: Mon to Sun"), ("P", "Preview the sound"),
            ("Ringing", None), ("OK", "Stop"), ("Space", "Snooze")]

    def __init__(self, screen, kb, shell, speaker=None, now=time.monotonic, wall=dt.datetime.now):
        self.speaker, self.wall = speaker or O.Speaker(), wall
        super().__init__(screen, kb, shell, now)

    def setup(self):
        for a in self.s["alarms"]:
            for k, v in A.new_alarm().items():
                a.setdefault(k, v)
        self.sel, self.row, self.alarm, self.typed = 0, 0, None, ""
        self.ringing, self.ring_started, self.flash = None, 0.0, False
        self.last_check = self.wall()
        self.port, self.pins, self.port_warning = None, None, None
        self.testing_until = 0.0
        self.apply_units()

    # -- outputs -------------------------------------------------------------------
    def apply_units(self):
        """Open or close the Grove port and pin driver to match the setup."""
        want = self.s["units"] != "none"
        if want and not self.pins:
            self.port = O.GrovePort()
            self.port_warning = self.port.warning
            self.pins = O.PinDriver()
            if self.pins.error:
                self.port_warning = "Can't drive the Grove pin: " + self.pins.error[:30]
        elif not want and self.pins:
            self.release_units()

    def release_units(self):
        if self.pins:
            self.pins.close()
            self.pins = None
        if self.port:
            self.port.close()
            self.port = None
        self.port_warning = None

    def start_outputs(self, alarm, seconds=None):
        pattern = O.SOUND_PATTERNS.get(alarm.get("sound"), O.SOUND_PATTERNS["Beeps"])
        if self.pins and not self.pins.error:
            self.pins.play(O.plan(pattern, self.s["units"], alarm.get("buzzer"), alarm.get("vibrate"),
                                  self.s["strength"], self.pins.fast))
        if alarm.get("speaker"):
            self.speaker.play(pattern)
        self.testing_until = time.monotonic() + seconds if seconds else 0.0

    def stop_outputs(self):
        if self.pins:
            self.pins.stop()
        self.speaker.stop()
        self.testing_until = 0.0

    def fmt(self, h, m, with_ampm=True):
        if self.s["h24"]:
            return f"{h:02d}:{m:02d}"
        ap = "AM" if h < 12 else "PM"
        return f"{(h % 12) or 12}:{m:02d}" + (f" {ap}" if with_ampm else "")

    # -- ringing ---------------------------------------------------------------------
    def ring(self, alarm):
        if self.ringing:
            return
        self.stop_outputs()
        self.ringing, self.ring_started = alarm, time.monotonic()
        self.start_outputs(alarm)
        self.wake()                                  # the screen comes on for it
        when = self.fmt(alarm["hour"], alarm["minute"])
        S.post_notice("ring", f"{when}  {alarm['label']}", "Alarm ringing",
                      [("snooze", f"Snooze {alarm['snooze']} min"), ("stop", "Stop")], "critical")
        self.shell.toast(f"Alarm {when}: {alarm['label']}")
        self.log(f"ringing: {when}")

    def stop_ring(self, snooze=False):
        a = self.ringing
        if not a:
            return
        self.stop_outputs()
        S.remove_notice("ring")
        if snooze:
            t = A.snooze(a, self.wall())
            self.say(f"Snoozed until {self.fmt(t.hour, t.minute)}", "warn", 3)
        else:
            A.after_ring(a)
            self.say("Alarm stopped", "ok")
        self.ringing = None
        self.last_input = self.now()
        self.save()

    def check_alarms(self):
        now = self.wall()
        for a in A.due(self.s["alarms"], self.last_check, now):
            self.ring(a)
            break
        self.last_check = now
        if self.ringing and time.monotonic() - self.ring_started > self.s["ring_for"] * 60:
            self.stop_ring(snooze=False)
            self.say("Alarm stopped by itself after ringing", "warn", 6)
        if self.testing_until and time.monotonic() > self.testing_until:
            self.stop_outputs()
        if self.ringing or self.testing_until:
            self.speaker.tick()

    # -- hooks -------------------------------------------------------------------------
    def animated(self):
        return self.ringing is not None

    def keep_awake(self):
        return bool(self.ringing) or (self.s["bedside"] and self.view == "main")

    def on_tick(self, now):
        self.check_alarms()

    def on_notice_action(self, action, tag="now"):
        if tag == "ring":
            self.stop_ring(snooze=action == "snooze")

    def quit_lines(self):
        return ["Alarms only ring while", "Zero98 Alarm is running."] + (
            ["Use Fn+Tab to keep it running."] if Z.under_gh0st() else [])

    def app_options(self):
        s = self

        def units(step):
            keys = [k for k, _ in UNITS]
            s.s["units"] = keys[(keys.index(s.s["units"]) + step) % len(keys)]
            s.stop_outputs()
            s.release_units()
            s.apply_units()

        def strength(step):
            s.s["strength"] = round(min(0.6, max(0.3, s.s["strength"] + 0.05 * step)), 2)

        def ring_for(step):
            i = RING_FOR.index(s.s["ring_for"]) if s.s["ring_for"] in RING_FOR else 1
            s.s["ring_for"] = RING_FOR[(i + step) % len(RING_FOR)]

        def test(kind):
            def go(step):
                u = s.s["units"]
                if kind != "speaker" and u == "none":
                    return s.say("Pick which Grove units are plugged in first", "warn")
                if kind == "buzzer" and u == "vibrator":
                    return s.say("Setup says only a vibrator is plugged in", "warn")
                if kind == "vibrate" and u == "buzzer":
                    return s.say("Setup says only a buzzer is plugged in", "warn")
                if kind == "speaker" and not s.speaker.available():
                    return s.say("No sound player found", "error")
                s.stop_outputs()
                s.start_outputs(dict(A.new_alarm(), sound="Beeps", speaker=kind == "speaker",
                                     buzzer=kind == "buzzer", vibrate=kind == "vibrate"), seconds=3)
                s.say("Testing for 3 seconds")
            return go

        def flip(key, then=None):
            def go(step):
                s.s[key] = not s.s[key]
            return go

        return [
            Z.Option("units", "Grove units", lambda: dict(UNITS)[s.s["units"]], units,
                     "Shared pin with a hub: the buzzer also vibrates."
                     if s.s["units"] == "both" else (s.port_warning or "What's plugged into the Grove port.")),
            Z.Option("strength", "Vibration", lambda: f"{int(s.s['strength'] * 100)}% strength", strength,
                     "How hard the vibrator runs (it draws a lot)."),
            Z.Option("ring_for", "Stop after", lambda: f"{s.s['ring_for']} min ringing", ring_for,
                     "An alarm nobody answers stops by itself."),
            Z.Option("h24", "Clock", lambda: "24 hour" if s.s["h24"] else "12 hour", flip("h24"), "H on the clock too."),
            Z.Option("bedside", "Bedside mode", lambda: Z.on_off(s.s["bedside"]), flip("bedside"),
                     "A dim clock that keeps the screen on."),
            Z.Option("test_buzzer", "Test buzzer (OK)", lambda: "", test("buzzer"), "Three seconds of beeps."),
            Z.Option("test_vibe", "Test vibrator (OK)", lambda: "", test("vibrate"), "Three seconds of buzzing."),
            Z.Option("test_speaker", "Test speaker (OK)", lambda: "" if s.speaker.available() else "none found",
                     test("speaker"), s.speaker.error or "Three seconds on the built-in speaker."),
        ]

    def hw_lines(self):
        nxt = A.next_of_all(self.s["alarms"], self.wall())
        pins = self.pins
        return [f"units {self.s['units']}  strength {self.s['strength']}",
                f"pin driver {'fast' if pins and pins.fast else ('slow' if pins else 'off')}"
                + (f"  error {pins.error}" if pins and pins.error else ""),
                "grove: " + (self.port_warning or "ok"),
                f"grove_fun {O._read('grove_fun')}  grove_5v_out {O._read('grove_5v_out')}",
                f"speaker {self.speaker.cmd[0] if self.speaker.cmd else 'none'}"
                + (f"  {self.speaker.error}" if self.speaker.error else ""),
                f"alarms {len(self.s['alarms'])}, {sum(a['enabled'] for a in self.s['alarms'])} on"
                + (f"  next {nxt[0]:%a %H:%M}" if nxt else ""),
                f"ringing {'yes' if self.ringing else 'no'}  bedside {'on' if self.s['bedside'] else 'off'}"]

    def debug_lines(self):
        return self.hw_lines()

    def diag_lines(self):
        return self.hw_lines() + [f"time now {self.wall():%Y-%m-%d %H:%M:%S} (local)"]

    def on_close(self):
        self.stop_outputs()
        if self.ringing:
            S.remove_notice("ring")
        self.release_units()

    # -- keys ----------------------------------------------------------------------------
    def handle(self, code, value):
        if self.ringing and value == 1:                  # a ringing alarm answers first
            self.last_input = self.now()
            if self.dark:
                self.wake()
            if code in OK:
                self.stop_ring(snooze=False)
            elif code == K["SPACE"]:
                self.stop_ring(snooze=True)
            return True
        if self.ringing:
            return True
        return super().handle(code, value)

    def key_main(self, code, value):
        if value != 1:
            return True
        if code == L["a"]:
            self.view, self.sel = "list", 0
        elif code == L["s"]:
            self.back_view, self.view, self.opt_sel = "main", "options", 0
        elif code == L["b"]:
            self.s["bedside"] = not self.s["bedside"]
            self.save()
            self.say("Bedside: screen stays on" if self.s["bedside"] else "Bedside off: screen can sleep")
        elif code == L["h"]:
            self.s["h24"] = not self.s["h24"]
            self.save()
        else:
            return super().key_main(code, value)
        return True

    def key_list(self, code, value):
        als = self.s["alarms"]
        n = len(als) + 1
        if code in UP:
            self.sel = (self.sel - 1) % n
        elif code in DOWN:
            self.sel = (self.sel + 1) % n
        if value != 1:
            return True
        cur = als[self.sel] if self.sel < len(als) else None
        if code == K["ESC"]:
            self.view = "main"
        elif code == L["n"] or (code in OK and not cur):
            nxt = self.wall() + dt.timedelta(hours=1)
            a = A.new_alarm(nxt.hour, 0)
            als.append(a)
            self.save()
            self.alarm, self.row, self.typed, self.view = a, 0, "", "edit"
            self.sel = len(als) - 1
        elif cur and code in OK:
            self.alarm, self.row, self.typed, self.view = cur, 0, "", "edit"
        elif cur and code == K["SPACE"]:
            cur["enabled"] = not cur["enabled"]
            cur["snooze_until"] = None
            self.save()
            t = A.next_ring(cur, self.wall())
            self.say(f"On: rings {A.until_text(t, self.wall())}" if t else "Off", "ok" if t else "info")
        elif cur and code == L["d"]:
            self.confirm([f"Delete {self.fmt(cur['hour'], cur['minute'])} {cur['label']}?", "This can't be undone."],
                         lambda: self.delete(cur))
        return True

    def delete(self, a):
        self.s["alarms"].remove(a)
        self.sel = max(0, min(self.sel, len(self.s["alarms"])))
        self.save()
        self.say("Alarm deleted")

    def key_edit(self, code, value):
        a = self.alarm
        row = self.EDIT_ROWS[self.row]
        if code in UP:
            self.row, self.typed = (self.row - 1) % len(self.EDIT_ROWS), ""
            return True
        if code in DOWN:
            self.row, self.typed = (self.row + 1) % len(self.EDIT_ROWS), ""
            return True
        step = 1 if code in RIGHT else -1 if code in LEFT else 0
        if step:
            if row == "time":
                total = (a["hour"] * 60 + a["minute"] + step * (5 if value == 2 else 1)) % 1440
                a["hour"], a["minute"] = divmod(total, 60)
            elif row == "repeat":
                if value == 2:
                    return True
                order = ["once", "daily", "weekdays", "weekends"]
                cur = next((k for k in order if sorted(a["days"]) == A.REPEATS[k]), None)
                i = order.index(cur) if cur in order else -1
                a["days"] = list(A.REPEATS[order[(i + step) % len(order)]])
            elif row == "sound":
                i = A.SOUNDS.index(a["sound"]) if a["sound"] in A.SOUNDS else 0
                a["sound"] = A.SOUNDS[(i + step) % len(A.SOUNDS)]
            elif row in ("speaker", "buzzer", "vibrate"):
                if value == 2:
                    return True
                a[row] = not a[row]
            elif row == "snooze":
                i = SNOOZES.index(a["snooze"]) if a["snooze"] in SNOOZES else 1
                a["snooze"] = SNOOZES[(i + step) % len(SNOOZES)]
            a["snooze_until"] = None
            a["enabled"] = True
            self.save()
            return True
        if value != 1:
            return True
        if code == K["ESC"]:
            self.stop_outputs()
            self.view = "list"
            t = A.next_ring(a, self.wall())
            if t:
                self.say(f"Rings {A.until_text(t, self.wall())}", "ok")
        elif row == "time" and code in DIGIT:
            self.typed = (self.typed + str(DIGIT[code]))[-4:]
            if len(self.typed) == 4:
                h, m = int(self.typed[:2]), int(self.typed[2:])
                if h < 24 and m < 60:
                    a["hour"], a["minute"], a["enabled"], a["snooze_until"] = h, m, True, None
                    self.save()
                else:
                    self.say("Not a time - type 4 digits like 0730", "warn")
                self.typed = ""
        elif row == "repeat" and code in DIGIT and 1 <= DIGIT[code] <= 7:
            d = DIGIT[code] - 1
            a["days"] = sorted(set(a["days"]) ^ {d})
            a["enabled"], a["snooze_until"] = True, None
            self.save()
        elif row == "label" and code in OK:
            self.start_entry("Alarm label", self.labelled, a["label"], "Alarm label", 20)
        elif code == L["p"]:
            self.stop_outputs()
            self.start_outputs(a, seconds=4)
            self.say("Playing a 4-second preview")
        return True

    def labelled(self, ok, text):
        if ok and text.strip():
            self.alarm["label"] = text.strip()
            self.save()

    # -- screens ---------------------------------------------------------------------------
    def render(self):
        if self.ringing:
            a, now = self.ringing, self.wall()
            self.flash = not self.flash
            img, _ = w.dialog("Alarm", "error" if self.flash else "warning",
                              [f"{self.fmt(a['hour'], a['minute'])}  {a['label']}", f"It's {self.fmt(now.hour, now.minute)}."],
                              ["OK  Stop", f"Space  Snooze {a['snooze']}m"])
            return img
        return super().render()

    def analog(self, d, cx, cy, r, now):
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=w.T["window"], outline=w.T["dkshadow"])
        w.bevel(d, (cx - r - 2, cy - r - 2, cx + r + 2, cy + r + 2), "sunken")
        for i in range(12):
            a = math.radians(i * 30)
            r0 = r - (7 if i % 3 == 0 else 4)
            d.line((cx + r0 * math.sin(a), cy - r0 * math.cos(a), cx + (r - 2) * math.sin(a), cy - (r - 2) * math.cos(a)),
                   fill=w.T["text"], width=2 if i % 3 == 0 else 1)
        for frac, length, width, role in (((now.hour % 12 + now.minute / 60) / 12, 0.5, 4, "text"),
                                          ((now.minute + now.second / 60) / 60, 0.75, 3, "text"),
                                          (now.second / 60, 0.85, 1, "error")):
            a = math.radians(frac * 360)
            d.line((cx, cy, cx + r * length * math.sin(a), cy - r * length * math.cos(a)), fill=w.T[role], width=width)
        d.ellipse((cx - 3, cy - 3, cx + 3, cy + 3), fill=w.T["text"])


    def property_rows(self, d, rows, sel):
        """rows: (label, value, enabled, kind) with kind 'combo' or 'check'. Scrolls, 6 at a time."""
        top, count = w.CLIENT_TOP + 1, 6
        first = min(max(0, sel - count // 2), max(0, len(rows) - count))
        right = W - (19 if len(rows) > count else 7)
        for i in range(first, min(len(rows), first + count)):
            y = top + (i - first) * 18
            label, value, enabled, kind = rows[i]
            selected = i == sel
            if kind == "check":
                w.checkbox(d, 10, y + 2, value, enabled)
                if selected:
                    d.rectangle((26, y + 1, 28 + w.text_w(d, label) + 2, y + 15), outline=w.T["text"])
                w.text(d, 29, y + 2, label, "text" if enabled else "gray")
            else:
                w.text(d, 10, y + 2, label + ":", "text" if enabled else "gray")
                x0, x1 = 112, right
                w.field(d, (x0, y, x1, y + 16), "window" if enabled else "face")
                b = (x1 - 14, y + 2, x1 - 2, y + 14)
                d.rectangle(b, fill=w.T["face"])
                w.bevel(d, b, "raised")
                cx, cy = (b[0] + b[2]) // 2, (b[1] + b[3]) // 2
                d.polygon([(cx - 3, cy - 1), (cx + 3, cy - 1), (cx, cy + 2)], fill=w.T["text"] if enabled else w.T["gray"])
                if selected and enabled:
                    d.rectangle((x0 + 3, y + 3, b[0] - 2, y + 13), fill=w.T["sel"])
                w.text(d, x0 + 6, y + 2, w.fit(d, value, w.FONT, b[0] - x0 - 10),
                       "sel_text" if (selected and enabled) else ("text" if enabled else "gray"))
        if len(rows) > count:
            w.scrollbar(d, W - 18, top, top + count * 18 - 2, first, count, len(rows))

    def render_main(self):
        now = self.wall()
        img, d = self.chrome()
        top = w.CLIENT_TOP
        t = self.fmt(now.hour, now.minute, with_ampm=False)
        nxt = A.next_of_all(self.s["alarms"], now)
        if self.s["bedside"]:                                   # a dim LCD, whatever the theme
            box = (6, top + 2, W - 7, w.client_bottom(2) - 2)
            w.field(d, box)
            d.rectangle((box[0] + 2, box[1] + 2, box[2] - 2, box[3] - 2), fill=(6, 6, 8))
            f = w.font(64, True)
            l, tt, rr, b = w.bbox(t, f)
            w.stamp(img, (W - (rr - l)) // 2 - l, box[1] + 8, t, NIGHT, f)
            line = now.strftime("%a %d %b")
            if nxt:
                line += f"   alarm {self.fmt(nxt[0].hour, nxt[0].minute)}"
            w.centered(d, box[3] - 22, line, w.FONT, NIGHT)
            self.status(d, ["A alarms  B bedside off  S setup", "H 12/24h  O options  Esc quit"])
            return img
        self.analog(d, 58, top + 55, 46, now)
        disp = t + ("" if self.s["h24"] else (" AM" if now.hour < 12 else " PM"))
        w.display(d, (118, top + 6, 313, top + 46), disp, w.font(28, True))
        w.text(d, 120, top + 54, now.strftime("%A %d %B"), "text")
        if self.port_warning:
            w.icon_warning(d, 120, top + 74, 14)
            w.text(d, 138, top + 75, w.fit(d, self.port_warning, w.FONT, 174), "error")
        elif nxt:
            t2, a = nxt
            w.text(d, 120, top + 74, w.fit(d, f"Next: {self.fmt(t2.hour, t2.minute)} {a['label']}", w.FONT, 192), "ok")
            w.text(d, 120, top + 90, A.until_text(t2, now), "gray")
        else:
            w.text(d, 120, top + 74, "No alarms set", "gray")
        self.status(d, ["A alarms  B bedside  S setup", "H 12/24h  O options  Esc quit"])
        return img

    def status_right(self):
        if self.view == "main" and self.s["bedside"]:
            return "Bedside", "warn"
        if self.view == "list":
            return f"{sum(1 for a in self.s['alarms'] if a['enabled'])} on", None
        if self.view == "edit":
            return ("On", "ok") if self.alarm["enabled"] else ("Off", None)
        return None, None

    def render_list(self):
        now = self.wall()
        als = self.s["alarms"]
        img, d = self.chrome(self.NAME + " - Alarms")
        rows = []
        for a in als:
            t = self.fmt(a["hour"], a["minute"])
            snz = " (snoozed)" if a.get("snooze_until") and A.next_ring(a, now) else ""
            rows.append((f"{t}  {a['label']}{snz}", ("On  " if a["enabled"] else "Off  ") + A.repeat_text(a["days"]),
                         a["enabled"], "ok" if a["enabled"] else "gray"))
        rows.append(("+ New alarm", "", True, "info"))
        w.listview(d, (6, w.CLIENT_TOP + 2, W - 7, w.client_bottom(2) - 2), rows, self.sel)
        self.status(d, ["OK edit  N new  Space on/off", "D delete  O options  Esc back"])
        return img

    def render_edit(self):
        a = self.alarm
        img, d = self.chrome(self.NAME + " - Edit alarm")
        units = self.s["units"]
        tval = self.fmt(a["hour"], a["minute"])
        if self.typed:
            tval = (self.typed + "----")[:4]
            tval = f"{tval[:2]}:{tval[2:]}"
        rows = [("Time", tval, True, "combo"), ("Repeat", A.repeat_text(a["days"]), True, "combo"),
                ("Label", a["label"], True, "combo"), ("Sound", a["sound"], True, "combo"),
                ("Speaker", a["speaker"], True, "check"),
                ("Buzzer unit", a["buzzer"], units in ("buzzer", "both"), "check"),
                ("Vibrate", a["vibrate"], units in ("vibrator", "both"), "check"),
                ("Snooze", f"{a['snooze']} min", True, "combo")]
        self.property_rows(d, rows, self.row)
        row = self.EDIT_ROWS[self.row]
        tip_line = {"time": "Z/C change, or type 0730", "repeat": "Z/C presets  1-7 Mon-Sun",
                    "label": "OK edit the label"}.get(row, "F/X pick  Z/C change")
        if row in ("buzzer", "vibrate") and units == "none":
            tip_line = "Pick Grove units in Setup (S) first"
        self.status(d, [tip_line, "P preview  Esc save and back"])
        return img


APP = BuzzAlarm

if __name__ == "__main__":
    Z.main(APP, sys.argv[1:])
