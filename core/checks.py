"""Marketplace checks: does a finished image meet a store's main-image rules?

The rules are the commonly published ones; marketplaces change them, so check the store's own help
pages before relying on a check. Each check returns plain-language problems ([] = passes)."""
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image

WHITE_TOLERANCE = 2          # 253..255 still counts as white (JPEG noise on a pure white backdrop)


@dataclass(frozen=True)
class Rules:
    label: str
    formats: tuple[str, ...]          # accepted file types (lower-case extensions)
    min_long_side: int                # smallest long side, px
    max_long_side: int | None = None
    max_mb: float | None = None
    white_background: bool = False    # the border must be pure white
    min_fill: float | None = None     # the product's long side, as a share of the frame's
    square: bool = False


PROFILES = {
    # Amazon main image: pure white background (255,255,255), product fills 85% of the frame,
    # 1000 px or more on the long side so zoom works, JPEG/PNG/TIFF/GIF.
    "amazon": Rules("Amazon main image", (".jpg", ".jpeg", ".png", ".tif", ".tiff", ".gif"), 1000,
                    max_long_side=10000, max_mb=10, white_background=True, min_fill=0.85),
    # Shopify: up to 4472 x 4472 px and 20 MB; square 2048 px images are recommended.
    "shopify": Rules("Shopify product image", (".jpg", ".jpeg", ".png", ".webp", ".gif", ".heic"), 800,
                     max_long_side=4472, max_mb=20, square=True),
}
LABELS = {"": "No check", **{k: r.label for k, r in PROFILES.items()}}


def _product_fill(rgb: np.ndarray) -> float:
    """The product's long side as a share of the frame's: everything that isn't white counts."""
    not_white = (rgb < 255 - WHITE_TOLERANCE).any(axis=2)
    ys, xs = np.nonzero(not_white)
    if not len(xs):
        return 0.0
    h, w = not_white.shape
    return max((xs.max() - xs.min() + 1) / w, (ys.max() - ys.min() + 1) / h)


def _border_is_white(rgb: np.ndarray) -> bool:
    edges = np.concatenate([rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1]])
    return bool((edges >= 255 - WHITE_TOLERANCE).all())


def check(path: Path, profile: str) -> list[str]:
    """Problems with the image at `path` for this marketplace profile ([] when it passes)."""
    rules = PROFILES.get(profile)
    if rules is None:
        return []
    path = Path(path)
    problems = []
    if path.suffix.lower() not in rules.formats:
        problems.append(f"{path.suffix[1:].upper()} isn't accepted; use "
                        f"{' or '.join(sorted({f[1:].upper() for f in rules.formats if f not in ('.jpeg', '.tiff')}))}.")
    if rules.max_mb and path.stat().st_size > rules.max_mb * 1024 * 1024:
        problems.append(f"The file is over {rules.max_mb:g} MB.")
    with Image.open(path) as im:
        w, h = im.size
        has_alpha = im.mode in ("RGBA", "LA", "PA") or "transparency" in im.info
        long_side = max(w, h)
        if long_side < rules.min_long_side:
            problems.append(f"{long_side} px on the long side; at least {rules.min_long_side} px is needed.")
        if rules.max_long_side and long_side > rules.max_long_side:
            problems.append(f"{long_side} px on the long side; at most {rules.max_long_side} px is allowed.")
        if rules.square and w != h:
            problems.append(f"Not square ({w}×{h}); square images are recommended.")
        if rules.white_background or rules.min_fill:
            if has_alpha:
                problems.append("The background is transparent; a pure white background is required.")
            else:
                small = im.convert("RGB")
                small.thumbnail((800, 800), Image.NEAREST)   # NEAREST keeps pure white pure
                rgb = np.asarray(small)
                if rules.white_background and not _border_is_white(rgb):
                    problems.append("The background isn't pure white (255, 255, 255) at the edges.")
                if rules.min_fill:
                    fill = _product_fill(rgb)
                    if fill < rules.min_fill - 0.005:
                        problems.append(f"The product fills {fill:.0%} of the frame; at least "
                                        f"{rules.min_fill:.0%} is needed.")
    return problems
