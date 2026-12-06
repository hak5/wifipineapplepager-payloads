"""The Pager's screen: a 222x480 RGB565 panel, drawn on as a 480x222 landscape screen."""

import os

from PIL import Image, ImageChops

from quartermaster.ui.display import FramebufferDisplay

WIDTH, HEIGHT = 480, 222
LOW_G = [((v >> 2) & 7) << 5 for v in range(256)]
LOW_B = [v >> 3 for v in range(256)]
HIGH_R = [(v >> 3) << 3 for v in range(256)]
HIGH_G = [v >> 5 for v in range(256)]


def to_rgb565(img):
    """Little-endian RGB565 with Pillow alone: the feed's Pillow has no 16-bit packer and there is no numpy."""
    r, g, b = img.convert("RGB").split()
    low = ImageChops.add(g.point(LOW_G), b.point(LOW_B))
    high = ImageChops.add(r.point(HIGH_R), g.point(HIGH_G))
    return Image.merge("LA", (low, high)).tobytes()


def changed(old, new):
    """The first and one past the last byte where two equal-length buffers differ, found by halving."""
    n = len(new)
    a, b = memoryview(old), memoryview(new)
    if a == b:
        return n, n
    lo, hi = 0, n
    while hi - lo > 64:
        mid = (lo + hi) // 2
        if a[lo:mid] == b[lo:mid]:
            lo = mid
        else:
            hi = mid
    start = lo
    lo, hi = start, n
    while hi - lo > 64:
        mid = (lo + hi) // 2
        if a[mid:hi] == b[mid:hi]:
            hi = mid
        else:
            lo = mid
    return start, hi


class PagerDisplay(FramebufferDisplay):
    profile = "pager"

    def __init__(self, device="/dev/fb0"):
        super().__init__(device)
        self.panel = (self.width, self.height)
        self.portrait = self.width < self.height
        self.width, self.height = WIDTH, HEIGHT
        self._last = self._shown = None
        self.found = self.snapshot()

    def snapshot(self):
        """What the Pager's own screen showed when it handed the panel over, to put back on close: the Pager
        redraws only what it changes, so anything else left on the panel would stay there."""
        size = self.stride * self.panel[1]
        try:
            return os.pread(self.fd, size, 0)
        except (OSError, AttributeError):
            return None

    def frame(self, img):
        if img.size != (WIDTH, HEIGHT):
            img = img.resize((WIDTH, HEIGHT))
        if img.mode != "RGB":
            img = img.convert("RGB")
        if self.portrait:
            img = img.transpose(Image.Transpose.ROTATE_270)
        if img.size != self.panel:
            img = img.resize(self.panel)
        return to_rgb565(img)

    def write(self, data, start=0, end=None):
        """Write the panel's rows from start to end (byte offsets in data), so the panel driver sends only those."""
        row = self.panel[0] * 2
        end = len(data) if end is None else end
        first, last = start // row, -(-end // row)
        self.write_rows(first, data[first * row:last * row])

    def write_rows(self, first, part):
        """Write whole panel rows, starting at row first."""
        row = self.panel[0] * 2
        if self.stride != row:
            part = b"".join(part[y * row:(y + 1) * row].ljust(self.stride, b"\x00") for y in range(len(part) // row))
        os.lseek(self.fd, first * self.stride, os.SEEK_SET)
        view = memoryview(part)
        while view:
            view = view[os.write(self.fd, view):]

    def show(self, img):
        """Convert and write only the panel rows that changed since the last frame."""
        if img.size != (WIDTH, HEIGHT) or img.mode != "RGB" or self.panel not in ((HEIGHT, WIDTH), (WIDTH, HEIGHT)):
            self._show_all(img)
            return
        raw = img.tobytes()
        if raw == self._shown:
            return
        self._shown = raw
        last, self._last = self._last, Image.frombytes("RGB", img.size, raw)
        if last is None:
            self.write(self.frame(img))
            return
        box = ImageChops.difference(last, img).getbbox()
        x0, y0, x1, y1 = box
        if self.portrait:
            part = img.crop((x0, 0, x1, HEIGHT)).transpose(Image.Transpose.ROTATE_270)
            first = x0
        else:
            part = img.crop((0, y0, WIDTH, y1))
            first = y0
        self.write_rows(first, to_rgb565(part))

    def _show_all(self, img):
        raw = img.tobytes()
        if raw == self._shown:
            return
        self._shown, self._last = raw, None
        self.write(self.frame(img))

    def close(self):
        try:
            found = self.found
            if found and len(found) == self.stride * self.panel[1]:
                os.lseek(self.fd, 0, os.SEEK_SET)
                view = memoryview(found)
                while view:
                    view = view[os.write(self.fd, view):]
            self.map.close()
        finally:
            os.close(self.fd)
