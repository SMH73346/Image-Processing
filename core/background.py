"""Step 3: studio backgrounds (generated scenes, gradients, the user's own image) and the product's
shadow or reflection. Every scene is made in code with numpy: no image files are shipped."""
import os
from functools import lru_cache

import numpy as np
from PIL import Image, ImageColor, ImageDraw, ImageFilter, ImageOps


def _grain(w: int, h: int) -> np.ndarray:
    # anti-banding grain; float32 halves the memory of the full-size arrays (same seed, same look)
    return np.random.default_rng(0).normal(0, 0.6, (h, w)).astype(np.float32)


def grey_background(w: int, h: int) -> Image.Image:
    """Mid-grey studio backdrop matched to the Transparent XL Phono photo: brightest in the
    centre (~160), falling off to darker left/right sides (~100) and slightly darker top/bottom."""
    y = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]
    x = np.linspace(0.0, 1.0, w, dtype=np.float32)[None, :]

    peak, peak_at = 161.0, 0.55
    centre = np.where(
        y <= peak_at,
        peak - 19.0 * (np.clip(peak_at - y, 0, None) / peak_at) ** 2,
        peak - 28.0 * (np.clip(y - peak_at, 0, None) / (1 - peak_at)) ** 2.2,
    )
    side = 62.0 * (np.abs(x - 0.5) / 0.5) ** 1.55                 # dark falloff to both sides
    v = centre - side * (1.0 + 0.25 * np.clip(y - 0.6, 0, None))  # a touch darker in the bottom corners

    v = v + _grain(w, h)
    rgb = np.stack([v, v - 1.0, v - 4.0], axis=-1)                # warm neutral tint
    return Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8), "RGB")


def light_background(w: int, h: int) -> Image.Image:
    """Light-grey seamless sweep matched to the frontRow Reserve example: cooler/darker top,
    bright spot behind the product, slightly darker floor, gentle vignette."""
    y = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]
    x = np.linspace(0.0, 1.0, w, dtype=np.float32)[None, :]

    # vertical sweep: 214 at top -> 241 around 62% -> 229 at bottom
    top, peak, bottom, peak_at = 214.0, 241.0, 229.0, 0.62
    t1 = np.clip(y / peak_at, 0, 1)
    t2 = np.clip((y - peak_at) / (1 - peak_at), 0, 1)
    up = top + (peak - top) * (1 - (1 - t1) ** 2)          # ease-out towards the peak
    down = peak + (bottom - peak) * t2 ** 1.5
    v = np.where(y <= peak_at, up, down)

    # vignette: darken towards left/right edges and corners
    r = np.sqrt(((x - 0.5) / 0.75) ** 2 + ((y - 0.6) / 1.1) ** 2)
    v = v - 16.0 * np.clip(r - 0.35, 0, None) ** 1.6

    v = v + _grain(w, h)
    rgb = np.stack([v, v, v + 4.0], axis=-1)               # slight cool tint
    return Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8), "RGB")


def band_background(w: int, h: int, peak: float = 161.0, depth: float = 62.0) -> Image.Image:
    """Studio grey turned on its side: a bright horizontal band through the middle, falling off
    to darker top/bottom edges, with only a slight darkening towards the left/right sides."""
    y = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]
    x = np.linspace(0.0, 1.0, w, dtype=np.float32)[None, :]

    across = depth * (np.abs(y - 0.5) / 0.5) ** 1.55               # dark falloff to top and bottom
    side = 0.15 * depth * (np.abs(x - 0.5) / 0.5) ** 2             # a hint of side falloff
    v = peak - across - side

    v = v + _grain(w, h)
    rgb = np.stack([v, v - 1.0, v - 4.0], axis=-1)                # same warm neutral tint as Studio grey
    return Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8), "RGB")


FLOOR_BASE = np.array([240.0, 239.0, 244.0], np.float32)   # flat off-white above the floor
FLOOR_GREY = np.array([107.0, 106.0, 104.0], np.float32)   # warm Studio-grey tone of the floor
DEEP_FLOOR_GREY = np.array([70.0, 69.0, 67.0], np.float32)  # same tone, darker: bottom edge of Deep floor
SOLID_GREY = (150, 149, 147)                                # flat: brightest backdrop tone of a reference product photo


