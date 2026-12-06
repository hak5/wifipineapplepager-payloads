"""Start Quartermaster on the Pager: python3 -m qmpager [--no-splash] [--probe]

The Pager's parts take the place of the CardputerZero's before Quartermaster is loaded: the monitor
radio for Wi-Fi, a raw HCI scan for Bluetooth, the buzzer for tones, and the wide screen and D-pad.
"""

import argparse
from contextlib import ExitStack
import os
from pathlib import Path
import signal
import subprocess
import sys
import threading
import time

LOOT = Path(os.environ.get("QUARTERMASTER_HOME", "/root/loot/quartermaster"))
BUILT_IN = ("wlan0", "wlan1")


def built_in_phys(sys_net="/sys/class/net"):
    phys = set()
    try:
        names = os.listdir(sys_net)
    except OSError:
        return phys
    for name in names:
        if name.startswith(BUILT_IN):
            try:
                with open(os.path.join(sys_net, name, "phy80211", "name")) as f:
                    phys.add(f.read().strip())
            except OSError:
                pass
    return phys


PAGER_HIDDEN = ("ble", "ble_random", "ble_interval", "live_list", "gps_power")
PAGER_SECTIONS_HIDDEN = ("NODES", "DEEP SCAN")
PAGER_OFF = ("ble", "deep_scan", "direct_scan", "radio_tuning")
COUNTRY_HELP = "Where you are. LoRa uses the band allowed here."
EXIT_LOG = LOOT / "exit.log"


def trace(step, path=None):
    """One line per exit step, synced to storage, so a step that hangs or crashes the Pager can be found."""
    path = path or EXIT_LOG
    try:
        with open(path, "a") as f:
            f.write("%s %s\n" % (time.strftime("%H:%M:%S"), step))
            f.flush()
            os.fsync(f.fileno())
    except OSError:
        pass


def traced(step, call, *args, **kwargs):
    trace(step)
    try:
        return call(*args, **kwargs)
    finally:
        trace(step + " done")


def install():
    """Put the Pager's parts in place. Must run before any other part of Quartermaster is imported."""
    os.environ.setdefault("QUARTERMASTER_HOME", str(LOOT))
    from quartermaster import ble, config, deepscan, flasher, hardware, meshpackets, tones, wigle
    from . import aes, ed25519, hci, listen, sound
    wigle.DISPLAY_SIZES["pager"] = "480x222"
    from .awake import SETTING
    for name in PAGER_HIDDEN:
        config.SETTINGS[:] = [entry for entry in config.SETTINGS if entry[0] != name]
        for _, entries in config.SECTIONS:
            entries[:] = [entry for entry in entries if entry[0] != name]
    config.SECTIONS[:] = [(name, entries) for name, entries in config.SECTIONS if name not in PAGER_SECTIONS_HIDDEN]
    for _, entries in config.SECTIONS:
        entries[:] = [entry[:3] + (COUNTRY_HELP,) if entry[0] == "country" else entry for entry in entries]
    config.SETTINGS[:] = [entry for _, entries in config.SECTIONS for entry in entries]
    for name in PAGER_OFF:
        config.DEFAULTS[name] = False
    if SETTING not in config.SETTINGS:
        dict(config.SECTIONS)["SCREEN"].append(SETTING)
        config.SETTINGS.append(SETTING)
        config.DEFAULTS[SETTING[0]] = 0
    flasher.DAMAGED = ("Node firmware does not come with the Pager payload. Flash the node from a computer at "
                       "valleytechsolutions.github.io/Quartermaster/flasher, then plug it into the Pager.")
    ble.BleScanner = hci.HciBleScanner
    deepscan.DeepScan = listen.PagerListen
    deepscan.wanted = lambda cfg: True
    tones.Player = sound.BuzzerPlayer
    phys = built_in_phys()
    every = hardware.wifi_adapters

    known = {}

    def phy_info(argv, **kwargs):
        key = tuple(argv)
        if key[:2] == ("iw", "phy") and key in known:
            return known[key]
        done = subprocess.run(argv, **kwargs)
        if key[:2] == ("iw", "phy") and done.returncode == 0:
            known[key] = done
        return done

    def usb_adapters(*args, **kwargs):
        kwargs.setdefault("runner", phy_info)
        found = [a for a in every(*args, **kwargs) if a.get("phy") not in phys and a.get("type") != "803"]
        return ([listen.adapter()] if listen.present() else []) + found
    hardware.wifi_adapters = usb_adapters

    found_ports = hardware.gps_candidates

    def gps_ports(*args, **kwargs):
        return [p for p in found_ports(*args, **kwargs) if hardware.port_mark(p["path"]) != "meshtastic"]
    hardware.gps_candidates = gps_ports
    hardware.all_serial_ports = found_ports

    library_ctr, library_verify = meshpackets._aes_ctr, meshpackets._verify

    def aes_ctr(key, nonce, data):
        plain = library_ctr(key, nonce, data)
        return plain if plain is not None else aes.ctr(key, nonce, data)

    def verify(key, message, signature):
        result = library_verify(key, message, signature)
        return result if result is not None else ed25519.verify(key, message, signature)
    meshpackets._aes_ctr, meshpackets._verify = aes_ctr, verify

    from quartermaster import engine
    from quartermaster.ui import screens
    plan = engine.Wardrive._lora_plan

    def lora_plan(self):
        profiles = plan(self)
        if getattr(self.cap, "meshtastic_only", False):
            return [p for p in profiles if p.protocol == "meshtastic"][:1]
        return profiles
    engine.Wardrive._lora_plan = lora_plan
    screens.Hardware.lora_card = staticmethod(lora_card)
    screens.Splash.refresh = 0.1
    screens.Wardrive.refresh = 1.0
    from quartermaster.ui import recon_screens
    for screen in vars(recon_screens).values():
        if isinstance(screen, type) and screen.__module__ == recon_screens.__name__ and \
                getattr(screen, "refresh", 1.0) < 0.5:
            screen.refresh = 0.5
    from . import biscuit_screen, sky_tile
    biscuit_screen.install()
    sky_tile.install()
    from quartermaster import nodes
    from quartermaster.ui import app as ui_app

    class NoNodes(nodes.NodeManager):
        def start(self):
            pass

        def scan(self):
            pass
    ui_app.NodeManager = NoNodes
    return phys


