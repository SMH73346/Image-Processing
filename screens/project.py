"""1 · Project: open or create a project, see what's in it."""
import os
from pathlib import Path

import gradio as gr

from core import list_presets, load_preset
from core.pipeline import duplicate_names
from core import housekeeping
from core.projects import Project, create_project, list_projects, load_project
from core.sheets import thumbnail
from ui import h
from ui import layout as L

from . import run, settings
from services import hosting, speed

from .common import (APP, ROOT, UserError, fmt_time, header_html, kb, need_project,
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
    where = (h.para(f"Up to {hosting.MAX_PHOTOS} photos per project. Everything is deleted "
                    f"{hosting.KEEP_HOURS} hours after your last visit: download your images before then.",
                    "small muted") if hosting.HOSTED else
             h.path_rows([("Source:", p.src_dir), ("Output:", p.out_dir), ("Cut-out cache:", p.cache_dir)]))
    return h.card(
        h.heading(p.name), h.para(counts, "muted"), where,
        h.note(f"{todo_ai} image(s) still need the AI cut-out (about {fmt_time(todo_ai * speed.ai_seconds(p.get_settings().model))}).",
               "info", "sparkle") if todo_ai else "", dup_note)


def project_gallery(p: Project | None, n: int = 36) -> list:
    if p is None:
        return []
    return [(str(thumbnail(f, thumbs_dir(p), 320)), f.stem) for f in p.images()[:n]]


def project_names(include_archived: bool = False) -> list:
    """Dropdown choices: (label, name). Archived projects are listed only when asked for, and the open
    project is always listed (marked) even if it's archived."""
    shown = list_projects(include_archived=include_archived)
    current = APP.project
    if current is not None and current.archived and all(q.slug != current.slug for q in shown):
        shown.append(current)
    return [((f"{q.name} (archived)" if q.archived else q.name), q.name) for q in shown]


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


def new_uploaded_project(name, files, preset):
    """Hosted demo: a project made from uploaded photos (they're copied into the visitor's space)."""
    if len(list_projects(include_archived=True)) >= hosting.MAX_PROJECTS:
        raise UserError(f"The demo keeps up to {hosting.MAX_PROJECTS} projects. Delete one first "
                        "(Manage this project).")
    if not (name or "").strip():
        raise UserError("Give the project a name.")
    if not files:
        raise UserError("Add your product photos first (drop them on the upload box).")
    folder = hosting.uploads_dir()
    added, notes = hosting.save_uploads(files, folder)
    if not added:
        raise UserError("None of these files could be used: " + "; ".join(notes))
    if notes:
        gr.Warning("Left out: " + "; ".join(notes))
    s = load_preset(preset or "Shopify product")
    s.model = hosting.MODEL
    try:
        p = create_project(name, str(folder), preset=preset or "Shopify product", settings=s)
    except ValueError as e:
        raise UserError(str(e))
    gr.Info(f"Project '{p.name}' created.")
    return load_into_ui(p)


def add_uploaded_photos(files):
    """Hosted demo: add more uploaded photos to the open project."""
    p = need_project()
    added, notes = hosting.save_uploads(files, p.src_dir, already=len(p.images()))
    if notes:
        gr.Warning("Left out: " + "; ".join(notes))
    if added:
        gr.Info(f"Added {added} photo(s).")
    return project_summary(p), project_gallery(p), None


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


# ------------------------------------------------------------------ manage the open project
def usage_html(p: Project | None) -> str:
    if p is None:
        return h.para("Open a project first.", "small muted")
    rows = housekeeping.usage(p)
    lines = "".join(f"<div><span class='muted'>{h.esc(label)}</span><b>{kb(size)}</b>"
                    f"{' <span class=faint>· can be cleared</span>' if safe else ''}</div>"
                    for label, size, safe in rows if size)
    return f"<div class='gusage'>{lines or h.para('Nothing stored yet.', 'small muted')}</div>"


def manage_outputs(p: Project | None) -> tuple:
    """(usage, archive button, delete confirmation box) for the open project."""
    label = "Unarchive project" if p is not None and p.archived else "Archive project"
    return usage_html(p), gr.update(value=label), gr.update(value="")


def clear_project_caches():
    p = need_project()
    freed = housekeeping.clear_caches(p)
    gr.Info(f"Cleared {kb(freed)}. Thumbnails and previews are re-made when needed.")
    return usage_html(p)


def rename_current(new_name):
    p = need_project()
    try:
        p = housekeeping.rename_project(p, new_name)
    except (ValueError, OSError) as e:
        raise UserError(f"Couldn't rename: {e}" if isinstance(e, OSError) else str(e))
    gr.Info(f"Renamed to '{p.name}'.")
    return (*load_into_ui(p), *manage_outputs(p), "")


def duplicate_current(new_name):
    p = need_project()
    try:
        q = housekeeping.duplicate_project(p, new_name)
    except ValueError as e:
        raise UserError(str(e))
    gr.Info(f"'{q.name}' created: the same photos and settings, sharing the cut-outs. It's open now.")
    return (*load_into_ui(q), *manage_outputs(q), "")


def toggle_archive(show_archived):
    p = need_project()
    housekeeping.set_archived(p, not p.archived)
    gr.Info(f"'{p.name}' {'archived: hidden from the list, still open now' if p.archived else 'is back in the list'}.")
    return gr.update(choices=project_names(show_archived), value=p.name), *manage_outputs(p)


def delete_current(confirm, n_settings: int):
    p = need_project()
    if (confirm or "").strip() != p.name:
        raise UserError(f"To delete, type the project's name exactly: {p.name}")
    freed = housekeeping.delete_project(p)
    APP.project = None
    gr.Info(f"'{p.name}' deleted ({kb(freed)} freed). Your original photos weren't touched.")
    return (*on_load(n_settings), *manage_outputs(APP.project))


def delete_note(p: Project | None) -> str:
    if p is None:
        return ""
    size, notes = housekeeping.delete_plan(p)
    return h.hint(f"Deleting removes the project's folder ({kb(size)}): settings, review status, and the "
                  "cut-outs and finished images kept inside it. Original photos are never touched."
                  + "".join(f"<br>{h.esc(n)}" for n in notes))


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
            ui.show_archived = gr.Checkbox(label="Show archived projects", value=False, elem_classes=L.PLAIN_CHIP)
            ui.open_btn = L.button("Open project", variant="primary", full=True)
            with gr.Accordion("New project", open=not project_names()):
                ui.np_name = gr.Textbox(label="Project name", placeholder="e.g. Catalogue October")
                ui.np_files = gr.File(label=f"Product photos (up to {hosting.MAX_PHOTOS}, "
                                            f"{hosting.MAX_FILE_MB} MB each)", file_count="multiple",
                                      file_types=sorted(hosting.IMAGE_SUFFIXES), visible=hosting.HOSTED,
                                      height=140)
                with L.pair(visible=not hosting.HOSTED):
                    ui.np_src = gr.Textbox(label="Source folder (original photos)", scale=4,
                                           elem_classes=["mono-input"])
                    ui.np_src_btn = L.button("Browse…", scale=0)
                with L.pair(visible=not hosting.HOSTED):
                    ui.np_out = gr.Textbox(label="Output folder (optional)", scale=4,
                                           placeholder="default: inside the project folder",
                                           elem_classes=["mono-input"])
                    ui.np_out_btn = L.button("Browse…", scale=0)
                ui.np_preset = gr.Dropdown(list_presets(), value="Shopify product", label="Start from preset")
                ui.create_btn = L.button("Create project", variant="primary", full=True)
            with gr.Accordion("Add photos to this project", open=False, visible=hosting.HOSTED):
                ui.add_files = gr.File(label="More product photos", file_count="multiple",
                                       file_types=sorted(hosting.IMAGE_SUFFIXES), height=120)
            with gr.Accordion("Manage this project", open=False):
                ui.pm_usage = L.html(usage_html(None))
                ui.pm_clear = L.button("Clear thumbnails, previews and ZIPs", icon="trash", full=True, size="sm")
                ui.pm_name = gr.Textbox(label="New name", placeholder="for Rename or Duplicate")
                with L.actions(tall=False):
                    ui.pm_rename = L.button("Rename", size="sm")
                    ui.pm_duplicate = L.button("Duplicate", size="sm")
                ui.pm_archive = L.button("Archive project", size="sm", full=True)
                ui.pm_delete_note = L.html()
                ui.pm_confirm = gr.Textbox(label="To delete, type the project's name")
                ui.pm_delete = L.button("Delete project", icon="trash", variant="stop", full=True, size="sm")
            with L.actions(tall=False, visible=not hosting.HOSTED):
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
    guide = ui.guide_update
    ui.open_btn.click(open_project, ui.project_dd, ui.project_outputs).then(*guide).then(*preview)
    if hosting.HOSTED:
        ui.create_btn.click(new_uploaded_project, [ui.np_name, ui.np_files, ui.np_preset],
                            ui.project_outputs).then(lambda: None, None, ui.np_files).then(*guide).then(*preview)
        ui.add_files.upload(add_uploaded_photos, ui.add_files, [ui.summary_md, ui.gallery, ui.add_files]).then(
            *guide)
    else:
        ui.create_btn.click(new_project, [ui.np_name, ui.np_src, ui.np_out, ui.np_preset],
                            ui.project_outputs).then(*guide).then(*preview)
    ui.np_src_btn.click(browse_folder, ui.np_src, ui.np_src)
    ui.np_out_btn.click(browse_folder, ui.np_out, ui.np_out)
    n = len(ui.settings_widgets)
    if hosting.HOSTED:  # first reconnect this browser to its workspace, then open its latest project
        ui.workspace = gr.BrowserState("", storage_key="plinth-workspace", secret=hosting.browser_secret())
        loaded = demo.load(hosting.bind, ui.workspace, ui.workspace).then(
            lambda: on_load(n), None, ui.project_outputs)
    else:
        loaded = demo.load(lambda: on_load(n), None, ui.project_outputs)
    loaded.then(*guide).then(*preview)

    manage = [ui.pm_usage, ui.pm_archive, ui.pm_confirm]
    refresh_manage = (lambda: (*manage_outputs(APP.project), delete_note(APP.project)), None,
                      [*manage, ui.pm_delete_note])
    ui.show_archived.input(lambda a: gr.update(choices=project_names(a)), ui.show_archived, ui.project_dd)
    ui.pm_clear.click(clear_project_caches, None, ui.pm_usage)
    ui.pm_rename.click(rename_current, ui.pm_name, [*ui.project_outputs, *manage, ui.pm_name]).then(
        *refresh_manage).then(*preview)
    ui.pm_duplicate.click(duplicate_current, ui.pm_name, [*ui.project_outputs, *manage, ui.pm_name]).then(
        *refresh_manage).then(*preview)
    ui.pm_archive.click(toggle_archive, ui.show_archived, [ui.project_dd, *manage])
    ui.pm_delete.click(lambda c: delete_current(c, n), ui.pm_confirm, [*ui.project_outputs, *manage]).then(
        *refresh_manage).then(*guide).then(*preview)
    ui.open_btn.click(*refresh_manage)
    ui.create_btn.click(*refresh_manage)
    demo.load(*refresh_manage)
