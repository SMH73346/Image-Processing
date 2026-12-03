"""2 · Settings: steps, background, framing, format, presets, and the live before/after preview."""
import base64
import io
from dataclasses import replace
from functools import lru_cache
from pathlib import Path

import gradio as gr
from PIL import Image, ImageDraw, ImageOps

from core import delete_preset, list_presets, load_preset, save_preset, validate
from core import background, cutout
from core.housekeeping import BACKGROUNDS_DIR
from core.pipeline import process_image
from core.settings import DEFAULT_QUALITY, Settings
from core.sheets import thumbnail
from ui import h
from ui import layout as L

from services import hosting, speed

from .common import (APP, MATCH_OFF, BG_LABELS, CHECK_LABELS, EXTRA_LABELS, FMT_LABELS, MODEL_LABELS, PREVIEW_SIZE, SHAPE_LABELS, SIZES, STEP_LABELS, UserError,
                     ai_wait_text, find_source, framed_like, kb, need_project, settings_to_values, thumbs_dir,
                     validation_md, values_to_settings)


# options that only this screen shows (the shared settings <-> widgets mapping is in common.py)
SHADOW_LABELS = {"Soft": "soft", "Floating": "floating", "Reflection": "reflection"}
GRADIENT_DIR_LABELS = {"Top to bottom": "vertical", "Left to right": "horizontal", "From the centre": "radial"}
SWATCH = 96            # px, the background tiles in the Style picker


def _label(d: dict, value):
    return next((k for k, v in d.items() if v == value), next(iter(d)))


def on_settings_input(*vals):
    p = need_project()
    s = values_to_settings(p.get_settings(), *vals)
    p.set_settings(s)
    p.save()
    return validation_md(s)


def on_options_input(grad_from, grad_to, grad_dir, shadow_style):
    """The gradient colours and direction, and the shadow style."""
    p = need_project()
    s = replace(p.get_settings(), gradient_from=grad_from or "#ffffff", gradient_to=grad_to or "#ffffff",
                gradient_dir=GRADIENT_DIR_LABELS.get(grad_dir, "vertical"),
                shadow_style=SHADOW_LABELS.get(shadow_style, "soft"))
    p.set_settings(s)
    p.save()
    return validation_md(s), swatch_css(s)


def on_bg_upload(path):
    """A picture uploaded as the background: a copy is kept in the project's folder (so it survives
    reloads and works from the command line), and the background switches to it."""
    p = need_project()
    if not path:
        return gr.update(), *background_rows("image"), gr.update(), gr.update(), gr.update()
    try:
        stored = background.store_background_image(path, p.dir / BACKGROUNDS_DIR)
    except ValueError as e:
        raise UserError(str(e))
    s = replace(p.get_settings(), background="image", bg_image=str(stored))
    p.set_settings(s)
    p.save()
    return (inv_bg("image"), *background_rows("image"), str(stored), validation_md(s), swatch_css(s))


def on_bg_clear():
    p = need_project()
    s = replace(p.get_settings(), bg_image="")
    p.set_settings(s)
    p.save()
    return validation_md(s), swatch_css(s)


def inv_bg(key: str) -> str:
    return _label(BG_LABELS, key)


def background_rows(key: str) -> tuple:
    """Visibility of the colour, gradient and picture controls for a background style."""
    return (gr.update(visible=key in ("custom", "colour_sweep")), gr.update(visible=key == "gradient"),
            gr.update(visible=key == "image"))


def on_bg_input(label):
    return background_rows(BG_LABELS.get(label, ""))


def option_values(s: Settings) -> tuple:
    """This screen's own controls for a project's settings (order matches ui.option_outputs)."""
    image = s.bg_image if s.bg_image and Path(s.bg_image).is_file() else None
    return (s.gradient_from, s.gradient_to, _label(GRADIENT_DIR_LABELS, s.gradient_dir),
            _label(SHADOW_LABELS, s.shadow_style), image, *background_rows(s.background), swatch_css(s))


