# Zero98 Alarm

*Formerly Buzz Alarm. Installing it replaces Buzz Alarm, and your settings come with it.*

A clock and alarms for the [M5Stack CardputerZero](https://docs.m5stack.com/en/CardputerZero) that ring on the built-in speaker, an M5Stack **Buzzer unit** (U132) and/or a **Vibrator unit** (U059).

![screenshot](store/screenshots/screenshot-0.png)

## Install
Download `zero98-alarm_1.2.2-1_arm64.deb` from [Releases](https://github.com/Gr00vyZero/zero98-alarm/releases), then on the CardputerZero:

```
sudo apt install ~/Downloads/zero98-alarm_1.2.2-1_arm64.deb
```

## Using it
| Screen | Keys |
|---|---|
| Clock | **A** alarms, **B** bedside mode (dim clock, screen stays on), **S** setup (in Options), **H** 12/24 h, **Esc** quit |
| Alarms | **OK** edit, **N** new, **Space** on/off, **D** delete |
| Edit | **F**/**X** pick a row, **Z**/**C** change it (or the Fn arrows). On *Time*, type 4 digits (`0730`). On *Repeat*, **1-7** toggle Mon-Sun. **P** previews, **Esc** saves |
| Ringing | **OK** stop, **Space** snooze. A ringing alarm turns the screen on and shows over any screen |

**Setup** (S, or O for Options): which Grove units are plugged in, vibration strength, how long an unanswered alarm rings, 12/24 hour clock, bedside mode, and a test for the buzzer, the vibrator and the speaker.

## The Grove units
Plug them into the CardputerZero's **own** Grove port (not a Cap's), then tell **Setup** what's there: Buzzer, Vibrator, or Both on a 1-to-3 hub. The app switches the port to UART mode and turns its 5V on while it runs, and puts both back on exit.

Both units take their signal on the yellow wire (G14), so on a hub they share it:
- **Sound:** a square wave at the tone's pitch, written straight to the pin's registers (`/dev/gpiomem`) from a process of its own, so it holds 4 kHz exactly. A vibrator on the hub runs at half power along with it.
- **Vibrate only:** 20 kHz PWM, which spins the motor but is above hearing, so the buzzer stays quiet.
- The motor draws over 400 mA, so it ramps up gently and its strength is capped at 60% to spare the Grove 5V rail.

## Running in the background
Alarms ring while Zero98 Alarm is running. On **Gh0st OS** it keeps running when you switch away (Fn+Tab) or the screen goes dark, and a ringing alarm posts a notification with **Snooze** and **Stop**. Quitting with Esc asks first. **Bedside mode** keeps the clock on screen all night, which is best with the charger plugged in.

Alarms are saved in `~/.config/zero98-alarm/settings.json`. No root needed.

## Look and the standard keys
A Windows 98 look, in light and dark, with the battery in the title bar (a bolt while charging, red under 15%). These keys work the same in every app in this set (Zero98 Groove, LoRa Scope, Torch, USB Files, Clicker, IR and Alarm):

| Key | Does |
|---|---|
| W | Theme: **Auto** (follows your Gh0st OS palette, light on the stock OS), **Light** or **Dark**, shared by every app |
| T | Turn the screen off now (any key wakes it) |
| O | Options: the app's own settings, then low power mode, performance info, screen off after, debug overlay, diagnostic report, controls and help, theme |
| Ctrl+D | Debug overlay: a system page (frame rate, battery, CPU temperature, the last key's code), then the app's own page, then off |
| Esc | Back, or quit |

While the app takes typed text, W, T and O need Ctrl, so those letters can be typed.

**Diagnostic report** (Options): a text file in `Documents` describing the device, the keyboard map, the battery, add-on buses and the app's own state, with passwords and tokens left out. Send it along when something goes wrong. A crash writes one too. The app's log is in `~/.cache/<app>/`.

**Low power mode** (Options): fewer frames a second, the screen off after 15 s, and less background work.

## Tests
Run on the device's Python (3.13), or any computer: `python3 tests/test_app.py` (the app, with stand-in hardware), `python3 tests/test_base.py` (the standard features every app shares) and `python3 tests/test_thread_names.py src/*.py`. `python3 tools/screenshots.py` remakes the Store screenshots.

## Build
`sh build_deb.sh` writes the package to `dist/`. Store listing details are in `app-builder.json`.

## Licence
MIT. See [LICENSE](LICENSE).
