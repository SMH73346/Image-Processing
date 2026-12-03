"""Phase 3: more input formats, aspect ratios, multi-level undo/redo, ZIP download, consistent
review counts and safe preset names."""
import shutil
import zipfile

import numpy as np
import pytest
from PIL import Image

from core import pipeline, touchup
from core.color import HEIF
from core.framing import canvas_size
from core.presets import delete_preset, list_presets, load_preset, save_preset
from core.projects import create_project, review_state
from core.settings import Settings
from helpers import photo_with_cutout, product_photo


# ---------------------------------------------------------------- input formats
@pytest.mark.parametrize("ext, fmt", [(".tif", "TIFF"), (".tiff", "TIFF"), (".bmp", "BMP")])
def test_tiff_and_bmp_are_found_and_processed(tmp_path, ext, fmt):
    src = product_photo(tmp_path / f"scan{ext}", format=fmt)
    assert pipeline.find_images(tmp_path) == [src]
    r = pipeline.process_image(src, load_preset("Just compress"), tmp_path / "c", tmp_path / "o")
    assert r.ok and r.out.suffix == ".webp"


@pytest.mark.skipif(not HEIF, reason="pillow-heif not installed")
def test_heic_photos_are_found_and_processed(tmp_path):
    src = product_photo(tmp_path / "IMG_0001.HEIC", format="HEIF")
    assert pipeline.find_images(tmp_path) == [src]
    s = load_preset("Just compress")
    s.steps = ["framing"]                     # Convert off: HEIC becomes the closest web format
    r = pipeline.process_image(src, s, tmp_path / "c", tmp_path / "o")
    assert r.ok and r.out.suffix == ".jpg"


# ---------------------------------------------------------------- aspect ratios
@pytest.mark.parametrize("shape, size", [("square", (2000, 2000)), ("4:5", (1600, 2000)), ("3:4", (1500, 2000)),
                                         ("2:3", (1333, 2000)), ("16:9", (2000, 1125))])
def test_ratio_canvas_sizes(shape, size):
    assert canvas_size(400, 300, 2000, shape) == size


@pytest.mark.parametrize("shape", ["4:5", "16:9"])
def test_cutout_framed_to_a_ratio(tmp_path, shape):
    src = photo_with_cutout(tmp_path / "src", tmp_path / "cache", "p")
    s = Settings.from_dict({**load_preset("Re-background").to_dict(), "shape": shape, "size": 400})
    assert pipeline.validate(s)[0] == []
    r = pipeline.process_image(src, s, tmp_path / "cache", tmp_path / "out")
    assert Image.open(r.out).size == canvas_size(1, 1, 400, shape)


def test_just_compress_pads_to_the_ratio_without_enlarging(tmp_path):
    src = product_photo(tmp_path / "small.jpg", w=400, h=300)
    s = load_preset("Just compress")
    s.shape = "4:5"
    r = pipeline.process_image(src, s, tmp_path / "c", tmp_path / "o")
    assert Image.open(r.out).size == (400, 500)


# ---------------------------------------------------------------- undo / redo
def _paint(size, box, color=(255, 59, 48)):
    w, h = size
    layer = np.zeros((h, w, 4), np.uint8)
    x0, y0, x1, y1 = box
    layer[y0:y1, x0:x1] = (*color, 153)
    return layer


def _alpha(cache, xy):
    return np.asarray(Image.open(cache / "p.png"))[xy[1], xy[0], 3]


def test_several_applies_can_be_undone_and_redone(tmp_path):
    cache = tmp_path / "cache"
    src = photo_with_cutout(tmp_path / "src", cache, "p")          # product covers x 133..266, y 75..225
    spots = [(150, 100), (200, 100), (250, 100)]
    for x, y in spots:                                              # three separate erases
        touchup.apply_strokes(src, cache, [_paint((400, 300), (x - 5, y - 5, x + 5, y + 5))])
    assert [_alpha(cache, s) for s in spots] == [0, 0, 0]
    assert touchup.undo_steps(cache, "p") == 3
    assert touchup.undo(src, cache) and touchup.undo(src, cache)
    assert [_alpha(cache, s) for s in spots] == [0, 255, 255]       # two steps back
    assert touchup.redo_steps(cache, "p") == 2
    assert touchup.redo(src, cache)
    assert [_alpha(cache, s) for s in spots] == [0, 0, 255]
    touchup.apply_strokes(src, cache, [_paint((400, 300), (215, 145, 225, 155))])
    assert touchup.redo_steps(cache, "p") == 0, "a new apply ends the redo chain"