# ------------------------------------------------------------------ background swatches
def _uri(im: Image.Image) -> str:
    buf = io.BytesIO()
    im.convert("RGB").save(buf, "JPEG", quality=82)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def _checker(n: int = SWATCH) -> Image.Image:
    im = Image.new("RGB", (n, n), (236, 236, 236))
    d = ImageDraw.Draw(im)
    cell = n // 8
    for y in range(0, n, cell):
        for x in range((y // cell) % 2 * cell, n, cell * 2):
            d.rectangle((x, y, x + cell - 1, y + cell - 1), fill=(200, 200, 200))
    return im


def _picture_icon(n: int = SWATCH) -> Image.Image:
    """'Upload a picture' placeholder: a small landscape (hills and a sun) on light grey."""
    im = Image.new("RGB", (n, n), (226, 228, 232))
    d = ImageDraw.Draw(im)
    d.ellipse((n * 0.58, n * 0.2, n * 0.76, n * 0.38), fill=(170, 176, 186))
    d.polygon([(n * 0.12, n * 0.78), (n * 0.4, n * 0.42), (n * 0.62, n * 0.78)], fill=(150, 157, 168))
    d.polygon([(n * 0.42, n * 0.78), (n * 0.64, n * 0.54), (n * 0.88, n * 0.78)], fill=(176, 182, 192))
    return im


@lru_cache(maxsize=64)
def _swatch(style: str, colour: str = "#ffffff", gradient: tuple = background.DEFAULT_GRADIENT) -> str:
    if style == "transparent":
        return _uri(_checker())
    big = SWATCH * 4 if style in ("marble", "linen") else SWATCH   # textures: rendered larger, then shrunk
    im = background.make_background(style, big, big, colour, gradient)
    return _uri(im.resize((SWATCH, SWATCH), Image.LANCZOS))


def _image_swatch(path: str) -> str:
    try:
        with Image.open(path) as im:
            return _uri(ImageOps.fit(im.convert("RGB"), (SWATCH, SWATCH), Image.LANCZOS))
    except Exception:
        return _uri(_picture_icon())


# the Style radio as a grid of tiles (one <style> per gr.HTML: Gradio keeps only the first)
SWATCH_LAYOUT_CSS = """
#bg-style .wrap { display: grid !important; grid-template-columns: repeat(auto-fill, minmax(78px, 1fr)); gap: 8px !important; }
#bg-style .wrap > label { display: flex !important; flex-direction: column; align-items: stretch; position: relative;
  padding: 5px !important; min-height: 0 !important; margin: 0 !important; }
#bg-style .wrap > label::before { content: ""; display: block; aspect-ratio: 1; border-radius: 4px;
  background: var(--panel3) center / cover no-repeat; border: 1px solid var(--line); }
#bg-style .wrap > label > input { position: absolute; opacity: 0; width: 1px; height: 1px; pointer-events: none; }
#bg-style .wrap > label > span { margin: 5px 0 0 !important; font-size: 11px; line-height: 1.25; text-align: center; }
#bg-style .wrap > label:has(input:checked) { border-color: var(--accent) !important; box-shadow: 0 0 0 1px var(--accent); }
#bg-style .wrap > label:has(input:focus-visible) { outline: 2px solid var(--accent); outline-offset: 1px; }
.bg-upload { min-height: 0 !important; }
.swatch-css { display: none !important; }
"""


def swatch_css(s: Settings | None = None) -> str:
    """A <style> that draws each background option of the Style radio as a picture tile. The tiles
    for the custom colour, the gradient and the uploaded picture follow the current settings."""
    s = s or Settings()
    grad = (s.gradient_from, s.gradient_to, s.gradient_dir)
    rules = []
    for label, key in BG_LABELS.items():
        try:
            if key == "image":
                uri = _image_swatch(s.bg_image) if s.bg_image else _uri(_picture_icon())
            else:
                uri = _swatch(key, s.custom_color if key in ("custom", "colour_sweep") else "#ffffff",
                              grad if key == "gradient" else background.DEFAULT_GRADIENT)
        except (ValueError, OSError):
            continue
        rules.append(f'#bg-style label[data-testid="{label}-radio-label"]::before{{background-image:url({uri})}}')
    return "<style>" + SWATCH_LAYOUT_CSS + "\n".join(rules) + "</style>"




def on_format_input(fmt):
    return DEFAULT_QUALITY[FMT_LABELS[fmt]]


def apply_preset(name):
    p = need_project()
    if not name:
        raise UserError("Choose a preset.")
    s = load_preset(name)
    if not s.bg_image:                   # presets don't carry a picture: keep the project's own
        s.bg_image = p.get_settings().bg_image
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
                            f"it ({ai_wait_text(1)} on this {'server' if hosting.HOSTED else 'PC'}).", "info", "sparkle")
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


def render_preview_and_options(sample: str):
    """render_preview, plus this screen's own controls (they aren't in ui.settings_widgets), for
    after a project is opened or a preset applied."""
    s = APP.project.get_settings() if APP.project else Settings()
    return (*render_preview(sample), *option_values(s))


def preview_event_args(ui) -> tuple:
    """(fn, inputs, outputs) for refreshing the preview, to chain with .then(*…). It also brings this
    screen's own controls (gradient, shadow style, background picture) up to date."""
    return render_preview_and_options, ui.sample_dd, [ui.preview, ui.preview_note, *ui.option_outputs]


def _preview_only(ui) -> tuple:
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
                                info="Faster is roughly 2–3× quicker with slightly rougher edges. "
                                     + ("" if hosting.HOSTED else "A model that isn't on this PC yet downloads "
                                        "once (internet needed). ")
                                     + "Existing cut-outs are kept: tick 'Redo AI cut-outs' in Process to "
                                       "redo them.")
            with gr.Accordion("Background", open=True):
                ui.swatch_css = L.html(swatch_css(), elem_classes=["swatch-css"])
                ui.bg = gr.Radio(list(BG_LABELS), label="Style", elem_id="bg-style")
                defaults = Settings()
                with gr.Row(visible=False) as ui.color_row:
                    ui.color = gr.ColorPicker(label="Colour", scale=0, min_width=120, elem_classes=["swatch"])
                with gr.Row(visible=False) as ui.gradient_row:
                    ui.grad_from = gr.ColorPicker(defaults.gradient_from, label="From", scale=0, min_width=90,
                                                  elem_classes=["swatch"])
                    ui.grad_to = gr.ColorPicker(defaults.gradient_to, label="To", scale=0, min_width=90,
                                                elem_classes=["swatch"])
                    ui.grad_dir = gr.Radio(list(GRADIENT_DIR_LABELS), value=_label(GRADIENT_DIR_LABELS, "vertical"),
                                           label="Direction", scale=3)
                with gr.Column(visible=False) as ui.image_row:
                    ui.bg_upload = gr.Image(label="Background picture", type="filepath", sources=["upload"],
                                            height=180, elem_classes=["bg-upload"])
                    L.html(h.para("Fills the whole frame; the edges that don't fit are cropped evenly. "
                                  "A copy is kept with the project.", "small muted"))
                with L.pair():
                    ui.shadow = gr.Checkbox(label="Shadow", elem_classes=L.CHIP, scale=0, min_width=110)
                    ui.shadow_style = gr.Radio(list(SHADOW_LABELS), value="Soft", label="Shadow style", scale=3,
                                               info="Soft: studio shadow · Floating: drop shadow below a "
                                                    "hovering product · Reflection: glossy floor.")
                ui.strength = gr.Slider(0, 2, step=0.1, label="Shadow strength")
            with gr.Accordion("Size & framing", open=True):
                with L.pair():
                    ui.shape = gr.Radio(list(SHAPE_LABELS), label="Shape", scale=3)
                    ui.size = gr.Dropdown(SIZES, label="Output size (px, long side)", scale=2,
                                          allow_custom_value=True)
                ui.fill = gr.Slider(50, 100, step=1, label="Product size (% of the frame)")
            with gr.Accordion("Format", open=True):
                ui.fmt = gr.Radio(list(FMT_LABELS), label="Format",
                                  info="WebP is best for Shopify. AVIF is ~25% smaller. "
                                       "PNG keeps transparency losslessly.")
            with gr.Accordion("Advanced", open=False):
                ui.quality = gr.Slider(1, 100, step=1, label="Quality",
                                       info="Set to the format's recommended value when you change format.")
                ui.pattern = gr.Textbox(label="File name pattern", info="{name} = original file name",
                                        elem_classes=["mono-input"])
                ui.upscale = gr.Slider(1, 4, step=0.1, label="Maximum enlargement",
                                       info="Limits how much small products are blown up (avoids blur).")
                ui.keep_edges = gr.Checkbox(label="Keep cut-off cables at the frame edge (close-up shots)",
                                            elem_classes=L.CHIP)
                ui.extras = gr.CheckboxGroup(list(EXTRA_LABELS), label="Also save",
                                             info="Extra copies of each image, in their own sub-folder of the "
                                                  "output folder (e.g. jpg-1000). Never larger than the main output.")
                ui.check = gr.Radio(list(CHECK_LABELS), label="Check results against",
                                    info="Shown for each image in Check, and counted in Deliver. Doesn't change "
                                         "the images.")
                ui.match = gr.Dropdown([MATCH_OFF], value=MATCH_OFF, label="Match colours to", filterable=True,
                                       info="Pick a photo whose colours look right. Every photo's white balance "
                                            "and brightness is adjusted so its backdrop matches that one's: "
                                            "photos from different sessions then look like one set. Works best "
                                            "when all photos were shot on the same backdrop.")
                ui.match_strength = gr.Slider(0, 100, step=5, value=100, label="Colour match strength (%)")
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
    ui.option_widgets = [ui.grad_from, ui.grad_to, ui.grad_dir, ui.shadow_style]
    ui.option_outputs = [*ui.option_widgets, ui.bg_upload, ui.color_row, ui.gradient_row, ui.image_row,
                         ui.swatch_css]


