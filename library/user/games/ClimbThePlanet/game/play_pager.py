"""Plays Climb the Planet on the WiFi Pineapple Pager. Started by payload.sh.

Screen: /dev/fb0, 222x480 RGB565, which is exactly how game.screen is stored.
Buttons: /dev/input/event0, else event1. Sound: /sys/class/leds/buzzer.
Lights: /sys/class/leds/<direction>-led-<color>. Vibration: /sys/class/gpio/vibrator.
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
FB = os.environ.get("TOWER_FB", "/dev/fb0")
INPUT = os.environ.get("TOWER_INPUT", "")
BUZZER = os.environ.get("TOWER_BUZZER", "/sys/class/leds/buzzer")
LEDS = os.environ.get("TOWER_LEDS", "/sys/class/leds")
VIBRATOR = os.environ.get("TOWER_VIBRATOR", "/sys/class/gpio/vibrator/value")
SHAKES = {"die": 250, "shell": 140, "bite": 70, "smash": 50, "key": 40, "charge": 40, "shark": 60, "pulse": 60, "hit": 150,
          "win": 400, "clear": 200}             # milliseconds
SIZE = 222 * 480 * 2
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


class Lights:
    """The d-pad's colored LEDs. Only writes what changed."""

    def __init__(self, on):
        self.fds = []
        for side in ("up", "down", "left", "right") if on else ():
            for color in ("red", "green", "blue"):
                try:
                    self.fds.append(os.open("%s/%s-led-%s/brightness" % (LEDS, side, color), os.O_WRONLY))
                except OSError:
                    self.fds.append(None)
        self.shown = [None] * 12            # unknown until first written

    def show(self, colors):
        if not self.fds:
            return
        for i, value in enumerate([v for rgb in colors for v in rgb]):
            if value != self.shown[i] and self.fds[i] is not None:
                self.shown[i] = value
                try:
                    os.lseek(self.fds[i], 0, 0)
                    os.write(self.fds[i], b"%d\n" % value)
                except OSError:
                    pass

    def close(self):
        self.show(((0, 0, 0),) * 4)
        for fd in self.fds:
            if fd is not None:
                os.close(fd)
        self.fds = []


def load_best(path):
    try:
        with open(path) as f:
            return int(f.read())
    except (OSError, ValueError):
        return 0


def save_best(path, best):
    """True when saved. A failed save is tried again with the next best score, and when the game ends."""
    try:
        with open(path + ".new", "w") as f:
            f.write("%d\n" % best)
            f.flush()
            os.fsync(f.fileno())                        # on storage before it replaces the old file
        os.replace(path + ".new", path)
        return True
    except OSError as e:
        sys.stderr.write("best score not saved: %s\n" % e)
        return False


def main():
    save = os.environ.get("TOWER_SAVE", os.path.join(os.path.dirname(os.path.abspath(__file__)), "best.txt"))
    check_screen()
    fb = os.open(FB, os.O_RDWR)
    buttons = Buttons()
    buzzer = Buzzer(os.environ.get("TOWER_SOUND", "1") == "1")
    vibrator = Vibrator(os.environ.get("TOWER_VIBRATE", "1") == "1")
    lights = Lights(os.environ.get("TOWER_LIGHTS", "1") == "1")
    best = tried = load_best(save)
    drawn = steps = 0
    spent = worst = 0.0
    game = None
    try:
        from gfx import Surface, rgb
        wait = Surface(480, 222)
        wait.center(94, "CLIMB THE PLANET", rgb(64, 255, 140), 3)
        wait.center(130, "LOADING...", rgb(120, 138, 150))
        os.pwrite(fb, wait.buf, 0)
        t = time.monotonic()
        from game import Game
        game = Game(best)
        sys.stderr.write("loaded in %.1f s\n" % (time.monotonic() - t))
        buttons.read()
        begin = due = time.monotonic()
        while not game.quit and not buttons.wants_out():
            now = time.monotonic()
            if now < due:
                buzzer.tick(now)
                vibrator.tick(now)
                time.sleep(min(0.008, due - now))
                continue
            behind = min(4, int((now - due) * 30) + 1)      # game steps owed
            for i in range(behind):
                held, pressed = buttons.read()
                sounds = game.update(held, pressed, draw=i == behind - 1)
                buzzer.play(sounds)
                vibrator.play(sounds)
                buzzer.tick(time.monotonic())
                vibrator.tick(time.monotonic())
                if game.quit:
                    break
            os.pwrite(fb, game.screen.buf, 0)
            lights.show(game.lights())
            if game.best > tried and game.mode != "play":      # between stages, so a dead battery can't lose it
                tried = game.best
                if save_best(save, tried):
                    best = tried
            steps += behind
            drawn += 1
            took = time.monotonic() - now
            spent += took
            worst = max(worst, took)
            due += behind / 30
            if time.monotonic() - due > 0.2:                # badly late: don't try to catch up
                due = time.monotonic()
        total = max(0.001, time.monotonic() - begin)
        sys.stderr.write("speed: %.0f pictures/s, game at %.0f%%, %.0f ms per picture, worst %.0f ms\n" % (
            drawn / total, 100 * steps / 30 / total, 1000 * spent / max(1, drawn), 1000 * worst))
    finally:
        for stop in STOPS + (signal.SIGINT,):           # a second stop signal must not cut the cleanup short
            signal.signal(stop, signal.SIG_IGN)
        if game and game.best > best:
            save_best(save, game.best)
        vibrator.close()                    # first, so the motor is never left running
        buzzer.close()
        lights.close()
        os.pwrite(fb, bytes(SIZE), 0)
        os.close(fb)
        os.close(buttons.fd)


if __name__ == "__main__":
    for stop in STOPS:                                      # clean up and save when the payload is stopped
        signal.signal(stop, lambda *_: sys.exit(0))
    main()
