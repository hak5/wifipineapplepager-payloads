"""On-device alerts through the Pager's DuckyScript commands."""
import logging
import subprocess
import unicodedata

log = logging.getLogger(__name__)
NOTE = "May be a companion or fixed transmitter"


def screen_text(text):
    """The Pager font may lack diacritics, and names come from the air: plain ASCII only."""
    text = text.replace("đ", "d").replace("Đ", "D")
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    text = "".join(c if c.isprintable() else " " for c in text).replace("\\", "/")
    return " ".join(text.split())       # dropped symbols leave no double spaces


class Notifier:
    def __init__(self, cfg):
        self.cfg = cfg
        self.queue = []
        self.notices = []
        self.showing = None
        self.vibrating = None

    def add(self, mac, name, tracker, reason):
        log.warning("Seen again: %s, %s", mac, reason)
        label = screen_text(f"{mac} {name[:24]}".strip())
        self.queue.append((bool(tracker), f"{label}\n{screen_text(reason)}"))

    def notice(self, text):
        """Something about CYT itself."""
        self.notices.append("\n".join(map(screen_text, text.splitlines())))

    def pump(self):
        """ALERT may block until dismissed, so show one at a time and merge the rest."""
        if self.showing and self.showing.poll() is None:
            return
        if self.notices:
            self._show("CYT: " + self.notices.pop(0))
            return
        if not self.queue:
            return
        queue, self.queue = self.queue, []
        queue.sort(key=lambda item: not item[0])
        is_tracker, text = queue[0]
        message = f"CYT: {'TRACKER' if is_tracker else 'RADIO'} SEEN AGAIN\n{text}"
        if len(queue) > 1:
            message += f"\n+ {len(queue) - 1} more, see Review alerts"
        if not is_tracker:
            message += f"\n{NOTE}"
        self._show(message)

    def _show(self, message):
        if self.cfg["vibrate"] and not (self.vibrating and self.vibrating.poll() is None):
            self.vibrating = self._launch(["VIBRATE", self.cfg["pattern"]])
        if self.cfg["screen"]:
            self.showing = self._launch(["ALERT", message])

    @staticmethod
    def _launch(command):
        try:
            return subprocess.Popen(command, stdin=subprocess.DEVNULL,
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError as error:
            log.error("%s failed: %s", command[0], error)
            return None
