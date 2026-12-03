"""Phase 2: the Plinth brand and tokens, the four-stage layout, measured speed, and busy messages."""
import json
from pathlib import Path

import pytest

gr = pytest.importorskip("gradio")

import app  # noqa: E402
from core.projects import create_project  # noqa: E402
from helpers import photo_with_cutout, product_photo  # noqa: E402
from screens import common, review, settings  # noqa: E402
from services import speed  # noqa: E402
from ui import assets, h  # noqa: E402
from ui.theme import BRAND, TOKENS  # noqa: E402

UI = Path(__file__).resolve().parent.parent / "ui"


def test_tokens_file_is_the_single_source():
    data = json.loads((UI / "tokens.json").read_text(encoding="utf-8"))
    assert BRAND["name"] == "Plinth"
    assert TOKENS["accent"] == data["color"]["accent"] == "#f0b35a"
    css = assets.vars_css()
    assert "--accent:#f0b35a" in css and "--type-body:14px" in css and "--space-3:12px" in css


def test_warnings_and_the_brand_accent_are_different_colours():
    assert TOKENS["warn"].lower() != TOKENS["accent"].lower()


def test_header_shows_the_brand_and_folding_pills():
    html = h.header("Demo", [("ok", "Offline")])
    assert "Plinth" in html and "Product photo line" in html
    assert "class='ptxt'" in html and "title='Offline'" in html


def test_favicon_exists_and_is_svg():
    assert app.FAVICON.exists() and app.FAVICON.read_text(encoding="utf-8").startswith("<svg")


def test_four_stages_in_working_order():
    demo = app.build()
    ui = demo.ui
    labels = [t.label for t in (ui.setup_tab, ui.run_tab, ui.check_tab, ui.export_tab, ui.app_tab)]
    assert labels == ["1 · Setup", "2 · Process", "3 · Check", "4 · Deliver", "⚙ App"]


def test_long_paths_keep_their_full_text_on_hover():
    html = h.code(r"C:\Photos\Catalogue\October")
    assert "title='C:\\Photos\\Catalogue\\October'" in html


# ---------------------------------------------------------------- measured speed
def test_estimates_follow_measured_speed():
    assert speed.ai_seconds() == 30.0                 # nothing measured yet: the old default
    speed.record_ai(70)
    assert speed.ai_seconds() == 70.0                 # the first measurement replaces the guess
    speed.record_ai(60)
    assert 66 < speed.ai_seconds() < 68               # then a running average
    speed.record_ai(-1)                               # nonsense is ignored
    assert 66 < speed.ai_seconds() < 68


def test_run_summary_uses_the_measured_speed(tmp_path):
    from screens import run
    src = tmp_path / "photos"
    for i in range(2):
        product_photo(src / f"a{i}.jpg")
    common.APP.project = create_project("Speed", str(src))   # Shopify preset: needs the AI
    speed.record_ai(90)
    assert "3:00" in run.run_summary("All images")             # 2 images × 90 s
    common.APP.project = None


# ---------------------------------------------------------------- busy messages
@pytest.fixture
def cutout_project(tmp_path):
    (tmp_path / "photos").mkdir()
    p = create_project("Busy", str(tmp_path / "photos"), preset="Re-background")
    photo_with_cutout(p.src_dir, p.cache_dir, "item")
    common.APP.project = p
    yield p
    common.APP.project = None


def test_redo_says_what_it_is_doing_first(cutout_project):
    steps = list(review.review_redo("item", False, "All", ""))
    assert len(steps) == 2
    assert "Re-making the image" in steps[0][4] and "spin" in steps[0][4]
    assert steps[1][3] is not None, "then the before/after of the new result"


def test_refresh_preview_without_ai_shows_the_result_straight_away(cutout_project):
    steps = list(settings.refresh_preview("item"))
    assert len(steps) == 1 and steps[0][0] is not None
