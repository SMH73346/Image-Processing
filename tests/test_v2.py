"""Phase 4 (v2.0): model choice, Review paging, marketplace checks, extra outputs, the watch folder,
and that upgrading keeps existing projects 'done'."""
import hashlib
import json
import subprocess
import sys
import time
import zipfile
from pathlib import Path

import pytest
from PIL import Image

from core import checks, cutout, pipeline
from core.presets import load_preset
from core.projects import create_project, existing_outputs, settings_hash
from core.settings import Settings, extra_folder
from helpers import photo_with_cutout, product_photo, solid
from services import jobs, speed, watch

ROOT = Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------- upgrade safety
def test_settings_hash_matches_v1_for_unchanged_settings():
    """Fields added in v2 (check, extras) don't change the hash while unused, so a project done in
    v1 still counts as done after the upgrade."""
    v1_fields = ["steps", "model", "seg_max", "min_part", "dark_bg_threshold", "background", "custom_color",
                 "shadow", "shadow_strength", "size", "shape", "fill", "center_y", "max_upscale", "keep_edges",
                 "edge_tol", "pad_color", "format", "quality", "name_pattern"]
    s = Settings()
    v1 = {k: getattr(s, k) for k in v1_fields}
    assert settings_hash(s) == hashlib.md5(json.dumps(v1, sort_keys=True).encode()).hexdigest()[:12]
    s.check = "amazon"
    assert settings_hash(s) == settings_hash(Settings()), "a check doesn't change the output"
    s.extras = ["jpg:1000"]
    assert settings_hash(s) != settings_hash(Settings()), "extra outputs do"


# ---------------------------------------------------------------- AI model choice
def test_model_choice_is_validated():
    assert pipeline.validate(Settings(model="birefnet-general-lite"))[0] == []
    assert any("AI model" in e for e in pipeline.validate(Settings(model="nope"))[0])


def test_model_file_follows_rembg_home(monkeypatch, tmp_path):
    monkeypatch.setenv("REMBG_HOME", str(tmp_path))
    assert cutout.model_file("birefnet-general-lite") == \
        tmp_path / "models" / "birefnet-general-lite" / "birefnet-general-lite.onnx"


def test_speed_is_measured_per_model():
    speed.record_ai(70)
    assert speed.ai_seconds("birefnet-general-lite") == 12.0     # its own first guess, not 70
    speed.record_ai(20, "birefnet-general-lite")
    assert speed.ai_seconds("birefnet-general-lite") == 20.0 and speed.ai_seconds() == 70.0


# ---------------------------------------------------------------- Review at scale
def test_existing_outputs_lists_each_folder_once(tmp_path):
    a, b = solid(tmp_path / "out" / "a.webp", (1, 2, 3)), tmp_path / "out" / "b.webp"
    found = existing_outputs({"a": {"out": str(a)}, "b": {"out": str(b)}})
    import os
    assert os.path.normcase(str(a)) in found and os.path.normcase(str(b)) not in found


def test_review_gallery_pages_follow_the_current_image(tmp_path):
    gr = pytest.importorskip("gradio")
    from screens import common, review
    src = tmp_path / "photos"
    for i in range(review.PAGE + 5):
        Image.new("RGB", (16, 16), (i % 255, 9, 9)).save(src / f"img{i:04d}.jpg") if src.exists() else (
            src.mkdir(), Image.new("RGB", (16, 16), (i % 255, 9, 9)).save(src / f"img{i:04d}.jpg"))
    p = create_project("Paged", str(src), preset="Just compress")
    p.record(pipeline.run_batch(p.images(), p.get_settings(), p.cache_dir, p.out_dir), p.get_settings())
    common.APP.project = p
    try:
        items = review.review_items("All", "")
        first = review.review_gallery(items, items[0])
        assert len(first["value"]) == review.PAGE and first["label"].startswith("Showing 1–120 of 125")
        last = review.review_gallery(items, items[-1])
        assert len(last["value"]) == 5 and last["selected_index"] == 4
        gallery, *detail = review.review_page(items[0], items, +1)
        assert detail[-1] == items[review.PAGE], "Next page opens its first image"
    finally:
        common.APP.project = None


