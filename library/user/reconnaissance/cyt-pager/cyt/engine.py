"""One detection cycle: collect, locate, store, score, notify."""
import glob
import json
import logging
import os
import time

from . import detector, repair
from .location import Gps, Locator
from .mac import Vendors, normalize
from .sources.ble import BleSource
from .sources.blue5 import Blue5Source
from .sources.clients import ClientCounts
from .sources.recon import ReconError, ReconSource
from .store import Store

log = logging.getLogger(__name__)
PRUNE_EVERY = 3600
RETRY_IN_USE = 60
RETRY_AFTER = 3600      # seconds until a damaged database that stayed is tried again


def own_addresses(root="/sys/class/net"):
    """The Pager's own interfaces: Recon may hear its access points, and they
    travel with the user. Read every time, because addresses can change."""
    found = set()
    for path in glob.glob(f"{root}/*/address"):
        try:
            with open(path, encoding="ascii") as handle:
                found.add(normalize(handle.read().strip()))
        except (OSError, ValueError):
            continue        # interface vanished meanwhile
    return found - {None}


class Engine:
    def __init__(self, cfg, store, notifier, recon=None, ble=None, gps=None,
                 clients=None):
        """store: None if the database is damaged; the first cycle then replaces it."""
        paths = cfg["paths"]
        self.cfg, self.store, self.notifier = cfg, None, notifier
        self.recon = recon or ReconSource(paths["recon_db"])
        self.clients = clients or ClientCounts()
        self.ble = ble
        if ble is None and cfg["ble"]["enabled"]:
            self.ble = Blue5Source(paths["blue5_db"]) if cfg["ble"]["source"] == "blue5" else \
                BleSource(cfg["ble"], paths["runtime_dir"],
                          cfg["poll_seconds"] - cfg["ble"]["scan_seconds"])
        self.gps = gps or Gps(cfg["location"]["gps"],
                             os.path.join(paths["runtime_dir"], "gps.json"))
        self.database = "ok"        # or why nothing is being saved
        self.retry_at = None
        self.told = False           # the user, that nothing is being saved
        self.checked_at = None      # when damage was reported, but not found
        if store is not None:
            self._use(store)
        self.vendors = Vendors(paths["oui"])
        self.status_path = os.path.join(paths["runtime_dir"], "status.json")
        self.recon_status = "starting"
        self.recon_active = None
        self.pruned = None

    def _use(self, store):
        try:
            self.locator, self.store = Locator(store, self.cfg["location"]), store
        except Exception as error:
            store.close()
            if not repair.is_damage(error):
                raise

    def cycle(self, now):
        """A tick that survives failures and gets a damaged database replaced."""
        try:
            if repair.reported(self.cfg["paths"]["runtime_dir"]) and self.store:
                self._recover(now)
            elif self.store is None and (self.retry_at is None
                                         or time.monotonic() >= self.retry_at):
                self._recover(now)
            if self.store is not None:
                try:
                    self.tick(now)
                    return
                except Exception as error:
                    if not repair.is_damage(error):
                        raise
                    log.error("Damaged database: %s", error)
                    self._recover(now)
            if self.store is None:
                if self.ble:
                    self.ble.drain()        # nowhere to put them
                self._write_status(now, None, 0, 0, 0)
            self.notifier.pump()
        except Exception:       # keep watching after a transient failure
            log.exception("Cycle failed")

    def _recover(self, now):
        """Open the database again, a new one if it is damaged."""
        path = self.cfg["paths"]["database"]
        if self.store:
            self.store.close()
            self.store = None
        try:
            kept = repair.replace(path, now)
            if kept is None:
                again = self.checked_at is not None \
                    and time.monotonic() - self.checked_at < RETRY_AFTER
                self.checked_at = time.monotonic()
                if again:
                    raise repair.NotReplaced("damage is reported, but the check does not find it")
                log.warning("Damage was reported, but the database is fine")
            self._use(Store(path))
            if self.store is None:
                raise repair.NotReplaced("the new database is damaged too")
        except Exception as error:
            in_use = isinstance(error, repair.InUse)
            self.retry_at = time.monotonic() + (RETRY_IN_USE if in_use else RETRY_AFTER)
            log.error("The damaged database was not replaced: %s", error)
            if not in_use and not self.told:
                self.told = True
                self.notifier.notice("DATABASE DAMAGED\nNothing is being saved."
                                     f"\n{str(error)[:80]}")
            self.database = str(error)[:200] or type(error).__name__
            return
        self.database, self.retry_at, self.told = "ok", None, False
        if kept:
            self.notifier.notice(
                "DATABASE REPLACED\nIt was damaged. Kept: "
                f"{kept['known']} known devices, {kept['places']} places. The history starts again."
                + ("" if kept["complete"] else "\nSome entries could not be read."))

    def tick(self, now):
        started = time.process_time()
        wifi = self._wifi(now)
        ble = self.ble.drain() if self.ble else []
        lookback = now - self.cfg["detection"]["lookback_hours"] * 3600
        place = self.locator.update(self.gps.read(), {o.mac for o in wifi if o.role == "ap"},
                                    now, self.store.mobile_aps(lookback))
        seen = self.store.record(wifi + ble, place, now, self.vendors)
        self._score(seen, lookback, now)
        self.notifier.pump()
        if self.pruned is None or abs(now - self.pruned) >= PRUNE_EVERY:
            keep = self.cfg["retention"]
            self.store.prune(now, keep["days"], keep["max_sightings"])
            repair.remove_old(self.cfg["paths"]["database"], now, keep["days"])
            self.locator.forget_before(now - keep["days"] * 86400)
            self.pruned = now
        self._write_status(now, place, len(wifi), len(ble), time.process_time() - started)

    def _wifi(self, now):
        try:
            found = self.recon.poll()
        except ReconError as error:
            if self.recon_status != str(error):
                log.error("Recon: %s", error)
            self.recon_status = str(error)
            return []
        own = own_addresses()
        found = [item for item in found if item.mac not in own]
        if found:
            self.recon_active = now
        if self.recon_active is None:
            self.recon_status = "waiting for new data"
        elif now - self.recon_active > 300:
            self.recon_status = "no new data for over 5 min"
        else:
            self.recon_status = "running"
        return self.clients.add(found)

    def _score(self, seen, lookback, now):
        cfg = self.cfg["detection"]
        known, dismissed = self.store.known(), self.store.dismissed(now)
        history = self.store.history(seen, lookback, now)
        verdicts = {}
        for device_id, obs in seen.items():
            if obs.mac in known:
                verdicts[device_id] = detector.Verdict("observed", "known device")
                continue
            verdict = detector.evaluate(history[device_id], cfg, obs.tracker, obs.randomized)
            verdicts[device_id] = verdict
            if obs.mac in dismissed or (obs.randomized and not obs.tracker
                                        and not cfg["alert_randomized"]):
                continue
            # Most devices never get this far, so the last alert is only looked up here.
            if verdict.level == detector.ACROSS and detector.should_alert(
                    verdict, self.store.last_alert(device_id), history[device_id], now, cfg):
                self.store.add_alert(device_id, verdict.level, verdict.reason, now)
                self.notifier.add(obs.mac, obs.name, obs.tracker, verdict.reason)
        self.store.set_levels(verdicts)

    def _write_status(self, now, place, wifi, ble, cpu):
        status = {"time": int(now), "recon": self.recon_status,
                  "ble": self.ble.status if self.ble else "off", "gps": self.gps.status,
                  "gps_source": self.gps.source,
                  "place": place, "wifi_devices": wifi, "ble_devices": ble,
                  "tick_cpu_seconds": round(cpu, 2), "database": self.database}
        temporary = self.status_path + ".tmp"
        with open(temporary, "w", encoding="utf-8") as handle:
            json.dump(status, handle)
        os.replace(temporary, self.status_path)

    def run(self, stopping):
        if self.ble:
            self.ble.start()
        try:
            self.gps.start()
            while not stopping.is_set():
                started = time.monotonic()
                self.cycle(time.time())
                stopping.wait(max(1, self.cfg["poll_seconds"] - (time.monotonic() - started)))
        finally:
            self.gps.stop()
            if self.ble:
                self.ble.stop()
