"""The GUI's handlers, called directly (no browser): opening a project with a bad file, the Review
before/after, settings typed in by hand, and the run job that outlives the page (P0-6, phase 1)."""
import pytest

gr = pytest.importorskip("gradio")

import app  # noqa: E402
from core.pipeline import run_batch  # noqa: E402
from core.projects import create_project  # noqa: E402
from helpers import corrupt, product_photo, solid  # noqa: E402
from screens import common, project as project_screen, review, run  # noqa: E402
from services import jobs  # noqa: E402


@pytest.fixture
def project(tmp_path):
    src = tmp_path / "photos"
    for i in range(3):
        product_photo(src / f"img{i}.jpg")
    p = create_project("Demo", str(src), preset="Just compress")
    common.APP.project = p
    yield p
    jobs.wait(30)  # never leave a worker running into the next test
    common.APP.project = None


def test_the_whole_app_builds():
    demo = app.build()
    assert {"project_outputs", "run_outputs", "settings_widgets"} <= set(vars(demo.ui))


def test_project_with_an_unreadable_photo_still_opens(project):
    corrupt(project.src_dir / "broken.jpg")
    outputs = project_screen.load_into_ui(project)  # used to raise: every panel showed "Error"
    gallery = outputs[2]
    assert len(gallery) == 4
    assert any(path.endswith("_unreadable.jpg") for path, _ in gallery)


def test_project_summary_warns_about_duplicate_names(project):
    product_photo(project.src_dir / "img0.png")
    html = project_screen.project_summary(project)
    assert "share a name" in html and "img0.jpg + img0.png" in html


def test_review_before_and_after_are_different_files(tmp_path):
    src = tmp_path / "photos"
    solid(src / "item.jpg", (255, 0, 0))
    p = create_project("Same names", str(src), preset="Just compress")
    s = p.get_settings()
    s.format = "jpg"  # item.jpg -> item.jpg: the case that showed the result on both sides
    p.set_settings(s)
    p.save()
    common.APP.project = p
    p.record(run_batch(p.images(), s, p.cache_dir, p.out_dir), s)
    (before, after), *_ = review.review_detail("item")
    assert before != after
    common.APP.project = None


@pytest.mark.parametrize("size", ["abc", "20.5", ""])
def test_typed_output_size_that_is_not_a_number_is_refused(project, size):
    values = common.settings_to_values(project.get_settings())
    values[6] = size
    with pytest.raises(gr.Error, match="Output size must be a whole number"):
        common.values_to_settings(project.get_settings(), *values)


def test_out_of_range_size_shows_an_error_note(project):
    from screens import settings
    values = common.settings_to_values(project.get_settings())
    values[6] = "0"
    assert "Output size must be between" in settings.on_settings_input(*values)


# ---------------------------------------------------------------- the run job
def test_run_keeps_recording_after_the_page_stops_listening(project):
    gen = run.start_run("All images", [], False)
    next(gen)          # the page shows the first update…
    gen.close()        # …then the tab is closed or reloaded
    assert jobs.wait(60)
    status = project.load_status()
    assert sorted(status) == ["img0", "img1", "img2"]
    assert all(st["ok"] for st in status.values())


def test_a_reloaded_page_sees_the_run_and_how_it_ended(project):
    list(run.start_run("All images", [], False))
    frames = list(run.reattach())             # what the Run tab shows when opened again
    progress_html = frames[-1][0]
    assert "3 of 3" in progress_html and "Finished: 3 done, 0 failed" in progress_html


def test_a_second_run_is_refused_while_one_is_going(project, monkeypatch):
    monkeypatch.setattr(jobs, "is_running", lambda: True)
    with pytest.raises(gr.Error, match="already in progress"):
        next(run.start_run("All images", [], False))


def test_cancel_stops_after_the_current_image(project):
    for i in range(3, 12):
        product_photo(project.src_dir / f"img{i}.jpg")
    job = jobs.start(project, project.images(), project.get_settings())
    jobs.cancel()
    assert jobs.wait(60)
    snap = job.snapshot()
    assert snap.cancelled and snap.done < 12 and "Cancelled" in snap.label


def test_unsafe_name_pattern_blocks_the_run(project):
    s = project.get_settings()
    s.name_pattern = "product"
    project.set_settings(s)
    project.save()
    with pytest.raises(gr.Error, match="must contain"):
        next(run.start_run("All images", [], False))
