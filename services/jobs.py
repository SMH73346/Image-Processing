"""The batch run as a server-side job.

A run belongs to the app, not to a browser tab: the worker thread records every result itself and
keeps its progress in a Job. Any page (the one that started it, or one opened or reloaded later)
just reads Job.snapshot() to show it. One run at a time (in the hosted demo: one per visitor, and at
most hosting.PARALLEL_RUNS working at once; the others wait their turn)."""
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

from core import cutout
from core.pipeline import ImageResult, run_batch
from core.projects import Project, settings_hash
from core.settings import Settings
from core.storage import read_json, write_json

from . import hosting, speed

LOG_LINES = 300


@dataclass
class Snapshot:
    """A consistent copy of a job's progress, for display."""
    project: str
    total: int
    done: int
    failed: int
    elapsed: float
    eta: float | None
    label: str
    log: list[tuple[str, str]]     # (tone, text): tone 'ok' or 'err'
    last_out: Path | None          # the last finished image
    finished: bool
    cancelled: bool


@dataclass
class Job:
    project: Project
    files: list[Path]
    settings: Settings
    recut: bool = False
    started: float = field(default_factory=time.time)
    ended: float | None = None
    done: int = 0
    failed: int = 0
    label: str = "Starting…"
    log: list[tuple[str, str]] = field(default_factory=list)          # the last LOG_LINES, for the page
    full_log: list[tuple[str, str]] = field(default_factory=list)     # everything, for the saved log
    last_out: Path | None = None
    finished: bool = False
    cancel_event: threading.Event = field(default_factory=threading.Event)
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)
    _slot: bool = False        # holds one of the server's run places

    # ------------------------------------------------------------ worker side
    def _add(self, r: ImageResult) -> None:
        if r.used_ai:
            speed.record_ai(r.seconds, self.settings.model)
        try:
            self.project.record([r], self.settings)   # saved here, whatever the pages do
        except Exception as e:
            self._note("err", f"Couldn't save the status of {r.src.name}: {e}")
        with self._lock:
            self.done += 1
            if r.ok:
                self.last_out = r.out
                line = ("ok", f"{r.src.name} → {r.out.name} ({r.message}, {r.seconds:.0f}s"
                              f"{', AI' if r.used_ai else ''})")
            else:
                self.failed += 1
                line = ("err", f"{r.src.name}: {r.message}")
            self.log.append(line)
            self.full_log.append(line)
            # images finish out of order when several run at once, so name the last one finished
            self.label = (f"Last finished: {r.src.name} · working on the next…" if self.done < len(self.files)
                          else "Finishing…")
            del self.log[:-LOG_LINES]

    def _note(self, tone: str, text: str) -> None:
        with self._lock:
            self.log.append((tone, text))
            self.full_log.append((tone, text))

    def _run(self) -> None:
        s = self.settings
        try:
            with self._lock:
                self.label = "Waiting for the server…"
            while not _slots.acquire(timeout=1.0):          # hosted: wait for a free place
                if self.cancel_event.is_set():
                    break
                ahead = _queue_position(self)
                with self._lock:
                    self.label = (f"Waiting in line: {ahead} run(s) from other visitors ahead of you…"
                                  if ahead else "Starting…")
            else:
                self._slot = True
            if self.cancel_event.is_set():
                return
            needs_ai = s.has("remove_bg") and any(
                self.recut or not cutout.is_cached(f, self.project.cache_dir) for f in self.files)
            if needs_ai and not cutout.model_loaded(s.model):
                with self._lock:
                    self.label = "Loading the AI model (first time only)…"
                t0 = time.time()
                cutout.load_model(s.model)
                speed.record_model_load(time.time() - t0, s.model)
            with self._lock:
                self.label = f"Working on {self.files[0].name}…"
            run_batch(self.files, s, self.project.cache_dir, self.project.out_dir, self.recut,
                      on_progress=lambda i, n, r: self._add(r), should_cancel=self.cancel_event.is_set)
        except Exception as e:
            self._note("err", f"Error: {e}")
        finally:
            if self._slot:
                _slots.release()
                self._slot = False
            with self._lock:
                self.ended = time.time()
                if self.cancel_event.is_set() and self.done < len(self.files):
                    self.label = f"Cancelled after {self.done} image(s)."
                else:
                    self.label = (f"Finished: {self.done - self.failed} done, {self.failed} failed. "
                                  "Go to Check, then Deliver.")
            try:  # the history is written before the run counts as finished, so whoever waits sees it
                save_history(self)
            except Exception as e:  # a history that can't be written never spoils the run itself
                print(f"Warning: couldn't save the run history: {e}")
            with self._lock:
                self.finished = True

    # ------------------------------------------------------------ page side
    def snapshot(self) -> Snapshot:
        with self._lock:
            elapsed = (self.ended or time.time()) - self.started
            eta = (elapsed / self.done * (len(self.files) - self.done)
                   if self.done and not self.finished else None)
            return Snapshot(self.project.name, len(self.files), self.done, self.failed, elapsed, eta,
                            self.label, list(self.log), self.last_out, self.finished,
                            self.cancel_event.is_set())


