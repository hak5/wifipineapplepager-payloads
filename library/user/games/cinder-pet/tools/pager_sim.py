"""Host-side Pager simulator used by tests and preview screenshots.

Renders the 480x222 RGB display with Pillow using the same 5x7 bitmap font
and libpagerctl Pager API surface as the device.  Not shipped to the Pager
runtime path; it lives in tools/ for host validation only.
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

try:
    from .font5x7 import GLYPHS
except ImportError:  # running from tools/ directly
    from font5x7 import GLYPHS


def rgb888(color: int) -> tuple[int, int, int]:
    r = (color >> 11) & 0x1F
    g = (color >> 5) & 0x3F
    b = color & 0x1F
    return (r * 255 // 31, g * 255 // 63, b * 255 // 31)


class PagerSim:
    BLACK = 0x0000
    WHITE = 0xFFFF
    RED = 0xF800
    GREEN = 0x07E0
    BLUE = 0x001F
    YELLOW = 0xFFE0
    CYAN = 0x07FF
    MAGENTA = 0xF81F
    ORANGE = 0xFD20
    PURPLE = 0x8010
    GRAY = 0x8410

    ROTATION_0 = 0
    ROTATION_90 = 90
    ROTATION_180 = 180
    ROTATION_270 = 270
    FONT_SMALL = 1
    FONT_MEDIUM = 2
    FONT_LARGE = 3

    BTN_UP = 0x01
    BTN_DOWN = 0x02
    BTN_LEFT = 0x04
    BTN_RIGHT = 0x08
    BTN_A = 0x10
    BTN_B = 0x20
    BTN_POWER = 0x40

    EVENT_NONE = 0
    EVENT_PRESS = 1
    EVENT_RELEASE = 2
    RTTTL_SOUND_ONLY = 0
    RTTTL_SOUND_VIBRATE = 1
    RTTTL_VIBRATE_ONLY = 2

    def __init__(self, width: int = 480, height: int = 222):
        self.width = int(width)
        self.height = int(height)
        self.rotation = self.ROTATION_270
        self.image = Image.new("RGB", (self.width, self.height), (0, 0, 0))
        self.draw = ImageDraw.Draw(self.image)
        self.initialized = False
        self.flip_count = 0
        self.flipped = None
        self.brightness = 100
        self.brightness_history: list[int] = []
        self.led_colors: dict[str, int] = {}
        self.rtttl: list[tuple[str, int | None]] = []
        self.vibrations: list[int] = []
        self.audio_stopped = 0
        self._input_queue: list[int] = []
        self._held = 0
        self._pressed = 0
        self._released = 0
        self._loaded: dict[str, Image.Image] = {}
        self._flipped_images: list[Image.Image] = []
        self.texts: list[str] = []

    @staticmethod
    def rgb(r: int, g: int, b: int) -> int:
        return ((r >> 3) << 11) | ((g >> 2) << 5) | (b >> 3)

    @staticmethod
    def hex_color(value: int) -> int:
        return PagerSim.rgb((value >> 16) & 0xFF, (value >> 8) & 0xFF, value & 0xFF)

    def init(self) -> int:
        self.initialized = True
        return 0

    def cleanup(self) -> None:
        self.initialized = False

    def __enter__(self):
        self.init()
        return self

    def __exit__(self, *_args):
        self.cleanup()
        return False

    def set_rotation(self, rotation: int) -> None:
        self.rotation = rotation
        if rotation in (90, 270):
            self.width, self.height = 480, 222
        else:
            self.width, self.height = 222, 480
        self.image = Image.new("RGB", (self.width, self.height), (0, 0, 0))
        self.draw = ImageDraw.Draw(self.image)

    def clear(self, color: int = 0) -> None:
        self.draw.rectangle((0, 0, self.width - 1, self.height - 1),
                            fill=rgb888(color & 0xFFFF))

    def flip(self) -> None:
        self.flip_count += 1
        self.flipped = self.image.copy()
        self._flipped_images.append(self.flipped)

    def delay(self, ms: int) -> None:
        pass

    def get_ticks(self) -> int:
        return 0

    def frame_sync(self) -> int:
        return 0

    # -- primitives ------------------------------------------------------
    def _clip_rect(self, x, y, w, h):
        x0 = max(0, int(x))
        y0 = max(0, int(y))
        x1 = min(self.width - 1, int(x + w - 1))
        y1 = min(self.height - 1, int(y + h - 1))
        if x1 < x0 or y1 < y0:
            return None
        return (x0, y0, x1, y1)

    def fill_rect(self, x, y, w, h, color) -> None:
        box = self._clip_rect(x, y, w, h)
        if box:
            self.draw.rectangle(box, fill=rgb888(color))

    def rect(self, x, y, w, h, color) -> None:
        box = self._clip_rect(x, y, w, h)
        if box:
            self.draw.rectangle(box, outline=rgb888(color))

    def hline(self, x, y, w, color) -> None:
        self.fill_rect(x, y, w, 1, color)

    def vline(self, x, y, h, color) -> None:
        self.fill_rect(x, y, 1, h, color)

    def pixel(self, x, y, color) -> None:
        self.fill_rect(x, y, 1, 1, color)

    def line(self, x0, y0, x1, y1, color) -> None:
        self.draw.line((int(x0), int(y0), int(x1), int(y1)),
                       fill=rgb888(color), width=1)

    def fill_circle(self, cx, cy, r, color) -> None:
        r = int(r)
        if r <= 0:
            return
        self.draw.ellipse((int(cx) - r, int(cy) - r, int(cx) + r, int(cy) + r),
                          fill=rgb888(color))

    def circle(self, cx, cy, r, color) -> None:
        r = int(r)
        if r <= 0:
            return
        self.draw.ellipse((int(cx) - r, int(cy) - r, int(cx) + r, int(cy) + r),
                          outline=rgb888(color), width=1)

    # -- text ------------------------------------------------------------
    def draw_text(self, x, y, text, color, size=1) -> int:
        text = str(text)
        self.texts.append(text)
        size = int(size)
        colour = rgb888(color)
        start_x = int(x)
        cx = int(x)
        cy = int(y)
        for ch in text:
            code = ord(ch)
            if code == 10:
                cx = start_x
                cy += 8 * size
                continue
            if code < 32 or code > 126:
                code = ord("?")
            glyph = GLYPHS[code - 32]
            for col in range(5):
                column = glyph[col]
                for row in range(7):
                    if column & (1 << row):
                        px = cx + col * size
                        py = cy + row * size
                        if 0 <= px < self.width and 0 <= py < self.height:
                            if size == 1:
                                self.draw.point((px, py), fill=colour)
                            else:
                                self.draw.rectangle(
                                    (px, py, min(self.width - 1, px + size - 1),
                                     min(self.height - 1, py + size - 1)),
                                    fill=colour)
            cx += 6 * size
        return cx - start_x

    def draw_char(self, x, y, char, color, size=1) -> int:
        return self.draw_text(x, y, str(char)[:1], color, size)

    def text_width(self, text, size=1) -> int:
        text = str(text)
        if not text:
            return 0
        size = int(size)
        return (6 * len(text) - 1) * size

    def draw_text_centered(self, y, text, color, size=1) -> None:
        self.draw_text((self.width - self.text_width(text, size)) // 2, y,
                       text, color, size)

    def draw_number(self, x, y, num, color, size=1) -> int:
        return self.draw_text(x, y, str(num), color, size)

    # -- images ----------------------------------------------------------
    def load_image(self, filepath):
        path = str(filepath)
        if path in self._loaded:
            return self._loaded[path]
        try:
            image = Image.open(path).convert("RGBA")
            image.load()
        except Exception:
            return None
        self._loaded[path] = image
        return image

    def free_image(self, handle) -> None:
        pass

    def draw_image(self, x, y, handle) -> None:
        if handle is None:
            return
        try:
            self.image.paste(handle, (int(x), int(y)), handle)
        except Exception:
            pass

    def draw_image_scaled(self, x, y, w, h, handle) -> None:
        if handle is None:
            return
        try:
            resized = handle.resize((max(1, int(w)), max(1, int(h))))
            self.image.paste(resized, (int(x), int(y)), resized)
        except Exception:
            pass

    # -- input -----------------------------------------------------------
    def queue_press(self, button: int) -> None:
        self._input_queue.append(int(button))

    def queue_presses(self, buttons) -> None:
        for button in buttons:
            self._input_queue.append(int(button))

    def poll_input(self):
        pressed = 0
        if self._input_queue:
            pressed = self._input_queue.pop(0)
        self._pressed = pressed
        self._released = 0
        self._held = pressed
        return self._held, pressed, self._released

    def wait_button(self) -> int:
        if self._input_queue:
            return self._input_queue.pop(0)
        return 0

    def peek_buttons(self) -> int:
        return self._held

    def clear_input_events(self) -> None:
        self._input_queue.clear()
        self._pressed = self._held = self._released = 0

    # -- audio / LEDs / brightness --------------------------------------
    def play_rtttl(self, melody, mode=None) -> None:
        self.rtttl.append((str(melody), mode))

    def play_rtttl_sync(self, melody, with_vibration=False) -> None:
        self.rtttl.append((str(melody), 1 if with_vibration else 0))

    def stop_audio(self) -> None:
        self.audio_stopped += 1

    def audio_playing(self) -> bool:
        return False

    def beep(self, freq, duration_ms) -> None:
        pass

    def vibrate(self, duration_ms=200) -> None:
        self.vibrations.append(int(duration_ms))

    def vibrate_pattern(self, pattern) -> None:
        self.vibrations.append(str(pattern))

    def led_set(self, name, brightness) -> None:
        self.led_colors[str(name)] = int(brightness)

    def led_rgb(self, button, r, g, b) -> None:
        for ch, value in (("red", r), ("green", g), ("blue", b)):
            self.led_colors[f"{button}-{ch}"] = int(value)

    def led_dpad(self, direction, color) -> None:
        self.led_colors[str(direction)] = int(color)

    def led_all_off(self) -> None:
        for direction in ("up", "down", "left", "right"):
            self.led_colors[direction] = 0
        self.led_colors["a-button-led"] = 0
        self.led_colors["b-button-led"] = 0

    def set_brightness(self, percent) -> int:
        self.brightness = int(percent)
        self.brightness_history.append(self.brightness)
        return 0

    def get_brightness(self) -> int:
        return self.brightness

    def screenshot(self, filepath, rotation=270) -> int:
        try:
            self.flipped_or_current().save(str(filepath))
            return 0
        except Exception:
            return -1

    def flipped_or_current(self):
        return self.flipped if self.flipped is not None else self.image

    def save(self, path) -> None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.image.save(str(path))
