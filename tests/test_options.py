"""v2.1 output options: new generated scenes, gradients, the user's own background picture, shadow
styles, marketplace presets and the Settings screen controls for them."""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageDraw

from core import background, housekeeping, pipeline
from core.presets import builtin_presets, load_preset, save_preset
from core.projects import create_project, settings_hash
from core.settings import BACKGROUNDS, Settings
from helpers import photo_with_cutout, product_photo

ROOT = Path(__file__).resolve().parent.parent


def arr(im: Image.Image) -> np.ndarray:
    return np.asarray(im.convert("RGB"), np.float32)


def two_tone(path: Path, size=(400, 200), left=(220, 30, 30), right=(30, 30, 220), mode="RGB") -> Path:
    """Left half one colour, right half another: shows which part of a picture was kept."""
    w, h = size
    im = Image.new(mode, size, left + ((255,) if mode == "RGBA" else ()))
    ImageDraw.Draw(im).rectangle((w // 2, 0, w, h), fill=right + ((255,) if mode == "RGBA" else ()))
    path.parent.mkdir(parents=True, exist_ok=True)
    im.save(path)
    return path


def product_layer(w=256, h=256, box=(96, 70, 160, 170), colour=(40, 60, 200)) -> Image.Image:
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(layer).rectangle(box, fill=colour + (255,))
    return layer


# ---------------------------------------------------------------- generated scenes
NEW_SCENES = ["beige", "pastel_pink", "pastel_blue", "pastel_mint", "colour_sweep", "dark", "marble", "linen"]


@pytest.mark.parametrize("style", NEW_SCENES)
def test_new_scenes_are_full_size_and_repeatable(style):
    a = background.make_background(style, 300, 200, "#3a6ea5")
    background._generated.cache_clear()
    b = background.make_background(style, 300, 200, "#3a6ea5")
    assert a.size == (300, 200) and a.mode == "RGB"
    assert np.array_equal(arr(a), arr(b)), "the same settings always give the same backdrop"


@pytest.mark.parametrize("style, check", [
    ("beige", lambda m: m[0] > m[2] + 15 and m.mean() > 200),        # warm and light
    ("pastel_pink", lambda m: m[0] > m[1] + 10 and m.min() > 190),
    ("pastel_blue", lambda m: m[2] > m[0] + 10 and m.min() > 190),
    ("pastel_mint", lambda m: m[1] > m[0] + 10 and m.min() > 190),
    ("dark", lambda m: m.max() < 50),
    ("marble", lambda m: m.min() > 200),                              # light stone
    ("linen", lambda m: m[0] > m[2] + 10),                            # warm oatmeal
])
def test_scenes_have_their_colour(style, check):
    mean = arr(background.make_background(style, 200, 200)).reshape(-1, 3).mean(axis=0)
    assert check(mean), mean


def test_sweeps_are_lit_like_a_studio():
    """Brightest behind the product, darker at the top and towards the sides."""
    a = arr(background.make_background("beige", 300, 300)).mean(axis=2)
    assert a[186, 150] > a[5, 150] + 10 and a[186, 150] > a[5, 2] + 15


def test_colour_sweep_follows_the_custom_colour():
    red = arr(background.make_background("colour_sweep", 100, 100, "#c04030")).reshape(-1, 3).mean(axis=0)
    blue = arr(background.make_background("colour_sweep", 100, 100, "#3040c0")).reshape(-1, 3).mean(axis=0)
    assert red[0] > red[2] + 80 and blue[2] > blue[0] + 80


@pytest.mark.parametrize("style", ["marble", "linen"])
def test_textures_have_texture(style):
    a = arr(background.make_background(style, 400, 400)).mean(axis=2)
    assert a.std() > 2.0, "veins / threads are visible"
    assert a.std() < 25.0, "but quiet enough to sit behind a product"


# ---------------------------------------------------------------- gradient
def test_vertical_gradient_runs_top_to_bottom():
    a = arr(background.gradient_background(100, 200, "#ff0000", "#0000ff", "vertical"))
    assert a[0, 50, 0] > 250 and a[0, 50, 2] < 5
    assert a[-1, 50, 2] > 250 and a[-1, 50, 0] < 5
    assert abs(a[100, 10, 0] - a[100, 90, 0]) < 3, "the same across a row"


def test_horizontal_gradient_runs_left_to_right():
    a = arr(background.gradient_background(200, 100, "#000000", "#ffffff", "horizontal"))
    assert a[50, 0].mean() < 5 and a[50, -1].mean() > 250
    assert abs(a[0, 100].mean() - a[99, 100].mean()) < 3, "the same down a column"


def test_radial_gradient_runs_from_the_centre_out():
    a = arr(background.gradient_background(200, 200, "#ffffff", "#000000", "radial"))
    assert a[100, 100].mean() > 245 and a[0, 0].mean() < 10
    assert abs(a[100, 10].mean() - a[10, 100].mean()) < 3, "round, not lopsided"


def test_gradient_settings_are_checked():
    errors, _ = pipeline.validate(Settings(background="gradient", gradient_dir="diagonal"))
    assert any("Gradient direction 'diagonal'" in e for e in errors)
    errors, _ = pipeline.validate(Settings(background="gradient", gradient_from="nope"))
    assert any("Gradient colour 1 'nope' is not a colour" in e for e in errors)


# ---------------------------------------------------------------- your own picture
def test_background_picture_is_cover_fitted(tmp_path):
    """A wide picture on a square canvas: scaled to fill the height, the sides cropped evenly."""
    pic = two_tone(tmp_path / "wide.png", (400, 200))
    a = arr(background.make_background("image", 256, 256, image=str(pic)))
    assert a.shape == (256, 256, 3)
    assert a[128, 10, 0] > 200 and a[128, 245, 2] > 200, "both halves still there, centred"
    assert a[0, 128].mean() > 0 and a[-1, 128].mean() > 0, "no bars top or bottom"


def test_background_picture_is_stored_cleaned_and_once(tmp_path):
    pic = two_tone(tmp_path / "upload.png", (300, 200), mode="RGBA")
    first = background.store_background_image(pic, tmp_path / "proj" / "backgrounds")
    again = background.store_background_image(pic, tmp_path / "proj" / "backgrounds")
    assert first == again and first.suffix == ".jpg" and first.parent.name == "backgrounds"
    assert len(list(first.parent.iterdir())) == 1
    with Image.open(first) as im:
        assert im.mode == "RGB" and im.size == (300, 200)


def test_a_file_that_is_not_a_picture_is_refused(tmp_path):
    bad = tmp_path / "notes.png"
    bad.write_bytes(b"not an image")
    with pytest.raises(ValueError, match="can't be used as a background picture"):
        background.store_background_image(bad, tmp_path / "bgs")


def test_a_huge_picture_is_stored_smaller(tmp_path, monkeypatch):
    monkeypatch.setattr(background, "BG_IMAGE_MAX", 100)
    stored = background.store_background_image(two_tone(tmp_path / "big.png", (400, 200)), tmp_path / "bgs")
    with Image.open(stored) as im:
        assert im.size == (100, 50)


def test_image_background_needs_its_picture(tmp_path):
    errors, _ = pipeline.validate(Settings(background="image"))
    assert any("Choose a background image" in e for e in errors)
    errors, _ = pipeline.validate(Settings(background="image", bg_image=str(tmp_path / "gone.jpg")))
    assert any("background image isn't there" in e for e in errors)


def test_image_background_runs_in_the_pipeline(tmp_path):
    src = photo_with_cutout(tmp_path / "src", tmp_path / "cache", "p")
    pic = two_tone(tmp_path / "bg.png", (400, 200), left=(30, 200, 30), right=(30, 200, 30))
    s = Settings.from_dict({**load_preset("Re-background").to_dict(), "background": "image",
                            "bg_image": str(pic), "size": 256, "format": "png", "shadow": False})
    r = pipeline.process_image(src, s, tmp_path / "cache", tmp_path / "out")
    assert r.ok, r.message
    assert Image.open(r.out).convert("RGB").getpixel((5, 5))[1] > 180, "the corner shows the picture"


def test_command_line_background_picture(tmp_path):
    src = photo_with_cutout(tmp_path / "src", tmp_path / "cache", "p")
    pic = two_tone(tmp_path / "bg.png", (400, 200), left=(30, 200, 30), right=(30, 200, 30))
    out = subprocess.run([sys.executable, str(ROOT / "process.py"), "--preset", "Re-background",
                          "--src", str(src.parent), "--out", str(tmp_path / "out"), "--cache", str(tmp_path / "cache"),
                          "--bg-image", str(pic), "--size", "256", "--format", "png", "--workers", "1"],
                         capture_output=True, text=True, cwd=ROOT, timeout=120)
    assert out.returncode == 0, out.stderr + out.stdout
    assert Image.open(tmp_path / "out" / "p.png").convert("RGB").getpixel((5, 5))[1] > 180


def test_command_line_gradient_and_shadow_style(tmp_path):
    src = photo_with_cutout(tmp_path / "src", tmp_path / "cache", "p")
    out = subprocess.run([sys.executable, str(ROOT / "process.py"), "--preset", "Re-background",
                          "--src", str(src.parent), "--out", str(tmp_path / "out"), "--cache", str(tmp_path / "cache"),
                          "--bg", "gradient", "--gradient", "#ff0000", "#0000ff", "--gradient-dir", "horizontal",
                          "--shadow-style", "floating", "--size", "256", "--format", "png", "--workers", "1"],
                         capture_output=True, text=True, cwd=ROOT, timeout=120)
    assert out.returncode == 0, out.stderr + out.stdout
    im = Image.open(tmp_path / "out" / "p.png").convert("RGB")
    assert im.getpixel((2, 5))[0] > 200 and im.getpixel((253, 5))[2] > 200


# ---------------------------------------------------------------- shadow styles
def test_soft_shadow_is_still_the_default():
    layer = product_layer()
    assert Settings().shadow_style == "soft"
    assert np.array_equal(arr(background.compose(layer, "white")),
                          arr(background.compose(layer, "white", shadow_style="soft")))


def test_floating_shadow_sits_below_the_product_with_a_gap():
    a = arr(background.compose(product_layer(), "white", shadow_style="floating")).mean(axis=2)
    assert a[173, 128] > 250, "backdrop just under the product: it floats"
    assert a[183, 128] < 235, "the shadow is further down"
    assert a[183, 100] < a[183, 70], "an oval: darkest under the middle, fading out to the sides"
    assert a[100, 60] > 254, "nothing beside the product"


def test_reflection_mirrors_the_product_and_fades():
    layer = product_layer(colour=(200, 30, 30))
    a = arr(background.compose(layer, "white", shadow_style="reflection"))
    near, far = a[176, 128], a[200, 128]
    assert near[0] - near[2] > 20, "a red tint right under a red product"
    assert (near[0] - near[2]) > (far[0] - far[2]) + 10, "fading with distance"
    assert a[236, 128].mean() > 250, "gone well before the bottom"


def test_reflection_of_a_product_at_the_bottom_edge_is_skipped():
    layer = product_layer(box=(96, 70, 160, 255))
    assert background.reflection_layer(layer) is None
    background.compose(layer, "white", shadow_style="reflection")   # and nothing breaks


def test_reflection_on_transparent_is_semi_transparent():
    out = background.compose(product_layer(), "transparent", shadow_style="reflection")
    alpha = np.asarray(out.getchannel("A"))
    assert out.mode == "RGBA" and 10 < alpha[176, 128] < 128 and alpha[5, 5] == 0


@pytest.mark.parametrize("style", ["soft", "floating", "reflection"])
def test_strength_scales_every_shadow_style(style):
    layer = product_layer()
    weak = arr(background.compose(layer, "white", shadow_strength=0.3, shadow_style=style)).sum()
    strong = arr(background.compose(layer, "white", shadow_strength=1.5, shadow_style=style)).sum()
    off = arr(background.compose(layer, "white", shadow=False, shadow_style=style)).sum()
    assert strong < weak < off


def test_shadow_style_is_checked():
    errors, _ = pipeline.validate(Settings(shadow_style="dramatic"))
    assert any("Shadow style 'dramatic'" in e for e in errors)


# ---------------------------------------------------------------- golden images (256 px, cheap)
GOLDEN = Path(__file__).parent / "golden"
GOLDEN_CASES = {
    "beige-floating": dict(background="beige", shadow_style="floating"),
    "marble-reflection": dict(background="marble", shadow_style="reflection"),
    "linen-soft": dict(background="linen"),
    "gradient-radial": dict(background="gradient", gradient_from="#fde2e4", gradient_to="#9aa6c9",
                            gradient_dir="radial"),
}


@pytest.mark.parametrize("case", GOLDEN_CASES)
def test_golden_output(tmp_path, case, update_golden):
    src = photo_with_cutout(tmp_path / "src", tmp_path / "cache", "golden", detached=True)
    s = Settings.from_dict({**load_preset("Re-background").to_dict(), "size": 256, "format": "png",
                            **GOLDEN_CASES[case]})
    r = pipeline.process_image(src, s, tmp_path / "cache", tmp_path / "out")
    assert r.ok, r.message
    out = Image.open(r.out)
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


# ---------------------------------------------------------------- upgrade safety
def test_old_settings_files_still_load():
    old = {k: v for k, v in Settings().to_dict().items()
           if k not in ("shadow_style", "gradient_from", "gradient_to", "gradient_dir", "bg_image")}
    s = Settings.from_dict(old)
    assert (s.shadow_style, s.bg_image, s.gradient_dir) == ("soft", "", "vertical")
    assert pipeline.validate(s)[0] == []


def test_new_fields_change_the_hash_only_when_they_matter(tmp_path):
    base = settings_hash(Settings())
    assert settings_hash(Settings(gradient_from="#000000", gradient_dir="radial")) == base, "not a gradient"
    assert settings_hash(Settings(bg_image=str(tmp_path / "x.jpg"))) == base, "not a picture background"
    assert settings_hash(Settings(shadow=False, shadow_style="floating")) == settings_hash(Settings(shadow=False))
    assert settings_hash(Settings(shadow_style="floating")) != base
    g = Settings(background="gradient")
    assert settings_hash(g) != settings_hash(Settings(background="gradient", gradient_to="#000000"))


# ---------------------------------------------------------------- marketplace presets
MARKETPLACES = {
    "Etsy listing": (3000, 2250),
    "eBay": (1600, 1600),
    "Instagram 4:5": (1080, 1350),
    "Pinterest 2:3": (1000, 1500),
    "Google Shopping": (1500, 1500),
    "WooCommerce": (1200, 1200),
}


@pytest.mark.parametrize("name, size", MARKETPLACES.items())
def test_marketplace_presets_make_the_platforms_size(tmp_path, name, size):
    s = load_preset(name)
    assert pipeline.validate(s)[0] == [], name
    src = photo_with_cutout(tmp_path / "src", tmp_path / "cache", "p")
    s.steps = [st for st in s.steps if st != "remove_bg"]     # the cut-out is ready-made: no AI in tests
    r = pipeline.process_image(src, s, tmp_path / "cache", tmp_path / "out")
    assert r.ok, r.message
    with Image.open(r.out) as im:
        assert im.size == size and im.mode == "RGB"


@pytest.mark.parametrize("name", ["eBay", "Google Shopping"])
def test_white_background_marketplaces_keep_a_pure_white_border(tmp_path, name):
    s = load_preset(name)
    s.steps, s.size = [st for st in s.steps if st != "remove_bg"], 400
    src = photo_with_cutout(tmp_path / "src", tmp_path / "cache", "p")
    a = arr(Image.open(pipeline.process_image(src, s, tmp_path / "cache", tmp_path / "out").out))
    border = np.concatenate([a[0], a[-1], a[:, 0], a[:, -1]])
    assert border.min() >= 250


def test_every_built_in_preset_uses_known_options():
    for name, s in builtin_presets().items():
        assert s.background in BACKGROUNDS and pipeline.validate(s)[0] == [], name


def test_saved_preset_leaves_out_the_projects_picture(tmp_path):
    pic = two_tone(tmp_path / "bg.png")
    path = save_preset("My scene", Settings(background="image", bg_image=str(pic)))
    assert "bg_image" not in json.loads(path.read_text("utf-8"))["settings"]


# ---------------------------------------------------------------- projects keep their picture
@pytest.fixture
def pic_project(tmp_path):
    (tmp_path / "photos").mkdir()
    p = create_project("Scenes", str(tmp_path / "photos"), preset="Re-background")
    stored = background.store_background_image(two_tone(tmp_path / "up.png"), p.dir / housekeeping.BACKGROUNDS_DIR)
    p.set_settings(Settings.from_dict({**p.settings, "background": "image", "bg_image": str(stored)}))
    p.save()
    return p


def test_rename_moves_the_background_picture_path(pic_project):
    p = housekeeping.rename_project(pic_project, "Scenes renamed")
    s = p.get_settings()
    assert Path(s.bg_image).is_file() and Path(s.bg_image).parent.parent == p.dir
    assert pipeline.validate(s)[0] == []


def test_duplicate_gets_its_own_copy_of_the_picture(pic_project):
    q = housekeeping.duplicate_project(pic_project, "Scenes copy")
    housekeeping.delete_project(pic_project)
    s = q.get_settings()
    assert Path(s.bg_image).is_file() and Path(s.bg_image).parent.parent == q.dir


# ---------------------------------------------------------------- Settings screen
gr = pytest.importorskip("gradio")
from screens import common, settings as settings_screen  # noqa: E402


@pytest.fixture
def open_project(tmp_path):
    (tmp_path / "photos").mkdir()
    p = create_project("Screen", str(tmp_path / "photos"), preset="Re-background")
    photo_with_cutout(p.src_dir, p.cache_dir, "item")
    common.APP.project = p
    yield p
    common.APP.project = None


def test_every_background_has_a_label_and_a_swatch():
    assert set(common.BG_LABELS.values()) == set(BACKGROUNDS)
    css = settings_screen.swatch_css(Settings())
    for label in common.BG_LABELS:
        assert f'data-testid="{label}-radio-label"' in css, label
    assert css.startswith("<style>") and "#bg-style .wrap" in css and "data:image/jpeg;base64," in css


def test_swatches_follow_the_custom_colour_and_gradient():
    a = settings_screen.swatch_css(Settings())
    b = settings_screen.swatch_css(Settings(custom_color="#123456", gradient_from="#000000"))
    assert a != b


def test_uploading_a_background_stores_it_with_the_project(open_project, tmp_path):
    upload = two_tone(tmp_path / "gradio-temp" / "kitchen.png")
    out = settings_screen.on_bg_upload(str(upload))
    s = open_project.get_settings()
    assert out[0] == "Your image" and s.background == "image"
    assert Path(s.bg_image).parent == open_project.dir / "backgrounds" and Path(s.bg_image).is_file()
    assert out[4] == s.bg_image and "gmsg err" not in out[5]
    image, note = settings_screen.render_preview("item")
    assert image is not None, note


def test_uploading_something_else_is_refused(open_project, tmp_path):
    bad = tmp_path / "x.png"
    bad.write_bytes(b"nope")
    with pytest.raises(gr.Error):
        settings_screen.on_bg_upload(str(bad))
    assert open_project.get_settings().background == "grey"


def test_gradient_and_shadow_style_controls_save(open_project):
    md, css = settings_screen.on_options_input("#ff0000", "#0000ff", "From the centre", "Reflection")
    s = open_project.get_settings()
    assert (s.gradient_from, s.gradient_to, s.gradient_dir, s.shadow_style) == \
           ("#ff0000", "#0000ff", "radial", "reflection")
    assert "gmsg err" not in md


def test_opening_a_project_fills_the_screens_own_controls(open_project):
    open_project.set_settings(Settings.from_dict({**open_project.settings, "background": "gradient",
                                                  "shadow_style": "floating"}))
    values = settings_screen.render_preview_and_options("item")
    assert values[2:6] == ("#f4efe8", "#cdd6dd", "Top to bottom", "Floating")
    rows = values[7:10]
    assert [r["visible"] for r in rows] == [False, True, False], "only the gradient controls show"


def test_applying_a_preset_keeps_the_projects_picture(open_project, tmp_path):
    settings_screen.on_bg_upload(str(two_tone(tmp_path / "up.png")))
    picture = open_project.get_settings().bg_image
    settings_screen.apply_preset("Pinterest 2:3")
    s = open_project.get_settings()
    assert s.background == "marble" and s.bg_image == picture
