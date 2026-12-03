"""What every screen shares: the open project, user-facing errors, labels, small formatters and the
settings <-> widget mapping."""
import os
from dataclasses import replace
from pathlib import Path

import gradio as gr

from core import STEPS, validate
from core import cutout
from core.projects import Project
from core.settings import Settings
from services import hosting
from ui import h

ROOT = Path(__file__).resolve().parent.parent
PREVIEW_SIZE = 1024

# labels shown in the UI <-> values used by core
STEP_LABELS = {f"{i}. {label}": key for i, (key, label) in enumerate(STEPS.items(), 1)}
BG_LABELS = {"Studio grey": "grey", "Studio band": "band", "Studio band 2": "band_light",
             "Light grey": "light", "Dark floor": "floor", "Deep floor": "floor_deep", "Solid grey": "solid_grey",
             "White": "white", "Warm beige": "beige", "Pastel pink": "pastel_pink", "Pastel blue": "pastel_blue",
             "Pastel mint": "pastel_mint", "Dark studio": "dark", "Marble": "marble", "Linen": "linen",
             "Colour sweep": "colour_sweep", "Custom colour": "custom", "Gradient": "gradient",
             "Your image": "image", "Transparent": "transparent"}
SHAPE_LABELS = {"Square": "square", "4:5": "4:5", "3:4": "3:4", "2:3": "2:3", "4:3": "4:3", "16:9": "16:9",
                "Original shape": "original"}
FMT_LABELS = {"WebP": "webp", "AVIF": "avif", "JPG": "jpg", "PNG": "png"}
SIZES = [1024, 1600, 2048, 2560, 3000]
MODEL_LABELS = {label: key for key, label in cutout.MODELS.items()}
EXTRA_LABELS = {"JPG 1000 px (marketplaces)": "jpg:1000", "JPG 2000 px": "jpg:2000",
                "WebP 1024 px (fast web)": "webp:1024", "JPG 1080 px (social)": "jpg:1080",
                "PNG full size": "png:0"}
CHECK_LABELS = {label: key for key, label in __import__("core.checks", fromlist=["LABELS"]).LABELS.items()}


def UserError(message: str) -> gr.Error:  # noqa: N802
    """An expected message for the user (e.g. 'Nothing to undo'): shown in the app,
    without a Python traceback in the console window."""
    return gr.Error(message, print_exception=False)


def inv(d: dict) -> dict:
    return {v: k for k, v in d.items()}


class AppState:
    """The project open in the app. (A run's state lives in services.jobs, not here.) In the hosted
    demo every visitor has their own open project."""
    _project: Project | None = None

    @property
    def project(self) -> Project | None:
        return hosting.get_open() if hosting.HOSTED else self._project

    @project.setter
    def project(self, p: Project | None) -> None:
        if hosting.HOSTED:
            hosting.set_open(p)
        else:
            self._project = p


APP = AppState()


def need_project() -> Project:
    if APP.project is None:
        raise UserError("Open or create a project first (Setup → Project).")
    return APP.project


def find_source(p: Project, stem: str | None) -> Path | None:
    """The source photo with this base name, or None."""
    return next(iter(p.images([stem])), None) if stem else None


def current_model() -> str:
    return APP.project.get_settings().model if APP.project else cutout.DEFAULT_MODEL


def ai_wait_text(n_images: int = 1, model: str | None = None) -> str:
    """'about 1:10' for n AI cut-outs (plus the model load if it isn't in memory yet), measured on this PC."""
    from services import speed
    model = model or current_model()
    sec = n_images * speed.ai_seconds(model) + (0 if cutout.model_loaded(model) else speed.model_load_seconds(model))
    return f"about {fmt_time(sec)}"


def thumbs_dir(p: Project) -> Path:
    return p.dir / "_thumbs"


def fmt_time(sec: float) -> str:
    sec = int(sec)
    return f"{sec // 3600}:{sec % 3600 // 60:02d}:{sec % 60:02d}" if sec >= 3600 else f"{sec // 60}:{sec % 60:02d}"


def kb(n: int) -> str:
    return f"{n / 1024 / 1024:.1f} MB" if n >= 1024 * 1024 else f"{n // 1024} KB"


def image_dims(path: Path) -> str:
    """'W×H', or '?' when the file can't be read (it never stops the page)."""
    from PIL import Image
    try:
        with Image.open(path) as im:
            return f"{im.width}×{im.height}"
    except Exception:
        return "?"


