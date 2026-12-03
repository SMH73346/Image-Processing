"""2 · Settings: steps, background, framing, format, presets, and the live before/after preview."""
from dataclasses import replace

import gradio as gr

from core import delete_preset, list_presets, load_preset, save_preset, validate
from core import cutout
from core.pipeline import process_image
from core.settings import DEFAULT_QUALITY
from core.sheets import thumbnail
from ui import h
from ui import layout as L

from services import speed

from .common import (APP, MATCH_OFF, BG_LABELS, CHECK_LABELS, EXTRA_LABELS, FMT_LABELS, MODEL_LABELS, PREVIEW_SIZE, SHAPE_LABELS, SIZES, STEP_LABELS, UserError,
                     ai_wait_text, find_source, framed_like, kb, need_project, settings_to_values, thumbs_dir,
                     validation_md, values_to_settings)


def on_settings_input(*vals):
    p = need_project()
    s = values_to_settings(p.get_settings(), *vals)
    p.set_settings(s)
    p.save()
    return validation_md(s)


def on_format_input(fmt):
    return DEFAULT_QUALITY[FMT_LABELS[fmt]]


def apply_preset(name):
    p = need_project()
    if not name:
        raise UserError("Choose a preset.")
    s = load_preset(name)
    p.preset = name
    p.set_settings(s)
    p.save()
    return (*settings_to_values(s), validation_md(s))


def save_as_preset(name):
    p = need_project()
    name = (name or "").strip()
    if not name:
        raise UserError("Type a name for the preset.")
    try:
        save_preset(name, p.get_settings())
    except ValueError as e:
        raise UserError(str(e))
    p.preset = name
    p.save()
    gr.Info(f"Preset '{name}' saved.")
    return gr.update(choices=list_presets(), value=name), ""


def remove_preset(name):
    if not name:
        raise UserError("Choose the preset to delete.")
    try:
        delete_preset(name)
    except (ValueError, KeyError) as e:
        raise UserError(str(e).strip("'\""))
    gr.Info(f"Preset '{name}' deleted.")
    return gr.update(choices=list_presets(), value=None)


def render_preview(sample: str, allow_ai: bool = False):
    """Automatic previews never start the slow AI cut-out; the Refresh button may (allow_ai)."""
    if APP.project is None:          # e.g. the first start, before any project exists: nothing to show
        return None, h.para("Open or create a project (Setup → Project) to see a preview.", "small muted")
    p = APP.project
    if not sample:
        return None, h.para("Choose a sample image.", "small muted")
    s = p.get_settings()
    errors, _ = validate(s)
    if errors:
        return gr.update(), h.msg("Fix the settings on the left to see a preview.", "warn")
    src = find_source(p, sample)
    if src is None:
        return None, h.msg(f"Sample not found: {h.esc(sample)}", "warn")
    ps = replace(s, size=min(s.size, PREVIEW_SIZE), name_pattern="{name}")
    ai = s.has("remove_bg") and not cutout.is_cached(src, p.cache_dir)
    if ai and not allow_ai:
        return None, h.note("This image hasn't been cut out yet. Click <b>Refresh preview</b> to run the AI on "
                            f"it ({ai_wait_text(1)} on this PC).", "info", "sparkle")
    r = process_image(src, ps, p.cache_dir, p.dir / "_preview")
    if r.used_ai:
        speed.record_ai(r.seconds, s.model)
    if not r.ok:
        return gr.update(), h.msg(f"Preview failed: {h.esc(r.message)}", "err")
    after = thumbnail(r.out, p.dir / "_preview" / "_display", PREVIEW_SIZE)
    before = framed_like(thumbnail(src, thumbs_dir(p), PREVIEW_SIZE), after)
    note = (f"Preview {ps.size}px (final {s.size}px) · {s.format.upper()} · "
            f"{kb(r.out.stat().st_size)} at preview size · {r.seconds:.1f}s"
            + (" · includes the one-time AI cut-out for this image" if ai else ""))
    return (str(before), str(after)), h.para(note, "small muted")


def refresh_preview(sample: str):
    """The Refresh button: like render_preview, but it may run the AI, and says so while it works."""
    p = need_project()
    src = find_source(p, sample)
    s = p.get_settings()
    if src is not None and s.has("remove_bg") and not cutout.is_cached(src, p.cache_dir) and not validate(s)[0]:
        yield gr.update(), h.busy(f"Cutting out <b>{h.esc(sample)}</b> with the AI ({ai_wait_text(1)})…")
    yield render_preview(sample, allow_ai=True)


def preview_event_args(ui) -> tuple:
    """(fn, inputs, outputs) for refreshing the preview, to chain with .then(*…)."""
    return render_preview, ui.sample_dd, [ui.preview, ui.preview_note]


