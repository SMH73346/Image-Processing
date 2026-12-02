"""4 · Review: go through the results, approve or flag them, redo one."""
from pathlib import Path

import gradio as gr

from core import cutout, validate
from core.pipeline import process_image
from core.projects import settings_hash
from core.sheets import thumbnail
from ui import h
from ui import layout as L

from services import speed

from .common import APP, UserError, ai_wait_text, find_source, framed_like, image_dims, kb, need_project, thumbs_dir

REVIEW_FILTERS = {"All": "all", "Not reviewed": "not_reviewed", "Needs fix": "needs_fix",
                  "Approved": "approved", "Failed": "failed"}
REVIEW_ICONS = {"approved": "✓", "needs_fix": "⚠", "": "•"}
REVIEW_DETAIL = 1400
REVIEW_KEYS = h.hint(
    f"Shortcuts: {h.kbd('A')} approve · {h.kbd('F')} needs fix · {h.kbd('R')} redo · {h.kbd('T')} touch up · "
    f"{h.kbd('←')} {h.kbd('→')} previous / next. Approving or flagging moves on to the next image.")


def review_state(st: dict | None) -> str:
    """'not_processed', 'failed', 'not_reviewed', 'needs_fix' or 'approved'."""
    if not st:
        return "not_processed"
    if not st["ok"] or not Path(st["out"]).exists():
        return "failed"
    return st.get("review") or "not_reviewed"


def review_items(filter_label: str, search: str) -> list[str]:
    p = APP.project
    if p is None:
        return []
    want = REVIEW_FILTERS.get(filter_label, "all")
    status = p.load_status()
    q = (search or "").strip().lower()
    items = []
    for f in p.images():
        state = review_state(status.get(f.stem))
        if want == "all" and state == "not_processed":
            continue  # nothing to review yet
        if want != "all" and state != want:
            continue
        if q and q not in f.stem.lower():
            continue
        items.append(f.stem)
    return items


def review_counts_md() -> str:
    p = APP.project
    if p is None:
        return h.note("Open a project first.")
    c = p.review_counts()
    return h.badges(h.badge(f"{c['not_reviewed']} not reviewed"),
                    h.badge(f"⚠ {c['needs_fix']} need a fix", "warn"),
                    h.badge(f"✓ {c['approved']} approved", "ok"),
                    h.badge(f"✕ {c['failed']} failed", "err") if c["failed"] else "",
                    h.badge(f"{c['not_processed']} not processed yet") if c["not_processed"] else "")


def review_gallery(items: list[str], current: str | None = None):
    p = APP.project
    if p is None:
        return gr.update(value=[])
    status = p.load_status()
    value = []
    for stem in items:
        st = status.get(stem)
        state = review_state(st)
        img = Path(st["out"]) if state not in ("failed", "not_processed") else Path(st["src"] if st else "")
        if not img.exists():
            img = find_source(p, stem) or img
        icon = "✕" if state == "failed" else REVIEW_ICONS.get(st.get("review", "") if st else "", "•")
        value.append((str(thumbnail(img, thumbs_dir(p), 320)), f"{icon} {stem}"))
    idx = items.index(current) if current in items else None
    return gr.update(value=value, selected_index=idx)


