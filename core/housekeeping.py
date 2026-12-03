"""Looking after projects: what they take on disk, clearing what can be re-made, and renaming,
duplicating, archiving and deleting them.

Nothing here touches the original photos. Folders outside the project's own folder (a chosen output
or cut-out folder) are never deleted."""
import os
import shutil
from pathlib import Path

from . import projects
from .projects import Project, create_project, list_projects, slugify

# folders inside a project that are only working copies: always safe to delete (re-made when needed)
CACHES = {"_thumbs": "Thumbnails", "_preview": "Previews", "exports": "Downloaded ZIPs"}
BACKGROUNDS_DIR = "backgrounds"   # uploaded background pictures (kept: the settings point at them)


def folder_size(path: Path) -> int:
    total = 0
    for root, _, files in os.walk(path):
        for f in files:
            try:
                total += os.path.getsize(os.path.join(root, f))
            except OSError:
                pass
    return total


def _inside(child: Path, parent: Path) -> bool:
    try:
        Path(os.path.abspath(child)).relative_to(os.path.abspath(parent))
        return True
    except ValueError:
        return False


def usage(p: Project) -> list[tuple[str, int, bool]]:
    """(what, bytes, safe to clear) for each part of the project kept in its own folder."""
    rows = []
    for folder, label in CACHES.items():
        rows.append((label, folder_size(p.dir / folder), True))
    for label, path in (("Cut-outs (AI results and touch-ups)", p.cache_dir), ("Finished images", p.out_dir),
                        ("Before/after sheets", p.dir / "review")):
        if _inside(path, p.dir):
            rows.append((label, folder_size(path), False))
    return rows


def clear_caches(p: Project) -> int:
    """Delete thumbnails, previews and old ZIPs. Returns the bytes freed."""
    freed = 0
    for folder in CACHES:
        path = p.dir / folder
        if path.exists():
            freed += folder_size(path)
            shutil.rmtree(path, ignore_errors=True)
    return freed


def _check_new_name(name: str) -> str:
    name = (name or "").strip()
    if not name:
        raise ValueError("Give the project a name.")
    if (projects.projects_dir() / slugify(name) / "project.json").exists():
        raise ValueError(f"A project called '{name}' (or a name that close) already exists.")
    return name


def rename_project(p: Project, new_name: str) -> Project:
    """Rename a project. Its folder moves with it, and saved paths that pointed inside it follow."""
    new_name = _check_new_name(new_name) if slugify(new_name) != p.slug else new_name.strip()
    old_dir = p.dir
    p.name = new_name
    new_dir = p.dir
    if new_dir != old_dir:
        os.replace(old_dir, new_dir)

    def moved(path: str) -> str:
        if path and _inside(Path(path), old_dir):
            return str(new_dir / Path(os.path.abspath(path)).relative_to(os.path.abspath(old_dir)))
        return path

    p.out, p.cache = moved(p.out), moved(p.cache)
    s = p.get_settings()
    if s.bg_image:                       # an uploaded background picture lives in the project's folder
        s.bg_image = moved(s.bg_image)
        p.set_settings(s)
    p.save()
    status = p.load_status()
    for st in status.values():
        for key in ("src", "out"):
            st[key] = moved(st.get(key, ""))
        st["extras"] = [moved(x) for x in st.get("extras") or []]
    p._write_status(status)
    return p


def duplicate_project(p: Project, new_name: str) -> Project:
    """A new project for the same photos with the same settings and a fresh status (for example an
    Amazon variant of a Shopify set). It shares the cut-outs, so no AI work is repeated."""
    new_name = _check_new_name(new_name)
    q = create_project(new_name, str(p.src_dir), preset=p.preset, settings=p.get_settings())
    q.cache = str(p.cache_dir)
    s = q.get_settings()
    if s.bg_image and _inside(Path(s.bg_image), p.dir) and Path(s.bg_image).is_file():
        from .background import store_background_image   # its own copy: deleting p mustn't break q
        s.bg_image = str(store_background_image(s.bg_image, q.dir / BACKGROUNDS_DIR))
        q.set_settings(s)
    q.save()
    return q


def set_archived(p: Project, archived: bool = True) -> None:
    p.archived = archived
    p.save()


def users_of(folder: Path, other_than: Project) -> list[str]:
    """Other projects whose cut-outs or output live in this folder."""
    names = []
    for q in list_projects(include_archived=True):
        if q.slug != other_than.slug and (_inside(q.cache_dir, folder) or _inside(q.out_dir, folder)):
            names.append(q.name)
    return names


def delete_plan(p: Project) -> tuple[int, list[str]]:
    """(bytes that would be deleted, notes) for deleting this project."""
    notes = []
    shared = users_of(p.dir, p)
    if shared:
        notes.append(f"Its cut-outs are also used by {', '.join(shared)}: they are kept.")
    for label, path in (("output folder", p.out_dir), ("cut-out folder", p.cache_dir)):
        if not _inside(path, p.dir):
            notes.append(f"The {label} {path} is outside the project and is kept.")
    size = folder_size(p.dir) - (folder_size(p.cache_dir) if shared and _inside(p.cache_dir, p.dir) else 0)
    return size, notes


def delete_project(p: Project) -> int:
    """Delete the project's own folder (settings, status, and the cut-outs and finished images kept in
    it). Cut-outs another project uses are moved to that project first. Returns the bytes freed."""
    size, _ = delete_plan(p)
    shared = users_of(p.dir, p)
    if shared and _inside(p.cache_dir, p.dir) and p.cache_dir.exists():
        heir = projects.load_project(shared[0])
        keep = heir.dir / "cutouts-shared"
        shutil.move(str(p.cache_dir), keep)
        for q in list_projects(include_archived=True):
            if q.slug != p.slug and _inside(q.cache_dir, p.cache_dir):
                q.cache = str(keep)
                q.save()
    shutil.rmtree(p.dir, ignore_errors=True)
    return size
