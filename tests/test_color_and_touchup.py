"""Phase 1: colour management, 16-bit input, the settings schema, and the touch-up protect mask."""
import numpy as np
import pytest
from PIL import Image

from core import cleanup, color, cutout, pipeline, touchup
from core.presets import load_preset
from core.settings import Settings
from helpers import photo_with_cutout
from icc import p3_profile


# ---------------------------------------------------------------- colour
def test_wide_gamut_photo_is_converted_to_srgb(tmp_path):
    src = tmp_path / "p3.jpg"
    Image.new("RGB", (64, 64), (200, 100, 50)).save(src, icc_profile=p3_profile(), quality=100)
    out = color.open_image(src)
    r, g, b = out.getpixel((10, 10))
    assert r > 208 and b < 40, "P3 orange is more saturated in sRGB numbers"


def test_srgb_photo_is_left_alone(tmp_path):
    src = tmp_path / "srgb.png"
    Image.new("RGB", (8, 8), (200, 100, 50)).save(src, icc_profile=color.SRGB_ICC)
    assert color.open_image(src).getpixel((1, 1)) == (200, 100, 50)


@pytest.mark.parametrize("fmt", ["webp", "jpg", "png", "avif"])
def test_outputs_are_tagged_srgb(tmp_path, fmt):
    src = tmp_path / "a.png"
    Image.new("RGB", (32, 32), (10, 20, 30)).save(src)
    s = load_preset("Just compress")
    s.format = fmt
    r = pipeline.process_image(src, s, tmp_path / "c", tmp_path / "o")
    assert r.ok, r.message
    assert Image.open(r.out).info.get("icc_profile") == color.SRGB_ICC


def test_16_bit_png_keeps_its_brightness(tmp_path):
    src = tmp_path / "grey16.png"
    Image.fromarray(np.full((40, 40), 32768, np.uint16)).save(src)
    r = pipeline.process_image(src, load_preset("Just compress"), tmp_path / "c", tmp_path / "o")
    v = Image.open(r.out).convert("L").getpixel((5, 5))
    assert 120 <= v <= 136, f"mid-grey stays mid-grey (was 255 before), got {v}"


def test_old_untagged_cutout_of_a_p3_photo_is_converted_on_load(tmp_path):
    src = tmp_path / "p3.png"
    Image.new("RGB", (32, 32), (200, 100, 50)).save(src, icc_profile=p3_profile())
    old = tmp_path / "cut.png"
    Image.new("RGBA", (32, 32), (200, 100, 50, 255)).save(old)  # made before colour management
    assert cutout.load_cutout(old, src).getpixel((3, 3))[0] > 208
    new = tmp_path / "cut_new.png"
    cutout.save_cutout(Image.new("RGBA", (32, 32), (216, 93, 24, 255)), new)
    assert cutout.load_cutout(new, src).getpixel((3, 3))[:3] == (216, 93, 24), "tagged: not converted twice"


# ---------------------------------------------------------------- settings schema
@pytest.mark.parametrize("field, value, words", [
    ("size", 0, "Output size must be between"),
    ("size", "abc", "Output size must be a whole number"),
    ("size", 2048.5, "Output size must be a whole number"),
    ("quality", 500, "Quality must be between"),
    ("fill", 0, "Product size must be between"),
    ("shadow_strength", -1, "Shadow strength must be between"),
    ("custom_color", "notacolor", "Custom colour 'notacolor' is not a colour"),
    ("background", "purple", "Background 'purple' is not one of"),
    ("format", "gif", "Format 'gif' is not one of"),
    ("shadow", "yes", "'shadow' must be on or off"),
])
def test_every_field_is_checked(field, value, words):
    s = Settings()
    setattr(s, field, value)
    errors, _ = pipeline.validate(s)
    assert any(words in e for e in errors), errors


def test_defaults_and_presets_are_valid():
    from core.presets import builtin_presets
    for name, s in builtin_presets().items():
        assert pipeline.validate(s)[0] == [], name


# ---------------------------------------------------------------- touch-up protect mask
def _green(size, box):
    w, h = size
    layer = np.zeros((h, w, 4), np.uint8)
    x0, y0, x1, y1 = box
    layer[y0:y1, x0:x1] = (52, 199, 89, 153)
    return layer


def _red(size, box):
    layer = _green(size, box)
    layer[..., 0], layer[..., 1] = np.where(layer[..., 3] > 0, 255, 0), np.where(layer[..., 3] > 0, 59, 0)
    return layer


def test_restored_detached_part_survives_clean_up(tmp_path):
    cache = tmp_path / "cache"
    src = photo_with_cutout(tmp_path / "src", cache, "p")           # 400 x 300, product in the middle
    assert touchup.apply_strokes(src, cache, [_green((400, 300), (20, 265, 30, 275))])
    s = load_preset("Re-background")
    rgba = cutout.load_cutout(cutout.cached_cutout(src, cache), src)
    cleaned = cleanup.clean_cutout(rgba, cutout.open_rgb(src), s.min_part, s.dark_bg_threshold,
                                   keep=touchup.keep_mask(cache, "p", rgba.size))
    assert np.asarray(cleaned)[270, 25, 3] == 255, "used to be 0: Clean up removed the restored piece"
    without = cleanup.clean_cutout(rgba, cutout.open_rgb(src), s.min_part, s.dark_bg_threshold)
    assert np.asarray(without)[270, 25, 3] == 0, "without the mask the piece is still treated as debris"


def test_red_over_a_restore_unprotects_it_and_undo_restores_the_mask(tmp_path):
    cache = tmp_path / "cache"
    src = photo_with_cutout(tmp_path / "src", cache, "p")
    touchup.apply_strokes(src, cache, [_green((400, 300), (20, 265, 30, 275))])
    assert touchup.keep_mask(cache, "p", (400, 300))[270, 25] > 0.9
    touchup.apply_strokes(src, cache, [_red((400, 300), (20, 265, 30, 275))])
    assert touchup.keep_mask(cache, "p", (400, 300)) is None
    assert touchup.undo(src, cache)
    assert touchup.keep_mask(cache, "p", (400, 300))[270, 25] > 0.9, "undo brings the protection back"
    assert touchup.reset(src, cache)
    assert touchup.keep_mask(cache, "p", (400, 300)) is None
