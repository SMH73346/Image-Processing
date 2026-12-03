"""Fine edges: refine a cut-out's edge so it follows hair, fur, fringes and soft transparent edges.

The AI mask is good but soft and a little blocky at a fine scale. A guided filter (He, Sun & Tang,
"Guided Image Filtering") lets the photo itself steer the mask's edge: where a strand is darker or
lighter than the backdrop around it, the edge follows it. Only a thin band around the edge changes;
solid product and clear backdrop stay as they are.

(rembg's own alpha matting does this more thoroughly but needed close to 2 GB of memory for one
1200 x 900 photo, and photos here are up to 3000 px, so it isn't used.)"""
import cv2
import numpy as np
from PIL import Image


def _box(x: np.ndarray, r: int) -> np.ndarray:
    return cv2.blur(x, (2 * r + 1, 2 * r + 1), borderType=cv2.BORDER_REFLECT)


def guided_filter(guide: np.ndarray, src: np.ndarray, r: int, eps: float) -> np.ndarray:
    """Grey-scale guided filter: `src` smoothed so its edges follow `guide` (both float32, 0..1)."""
    mean_i, mean_p = _box(guide, r), _box(src, r)
    cov_ip = _box(guide * src, r) - mean_i * mean_p
    var_i = _box(guide * guide, r) - mean_i * mean_i
    a = cov_ip / (var_i + eps)
    b = mean_p - a * mean_i
    return _box(a, r) * guide + _box(b, r)


def refine_alpha(rgb: np.ndarray, alpha: np.ndarray, strength: float = 1.0) -> np.ndarray:
    """The alpha channel (uint8) refined along its edge, following the photo `rgb` (uint8, HxWx3)."""
    h, w = alpha.shape
    # tuned on strands 2 px wide sticking 40 px out of a blunt mask (tests/test_polish.py): alpha on the
    # strands went from 15 to ~70 of 255, the gaps between them stayed clear, the solid body unchanged
    r = max(2, round(min(h, w) * 0.01))                        # ~20 px on a 2000 px cut-out
    guide = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY).astype(np.float32) / 255.0
    p = alpha.astype(np.float32) / 255.0
    q = np.clip(guided_filter(guide, p, r, 1e-4), 0.0, 1.0)
    # the band where the edge may move: up to 3 radii either side of the AI's edge
    solid = (alpha > 127).astype(np.uint8)
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (6 * r + 1, 6 * r + 1))
    band = (cv2.dilate(solid, k) - cv2.erode(solid, k)).astype(bool)
    out = p.copy()
    out[band] = (1 - strength) * p[band] + strength * q[band]
    return np.clip(out * 255 + 0.5, 0, 255).astype(np.uint8)


def refine_cutout(rgba: Image.Image) -> Image.Image:
    """An RGBA cut-out with its edge refined (the cut-out keeps the photo's own pixels as its RGB)."""
    arr = np.asarray(rgba.convert("RGBA")).copy()
    arr[..., 3] = refine_alpha(arr[..., :3], arr[..., 3])
    return Image.fromarray(arr, "RGBA")
