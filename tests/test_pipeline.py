"""The processing steps: formats, orientation, every background, and golden images that pin the
look of the output, so a later refactor can't change results without a test noticing.

Refresh the golden images only after a deliberate change to the look:
    .venv\\Scripts\\python.exe -m pytest tests/test_pipeline.py --update-golden"""
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from core import pipeline
from core.presets import load_preset
from core.settings import BACKGROUNDS, FORMATS, Settings
from helpers import photo_with_cutout, product_photo

GOLDEN = Path(__file__).parent / "golden"


def run_one(src, s, tmp_path, cache=None):
    r = pipeline.process_image(src, s, cache or tmp_path / "cache", tmp_path / "out")
    assert r.ok, r.message
    return r


def test_exif_orientation_is_applied(tmp_path):
    im = Image.new("RGB", (400, 300), (200, 200, 200))
    exif = im.getexif()
    exif[0x0112] = 6  # stored landscape, shown portrait
    src = tmp_path / "rotated.jpg"
    im.save(src, exif=exif)
    r = run_one(src, load_preset("Just compress"), tmp_path)
    assert Image.open(r.out).size == (300, 400)


def test_cmyk_and_palette_inputs(tmp_path):
    cmyk = product_photo(tmp_path / "cmyk.jpg")
    Image.open(cmyk).convert("CMYK").save(cmyk)
    pal = tmp_path / "pal.png"
    p = Image.new("P", (50, 50), 0)
    p.putpalette([0, 0, 0, 255, 0, 0] + [0] * 762)
    p.save(pal, transparency=0)
    s = load_preset("Just compress")
    assert Image.open(run_one(cmyk, s, tmp_path).out).mode == "RGB"
    assert Image.open(run_one(pal, s, tmp_path).out).mode == "RGBA"


@pytest.mark.parametrize("background", BACKGROUNDS)
@pytest.mark.parametrize("fmt", FORMATS)
def test_every_background_in_every_format(tmp_path, background, fmt):
    s = Settings.from_dict({**load_preset("Re-background").to_dict(), "background": background,
                            "format": fmt, "size": 256, "custom_color": "#1e2a3a",
                            "bg_image": str(product_photo(tmp_path / "backdrop.png", 300, 200))})
    errors, _ = pipeline.validate(s)
    if background == "transparent" and fmt == "jpg":
        assert errors, "JPG can't be transparent"
        return
    src = photo_with_cutout(tmp_path / "src", tmp_path / "cache", "p")
    out = Image.open(run_one(src, s, tmp_path).out)
    assert out.size == (256, 256)
    assert out.mode == ("RGBA" if background == "transparent" else "RGB")


def test_run_batch_reports_progress_and_can_cancel(tmp_path):
    files = [photo_with_cutout(tmp_path / "src", tmp_path / "cache", f"p{i}") for i in range(3)]
    s = load_preset("Re-background")
    s.size = 128
    seen = []
    res = pipeline.run_batch(files, s, tmp_path / "cache", tmp_path / "out",
                             on_progress=lambda i, n, r: seen.append((i, n)),
                             should_cancel=lambda: len(seen) >= 2, workers=1)
    assert len(res) == 2 and seen == [(1, 3), (2, 3)]


def test_parallel_batch_processes_everything_and_reports_each_image_once(tmp_path):
    files = [photo_with_cutout(tmp_path / "src", tmp_path / "cache", f"p{i}") for i in range(7)]
    s = load_preset("Re-background")
    s.size = 128
    seen = []
    res = pipeline.run_batch(files, s, tmp_path / "cache", tmp_path / "out", workers=3,
                             on_progress=lambda i, n, r: seen.append(i))
    assert seen == list(range(1, 8)) and sorted(r.src.name for r in res) == sorted(f.name for f in files)
    assert all(r.ok for r in res)


def test_parallel_batch_stops_starting_images_when_cancelled(tmp_path):
    files = [photo_with_cutout(tmp_path / "src", tmp_path / "cache", f"p{i}") for i in range(12)]
    s = load_preset("Re-background")
    s.size = 128
    seen = []
    res = pipeline.run_batch(files, s, tmp_path / "cache", tmp_path / "out", workers=2,
                             on_progress=lambda i, n, r: seen.append(i), should_cancel=lambda: len(seen) >= 3)
    assert 3 <= len(res) <= 3 + 2, "images already started finish; no new ones start"


# ---------------------------------------------------------------- golden images
GOLDEN_CASES = {
    "grey-square": dict(background="grey"),
    "light-square": dict(background="light"),
    "deep-floor-square": dict(background="floor_deep"),
    "white-no-shadow": dict(background="white", shadow=False),
    "custom-original-shape": dict(background="custom", custom_color="#1e2a3a", shape="original"),
    "transparent-with-shadow": dict(background="transparent", shadow=True),
}


@pytest.mark.parametrize("case", GOLDEN_CASES)
def test_golden_output(tmp_path, case, update_golden):
    src = photo_with_cutout(tmp_path / "src", tmp_path / "cache", "golden", detached=True)
    s = Settings.from_dict({**load_preset("Re-background").to_dict(), "size": 256, "format": "png",
                            **GOLDEN_CASES[case]})
    out = Image.open(run_one(src, s, tmp_path).out)
    ref_path = GOLDEN / f"{case}.png"
    if update_golden or not ref_path.exists():
        GOLDEN.mkdir(exist_ok=True)
        out.save(ref_path)
        if not update_golden:
            pytest.skip(f"created missing golden image {ref_path.name}; commit it")
        return
    ref = Image.open(ref_path)
    assert (out.mode, out.size) == (ref.mode, ref.size)
    diff = np.abs(np.asarray(out, np.int16) - np.asarray(ref, np.int16))
    assert diff.max() <= 2, f"{case}: output changed (max pixel difference {diff.max()})"


def test_parallel_saves_into_a_new_output_folder_never_fail(tmp_path):
    """Regression: the 'outside the output folder' check compared resolve()d paths, which on Windows
    differ before and after the folder exists; parallel saves hit that about 1 time in 40."""
    for k in range(15):
        src = tmp_path / f"src{k}"
        for i in range(3):
            product_photo(src / f"img{i}.jpg", w=80, h=60)
        res = pipeline.run_batch(pipeline.find_images(src), load_preset("Just compress"), tmp_path / "c",
                                 tmp_path / f"new{k}" / "out", workers=3)
        assert all(r.ok for r in res), [r.message for r in res if not r.ok]
