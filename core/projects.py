"""Projects: one batch of photos with its own settings, cut-out cache, output folder and status."""
import hashlib
import json
import os
import re
import threading
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

from . import cutout, export
from .storage import read_json, write_json
from .pipeline import ImageResult, find_images
from .settings import Settings

ROOT = Path(__file__).resolve().parent.parent
PROJECTS_DIR = ROOT / "projects"
# The hosted demo gives every visitor their own projects folder: it installs a function here that
# returns the current visitor's folder (None = the normal PROJECTS_DIR). The desktop app leaves it None.
workspace_resolver = None


def projects_dir() -> Path:
    """The folder projects are listed in and created in, looked up at call time."""
    found = workspace_resolver() if workspace_resolver is not None else None
    return Path(found) if found else PROJECTS_DIR
# status.json is read-modified-written by the run worker and by Review at the same time: one lock
_STATUS_LOCK = threading.RLock()


def slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "project"


@dataclass
class Project:
    name: str
    src: str                      # folder with the original photos
    out: str = ""                 # finished images (default: <project>/output)
    cache: str = ""               # AI cut-outs (default: <project>/cutouts)
    preset: str = "Shopify product"
    settings: dict = field(default_factory=lambda: Settings().to_dict())
    created: float = field(default_factory=time.time)
    updated: float = field(default_factory=time.time)
    archived: bool = False        # hidden from the project list unless archived ones are shown
    # the projects folder this project lives in (not saved): set when it is opened or created, so a
    # run's worker thread still finds it in the hosted demo, where the folder depends on the visitor
    home: str = field(default="", repr=False, compare=False)

    @property
    def slug(self) -> str:
        return slugify(self.name)

    @property
    def dir(self) -> Path:
        return (Path(self.home) if self.home else projects_dir()) / self.slug

    @property
    def src_dir(self) -> Path:
        return Path(self.src)

    @property
    def out_dir(self) -> Path:
        return Path(self.out) if self.out else self.dir / "output"

    @property
    def cache_dir(self) -> Path:
        return Path(self.cache) if self.cache else self.dir / "cutouts"

    def get_settings(self) -> Settings:
        return Settings.from_dict(self.settings)

    def set_settings(self, s: Settings) -> None:
        self.settings = s.to_dict()

    def images(self, only=None) -> list[Path]:
        return find_images(self.src_dir, only) if self.src_dir.exists() else []

    def save(self) -> None:
        self.updated = time.time()
        self.dir.mkdir(parents=True, exist_ok=True)
        data = asdict(self)
        data.pop("home")
        write_json(self.dir / "project.json", data)

    # ---------------------------------------------------------- status per image
    @property
    def status_path(self) -> Path:
        return self.dir / "status.json"

    def load_status(self) -> dict:
        with _STATUS_LOCK:
            status = read_json(self.status_path, {})
        return status if isinstance(status, dict) else {}

    def _write_status(self, status: dict) -> None:
        with _STATUS_LOCK:
            write_json(self.status_path, status, indent=1)

    def record(self, results: list[ImageResult], s: Settings) -> None:
        """Store run results. A re-processed image is a new result, so its review resets
        (the note is kept, since it usually describes what still needs doing)."""
        h = settings_hash(s)
        checked = {r.src.stem: run_check(r.out, s.check) for r in results if r.ok and r.out}  # outside the lock
        with _STATUS_LOCK:
            status = self.load_status()
            for r in results:
                old = status.get(r.src.stem, {})
                status[r.src.stem] = {
                    "src": str(r.src), "out": str(r.out) if r.out else "", "ok": r.ok,
                    "message": r.message, "seconds": round(r.seconds, 1), "at": time.time(), "settings": h,
                    "review": "", "note": old.get("note", ""),
                    "touched": False if r.used_ai else old.get("touched", False),  # a new AI cut-out replaces edits
                    "extras": [str(x) for x in getattr(r, "extras", [])],
                    "check": checked.get(r.src.stem),
                }
            self._write_status(status)

    def mark_touched(self, stem: str, touched: bool = True) -> None:
        with _STATUS_LOCK:
            status = self.load_status()
            if stem in status:
                status[stem]["touched"] = touched
                self._write_status(status)

    def set_review(self, stems: list[str], review: str | None = None, note: str | None = None) -> None:
        """review: 'approved', 'needs_fix' or '' (not reviewed)."""
        if review not in (None, "", "approved", "needs_fix"):
            raise ValueError(f"unknown review state: {review}")
        with _STATUS_LOCK:
            status = self.load_status()
            for stem in stems:
                if stem not in status:
                    continue
                if review is not None:
                    status[stem]["review"] = review
                if note is not None:
                    status[stem]["note"] = note
            self._write_status(status)

    def review_counts(self) -> dict:
        status = self.load_status()
        names = {f.stem for f in self.images()}
        c = {"all": len(names), "not_reviewed": 0, "needs_fix": 0, "approved": 0, "failed": 0, "not_processed": 0}
        existing = existing_outputs(status)
        for stem in names:
            c[review_state(status.get(stem), existing)] += 1
        return c

    def is_up_to_date(self, src: Path, s: Settings, status: dict | None = None) -> bool:
        """Processed successfully with these exact settings, after the photo last changed."""
        st = (status if status is not None else self.load_status()).get(src.stem)
        return bool(st and st["ok"] and st["settings"] == settings_hash(s)
                    and Path(st["out"]).exists() and st["at"] >= src.stat().st_mtime)

    def scan(self) -> dict:
        files = self.images()
        s = self.get_settings()
        status = self.load_status()
        return {
            "images": len(files),
            "cut_out": sum(cutout.is_cached(f, self.cache_dir) for f in files),
            "up_to_date": sum(self.is_up_to_date(f, s, status) for f in files),
            "failed": sum(1 for f in files if f.stem in status and not status[f.stem]["ok"]),
            "src_exists": self.src_dir.exists(),
        }

    def expected_output(self, src: Path) -> Path:
        s = self.get_settings()
        fmt = s.format if s.has("export") else export.source_format(src)
        return export.output_path(self.out_dir, src, fmt, s.name_pattern)


