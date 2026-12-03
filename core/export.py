"""Step 5: save in the chosen format and quality."""
import os
from pathlib import Path

from PIL import Image

from .color import SRGB_ICC

EXTENSIONS = {"webp": ".webp", "avif": ".avif", "jpg": ".jpg", "png": ".png"}


def output_path(out_dir: Path, src: Path, fmt: str, name_pattern: str = "{name}") -> Path:
    """The output file for `src`. Refuses a name that would land outside out_dir (see
    pipeline.check_name_pattern, which explains the problem to the user before a run)."""
    from .pipeline import check_name_pattern
    problem = check_name_pattern(name_pattern)
    if problem:
        raise ValueError(problem)
    out_dir = Path(out_dir)
    path = out_dir / (name_pattern.format(name=src.stem) + EXTENSIONS[fmt])
    # plain absolute paths, not resolve(): on Windows resolve() spells a folder differently before and
    # after it exists, and with several images saved at once another one may create it in between
    if os.path.normcase(os.path.abspath(path.parent)) != os.path.normcase(os.path.abspath(out_dir)):
        raise ValueError(f"The output name '{path.name}' would be saved outside the output folder.")
    return path


def save(img: Image.Image, path: Path, fmt: str, quality: int = 85) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if fmt == "jpg":
        if img.mode == "RGBA":  # JPG has no transparency: flatten onto white
            flat = Image.new("RGB", img.size, (255, 255, 255))
            flat.paste(img, (0, 0), img)
            img = flat
        img.convert("RGB").save(path, "JPEG", quality=quality, optimize=True, progressive=True,
                                icc_profile=SRGB_ICC)
    elif fmt == "webp":
        # method 6 is the slowest, smallest setting; with transparency it took ~11 s at 2048 px,
        # method 5 ~1 s for 1 KB more, so transparent images use 5
        img.save(path, "WEBP", quality=quality, method=5 if img.mode == "RGBA" else 6, icc_profile=SRGB_ICC)
    elif fmt == "avif":
        img.save(path, "AVIF", quality=quality, icc_profile=SRGB_ICC)
    elif fmt == "png":
        img.save(path, "PNG", optimize=True, icc_profile=SRGB_ICC)
    else:
        raise ValueError(f"unknown format: {fmt}")


def source_format(src: Path) -> str:
    """Format matching the source file, used when the Convert step is switched off."""
    ext = src.suffix.lower()
    # TIFF and BMP stay lossless (PNG); HEIC photos become JPG, the closest web format
    return {".jpg": "jpg", ".jpeg": "jpg", ".png": "png", ".webp": "webp", ".avif": "avif",
            ".heic": "jpg", ".heif": "jpg"}.get(ext, "png")
