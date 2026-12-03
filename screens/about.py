"""⚙ App: version and AI model status."""
import time

import gradio as gr

from core import __version__, cutout
import core.projects as projects
from services import hosting
from ui import h
from ui import layout as L

from .common import header_html


def model_line(model: str) -> str:
    f = cutout.model_file(model)
    if cutout.model_loaded(model):
        state = h.dot("ok") + "loaded in memory"
    elif f.exists():
        state = h.dot("warn") + f"on disk ({f.stat().st_size / 1024 / 1024:.0f} MB), loads on first use"
    else:
        state = h.dot("err") + "not downloaded yet (downloads once, internet needed)"
    return state if hosting.HOSTED else f"{state} {h.code(f)}"


def model_info() -> str:
    from .common import current_model
    rows = [("Version:", h.span(__version__, "mono")),
            ("AI models:", ("BiRefNet, run on this server: your photos aren't sent to any other service. "
                            if hosting.HOSTED else
                            "BiRefNet, run locally on this PC. No internet needed after the one-time download. ")
                           + "The model each project uses is set in Setup → Settings & preview.")]
    rows.append(("Runs on:", f"{cutout.accelerator()}" + (
        "" if cutout.gpu_available() else " · install onnxruntime-directml to use a graphics card")))
    for key, label in cutout.MODELS.items():
        mark = " · this project" if key == current_model() else ""
        rows.append((f"{label}{mark}:", model_line(key)))
    if hosting.HOSTED:
        rows.append(("Online demo:", f"Up to {hosting.MAX_PROJECTS} projects of {hosting.MAX_PHOTOS} photos. "
                                     f"Deleted {hosting.KEEP_HOURS} hours after your last visit."))
    else:
        rows.append(("Projects folder:", h.code(projects.PROJECTS_DIR)))
    rows += [("Gradio:", h.span(gr.__version__, "mono"))]
    return h.card(h.kv(rows), cls="kvcard")


def load_model_now():
    """Load this project's AI model, showing that it's working (it takes a while the first time)."""
    from services import speed
    from .common import current_model, fmt_time
    model = current_model()
    if cutout.model_loaded(model):
        yield model_info(), header_html()
        return
    yield (h.busy(f"Loading the AI model (about {fmt_time(speed.model_load_seconds(model))})…") + model_info(),
           gr.update())
    t0 = time.time()
    cutout.load_model(model)
    speed.record_model_load(time.time() - t0, model)
    yield model_info(), header_html()


def layout(ui) -> None:
    ui.app_md = L.html(model_info())
    ui.load_btn = L.button("Load AI model now", icon="chip", tall=True, full=True)


def wire(ui) -> None:
    ui.app_tab.select(model_info, None, ui.app_md)
    ui.load_btn.click(load_model_now, None, [ui.app_md, ui.header])
