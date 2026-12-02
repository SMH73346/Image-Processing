"""Plinth - local GUI (Gradio). Start with Start.bat or: .venv\\Scripts\\python.exe app.py

This file only puts the screens together and starts the server. Each tab lives in screens/
(handlers, layout and wiring), the look in ui/, the processing in core/, and the batch run in
services/jobs.py."""
import os

os.environ.setdefault("GRADIO_ANALYTICS_ENABLED", "False")  # fully offline, no telemetry

import socket
from pathlib import Path
from types import SimpleNamespace

import gradio as gr

from screens import about, export, project, review, run, settings, touchup
from screens.common import header_html
from ui import THEME, assets
from ui.theme import BRAND
from ui import layout as L

ROOT = Path(__file__).resolve().parent
FAVICON = ROOT / "ui" / "brand" / "favicon.svg"
# Gradio copies every image it shows into its temp folder; clear copies older than a day, hourly.
DELETE_CACHE = (3600, 86400)


def build() -> gr.Blocks:
    ui = SimpleNamespace()
    with gr.Blocks(title=BRAND["name"], delete_cache=DELETE_CACHE) as demo:
        ui.header = L.html(header_html())
        # four stages in working order; Setup and Check each hold two screens
        with gr.Tabs(elem_classes=["stages"]) as ui.tabs:
            with gr.Tab("1 · Setup", id="setup") as ui.setup_tab:
                with gr.Tabs(elem_classes=["subtabs"]) as ui.setup_tabs:
                    with gr.Tab("Project", id="project"):
                        project.layout(ui)
                    with gr.Tab("Settings & preview", id="settings"):
                        settings.layout(ui)
            with gr.Tab("2 · Process", id="process") as ui.run_tab:
                run.layout(ui)
            with gr.Tab("3 · Check", id="check") as ui.check_tab:
                with gr.Tabs(elem_classes=["subtabs"]) as ui.check_tabs:
                    with gr.Tab("Review", id="review", elem_id="review-panel") as ui.review_tab:
                        review.layout(ui)
                    with gr.Tab("Touch-up", id="touchup") as ui.touchup_tab:
                        touchup.layout(ui)
            with gr.Tab("4 · Deliver", id="deliver") as ui.export_tab:
                export.layout(ui)
            with gr.Tab("⚙ App", id="app") as ui.app_tab:
                about.layout(ui)

        # wiring comes after every layout, so a screen can use another screen's components
        settings.wire(ui)
        run.wire(ui)
        review.wire(ui)
        touchup.wire(ui)
        export.wire(ui)
        about.wire(ui)
        project.wire(ui, demo)  # last: it also reopens the most recent project on page load
    demo.ui = ui  # for tests
    return demo


def free_port(start: int = 7860) -> int:
    for port in range(start, start + 50):
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)) != 0:
                return port
    raise RuntimeError("no free port")


def launch(demo: gr.Blocks, port: int | None = None, browser: bool = True, extra_paths=()) -> None:
    demo.queue().launch(
        server_name="127.0.0.1", server_port=port or free_port(), inbrowser=browser,
        theme=THEME, css=assets.css(), js=assets.js(), allowed_paths=[str(ROOT), *map(str, extra_paths)],
        footer_links=[], favicon_path=str(FAVICON),
    )


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, help="port (default: first free port from 7860)")
    ap.add_argument("--no-browser", action="store_true", help="don't open the browser automatically")
    args = ap.parse_args()
    launch(build(), args.port, not args.no_browser)
