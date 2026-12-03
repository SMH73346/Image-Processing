"""5 · Touch-up: fix a cut-out by hand (red erases, green restores)."""
from pathlib import Path

import gradio as gr
import numpy as np

from core import cutout, touchup
from core.pipeline import process_image
from core.projects import Project
from core.sheets import thumbnail
from ui import h
from ui import layout as L

from .guide import empty_note
from .common import APP, UserError, find_source, need_project, thumbs_dir

TU_VIEWS = {"On the background": "background", "On a checkerboard": "checker"}
HOW_TO_TOUCHUP = h.hint(
    "<b>How to use</b><ol>"
    "<li>Pick the <b class='red'>red</b> brush and paint over what should go (e.g. a reflection).</li>"
    "<li>Pick the <b class='green'>green</b> brush and paint over parts of the product that are missing. "
    "What you restore is kept, even by the Clean up step.</li>"
    "<li>Click <b>Apply</b>. The cut-out is updated and the final image is re-made (about 2 s).</li></ol>"
    "Use the editor's eraser or undo to fix a stroke before applying. Zoom with the mouse wheel for small details.")


def tu_order(only_fix: bool) -> list[str]:
    """Images that can be touched up: flagged ones first, then the rest (unless only_fix)."""
    p = APP.project
    if p is None:
        return []
    status = p.load_status()
    fix, rest = [], []
    for f in p.images():
        st = status.get(f.stem)
        if not cutout.cached_cutout(f, p.cache_dir).exists():
            continue
        (fix if st and st.get("review") == "needs_fix" else rest).append(f.stem)
    return fix if only_fix else fix + rest


def tu_choices(only_fix: bool, current: str | None = None):
    p = APP.project
    status = p.load_status() if p else {}
    stems = tu_order(only_fix)
    labels = [(("⚠ " if status.get(s, {}).get("review") == "needs_fix" else "") + s, s) for s in stems]
    value = current if current in stems else (stems[0] if stems else None)
    return gr.update(choices=labels, value=value)


def tu_load(stem: str | None, view: str):
    """Editor background, info and current result for one image (order: editor, info, result, current)."""
    p = APP.project
    empty = {"background": None, "layers": [], "composite": None}
    if p is None:
        return empty, empty_note("Open or create a project first.", "project", "Go to Project"), None, stem
    if not stem:
        if not tu_order(False):
            return empty, empty_note("No cut-outs to touch up yet. Process your images first.", "process",
                                     "Process images"), None, stem
        return empty, h.para("Choose an image to touch up.", "small"), None, stem
    s = p.get_settings()
    if not (s.has("remove_bg") or s.has("cleanup") or s.has("background")):
        return empty, h.msg("Touch-up works on cut-outs. Turn on Remove background in Settings.", "warn"), None, stem
    src = find_source(p, stem)
    if src is None or not cutout.cached_cutout(src, p.cache_dir).exists():
        return empty, h.msg(f"No cut-out for {h.esc(stem)} yet. Run it first.", "warn"), None, stem
    view_img = touchup.editing_view(src, p.cache_dir, s, TU_VIEWS.get(view, "background"))
    st = p.load_status().get(stem, {})
    flags = []
    if st.get("touched"):
        flags.append(h.badge("✎ touched up", "info"))
    if st.get("review") == "needs_fix":
        flags.append(h.badge("⚠ needs fix", "warn"))
    elif st.get("review") == "approved":
        flags.append(h.badge("✓ approved", "ok"))
    info = h.join(
        h.heading(stem, mono=True), h.badges(*flags) if flags else h.para("not reviewed", "small muted"),
        h.note(f"<b>Note:</b> {h.esc(st['note'])}", "warn") if st.get("note") else "",
        h.para(f"Undo: {touchup.undo_steps(p.cache_dir, stem)} step(s) · Redo: {touchup.redo_steps(p.cache_dir, stem)} · "
               f"Reset to AI cut-out: {'yes' if touchup.has_ai_backup(p.cache_dir, stem) else 'nothing changed yet'}",
               "small muted"))
    info = f"<div class='gstack'>{info}</div>"
    result = None
    if st.get("ok") and st.get("out") and Path(st["out"]).exists():
        result = str(thumbnail(Path(st["out"]), thumbs_dir(p), 900))
    rgb = np.asarray(view_img.convert("RGBA"))
    return {"background": rgb, "layers": [], "composite": rgb}, info, result, stem