def review_detail(stem: str | None):
    """Big before/after, info and note for one image."""
    p = APP.project
    if p is None or not stem:
        return None, h.para("Click an image in the gallery to review it.", "muted"), "", None
    st = p.load_status().get(stem)
    src = find_source(p, stem)
    if src is None:
        return None, h.msg(f"Image not found: {h.esc(stem)}", "warn"), "", None
    state = review_state(st)
    if state in ("failed", "not_processed"):
        msg = st["message"] if st else "not processed yet"
        before = thumbnail(src, thumbs_dir(p), REVIEW_DETAIL)
        info = h.join(h.heading(stem, mono=True), h.msg(h.esc(msg), "err"))
        return (str(before), str(before)), f"<div class='gstack'>{info}</div>", (st or {}).get("note", ""), stem

    out = Path(st["out"])
    after = thumbnail(out, thumbs_dir(p), REVIEW_DETAIL)
    before = framed_like(thumbnail(src, thumbs_dir(p), REVIEW_DETAIL), after)
    out_dims, src_dims = image_dims(out), image_dims(src)
    label = {"approved": "✓ Approved", "needs_fix": "⚠ Needs fix", "not_reviewed": "Not reviewed"}[state]
    stale = "" if st["settings"] == settings_hash(p.get_settings()) else \
        h.msg("Made with different settings than the current ones. Redo to update it.", "warn")
    tone = {"approved": "ok-t", "needs_fix": "warn-t", "not_reviewed": "hl"}[state]
    info = h.join(
        h.heading(stem, mono=True),
        h.para(h.span(f"<b>{label}</b>", tone) +
               h.span(f" · {out.suffix[1:].upper()} {out_dims} · {kb(out.stat().st_size)}", "muted"), "small"),
        h.para(f"Original: {src.suffix[1:].upper()} {src_dims} · {kb(src.stat().st_size)}", "small muted"), stale)
    return (str(before), str(after)), f"<div class='gstack'>{info}</div>", st.get("note", ""), stem


def review_refresh(filter_label, search, current):
    items = review_items(filter_label, search)
    if current not in items:
        current = items[0] if items else None
    return (review_gallery(items, current), review_counts_md(), items, *review_detail(current))


def review_select(evt: gr.SelectData, items):
    stem = items[evt.index] if items and evt.index is not None and evt.index < len(items) else None
    return review_detail(stem)


def review_step(current, items, delta):
    if not items:
        return review_gallery(items), *review_detail(None)
    i = items.index(current) if current in items else -1
    stem = items[max(0, min(len(items) - 1, i + delta))]
    return review_gallery(items, stem), *review_detail(stem)


def review_mark(review, current, note, filter_label, search, items):
    """Set approved / needs fix on the current image, then move on to the next one."""
    p = need_project()
    if not current:
        raise UserError("Select an image first.")
    st = p.load_status().get(current)
    if review_state(st) in ("failed", "not_processed"):
        raise UserError("This image has no result to review. Redo it first.")
    p.set_review([current], review, note or "")
    old_i = items.index(current) if current in items else 0
    new_items = review_items(filter_label, search)
    if current in new_items:  # still listed: go to the next one
        i = new_items.index(current) + 1
        nxt = new_items[i] if i < len(new_items) else current
    else:                      # dropped out of this filter: the next one moved into its place
        nxt = new_items[min(old_i, len(new_items) - 1)] if new_items else None
    return (review_gallery(new_items, nxt), review_counts_md(), new_items, *review_detail(nxt))


def review_save_note(current, note):
    p = APP.project
    if p and current:
        p.set_review([current], None, note or "")


def review_redo(current, recut, filter_label, search):
    """Re-process the current image with the project's current settings. A generator: it first shows
    what it's doing (the AI can take a minute), then the new result."""
    p = need_project()
    if not current:
        raise UserError("Select an image first.")
    src = find_source(p, current)
    if src is None:
        raise UserError(f"Image not found: {current}")
    s = p.get_settings()
    errors, _ = validate(s)
    if errors:
        raise UserError(" ".join(errors))
    ai = s.has("remove_bg") and (recut or not cutout.is_cached(src, p.cache_dir))
    wait = f"Running the AI cut-out again ({ai_wait_text(1)})" if ai else "Re-making the image (a few seconds)"
    yield (gr.update(), gr.update(), gr.update(), gr.update(),
           h.busy(f"{wait} for <b>{h.esc(current)}</b>…"), gr.update(), gr.update())
    r = process_image(src, s, p.cache_dir, p.out_dir, force_recut=bool(recut))
    if r.used_ai:
        speed.record_ai(r.seconds)
    p.record([r], s)
    if r.ok:
        gr.Info(f"Redone: {r.out.name} ({r.message})")
    else:
        gr.Warning(f"Redo failed: {r.message}")
    items = review_items(filter_label, search)
    if current not in items:
        items = items + [current]  # keep it visible while you look at the new result
    yield (review_gallery(items, current), review_counts_md(), items, *review_detail(current))


