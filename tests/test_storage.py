"""P0-5: crash-safe JSON files."""
import json

import pytest

from core import storage
from core.presets import list_presets, load_preset, save_preset
from core.projects import create_project, list_projects, load_project
from core.settings import Settings
from helpers import product_photo


def test_write_is_atomic_and_keeps_a_backup(tmp_path):
    f = tmp_path / "a.json"
    storage.write_json(f, {"v": 1})
    storage.write_json(f, {"v": 2})
    assert json.loads(f.read_text()) == {"v": 2}
    assert json.loads(storage.backup_path(f).read_text()) == {"v": 1}
    assert not list(tmp_path.glob("*.tmp")), "no temporary files left behind"


def test_damaged_file_falls_back_to_backup_and_is_kept(tmp_path):
    f = tmp_path / "a.json"
    storage.write_json(f, {"v": 1})
    storage.write_json(f, {"v": 2})
    f.write_text('{"v": ', encoding="utf-8")  # half-written
    assert storage.read_json(f, {}) == {"v": 1}
    assert list(tmp_path.glob("a.json.corrupt-*")), "the damaged file is kept for inspection"
    assert json.loads(f.read_text()) == {"v": 1}, "the file is repaired, so it happens once"


def test_damaged_file_without_backup_gives_default(tmp_path):
    f = tmp_path / "a.json"
    f.write_text("{", encoding="utf-8")
    assert storage.read_json(f, {"empty": True}) == {"empty": True}
    with pytest.raises(FileNotFoundError):
        storage.read_json(tmp_path / "missing.json")


def test_damaged_status_json_does_not_break_the_project(tmp_path):
    p = create_project("Demo", str(product_photo(tmp_path / "src" / "a.jpg").parent))
    p.status_path.write_text('{"a": {', encoding="utf-8")
    assert p.scan()["images"] == 1          # used to raise JSONDecodeError
    assert p.load_status() == {}


def test_damaged_project_json_is_recovered_from_backup(tmp_path):
    p = create_project("Demo", str(product_photo(tmp_path / "src" / "a.jpg").parent))
    p.preset = "Light studio"
    p.save()
    (p.dir / "project.json").write_text("{", encoding="utf-8")
    assert load_project("Demo").name == "Demo"
    assert [x.name for x in list_projects()] == ["Demo"]


def test_broken_preset_file_is_skipped_not_fatal(isolated_data):
    save_preset("Mine", Settings(size=1024))
    (isolated_data / "presets" / "broken.json").write_text("{", encoding="utf-8")
    (isolated_data / "presets" / "wrong-shape.json").write_text("[1, 2]", encoding="utf-8")
    names = list_presets()                   # used to raise and stop the app from starting
    assert "Mine" in names
    assert load_preset("Mine").size == 1024


def test_presets_follow_a_redirected_folder(isolated_data):
    """The preset folder is looked up when called (it used to be fixed at import time)."""
    path = save_preset("Mine", Settings())
    assert path.parent == isolated_data / "presets"
