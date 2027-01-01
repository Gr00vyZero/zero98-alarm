"""Alarm outputs: the Grove buzzer and vibrator units, and the built-in speaker.

Both units take their signal on the Grove port's yellow wire, which is G14 in
UART mode, so with a hub they share it:
  * buzzer tone: a square wave at the tone's pitch (the buzzer is loudest
    near 4 kHz). A vibrator on the same pin runs at half power along with it.
  * vibration alone: 20 kHz PWM, which spins the motor but is above hearing,
    so a buzzer on the same pin stays quiet. The motor is ramped up gently
    and capped, because it draws a lot from the Grove 5V rail.
Waveforms are timed by writing the pin's registers directly (/dev/gpiomem)
from a process of their own, so the screen can't upset them.
"""
import ctypes
import math
import mmap
import multiprocessing
import os
import shutil
import struct
import subprocess
import tempfile
import time

PIN = 14
VIB_PWM_HZ = 20000

# Each sound is (pitch in Hz or 0 for silence, milliseconds), played in a loop.
# Pitches suit the buzzer; the speaker plays them two octaves lower.
SOUND_PATTERNS = {
    "Beeps": [(4000, 100), (0, 100)] * 4 + [(0, 600)],
    "Chirp": [(3400, 60), (4400, 60)] * 5 + [(0, 500)],
    "Rising": [(2600, 140), (0, 60), (3300, 140), (0, 60), (4000, 320), (0, 600)],
    "Tune": [(2093, 180), (2637, 180), (3136, 180), (4186, 420), (0, 700)],
}


# ------------------------------------------------------------- Grove port
LED = "/sys/class/leds/{}/brightness"


def _read(name):
    try:
        with open(LED.format(name)) as f:
            return 1 if int(f.read().strip()) else 0
    except (OSError, ValueError):
        return None


def _write(name, value):
    try:
        with open(LED.format(name), "w") as f:
            f.write(str(value))
        return True
    except OSError:
        return False


class GrovePort:
    """UART mode (yellow wire on G14) and 5V on while the app runs; put back after."""

    def __init__(self):
        self.restore, self.warning = [], None
        mode, power = _read("grove_fun"), _read("grove_5v_out")
        if mode == 1:
            if _write("grove_fun", 0):
                self.restore.append(("grove_fun", 1))
            else:
                self.warning = "Set the Grove port to UART in Settings > ExtPort"
        if power == 0:
            if _write("grove_5v_out", 1):
                self.restore.append(("grove_5v_out", 0))
                time.sleep(0.05)
            else:
                self.warning = "Turn Grove 5V on in Settings > ExtPort"

    def close(self):
        for name, value in reversed(self.restore):
            _write(name, value)
            time.sleep(0.03)


