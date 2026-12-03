"""The hosted demo: every visitor has their own workspace, uploads are limited, old workspaces go,
and visitors' runs don't block each other."""
import os
import time
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

import pytest

pytest.importorskip("gradio")

from gradio.context import LocalContext  # noqa: E402

import core.projects  # noqa: E402
from core.projects import create_project, list_projects  # noqa: E402
from helpers import product_photo  # noqa: E402
from screens import common  # noqa: E402
from services import hosting, jobs  # noqa: E402


@pytest.fixture
def hosted(tmp_path, monkeypatch):
    monkeypatch.setattr(hosting, "HOSTED", True)
    monkeypatch.setattr(hosting, "DATA_DIR", tmp_path / "workspaces")
    monkeypatch.setattr(hosting, "_by_session", {})
    monkeypatch.setattr(hosting, "_open", {})
    monkeypatch.setattr(core.projects, "workspace_resolver", hosting.projects_dir)
    yield tmp_path
    jobs.wait(30)
    jobs._jobs.clear()


@contextmanager
def visitor(session: str):
    token = LocalContext.request.set(SimpleNamespace(session_hash=session))
    try:
        yield
    finally:
        LocalContext.request.reset(token)


def uploads(tmp_path: Path, n: int, prefix: str = "p") -> list[str]:
    return [str(product_photo(tmp_path / "upload" / f"{prefix}{i}.jpg")) for i in range(n)]


def test_visitors_have_their_own_projects_and_open_project(hosted):
    with visitor("a"):
        folder = hosting.uploads_dir()
        hosting.save_uploads(uploads(hosted, 2), folder)
        pa = create_project("Shoes", str(folder))
        common.APP.project = pa
    with visitor("b"):
        assert list_projects() == [] and common.APP.project is None
        folder = hosting.uploads_dir()
        hosting.save_uploads(uploads(hosted, 1), folder)
        create_project("Shoes", str(folder))      # the same name is fine: another workspace
    with visitor("a"):
        assert common.APP.project is pa and [p.name for p in list_projects()] == ["Shoes"]
        assert len(pa.images()) == 2


def test_a_reloaded_page_gets_its_workspace_back(hosted):
    with visitor("first-load"):
        ws = hosting.bind("")
        create_project("Kept", str(hosting.uploads_dir()))
    with visitor("after-reload"):
        assert hosting.bind(ws) == ws
        assert [p.name for p in list_projects()] == ["Kept"]
    with visitor("someone-else"):
        assert hosting.bind("../../etc") != ws and list_projects() == []


def test_uploads_are_limited(hosted, monkeypatch):
    monkeypatch.setattr(hosting, "MAX_PHOTOS", 2)
    bad = hosted / "notes.txt"
    bad.write_text("hello")
    with visitor("a"):
        folder = hosting.uploads_dir()
        added, notes = hosting.save_uploads([*uploads(hosted, 3), str(bad)], folder)
    assert added == 2 and len(notes) == 2
    assert sorted(p.name for p in folder.iterdir()) == ["p0.jpg", "p1.jpg"]


def test_upload_names_cant_leave_the_folder(hosted):
    src = product_photo(hosted / "x.jpg")
    f = SimpleNamespace(name=str(src), orig_name="../../evil name?.JPG")
    with visitor("a"):
        folder = hosting.uploads_dir()
        hosting.save_uploads([f], folder)
    assert [p.name for p in folder.iterdir()] == ["evil name.jpg"]


def test_old_workspaces_are_deleted(hosted):
    with visitor("old"):
        old = hosting.workspace_dir()
        old.mkdir(parents=True)
    with visitor("new"):
        new = hosting.workspace_dir()
        new.mkdir(parents=True)
    past = time.time() - (hosting.KEEP_HOURS + 1) * 3600
    os.utime(old, (past, past))
    assert hosting.clean_old() == 1
    assert not old.exists() and new.exists()


def test_visitors_runs_dont_block_each_other(hosted):
    started = []
    for who in ("a", "b"):
        with visitor(who):
            folder = hosting.uploads_dir()
            hosting.save_uploads(uploads(hosted, 2, who), folder)
            p = create_project(f"Run {who}", str(folder), preset="Just compress")
            started.append(jobs.start(p, p.images(), p.get_settings()))   # no "already running"
    assert jobs.wait(60)
    for job in started:
        assert job.done == 2 and job.failed == 0
        assert len(list(job.project.out_dir.iterdir())) == 2
    with visitor("a"):
        assert jobs.current() is started[0]
    with visitor("b"):
        assert jobs.current() is started[1]


def test_hosted_pages_show_no_server_paths(hosted, monkeypatch):
    from core.pipeline import run_batch
    from screens import about, export, project as project_screen, run
    with visitor("a"):
        folder = hosting.uploads_dir()
        hosting.save_uploads(uploads(hosted, 2), folder)
        p = create_project("Paths", str(folder), preset="Just compress")
        common.APP.project = p
        s = p.get_settings()
        p.record(run_batch(p.images(), s, p.cache_dir, p.out_dir), s)
        pages = [project_screen.project_summary(p), run.run_summary(), export.export_stats(), about.model_info()]
    for html in pages:
        assert str(hosted) not in html and "workspaces" not in html


def test_the_browser_secret_survives_a_restart(hosted, monkeypatch):
    monkeypatch.delenv("PLINTH_SECRET", raising=False)
    first = hosting.browser_secret()
    assert hosting.browser_secret() == first and len(first) == 64
    assert not any(hosting.DATA_DIR.glob(".*secret*"))      # never inside the served folder
    monkeypatch.setenv("PLINTH_SECRET", "from-the-environment")
    assert hosting.browser_secret() == "from-the-environment"