def test_undo_keeps_at_most_max_steps(tmp_path):
    cache = tmp_path / "cache"
    src = photo_with_cutout(tmp_path / "src", cache, "p")
    for i in range(touchup.MAX_STEPS + 3):
        touchup.apply_strokes(src, cache, [_paint((400, 300), (140 + i * 5, 80, 143 + i * 5, 83))])
    assert touchup.undo_steps(cache, "p") == touchup.MAX_STEPS


def test_history_from_the_old_single_undo_still_works(tmp_path):
    cache = tmp_path / "cache"
    src = photo_with_cutout(tmp_path / "src", cache, "p")
    hist = touchup.history_dir(cache, "p")
    hist.mkdir(parents=True)
    shutil.copy2(cache / "p.png", hist / "last.png")               # how v1.0 kept its one undo step
    arr = np.asarray(Image.open(cache / "p.png")).copy()
    arr[100, 150, 3] = 0
    Image.fromarray(arr, "RGBA").save(cache / "p.png")
    assert touchup.undo_steps(cache, "p") == 1
    assert touchup.undo(src, cache)
    assert _alpha(cache, (150, 100)) == 255


# ---------------------------------------------------------------- review counts, ZIP
@pytest.fixture
def done_project(tmp_path):
    src = tmp_path / "photos"
    for i in range(3):
        product_photo(src / f"img{i}.jpg")
    p = create_project("Zip", str(src), preset="Just compress")
    p.record(pipeline.run_batch(p.images(), p.get_settings(), p.cache_dir, p.out_dir), p.get_settings())
    return p


def test_counts_treat_a_missing_result_as_failed(done_project):
    p = done_project
    p.set_review(["img0"], "approved")
    out = p.load_status()["img0"]["out"]
    from pathlib import Path
    Path(out).unlink()
    assert review_state(p.load_status()["img0"]) == "failed"
    assert p.review_counts()["failed"] == 1 and p.review_counts()["approved"] == 0


def test_zip_download_all_or_only_approved(done_project):
    gr = pytest.importorskip("gradio")
    from screens import common, export
    common.APP.project = done_project
    try:
        names = zipfile.ZipFile(export.export_zip(False)).namelist()
        assert sorted(names) == ["img0.webp", "img1.webp", "img2.webp"]
        with pytest.raises(gr.Error, match="No approved images"):
            export.export_zip(True)
        done_project.set_review(["img1"], "approved")
        path = export.export_zip(True)
        assert zipfile.ZipFile(path).namelist() == ["img1.webp"]
        assert len(list((done_project.dir / "exports").glob("*.zip"))) == 1, "older ZIPs are replaced"
    finally:
        common.APP.project = None


# ---------------------------------------------------------------- presets
def test_preset_names_that_share_a_file_are_refused(isolated_data):
    save_preset("My Test", Settings(size=1024))
    with pytest.raises(ValueError, match="already exists"):
        save_preset("my-test", Settings(size=3000))
    assert load_preset("My Test").size == 1024
    save_preset("My Test", Settings(size=1600))                    # the same name updates it
    assert load_preset("My Test").size == 1600
    with pytest.raises(ValueError, match="built-in"):
        save_preset("shopify-product", Settings())


def test_delete_a_saved_preset_but_not_a_built_in(isolated_data):
    save_preset("Mine", Settings())
    delete_preset("Mine")
    assert "Mine" not in list_presets()
    with pytest.raises(ValueError):
        delete_preset("Shopify product")
    with pytest.raises(KeyError):
        delete_preset("Never existed")


def test_transparent_webp_encodes_quickly(tmp_path):
    import time
    src = photo_with_cutout(tmp_path / "src", tmp_path / "cache", "p", 1200, 900)
    s = Settings.from_dict({**load_preset("Re-background").to_dict(), "background": "transparent",
                            "shadow": True, "size": 2048})
    t0 = time.time()
    r = pipeline.process_image(src, s, tmp_path / "cache", tmp_path / "out")
    assert r.ok and time.time() - t0 < 6, "was ~12 s with WebP method 6"
