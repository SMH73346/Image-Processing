"""6 · Export: totals, contact sheets and the CSV report."""
import csv
import time
import zipfile
from pathlib import Path

import gradio as gr

from core.checks import LABELS as CHECK_LABELS
from core.projects import Project
from core.sheets import contact_sheets
from services import hosting
from ui import h
from ui import layout as L

from .guide import empty_note
from .common import APP, UserError, kb, need_project


def done_pairs(p: Project) -> list[tuple[Path, Path, dict]]:
    status = p.load_status()
    pairs = []
    for f in p.images():
        st = status.get(f.stem)
        if st and st["ok"] and Path(st["out"]).exists():
            pairs.append((f, Path(st["out"]), st))
    return pairs


def export_stats() -> str:
    p = APP.project
    if p is None:
        return empty_note("Nothing to deliver yet: open or create a project first.", "project", "Go to Project")
    pairs = done_pairs(p)
    if not pairs:
        return empty_note("Nothing to download yet. Your finished images appear here once they're processed.",
                          "process", "Process images")
    orig = sum(f.stat().st_size for f, _, _ in pairs)
    new = sum(o.stat().st_size for _, o, _ in pairs)
    flagged = sum(1 for *_, st in pairs if st.get("review") == "needs_fix")
    change = 100 - new * 100 // max(orig, 1)
    smaller = (h.span(f"{change}% smaller", "ok-t hl") if change >= 0      # small originals can grow
               else h.span(f"{-change}% larger", "hl"))
    extras = sum(len(st.get("extras") or []) for *_, st in pairs)
    return h.card(
        h.para(f"{h.b(len(pairs))} finished image(s) · total {h.b(kb(new))} (originals {kb(orig)}, {smaller})"
               + (f" · {h.span(h.b(flagged) + ' marked as needing a fix', 'warn-t')}" if flagged else "")
               + (f" · {h.b(extras)} extra copies" if extras else ""),
               "muted big"),
        check_summary(p, pairs),
        "" if hosting.HOSTED else h.path_rows([("Output folder:", p.out_dir)]))


def check_summary(p: Project, pairs) -> str:
    """'Amazon main image: 40 pass · 2 fail · 3 not checked with this rule yet'."""
    profile = p.get_settings().check
    if not profile:
        return ""
    results = [st.get("check") for *_, st in pairs]
    current = [r for r in results if r and r.get("profile") == profile]
    failing = sum(1 for r in current if r["problems"])
    unchecked = len(pairs) - len(current)
    line = (f"{h.esc(CHECK_LABELS.get(profile, profile))}: {h.span(h.b(len(current) - failing) + ' pass', 'ok-t')}"
            + (f" · {h.span(h.b(failing) + ' fail', 'warn-t')}" if failing else "")
            + (f" · {unchecked} not checked with this rule yet (run them again, or see each one in Check)"
               if unchecked else ""))
    return h.para(line, "small")


def export_zip(only_approved: bool = False) -> str:
    """All finished images (or only the approved ones) in one ZIP to download, so the results can be
    taken from any browser, not only through Explorer on this PC. The previous ZIP is replaced."""
    p = need_project()
    pairs = done_pairs(p)
    if only_approved:
        pairs = [x for x in pairs if x[2].get("review") == "approved"]
    if not pairs:
        raise UserError("No approved images yet." if only_approved else "No processed images yet.")
    exports = p.dir / "exports"
    exports.mkdir(parents=True, exist_ok=True)
    for old in exports.glob("*.zip"):
        old.unlink(missing_ok=True)
    name = f"{p.slug}-{'approved-' if only_approved else ''}{time.strftime('%Y%m%d-%H%M')}.zip"
    path = exports / name
    # images are already compressed: store them as they are (fast, and no bigger)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_STORED) as z:
        for _, out, st in pairs:
            z.write(out, out.name)
            for extra in st.get("extras") or []:          # extra copies keep their sub-folder
                extra = Path(extra)
                if extra.exists():
                    z.write(extra, f"{extra.parent.name}/{extra.name}")
    gr.Info(f"ZIP ready: {len(pairs)} image(s), {kb(path.stat().st_size)}.")
    return str(path)


def make_sheets():
    p = need_project()
    pairs = [(f, o) for f, o, _ in done_pairs(p)]
    if not pairs:
        raise UserError("No processed images yet.")
    sheets = contact_sheets(pairs, p.dir / "review")
    gr.Info(f"{len(sheets)} contact sheet(s) created.")
    return [str(x) for x in sheets]


def export_csv():
    p = need_project()
    status = p.load_status()
    path = p.dir / "report.csv"
    with path.open("w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(["name", "original file", "original KB", "output file", "output KB", "status", "review", "message",
                    "check", "extra outputs"])
        for f in p.images():
            st = status.get(f.stem, {})
            out = Path(st["out"]) if st.get("out") else None
            w.writerow([f.stem, f.name, f.stat().st_size // 1024,
                        out.name if out and out.exists() else "",
                        out.stat().st_size // 1024 if out and out.exists() else "",
                        "done" if st.get("ok") else ("failed" if st else "not processed"),
                        st.get("review", ""), st.get("message", "") if not st.get("ok") else "",
                        "; ".join((st.get("check") or {}).get("problems") or []) or
                        ("pass" if st.get("check") else ""),
                        "; ".join(Path(x).parent.name + "/" + Path(x).name for x in st.get("extras") or [])])
    gr.Info("Report saved.")
    return str(path)


# ------------------------------------------------------------------ layout + wiring
def layout(ui) -> None:
    from .project import open_folder
    ui.export_md = L.html()
    with L.actions():
        ui.zip_btn = L.button("Download as ZIP", icon="download", variant="primary")
        L.button("Open output folder", icon="folder", visible=not hosting.HOSTED).click(
            lambda: open_folder("output"))
        ui.sheets_btn = L.button("Create before/after sheets", icon="compare")
        ui.csv_btn = L.button("Export CSV report", icon="table")
        L.button("Open sheets folder", icon="folder", visible=not hosting.HOSTED).click(
            lambda: open_folder("sheets"))
    ui.zip_approved = gr.Checkbox(label="ZIP only the approved images", value=False, elem_classes=L.PLAIN_CHIP)
    with gr.Row():
        ui.zip_file = gr.File(label="Download", interactive=False, height=130, elem_classes=[*L.WELL, "file"])
        ui.csv_file = gr.File(label="Report", interactive=False, height=130, elem_classes=[*L.WELL, "file"])
    ui.sheets_gallery = gr.Gallery(label="Before/after sheets", columns=2, height=520,
                                   object_fit="contain", elem_classes=L.WELL)


def wire(ui) -> None:
    ui.export_tab.select(export_stats, None, ui.export_md)
    ui.zip_btn.click(export_zip, ui.zip_approved, ui.zip_file)
    ui.sheets_btn.click(make_sheets, None, ui.sheets_gallery)
    ui.csv_btn.click(export_csv, None, ui.csv_file)
