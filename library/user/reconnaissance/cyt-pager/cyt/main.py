"""Command line entry point."""
import argparse
import fcntl
import json
import logging
import logging.handlers
import os
import signal
import sqlite3
import sys
import threading
import time

from . import __version__, config, export, mac as macs, repair
from .store import Store, StoreBusy


class Lock:
    """flock-based single instance guard; released by the kernel if we crash."""

    def __init__(self, cfg, name):
        folder = cfg["paths"]["runtime_dir"]
        os.makedirs(folder, mode=0o700, exist_ok=True)
        self.handle = open(os.path.join(folder, name + ".lock"), "a+", encoding="ascii")

    def acquire(self):
        try:
            fcntl.flock(self.handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return False
        self.handle.truncate(0)
        self.handle.write(str(os.getpid()))
        self.handle.flush()
        return True

    def owner(self):
        """PID of the running instance, or None."""
        try:
            fcntl.flock(self.handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self.handle.seek(0)
            text = self.handle.read().strip()
            return int(text) if text.isdigit() else None
        fcntl.flock(self.handle, fcntl.LOCK_UN)
        return None


def setup_logging(cfg, verbose):
    path = cfg["paths"]["log"]
    os.makedirs(os.path.dirname(os.path.abspath(path)), mode=0o700, exist_ok=True)
    handlers = [logging.handlers.RotatingFileHandler(path, maxBytes=512 * 1024, backupCount=2,
                                                     encoding="utf-8")]
    if verbose:
        handlers.append(logging.StreamHandler())
    logging.basicConfig(level=logging.INFO, handlers=handlers,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def daemonize():
    """Detach. The parent gets a read end to wait on, the daemon a write end."""
    reader, writer = os.pipe()
    pid = os.fork()
    if pid:
        os.close(writer)
        os.waitpid(pid, 0)
        return reader, None
    os.close(reader)
    os.setsid()
    if os.fork():
        os._exit(0)
    null = os.open(os.devnull, os.O_RDWR)
    for fd in (0, 1, 2):
        os.dup2(null, fd)
    return None, writer


def service(cfg, args, name, body):
    if Lock(cfg, name).owner():
        print("Already running.")
        return 1
    writer = None
    if args.daemon:
        reader, writer = daemonize()
        if reader is not None:
            # Blocks until the service is up, or gets EOF if it died first.
            with os.fdopen(reader, "rb") as pipe:
                if pipe.read(1):
                    return 0
            print(f"Failed to start, see {cfg['paths']['log']}")
            return 1

    def ready():
        if writer is not None:
            os.write(writer, b"1")
            os.close(writer)

    setup_logging(cfg, not args.daemon)
    lock = Lock(cfg, name)
    if not lock.acquire():
        return 1
    try:
        body(ready)
        return 0
    except Exception as error:
        logging.getLogger(__name__).exception("%s stopped unexpectedly: %s", name, error)
        return 1


def run(cfg, args):
    def body(ready):
        from .engine import Engine
        from .notify import Notifier
        stopping = threading.Event()
        for number in (signal.SIGTERM, signal.SIGINT):
            signal.signal(number, lambda *_: stopping.set())
        try:
            store = Store(cfg["paths"]["database"])
        except sqlite3.Error as error:
            if not repair.is_damage(error):
                raise
            logging.error("Damaged database: %s", error)
            store = None
        engine = None
        try:
            logging.info("CYT %s started", __version__)
            engine = Engine(cfg, store, Notifier(cfg["alerts"]))
            ready()
            engine.run(stopping)
            logging.info("CYT stopped")
        finally:
            store = engine.store if engine else store      # it can have been replaced
            if store:
                store.close()
    return service(cfg, args, "run", body)


def api_info(cfg):
    try:
        with open(os.path.join(cfg["paths"]["runtime_dir"], "api.json"),
                  encoding="ascii") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return None


def api(cfg, args):
    """--ensure: start in the background unless running, then print port and token.
    --auto: start in the background only when api.direct is on, print nothing."""
    if args.auto:
        if not cfg["api"]["direct"] or Lock(cfg, "api").owner():
            return 0
        args.daemon = True
        return service(cfg, args, "api", _api_body(cfg, args))
    if args.ensure:
        info = api_info(cfg) if Lock(cfg, "api").owner() else None
        if info is None:
            args.daemon = True
            if service(cfg, args, "api", _api_body(cfg, args)):
                return 1
            info = api_info(cfg)
        if info is not None:
            from .netif import ssh_client_link
            # This connection only, so not in api.json.
            info = {**info, **ssh_client_link(names=cfg["api"]["direct_interfaces"])}
        print(json.dumps(info))
        return 0
    return service(cfg, args, "api", _api_body(cfg, args))


def _api_body(cfg, args):
    path = os.path.join(cfg["paths"]["runtime_dir"], "api.json")

    def body(ready):
        from .api import Server
        # Detection started from the laptop: same interpreter, config and environment.
        path_of_config = os.path.abspath(args.config)
        start = [sys.executable, "-m", "cyt", "-c", path_of_config, "run", "--daemon"]
        options = {"start_command": start, "config_path": path_of_config}
        server = Server(cfg, **options)
        direct = Server(cfg, direct=True, **options) if cfg["api"]["direct"] else None

        def finish(*_):
            server.finish()
            if direct:
                direct.finish()
        for number in (signal.SIGTERM, signal.SIGINT):
            signal.signal(number, finish)
        info = {"port": server.server_port, "token": server.token}
        if direct:
            info.update(direct_port=direct.server_port, direct_token=direct.token)
            threading.Thread(target=direct.serve_forever, daemon=True).start()
        try:
            with open(os.open(path, os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o600), "w",
                      encoding="ascii") as handle:
                json.dump(info, handle)
            logging.info("API listening on 127.0.0.1:%d", server.server_port)
            if direct:
                logging.info("direct API listening on %s:%d for the USB-C cable",
                             cfg["api"]["direct_address"], direct.server_port)
            if not args.daemon:
                print(f"API on 127.0.0.1:{server.server_port}", flush=True)
            ready()
            server.serve_forever()
        finally:
            if direct:
                direct.shutdown()
                direct.server_close()
            server.server_close()
            try:
                os.unlink(path)
            except FileNotFoundError:
                pass
    return body


def stop_service(cfg, name):
    """(ok, message): ask a running service to stop and wait up to 15 s."""
    lock = Lock(cfg, name)
    pid = lock.owner()
    if not pid:
        return True, "Not running."
    os.kill(pid, signal.SIGTERM)
    for _ in range(150):
        if not lock.owner():
            return True, "Stopped."
        time.sleep(0.1)
    return False, "Still shutting down."


def stop(cfg, args):
    ok, message = stop_service(cfg, args.service)
    print(message)
    return 0 if ok else 1


def _with_count(status, count):
    """'running, 75 in last cycle' for a running source; other states as they are."""
    if status == "running" and count is not None:
        return f"{status}, {count} in last cycle"
    return status


def status(cfg, args):
    running = Lock(cfg, "run").owner()
    print("Detection: " + ("running" if running else "stopped"))
    api_on = Lock(cfg, "api").owner()
    direct = api_on and "direct_port" in (api_info(cfg) or {})
    print("API: " + ("on (USB direct)" if direct else "on" if api_on else "off"))
    try:
        with open(os.path.join(cfg["paths"]["runtime_dir"], "status.json"),
                  encoding="utf-8") as handle:
            state = json.load(handle)
    except (OSError, ValueError):
        state = None
    from .notify import screen_text
    if running and state:
        print(screen_text(f"Wi-Fi: {_with_count(state['recon'], state['wifi_devices'])}"))
        print(screen_text(f"Bluetooth: {_with_count(state['ble'], state.get('ble_devices'))}"))
        print(screen_text(f"GPS: {state['gps']}"))
        if state.get("database", "ok") != "ok":
            print(screen_text(f"Database: damaged, nothing is saved: {state['database']}"))
    if os.path.exists(cfg["paths"]["database"]):
        store = Store(cfg["paths"]["database"], readonly=True)
        if running and state:
            name = store.place_names().get(state["place"]) if state["place"] else None
            print(screen_text(f"Place: {name} ({state['place']})" if name else
                              f"Place: {state['place'] or 'unknown'}"))
        count = store.rows("SELECT count(*) AS n FROM alert WHERE ts>=?",
                           (int(time.time()) - 86400,))[0]["n"]
        print(f"Alerts in 24 h: {count}")
        for row in store.rows("SELECT a.*, d.mac FROM alert a JOIN device d ON d.id=a.device_id"
                              " ORDER BY a.ts DESC LIMIT 3"):
            print(screen_text(f"{time.strftime('%I:%M %p', time.localtime(row['ts']))} {row['mac']}"
                              f" {row['reason']}"))
        store.close()
    return 0


def export_files(cfg, args):
    if not os.path.exists(cfg["paths"]["database"]):
        print("No data to export.")
        return 1
    store = Store(cfg["paths"]["database"], readonly=True)
    now = time.time()
    folder = args.output or cfg["paths"]["export_dir"]
    paths = export.write_all(store, folder, now - args.hours * 3600, now, args.coordinates)
    store.close()
    print(f"Saved {len(paths)} files to {folder}")
    return 0


def known(cfg, args):
    store = Store(cfg["paths"]["database"])
    try:
        if args.action == "list":
            for row in store.rows("SELECT * FROM known ORDER BY note, mac"):
                print(f"{row['mac']} {row['note']}".rstrip())
            return 0
        if args.action == "learn":
            found = store.learnable(time.time() - args.minutes * 60)
            store.add_known(found, "surroundings", time.time())
            print(f"Devices added: {len(found)}")
            return 0
        address = macs.normalize(args.mac)
        if not address:
            print("Invalid MAC address.")
            return 1
        if args.action == "add":
            store.add_known([address], args.note, time.time())
            print(f"Added: {address}")
            return 0
        removed = store.remove_known(address)
        print(f"Removed: {address}" if removed else "That address is not on the list.")
        return 0 if removed else 1
    finally:
        store.close()


def review(cfg, args):
    """One device per line, address first: the payload menu relies on that."""
    from .notify import screen_text
    store = Store(cfg["paths"]["database"])
    now = time.time()
    for row in store.to_review(now - 86400, now, 8):
        label = row["tracker"] or row["name"] or row["vendor"] or "unknown"
        print(f"{row['mac']} {screen_text(label)[:20]}".rstrip())
    store.close()
    return 0


def dismiss(cfg, args):
    address = macs.normalize(args.mac)
    if not address:
        print("Invalid MAC address.")
        return 1
    store = Store(cfg["paths"]["database"])
    store.dismiss(address, time.time() + args.hours * 3600)
    store.close()
    print(f"Dismissed for {args.hours:g} h: {address}")
    return 0


def self_check(cfg, args):
    """Import everything the services need, so missing packages surface early."""
    from . import api as _api, engine, notify  # noqa: F401
    print("OK")
    return 0


def diag(cfg, args):
    from . import diag as tool
    return tool.report(cfg, Lock(cfg, "run").owner(), args.seconds)


def positive(text):
    value = float(text)
    if not 0 < value < 1e6:
        raise argparse.ArgumentTypeError("must be greater than 0")
    return value


def build_parser():
    parser = argparse.ArgumentParser(prog="cyt", description=__doc__)
    parser.add_argument("-c", "--config", default="/root/cyt/config.json")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, handler, text in (("run", run, "detection"), ("api", api, "API for the laptop")):
        item = commands.add_parser(name, help=text)
        item.add_argument("--daemon", action="store_true", help="run in the background")
        item.set_defaults(handler=handler)
    commands.choices["api"].add_argument(
        "--ensure", action="store_true", help="start unless running, print port and token")
    commands.choices["api"].add_argument(
        "--auto", action="store_true", help="start in the background if api.direct is on")
    item = commands.add_parser("stop", help="stop detection or the API")
    item.add_argument("service", choices=("run", "api"))
    item.set_defaults(handler=stop)
    commands.add_parser("status", help="current state").set_defaults(handler=status)
    commands.add_parser("self-check", help="check required modules").set_defaults(handler=self_check)
    item = commands.add_parser("review", help="devices with a recent alert")
    item.set_defaults(handler=review)
    item = commands.add_parser("dismiss", help="no alerts for a device for a while")
    item.add_argument("mac")
    item.add_argument("--hours", type=positive, default=6)
    item.set_defaults(handler=dismiss)
    item = commands.add_parser("diag", help="troubleshooting figures, without addresses")
    item.add_argument("--seconds", type=positive, default=60)
    item.set_defaults(handler=diag)
    item = commands.add_parser("export", help="save CSV and JSON")
    item.add_argument("--hours", type=positive, default=24)
    item.add_argument("--coordinates", action="store_true", help="include exact coordinates")
    item.add_argument("-o", "--output")
    item.set_defaults(handler=export_files)
    actions = commands.add_parser("known", help="known devices").add_subparsers(
        dest="action", required=True)
    actions.add_parser("list")
    item = actions.add_parser("add")
    item.add_argument("mac")
    item.add_argument("note", nargs="?", default="")
    actions.add_parser("remove").add_argument("mac")
    actions.add_parser("learn").add_argument("--minutes", type=positive, default=15)
    commands.choices["known"].set_defaults(handler=known)
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        cfg = config.load(args.config)
    except config.ConfigError as error:
        print(f"Config: {error}", file=sys.stderr)
        return 2
    try:
        return args.handler(cfg, args)
    except StoreBusy:
        print("The database is in use. Try again in a minute.")
    except sqlite3.Error as error:
        if not repair.is_damage(error):
            raise
        repair.report(cfg["paths"]["runtime_dir"])
        print("The database is damaged. " + (
            "Detection will replace it, try again in a minute." if Lock(cfg, "run").owner()
            else "Start detection to replace it."))
    return 1
