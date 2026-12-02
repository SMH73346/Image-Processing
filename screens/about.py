"""⚙ App: version and AI model status."""
import gradio as gr

from core import __version__, cutout
import core.projects as projects
from ui import h
from ui import layout as L

from .common import MODEL_FILE, header_html


def model_info() -> str:
    on_disk = f"{MODEL_FILE.stat().st_size / 1024 / 1024:.0f} MB at {h.code(MODEL_FILE)}" if MODEL_FILE.exists() \
        else "not downloaded yet (it downloads once, about 1 GB, on first use)"
    loaded = cutout.model_loaded()
    status = (h.dot("ok") + "loaded in memory" if loaded
              else h.dot("warn" if MODEL_FILE.exists() else "err") + "not loaded yet")
    return h.card(h.kv([
        ("Version:", h.span(__version__, "mono")),
        ("AI model:", "BiRefNet (general), runs locally on this PC's CPU. No internet needed after the "
                      "one-time download."),
        ("Model file:", on_disk), ("Status:", status), ("Projects folder:", h.code(projects.PROJECTS_DIR)),
        ("Gradio:", h.span(gr.__version__, "mono")),
    ]), cls="kvcard")


def load_model_now():
    cutout.load_model()
    return model_info(), header_html()


def layout(ui) -> None:
    ui.app_md = L.html(model_info())
    ui.load_btn = L.button("Load AI model now", icon="chip", tall=True, full=True)


def wire(ui) -> None:
    ui.app_tab.select(model_info, None, ui.app_md)
    ui.load_btn.click(load_model_now, None, [ui.app_md, ui.header])