def review_approve_shown(items, filter_label, search, current):
    p = need_project()
    status = p.load_status()
    ok = [s for s in items if review_state(status.get(s)) in ("not_reviewed", "needs_fix", "approved")]
    if not ok:
        raise UserError("Nothing to approve in this view.")
    p.set_review(ok, "approved")
    gr.Info(f"{len(ok)} image(s) approved.")
    return review_refresh(filter_label, search, current)


# ------------------------------------------------------------------ layout + wiring
def layout(ui) -> None:
    ui.rv_items = gr.State([])
    ui.rv_current = gr.State(None)
    with gr.Row():
        with L.side_panel(scale=2, min_width=420):
            ui.rv_counts = L.html()
            ui.rv_filter = gr.Radio(list(REVIEW_FILTERS), value="Not reviewed", show_label=False)
            with L.pair():
                ui.rv_search = gr.Textbox(placeholder="Search by name…", show_label=False, scale=3,
                                          elem_classes=["search"])
                ui.rv_approve_all = L.button("Approve all shown", scale=0)
            ui.rv_gallery = gr.Gallery(show_label=False, columns=4, height=560, object_fit="contain",
                                       allow_preview=False, elem_id="rv-gallery", elem_classes=L.WELL)
        with L.column(scale=3):
            ui.rv_view = gr.ImageSlider(label="Before / after (drag the handle)", type="filepath",
                                        height=560, interactive=False, elem_classes=L.WELL)
            ui.rv_info = L.html(h.para("Click an image in the gallery to review it.", "muted"))
            with L.actions():
                ui.rv_prev = L.button("Previous", icon="arrowl", elem_id="rv-prev")
                ui.rv_fix = L.button("⚠ Needs fix", kbd="F", tone="warn", elem_id="rv-fix")
                ui.rv_ok = L.button("✓ Approve", kbd="A", variant="primary", elem_id="rv-approve")
                ui.rv_next = L.button("Next", icon="arrowr", icon_end=True, elem_id="rv-next")
            ui.rv_note = gr.Textbox(label="Note (what needs fixing)", lines=2,
                                    placeholder="e.g. reflection left under the box")
            with gr.Row(elem_classes=["gtools"]):
                ui.rv_redo = L.button("↻ Redo with current settings", kbd="R", elem_id="rv-redo", scale=0)
                ui.rv_touch = L.button("✎ Touch up", kbd="T", elem_id="rv-touch", scale=0)
                ui.rv_recut = gr.Checkbox(label="Also redo the AI cut-out (slow)", value=False,
                                          elem_classes=L.PLAIN_CHIP)
            L.html(REVIEW_KEYS)


def wire(ui) -> None:
    detail = [ui.rv_view, ui.rv_info, ui.rv_note, ui.rv_current]
    full = [ui.rv_gallery, ui.rv_counts, ui.rv_items, *detail]
    view = [ui.rv_filter, ui.rv_search]
    ui.review_tab.select(review_refresh, [*view, ui.rv_current], full)
    ui.check_tab.select(review_refresh, [*view, ui.rv_current], full)  # Review is the first screen of Check
    ui.rv_filter.input(review_refresh, [*view, ui.rv_current], full)
    ui.rv_search.submit(review_refresh, [*view, ui.rv_current], full)
    ui.rv_gallery.select(review_select, ui.rv_items, detail)
    ui.rv_prev.click(lambda c, i: review_step(c, i, -1), [ui.rv_current, ui.rv_items], [ui.rv_gallery, *detail])
    ui.rv_next.click(lambda c, i: review_step(c, i, +1), [ui.rv_current, ui.rv_items], [ui.rv_gallery, *detail])
    mark_inputs = [ui.rv_current, ui.rv_note, *view, ui.rv_items]
    ui.rv_ok.click(lambda *a: review_mark("approved", *a), mark_inputs, full)
    ui.rv_fix.click(lambda *a: review_mark("needs_fix", *a), mark_inputs, full)
    ui.rv_note.blur(review_save_note, [ui.rv_current, ui.rv_note], None)
    ui.rv_redo.click(review_redo, [ui.rv_current, ui.rv_recut, *view], full)
    ui.rv_approve_all.click(review_approve_shown, [ui.rv_items, *view, ui.rv_current], full)
