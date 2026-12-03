"""Phase 5: project housekeeping and run history, colour matching, fine edges, the light theme and
the GPU switch."""
import json
import os
from pathlib import Path

import cv2
import numpy as np
import pytest
from PIL import Image

from core import colormatch, cutout, edges, housekeeping, pipeline
from core.presets import load_preset, save_preset
from core.projects import create_project, list_projects, load_project, settings_hash
from core.settings import Settings
from helpers import product_photo
from services import jobs


# ---------------------------------------------------------------- housekeeping
@pytest.fixture
def done(tmp_path):
    src = tmp_path / "photos"
    for i in range(2):
        product_photo(src / f"img{i}.jpg")
    p = create_project("Spring set", str(src), preset="Just compress")
    p.record(pipeline.run_batch(p.images(), p.get_settings(), p.cache_dir, p.out_dir), p.get_settings())
    from core.sheets import thumbnail
    thumbnail(p.images()[0], p.dir / "_thumbs")
    return p


def test_usage_and_clearing_caches(done):
    rows = {label: (size, safe) for label, size, safe in housekeeping.usage(done)}
    assert rows["Thumbnails"][0] > 0 and rows["Thumbnails"][1] is True
    assert rows["Finished images"][0] > 0 and rows["Finished images"][1] is False
    freed = housekeeping.clear_caches(done)
    assert freed > 0 and not (done.dir / "_thumbs").exists()
    assert all(Path(st["out"]).exists() for st in done.load_status().values()), "results are never cleared"


def test_rename_moves_the_folder_and_its_saved_paths(done):
    old_dir = done.dir
    p = housekeeping.rename_project(done, "Spring set v2")
    assert not old_dir.exists() and p.dir.name == "spring-set-v2"
    st = load_project("Spring set v2").load_status()["img0"]
    assert Path(st["out"]).exists() and "spring-set-v2" in st["out"]
    assert housekeeping.rename_project(p, "Spring Set V2").name == "Spring Set V2", "same folder: just renamed"


def test_rename_to_another_projects_name_is_refused(done, tmp_path):
    create_project("Other", str(done.src_dir))
    with pytest.raises(ValueError, match="already exists"):
        housekeeping.rename_project(done, "Other")


def test_duplicate_shares_cut_outs_and_starts_fresh(done):
    q = housekeeping.duplicate_project(done, "Spring set Amazon")
    assert q.cache_dir == done.cache_dir and q.get_settings() == done.get_settings()
    assert q.load_status() == {} and q.out_dir != done.out_dir


def test_archived_projects_are_hidden_until_asked_for(done):
    housekeeping.set_archived(done, True)
    assert "Spring set" not in [p.name for p in list_projects()]
    assert "Spring set" in [p.name for p in list_projects(include_archived=True)]


def test_delete_keeps_cut_outs_another_project_uses(done):
    done.cache_dir.mkdir(parents=True, exist_ok=True)
    (done.cache_dir / "img0.png").write_bytes(b"cut-out")
    q = housekeeping.duplicate_project(done, "Copy")
    size, notes = housekeeping.delete_plan(done)
    assert any("Copy" in n for n in notes)
    housekeeping.delete_project(done)
    assert not done.dir.exists() and done.src_dir.exists(), "original photos are never touched"
    q = load_project("Copy")
    assert (q.cache_dir / "img0.png").read_bytes() == b"cut-out"


def test_run_history_and_log(done):
    job = jobs.start(done, done.images(), done.get_settings())
    assert jobs.wait(60)
    runs = jobs.history(done)
    assert runs[0]["images"] == 2 and runs[0]["done"] == 2 and runs[0]["failed"] == 0
    log = (done.dir / "runs" / runs[0]["log"]).read_text(encoding="utf-8")
    assert "img0.jpg" in log and "img1.jpg" in log and "Finished" in log


# ---------------------------------------------------------------- colour match
def _shot(folder, cache, name, backdrop, product):
    rgb = np.zeros((300, 400, 3), np.uint8)
    rgb[:] = backdrop
    rgb[75:225, 133:266] = product
    a = np.zeros((300, 400), np.uint8)
    a[75:225, 133:266] = 255
    folder.mkdir(parents=True, exist_ok=True)
    cache.mkdir(parents=True, exist_ok=True)
    Image.fromarray(rgb).save(folder / f"{name}.png")
    Image.fromarray(np.dstack([rgb, a]), "RGBA").save(cache / f"{name}.png")
    os.utime(cache / f"{name}.png", (2e9, 2e9))
    return folder / f"{name}.png"


def test_warm_session_is_matched_to_the_reference(tmp_path):
    src, cache = tmp_path / "src", tmp_path / "cache"
    ref = _shot(src, cache, "ref", (200, 200, 200), (40, 60, 200))
    warm = _shot(src, cache, "warm", (220, 200, 170), (44, 60, 170))     # the same product, warmer light
    s = Settings.from_dict({**load_preset("Re-background").to_dict(), "size": 256, "background": "white",
                            "shadow": False, "format": "png", "match_reference": str(ref)})
    r = pipeline.process_image(warm, s, cache, tmp_path / "out")
    assert np.abs(np.subtract(Image.open(r.out).convert("RGB").getpixel((128, 128)), (40, 60, 200))).max() <= 2
    s.match_strength = 0.0
    r = pipeline.process_image(warm, s, cache, tmp_path / "out0")
    assert Image.open(r.out).convert("RGB").getpixel((128, 128)) == (44, 60, 170)


