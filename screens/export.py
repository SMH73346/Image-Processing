"""6 · Export: totals, contact sheets and the CSV report."""
import csv
import time
import zipfile
from pathlib import Path

import gradio as gr

from core.projects import Project
from core.sheets import contact_sheets
from ui import h
from ui import layout as L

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
        return h.note("Open a project first.")
    pairs = done_pairs(p)
    if not pairs:
        return h.note("No processed images yet. Run the batch first (2 · Process).")
    orig = sum(f.stat().st_size for f, _, _ in pairs)
    new = sum(o.stat().st_size for _, o, _ in pairs)
    flagged = sum(1 for *_, st in pairs if st.get("review") == "needs_fix")
    smaller = h.span(f"{100 - new * 100 // max(orig, 1)}% smaller", "ok-t hl")
    return h.card(
        h.para(f"{h.b(len(pairs))} finished image(s) · total {h.b(kb(new))} (originals {kb(orig)}, {smaller})"
               + (f" · {h.span(h.b(flagged) + ' marked as needing a fix', 'warn-t')}" if flagged else ""),
               "muted big"),
        h.path_rows([("Output folder:", p.out_dir)]))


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
        for _, out, _ in pairs:
            z.write(out, out.name)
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
        w.writerow(["name", "original file", "original KB", "output file", "output KB", "status", "review", "message"])
        for f in p.images():
            st = status.get(f.stem, {})
            out = Path(st["out"]) if st.get("out") else None
            w.writerow([f.stem, f.name, f.stat().st_size // 1024,
                        out.name if out and out.exists() else "",
                        out.stat().st_size // 1024 if out and out.exists() else "",
                        "done" if st.get("ok") else ("failed" if st else "not processed"),
                        st.get("review", ""), st.get("message", "") if not st.get("ok") else ""])
    gr.Info("Report saved.")
    return str(path)


# ------------------------------------------------------------------ layout + wiring
def layout(ui) -> None:
    from .project import open_folder
    ui.export_md = L.html()
    with L.actions():
        ui.zip_btn = L.button("Download as ZIP", icon="download", variant="primary")
        L.button("Open output folder", icon="folder").click(lambda: open_folder("output"))
        ui.sheets_btn = L.button("Create before/after sheets", icon="compare")
        ui.csv_btn = L.button("Export CSV report", icon="table")
        L.button("Open sheets folder", icon="folder").click(lambda: open_folder("sheets"))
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
