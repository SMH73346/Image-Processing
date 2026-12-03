"""1 · Project: open or create a project, see what's in it."""
import os
from pathlib import Path

import gradio as gr

from core import list_presets
from core.pipeline import duplicate_names
from core.projects import Project, create_project, list_projects, load_project
from core.sheets import thumbnail
from ui import h
from ui import layout as L

from . import run, settings
from services import speed

from .common import (APP, ROOT, UserError, fmt_time, header_html, need_project,
                     settings_to_values, thumbs_dir, validation_md)


def project_summary(p: Project | None) -> str:
    if p is None:
        return h.note("Open a project, or create a new one on the left.")
    if not p.src_dir.exists():
        return h.note(f"Source folder not found: {h.code(p.src)}", "warn")
    c = p.scan()
    todo_ai = c["images"] - c["cut_out"]
    dups = duplicate_names(p.images())
    dup_note = h.note(
        "These photos share a name, so they would overwrite each other's result. They are skipped "
        "until you rename one of each: " + ", ".join(h.code(" + ".join(n)) for n in dups.values()) + ".",
        "warn") if dups else ""
    counts = (f"{h.b(c['images'])} images found · {h.b(c['cut_out'])} already cut out · "
              f"{h.b(c['up_to_date'])} done with the current settings"
              + (f" · {h.span(h.b(c['failed']) + ' failed', 'err-t')}" if c["failed"] else ""))
    return h.card(
        h.heading(p.name), h.para(counts, "muted"),
        h.path_rows([("Source:", p.src_dir), ("Output:", p.out_dir), ("Cut-out cache:", p.cache_dir)]),
        h.note(f"{todo_ai} image(s) still need the AI cut-out (about {fmt_time(todo_ai * speed.ai_seconds(p.get_settings().model))}).",
               "info", "sparkle") if todo_ai else "", dup_note)


def project_gallery(p: Project | None, n: int = 36) -> list:
    if p is None:
        return []
    return [(str(thumbnail(f, thumbs_dir(p), 320)), f.stem) for f in p.images()[:n]]


def project_names() -> list[str]:
    return [p.name for p in list_projects()]


def load_into_ui(p: Project) -> tuple:
    """Everything that changes when a project is opened (order matches ui.project_outputs)."""
    APP.project = p
    stems = [f.stem for f in p.images()]
    s = p.get_settings()
    presets = list_presets()
    return (
        header_html(), project_summary(p), project_gallery(p),
        gr.update(choices=project_names(), value=p.name),
        gr.update(choices=presets, value=p.preset if p.preset in presets else None),
        *settings_to_values(s), validation_md(s),
        gr.update(choices=stems, value=stems[0] if stems else None),
        gr.update(choices=stems, value=[]),
        run.run_summary(),
    )


def open_project(name: str):
    if not name:
        raise UserError("Choose a project to open.")
    return load_into_ui(load_project(name))


def new_project(name, src, out, preset):
    try:
        p = create_project(name, src, out.strip() if out else "", preset=preset or "Shopify product")
    except ValueError as e:
        raise UserError(str(e))
    gr.Info(f"Project '{p.name}' created.")
    return load_into_ui(p)


def browse_folder(current: str) -> str:
    """Native Windows folder picker (the app runs on this PC, so the dialog opens here)."""
    import tkinter as tk
    from tkinter import filedialog
    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    chosen = filedialog.askdirectory(initialdir=current or str(ROOT.parent), title="Choose a folder")
    root.destroy()
    return str(Path(chosen)) if chosen else current


def open_folder(kind: str):
    p = need_project()
    path = {"output": p.out_dir, "source": p.src_dir, "project": p.dir, "sheets": p.dir / "review"}[kind]
    path.mkdir(parents=True, exist_ok=True)
    os.startfile(path)  # Windows Explorer


def on_load(n_settings: int):
    """Reopen the most recent project when the page loads."""
    projects = list_projects()
    if not projects:
        return (header_html(), project_summary(None), [], gr.update(choices=[]), gr.update(),
                *[gr.update()] * n_settings, "", gr.update(), gr.update(), run.run_summary())
    return load_into_ui(projects[0])


# ------------------------------------------------------------------ layout + wiring
def layout(ui) -> None:
    with gr.Row():
        with L.side_panel(width=340):
            ui.project_dd = gr.Dropdown(project_names(), label="Open a project", value=None)
            ui.open_btn = L.button("Open project", variant="primary", full=True)
            with gr.Accordion("New project", open=not project_names()):
                ui.np_name = gr.Textbox(label="Project name", placeholder="e.g. Catalogue October")
                with L.pair():
                    ui.np_src = gr.Textbox(label="Source folder (original photos)", scale=4,
                                           elem_classes=["mono-input"])
                    ui.np_src_btn = L.button("Browse…", scale=0)
                with L.pair():
                    ui.np_out = gr.Textbox(label="Output folder (optional)", scale=4,
                                           placeholder="default: inside the project folder",
                                           elem_classes=["mono-input"])
                    ui.np_out_btn = L.button("Browse…", scale=0)
                ui.np_preset = gr.Dropdown(list_presets(), value="Shopify product", label="Start from preset")
                ui.create_btn = L.button("Create project", variant="primary", full=True)
            with L.actions(tall=False):
                L.button("Open source folder", icon="folder", size="sm").click(lambda: open_folder("source"))
                L.button("Open output folder", icon="folder", size="sm").click(lambda: open_folder("output"))
        with L.column():
            ui.summary_md = L.html(project_summary(None))
            ui.gallery = gr.Gallery(label="Images in this project", columns=6, height=560,
                                    object_fit="contain", allow_preview=True, elem_classes=L.WELL)


def wire(ui, demo: gr.Blocks) -> None:
    ui.project_outputs = [ui.header, ui.summary_md, ui.gallery, ui.project_dd, ui.preset_dd,
                          *ui.settings_widgets, ui.valid_md, ui.sample_dd, ui.selected, ui.run_md]
    preview = settings.preview_event_args(ui)
    ui.open_btn.click(open_project, ui.project_dd, ui.project_outputs).then(*preview)
    ui.create_btn.click(new_project, [ui.np_name, ui.np_src, ui.np_out, ui.np_preset],
                        ui.project_outputs).then(*preview)
    ui.np_src_btn.click(browse_folder, ui.np_src, ui.np_src)
    ui.np_out_btn.click(browse_folder, ui.np_out, ui.np_out)
    n = len(ui.settings_widgets)
    demo.load(lambda: on_load(n), None, ui.project_outputs).then(*preview)