def test_colour_match_without_a_cut_out_uses_the_border(tmp_path):
    ref = product_photo(tmp_path / "ref.jpg", color=(40, 60, 200), format="PNG")
    im = Image.open(ref).convert("RGB")
    dark = tmp_path / "dark.png"
    Image.fromarray((np.asarray(im) * 0.8).astype(np.uint8)).save(dark)        # same scene, under-exposed
    out = colormatch.match(Image.open(dark).convert("RGB"), colormatch.reference_rgb(ref))
    assert abs(out.getpixel((5, 5))[0] - im.getpixel((5, 5))[0]) <= 2


def test_colour_match_settings(tmp_path):
    assert any("colour reference" in e for e in pipeline.validate(Settings(match_reference=str(tmp_path / "x.jpg")))[0])
    assert settings_hash(Settings(match_strength=0.3)) == settings_hash(Settings()), "unused: no new hash"
    path = save_preset("Matched", Settings(match_reference=str(tmp_path / "r.jpg")))
    assert "match_reference" not in json.loads(path.read_text())["settings"], "presets don't carry a reference"


# ---------------------------------------------------------------- fine edges
def test_fine_edges_follow_strands_and_leave_solid_areas_alone():
    h = w = 1000
    rgb = np.full((h, w, 3), 220, np.uint8)
    rgb[300:700, 300:700] = (60, 40, 30)
    strands = np.zeros((h, w), np.uint8)
    for i in range(0, 400, 14):
        cv2.line(strands, (300 + i, 300), (303 + i, 280), 255, 1)
    rgb[strands > 0] = (60, 40, 30)
    alpha = np.zeros((h, w), np.uint8)
    alpha[300:700, 300:700] = 255
    alpha = cv2.GaussianBlur(alpha, (0, 0), 3)
    out = edges.refine_alpha(rgb, alpha)
    on = strands[270:300] > 0
    assert out[270:300][on].mean() > alpha[270:300][on].mean() * 2
    assert (out[400:600, 400:600] == alpha[400:600, 400:600]).all() and (out[:150, :150] == 0).all()


def test_fine_edges_setting_runs_in_the_pipeline(tmp_path):
    src = _shot(tmp_path / "src", tmp_path / "cache", "p", (220, 220, 220), (60, 40, 30))
    s = Settings.from_dict({**load_preset("Re-background").to_dict(), "size": 256, "fine_edges": True})
    assert pipeline.process_image(src, s, tmp_path / "cache", tmp_path / "out").ok
    assert settings_hash(Settings(fine_edges=False)) == settings_hash(Settings())


# ---------------------------------------------------------------- light theme, GPU switch
def test_light_theme_css_covers_ours_and_gradios_variables():
    pytest.importorskip("gradio")
    from ui import assets
    css = assets.light_css()
    assert css.startswith("body.plinth-light") and "--bg:#f6f5f2" in css and "--body-background-fill:#f6f5f2" in css
    js = assets.js()
    assert "__LIGHT_CSS__" not in js and "plinth-light" in js


def test_header_has_the_theme_switch():
    pytest.importorskip("gradio")
    from ui import h
    assert "data-plinth-theme" in h.header("x", [])


def test_cpu_only_switch(monkeypatch):
    monkeypatch.setenv("PLINTH_CPU_ONLY", "1")
    assert cutout.gpu_available() is False and cutout.accelerator() == "CPU"


def test_a_gpu_failure_mid_cutout_falls_back_to_the_cpu(tmp_path, monkeypatch):
    """Seen on a 1 GB integrated GPU: DirectML loads the model, then runs out of memory on every image."""
    import rembg
    calls = []

    class Session:
        def __init__(self, provider):
            self.inner_session = type("S", (), {"get_providers": lambda _self: [provider]})()

    def fake_remove(img, session, only_mask):
        calls.append(session.inner_session.get_providers()[0])
        if calls[-1] == "DmlExecutionProvider":
            raise RuntimeError("Not enough memory resources are available")
        return Image.new("L", img.size, 255)

    monkeypatch.setattr(rembg, "remove", fake_remove)
    monkeypatch.setattr(cutout, "_gpu_failed", False)
    monkeypatch.setattr(cutout, "_sessions", {"birefnet-general": Session("DmlExecutionProvider")})
    monkeypatch.setattr(cutout, "load_model", lambda m=cutout.DEFAULT_MODEL: cutout._sessions.setdefault(
        m, Session("CPUExecutionProvider")))
    src = product_photo(tmp_path / "a.jpg")
    assert cutout.cut_out(src).mode == "RGBA"
    assert calls == ["DmlExecutionProvider", "CPUExecutionProvider"]
    assert "ran out of memory" in cutout.accelerator() and not cutout.gpu_available()
