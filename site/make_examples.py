"""Make the before/after pictures for the landing page with Plinth's own processing code.

The "product" is drawn in code (no photos of real products): a bottle on a messy desk. Its exact
cut-out goes into the cache, so the real pipeline (clean-up, background, shadow, framing, export)
runs without the AI model.

    .venv\\Scripts\\python.exe site\\make_examples.py
"""
import os
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from core import pipeline  # noqa: E402
from core.presets import load_preset  # noqa: E402
from core.settings import Settings  # noqa: E402

W, H = 900, 1100
OUT = HERE / "img"
CASES = {
    "after-grey": dict(background="grey"),
    "after-floor": dict(background="floor_deep"),
    "after-white": dict(background="white", shadow=True),
    "after-navy": dict(background="custom", custom_color="#1e2a3a"),
}


def product_mask() -> Image.Image:
    """A bottle: rounded body, shoulder, neck and cap."""
    m = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(m)
    d.rounded_rectangle((300, 430, 600, 900), 60, fill=255)       # body
    d.ellipse((300, 340, 600, 520), fill=255)                      # shoulder
    d.rectangle((400, 250, 500, 440), fill=255)                    # neck
    d.rounded_rectangle((385, 190, 515, 270), 14, fill=255)        # cap
    return m.filter(ImageFilter.GaussianBlur(1.2))


def product_rgb() -> np.ndarray:
    """Glass-green body with a light from the left, a paper label and a dark cap."""
    x = np.linspace(0, 1, W)[None, :, None]
    shade = 0.55 + 0.6 * np.exp(-((x - 0.42) ** 2) / 0.004) + 0.25 * (1 - x)
    rgb = np.clip(np.array([38, 120, 92])[None, None, :] * shade, 0, 255) * np.ones((H, 1, 1))
    im = Image.fromarray(rgb.astype(np.uint8))
    d = ImageDraw.Draw(im)
    d.rectangle((300, 560, 600, 760), fill=(238, 230, 212))        # label
    d.rectangle((300, 600, 600, 606), fill=(196, 120, 52))
    d.text((350, 640), "PLINTH", fill=(40, 40, 40))
    d.text((350, 670), "No. 7 - 500 ml", fill=(90, 90, 90))
    d.rounded_rectangle((385, 190, 515, 270), 14, fill=(28, 28, 32))  # cap
    return np.asarray(im)


def backdrop() -> np.ndarray:
    """A typical phone photo: warm wall, wooden desk, uneven light, some clutter."""
    rng = np.random.default_rng(7)
    y = np.linspace(0, 1, H)[:, None]
    x = np.linspace(0, 1, W)[None, :]
    wall = np.dstack([196 - 40 * x, 182 - 36 * x, 160 - 30 * x]) * (1 - 0.15 * y[..., None])
    grain = 8 * np.sin(x * 90 + 3 * np.sin(y * 7))
    desk = np.dstack([150 + grain, 104 + grain * 0.7, 66 + grain * 0.4]) * (0.75 + 0.3 * x[..., None])
    img = np.where((y > 0.74)[..., None], desk, wall)
    img = img + rng.normal(0, 5, img.shape)
    im = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(im)
    d.rectangle((40, 120, 230, 560), fill=(120, 132, 150))               # door frame / poster
    d.ellipse((690, 760, 860, 860), fill=(70, 66, 62))                   # mug
    d.rectangle((700, 700, 850, 810), fill=(80, 76, 72))
    d.polygon([(80, 900), (260, 880), (280, 960), (95, 990)], fill=(232, 232, 226))  # paper
    d.line((620, 980, 880, 940), fill=(30, 30, 30), width=6)             # cable
    return np.asarray(im.filter(ImageFilter.GaussianBlur(0.6)))


def main() -> None:
    OUT.mkdir(exist_ok=True)
    mask = np.asarray(product_mask())
    prod = product_rgb()
    a = (mask / 255.0)[..., None]
    photo = (prod * a + backdrop() * (1 - a)).astype(np.uint8)

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        src_dir, cache, out = tmp / "src", tmp / "cache", tmp / "out"
        src_dir.mkdir(); cache.mkdir()
        src = src_dir / "bottle.jpg"
        Image.fromarray(photo).save(src, quality=92)
        cut = cache / "bottle.png"
        Image.fromarray(np.dstack([prod, mask]), "RGBA").save(cut)
        later = time.time() + 5
        os.utime(cut, (later, later))  # the cache is used only when newer than the photo

        Image.fromarray(photo).resize((480, 587), Image.LANCZOS).save(OUT / "before.jpg", quality=82)
        for name, extra in CASES.items():
            s = Settings.from_dict({**load_preset("Re-background").to_dict(), "size": 600,
                                    "format": "jpg", **extra})
            r = pipeline.process_image(src, s, cache, out / name)
            if not r.ok:
                raise SystemExit(f"{name}: {r.message}")
            with Image.open(r.out) as im:
                im.convert("RGB").resize((480, 480), Image.LANCZOS).save(OUT / f"{name}.jpg", quality=82)
            print("wrote", OUT / f"{name}.jpg")


if __name__ == "__main__":
    main()