def lora_card(app, status):
    from quartermaster import lora, mesh
    from quartermaster.ui.screens import AMBER, FAINT, GOLD, GREEN, plural
    cap, on = app.cap, app.cfg.get("lora", "auto")
    live = status.get("lora") if status is not None else None
    title = cap.title() if hasattr(cap, "title") else "USB LoRa radio for mesh nodes"
    card = {"tag": "LORA", "color": GOLD, "title": title, "right": lora.region_name(app.cfg.get("country", "US"))}
    if on is False:
        return dict(card, color=FAINT, detail=mesh.WORDS[lora.OFF], detail_color=FAINT, right="")
    if live is not None and live["state"] == mesh.LISTENING:
        return dict(card, detail=live["detail"], detail_color=GREEN, right=plural(live["packets"], "packet"))
    if live is not None:
        state = live["reason"] or live["state"]
    elif cap.found:
        return dict(card, detail="Ready. It listens in the next wardrive.")
    elif cap.state == lora.ABSENT:
        return dict(card, title="USB LoRa radio", right="", color=FAINT,
                    detail="None plugged in. MeshToad, MeshStick, Glytch Mesh Mod or a Meshtastic board is found "
                           "by itself.", detail_color=FAINT)
    else:
        state = cap.state
    card.update(detail=mesh.WORDS.get(state, mesh.WORDS[mesh.FAILED]), right="")
    if state != lora.CHECKING:
        card.update(color=AMBER, edge=AMBER, detail_color=AMBER)
    return card


