import datetime as dt, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))
import alarms as A
D = lambda *a: dt.datetime(*a)
ok = 0
def check(name, got, want):
    global ok
    assert got == want, f"{name}: got {got}, want {want}"
    ok += 1
mon = D(2026, 12, 28, 6, 0)               # a Monday
a = A.new_alarm(7, 30)
check("once, later today", A.next_ring(a, mon), D(2026, 12, 28, 7, 30))
check("once, already passed today -> tomorrow", A.next_ring(a, D(2026, 12, 28, 8)), D(2026, 12, 29, 7, 30))
check("exactly at the time -> next day", A.next_ring(a, D(2026, 12, 28, 7, 30)), D(2026, 12, 29, 7, 30))
w = dict(A.new_alarm(7, 0), days=A.REPEATS["weekdays"])
check("weekdays from Friday evening -> Monday", A.next_ring(w, D(2027, 1, 1, 20)), D(2027, 1, 4, 7, 0))
e = dict(A.new_alarm(9, 0), days=A.REPEATS["weekends"])
check("weekends from Monday -> Saturday", A.next_ring(e, mon), D(2027, 1, 2, 9, 0))
check("disabled never rings", A.next_ring(dict(a, enabled=False), mon), None)
s = A.new_alarm(7, 0); A.snooze(s, D(2026, 12, 28, 7, 0, 20))
check("snooze rings 9 min later", A.next_ring(s, D(2026, 12, 28, 7, 1)), D(2026, 12, 28, 7, 9, 20))
check("year rollover", A.next_ring(A.new_alarm(0, 5), D(2026, 12, 31, 23, 59)), D(2027, 1, 1, 0, 5))
check("leap day", A.next_ring(A.new_alarm(6, 0), D(2028, 2, 28, 7)), D(2028, 2, 29, 6, 0))
# due(): rings once at the right moment, catches a short stall, not a long absence
check("due at the minute", [x["id"] for x in A.due([a], D(2026, 12, 28, 7, 29, 59), D(2026, 12, 28, 7, 30, 0))], [a["id"]])
check("not due a second early", A.due([a], D(2026, 12, 28, 7, 29, 58), D(2026, 12, 28, 7, 29, 59)), [])
check("caught after a 40 s stall", len(A.due([a], D(2026, 12, 28, 7, 29, 40), D(2026, 12, 28, 7, 30, 20))), 1)
check("not rung hours late after the app was closed", A.due([a], D(2026, 12, 28, 6), D(2026, 12, 28, 9)), [])
x = A.new_alarm(7, 30); A.after_ring(x)
check("one-off switches off after ringing", x["enabled"], False)
y = dict(A.new_alarm(7, 30), days=[0]); A.after_ring(y)
check("repeating stays on", y["enabled"], True)
check("repeat text", [A.repeat_text(d) for d in ([], list(range(7)), [0,1,2,3,4], [5,6], [0,2,4])],
      ["Once", "Every day", "Weekdays", "Weekends", "Mon Wed Fri"])
check("until text", A.until_text(D(2026, 12, 28, 7, 30), mon), "in 1 h 30 min")
check("partial minute rounds up", A.until_text(D(2026, 12, 28, 7, 30), D(2026, 12, 28, 7, 28, 30)), "in 2 min")
print(f"alarm logic: {ok} checks passed")