def floor_background(w: int, h: int, start: float = 0.61) -> Image.Image:
    """Flat off-white backdrop with a grey floor: from `start` (fraction of the height) it
    darkens smoothly, reaching the full floor grey only at the bottom edge."""
    y = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]
    t = np.clip((y - start) / (1 - start), 0, 1)
    t = t ** 1.6                                                   # eases in: no visible line at `start`
    rgb = FLOOR_BASE + (FLOOR_GREY - FLOOR_BASE) * t[..., None] + (_grain(w, h) * (t > 0))[..., None]
    return Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8), "RGB")


def deep_floor_background(w: int, h: int, start: float = 0.54) -> Image.Image:
    """Flat off-white backdrop with a deep floor: dark grey at the bottom edge, getting steadily
    lighter going up until it meets the backdrop at `start` (fraction of the height)."""
    y = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]
    t = np.clip((y - start) / (1 - start), 0, 1)
    t = (t * t * (3 - 2 * t)) ** 0.6                               # soft onset, then darkens quickly
    rgb = FLOOR_BASE + (DEEP_FLOOR_GREY - FLOOR_BASE) * t[..., None] + (_grain(w, h) * (t > 0))[..., None]
    return Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8), "RGB")


def _axes(w: int, h: int) -> tuple[np.ndarray, np.ndarray]:
    """(y, x) coordinates 0..1, shaped for broadcasting to (h, w)."""
    return (np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None],
            np.linspace(0.0, 1.0, w, dtype=np.float32)[None, :])


def _to_image(rgb: np.ndarray) -> Image.Image:
    return Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8), "RGB")


def _rgb(colour) -> np.ndarray:
    return np.array(ImageColor.getrgb(colour)[:3] if isinstance(colour, str) else colour[:3], np.float32)


def sweep_background(w: int, h: int, colour) -> Image.Image:
    """A seamless studio sweep in any colour, shaped like Light grey: a little darker at the top,
    brightest behind the product, a slightly darker floor and a gentle vignette."""
    y, x = _axes(w, h)
    top, bottom, peak_at = 0.89, 0.95, 0.62
    t1 = np.clip(y / peak_at, 0, 1)
    t2 = np.clip((y - peak_at) / (1 - peak_at), 0, 1)
    k = np.where(y <= peak_at, top + (1 - top) * (1 - (1 - t1) ** 2), 1 + (bottom - 1) * t2 ** 1.5)
    r = np.sqrt(((x - 0.5) / 0.75) ** 2 + ((y - 0.6) / 1.1) ** 2)
    k = k - 0.066 * np.clip(r - 0.35, 0, None) ** 1.6
    return _to_image(_rgb(colour) * k[..., None] + _grain(w, h)[..., None])


def dark_background(w: int, h: int) -> Image.Image:
    """Dark studio: a soft charcoal glow behind the product, falling off to near-black edges."""
    y, x = _axes(w, h)
    r = np.sqrt(((x - 0.5) / 0.62) ** 2 + ((y - 0.52) / 0.7) ** 2)
    v = 17.0 + 50.0 * np.clip(1 - r, 0, 1) ** 1.7 + _grain(w, h)
    return _to_image(np.stack([v + 1.0, v, v - 1.0], axis=-1))   # a touch warm


GRADIENT_DIRS = ("vertical", "horizontal", "radial")


def gradient_background(w: int, h: int, start: str, end: str, direction: str = "vertical") -> Image.Image:
    """Two colours blended top to bottom, left to right, or from the centre out (radial)."""
    y, x = _axes(w, h)
    if direction == "vertical":
        t = np.broadcast_to(y, (h, w))
    elif direction == "horizontal":
        t = np.broadcast_to(x, (h, w))
    elif direction == "radial":
        t = np.clip(np.sqrt((x - 0.5) ** 2 + (y - 0.5) ** 2) / np.sqrt(0.5), 0, 1)
    else:
        raise ValueError(f"unknown gradient direction: {direction}")
    t = t * t * (3 - 2 * t)                                        # smooth ends, no visible start/stop line
    a, b = _rgb(start), _rgb(end)
    return _to_image(a + (b - a) * t[..., None] + _grain(w, h)[..., None])


