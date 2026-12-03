"""All tunable options in one place. A Settings object fully describes how a batch is processed."""
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

# The five pipeline steps, in run order.
STEPS = {
    "remove_bg": "Remove background",
    "cleanup": "Clean up",
    "background": "New background",
    "framing": "Resize / frame",
    "export": "Convert / compress",
}

BACKGROUNDS = ("grey", "band", "band_light", "light", "floor", "floor_deep", "solid_grey", "white", "transparent", "custom",
               # added in v2.1: generated scenes, a two-colour gradient and the user's own image
               "beige", "pastel_pink", "pastel_blue", "pastel_mint", "colour_sweep", "dark", "marble", "linen",
               "gradient", "image")
SHADOW_STYLES = ("soft", "floating", "reflection")
GRADIENT_DIRS = ("vertical", "horizontal", "radial")
FORMATS = ("webp", "avif", "jpg", "png")
SHAPES = ("square", "original", "4:5", "3:4", "2:3", "4:3", "16:9")
# Recommended quality per format. The scales differ: AVIF 60 is about the visual quality of WebP 85
# at ~25% smaller files. PNG is lossless, so quality doesn't apply.
DEFAULT_QUALITY = {"webp": 85, "avif": 60, "jpg": 90, "png": 100}

# field: (min, max, type, label shown to the user)
LIMITS = {
    "seg_max": (256, 10000, int, "Cut-out resolution"),
    "min_part": (0, 1, float, "Smallest kept piece"),
    "dark_bg_threshold": (0, 255, int, "Dark backdrop threshold"),
    "shadow_strength": (0, 3, float, "Shadow strength"),
    "size": (16, 10000, int, "Output size"),
    "fill": (0.1, 1, float, "Product size"),
    "center_y": (0, 1, float, "Vertical position"),
    "max_upscale": (1, 10, float, "Maximum enlargement"),
    "edge_tol": (0, 0.1, float, "Edge tolerance"),
    "quality": (1, 100, int, "Quality"),
    "match_strength": (0, 1, float, "Colour match strength"),
}


EXTRA_LIMIT = 4


def parse_extra(spec: str) -> tuple[str, int]:
    """'jpg:1000' -> ('jpg', 1000). Raises ValueError for anything else."""
    fmt, _, size = str(spec).strip().lower().partition(":")
    if fmt not in FORMATS or not size.isdigit():
        raise ValueError(spec)
    return fmt, int(size)


def extra_folder(spec: str) -> str:
    """The sub-folder an extra output goes to: 'jpg:1000' -> 'jpg-1000', 'png:0' -> 'png-full'."""
    fmt, size = parse_extra(spec)
    return f"{fmt}-{size or 'full'}"


def extras_errors(extras, size) -> list[str]:
    if not isinstance(extras, list):
        return ["Extra outputs must be a list."]
    errors, seen = [], set()
    for spec in extras:
        try:
            fmt, px = parse_extra(spec)
        except ValueError:
            errors.append(f"Extra output '{spec}' must look like jpg:1000 (format:size, 0 = full size).")
            continue
        if px and not 16 <= px <= (size if isinstance(size, int) else 10000):
            errors.append(f"Extra output '{spec}' can't be larger than the main output ({size} px).")
        if extra_folder(spec) in seen:
            errors.append(f"Extra output '{spec}' is listed twice.")
        seen.add(extra_folder(spec))
    if len(extras) > EXTRA_LIMIT:
        errors.append(f"At most {EXTRA_LIMIT} extra outputs.")
    return errors


def is_colour(value) -> bool:
    from PIL import ImageColor
    try:
        ImageColor.getrgb(str(value))
        return isinstance(value, str)
    except ValueError:
        return False