def run_check(out, profile: str) -> dict | None:
    """{'profile': 'amazon', 'problems': [...]} for a finished image, or None when no check is set."""
    if not profile or not out:
        return None
    from .checks import check
    try:
        return {"profile": profile, "problems": check(Path(out), profile)}
    except Exception as e:
        return {"profile": profile, "problems": [f"Couldn't check the image: {e}"]}


def existing_outputs(status: dict) -> set[str]:
    """The result files that exist, as lower-case paths: one folder listing per output folder instead
    of one disk check per image (Review stays quick with thousands of images)."""
    folders = {str(Path(st["out"]).parent) for st in status.values() if st.get("out")}
    found = set()
    for folder in folders:
        try:
            with os.scandir(folder) as it:
                found.update(os.path.normcase(e.path) for e in it)
        except OSError:
            continue
    return found


def review_state(st: dict | None, existing: set[str] | None = None) -> str:
    """One image's state for Review: 'not_processed', 'failed' (including a result whose file is
    gone), 'not_reviewed', 'needs_fix' or 'approved'. Counts and filters both use this.
    `existing` (from existing_outputs) saves a disk check per image."""
    if not st:
        return "not_processed"
    out = st.get("out")
    there = bool(out) and (os.path.normcase(str(Path(out))) in existing if existing is not None
                           else Path(out).exists())
    if not st.get("ok") or not there:
        return "failed"
    return st.get("review") or "not_reviewed"


def settings_hash(s: Settings) -> str:
    """Fingerprint of everything that changes the output. `check` changes nothing in the files, and
    fields added after v1.0 are left out while at their default, so upgrading doesn't make every
    image count as 'not done with the current settings'."""
    d = s.to_dict()
    d.pop("check", None)
    if not d.get("extras"):
        d.pop("extras", None)
    if not d.get("fine_edges"):
        d.pop("fine_edges", None)
    if d.get("shadow_style") == "soft" or not d.get("shadow"):    # v2.1 fields, only while they matter
        d.pop("shadow_style", None)
    if d.get("background") != "gradient":
        for k in ("gradient_from", "gradient_to", "gradient_dir"):
            d.pop(k, None)
    if d.get("background") != "image":
        d.pop("bg_image", None)
    if not d.get("match_reference"):                 # colour match off: strength changes nothing
        d.pop("match_reference", None)
        d.pop("match_strength", None)
    return hashlib.md5(json.dumps(d, sort_keys=True).encode()).hexdigest()[:12]


def _from_file(path: Path) -> Project:
    data = read_json(path)
    data.pop("home", None)
    return Project(**data, home=str(path.parent.parent))


def list_projects(include_archived: bool = False) -> list[Project]:
    projects = []
    base = projects_dir()
    if base.exists():
        for p in base.glob("*/project.json"):
            try:
                projects.append(_from_file(p))
            except Exception:
                print(f"Warning: skipped a project that can't be read: {p}")
                continue
    projects = [p for p in projects if include_archived or not p.archived]
    return sorted(projects, key=lambda p: p.updated, reverse=True)


def load_project(name_or_slug: str) -> Project:
    return _from_file(projects_dir() / slugify(name_or_slug) / "project.json")


def create_project(name: str, src: str, out: str = "", cache: str = "", preset: str = "Shopify product",
                   settings: Settings | None = None) -> Project:
    name = name.strip()
    if not name:
        raise ValueError("Give the project a name.")
    base = projects_dir()
    if (base / slugify(name) / "project.json").exists():
        raise ValueError(f"A project called '{name}' already exists.")
    if not Path(src).is_dir():
        raise ValueError(f"Source folder not found: {src}")
    from .presets import load_preset
    p = Project(name=name, src=str(Path(src)), out=out, cache=cache, preset=preset,
                settings=(settings or load_preset(preset)).to_dict(), home=str(base))
    p.save()
    return p