def _noise(w: int, h: int, cells: int, rng: np.random.Generator) -> np.ndarray:
    """Smooth value noise (0..1): a coarse random grid, `cells` across the long side, upscaled."""
    m = max(w, h)
    gw, gh = max(2, round(cells * w / m)) + 1, max(2, round(cells * h / m)) + 1
    grid = Image.fromarray(rng.random((gh, gw), dtype=np.float32), "F")
    return np.asarray(grid.resize((w, h), Image.BICUBIC), np.float32)


def _fbm(w: int, h: int, seed: int, cells: int = 3, octaves: int = 5) -> np.ndarray:
    """Layered value noise ('clouds'), roughly 0..1. The same seed gives the same pattern at every
    size, so the preview looks like the final image."""
    rng = np.random.default_rng(seed)
    total, amp, norm = np.zeros((h, w), np.float32), 1.0, 0.0
    for i in range(octaves):
        total += amp * _noise(w, h, cells * 2 ** i, rng)
        norm += amp
        amp *= 0.5
    return total / norm


def marble_background(w: int, h: int) -> Image.Image:
    """Light marble: off-white stone with soft clouding and thin grey veins, made procedurally."""
    y, x = _axes(w, h)
    aspect = w / max(w, h), h / max(w, h)
    turb = _fbm(w, h, seed=11, cells=2, octaves=5)
    veins = np.abs(np.sin((x * aspect[0] * 1.6 + y * aspect[1] * 0.9) * np.pi * 2 + turb * 6.0))
    fine = np.abs(np.sin((x * aspect[0] * 0.8 - y * aspect[1] * 2.2) * np.pi * 2 + _fbm(w, h, 23, 3, 5) * 7.0))
    vein = (1 - veins) ** 5 * 34.0 + (1 - fine) ** 22 * 12.0          # broad soft veins + a few fine ones
    soft = Image.fromarray(np.clip(vein * 4, 0, 255).astype(np.uint8), "L")   # blur works on 8-bit only
    vein = np.asarray(soft.filter(ImageFilter.GaussianBlur(max(w, h) * 0.0012)), np.float32) / 4
    cloud = (_fbm(w, h, seed=5, cells=2, octaves=4) - 0.5) * 12.0
    base = np.array([241.0, 239.0, 236.0], np.float32)
    v = -vein[..., None] * np.array([1.0, 1.0, 0.94], np.float32) + cloud[..., None]
    return _to_image(base + v + _grain(w, h)[..., None])


def linen_background(w: int, h: int, threads: int = 300) -> Image.Image:
    """Natural linen: a fine woven texture (uneven threads both ways, soft slubs) on warm oatmeal.
    `threads` is the thread count along the long side, so the weave scales with the image."""
    rng = np.random.default_rng(7)
    m = max(w, h)

    def threads_along(n_px: int) -> np.ndarray:
        n = max(2, round(threads * n_px / m))
        line = Image.fromarray(rng.normal(0, 1, (1, n)).astype(np.float32), "F")
        return np.asarray(line.resize((n_px, 1), Image.NEAREST), np.float32)[0]

    rows, cols = threads_along(h)[:, None], threads_along(w)[None, :]
    y, x = _axes(w, h)
    weave = np.sin(y * h / m * threads * np.pi) * np.sin(x * w / m * threads * np.pi)
    slub = (_fbm(w, h, seed=3, cells=24, octaves=3) - 0.5) * 10.0
    v = rows * 2.2 + cols * 2.2 + weave * 2.0 + slub + _grain(w, h) * 2.5
    base = np.array([232.0, 225.0, 212.0], np.float32)
    return _to_image(base + v[..., None])


# fixed sweep colours (peak tone, behind the product)
SWEEPS = {
    "beige": (241, 231, 215),          # warm beige
    "pastel_pink": (248, 228, 230),
    "pastel_blue": (224, 235, 247),
    "pastel_mint": (222, 241, 230),
}