@dataclass
class Settings:
    steps: list = field(default_factory=lambda: list(STEPS))

    # 1. remove background
    model: str = "birefnet-general"
    seg_max: int = 3000            # downscale huge originals to this longest side before cutting out

    # 2. clean up
    min_part: float = 0.03         # detached mask pieces smaller than this fraction of the largest are removed
    dark_bg_threshold: int = 150   # originals with a background darker than this get reflection/fringe cleanup

    # 3. background
    background: str = "grey"       # one of BACKGROUNDS
    custom_color: str = "#ffffff"  # for 'custom' (flat) and 'colour_sweep'
    shadow: bool = True
    shadow_strength: float = 1.0   # 1.0 = default soft studio shadow

    # 4. resize / frame
    size: int = 2048               # long side of the output, in pixels
    shape: str = "square"          # square | original | 4:5 | 3:4 | 2:3 | 16:9 (see framing.RATIOS)
    fill: float = 0.84             # product occupies at most this fraction of the canvas
    center_y: float = 0.52         # vertical centre of a free-standing product (0 = top, 1 = bottom)
    max_upscale: float = 2.5       # never enlarge the product more than this
    keep_edges: bool = True        # products cut off by the photo edge stay flush with the canvas edge
    edge_tol: float = 0.006        # within this fraction of the photo edge counts as "cut off"
    pad_color: str = "#ffffff"     # padding colour when framing an image without a cut-out

    # 5. convert / compress
    format: str = "webp"           # webp | avif | jpg | png
    quality: int = 85
    name_pattern: str = "{name}"   # {name} = original file name without extension
    # extra copies of each result, "format:size" (size 0 = the main output's size), saved in a
    # sub-folder of the output folder named after them, e.g. "jpg-1000"
    extras: list = field(default_factory=list)

    # 2b. fine edges: refine the cut-out's edge along hair, fur and soft edges (see core/edges.py)
    fine_edges: bool = False

    # colour consistency: match every photo's white balance and brightness to this reference photo
    match_reference: str = ""      # full path of the reference photo ("" = off)
    match_strength: float = 1.0    # 0..1: how much of the correction to apply

    # more background and shadow options (v2.1); the defaults leave older settings files unchanged
    shadow_style: str = "soft"           # soft | floating | reflection (only used when shadow is on)
    gradient_from: str = "#f4efe8"       # background 'gradient': first colour (top / left / centre)
    gradient_to: str = "#cdd6dd"         # ... and second colour (bottom / right / edges)
    gradient_dir: str = "vertical"       # vertical | horizontal | radial
    bg_image: str = ""                   # background 'image': full path of the picture (cover-fitted)

    # checks (they don't change the output)
    check: str = ""                # marketplace rules to check results against: "" | amazon | shopify

    def field_errors(self) -> list[str]:
        """Every field checked against its type and allowed range (the one schema the GUI, the
        command line and saved presets all go through). Plain-language messages; [] when fine."""
        errors = []
        for name, (lo, hi, kind, label) in LIMITS.items():
            v = getattr(self, name)
            if isinstance(v, bool) or not isinstance(v, (int, float)) or (kind is int and v != int(v)):
                errors.append(f"{label} must be a {'whole ' if kind is int else ''}number.")
            elif not lo <= v <= hi:
                errors.append(f"{label} must be between {lo:g} and {hi:g} (it is {v:g}).")
        for name, allowed, label in (("background", BACKGROUNDS, "Background"), ("format", FORMATS, "Format"),
                                     ("shape", SHAPES, "Shape"), ("shadow_style", SHADOW_STYLES, "Shadow style"),
                                     ("gradient_dir", GRADIENT_DIRS, "Gradient direction")):
            if getattr(self, name) not in allowed:
                errors.append(f"{label} '{getattr(self, name)}' is not one of: {', '.join(allowed)}.")
        for name, label in (("custom_color", "Custom colour"), ("pad_color", "Padding colour"),
                            ("gradient_from", "Gradient colour 1"), ("gradient_to", "Gradient colour 2")):
            if not is_colour(getattr(self, name)):
                errors.append(f"{label} '{getattr(self, name)}' is not a colour (use e.g. #f2f2f2).")
        from .cutout import MODELS
        if self.model not in MODELS:
            errors.append(f"AI model '{self.model}' is not one of: {', '.join(MODELS)}.")
        for name in ("shadow", "keep_edges", "fine_edges"):
            if not isinstance(getattr(self, name), bool):
                errors.append(f"'{name}' must be on or off.")
        from .checks import PROFILES
        if self.check not in ("", *PROFILES):
            errors.append(f"Check '{self.check}' is not one of: {', '.join(PROFILES)}.")
        errors += extras_errors(self.extras, self.size)
        if self.background == "image" and not (self.bg_image and Path(self.bg_image).is_file()):
            errors.append(f"The background image isn't there: {self.bg_image}" if self.bg_image
                          else "Choose a background image (upload one), or pick another background.")
        if self.match_reference and not Path(self.match_reference).exists():
            errors.append(f"The colour reference photo isn't there: {self.match_reference}")
        if not isinstance(self.steps, list):
            errors.append("Steps must be a list.")
        return errors

    def has(self, step: str) -> bool:
        return step in self.steps

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "Settings":
        known = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in data.items() if k in known})