# ------------------------------------------------------------------ layout + wiring
def layout(ui) -> None:
    with gr.Row():
        with L.side_panel(scale=2, min_width=420):
            with L.pair():
                ui.preset_dd = gr.Dropdown(list_presets(), label="Preset", scale=3)
                ui.apply_btn = L.button("Apply preset", scale=0)
                ui.delete_preset_btn = L.button("Delete", icon="trash", variant="stop", scale=0)
            with L.pair():
                ui.preset_name = gr.Textbox(placeholder="New preset name", show_label=False, scale=3)
                ui.save_preset_btn = L.button("Save as preset", scale=0)
            ui.steps = gr.CheckboxGroup(list(STEP_LABELS), label="Steps",
                                        info="Remove background uses the AI: the slow step, run once per image and "
                                             "then cached. Everything else takes about 2 s.")
            ui.fine_edges = gr.Checkbox(label="Fine edges (hair, fur, fringes, soft edges)", elem_classes=L.CHIP,
                                        info="Lets the photo steer the cut-out's edge. Works on existing "
                                             "cut-outs too; adds well under a second per image.")
            ui.model = gr.Radio(list(MODEL_LABELS), label="AI model",
                                info="Faster is roughly 2–3× quicker with slightly rougher edges. A model "
                                     "that isn't on this PC yet downloads once (internet needed). Existing "
                                     "cut-outs are kept: tick 'Redo AI cut-outs' in Process to redo them.")
            with gr.Accordion("Background", open=True):
                ui.bg = gr.Radio(list(BG_LABELS), label="Style")
                with L.pair():
                    ui.color = gr.ColorPicker(label="Custom colour", scale=0, min_width=120,
                                              elem_classes=["swatch"])
                    ui.shadow = gr.Checkbox(label="Soft shadow under the product", elem_classes=L.CHIP)
                ui.strength = gr.Slider(0, 2, step=0.1, label="Shadow strength")
            with gr.Accordion("Colour match", open=False):
                ui.match = gr.Dropdown([MATCH_OFF], value=MATCH_OFF, label="Match colours to", filterable=True,
                                       info="Pick a photo whose colours look right. Every photo's white balance "
                                            "and brightness is adjusted so its backdrop matches that one's: "
                                            "photos from different sessions then look like one set. Works best "
                                            "when all photos were shot on the same backdrop.")
                ui.match_strength = gr.Slider(0, 100, step=5, value=100, label="Strength (%)")
            with gr.Accordion("Size & framing", open=True):
                with L.pair():
                    ui.shape = gr.Radio(list(SHAPE_LABELS), label="Shape", scale=3)
                    ui.size = gr.Dropdown(SIZES, label="Output size (px, long side)", scale=2,
                                          allow_custom_value=True)
                ui.fill = gr.Slider(50, 100, step=1, label="Product size (% of the frame)")
                ui.upscale = gr.Slider(1, 4, step=0.1, label="Maximum enlargement",
                                       info="Limits how much small products are blown up (avoids blur).")
                ui.keep_edges = gr.Checkbox(label="Keep cut-off cables at the frame edge (close-up shots)",
                                            elem_classes=L.CHIP)
            with gr.Accordion("Format & quality", open=True):
                ui.fmt = gr.Radio(list(FMT_LABELS), label="Format",
                                  info="WebP is best for Shopify. AVIF is ~25% smaller. "
                                       "PNG keeps transparency losslessly.")
                ui.quality = gr.Slider(1, 100, step=1, label="Quality")
                ui.pattern = gr.Textbox(label="File name pattern", info="{name} = original file name",
                                        elem_classes=["mono-input"])
                ui.extras = gr.CheckboxGroup(list(EXTRA_LABELS), label="Also save",
                                             info="Extra copies of each image, in their own sub-folder of the "
                                                  "output folder (e.g. jpg-1000). Never larger than the main output.")
                ui.check = gr.Radio(list(CHECK_LABELS), label="Check results against",
                                    info="Shown for each image in Check, and counted in Deliver. Doesn't change "
                                         "the images.")
            ui.valid_md = L.html()
        with L.column(scale=3):
            with L.pair():
                ui.sample_dd = gr.Dropdown(label="Preview image", scale=4, filterable=True)
                ui.refresh_prev = L.button("Refresh preview", icon="refresh", scale=0)
            ui.preview = gr.ImageSlider(label="Before / after (drag the handle)", type="filepath",
                                        height=680, interactive=False, elem_classes=L.WELL)
            ui.preview_note = L.html()
    ui.settings_widgets = [ui.steps, ui.bg, ui.color, ui.shadow, ui.strength, ui.shape, ui.size, ui.fill,
                           ui.upscale, ui.keep_edges, ui.fmt, ui.quality, ui.pattern, ui.model, ui.extras,
                           ui.check, ui.match, ui.match_strength, ui.fine_edges]


def wire(ui) -> None:
    preview = preview_event_args(ui)
    # save on every user change, then refresh the preview. The format radio is wired on its own
    # below (it also sets the quality), so it isn't saved twice.
    for w in ui.settings_widgets:
        if w is ui.fmt:
            continue
        event = w.release if isinstance(w, gr.Slider) else (w.blur if isinstance(w, gr.Textbox) else w.input)
        event(on_settings_input, ui.settings_widgets, ui.valid_md).then(*preview)
    ui.fmt.input(on_format_input, ui.fmt, ui.quality).then(
        on_settings_input, ui.settings_widgets, ui.valid_md).then(*preview)
    ui.apply_btn.click(apply_preset, ui.preset_dd, [*ui.settings_widgets, ui.valid_md]).then(*preview)
    ui.save_preset_btn.click(save_as_preset, ui.preset_name, [ui.preset_dd, ui.preset_name])
    ui.delete_preset_btn.click(remove_preset, ui.preset_dd, ui.preset_dd,
                               js="(n) => { if (!n) return n; return confirm(`Delete the preset '${n}'?`) ? n : null; }")
    ui.sample_dd.input(*preview)
    ui.refresh_prev.click(refresh_preview, ui.sample_dd, [ui.preview, ui.preview_note])