@lru_cache(maxsize=8)
def _generated(style: str, w: int, h: int, custom_color: str, gradient: tuple) -> Image.Image | None:
    if style == "grey":
        return grey_background(w, h)
    if style == "band":
        return band_background(w, h)
    if style == "band_light":
        return band_background(w, h, peak=212.0, depth=48.0)
    if style == "light":
        return light_background(w, h)
    if style == "floor":
        return floor_background(w, h)
    if style == "floor_deep":
        return deep_floor_background(w, h)
    if style == "solid_grey":
        return Image.new("RGB", (w, h), SOLID_GREY)
    if style == "white":
        return Image.new("RGB", (w, h), (255, 255, 255))
    if style == "custom":
        return Image.new("RGB", (w, h), ImageColor.getrgb(custom_color))
    if style in SWEEPS:
        return sweep_background(w, h, SWEEPS[style])
    if style == "colour_sweep":
        return sweep_background(w, h, custom_color)
    if style == "dark":
        return dark_background(w, h)
    if style == "marble":
        return marble_background(w, h)
    if style == "linen":
        return linen_background(w, h)
    if style == "gradient":
        return gradient_background(w, h, *gradient)
    if style == "transparent":
        return None
    raise ValueError(f"unknown background style: {style}")


@lru_cache(maxsize=4)
def _image_background(path: str, modified: float, w: int, h: int) -> Image.Image:
    from .color import open_image
    im = open_image(path)                                          # upright, sRGB
    if im.mode != "RGB":
        im = im.convert("RGB")
    return ImageOps.fit(im, (w, h), Image.LANCZOS)                 # cover: fills the canvas, centred crop


DEFAULT_GRADIENT = ("#f4efe8", "#cdd6dd", "vertical")
BG_IMAGE_MAX = 4096          # long side an uploaded background picture is stored at (at most)


def store_background_image(upload, folder) -> "os.PathLike":
    """Keep a copy of a background picture in `folder` (usually the project's backgrounds/ folder),
    so it survives reloads and the command line can use it. The picture is opened first (anything
    that isn't an image is refused with ValueError), turned upright, converted to sRGB, flattened
    onto white, shrunk to BG_IMAGE_MAX if larger, and saved as a high-quality JPG named after its
    content (the same picture uploaded twice is stored once). Returns the stored file's path."""
    import hashlib
    import io
    from pathlib import Path
    from .color import open_image
    try:
        im = open_image(upload, keep_alpha=True)
    except Exception as e:
        raise ValueError(f"That file can't be used as a background picture ({e.__class__.__name__}).") from None
    if im.mode == "RGBA":
        flat = Image.new("RGB", im.size, (255, 255, 255))
        flat.paste(im, (0, 0), im)
        im = flat
    im = im.convert("RGB")
    if max(im.size) > BG_IMAGE_MAX:
        im.thumbnail((BG_IMAGE_MAX, BG_IMAGE_MAX), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=95, subsampling=0)
    data = buf.getvalue()
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"bg-{hashlib.md5(data).hexdigest()[:10]}.jpg"
    if not path.exists():
        path.write_bytes(data)
    return path


def make_background(style: str, w: int, h: int, custom_color: str = "#ffffff",
                    gradient: tuple = DEFAULT_GRADIENT, image: str = "") -> Image.Image | None:
    """RGB background of the given size, or None for a transparent result.
    gradient = (start colour, end colour, direction) for style 'gradient'; image = the picture's
    path for style 'image' (cover-fitted: scaled to fill the canvas, the overflow cropped evenly)."""
    if style == "image":
        if not image or not os.path.isfile(image):
            raise ValueError(f"background image not found: {image or '(none chosen)'}")
        return _image_background(str(image), os.path.getmtime(image), w, h)
    return _generated(style, w, h, custom_color, tuple(gradient or DEFAULT_GRADIENT))


SHADOW_STYLES = ("soft", "floating", "reflection")
# (blur, downward offset, opacity), as fractions of the canvas's short side
_SOFT = ((0.022, 0.018, 0.30), (0.005, 0.005, 0.38))      # wide ambient shadow + tight contact shadow


def shadow_mask(alpha: Image.Image, strength: float = 1.0, parts=_SOFT) -> np.ndarray:
    """Darkening factor (0..1 per pixel) for a soft studio shadow under the product:
    a wide ambient shadow plus a tight contact shadow, both offset downwards."""
    w, h = alpha.size
    unit = min(w, h)
    shadow = np.zeros((h, w), np.float32)
    for blur, offset, opacity in parts:
        sh = Image.new("L", (w, h), 0)
        sh.paste(alpha, (0, int(unit * offset)))
        sh = sh.filter(ImageFilter.GaussianBlur(unit * blur))
        shadow = np.maximum(shadow, np.asarray(sh, np.float32) / 255.0 * opacity * strength)
    return np.clip(shadow, 0.0, 1.0)