# ---------------------------------------------------------------- marketplace checks
def _white_product(path, size=2048, fill=0.9, bg=(255, 255, 255), fmt=None):
    im = Image.new("RGB", (size, size), bg)
    m = round(size * (1 - fill) / 2)
    im.paste((40, 60, 200), (m, m, size - m, size - m))
    im.save(path, format=fmt)
    return path


def test_amazon_main_image_passes_when_white_big_and_filled(tmp_path):
    assert checks.check(_white_product(tmp_path / "ok.jpg"), "amazon") == []


@pytest.mark.parametrize("make, words", [
    (lambda d: _white_product(d / "grey.jpg", bg=(240, 240, 240)), "isn't pure white"),
    (lambda d: _white_product(d / "small.jpg", fill=0.6), "at least 85% is needed"),
    (lambda d: _white_product(d / "tiny.jpg", size=600), "at least 1000 px"),
    (lambda d: _white_product(d / "web.webp"), "WEBP isn't accepted"),
])
def test_amazon_main_image_problems(tmp_path, make, words):
    assert any(words in x for x in checks.check(make(tmp_path), "amazon"))


def test_transparent_result_fails_the_white_background_rule(tmp_path):
    p = tmp_path / "t.png"
    Image.new("RGBA", (1200, 1200), (0, 0, 0, 0)).save(p)
    assert any("transparent" in x for x in checks.check(p, "amazon"))


def test_shopify_wants_square(tmp_path):
    p = product_photo(tmp_path / "wide.jpg", w=2000, h=1000)
    assert any("Not square" in x for x in checks.check(p, "shopify"))


def test_white_marketplace_preset_passes_its_own_check(tmp_path):
    # big enough that the 2.5x enlargement limit doesn't stop the product reaching 88% of the frame
    src = photo_with_cutout(tmp_path / "src", tmp_path / "cache", "p", 2400, 1800)
    s = load_preset("White marketplace")
    s.steps = [x for x in s.steps if x != "remove_bg"]           # use the ready-made cut-out
    r = pipeline.process_image(src, s, tmp_path / "cache", tmp_path / "out")
    assert r.ok and checks.check(r.out, "amazon") == []


def test_check_result_is_stored_when_recording(tmp_path):
    src = tmp_path / "photos"
    _white_product((src.mkdir() or src) / "w.jpg", size=1200)
    p = create_project("Checked", str(src), preset="Just compress")
    s = p.get_settings()
    s.check, s.format = "amazon", "jpg"
    p.record(pipeline.run_batch(p.images(), s, p.cache_dir, p.out_dir), s)
    assert p.load_status()["w"]["check"] == {"profile": "amazon", "problems": []}


# ---------------------------------------------------------------- extra outputs
def test_extra_outputs_are_saved_smaller_in_their_own_folders(tmp_path):
    src = photo_with_cutout(tmp_path / "src", tmp_path / "cache", "p")
    s = load_preset("Re-background")
    s.size, s.extras = 800, ["jpg:400", "png:0"]
    r = pipeline.process_image(src, s, tmp_path / "cache", tmp_path / "out")
    assert r.ok and [x.relative_to(tmp_path / "out").as_posix() for x in r.extras] == ["jpg-400/p.jpg", "png-full/p.png"]
    assert Image.open(r.extras[0]).size == (400, 400) and Image.open(r.extras[1]).size == (800, 800)


@pytest.mark.parametrize("extras, words", [(["gif:100"], "must look like"), (["jpg:5000"], "larger than"),
                                           (["jpg:100", "JPG:100"], "listed twice"),
                                           (["jpg:1", "jpg:20", "jpg:30", "png:0", "webp:40"], "At most")])
def test_bad_extra_outputs_are_refused(extras, words):
    s = Settings(extras=extras)
    assert any(words in e for e in pipeline.validate(s)[0]), pipeline.validate(s)[0]


def test_extra_folder_names():
    assert extra_folder("jpg:1000") == "jpg-1000" and extra_folder("png:0") == "png-full"


