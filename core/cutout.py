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


_gpu_failed = False   # set when the graphics card failed a cut-out: the CPU is used from then on


def gpu_available() -> bool:
    """True when ONNX Runtime can use the graphics card through DirectML (the onnxruntime-directml
    build is installed and PLINTH_CPU_ONLY isn't set), and it hasn't failed in this session."""
    if os.environ.get("PLINTH_CPU_ONLY") or _gpu_failed:
        return False
    try:
        import onnxruntime as ort
        return "DmlExecutionProvider" in ort.get_available_providers()
    except Exception:
        return False


def accelerator() -> str:
    if _gpu_failed:
        return "CPU (the graphics card ran out of memory, so the CPU is used)"
    return "graphics card (DirectML)" if gpu_available() else "CPU"


def _on_gpu(session) -> bool:
    try:
        return session.inner_session.get_providers()[0] == "DmlExecutionProvider"
    except Exception:
        return False


def load_model(model: str = DEFAULT_MODEL):
    """Load (and on first use download) the segmentation model, on the graphics card when DirectML is
    available, else on the CPU. Safe to call repeatedly."""
    if model not in _sessions:
        from rembg import new_session
        if gpu_available():
            import onnxruntime as ort
            opts = ort.SessionOptions()
            opts.enable_mem_pattern = False                     # DirectML needs these two
            opts.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
            try:
                _sessions[model] = new_session(model, sess_opts=opts,
                                               providers=["DmlExecutionProvider", "CPUExecutionProvider"])
                return _sessions[model]
            except Exception as e:  # a driver that DirectML can't use: fall back to the CPU
                print(f"Warning: the graphics card couldn't be used ({e}); using the CPU.")
        _sessions[model] = new_session(model)
    return _sessions[model]


def model_loaded(model: str = DEFAULT_MODEL) -> bool:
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
    def run():
        with warnings.catch_warnings(), np.errstate(over="ignore"):
            warnings.filterwarnings("ignore", message="overflow encountered", category=RuntimeWarning)
            return remove(img, session=load_model(model), only_mask=True)

    try:
        mask = run()
    except Exception as e:
        # A graphics card can load the model and still fail on a big image (an integrated one with 1 GB
        # did, every time): redo it on the CPU and stay on the CPU for the rest of the session.
        if not _on_gpu(_sessions.get(model)):
            raise
        global _gpu_failed
        print(f"Warning: the graphics card failed a cut-out ({str(e)[:120]}…); using the CPU from now on.")
        _gpu_failed = True
        _sessions.clear()
        mask = run()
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
