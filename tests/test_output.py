import os, sys, threading, time, struct, wave, io
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))
import output as O

class FakePin:
    def __init__(s): s.edges = []
    def high(s): s.edges.append((time.perf_counter_ns(), 1))
    def low(s): s.edges.append((time.perf_counter_ns(), 0))
    def close(s): pass

def measure(segments, secs=0.25):
    pin = FakePin()
    O.open_pin = lambda pin_=14: (pin, "fast")
    a, b = O.multiprocessing.Pipe()
    t = threading.Thread(target=O._worker, args=(b,), daemon=True); t.start()
    assert a.recv()[0] == "ready"
    a.send(("play", segments)); time.sleep(secs); a.send(("stop",)); time.sleep(0.05); a.send(("quit",)); t.join(1)
    rises = [ts for ts, lv in pin.edges if lv == 1]
    highs = []
    for (t0, l0), (t1, l1) in zip(pin.edges, pin.edges[1:]):
        if l0 == 1 and l1 == 0: highs.append(t1 - t0)
    periods = [b - a for a, b in zip(rises, rises[1:]) if b - a < 5_000_000]
    return pin, periods, highs

# A steady 4 kHz buzzer tone
pin, periods, highs = measure([(250_000, 125_000, 1000, False)])
p = sorted(periods)[len(periods) // 2]; h = sorted(highs)[len(highs) // 2]
print(f"buzzer tone: median {1e9/p:.0f} Hz (want 4000), duty {h/p:.0%} (want 50%), {len(periods)} cycles")
# Vibration: 20 kHz at 45%, after the gentle ramp
pin, periods, highs = measure([(50_000, 22_500, 1000, True)], secs=0.8)
med = lambda xs: sorted(xs)[len(xs) // 2]
p = med(periods)
start = med([h / q for h, q in zip(highs[:50], periods[:50])])
end = med([h / q for h, q in zip(highs[-200:], periods[-200:])])
print(f"vibration: {1e9/p:.0f} Hz (want 20000), starts at {start:.0%} duty (gentle), settles at {end:.0%} (want 45%)")
# Stop leaves the pin low, and silence segments really are silent
pin, *_ = measure([(0, 0, 200, False)])
print("silence keeps the pin low:", all(lv == 0 for _, lv in pin.edges))
pin, *_ = measure([(250_000, 125_000, 50, False)], secs=0.12)
print("pin low after stop:", pin.edges[-1][1] == 0)

# plan(): what each setup sends
pat = O.SOUND_PATTERNS["Beeps"]
summ = lambda segs: sorted({(round(1e9/per) if per else 0, round(h/per, 2) if per else 0) for per, h, ms, r in segs})
print("buzzer only     :", summ(O.plan(pat, "buzzer", True, True, 0.45)))
print("vibrator only   :", summ(O.plan(pat, "vibrator", True, True, 0.45)))
print("both, sound on  :", summ(O.plan(pat, "both", True, True, 0.45)))
print("both, silent    :", summ(O.plan(pat, "both", False, True, 0.45)))
print("no units        :", O.plan(pat, "none", True, True, 0.45))
print("slow fallback caps pitch:", summ(O.plan(pat, "buzzer", True, False, 0.45, fast=False)))
# Speaker WAV is valid
w = wave.open(io.BytesIO(O.wav_bytes(pat, seconds=3)))
print(f"speaker wav: {w.getframerate()} Hz, {w.getnframes()/w.getframerate():.1f} s, {w.getnchannels()} ch")
