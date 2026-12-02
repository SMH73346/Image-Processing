"""3 · Run: process the images. The run itself is a server-side job (services.jobs): this page only
starts it and shows its progress, so a reloaded page picks the progress up again."""
import time
from pathlib import Path

import gradio as gr

from core import STEPS, validate
from core import cutout
from core.projects import Project
from core.sheets import thumbnail
from services import jobs
from ui import h
from ui import layout as L

from services import speed

from .common import APP, UserError, fmt_time, header_html, issues_html, need_project, thumbs_dir

POLL_SECONDS = 0.5
SCOPES = ["All images", "Only images not done yet", "Selected images"]


def files_for(scope: str, selected: list[str], p: Project) -> list[Path]:
    files = p.images()
    if scope == "Selected images":
        files = [f for f in files if f.stem in set(selected or [])]
    elif scope == "Only images not done yet":
        s, status = p.get_settings(), p.load_status()
        files = [f for f in files if not p.is_up_to_date(f, s, status)]
    return files


def run_summary(scope: str = "All images", selected=None, recut: bool = False) -> str:
    p = APP.project
    if p is None:
        return h.note("Open a project first.")
    files = files_for(scope, selected, p)
    s = p.get_settings()
    ai = sum(1 for f in files if s.has("remove_bg") and (recut or not cutout.is_cached(f, p.cache_dir)))
    est = ai * speed.ai_seconds() + (len(files) - ai) * 2
    steps = (f"Steps: {', '.join(STEPS[k] for k in s.steps) or 'none'} · "
             f"{s.background if s.has('background') else 'no background'} · {s.size}px {s.shape} · "
             f"{s.format.upper()} q{s.quality}")
    return h.join(h.inset(
        h.para(f"{h.b(len(files))} image(s) to process · {h.b(ai)} need the AI cut-out · "
               f"estimated time {h.b(fmt_time(est))}"),
        h.para(h.esc(steps), "muted"),
        f"<div><span class='muted'>Output folder:</span>{h.code(p.out_dir)}</div>"), issues_html(s))


def progress_html(done: int, total: int, failed: int, elapsed: float, eta: float | None, label: str,
                  busy: bool = False) -> str:
    pct = 0 if total == 0 else int(done * 100 / total)
    eta_txt = f" · about {fmt_time(eta)} left" if eta is not None and done < total else ""
    fail_txt = f" · {h.span(f'{failed} failed', 'err-t')}" if failed else ""
    line = (f"<b>{done} of {total}</b> ({pct}%){fail_txt} · elapsed {fmt_time(elapsed)}{eta_txt}" if total
            else "<b>Ready</b>")
    return h.progress(pct, line, h.esc(label), busy=busy, tone="ok" if total and done == total else "")


def _frame(snap: jobs.Snapshot, p: Project | None) -> tuple:
    """One update of the Run page from a job snapshot (order matches ui.run_outputs)."""
    current = None
    if snap.last_out and p is not None:
        current = str(thumbnail(snap.last_out, thumbs_dir(p), 512))
    label = snap.label if snap.project == (p.name if p else None) else f"{snap.label} (project {snap.project})"
    return (progress_html(snap.done, snap.total, snap.failed, snap.elapsed, snap.eta, label,
                          busy=not snap.finished),
            current, h.log(snap.log), gr.update(interactive=snap.finished), header_html())


def watch(job: jobs.Job):
    """Stream a job's progress until it ends. Stopping (page closed) doesn't affect the job."""
    p = job.project
    while True:
        snap = job.snapshot()
        yield _frame(snap, p)
        if snap.finished:
            return
        time.sleep(POLL_SECONDS)


def start_run(scope, selected, recut):
    p = need_project()
    if jobs.is_running():
        raise UserError("A run is already in progress. Its progress is shown here; wait for it to finish, "
                        "or click Cancel.")
    s = p.get_settings()
    errors, _ = validate(s)
    if errors:
        raise UserError(" ".join(errors))
    files = files_for(scope, selected, p)
    if not files:
        yield (progress_html(0, 0, 0, 0, None, "Nothing to process for this selection."),
               None, h.log([]), gr.update(interactive=True), header_html())
        return
    try:
        job = jobs.start(p, files, s, bool(recut))
    except RuntimeError as e:
        raise UserError(str(e))
    yield from watch(job)


def reattach():
    """When the Run page is opened (or the app reloaded): show the running job, or how the last
    one ended. Shows nothing new when no run has happened since the app started."""
    job = jobs.current()
    if job is None:
        yield (gr.update(), gr.update(), gr.update(), gr.update(interactive=True), gr.update())
        return
    yield from watch(job)


def cancel_run():
    if jobs.cancel():
        gr.Info("Cancelling after the current image…")
    else:
        gr.Info("Nothing is running.")


# ------------------------------------------------------------------ layout + wiring
def layout(ui) -> None:
    from .project import open_folder
    with gr.Row():
        with L.side_panel(scale=2, min_width=380):
            ui.scope = gr.Radio(SCOPES, value="Only images not done yet", label="What to process")
            ui.selected = gr.Dropdown([], multiselect=True, label="Selected images", visible=False,
                                      filterable=True)
            ui.recut = gr.Checkbox(label="Redo AI cut-outs even if already saved", value=False,
                                   elem_classes=L.PLAIN_CHIP)
            ui.run_md = L.html()
            with L.actions():
                ui.start_btn = L.button("Start", icon="play", variant="primary")
                # Cancel is always clickable: it also stops a run started from another page or before a reload
                ui.cancel_btn = L.button("Cancel", icon="stop", variant="stop")
            L.button("Open output folder", icon="folder", full=True).click(lambda: open_folder("output"))
        with L.column(scale=3):
            ui.prog = L.html(progress_html(0, 0, 0, 0, None, "Press Start to process the images."))
            with gr.Row():
                ui.current_img = gr.Image(label="Last finished image", type="filepath", height=420,
                                          interactive=False, scale=2, elem_classes=L.WELL)
                with L.column(scale=3, min_width=300):
                    ui.log_box = L.html(h.log([]))


def wire(ui) -> None:
    ui.run_outputs = [ui.prog, ui.current_img, ui.log_box, ui.start_btn, ui.header]
    run_inputs = [ui.scope, ui.selected, ui.recut]
    ui.scope.input(lambda sc: gr.update(visible=sc == "Selected images"), ui.scope, ui.selected)
    for w in run_inputs:
        w.input(run_summary, run_inputs, ui.run_md)
    # show the summary at once, follow a run that's going, then refresh the summary when it ends
    ui.run_tab.select(run_summary, run_inputs, ui.run_md).then(reattach, None, ui.run_outputs).then(
        run_summary, run_inputs, ui.run_md)
    ui.start_btn.click(start_run, run_inputs, ui.run_outputs, concurrency_id="run").then(
        lambda: gr.update(interactive=True), None, ui.start_btn).then(run_summary, run_inputs, ui.run_md)
    ui.cancel_btn.click(cancel_run, None, None, queue=False)
