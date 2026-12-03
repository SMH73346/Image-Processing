"""P0-1 unreadable files, P0-2 thumbnail collisions, P0-3 duplicate names, P0-4 name patterns."""
import pytest

from core import export, pipeline
from core.presets import load_preset
from core.sheets import thumbnail
from helpers import corrupt, photo_with_cutout, pixel, product_photo, solid


# ---------------------------------------------------------------- P0-1 unreadable files
def test_unreadable_file_gets_a_placeholder_thumbnail(tmp_path):
    bad = corrupt(tmp_path / "src" / "broken.jpg")
    t = thumbnail(bad, tmp_path / "thumbs")          # used to raise UnidentifiedImageError
    assert t.exists() and t.name == "_unreadable.jpg"


def test_unreadable_file_fails_alone_in_a_batch(tmp_path):
    src = tmp_path / "src"
    product_photo(src / "good.jpg")
    corrupt(src / "broken.jpg")
    res = pipeline.run_batch(pipeline.find_images(src), load_preset("Just compress"), tmp_path / "c", tmp_path / "o")
    by = {r.src.name: r for r in res}
    assert by["good.jpg"].ok and not by["broken.jpg"].ok


# ---------------------------------------------------------------- P0-2 thumbnail cache collision
def test_source_and_result_with_the_same_file_name_get_different_thumbnails(tmp_path):
    original = solid(tmp_path / "photos" / "item.jpg", (255, 0, 0))
    result = solid(tmp_path / "output" / "item.jpg", (0, 0, 255))
    thumbs = tmp_path / "thumbs"
    t_after = thumbnail(result, thumbs, 64)
    t_before = thumbnail(original, thumbs, 64)
    assert t_before != t_after
    assert pixel(t_before)[0] > 200, "the 'before' thumbnail shows the original (red)"
    assert pixel(t_after)[2] > 200, "the 'after' thumbnail shows the result (blue)"


# ---------------------------------------------------------------- P0-3 duplicate base names
def test_photos_sharing_a_name_are_refused_not_overwritten(tmp_path):
    src = tmp_path / "src"
    product_photo(src / "dup.jpg", color=(200, 0, 0))
    product_photo(src / "dup.png", color=(0, 200, 0))
    product_photo(src / "solo.jpg")
    assert pipeline.duplicate_names(pipeline.find_images(src)) == {"dup": ["dup.jpg", "dup.png"]}
    res = pipeline.run_batch(pipeline.find_images(src), load_preset("Just compress"), tmp_path / "c", tmp_path / "o")
    by = {r.src.name: r for r in res}
    assert not by["dup.jpg"].ok and not by["dup.png"].ok
    assert "same name" in by["dup.jpg"].message and "dup.png" in by["dup.jpg"].message
    assert by["solo.jpg"].ok
    assert not list((tmp_path / "o").glob("dup.*")), "nothing was written for either duplicate"


def test_same_file_with_upper_case_extension_is_not_a_duplicate(tmp_path):
    f = product_photo(tmp_path / "src" / "UPPER.JPG")
    assert pipeline.same_name_files(f) == []


# ---------------------------------------------------------------- P0-4 file name pattern
@pytest.mark.parametrize("pattern", ["{name}", "{name}-web", "shop_{name}_2048", "{name} v2"])
def test_good_name_patterns(pattern):
    assert pipeline.check_name_pattern(pattern) is None


@pytest.mark.parametrize("pattern, why", [
    ("product", "must contain {name}"),
    ("", "empty"),
    ("../escaped_{name}", "can't contain"),
    ("sub/{name}", "can't contain"),
    ("sub\\{name}", "can't contain"),
    ("{name}..x", "'..'"),
    ("{}", "must contain {name}"),
    ("{name}_{size}", "only use {name}"),
    ("{name.upper}", "must contain {name}"),
    ("{name!r}", "only use {name}"),
    ("{name:>20}", "only use {name}"),
    ("{name", "unmatched brace"),
    ("{name}?", "can't contain"),
])
def test_bad_name_patterns_are_blocked_before_a_run(pattern, why):
    s = load_preset("Just compress")
    s.name_pattern = pattern
    errors, _ = pipeline.validate(s)
    assert any(why in e for e in errors), errors


def test_output_path_never_leaves_the_output_folder(tmp_path):
    with pytest.raises(ValueError):
        export.output_path(tmp_path / "out", tmp_path / "a.jpg", "webp", "../{name}")
    assert export.output_path(tmp_path / "out", tmp_path / "a.jpg", "webp", "{name}-x").name == "a-x.webp"


def test_bad_pattern_stops_run_batch(tmp_path):
    src = photo_with_cutout(tmp_path / "src", tmp_path / "cache", "p")
    s = load_preset("Re-background")
    s.name_pattern = "product"
    with pytest.raises(ValueError):
        pipeline.run_batch([src], s, tmp_path / "cache", tmp_path / "out")
