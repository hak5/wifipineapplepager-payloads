"""Plays Root the Jungle on the WiFi Pineapple Pager. Started by payload.sh.

Screen: /dev/fb0, 222x480 RGB565, one slice per screen column, which is how the game stores its pictures.
Buttons: /dev/input/event0, else event1. Sound: /sys/class/leds/buzzer. Vibration: /sys/class/gpio/vibrator.
The game always runs at 30 steps a second; if the Pager can't draw that fast,
pictures are skipped rather than slowing the game down.
"""
import os
import signal
import struct
import sys
import time

STOPS = tuple(getattr(signal, name) for name in ("SIGTERM", "SIGHUP") if hasattr(signal, name))   # no SIGHUP on Windows

BUTTONS = {103: 1, 108: 2, 105: 4, 106: 8, 305: 16, 304: 32}    # up down left right A B
EVENT = struct.Struct("llHHi")
FB = os.environ.get("JNG_FB", "/dev/fb0")
INPUT = os.environ.get("JNG_INPUT", "")
BUZZER = os.environ.get("JNG_BUZZER", "/sys/class/leds/buzzer")
VIBRATOR = os.environ.get("JNG_VIBRATOR", "/sys/class/gpio/vibrator/value")
SHAKES = {"die": 300, "splash": 250, "log": 130, "loot": 60, "gate": 200, "life": 50, "grab": 20, "roar": 120, "bump": 80, "stomp": 120, "nutz": 60, "pound": 120, "quake": 500,
          "over": 300, "win": 400}     # milliseconds
COLUMN = 222 * 2                        # bytes per screen column
SIZE = 480 * COLUMN
CATCH_UP = 8                                # most game steps per picture: full speed down to 4 pictures a second
QUIT_HOLD = 2.0                             # seconds of holding B that always exits


def check_screen():
    """Notes in the log when the screen isn't laid out as expected."""
    base = "/sys/class/graphics/fb0/"
    if FB != "/dev/fb0":
        return
    try:
        with open(base + "virtual_size") as f:
            w, h = (int(v) for v in f.read().split(","))
        with open(base + "bits_per_pixel") as f:
            bits = int(f.read())
    except (OSError, ValueError):
        return
    if (w, h, bits) != (222, 480, 16):
        sys.stderr.write("note: screen reports %dx%d, %d bits\n" % (w, h, bits))


class Buttons:
    def __init__(self):
        self.fd, self.held, self.b_since = None, 0, None
        for dev in [INPUT] if INPUT else ["/dev/input/event0", "/dev/input/event1"]:
            try:
                self.fd = os.open(dev, os.O_RDONLY | os.O_NONBLOCK)
                break
            except OSError:
                pass
        if self.fd is None:
            sys.exit("no button device found")

    def read(self):
        pressed = 0
        while True:
            try:
                data = os.read(self.fd, EVENT.size * 32)
            except OSError:                 # nothing waiting
                break
            if not data:
                break
            for i in range(0, len(data) - EVENT.size + 1, EVENT.size):
                _, _, kind, code, value = EVENT.unpack_from(data, i)
                bit = BUTTONS.get(code, 0) if kind == 1 else 0
                if value == 1:
                    self.held |= bit
                    pressed |= bit
                elif value == 0:
                    self.held &= ~bit
        if not self.held & 32:
            self.b_since = None
        elif self.b_since is None:
            self.b_since = time.monotonic()
        return self.held, pressed

    def wants_out(self):
        return self.b_since is not None and time.monotonic() - self.b_since > QUIT_HOLD


class Buzzer:
    """One note at a time. tick() is called from the main loop, so there is no thread."""

    def __init__(self, on):
        from sounds import RANK, TUNES
        self.rank_of, self.tunes = RANK, TUNES
        self.notes, self.rank, self.until, self.files = [], -1, 0.0, {}
        self.sounding = False
        self.before = None
        if not on:
            return
        try:
            with open(os.path.join(BUZZER, "frequency")) as f:
                self.before = f.read().strip()
            for name in ("frequency", "brightness"):
                self.files[name] = os.open(os.path.join(BUZZER, name), os.O_WRONLY)
        except OSError:
            self.files = {}

    def write(self, name, value):
        try:
            os.lseek(self.files[name], 0, 0)
            os.write(self.files[name], b"%d\n" % value)
        except (KeyError, OSError):
            pass

    def play(self, names):
        if not self.files or not names:
            return
        name = max(names, key=self.rank_of.get)
        if self.notes and self.rank_of[name] < self.rank:
            return
        self.notes, self.rank, self.until = list(self.tunes[name]), self.rank_of[name], 0.0

    def tick(self, now):
        if now < self.until or not self.files:
            return
        if self.notes:
            hz, ms = self.notes.pop(0)
            if hz:
                self.write("frequency", hz * 4)     # this buzzer is weak below about 1.5 kHz
            if bool(hz) != self.sounding:
                self.sounding = bool(hz)
                self.write("brightness", 255 if hz else 0)
            self.until = now + ms / 1000
        elif self.sounding:
            self.sounding = False
            self.write("brightness", 0)

    def close(self):
        self.write("brightness", 0)
        if self.before and self.before.isdigit():
            self.write("frequency", int(self.before))
        for fd in self.files.values():
            os.close(fd)
        self.files = {}


