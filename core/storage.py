"""Crash-safe JSON files for projects, status and presets.

write_json() never leaves a half-written file: it writes a temporary file next to the target and
swaps it in with os.replace(). The previous good version is kept as <name>.bak.

read_json() survives a damaged file: it falls back to the .bak copy, or to a default, and first
keeps the damaged file as <name>.corrupt-<time> so nothing is silently thrown away."""
import json
import os
import shutil
import tempfile
import time
from pathlib import Path

_MISSING = object()


def backup_path(path: Path) -> Path:
    return path.with_name(path.name + ".bak")


def _replace(src: str, dst: Path, tries: int = 10) -> None:
    """os.replace with a few retries: on Windows a virus scanner or indexer can hold the file briefly."""
    for i in range(tries):
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            if i == tries - 1:
                raise
            time.sleep(0.05 * (i + 1))


def write_json(path: Path, data, indent: int = 2) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, indent=indent)
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        if path.exists():
            try:
                json.loads(path.read_text(encoding="utf-8"))  # only back up a file that is itself valid
                shutil.copy2(path, backup_path(path))
            except (OSError, ValueError):
                pass
        _replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def _load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def read_json(path: Path, default=_MISSING):
    """The file's data; if it is damaged, the backup's; else `default` (or the original error if no
    default is given). A damaged file is kept as <name>.corrupt-<time> before anything else happens."""
    path = Path(path)
    if not path.exists():
        if default is _MISSING:
            raise FileNotFoundError(path)
        return default
    try:
        return _load(path)
    except (OSError, ValueError) as err:
        first_error = err
    keep = path.with_name(f"{path.name}.corrupt-{time.strftime('%Y%m%d-%H%M%S')}")
    try:
        shutil.copy2(path, keep)
    except OSError:
        pass
    data = _MISSING
    bak = backup_path(path)
    if bak.exists():
        try:
            data = _load(bak)
            print(f"Warning: {path} was damaged; restored its backup (damaged copy kept as {keep.name}).")
        except (OSError, ValueError):
            pass
    if data is _MISSING:
        print(f"Warning: {path} was damaged and has no usable backup (damaged copy kept as {keep.name}).")
        if default is _MISSING:
            raise first_error
        data = default
    try:
        write_json(path, data)  # repair it once, so the next read doesn't go through this again
    except OSError:
        pass
    return data
