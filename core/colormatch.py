"""Colour consistency: make photos from different sessions look like one set.

Every photo is compared with a reference photo the user picks. What's compared is the studio
backdrop around the product (where the cut-out is transparent), because it was the same grey or white
in every session: differences there come from the light and the camera (white balance and exposure),
not from the products. Each colour channel is then scaled so the photo's backdrop matches the
reference's, and the same correction is applied to the product.

A photo whose product fills almost the whole frame has little backdrop; then its outer border is used."""
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image

MAX_GAIN, MIN_GAIN = 1.6, 0.6      # never correct more than this: a bigger difference isn't lighting
BORDER = 0.05                      # outer band used when there's too little backdrop


def backdrop_rgb(rgb: np.ndarray, alpha: np.ndarray | None = None) -> np.ndarray | None:
    """Mean RGB of the backdrop: transparent cut-out pixels, else the outer border. Clipped highlights
    and near-black pixels are left out (they carry no colour information)."""
    h, w = rgb.shape[:2]
    mask = None
    if alpha is not None:
        mask = alpha < 8
        if mask.mean() < 0.02:
            mask = None
    if mask is None:
        b = max(1, round(min(h, w) * BORDER))
        mask = np.zeros((h, w), bool)
        mask[:b], mask[-b:], mask[:, :b], mask[:, -b:] = True, True, True, True
    px = rgb[mask].astype(np.float32)
    px = px[(px.max(axis=1) < 250) & (px.min(axis=1) > 8)]
    if len(px) < 50:
        return None
    return px.mean(axis=0)


def gains(reference: np.ndarray, photo: np.ndarray, strength: float = 1.0) -> np.ndarray:
    """Per-channel multipliers that bring the photo's backdrop to the reference's."""
    g = np.clip(reference / np.maximum(photo, 1.0), MIN_GAIN, MAX_GAIN)
    return 1.0 + float(strength) * (g - 1.0)


def apply(img: Image.Image, g: np.ndarray) -> Image.Image:
    """Scale the RGB channels by g (alpha untouched)."""
    arr = np.asarray(img).astype(np.float32)
    arr[..., :3] = np.clip(arr[..., :3] * g, 0, 255)
    return Image.fromarray(arr.round().astype(np.uint8), img.mode)


@lru_cache(maxsize=16)
def _reference(path: str, cut: str, stamp: tuple) -> tuple | None:
    from .color import open_image
    if cut and Path(cut).exists():
        with Image.open(cut) as im:
            arr = np.asarray(im.convert("RGBA"))
        ref = backdrop_rgb(arr[..., :3], arr[..., 3])
    else:
        ref = backdrop_rgb(np.asarray(open_image(path)))
    return None if ref is None else tuple(ref)


def reference_rgb(ref_src: Path, cache_dir: Path | None = None) -> np.ndarray:
    """The reference photo's backdrop colour (from its cut-out when there is one). Cached until the
    photo or its cut-out changes."""
    ref_src = Path(ref_src)
    if not ref_src.exists():
        raise RuntimeError(f"the colour reference photo {ref_src.name} isn't there any more")
    cut = Path(cache_dir) / f"{ref_src.stem}.png" if cache_dir else None
    stamp = (ref_src.stat().st_mtime_ns, cut.stat().st_mtime_ns if cut and cut.exists() else 0)
    ref = _reference(str(ref_src), str(cut) if cut else "", stamp)
    if ref is None:
        raise RuntimeError(f"the colour reference photo {ref_src.name} has no plain backdrop to measure")
    return np.array(ref, np.float32)


def match(img: Image.Image, ref: np.ndarray, strength: float = 1.0) -> Image.Image:
    """`img` (RGB, or an RGBA cut-out) corrected towards the reference's backdrop colour. Returned
    unchanged when the photo has no measurable backdrop."""
    arr = np.asarray(img)
    alpha = arr[..., 3] if img.mode == "RGBA" else None
    mine = backdrop_rgb(arr[..., :3], alpha)
    if mine is None:
        return img
    return apply(img, gains(ref, mine, strength))