def framed_like(before: Path, after: Path) -> Path:
    """Fit the original into the result's frame (on a neutral backing) so the before/after
    slider lines up even when the shapes differ."""
    from PIL import Image, ImageOps
    with Image.open(after) as a_im:
        size = a_im.size
    with Image.open(before) as b_im:
        b = ImageOps.contain(b_im.convert("RGB"), size)
    canvas = Image.new("RGB", size, (38, 38, 38))
    canvas.paste(b, ((size[0] - b.width) // 2, (size[1] - b.height) // 2))
    dst = after.parent / f"{before.stem}.before.jpg"
    canvas.save(dst, quality=88)
    return dst


# ------------------------------------------------------------------ header
def header_html() -> str:
    p = APP.project
    m = current_model()
    if cutout.model_loaded(m):
        model = ("ok", "AI model ready")
    elif cutout.model_on_disk(m):
        model = ("warn", "AI model on disk · loads on first use")
    else:
        model = ("err", "AI model not downloaded · needs internet once")
    where = (("info", f"Online demo · your files are deleted after {hosting.KEEP_HOURS} h") if hosting.HOSTED
             else ("ok", "Offline"))
    return h.header(p.name if p else None, [where, model])


# ------------------------------------------------------------------ settings <-> widgets
def settings_to_values(s: Settings) -> list:
    return [
        [lbl for lbl, key in STEP_LABELS.items() if key in s.steps],
        inv(BG_LABELS)[s.background], s.custom_color, s.shadow, s.shadow_strength,
        inv(SHAPE_LABELS)[s.shape], s.size, round(s.fill * 100), s.max_upscale, s.keep_edges,
        inv(FMT_LABELS)[s.format], s.quality, s.name_pattern,
        inv(MODEL_LABELS).get(s.model, s.model),
        [lbl for lbl, spec in EXTRA_LABELS.items() if spec in s.extras],
        inv(CHECK_LABELS).get(s.check, "No check"),
        match_choice(s), round(s.match_strength * 100), s.fine_edges,
    ]


MATCH_OFF = "Off"


def match_choice(s: Settings):
    """The colour-reference dropdown: Off, or one of the open project's photos."""
    stems = [f.stem for f in APP.project.images()] if APP.project else []
    value = Path(s.match_reference).stem if s.match_reference else MATCH_OFF
    return gr.update(choices=[MATCH_OFF, *stems], value=value if value in stems else MATCH_OFF)


def _whole_number(value, label: str) -> int:
    try:
        f = float(str(value).strip())
        if f != int(f):
            raise ValueError
        return int(f)
    except (TypeError, ValueError):
        raise UserError(f"{label} must be a whole number, for example 2048. Settings not saved.")


def values_to_settings(base: Settings, steps, bg, color, shadow, strength, shape, size, fill,
                       upscale, keep_edges, fmt, quality, pattern, model=None, extras=None,
                       check=None, match=None, match_strength=None, fine_edges=None) -> Settings:
    """The widgets' values as Settings. Typed-in values that aren't numbers are refused with a
    message (the schema in core.settings then checks ranges)."""
    return replace(
        base,
        steps=[key for lbl, key in STEP_LABELS.items() if lbl in (steps or [])],
        background=BG_LABELS[bg], custom_color=color or "#ffffff", shadow=bool(shadow),
        shadow_strength=float(strength), shape=SHAPE_LABELS[shape],
        size=_whole_number(size, "Output size"), fill=float(fill) / 100,
        max_upscale=float(upscale), keep_edges=bool(keep_edges), format=FMT_LABELS[fmt],
        quality=_whole_number(quality, "Quality"), name_pattern=(pattern or "{name}").strip() or "{name}",
        model=MODEL_LABELS.get(model, base.model),
        # extras offered as tick boxes, plus any others set from the command line or a preset
        extras=[EXTRA_LABELS[x] for x in (extras or [])]
               + [e for e in base.extras if e not in EXTRA_LABELS.values()],
        check=CHECK_LABELS.get(check, base.check) if check is not None else base.check,
        match_reference=_match_path(match, base),
        match_strength=float(match_strength) / 100 if match_strength is not None else base.match_strength,
        fine_edges=bool(fine_edges) if fine_edges is not None else base.fine_edges,
    )


def _match_path(choice, base: Settings) -> str:
    if isinstance(choice, dict):          # a dropdown update (settings_to_values) rather than a value
        choice = choice.get("value")
    if choice is None:
        return base.match_reference
    if choice == MATCH_OFF or APP.project is None:
        return ""
    src = find_source(APP.project, choice)
    return str(src) if src else ""


def issues_html(s: Settings) -> str:
    """Validation errors and warnings as notes ('' when there are none)."""
    errors, warnings = validate(s)
    return h.join(*[h.msg(h.esc(e), "err") for e in errors], *[h.msg(h.esc(w), "warn") for w in warnings])


def validation_md(s: Settings) -> str:
    return issues_html(s) or h.msg("Settings saved")
