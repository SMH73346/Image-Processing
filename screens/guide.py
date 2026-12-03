"""The "next step" bar under the header: where the user is in the four stages, and the one thing to do
next. It is worked out from the project's own state (what's processed, what's reviewed), so it is
always right after a reload, and it never changes anything itself."""
from dataclasses import dataclass

import gradio as gr

from services import hosting, jobs, speed
from ui import h

from .common import APP, fmt_time

# where a button takes you: (stage tab name, sub-tab name or ""), matched against the tab labels in
# studio.js (the "1 ·" number is ignored)
GO = {
    "project": ("Setup", "Project"),
    "settings": ("Setup", "Settings & preview"),
    "process": ("Process", ""),
    "review": ("Check", "Review"),
    "touchup": ("Check", "Touch-up"),
    "deliver": ("Deliver", ""),
}
STAGES = [("setup", "Setup"), ("process", "Process"), ("check", "Check"), ("deliver", "Deliver")]
STAGE_OF = {"project": "setup", "settings": "setup", "process": "process", "review": "check",
            "touchup": "check", "deliver": "deliver", "app": ""}


@dataclass
class Step:
    text: str                  # HTML
    go: str = ""               # a key of GO, or "" for no button
    button: str = ""
    tone: str = "info"         # info, ok, warn
    done: tuple = ()           # stages finished


