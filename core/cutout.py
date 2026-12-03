"""Step 1: AI background removal (rembg + BiRefNet). The model is loaded once and reused."""
import os
from pathlib import Path

from PIL import Image

from . import color

_sessions = {}

# the cut-out models offered: name -> what the user sees
MODELS = {
    "birefnet-general": "Best quality (BiRefNet)",
    "birefnet-general-lite": "Faster (BiRefNet lite)",
}
DEFAULT_MODEL = "birefnet-general"


def model_file(model: str = DEFAULT_MODEL) -> Path:
    """Where rembg keeps a model (the portable package points REMBG_HOME at its own folder)."""
    home = Path(os.environ.get("REMBG_HOME", Path.home() / ".rembg"))
    return home / "models" / model / f"{model}.onnx"


def model_on_disk(model: str = DEFAULT_MODEL) -> bool:
    return model_file(model).exists()


def load_model(model: str = "birefnet-general"):
    """Load (and on first use download, ~1 GB) the segmentation model. Safe to call repeatedly."""
    if model not in _sessions:
        from rembg import new_session
        _sessions[model] = new_session(model)
    return _sessions[model]


def model_loaded(model: str = "birefnet-general") -> bool:
    return model in _sessions


def open_rgb(path: Path) -> Image.Image:
    """The photo upright, as 8-bit sRGB (colour profile and 16-bit handled, see core/color.py)."""
    return color.open_image(path)


def cut_out(src: Path, model: str = "birefnet-general", seg_max: int = 3000) -> Image.Image:
    """Return the source image as RGBA with the AI mask as its alpha channel."""
    import warnings

    import numpy as np
    from rembg import remove

    img = open_rgb(src)
    if max(img.size) > seg_max:
        img.thumbnail((seg_max, seg_max), Image.LANCZOS)
    # the model's sigmoid overflows harmlessly on very confident pixels (result is exactly 0 or 1)
    with warnings.catch_warnings(), np.errstate(over="ignore"):
        warnings.filterwarnings("ignore", message="overflow encountered", category=RuntimeWarning)
        mask = remove(img, session=load_model(model), only_mask=True)
    rgba = img.copy()
    rgba.putalpha(mask.convert("L"))
    return rgba


def cached_cutout(src: Path, cache_dir: Path) -> Path:
    return cache_dir / f"{src.stem}.png"


def is_cached(src: Path, cache_dir: Path) -> bool:
    """A cut-out is valid if it exists and is newer than its source photo."""
    cut = cached_cutout(src, cache_dir)
    return cut.exists() and cut.stat().st_mtime >= src.stat().st_mtime


def save_cutout(rgba: Image.Image, path: Path) -> None:
    """Save a cut-out. Its pixels are sRGB; the embedded sRGB profile marks it as such, which
    tells load_cutout() it was made by this version (older cut-outs carry no profile)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    rgba.save(path, optimize=False, compress_level=1, icc_profile=color.SRGB_ICC)


def load_cutout(path: Path, src: Path) -> Image.Image:
    """A cached cut-out as RGBA in sRGB. A cut-out made before colour management (no profile
    embedded) from a photo with a wide-gamut profile is converted now, so old caches don't need
    the slow AI again."""
    with Image.open(path) as im:
        im.load()
        rgba = im.convert("RGBA")
        tagged = bool(im.info.get("icc_profile"))
    if not tagged:
        icc = color.source_icc(src)
        if icc:
            rgba.info["icc_profile"] = icc
            rgba = color.to_srgb(rgba, keep_alpha=True)
    rgba.info.pop("icc_profile", None)
    return rgba
