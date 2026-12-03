"""Manual touch-up of AI cut-outs: paint red to erase, green to restore.

Edits are applied to the cached cut-out's alpha channel (the cut-out PNG keeps the full original
pixels, so restoring simply makes them visible again). The untouched AI result is kept in
<cache>/_history/<name>/ai.png for "Reset". Every Apply also saves the state before it in undo/
(up to MAX_STEPS), and Undo moves states to redo/, so several applies can be undone and redone.

Green "restore" strokes are also remembered in keep.png (a protect mask): the Clean up step would
otherwise delete a restored part that isn't attached to the product, undoing the user's fix.
"""
import shutil
from pathlib import Path

import numpy as np
from PIL import Image

from . import background, cleanup, cutout
from .settings import Settings

ERASE_RGB = (255, 59, 48)     # red brush
RESTORE_RGB = (52, 199, 89)   # green brush
BRUSH_OPACITY = 0.6
WORK_MAX = 1600               # longest side of the editing view
MAX_STEPS = 10                # undo steps kept per image (each is a full cut-out PNG)


def history_dir(cache_dir: Path, stem: str) -> Path:
    return cache_dir / "_history" / stem


def has_ai_backup(cache_dir: Path, stem: str) -> bool:
    return (history_dir(cache_dir, stem) / "ai.png").exists()


def _steps(hist: Path, kind: str) -> list[Path]:
    """The saved states in undo/ or redo/, oldest first."""
    d = hist / kind
    return sorted(p for p in d.glob("*.png") if not p.name.endswith(".keep.png")) if d.exists() else []


def _migrate(hist: Path) -> None:
    """Histories from before multi-level undo kept one step as last.png (+ last_keep.png)."""
    last = hist / "last.png"
    if last.exists():
        (hist / "undo").mkdir(parents=True, exist_ok=True)
        last.replace(hist / "undo" / "0001.png")
        if (hist / "last_keep.png").exists():
            (hist / "last_keep.png").replace(hist / "undo" / "0001.keep.png")


def _push(hist: Path, kind: str, cut_path: Path) -> None:
    """Save the current cut-out and protect mask as the newest state in undo/ or redo/."""
    d = hist / kind
    d.mkdir(parents=True, exist_ok=True)
    steps = _steps(hist, kind)
    n = int(steps[-1].stem) + 1 if steps else 1
    shutil.copy2(cut_path, d / f"{n:04d}.png")
    if (hist / "keep.png").exists():
        shutil.copy2(hist / "keep.png", d / f"{n:04d}.keep.png")
    for old in _steps(hist, kind)[:-MAX_STEPS]:          # keep the newest MAX_STEPS
        old.unlink()
        old.with_name(old.stem + ".keep.png").unlink(missing_ok=True)


def _pop(hist: Path, kind: str, cut_path: Path) -> bool:
    """Restore the newest state from undo/ or redo/ (and remove it from there)."""
    steps = _steps(hist, kind)
    if not steps:
        return False
    step = steps[-1]
    keep = step.with_name(step.stem + ".keep.png")
    shutil.copy2(step, cut_path)
    cut_path.touch()                                      # keep it newer than the source photo
    (hist / "keep.png").unlink(missing_ok=True)           # the protect mask goes back with it
    if keep.exists():
        keep.replace(hist / "keep.png")
    step.unlink()
    return True


def undo_steps(cache_dir: Path, stem: str) -> int:
    hist = history_dir(Path(cache_dir), stem)
    return len(_steps(hist, "undo")) + (1 if (hist / "last.png").exists() else 0)


def redo_steps(cache_dir: Path, stem: str) -> int:
    return len(_steps(history_dir(Path(cache_dir), stem), "redo"))


def can_undo(cache_dir: Path, stem: str) -> bool:
    return undo_steps(cache_dir, stem) > 0


def can_redo(cache_dir: Path, stem: str) -> bool:
    return redo_steps(cache_dir, stem) > 0


def clear_history(cache_dir: Path, stem: str) -> None:
    shutil.rmtree(history_dir(cache_dir, stem), ignore_errors=True)


def keep_mask(cache_dir: Path, stem: str, size: tuple[int, int]) -> np.ndarray | None:
    """The protect mask (0..1 per pixel) at the cut-out's size, or None if nothing was restored."""
    path = history_dir(Path(cache_dir), stem) / "keep.png"
    if not path.exists():
        return None
    with Image.open(path) as im:
        im = im.convert("L")
        if im.size != tuple(size):
            im = im.resize(size, Image.BILINEAR)
        return np.asarray(im, np.float32) / 255.0