# ------------------------------------------------------------ run history
HISTORY_KEEP = 50


def save_history(job: Job) -> None:
    """Keep a record of the run in the project: runs/<time>.log (every line) and runs.json (a summary
    of the last HISTORY_KEEP runs)."""
    p = job.project
    stamp = time.strftime("%Y%m%d-%H%M%S", time.localtime(job.started))
    runs = p.dir / "runs"
    runs.mkdir(parents=True, exist_ok=True)
    marks = {"ok": "OK  ", "err": "FAIL"}
    lines = [f"{p.name} · run started {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(job.started))}",
             f"{len(job.files)} image(s) · steps: {', '.join(job.settings.steps)} · {job.settings.format} "
             f"{job.settings.size}px", ""]
    lines += [f"{marks.get(t, '    ')} {text}" for t, text in job.full_log]
    lines += ["", job.label]
    log_path = runs / f"{stamp}.log"
    log_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    entry = {"started": job.started, "ended": job.ended, "images": len(job.files), "done": job.done,
             "failed": job.failed, "cancelled": job.cancel_event.is_set() and job.done < len(job.files),
             "log": log_path.name, "settings": settings_hash(job.settings)}
    history = read_json(p.dir / "runs.json", [])
    history = (history if isinstance(history, list) else []) + [entry]
    write_json(p.dir / "runs.json", history[-HISTORY_KEEP:])
    for old in sorted(runs.glob("*.log"))[:-HISTORY_KEEP]:       # keep the logs that the list mentions
        old.unlink(missing_ok=True)


def history(p: Project, n: int = 10) -> list[dict]:
    """The project's last n runs, newest first."""
    data = read_json(p.dir / "runs.json", [])
    return list(reversed(data if isinstance(data, list) else []))[:n]


_jobs: dict[str, Job] = {}       # the latest job per owner (hosting.run_key(); "" in the desktop app)
_start_lock = threading.Lock()
_slots = threading.BoundedSemaphore(hosting.PARALLEL_RUNS if hosting.HOSTED else 1)


def _queue_position(job: Job) -> int:
    """How many unfinished runs started before this one and are still waiting or working."""
    return sum(1 for j in list(_jobs.values())
               if j is not job and not j.finished and j.started < job.started)


def current() -> Job | None:
    """The asker's running job, or their last one (finished) so a page can still show how it ended."""
    return _jobs.get(hosting.run_key())


def is_running() -> bool:
    job = current()
    return job is not None and not job.finished


def any_running() -> bool:
    return any(not j.finished for j in list(_jobs.values()))


def start(project: Project, files: list[Path], settings: Settings, recut: bool = False) -> Job:
    """Start a run in the background. Raises RuntimeError if one is already going."""
    with _start_lock:
        if is_running():
            raise RuntimeError("A run is already in progress.")
        job = Job(project, list(files), settings, recut)
        _jobs[hosting.run_key()] = job
        threading.Thread(target=job._run, name="batch-run", daemon=True).start()
        return job


def cancel() -> bool:
    """Ask the running job to stop after the current image. False if nothing is running."""
    job = current()
    if job is None or job.finished:
        return False
    job.cancel_event.set()
    return True


def wait(timeout: float | None = None) -> bool:
    """Block until every job ends (for tests and the command line). True if they did."""
    deadline = None if timeout is None else time.time() + timeout
    while any_running():
        if deadline is not None and time.time() > deadline:
            return False
        time.sleep(0.05)
    return True
