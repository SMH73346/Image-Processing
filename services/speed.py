"""How fast this PC really is, for honest time estimates.

The app used to assume 30 s per AI cut-out; on some PCs it is more than twice that. Every real AI
cut-out and model load is timed and kept as a running average in projects/_speed.json."""
import threading

import core.projects as projects
from core.cutout import DEFAULT_MODEL
from core.storage import read_json, write_json

DEFAULTS = {"ai_seconds": 30.0, "model_load_seconds": 15.0}
# first guesses for other models, until this PC has measured them
MODEL_GUESS = {"birefnet-general-lite": {"ai_seconds": 12.0, "model_load_seconds": 6.0}}


def _key(name: str, model: str) -> str:
    return name if model == DEFAULT_MODEL else f"{name}:{model}"


WEIGHT = 0.3            # share of each new measurement in the running average
_lock = threading.Lock()


def _path():
    return projects.PROJECTS_DIR / "_speed.json"   # looked up when used, so tests can redirect it


def _load() -> dict:
    data = read_json(_path(), {})
    return {**DEFAULTS, **(data if isinstance(data, dict) else {})}


def _get(name: str, model: str) -> float:
    data = _load()
    return float(data.get(_key(name, model), MODEL_GUESS.get(model, DEFAULTS)[name]))


def ai_seconds(model: str = DEFAULT_MODEL) -> float:
    """Expected seconds for one AI cut-out with this model on this PC."""
    return _get("ai_seconds", model)


def model_load_seconds(model: str = DEFAULT_MODEL) -> float:
    return _get("model_load_seconds", model)


def _record(name: str, seconds: float, model: str) -> None:
    if not seconds or seconds <= 0:
        return
    key = _key(name, model)
    with _lock:
        data = _load()
        measured = data.get(f"{key}_measured", 0)
        data[key] = seconds if not measured else (1 - WEIGHT) * _get(name, model) + WEIGHT * seconds
        data[f"{key}_measured"] = measured + 1
        try:
            write_json(_path(), data)
        except OSError:
            pass  # an estimate is never worth an error


def record_ai(seconds: float, model: str = DEFAULT_MODEL) -> None:
    _record("ai_seconds", seconds, model)


def record_model_load(seconds: float, model: str = DEFAULT_MODEL) -> None:
    _record("model_load_seconds", seconds, model)
