"""Watch folder: process new or changed photos automatically while the app is open.

Every few seconds the watcher looks at the open project's photo folder. A photo that appeared or
changed since watching began, and has stopped changing (same size and time on two looks in a row, so
a photo still being copied isn't picked up half-written), is processed with the project's current
settings as a normal run (services.jobs), when no other run is going. A photo that fails is not
retried until it changes again. Photos already there when watching starts are left alone; use
2 · Process for those."""
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

from core.pipeline import validate
from core.projects import load_project, settings_hash

from . import jobs

INTERVAL = 5.0   # seconds between looks at the folder


def _fingerprint(path: Path) -> tuple[int, int] | None:
    try:
        st = path.stat()
        return st.st_size, st.st_mtime_ns
    except OSError:
        return None


@dataclass
class Watcher:
    project_name: str
    interval: float = INTERVAL
    started: float = field(default_factory=time.time)
    last_look: float = 0.0
    runs_started: int = 0
    photos_sent: int = 0
    message: str = "Starting…"
    _stop: threading.Event = field(default_factory=threading.Event, repr=False)
    _seen: dict = field(default_factory=dict, repr=False)       # path -> fingerprint at the last look
    _handled: set = field(default_factory=set, repr=False)      # (path, fingerprint, settings) sent already
    _thread: threading.Thread | None = field(default=None, repr=False)

    def start(self) -> None:
        p = load_project(self.project_name)
        # what's there now is the baseline: only photos that appear or change from here on count
        for f in p.images():
            fp = _fingerprint(f)
            self._seen[f] = fp
            self._handled.add((f, fp, settings_hash(p.get_settings())))
        self._thread = threading.Thread(target=self._loop, name="watch-folder", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    @property
    def active(self) -> bool:
        return self._thread is not None and self._thread.is_alive() and not self._stop.is_set()

    def _loop(self) -> None:
        while not self._stop.wait(self.interval):
            try:
                self.look()
            except Exception as e:  # a bad look must not end the watching
                self.message = f"Couldn't check the folder: {e}"

    def look(self) -> list[Path]:
        """One look at the folder; starts a run for photos that are ready. Returns those photos."""
        self.last_look = time.time()
        p = load_project(self.project_name)          # fresh settings, as saved by the Settings screen
        s = p.get_settings()
        if not p.src_dir.exists():
            self.message = "The photo folder isn't there."
            return []
        h = settings_hash(s)
        now = {f: _fingerprint(f) for f in p.images()}
        steady = [f for f, fp in now.items() if fp is not None and self._seen.get(f) == fp]
        self._seen = now
        ready = [f for f in steady if (f, now[f], h) not in self._handled]
        if not ready:
            self.message = "Watching · nothing new"
            return []
        if validate(s)[0]:
            self.message = f"{len(ready)} new photo(s) waiting: fix the settings first"
            return []
        if jobs.is_running():
            self.message = f"{len(ready)} new photo(s) waiting for the current run to finish"
            return []
        status = p.load_status()
        ready = [f for f in ready if not p.is_up_to_date(f, s, status)]
        for f in steady:                              # handled, whether it runs now or was already done
            self._handled.add((f, now[f], h))
        if not ready:
            self.message = "Watching · nothing new"
            return []
        jobs.start(p, ready, s)
        self.runs_started += 1
        self.photos_sent += len(ready)
        self.message = f"Processing {len(ready)} new photo(s)…"
        return ready


_current: Watcher | None = None
_lock = threading.Lock()


def current() -> Watcher | None:
    return _current if _current and _current.active else None


def start(project_name: str, interval: float = INTERVAL) -> Watcher:
    """Watch this project's photo folder (stops watching any other)."""
    global _current
    with _lock:
        if _current:
            _current.stop()
        _current = Watcher(project_name, interval)
        _current.start()
        return _current


def stop() -> None:
    global _current
    with _lock:
        if _current:
            _current.stop()
        _current = None