def plural(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


def next_step(where: str = "project") -> Step:
    """The next step for the open project, given the screen the user is on (a key of STAGE_OF)."""
    p = APP.project
    if p is None:
        if where == "project":
            where = ("drop your product photos on the upload box" if hosting.HOSTED
                     else "choose the folder with your product photos")
            return Step(f"<b>Start here:</b> give your project a name and {where}, then click "
                        "<b>Create project</b>. Already made one? Pick it under <b>Open a project</b>.")
        return Step("<b>No project open.</b> Create or open one first.", "project", "Go to Project")

    if not p.src_dir.exists():
        return Step("<b>The photo folder isn't there any more.</b> Check that the drive is connected, or "
                    "create a new project.", "" if where == "project" else "project", "Go to Project", "warn")
    c = p.scan()
    if c["images"] == 0:
        how = ("upload them under <b>Add photos to this project</b>" if hosting.HOSTED else
               "add JPG, PNG, WebP, HEIC or TIFF photos to the source folder, then open the project again")
        return Step(f"<b>No photos in this project yet.</b> To start, {how}.", "" if where == "project" else "project",
                    "Go to Project", "warn")

    job = jobs.current()
    if job is not None and not job.finished and job.project.name == p.name:
        snap = job.snapshot()
        left = f", about {fmt_time(snap.eta)} left" if snap.eta else ""
        return Step(f"<b>Processing: {snap.done} of {snap.total}</b>{left}. You can review finished images "
                    "while you wait.", "" if where == "process" else "process", "Show progress",
                    done=("setup",))

    rc = p.review_counts()
    processed = rc["all"] - rc["not_processed"]
    todo = c["images"] - c["up_to_date"]
    failed = f" {h.span(plural(c['failed'], 'image') + ' failed', 'err-t')}: see the log in Process." \
        if c["failed"] else ""
    done = ["setup"]
    if todo == 0:
        done.append("process")
    if processed and rc["not_reviewed"] == 0 and rc["needs_fix"] == 0:
        done.append("check")
    done = tuple(done)

    def process_step(lead: str) -> Step:
        ai = c["images"] - c["cut_out"]
        est = f" (about {fmt_time(ai * speed.ai_seconds(p.get_settings().model) + todo * 2)})" if todo else ""
        return Step(f"{lead} <b>Next: process {plural(todo, 'image')}</b>{est}.{failed}", "process",
                    "Process images", done=done)

    if processed == 0:
        if where == "project":
            return Step(f"<b>{plural(c['images'], 'photo')} found.</b> Next: choose how your images should look "
                        "(background, size, format).", "settings", "Choose the look", done=done)
        if where == "settings":
            return Step("Pick a <b>preset</b> or a background, and check the before/after preview on the right "
                        "(changes save automatically). <b>When it looks right, process the images.</b>",
                        "process", "Process images", done=done)
        if where == "process":
            return Step("Choose what to process on the left and press <b>Start</b>. The run carries on if you "
                        "switch pages.", done=done)
        return process_step("Nothing has been processed yet.")

    if rc["not_reviewed"]:
        if where == "review":
            return Step(f"<b>{rc['not_reviewed']} to check.</b> Click an image, then <b>Approve</b> "
                        f"{h.kbd('A')} or mark <b>Needs fix</b> {h.kbd('F')}. Each one moves you to the next."
                        + failed, done=done)
        return Step(f"<b>{plural(rc['not_reviewed'], 'result')} ready to check.</b> Approve the good ones and "
                    "flag the ones that need a fix." + failed, "review", "Review results", done=done)
    if rc["needs_fix"]:
        if where == "touchup":
            return Step(f"<b>{rc['needs_fix']} to fix.</b> Paint <span class='err-t'>red</span> over what "
                        "should go and <span class='ok-t'>green</span> over what should stay, click "
                        "<b>Apply</b>, then <b>Approve &amp; next</b>.", done=done)
        return Step(f"<b>{plural(rc['needs_fix'], 'image')} need a fix.</b> Touch up the cut-out by hand, or redo "
                    "it from Review.", "touchup", "Fix them", "warn", done=done)
    if todo:
        if where == "settings":
            return process_step("Settings changed, so some results are out of date.")
        return process_step(f"{plural(todo, 'image')} aren't processed with the current settings.")
    if where == "deliver":
        return Step(f"<b>All {plural(rc['approved'], 'image')} approved.</b> Download them as a ZIP below, or "
                    "open the output folder.", tone="ok", done=done)
    return Step(f"<b>All {plural(rc['approved'], 'image')} approved.</b> Your images are ready.", "deliver",
                "Download images", "ok", done=done)


def go_button(go: str, label: str) -> str:
    """A button (in HTML) that opens a screen, like the next-step bar's: for empty pages."""
    stage, sub = GO[go]
    return (f"<button type='button' class='gnext-go' data-go-stage='{stage}' data-go-sub='{sub}'>"
            f"{h.esc(label)} →</button>")


def empty_note(text: str, go: str, label: str) -> str:
    """An empty page's message: why it's empty, and a button to the screen that fills it."""
    return h.note(f"<div class='gempty-msg'><span>{text}</span>{go_button(go, label)}</div>")


def bar_html(where: str = "project") -> str:
    step = next_step(where)
    here = STAGE_OF.get(where, "")
    chips = []
    for i, (key, label) in enumerate(STAGES, 1):
        state = "done" if key in step.done else ("here" if key == here else "")
        mark = "✓" if state == "done" else str(i)
        chips.append(f"<span class='gstep {state}'><i>{mark}</i>{label}</span>")
    button = go_button(step.go, step.button) if step.go else ""
    return (f"<div class='gnext {step.tone}' role='status'><div class='gsteps'>{''.join(chips)}</div>"
            f"<div class='gnext-msg'>{step.text}</div>{button}</div>")


def refresh(where: str, last: str):
    """(bar, last bar); the bar is only sent when it changed, so it doesn't flicker on the timer."""
    html = bar_html(where or "project")
    return (gr.skip(), last) if html == last else (html, html)


# ------------------------------------------------------------------ layout + wiring
def layout(ui) -> None:
    from ui import layout as L
    ui.next_md = L.html(bar_html(), elem_id="next-step")
    ui.where = gr.State("project")
    ui.next_last = gr.State("")
    ui.next_timer = gr.Timer(3.0)


def wire(ui, demo: gr.Blocks) -> None:
    out = [ui.next_md, ui.next_last]
    update = (refresh, [ui.where, ui.next_last], out)
    ui.guide_update = update  # for screens that change the project (open, create, delete)
    # remember the screen the user is on; for a stage with two screens, the one last open inside it
    ui.inner = {"setup": gr.State("project"), "check": gr.State("review")}
    for tab, key in ((ui.project_tab, "project"), (ui.settings_tab, "settings"),
                     (ui.review_tab, "review"), (ui.touchup_tab, "touchup")):
        stage = STAGE_OF[key]
        tab.select(lambda k=key: (k, k), None, [ui.where, ui.inner[stage]], show_progress="hidden").then(
            *update, show_progress="hidden")
    for tab, stage in ((ui.setup_tab, "setup"), (ui.check_tab, "check")):
        tab.select(lambda k: k, ui.inner[stage], ui.where, show_progress="hidden").then(
            *update, show_progress="hidden")
    for tab, key in ((ui.run_tab, "process"), (ui.export_tab, "deliver"), (ui.app_tab, "app")):
        tab.select(lambda k=key: k, None, ui.where, show_progress="hidden").then(*update, show_progress="hidden")
    demo.load(*update, show_progress="hidden")
    ui.next_timer.tick(*update, show_progress="hidden")
