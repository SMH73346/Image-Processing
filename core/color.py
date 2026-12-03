"""Colour handling: every image enters the pipeline as 8-bit sRGB and leaves it tagged as sRGB.

- A photo with an embedded colour profile (Adobe RGB, Display P3, a camera or CMYK profile) is
  converted to sRGB, so it looks the same in a browser as in the photo editor. Before, the profile
  was dropped and wide-gamut photos looked dull.
- 16-bit and 32-bit images are scaled down to 8 bits. Before, Pillow's convert("RGB") clipped
  them, so a 16-bit mid-grey came out white.
- Outputs carry an sRGB profile, which is what Shopify and the marketplaces expect."""
import io

import numpy as np
from PIL import Image, ImageCms, ImageOps

try:  # HEIC/HEIF photos (iPhone): optional, so a missing package only disables that one format
    import pillow_heif
    pillow_heif.register_heif_opener()
    HEIF = True
except ImportError:
    HEIF = False

_SRGB = ImageCms.createProfile("sRGB")
SRGB_ICC = ImageCms.ImageCmsProfile(_SRGB).tobytes()


def _to_8bit(im: Image.Image) -> Image.Image:
    """16-bit (I;16*), 32-bit integer (I) and float (F) single-channel images -> 'L', scaled by
    their real bit depth instead of being clipped at 255."""
    if im.mode in ("I;16", "I;16L", "I;16B", "I;16N"):
        a = np.asarray(im, dtype=np.uint16).astype(np.float32) / 257.0
        return Image.fromarray(np.clip(a + 0.5, 0, 255).astype(np.uint8), "L")
    if im.mode == "I":
        a = np.asarray(im, dtype=np.int64)
        peak = a.max() if a.size else 0
        scale = 255.0 / 65535.0 if peak > 255 else 1.0   # PNG 16-bit often loads as 'I'
        return Image.fromarray(np.clip(a * scale + 0.5, 0, 255).astype(np.uint8), "L")
    if im.mode == "F":
        a = np.asarray(im, dtype=np.float32)
        scale = 255.0 if a.size and a.max() <= 1.0 else 1.0
        return Image.fromarray(np.clip(a * scale + 0.5, 0, 255).astype(np.uint8), "L")
    return im


def _is_srgb(icc: bytes) -> bool:
    try:
        desc = ImageCms.getProfileDescription(ImageCms.ImageCmsProfile(io.BytesIO(icc))).lower()
    except Exception:
        return False
    return "srgb" in desc or "iec61966" in desc


def to_srgb(im: Image.Image, keep_alpha: bool = False) -> Image.Image:
    """`im` as 8-bit 'RGB' (or 'RGBA' when keep_alpha and it has transparency) in sRGB."""
    icc = im.info.get("icc_profile")
    has_alpha = im.mode in ("RGBA", "LA", "PA") or (im.mode == "P" and "transparency" in im.info)
    alpha = None
    if has_alpha and keep_alpha:
        alpha = im.convert("RGBA").getchannel("A")
    im = _to_8bit(im)
    if icc and not _is_srgb(icc) and im.mode in ("RGB", "RGBA", "CMYK", "L", "LA"):
        try:
            src_profile = ImageCms.ImageCmsProfile(io.BytesIO(icc))
            base = im.convert("RGB") if im.mode == "RGBA" else im.convert("L") if im.mode == "LA" else im
            im = ImageCms.profileToProfile(base, src_profile, _SRGB, outputMode="RGB",
                                           renderingIntent=ImageCms.Intent.PERCEPTUAL)
        except Exception:
            im = im.convert("RGB")  # a profile that doesn't match the pixels: the old behaviour
    rgb = im.convert("RGB")
    if alpha is not None:
        rgb.putalpha(alpha)
    rgb.info.pop("icc_profile", None)
    return rgb


def open_image(path, keep_alpha: bool = False) -> Image.Image:
    """Open a photo upright (EXIF orientation applied) as 8-bit sRGB."""
    with Image.open(path) as src:
        src.load()
        im = ImageOps.exif_transpose(src)
        if "icc_profile" in src.info and "icc_profile" not in im.info:
            im.info["icc_profile"] = src.info["icc_profile"]
        return to_srgb(im, keep_alpha=keep_alpha)


def source_icc(path) -> bytes | None:
    """The photo's embedded profile, if it isn't plain sRGB (None otherwise or on any error)."""
    try:
        with Image.open(path) as im:
            icc = im.info.get("icc_profile")
    except Exception:
        return None
    return icc if icc and not _is_srgb(icc) else None