def speed():
    """How long this Pager takes for one screen frame and one Wi-Fi frame, and how busy it is."""
    from PIL import Image, ImageDraw
    from quartermaster import monitor
    from .screen import to_rgb565
    img = Image.new("RGB", (480, 222), (8, 10, 14))
    draw = ImageDraw.Draw(img)
    for i in range(10):
        draw.rounded_rectangle((8 + (i % 5) * 94, 30 + (i // 5) * 90, 96 + (i % 5) * 94, 112 + (i // 5) * 90), 6,
                               fill=(20, 24, 30), outline=(212, 175, 55))
    start = time.perf_counter()
    for _ in range(5):
        to_rgb565(img.transpose(Image.Transpose.ROTATE_270))
    convert = (time.perf_counter() - start) / 5
    tap = b"\x00\x00\x0d\x00\x28\x00\x00\x00\x85\x09\xa0\x00\xc9"
    worker = monitor.Worker("probe", 4)
    frames = [tap + b"\x80\x00\x00\x00" + b"\xff" * 6 + bytes([2, 0, 0, 0, i // 256, i % 256]) * 2 + b"\x00\x00" +
              b"\x00" * 8 + b"\x64\x00\x11\x00" + b"\x00\x04Test\x03\x01\x06" for i in range(200)]
    start = time.perf_counter()
    for raw in frames * 5:
        worker.feed(raw, time.monotonic())
    beacon = (time.perf_counter() - start) / 1000
    try:
        with open("/proc/loadavg") as f:
            load = f.read().split()[:3]
        with open("/proc/cpuinfo") as f:
            cores = sum(1 for line in f if line.startswith("processor"))
    except OSError:
        load, cores = ["?"] * 3, "?"
    print("speed  screen convert %.0f ms  beacon %.0f us  cores %s  load %s" % (convert * 1000, beacon * 1e6, cores,
                                                                             " ".join(load)))


def main(argv=None):
    parser = argparse.ArgumentParser(prog="qmpager", description="Quartermaster on the Hak5 WiFi Pineapple Pager")
    parser.add_argument("--no-splash", action="store_true")
    parser.add_argument("--probe", action="store_true")
    args = parser.parse_args(argv)
    os.umask(0o077)
    install()
    from quartermaster import config, faults, hardware, lora, wigle
    from quartermaster.engine import DEFAULT_ROOT
    from quartermaster.power import Rails
    from quartermaster.ui.app import App, HardwareWatch
    from . import biscuit, listen, updates, usblora, wide
    from .buttons import PagerInput
    from .awake import ScreenKeeper
    from .device import Backlight, Lights
    from .gps import PagerGPS
    from .screen import PagerDisplay
    from .sound import BuzzerPlayer

    gps_ports = lambda: hardware.gps_candidates(cardputer=False)  # noqa: E731
    if args.probe:
        print("monitor  %s  %s" % (listen.INTERFACE, "up" if listen.is_up() else "down" if listen.present() else "missing"))
        print("pineap   %s" % (listen.Hopper().pineap() or "not answering",))
        print("frames   %d in 3 s" % listen.count_frames())
        for adapter in hardware.wifi_adapters():
            print("wifi  %(interface)s  %(label)s  bands=%(bands)s  usb=%(usb_id)s" % adapter)
        for port in gps_ports():
            print("gps   %(path)s  %(label)s" % port)
        radio = usblora.UsbLora(ports=lambda: hardware.all_serial_ports(cardputer=False))
        radio.look()
        print("lora  %s" % (radio.title() if radio.found else lora.WORDS.get(radio.state, radio.state)))
        speed()
        return 0

    DEFAULT_ROOT.mkdir(parents=True, exist_ok=True)
    faults.path = DEFAULT_ROOT / "errors.log"
    try:
        EXIT_LOG.write_text("")
    except OSError:
        pass
    cfg = config.load()
    cfg.setdefault("country_set", True)
    for name in PAGER_OFF:
        cfg[name] = False
    cfg["live_list"] = "wifi"
    lights = Lights()
    with ExitStack() as cleanup:
        try:
            display = PagerDisplay()
            cleanup.callback(traced, "display.close", display.close)
            keyboard = PagerInput()
            cleanup.callback(traced, "keyboard.close", keyboard.close)
        except (OSError, ImportError) as exc:
            print("Cannot open the Pager screen or buttons: %s" % exc, file=sys.stderr)
            return 2
        cleanup.callback(traced, "lights.off", lights.off)
        cleanup.callback(traced, "listen.restore", listen.restore)
        rails = Rails(())
        gps = PagerGPS(cfg.get("gps_source", "auto"), candidates=gps_ports, rails=rails, power=False)
        stopped = threading.Event()
        worker = threading.Thread(target=gps.run, args=(stopped,), daemon=True, name="gps")
        worker.start()
        cleanup.callback(traced, "worker.join", worker.join, 3)
        cleanup.callback(traced, "stopped.set", stopped.set)
        cap = usblora.UsbLora(ports=lambda: hardware.all_serial_ports(cardputer=False))
        cleanup.callback(traced, "cap.stop", cap.stop)
        app = App(display, keyboard, gps, cfg, root=DEFAULT_ROOT, splash=not args.no_splash,
                  hw=HardwareWatch(gps_ports=gps_ports), cap=cap,
                  updates=updates.check_pager)
        app.square = wide.WideUI()
        for name in ("uploader", "nodes", "hw", "player", "recon"):
            part = getattr(app, name, None)
            if part is not None and hasattr(part, "stop"):
                part.stop = (lambda step, call: lambda *a, **k: traced(step, call, *a, **k))(name + ".stop", part.stop)
        from quartermaster import engine
        if not hasattr(engine.Wardrive.stop, "traced"):
            drive_stop = engine.Wardrive.stop

            def stop_drive(self, *args, **kwargs):
                trace("wardrive.stop")
                try:
                    return drive_stop(self, *args, **kwargs)
                finally:
                    trace("wardrive.stop done")
            stop_drive.traced = True
            engine.Wardrive.stop = stop_drive
        app.biscuit = biscuit.BiscuitLink()
        cleanup.callback(traced, "app.biscuit.stop", app.biscuit.stop, True)
        if isinstance(app.player, BuzzerPlayer):
            app.player.vibrate = lambda: app.cfg.get("drive_alert_tones", True)
        wigle.prune_empty(app.logs_dir)

        def stop(*_):
            trace("leaving")
            app.running = False
        keyboard.on_quit = stop
        keeper = ScreenKeeper(Backlight(), lambda: app.cfg.get("screen_timeout", 0))
        keyboard.on_input = keeper.touch
        lit = threading.Thread(target=keeper.run, args=(stopped,), daemon=True, name="screen")
        lit.start()
        cleanup.callback(traced, "keeper.restore", keeper.restore)
        for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            signal.signal(sig, stop)
        app.run()
        trace("app stopped")
    trace("all closed")
    return 0


def finish(code):
    left = [t.name for t in threading.enumerate() if t is not threading.main_thread()]
    trace("exit %s%s" % (code, (" with " + ", ".join(left)) if left else ""))
    try:
        sys.stdout.flush()
        sys.stderr.flush()
    finally:
        os._exit(code if isinstance(code, int) else 1)


if __name__ == "__main__":
    try:
        result = main()
    except SystemExit as stop:
        result = stop.code if isinstance(stop.code, int) else 0
    except BaseException:
        import traceback
        traceback.print_exc()
        result = 1
    finish(result)