def floating_shadow_mask(alpha: Image.Image, strength: float = 1.0) -> np.ndarray:
    """A drop shadow for a product that seems to hover: a soft oval on the floor, a little below
    the product and narrower than it, with a gap of backdrop in between."""
    w, h = alpha.size
    box = alpha.point(lambda a: 255 if a > 127 else 0).getbbox()
    if box is None:
        return np.zeros((h, w), np.float32)
    unit = min(w, h)
    x0, _, x1, y1 = box
    cx, half_w = (x0 + x1) / 2, (x1 - x0) * 0.40
    cy, half_h = y1 + unit * 0.06, max(unit * 0.012, half_w * 0.09)
    oval = Image.new("L", (w, h), 0)
    ImageDraw.Draw(oval).ellipse((cx - half_w, cy - half_h, cx + half_w, cy + half_h), fill=255)
    oval = oval.filter(ImageFilter.GaussianBlur(unit * 0.016))
    return np.clip(np.asarray(oval, np.float32) / 255.0 * 0.5 * strength, 0.0, 1.0)


def reflection_layer(layer: Image.Image, strength: float = 1.0) -> Image.Image | None:
    """The product mirrored on a glossy floor: flipped below its own bottom edge, starting at about
    a third of its opacity and fading out over about 40% of its height. RGBA, or None if empty."""
    w, h = layer.size
    box = layer.getchannel("A").getbbox()
    if box is None or box[3] >= h:
        return None
    _, y0, _, y1 = box
    length = min(h - y1, round((y1 - y0) * 0.4))
    if length < 2:
        return None
    mirror = np.asarray(ImageOps.flip(layer.crop((0, y0, w, y1))), np.float32)[:length].copy()
    fade = (1 - np.linspace(0, 1, length, dtype=np.float32)) ** 1.6 * min(1.0, 0.32 * strength)
    mirror[..., 3] *= fade[:, None]
    out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    out.paste(Image.fromarray(mirror.astype(np.uint8), "RGBA"), (0, y1))
    return out.filter(ImageFilter.GaussianBlur(max(0.5, min(w, h) * 0.0015)))


def _shading(layer: Image.Image, shadow: bool, strength: float, style: str):
    """(darkening mask or None, reflection RGBA or None) for the chosen shadow style."""
    if not shadow:
        return None, None
    alpha = layer.getchannel("A")
    if style == "floating":
        return floating_shadow_mask(alpha, strength), None
    if style == "reflection":     # the mirror image, plus only the tight contact shadow where it sits
        return shadow_mask(alpha, strength, parts=_SOFT[1:]), reflection_layer(layer, strength)
    if style == "soft":
        return shadow_mask(alpha, strength), None
    raise ValueError(f"unknown shadow style: {style}")


def compose(layer: Image.Image, style: str, custom_color: str = "#ffffff",
            shadow: bool = True, shadow_strength: float = 1.0, shadow_style: str = "soft",
            gradient: tuple = DEFAULT_GRADIENT, image: str = "") -> Image.Image:
    """Put an RGBA product layer onto the chosen background. Returns RGB, or RGBA for transparent.
    shadow_style: 'soft' (studio shadow), 'floating' (drop shadow below a hovering product) or
    'reflection' (mirror image on a glossy floor); shadow_strength scales any of them."""
    bg = make_background(style, layer.width, layer.height, custom_color, gradient, image)
    mask, mirror = _shading(layer, shadow, shadow_strength, shadow_style)

    if bg is None:  # transparent: the shadow becomes semi-transparent black, the reflection stays
        out = Image.new("RGBA", layer.size, (0, 0, 0, 0))
        if mask is not None:
            out.putalpha(Image.fromarray((mask * 255).astype(np.uint8), "L"))
        if mirror is not None:
            out = Image.alpha_composite(out, mirror)
        return Image.alpha_composite(out, layer)

    canvas = bg.copy()
    if mask is not None:
        base = np.asarray(canvas, np.float32) * (1.0 - mask[..., None])
        canvas = Image.fromarray(np.clip(base, 0, 255).astype(np.uint8), "RGB")
    if mirror is not None:
        canvas = Image.alpha_composite(canvas.convert("RGBA"), mirror).convert("RGB")
    canvas.paste(layer, (0, 0), layer)
    return canvas
