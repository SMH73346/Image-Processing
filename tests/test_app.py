"""The GUI's handlers, called directly (no browser): opening a project with a bad file, the
Review before/after, and a run that keeps recording after the page stops listening (P0-6)."""
import time

import pytest

app = pytest.importorskip("app")  # needs gradio

from core.projects import create_project  # noqa: E402
from helpers import corrupt, product_photo, solid  # noqa: E402


@pytest.fixture
def project(tmp_path):
    src = tmp_path / "photos"
    for i in range(3):
        product_photo(src / f"img{i}.jpg")
    p = create_project("Demo", str(src), preset="Just compress")
    app.APP.project = p
    app.APP.running = False
    app.APP.cancel.clear()
    yield p
    # never leave a worker running into the next test
    deadline = time.time() + 30
    while app.APP.running and time.time() < deadline:
        time.sleep(0.05)
    app.APP.project = None


def test_project_with_an_unreadable_photo_still_opens(project):
    corrupt(project.src_dir / "broken.jpg")
    outputs = app.load_into_ui(project)  # used to raise, leaving every panel showing "Error"
    gallery = outputs[2]
    assert len(gallery) == 4
    assert any(path.endswith("_unreadable.jpg") for path, _ in gallery)


def test_project_summary_warns_about_duplicate_names(project):
    product_photo(project.src_dir / "img0.png")
    html = app.project_summary(project)
    assert "share a name" in html and "img0.jpg + img0.png" in html


def test_review_before_and_after_are_different_files(tmp_path):
    src = tmp_path / "photos"
    solid(src / "item.jpg", (255, 0, 0))
    p = create_project("Same names", str(src), preset="Just compress")
    s = p.get_settings()
    s.format = "jpg"  # item.jpg -> item.jpg: the case that showed the result on both sides
    p.set_settings(s)
    p.save()
    app.APP.project = p
    from core.pipeline import run_batch
    p.record(run_batch(p.images(), s, p.cache_dir, p.out_dir), s)
    (before, after), *_ = app.review_detail("item")
    assert before != after
    app.APP.project = None


def test_run_keeps_recording_after_the_page_stops_listening(project):
    gen = app.start_run("All images", [], False)
    next(gen)          # the page shows the first update…
    gen.close()        # …then the tab is closed or reloaded
    deadline = time.time() + 60
    while app.APP.running and time.time() < deadline:
        time.sleep(0.05)
    assert not app.APP.running, "the run flag clears when the worker ends"
    status = project.load_status()
    assert sorted(status) == ["img0", "img1", "img2"]
    assert all(st["ok"] for st in status.values())


def test_a_second_run_is_refused_while_one_is_going(project):
    app.APP.running = True
    try:
        with pytest.raises(Exception, match="already in progress"):
            next(app.start_run("All images", [], False))
    finally:
        app.APP.running = False


def test_unsafe_name_pattern_blocks_the_run(project):
    s = project.get_settings()
    s.name_pattern = "product"
    project.set_settings(s)
    project.save()
    with pytest.raises(Exception, match="must contain"):
        next(app.start_run("All images", [], False))