def _rebuild(p: Project, src: Path) -> None:
    """Re-make the final image from the edited cut-out (no AI), and record it."""
    s = p.get_settings()
    review = p.load_status().get(src.stem, {}).get("review", "")
    r = process_image(src, s, p.cache_dir, p.out_dir)
    p.record([r], s)
    if r.ok and review:  # keep 'needs fix' until you approve it here
        p.set_review([src.stem], review)
    if not r.ok:
        raise UserError(f"Couldn't re-make the image: {r.message}")


def _source(p: Project, stem: str | None) -> Path:
    src = find_source(p, stem)
    if src is None:
        raise UserError("Choose an image first.")
    return src


def tu_apply(stem, editor, view):
    p = need_project()
    src = _source(p, stem)
    layers = (editor or {}).get("layers") or []
    if not touchup.apply_strokes(src, p.cache_dir, layers):
        raise UserError("Nothing painted yet. Paint red to erase or green to restore, then Apply.")
    _rebuild(p, src)
    p.mark_touched(stem)
    gr.Info("Applied. The final image was re-made.")
    return tu_load(stem, view)


def tu_undo(stem, view):
    p = need_project()
    src = find_source(p, stem)
    if src is None or not touchup.undo(src, p.cache_dir):
        raise UserError("Nothing to undo.")
    _rebuild(p, src)
    gr.Info("Undone. Redo puts it back.")
    return tu_load(stem, view)


def tu_redo(stem, view):
    p = need_project()
    src = find_source(p, stem)
    if src is None or not touchup.redo(src, p.cache_dir):
        raise UserError("Nothing to redo.")
    _rebuild(p, src)
    p.mark_touched(stem)
    gr.Info("Redone.")
    return tu_load(stem, view)


def tu_reset(stem, view):
    p = need_project()
    src = find_source(p, stem)
    if src is None or not touchup.reset(src, p.cache_dir):
        raise UserError("This cut-out hasn't been changed.")
    _rebuild(p, src)
    p.mark_touched(stem, False)
    gr.Info("Back to the original AI cut-out.")
    return tu_load(stem, view)


def tu_step(stem, only_fix, view, delta):
    stems = tu_order(only_fix)
    if not stems:
        return tu_choices(only_fix), *tu_load(None, view)
    i = stems.index(stem) if stem in stems else -1
    nxt = stems[(i + delta) % len(stems)]
    return tu_choices(only_fix, nxt), *tu_load(nxt, view)


def tu_approve_next(stem, only_fix, view):
    p = need_project()
    if not stem:
        raise UserError("Choose an image first.")
    before = tu_order(only_fix)
    p.set_review([stem], "approved")
    gr.Info(f"{stem} approved.")
    after = tu_order(only_fix)
    if stem in after:
        return tu_step(stem, only_fix, view, +1)
    i = before.index(stem) if stem in before else 0
    nxt = after[min(i, len(after) - 1)] if after else None
    return tu_choices(only_fix, nxt), *tu_load(nxt, view)


def open_in_touchup(stem, view):
    if not stem:
        raise UserError("Select an image first.")
    p = need_project()
    only_fix = p.load_status().get(stem, {}).get("review") == "needs_fix"
    return (gr.Tabs(selected="touchup"), only_fix, tu_choices(only_fix, stem), *tu_load(stem, view))  # Check → Touch-up