# ------------------------------------------------------------- the pin
class GpioMem:
    """Direct register access: fast and precise enough for a 4 kHz tone."""
    GPSET0, GPCLR0 = 0x1C, 0x28

    def __init__(self, pin):
        fd = os.open("/dev/gpiomem", os.O_RDWR | os.O_SYNC)
        try:
            self.mm = mmap.mmap(fd, 4096, mmap.MAP_SHARED, mmap.PROT_READ | mmap.PROT_WRITE)
        finally:
            os.close(fd)
        self.bit, self.shift = 1 << pin, (pin % 10) * 3
        self.set = ctypes.c_uint32.from_buffer(self.mm, self.GPSET0)
        self.clr = ctypes.c_uint32.from_buffer(self.mm, self.GPCLR0)
        self.fsel = ctypes.c_uint32.from_buffer(self.mm, 4 * (pin // 10))
        self.saved = (self.fsel.value >> self.shift) & 7     # e.g. UART mode, put back on exit
        self.clr.value = self.bit
        self.fsel.value = (self.fsel.value & ~(7 << self.shift)) | (1 << self.shift)
        self.clr.value = self.bit

    def high(self):
        self.set.value = self.bit

    def low(self):
        self.clr.value = self.bit

    def close(self):
        self.clr.value = self.bit
        self.fsel.value = (self.fsel.value & ~(7 << self.shift)) | (self.saved << self.shift)
        del self.set, self.clr, self.fsel
        self.mm.close()


class GpiodPin:
    """Fallback when /dev/gpiomem is missing: slower, so tones stay below ~3 kHz."""

    def __init__(self, pin):
        import gpiod
        self.pin, self.v2 = pin, hasattr(gpiod, "request_lines")
        chip = "/dev/gpiochip0"
        if self.v2:
            from gpiod.line import Direction, Value
            self.Value = Value
            self.req = gpiod.request_lines(chip, consumer="zero98-alarm", config={
                pin: gpiod.LineSettings(direction=Direction.OUTPUT, output_value=Value.INACTIVE)})
        else:
            self.req = gpiod.Chip(chip).get_line(pin)
            self.req.request(consumer="zero98-alarm", type=gpiod.LINE_REQ_DIR_OUT, default_vals=[0])

    def high(self):
        self.req.set_value(self.pin, self.Value.ACTIVE) if self.v2 else self.req.set_value(1)

    def low(self):
        self.req.set_value(self.pin, self.Value.INACTIVE) if self.v2 else self.req.set_value(0)

    def close(self):
        self.low()
        self.req.release()


def open_pin(pin=PIN):
    try:
        return GpioMem(pin), "fast"
    except OSError:
        return GpiodPin(pin), "slow"


# ------------------------------------------------------- waveform process
def plan(pattern, units, buzzer, vibrate, strength, fast=True):
    """Turn a sound pattern into pin segments: (period_ns, high_ns, ms, ramp).
    Silence is (0, 0, ms, False). Only vibration ramps up, never a tone.

    units: "none", "buzzer", "vibrator" or "both" (on a hub)."""
    use_buzzer = buzzer and units in ("buzzer", "both")
    use_vib = vibrate and units in ("vibrator", "both")
    if not (use_buzzer or use_vib):
        return []
    vib_hz = VIB_PWM_HZ if fast else 1000
    out = []
    for hz, ms in pattern:
        if hz and use_buzzer:
            if not fast:
                hz = min(hz, 3000)
            period = int(1e9 / hz)
            out.append((period, period // 2, ms, False))
        elif hz and use_vib:
            period = int(1e9 / vib_hz)
            out.append((period, int(period * strength), ms, True))
        else:
            out.append((0, 0, ms, False))
    return out


def _worker(conn):
    pin, speed = None, None
    try:
        pin, speed = open_pin()
        conn.send(("ready", speed))
    except Exception as e:                      # no access: report and idle
        conn.send(("error", str(e)))
    segments, i, started = [], 0, False
    ramp_until = 0.0
    while True:
        if not segments:
            if pin:
                pin.low()
            msg = conn.recv()
        elif conn.poll():
            msg = conn.recv()
        else:
            msg = None
        if msg is not None:
            if msg[0] == "quit":
                break
            if msg[0] == "play":
                segments, i = msg[1], 0
                ramp_until = time.monotonic() + 0.4
            elif msg[0] == "stop":
                segments = []
            continue
        if not pin:
            segments = []
            continue
        period, high, ms, ramp = segments[i % len(segments)]
        i += 1
        end = time.perf_counter_ns() + ms * 1_000_000
        if not period:
            pin.low()
            while time.perf_counter_ns() < end:
                if conn.poll(0.005):
                    break
            continue
        t = time.perf_counter_ns()
        n = 0
        while t < end:
            h = high
            if ramp and time.monotonic() < ramp_until:
                h = int(high * (0.35 + 0.65 * (1 - (ramp_until - time.monotonic()) / 0.4)))
            pin.high()
            mark = t + h
            while time.perf_counter_ns() < mark:
                pass
            pin.low()
            t += period
            while time.perf_counter_ns() < t:
                pass
            n += 1
            if n % 64 == 0 and conn.poll():
                break
        pin.low()
    if pin:
        pin.close()


class PinDriver:
    """Owns the Grove pin in a process of its own."""

    def __init__(self):
        ctx = multiprocessing.get_context("fork")
        self.conn, child = ctx.Pipe()
        self.proc = ctx.Process(target=_worker, args=(child,), daemon=True)
        self.proc.start()
        self.error, self.fast = None, True
        if self.conn.poll(3):
            kind, info = self.conn.recv()
            if kind == "error":
                self.error = info
            else:
                self.fast = info == "fast"
        else:
            self.error = "pin driver didn't start"

    def play(self, segments):
        if segments:
            self.conn.send(("play", segments))
        else:
            self.stop()

    def stop(self):
        try:
            self.conn.send(("stop",))
        except OSError:
            pass

    def close(self):
        try:
            self.conn.send(("quit",))
        except OSError:
            pass
        self.proc.join(1)
        if self.proc.is_alive():
            self.proc.kill()


# ------------------------------------------------------------- speaker
def wav_bytes(pattern, seconds=30, rate=22050, octave_down=2, volume=0.6):
    """A WAV of the pattern repeated for `seconds`, softened square-ish tones."""
    import numpy as np
    parts = []
    for hz, ms in pattern:
        n = int(rate * ms / 1000)
        if not hz:
            parts.append(np.zeros(n))
            continue
        f = hz / (2 ** octave_down)
        t = np.arange(n) / rate
        wave = np.sin(2 * np.pi * f * t) + 0.3 * np.sin(6 * np.pi * f * t)
        edge = min(n // 2, int(rate * 0.004))                   # no clicks
        env = np.ones(n)
        if edge:
            env[:edge] = np.linspace(0, 1, edge)
            env[-edge:] = np.linspace(1, 0, edge)
        parts.append(wave * env / 1.3)
    one = np.concatenate(parts)
    reps = max(1, int(seconds * rate / max(1, len(one))))
    pcm = (np.tile(one, reps) * volume * 32767).astype("<i2").tobytes()
    head = struct.pack("<4sI4s4sIHHIIHH4sI", b"RIFF", 36 + len(pcm), b"WAVE", b"fmt ", 16, 1, 1,
                       rate, rate * 2, 2, 16, b"data", len(pcm))
    return head + pcm


class Speaker:
    PLAYERS = (["pw-play"], ["paplay"], ["aplay", "-q"])

    def __init__(self):
        self.cmd = next((c for c in self.PLAYERS if shutil.which(c[0])), None)
        self.proc, self.file = None, None
        self.fails, self.error = 0, None

    def available(self):
        return self.cmd is not None

    def play(self, pattern):
        self.stop()
        self.fails, self.error = 0, None
        if not self.cmd:
            return
        fd, self.file = tempfile.mkstemp(prefix="zero98-alarm-", suffix=".wav")
        with os.fdopen(fd, "wb") as f:
            f.write(wav_bytes(pattern))
        self.pattern = pattern
        self.proc = subprocess.Popen(self.cmd + [self.file], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def tick(self):
        """Restart the loop when the file has played out. A player that keeps failing
        (no sound server) is given up on after three tries instead of relaunched forever."""
        if self.proc and self.proc.poll() is not None and self.file:
            if self.proc.returncode != 0:
                self.fails += 1
                if self.fails >= 3:
                    self.error = f"{self.cmd[0]} failed (exit {self.proc.returncode})"
                    self.stop()
                    return
            else:
                self.fails = 0
            self.proc = subprocess.Popen(self.cmd + [self.file], stdout=subprocess.DEVNULL,
                                         stderr=subprocess.DEVNULL)

    def stop(self):
        if self.proc:
            self.proc.terminate()
            try:
                self.proc.wait(1)
            except subprocess.TimeoutExpired:
                self.proc.kill()
            self.proc = None
        if self.file:
            try:
                os.unlink(self.file)
            except OSError:
                pass
            self.file = None