def editing_view(src: Path, cache_dir: Path, s: Settings, on: str = "background") -> Image.Image:
    """What you paint on: the cleaned cut-out at its own resolution (scaled to WORK_MAX),
    shown on the project's background or on a checkerboard."""
    rgba = cutout.load_cutout(cutout.cached_cutout(src, cache_dir), src)
    if s.has("cleanup"):
        rgba = cleanup.clean_cutout(rgba, rgba.convert("RGB"), s.min_part, s.dark_bg_threshold,
                                    keep=keep_mask(cache_dir, src.stem, rgba.size))
    if s.fine_edges:
        from .edges import refine_cutout
        rgba = refine_cutout(rgba)
    if max(rgba.size) > WORK_MAX:
        rgba.thumbnail((WORK_MAX, WORK_MAX), Image.LANCZOS)
    style = s.background if on == "background" and s.background != "transparent" else "checker"
    if style == "checker":
        from .sheets import on_checkerboard
        return on_checkerboard(rgba, cell=max(8, rgba.width // 80))
    return background.compose(rgba, style, s.custom_color, shadow=False,
                              gradient=(s.gradient_from, s.gradient_to, s.gradient_dir), image=s.bg_image)


def stroke_masks(layer: np.ndarray, size: tuple[int, int]) -> tuple[np.ndarray, np.ndarray]:
    """Split a painted RGBA layer into erase / restore weights (0..1) at the cut-out's size."""
    layer = np.asarray(Image.fromarray(layer.astype(np.uint8), "RGBA").resize(size, Image.BILINEAR), np.float32)
    rgb, a = layer[..., :3], layer[..., 3] / 255.0
    weight = np.clip(a / BRUSH_OPACITY, 0.0, 1.0)
    is_restore = rgb[..., 1] > rgb[..., 0]  # green beats red -> restore
    erase = np.where(~is_restore, weight, 0.0)
    restore = np.where(is_restore, weight, 0.0)
    return erase, restore


def apply_strokes(src: Path, cache_dir: Path, layers: list[np.ndarray]) -> bool:
    """Apply painted layers to the cached cut-out. Returns False if nothing was painted."""
    cut_path = cutout.cached_cutout(src, cache_dir)
    rgba = cutout.load_cutout(cut_path, src)  # an older cut-out is converted to sRGB here, once
    arr = np.asarray(rgba).copy()
    alpha = arr[..., 3].astype(np.float32)
    hist = history_dir(cache_dir, src.stem)
    old_keep = keep_mask(cache_dir, src.stem, rgba.size)
    keep = old_keep.copy() if old_keep is not None else np.zeros(alpha.shape, np.float32)
    changed = False
    for layer in layers or []:
        if layer is None or layer.ndim != 3 or layer.shape[2] != 4 or not layer[..., 3].any():
            continue
        erase, restore = stroke_masks(layer, rgba.size)
        alpha = alpha * (1.0 - erase)
        alpha = np.maximum(alpha, restore * 255.0)
        keep = np.maximum(keep * (1.0 - erase), restore)  # painting red over a restore un-protects it
        changed = True
    if not changed:
        return False

    hist.mkdir(parents=True, exist_ok=True)
    _migrate(hist)
    if not (hist / "ai.png").exists():
        shutil.copy2(cut_path, hist / "ai.png")
    _push(hist, "undo", cut_path)                         # the state before this apply
    shutil.rmtree(hist / "redo", ignore_errors=True)      # a new edit ends the redo chain
    arr[..., 3] = np.clip(alpha, 0, 255).astype(np.uint8)
    cutout.save_cutout(Image.fromarray(arr, "RGBA"), cut_path)
    if keep.any():
        Image.fromarray(np.clip(keep * 255 + 0.5, 0, 255).astype(np.uint8), "L").save(hist / "keep.png")
    else:
        (hist / "keep.png").unlink(missing_ok=True)
    return True


def undo(src: Path, cache_dir: Path) -> bool:
    """Go back one Apply. False if there is nothing to undo."""
    hist = history_dir(Path(cache_dir), src.stem)
    _migrate(hist)
    if not _steps(hist, "undo"):
        return False
    cut_path = cutout.cached_cutout(src, cache_dir)
    _push(hist, "redo", cut_path)
    return _pop(hist, "undo", cut_path)


def redo(src: Path, cache_dir: Path) -> bool:
    """Re-apply the last undone Apply. False if there is nothing to redo."""
    hist = history_dir(Path(cache_dir), src.stem)
    if not _steps(hist, "redo"):
        return False
    cut_path = cutout.cached_cutout(src, cache_dir)
    _push(hist, "undo", cut_path)
    return _pop(hist, "redo", cut_path)


def reset(src: Path, cache_dir: Path) -> bool:
    """Back to the untouched AI cut-out."""
    ai = history_dir(cache_dir, src.stem) / "ai.png"
    if not ai.exists():
        return False
    shutil.copy2(ai, cutout.cached_cutout(src, cache_dir))
    cutout.cached_cutout(src, cache_dir).touch()
    clear_history(cache_dir, src.stem)
    return True
