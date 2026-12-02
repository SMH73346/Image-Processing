"""Shared test setup. Every test runs with projects and presets redirected to a temporary folder,
so the real projects/ and presets/ folders are never touched. No test needs the AI model."""
import pytest

import core.presets
import core.projects


def pytest_addoption(parser):
    parser.addoption("--update-golden", action="store_true",
                     help="rewrite tests/golden/*.png from the current output instead of comparing")


@pytest.fixture(autouse=True)
def isolated_data(tmp_path, monkeypatch):
    monkeypatch.setattr(core.projects, "PROJECTS_DIR", tmp_path / "projects")
    monkeypatch.setattr(core.presets, "PRESET_DIR", tmp_path / "presets")
    return tmp_path


@pytest.fixture
def update_golden(request) -> bool:
    return request.config.getoption("--update-golden")