class Vibrator:
    """Short shakes. tick() is called from the main loop and switches the motor off again."""

    def __init__(self, on):
        self.fd, self.until = None, 0.0
        try:
            if on:
                self.fd = os.open(VIBRATOR, os.O_WRONLY)
        except OSError:
            pass                            # no motor: the game plays on without it

    def write(self, value):
        try:
            os.lseek(self.fd, 0, 0)
            os.write(self.fd, value)
        except OSError:
            pass

    def play(self, names):
        ms = max([SHAKES.get(n, 0) for n in names] or [0])
        if ms and self.fd is not None:
            self.write(b"1\n")
            self.until = max(self.until, time.monotonic() + ms / 1000)

    def tick(self, now):
        if self.until and now >= self.until:
            self.write(b"0\n")
            self.until = 0.0

    def close(self):
        if self.fd is not None:
            self.write(b"0\n")
            os.close(self.fd)
            self.fd = None


def load_progress(path):
    """The numbers from Game.keep(). A damaged one counts as 0."""
    try:
        with open(path, "rb") as f:
            words = f.read(200).split()
    except OSError:
        return []
    return [int(n) if n.isdigit() and len(n) < 7 else 0 for n in words]


def save_progress(path, numbers):
    """True when saved. A failed save is tried again with the next change, and when the game ends."""
    try:
        with open(path + ".new", "w") as f:
            f.write(" ".join("%d" % n for n in numbers) + "\n")
            f.flush()
            os.fsync(f.fileno())                        # on storage before it replaces the old file
        os.replace(path + ".new", path)
        return True
    except OSError as e:
        sys.stderr.write("progress not saved: %s\n" % e)
        return False


def memory():
    """The most memory the game used and what the Pager has left, in MB."""
    found = {}
    for path in ("/proc/self/status", "/proc/meminfo"):
        try:
            with open(path) as f:
                for line in f:
                    name, _, value = line.partition(":")
                    if name in ("VmHWM", "MemTotal", "MemAvailable"):
                        found[name] = int(value.split()[0]) / 1024
        except (OSError, ValueError, IndexError):
            pass
    return "memory: game used up to %.0f MB, Pager has %.0f MB in total, %.0f MB free" % (
        found.get("VmHWM", 0), found.get("MemTotal", 0), found.get("MemAvailable", 0))


def save_report(lines, played):
    """To the log, and to the report file unless nothing was played, so the last report isn't lost."""
    sys.stderr.write("\n".join(lines) + "\n")
    path = os.environ.get("JNG_REPORT", "")
    if path and played:
        try:
            with open(path, "w") as f:
                f.write("\n".join(lines) + "\n")
        except OSError as e:
            sys.stderr.write("speed report not saved: %s\n" % e)


def main():
    save = os.environ.get("JNG_SAVE", os.path.join(os.path.dirname(os.path.abspath(__file__)), "progress.txt"))
    check_screen()
    fb = os.open(FB, os.O_RDWR)
    buttons = Buttons()
    buzzer = Buzzer(os.environ.get("JNG_SOUND", "1") == "1")
    vibrator = Vibrator(os.environ.get("JNG_VIBRATE", "1") == "1")
    game = saved = loaded = None
    clock = time.monotonic
    try:
        from gfx import Surface, rgb
        wait = Surface(480, 222)
        wait.center(94, "ROOT THE JUNGLE", rgb(64, 255, 140), 3)
        wait.center(130, "LOADING...", rgb(120, 138, 150))
        os.pwrite(fb, wait.buf, 0)
        begin = clock()
        from game import Game
        game = Game(load_progress(save))
        saved = tried = game.keep()
        loaded = clock() - begin
        buttons.read()
        due = clock()
        while not game.quit and not buttons.wants_out():
            now = clock()
            if now < due:
                buzzer.tick(now)
                vibrator.tick(now)
                time.sleep(min(0.008, due - now))
                continue
            behind = min(CATCH_UP, int((now - due) * 30) + 1)       # game steps owed
            for _ in range(behind):
                held, pressed = buttons.read()
                sounds = game.update(held | pressed, pressed)          # a short tap still counts for one step
                buzzer.play(sounds)
                vibrator.play(sounds)
                buzzer.tick(clock())
                vibrator.tick(clock())
                if game.quit:
                    break
            ruled = clock()
            parts = game.draw()
            drawn = clock()
            for column, pixels in parts:
                os.pwrite(fb, pixels, column * COLUMN)
            game.measured(game.mode, ruled - now, drawn - ruled, clock() - drawn)
            if game.keep() != tried:                        # right away, so a dead battery can't lose it
                tried = game.keep()
                if save_progress(save, tried):
                    saved = tried
            due += behind / 30
            if game.redrawn:                                # a new screen takes longer: wait for it, don't skip ahead
                due = clock()
            due = max(due, clock() - CATCH_UP / 30)         # after a long hiccup, don't try to make up for all of it
    finally:
        for stop in STOPS + (signal.SIGINT,):           # a second stop signal must not cut the cleanup short
            signal.signal(stop, signal.SIG_IGN)
        vibrator.close()                    # first, so the motor is never left running
        buzzer.close()
        if game:                            # left in the middle of a game, also when the payload is stopped
            game.bank()
            if game.keep() != saved:
                save_progress(save, game.keep())
        if game:
            played = game.report()
            save_report(["loaded in %.1f s" % (loaded or 0)] + played + [memory()], played)
        os.pwrite(fb, bytes(SIZE), 0)
        os.close(fb)
        os.close(buttons.fd)


if __name__ == "__main__":
    for stop in STOPS:                                      # clean up and save when the payload is stopped
        signal.signal(stop, lambda *_: sys.exit(0))
    main()