def wire(ui) -> None:
    preview = _preview_only(ui)          # settings edits here: this screen's own controls are already right
    # save on every user change, then refresh the preview. The format radio is wired on its own
    # below (it also sets the quality), so it isn't saved twice.
    for w in ui.settings_widgets:
        if w is ui.fmt:
            continue
        event = w.release if isinstance(w, gr.Slider) else (w.blur if isinstance(w, gr.Textbox) else w.input)
        saved = event(on_settings_input, ui.settings_widgets, ui.valid_md)
        if w is ui.color:                # the Custom colour and Colour sweep tiles show the colour
            saved = saved.then(lambda: swatch_css(need_project().get_settings()), None, ui.swatch_css)
        saved.then(*preview)
    ui.bg.input(on_bg_input, ui.bg, [ui.color_row, ui.gradient_row, ui.image_row])
    for w in ui.option_widgets:
        w.input(on_options_input, ui.option_widgets, [ui.valid_md, ui.swatch_css]).then(*preview)
    ui.bg_upload.upload(on_bg_upload, ui.bg_upload,
                        [ui.bg, ui.color_row, ui.gradient_row, ui.image_row, ui.bg_upload, ui.valid_md,
                         ui.swatch_css]).then(*preview)
    ui.bg_upload.clear(on_bg_clear, None, [ui.valid_md, ui.swatch_css]).then(*preview)
    ui.fmt.input(on_format_input, ui.fmt, ui.quality).then(
        on_settings_input, ui.settings_widgets, ui.valid_md).then(*preview)
    ui.apply_btn.click(apply_preset, ui.preset_dd, [*ui.settings_widgets, ui.valid_md]).then(
        *preview_event_args(ui))
    ui.save_preset_btn.click(save_as_preset, ui.preset_name, [ui.preset_dd, ui.preset_name])
    ui.delete_preset_btn.click(remove_preset, ui.preset_dd, ui.preset_dd,
                               js="(n) => { if (!n) return n; return confirm(`Delete the preset '${n}'?`) ? n : null; }")
    ui.sample_dd.input(*preview)
    ui.refresh_prev.click(refresh_preview, ui.sample_dd, [ui.preview, ui.preview_note])