def test_zip_includes_extra_copies(tmp_path):
    pytest.importorskip("gradio")
    from screens import common, export
    src = tmp_path / "photos"
    product_photo(src / "a.jpg")
    p = create_project("Extras", str(src), preset="Just compress")
    s = p.get_settings()
    s.extras = ["jpg:200"]
    p.set_settings(s)
    p.save()
    p.record(pipeline.run_batch(p.images(), s, p.cache_dir, p.out_dir), s)
    common.APP.project = p
    try:
        assert sorted(zipfile.ZipFile(export.export_zip()).namelist()) == ["a.webp", "jpg-200/a.jpg"]
    finally:
        common.APP.project = None


# ---------------------------------------------------------------- watch folder
def test_watch_folder_processes_only_new_photos_once_they_stop_changing(tmp_path):
    src = tmp_path / "photos"
    product_photo(src / "old.jpg")
    p = create_project("Watched", str(src), preset="Just compress")
    w = watch.Watcher(p.name, interval=3600)          # driven by hand below, not by its thread
    w.start()
    try:
        assert w.look() == [], "photos already there are left alone"
        product_photo(src / "new.jpg")
        assert w.look() == [], "a photo seen for the first time may still be copying"
        assert [f.name for f in w.look()] == ["new.jpg"]
        assert jobs.wait(60)
        assert w.look() == [], "not sent twice"
        assert p.load_status()["new"]["ok"] and "old" not in p.load_status()
    finally:
        w.stop()


def test_watch_folder_waits_for_a_running_job(tmp_path, monkeypatch):
    src = tmp_path / "photos"
    src.mkdir()
    p = create_project("Busy watch", str(src), preset="Just compress")
    w = watch.Watcher(p.name, interval=3600)
    w.start()
    try:
        product_photo(src / "a.jpg")
        w.look()
        with monkeypatch.context() as m:              # (not monkeypatch.undo: that would undo the
            m.setattr(jobs, "is_running", lambda: True)   # fixture that keeps tests out of projects/)
            assert w.look() == [] and "waiting for the current run" in w.message
        assert [f.name for f in w.look()] == ["a.jpg"]
        jobs.wait(60)
    finally:
        w.stop()


# ---------------------------------------------------------------- command line
def test_command_line_extra_and_check(tmp_path):
    src = tmp_path / "src"
    _white_product((src.mkdir() or src) / "w.jpg", size=1200)
    out = subprocess.run([sys.executable, str(ROOT / "process.py"), "--preset", "Just compress", "--src", str(src),
                          "--out", str(tmp_path / "out"), "--cache", str(tmp_path / "c"), "--format", "jpg",
                          "--extra", "webp:300", "--check", "amazon", "--workers", "1"],
                         capture_output=True, text=True, cwd=ROOT, timeout=120)
    assert out.returncode == 0, out.stderr
    assert "+ 1 extra" in out.stdout and "check:" not in out.stdout
    assert (tmp_path / "out" / "webp-300" / "w.webp").exists()


def test_process_screen_watch_toggle_and_timer(tmp_path):
    """The Process screen's handlers (a name clash once made them fail while the service tests passed)."""
    gr = pytest.importorskip("gradio")
    from screens import common, run
    src = tmp_path / "photos"
    product_photo(src / "a.jpg")
    p = create_project("Screen watch", str(src), preset="Just compress")
    common.APP.project = p
    try:
        line, _ = run.toggle_watch(True)
        assert watch.current() is not None and watch.current().project_name == p.name
        out = run.tick()
        assert len(out) == 2 + 5
        common.APP.project = create_project("Another", str(src), preset="Just compress")
        _, box, *_ = run.tick()
        assert watch.current() is None and box["value"] is False, "opening another project stops watching"
        run.toggle_watch(False)
    finally:
        watch.stop()
        common.APP.project = None


def test_first_start_without_projects_shows_no_error():
    """A fresh install has no project: the page-load preview used to raise 'Open or create a project first'."""
    pytest.importorskip("gradio")
    from screens import common, project, settings
    common.APP.project = None
    outputs = project.on_load(16)
    assert "Open a project" in outputs[1]
    image, note = settings.render_preview(None)
    assert image is None and "Open or create a project" in note
