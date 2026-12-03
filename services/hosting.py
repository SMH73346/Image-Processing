"""The hosted demo: Plinth on a public server instead of the user's own PC.

Switched on with the environment variable PLINTH_HOSTED=1 (the Dockerfile sets it). Then:
- every visitor gets a private workspace (their own projects and presets), kept for the browser
  through a random id in its local storage, and deleted after PLINTH_KEEP_HOURS without a visit;
- photos are uploaded instead of read from a folder, with limits on count and size;
- runs from all visitors share the server: at most PLINTH_PARALLEL_RUNS run at once, the rest wait.

The desktop app never imports anything here that changes its behaviour: with PLINTH_HOSTED unset
every function below is a no-op or returns the desktop answer."""
import os
import re
import shutil
import threading
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


HOSTED = os.environ.get("PLINTH_HOSTED", "").strip().lower() in ("1", "true", "yes")
DATA_DIR = Path(os.environ.get("PLINTH_DATA", ROOT / "workspaces")).resolve()
MAX_PHOTOS = _int("PLINTH_MAX_PHOTOS", 25)          # per project
MAX_PROJECTS = _int("PLINTH_MAX_PROJECTS", 3)       # per visitor
MAX_FILE_MB = _int("PLINTH_MAX_FILE_MB", 20)
KEEP_HOURS = _int("PLINTH_KEEP_HOURS", 6)
PARALLEL_RUNS = max(1, _int("PLINTH_PARALLEL_RUNS", 1))
# new projects use the faster model: on a shared CPU server the best one takes a minute or more per photo
MODEL = os.environ.get("PLINTH_MODEL", "birefnet-general-lite")
CLEAN_EVERY = 15 * 60

_ID = re.compile(r"^[0-9a-f]{32}$")
_lock = threading.Lock()
_by_session: dict[str, str] = {}        # Gradio session -> workspace id
_open: dict[str, object] = {}           # workspace id -> the project open in it
_last_touch: dict[str, float] = {}


# ------------------------------------------------------------------ who is asking
def _session() -> str | None:
    """The Gradio session of the event being handled, or None outside an event (a worker thread)."""
    from gradio.context import LocalContext
    req = LocalContext.request.get(None)
    return getattr(req, "session_hash", None) if req is not None else None


def workspace_id() -> str | None:
    """The current visitor's workspace id (made on first use), or None outside an event."""
    session = _session()
    if session is None:
        return None
    with _lock:
        ws = _by_session.get(session)
        if ws is None:
            ws = _by_session[session] = uuid.uuid4().hex
    _touch(ws)
    return ws


def workspace_dir(ws: str | None = None) -> Path | None:
    ws = ws or workspace_id()
    return DATA_DIR / ws if ws else None


def projects_dir() -> Path | None:
    """For core.projects.workspace_resolver: the visitor's projects folder. Outside an event (a run's
    worker) it returns a folder no visitor can see, so nothing ever lands in another visitor's space."""
    ws = workspace_dir()
    return (ws if ws else DATA_DIR / "_no-visitor") / "projects"


def bind(saved_id: str | None) -> str:
    """At page load: reconnect this browser to the workspace it had (its id is kept in the browser),
    or keep the new one. Returns the id for the browser to keep."""
    session = _session()
    if saved_id and _ID.match(saved_id) and (DATA_DIR / saved_id).is_dir() and session:
        with _lock:
            _by_session[session] = saved_id
    ws = workspace_id() or ""
    if ws:
        (DATA_DIR / ws).mkdir(parents=True, exist_ok=True)
    return ws


def browser_secret() -> str:
    """The key the browser's copy of the workspace id is encrypted with. It must stay the same across
    restarts (Gradio makes a new one each start), or every visitor loses their work at each deploy:
    PLINTH_SECRET if set, else one made once and kept next to the data folder (not in it: the data
    folder is served to browsers, so a file there could be downloaded)."""
    if os.environ.get("PLINTH_SECRET"):
        return os.environ["PLINTH_SECRET"]
    f = DATA_DIR.parent / ".plinth-browser-secret"
    with _lock:
        if not f.exists():
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(uuid.uuid4().hex + uuid.uuid4().hex, encoding="utf-8")
        return f.read_text(encoding="utf-8").strip()


def _touch(ws: str) -> None:
    now = time.time()
    if now - _last_touch.get(ws, 0) < 60:
        return
    _last_touch[ws] = now
    d = DATA_DIR / ws
    if d.is_dir():
        os.utime(d, (now, now))


# ------------------------------------------------------------------ the open project, per visitor
def get_open():
    ws = workspace_id()
    return _open.get(ws) if ws else None


def set_open(project) -> None:
    ws = workspace_id()
    if ws:
        _open[ws] = project


def run_key() -> str:
    """Which run belongs to the asker: one per visitor when hosted, one for the whole app otherwise."""
    return (workspace_id() or "") if HOSTED else ""


# ------------------------------------------------------------------ uploads
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp", ".avif", ".tif", ".tiff", ".bmp", ".heic", ".heif"}


def _safe_name(name: str) -> str:
    stem, suffix = os.path.splitext(os.path.basename(name))
    stem = re.sub(r"[^A-Za-z0-9._ -]+", "-", stem).strip(" .-") or "photo"
    return stem[:80] + suffix.lower()


def save_uploads(files: list, folder: Path, already: int = 0) -> tuple[int, list[str]]:
    """Copy uploaded photos into `folder`. Returns (photos added, notes about the ones left out)."""
    folder.mkdir(parents=True, exist_ok=True)
    added, notes = 0, []
    for f in files or []:
        path = Path(getattr(f, "name", None) or str(f))
        name = _safe_name(getattr(f, "orig_name", None) or path.name)
        if Path(name).suffix not in IMAGE_SUFFIXES:
            notes.append(f"{name}: not a photo format Plinth reads")
            continue
        if path.stat().st_size > MAX_FILE_MB * 1024 * 1024:
            notes.append(f"{name}: larger than {MAX_FILE_MB} MB")
            continue
        if already + added >= MAX_PHOTOS:
            notes.append(f"{name}: the demo takes up to {MAX_PHOTOS} photos per project")
            continue
        shutil.copyfile(path, folder / name)
        added += 1
    return added, notes


def uploads_dir() -> Path:
    """A new, empty folder in the visitor's workspace for a project's photos."""
    d = workspace_dir() / "photos" / uuid.uuid4().hex[:12]
    d.mkdir(parents=True, exist_ok=True)
    return d


# ------------------------------------------------------------------ clean-up
def clean_old(now: float | None = None) -> int:
    """Delete workspaces nobody has visited for KEEP_HOURS. Returns how many were deleted."""
    now = now or time.time()
    gone = 0
    if not DATA_DIR.exists():
        return 0
    for d in DATA_DIR.iterdir():
        if d.is_dir() and _ID.match(d.name) and now - d.stat().st_mtime > KEEP_HOURS * 3600:
            shutil.rmtree(d, ignore_errors=True)
            _open.pop(d.name, None)
            gone += 1
    return gone


def _cleaner() -> None:
    while True:
        try:
            clean_old()
        except Exception as e:  # never stops the app
            print(f"Warning: workspace clean-up failed: {e}")
        time.sleep(CLEAN_EVERY)


def install() -> None:
    """Switch the app to hosted mode (called once at start-up when HOSTED)."""
    from core import projects
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    projects.workspace_resolver = projects_dir
    threading.Thread(target=_cleaner, name="workspace-cleaner", daemon=True).start()
