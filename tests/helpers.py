"""Small synthetic test images (deterministic, made in code: no photos in the repo)."""
import os
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw


def product_photo(path: Path, w: int = 400, h: int = 300, color=(200, 40, 40), **save) -> Path:
    """A light backdrop with a coloured box in the middle."""
    im = Image.new("RGB", (w, h), (235, 235, 235))
    ImageDraw.Draw(im).rectangle((w * 0.3, h * 0.3, w * 0.7, h * 0.75), fill=color)
    path.parent.mkdir(parents=True, exist_ok=True)
    im.save(path, **save)
    return path


def solid(path: Path, color, size=(200, 200)) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, color).save(path)
    return path


def corrupt(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"this is not an image")
    return path


def photo_with_cutout(src_dir: Path, cache_dir: Path, stem: str, w: int = 400, h: int = 300,
                      detached: bool = False) -> Path:
    """A source photo plus a ready-made cut-out in the cache (newer than the photo), so the
    clean-up / background / framing steps run without the AI."""
    rgb = np.full((h, w, 3), 230, np.uint8)
    alpha = np.zeros((h, w), np.uint8)
    y0, y1, x0, x1 = h // 4, h * 3 // 4, w // 3, w * 2 // 3
    rgb[y0:y1, x0:x1] = (40, 60, 200)
    alpha[y0:y1, x0:x1] = 255
    if detached:  # a small piece well away from the product (e.g. a bit of reflection)
        alpha[h - 30:h - 20, 10:20] = 255
    src = src_dir / f"{stem}.jpg"
    src_dir.mkdir(parents=True, exist_ok=True)
    cache_dir.mkdir(parents=True, exist_ok=True)
    Image.fromarray(rgb).save(src, quality=95)
    cut = cache_dir / f"{stem}.png"
    Image.fromarray(np.dstack([rgb, alpha]), "RGBA").save(cut)
    later = time.time() + 5
    os.utime(cut, (later, later))  # the cache counts as valid only if newer than the photo
    return src


def pixel(path: Path, xy=(5, 5)):
    with Image.open(path) as im:
        return im.convert("RGB").getpixel(xy)
