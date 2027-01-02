"""Programs on the Pager that turn a phone into its GPS: which are installed,
which one runs, and changing that.

To support another one, add a subclass of Source and list it in SOURCES. The API
and CYT Desk take the names and the order from there. Every source is expected to
give the Pager its earlier GPS source back when it stops.
"""
import glob
import os
import signal
import socket
import subprocess
import time

TIMEOUT = 100           # for a whole change: stop, start, and start the old one again


class SourceError(Exception):
    """In words for the user."""


def processes(name, proc="/proc"):
    """PIDs of the programs with this name."""
    found = []
    for path in glob.iglob(os.path.join(proc, "[0-9]*", "comm")):
        try:
            with open(path, encoding="utf-8", errors="replace") as handle:
                if handle.read().strip() == name:
                    found.append(int(path.split(os.sep)[-2]))
        except OSError:         # the process has just ended
            continue
    return found


def _environment():
    """Neither the laptop's SSH session nor the libraries of CYT's Python."""
    return {key: value for key, value in os.environ.items()
            if not key.startswith(("SSH_", "PYTHON")) and key != "LD_LIBRARY_PATH"}


def _left(deadline):
    return max(1.0, deadline - time.monotonic())


class Source:
    id = name = ""      # for the API, and for people
    kind = ""           # in gps_source, which older versions of CYT Desk know
    process = ""        # name of its process
    port = None         # where phones connect, if gps_source can tell how from that

    def state(self, cfg):
        """True while it runs, False if not, None if it is not installed. Asked
        every few seconds, so it starts no process."""
        raise NotImplementedError

    def start(self, cfg, deadline):
        """Return once it runs, or raise SourceError."""
        raise NotImplementedError

    def stop(self, cfg, deadline):
        """Return once it has stopped, or raise SourceError."""
        raise NotImplementedError


class GeoRelay(Source):
    """Its own script does the work, with its own lock and checks."""
    id = kind = process = "georelay"
    name = "GeoRelay"

    def state(self, cfg):
        script = cfg["paths"]["georelay"]
        if not os.path.isfile(script):
            return None
        program = os.path.join(os.path.dirname(os.path.realpath(script)), "georelay")
        folder = os.environ.get("GEORELAY_RUN_DIR", "/tmp/georelay")
        try:
            with open(os.path.join(folder, "pid"), encoding="ascii") as handle:
                running = os.readlink(f"/proc/{int(handle.read())}/exe")
        except (OSError, ValueError):
            return False
        # The kernel adds the suffix once an update has replaced the file.
        return running in (program, program + " (deleted)")

    def start(self, cfg, deadline):
        self._script(cfg, "start", deadline)

    def stop(self, cfg, deadline):
        self._script(cfg, "stop", deadline)

    def _script(self, cfg, command, deadline):
        try:
            result = subprocess.run([cfg["paths"]["georelay"], command],
                                    stdin=subprocess.DEVNULL, capture_output=True, text=True,
                                    errors="replace", env=_environment(), timeout=_left(deadline))
        except subprocess.TimeoutExpired:
            raise SourceError(f"GeoRelay: no answer to {command}") from None
        except OSError as error:
            raise SourceError(f"GeoRelay: {error.strerror}") from None
        if result.returncode:
            lines = (result.stdout + result.stderr).strip().splitlines()
            raise SourceError(lines[-1][:200] if lines else f"GeoRelay: {command} failed")


class Mobile2GPS(Source):
    """Its payload is a menu on the Pager's screen, so its program is run directly,
    the way the menu does it."""
    id, name, kind = "mobile2gps", "Mobile2GPS", "mobile"
    process = "Mobile2GPS"
    port = 1993
    start_seconds, stop_seconds = 20, 15

    @staticmethod
    def _program(cfg):
        return next((path for path in cfg["paths"]["mobile2gps"] if os.path.isfile(path)), None)

    def state(self, cfg):
        return bool(processes(self.process)) if self._program(cfg) else None

    def start(self, cfg, deadline):
        program = os.path.abspath(self._program(cfg))
        output = os.path.join(cfg["paths"]["runtime_dir"], "mobile2gps.log")
        try:
            os.makedirs(os.path.dirname(output), exist_ok=True)
            os.chmod(program, 0o755)        # a download is not executable
            # The shell ends at once and leaves the program to init, so that it
            # outlives this process. It keeps its certificate in the current folder.
            result = subprocess.run(
                ["/bin/sh", "-c", '"$0" >"$1" 2>&1 & echo $!', program, output],
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, text=True, timeout=_left(deadline),
                env=_environment(), cwd=os.path.dirname(program), start_new_session=True)
            pid = int(result.stdout)
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            raise SourceError(f"Mobile2GPS: {getattr(error, 'strerror', None) or 'not started'}") from None
        until = min(deadline, time.monotonic() + self.start_seconds)
        while time.monotonic() < until:
            time.sleep(0.25)
            if not os.path.exists(f"/proc/{pid}/exe"):
                raise SourceError(f"Mobile2GPS: {self._last_line(output) or 'ended at once'}")
            try:
                # It listens once the Pager's GPS has been switched to it.
                socket.create_connection(("127.0.0.1", self.port), timeout=1).close()
                return
            except OSError:
                continue
        self._signal([pid])
        raise SourceError(f"Mobile2GPS: not ready after {self.start_seconds} s")

    def stop(self, cfg, deadline):
        # Never killed: it would leave the Pager without its earlier GPS source.
        until = min(deadline, time.monotonic() + self.stop_seconds)
        self._signal(processes(self.process))
        while processes(self.process):
            if time.monotonic() > until:
                raise SourceError("Mobile2GPS: still running; try again")
            time.sleep(0.25)

    @staticmethod
    def _signal(pids):
        for pid in pids:
            try:
                os.kill(pid, signal.SIGTERM)
            except ProcessLookupError:
                pass

    @staticmethod
    def _last_line(path):
        try:
            with open(path, encoding="utf-8", errors="replace") as handle:
                lines = handle.read().strip().splitlines()
        except OSError:
            return ""
        return lines[-1][:200] if lines else ""


# In the order of the menu in CYT Desk, which offers the first one by default.
SOURCES = [GeoRelay(), Mobile2GPS()]


def overview(cfg):
    states = [(source, source.state(cfg)) for source in SOURCES]
    return [{"id": source.id, "name": source.name, "installed": state is not None,
             "running": bool(state)} for source, state in states]


def select(cfg, wanted):
    """Make this the only source that runs, or stop all of them if it is None. If
    it does not start, the one that ran before is started again."""
    deadline = time.monotonic() + TIMEOUT
    if wanted and wanted.state(cfg) is None:
        raise SourceError(f"{wanted.name} is not installed")
    running = [source for source in SOURCES if source.state(cfg)]
    before = [source for source in running if source is not wanted]
    for source in before:           # two of them would fight over the GPS setting
        source.stop(cfg, deadline)
    if not wanted or wanted in running:
        return
    try:
        wanted.start(cfg, deadline)
    except SourceError as error:
        if not before:
            raise
        old = before[0]
        try:
            old.start(cfg, deadline)
        except SourceError as second:
            raise SourceError(f"{error}. Now nothing runs: {second}") from None
        raise SourceError(f"{error}. {old.name} is running again.") from None
