"""The next-step bar: one clear next step for every state of a project."""
import pytest

pytest.importorskip("gradio")

from core.pipeline import run_batch  # noqa: E402
from core.projects import create_project  # noqa: E402
from helpers import product_photo  # noqa: E402
from screens import common, export, guide, review  # noqa: E402
from services import jobs  # noqa: E402


@pytest.fixture
def project(tmp_path):
    src = tmp_path / "photos"
    for i in range(3):
        product_photo(src / f"img{i}.jpg")
    p = create_project("Guide demo", str(src), preset="Just compress")
    common.APP.project = p
    yield p
    jobs.wait(30)
    common.APP.project = None


def process(p):
    s = p.get_settings()
    p.record(run_batch(p.images(), s, p.cache_dir, p.out_dir), s)


def test_without_a_project_it_says_where_to_start():
    common.APP.project = None
    step = guide.next_step("project")
    assert "Start here" in step.text and step.go == ""
    assert guide.next_step("review").go == "project"


def test_a_new_project_leads_to_settings_then_process(project):
    assert guide.next_step("project").go == "settings"
    assert guide.next_step("settings").go == "process"
    step = guide.next_step("deliver")
    assert step.go == "process" and "process 3 images" in step.text
    assert step.done == ("setup",)


def test_processed_results_lead_to_review_then_touchup_then_deliver(project):
    process(project)
    step = guide.next_step("process")
    assert step.go == "review" and "3 results" in step.text
    assert set(step.done) == {"setup", "process"}

    project.set_review(["img0"], "needs_fix")
    project.set_review(["img1", "img2"], "approved")
    assert guide.next_step("review").go == "touchup"

    project.set_review(["img0"], "approved")
    step = guide.next_step("review")
    assert step.go == "deliver" and step.tone == "ok"
    assert set(step.done) == {"setup", "process", "check"}
    assert guide.next_step("deliver").go == ""


def test_changed_settings_lead_back_to_process(project):
    process(project)
    project.set_review(["img0", "img1", "img2"], "approved")
    s = project.get_settings()
    s.quality = 50
    project.set_settings(s)
    project.save()
    step = guide.next_step("settings")
    assert step.go == "process" and "out of date" in step.text


def test_the_bar_draws_the_stages_and_a_button(project):
    html = guide.bar_html("project")
    assert html.count("<span class='gstep") == 4
    assert "data-go-stage='Setup'" in html and "data-go-sub='Settings &amp; preview'" not in html
    assert "data-go-sub='Settings & preview'" in html


def test_refresh_skips_an_unchanged_bar(project):
    html, last = guide.refresh("project", "")
    again, _ = guide.refresh("project", last)
    assert html == last and again is not html


def test_empty_pages_point_to_process(project):
    assert "data-go-stage='Process'" in review.review_counts_md()
    assert "data-go-stage='Process'" in export.export_stats()