# ------------------------------------------------------------------ layout + wiring
def layout(ui) -> None:
    ui.tu_current = gr.State(None)
    with gr.Row():
        with L.side_panel(width=300):
            ui.tu_only_fix = gr.Checkbox(label="Only images marked 'Needs fix'", value=True,
                                         elem_classes=L.PLAIN_CHIP)
            ui.tu_image = gr.Dropdown(label="Image", filterable=True)
            with L.actions(tall=False):
                ui.tu_prev = L.button("← Previous", size="sm")
                ui.tu_next = L.button("Next →", size="sm")
            ui.tu_view = gr.Radio(list(TU_VIEWS), value="On the background", label="Show the cut-out")
            ui.tu_info = L.html()
            L.html(HOW_TO_TOUCHUP, elem_classes=["rule-top"])
        with L.column():
            ui.tu_editor = gr.ImageEditor(
                label="Paint: red = erase · green = restore", type="numpy", image_mode="RGBA",
                sources=(), transforms=(), height=680, interactive=True, elem_classes=L.WELL,
                layers=gr.LayerOptions(allow_additional_layers=False),
                brush=gr.Brush(colors=[("#ff3b30", 0.6), ("#34c759", 0.6)],
                               default_color=("#ff3b30", 0.6), color_mode="fixed", default_size=28),
                eraser=gr.Eraser(default_size=28),
            )
            with L.actions():
                ui.tu_apply_btn = L.button("Apply", variant="primary")
                ui.tu_undo_btn = L.button("Undo", icon="undo")
                ui.tu_redo_btn = L.button("Redo", icon="redo")
                ui.tu_reset_btn = L.button("Reset to AI cut-out", variant="stop")
                ui.tu_approve_btn = L.button("✓ Approve & next")
        with L.column(width=280):
            ui.tu_result = gr.Image(label="Final image", type="filepath", interactive=False, height=360,
                                    elem_classes=L.WELL)
            L.html(h.hint(f"The final image updates after each Apply, Undo, Redo or Reset. "
                          f"The last {touchup.MAX_STEPS} applies can be undone."))


def wire(ui) -> None:
    # The editor hangs if it receives a new image while it still holds strokes, so every handler
    # updates the other panels first; then the editor is cleared and reloaded separately.
    side = [ui.tu_info, ui.tu_result, ui.tu_current]

    def connect(event, fn, inputs, extra_outputs=()):
        """fn returns (*extra, editor, info, result, current); the editor part is reloaded after."""
        n = len(extra_outputs)

        def without_editor(*a):
            out = fn(*a)
            return (*out[:n], *out[n + 1:])

        event(without_editor, inputs, [*extra_outputs, *side]).success(
            lambda: None, None, ui.tu_editor).then(
            lambda c, v: tu_load(c, v)[0], [ui.tu_current, ui.tu_view], ui.tu_editor)

    first = lambda o: (tu_order(o) or [None])[0]  # noqa: E731
    pick = lambda c, o: c if c in tu_order(o) else first(o)  # noqa: E731  (current if it's in the list)
    nav = [ui.tu_current, ui.tu_only_fix, ui.tu_view]
    connect(ui.touchup_tab.select, lambda c, o, v: (tu_choices(o, pick(c, o)), *tu_load(pick(c, o), v)),
            nav, [ui.tu_image])
    connect(ui.tu_only_fix.input, lambda o, v: (tu_choices(o), *tu_load(first(o), v)),
            [ui.tu_only_fix, ui.tu_view], [ui.tu_image])
    connect(ui.tu_image.input, tu_load, [ui.tu_image, ui.tu_view])
    connect(ui.tu_view.input, tu_load, [ui.tu_current, ui.tu_view])
    connect(ui.tu_prev.click, lambda c, o, v: tu_step(c, o, v, -1), nav, [ui.tu_image])
    connect(ui.tu_next.click, lambda c, o, v: tu_step(c, o, v, +1), nav, [ui.tu_image])
    connect(ui.tu_apply_btn.click, tu_apply, [ui.tu_current, ui.tu_editor, ui.tu_view])
    connect(ui.tu_undo_btn.click, tu_undo, [ui.tu_current, ui.tu_view])
    connect(ui.tu_redo_btn.click, tu_redo, [ui.tu_current, ui.tu_view])
    connect(ui.tu_reset_btn.click, tu_reset, [ui.tu_current, ui.tu_view])
    connect(ui.tu_approve_btn.click, tu_approve_next, nav, [ui.tu_image])
    connect(ui.rv_touch.click, open_in_touchup, [ui.rv_current, ui.tu_view],
            [ui.check_tabs, ui.tu_only_fix, ui.tu_image])
