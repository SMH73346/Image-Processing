"""Runs the selected steps for one image or a whole batch."""
import os
import string
import threading
import time
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable


from . import background, cleanup, color, colormatch, cutout, edges, export, framing, touchup
from .settings import STEPS, Settings, extra_folder, parse_extra

from .color import HEIF

# photos the app reads: the web formats, plus TIFF and BMP from scanners and editors, and HEIC/HEIF
# from iPhones (when pillow-heif is installed)
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".avif", ".tif", ".tiff", ".bmp"} | (
    {".heic", ".heif"} if HEIF else set())


@dataclass
class ImageResult:
    src: Path
    out: Path | None = None
    ok: bool = False
    message: str = ""
    seconds: float = 0.0
    used_ai: bool = False       # the AI model ran for this image (not taken from the cache)
    extras: list = field(default_factory=list)   # extra copies saved next to the main output


def find_images(src_dir: Path, only: Iterable[str] | None = None) -> list[Path]:
    """Image files in a folder, sorted; optionally only the given base names."""
    # os.scandir knows which entries are files without a separate disk check per file (fast on Windows)
    with os.scandir(src_dir) as it:
        files = sorted(Path(e.path) for e in it
                       if os.path.splitext(e.name)[1].lower() in IMAGE_EXTS and e.is_file())
    if only:
        wanted = set(only)
        files = [p for p in files if p.stem in wanted]
    return files


def same_name_files(src: Path) -> list[Path]:
    """Other supported images in the same folder with the same base name (e.g. dup.png next to
    dup.jpg). Cut-outs, outputs and status are keyed by the base name, so these would overwrite
    each other."""
    src = Path(src)
    found = []
    for ext in sorted(IMAGE_EXTS):
        for variant in {ext, ext.upper()}:
            q = src.with_suffix(variant)
            try:
                if q.exists() and not os.path.samefile(q, src) and q not in found:
                    found.append(q)
            except OSError:
                continue
    if found:  # rare: list the folder once to report the names as they are spelled on disk
        actual = {p.name.lower(): p for p in src.parent.iterdir()}
        found = [actual.get(q.name.lower(), q) for q in found]
    return found


def duplicate_names(files: Iterable[Path]) -> dict[str, list[str]]:
    """{base name: [file names]} for every base name used by more than one file."""
    groups: dict[str, list[str]] = {}
    for f in files:
        groups.setdefault(Path(f).stem.lower(), []).append(Path(f).name)
    return {stem: names for stem, names in groups.items() if len(names) > 1}


# characters Windows doesn't allow in file names, plus path separators
_BAD_NAME_CHARS = set('<>:"|?*/\\')


def check_name_pattern(pattern: str) -> str | None:
    """Why the output file name pattern can't be used, or None if it is fine. The only field is
    {name}; the result must stay a plain file name inside the output folder."""
    if not pattern or not pattern.strip():
        return "The file name pattern is empty."
    try:
        fields = list(string.Formatter().parse(pattern))
    except ValueError as e:
        return f"The file name pattern has an unmatched brace ({e})."
    names = [f for _, f, _, _ in fields if f is not None]
    if "name" not in names:
        return "The file name pattern must contain {name}, or every image is saved to the same file."
    for _, field, spec, conv in fields:
        if field is not None and (field != "name" or spec or conv):
            return f"The file name pattern can only use {{name}}, not {{{field}{'!' + conv if conv else ''}{':' + spec if spec else ''}}}."
    bad = sorted(_BAD_NAME_CHARS & set(pattern))
    if bad:
        return f"The file name pattern can't contain {' '.join(bad)} (no folders or special characters)."
    if ".." in pattern or pattern.strip() != pattern or pattern.endswith("."):
        return "The file name pattern can't contain '..' or start or end with spaces or a dot."
    return None


def needs_cutout(s: Settings) -> bool:
    return s.has("remove_bg") or s.has("cleanup") or s.has("background")


def result_is_transparent(s: Settings) -> bool:
    if not needs_cutout(s):
        return False
    return not s.has("background") or s.background == "transparent"


def validate(s: Settings) -> tuple[list[str], list[str]]:
    """Check a step combination. Returns (errors that block running, warnings to show)."""
    errors, warnings = [], []
    unknown = [st for st in s.steps if st not in STEPS]
    if unknown:
        errors.append(f"Unknown step(s): {', '.join(unknown)}")
    if not s.steps:
        errors.append("Select at least one step.")
    errors += s.field_errors()
    pattern_error = check_name_pattern(s.name_pattern)
    if pattern_error:
        errors.append(pattern_error)
    fmt = s.format if s.has("export") else None
    if result_is_transparent(s) and fmt == "jpg":
        errors.append("JPG can't be transparent. Choose PNG, WebP or AVIF, or pick a background.")
    if (s.has("cleanup") or s.has("background")) and not s.has("remove_bg"):
        warnings.append("Remove background is off: saved cut-outs will be used, "
                        "and images without one will be skipped.")
    if s.has("background") and s.background == "transparent" and s.shadow:
        warnings.append("The reflection will be saved semi-transparent." if s.shadow_style == "reflection"
                        else "The shadow will be saved as a semi-transparent layer.")
    if not s.has("export"):
        warnings.append("Convert is off: images are saved in their original format at high quality.")
    if result_is_transparent(s) and any(str(e).lower().startswith("jpg:") for e in s.extras):
        warnings.append("JPG extra outputs can't be transparent: they are put on white.")
    if s.has("remove_bg") and s.has("framing") and isinstance(s.size, int) and s.size > s.seg_max:
        warnings.append(f"The output ({s.size} px) is larger than the cut-out ({s.seg_max} px), "
                        "so large photos are enlarged slightly.")
    return errors, warnings


def process_image(src: Path, s: Settings, cache_dir: Path, out_dir: Path,
                  force_recut: bool = False) -> ImageResult:
    t0 = time.time()
    res = ImageResult(src=src)
    try:
        twins = same_name_files(src)
        if twins:
            raise RuntimeError(f"Another photo has the same name ({', '.join(t.name for t in twins)}). "
                               "Rename one of them: they would overwrite each other's result.")
        if needs_cutout(s):
            cut_path = cutout.cached_cutout(src, cache_dir)
            if s.has("remove_bg") and (force_recut or not cutout.is_cached(src, cache_dir)):
                cutout.save_cutout(cutout.cut_out(src, s.model, s.seg_max), cut_path)
                touchup.clear_history(Path(cache_dir), src.stem)  # old touch-up backups no longer apply
                res.used_ai = True
            if not cut_path.exists():
                raise RuntimeError("no saved cut-out; turn on Remove background")
            rgba = cutout.load_cutout(cut_path, src)

            if s.has("cleanup"):
                # the cut-out holds the photo's own pixels: no need to decode the full photo again
                rgba = cleanup.clean_cutout(rgba, rgba.convert("RGB"), s.min_part, s.dark_bg_threshold,
                                            keep=touchup.keep_mask(Path(cache_dir), src.stem, rgba.size))

            if s.fine_edges:
                rgba = edges.refine_cutout(rgba)

            if s.match_reference:                          # colours matched before the backdrop is replaced
                rgba = colormatch.match(rgba, colormatch.reference_rgb(Path(s.match_reference), Path(cache_dir)),
                                        s.match_strength)

            if s.has("framing"):
                cw, ch = framing.canvas_size(rgba.width, rgba.height, s.size, s.shape)
                layer = framing.place_product(rgba, cw, ch, s.fill, s.center_y, s.max_upscale,
                                              s.keep_edges, s.edge_tol)
            else:
                layer = rgba

            if s.has("background"):
                img = background.compose(layer, s.background, s.custom_color, s.shadow, s.shadow_strength,
                                         s.shadow_style, (s.gradient_from, s.gradient_to, s.gradient_dir),
                                         s.bg_image)
            else:
                img = layer  # transparent cut-out
        else:
            img = color.open_image(src, keep_alpha=True)  # upright, 8-bit sRGB, alpha kept
            if s.match_reference:
                img = colormatch.match(img, colormatch.reference_rgb(Path(s.match_reference), Path(cache_dir)),
                                       s.match_strength)
            if s.has("framing"):
                img = framing.frame_image(img, s.size, s.shape, s.pad_color)

        fmt = s.format if s.has("export") else export.source_format(src)
        quality = s.quality if s.has("export") else 95
        res.out = export.output_path(Path(out_dir), src, fmt, s.name_pattern)
        export.save(img, res.out, fmt, quality)
        for spec in s.extras:
            res.extras.append(save_extra(img, spec, src, Path(out_dir), s))
        res.ok = True
        res.message = f"{res.out.stat().st_size // 1024} KB" + (f" + {len(res.extras)} extra" if res.extras else "")
    except Exception as e:  # report and keep going
        res.message = str(e) or e.__class__.__name__
    res.seconds = time.time() - t0
    return res


def default_workers() -> int:
    """How many images without AI work to process at once: most of the CPU, leaving one core free."""
    return max(1, min(4, (os.cpu_count() or 2) - 1))


def needs_ai(src: Path, s: Settings, cache_dir: Path, force_recut: bool = False) -> bool:
    return s.has("remove_bg") and (force_recut or not cutout.is_cached(src, Path(cache_dir)))


def save_extra(img, spec: str, src: Path, out_dir: Path, s: Settings) -> Path:
    """One extra copy of a finished image: scaled down (never up) so its long side is the extra's
    size, in its own format and sub-folder (e.g. output/jpg-1000/name.jpg)."""
    from PIL import Image
    fmt, size = parse_extra(spec)
    if size and max(img.size) > size:
        k = size / max(img.size)
        img = img.resize((max(1, round(img.width * k)), max(1, round(img.height * k))), Image.LANCZOS)
    path = export.output_path(out_dir / extra_folder(spec), src, fmt, s.name_pattern)
    export.save(img, path, fmt, export_quality(fmt, s))
    return path


def export_quality(fmt: str, s: Settings) -> int:
    """The main output's quality when it's the same format, else the format's recommended one."""
    from .settings import DEFAULT_QUALITY
    return s.quality if s.has("export") and s.format == fmt else DEFAULT_QUALITY[fmt]


def run_batch(files: list[Path], s: Settings, cache_dir: Path, out_dir: Path, force_recut: bool = False,
              on_progress: Callable[[int, int, ImageResult], None] | None = None,
              should_cancel: Callable[[], bool] | None = None,
              workers: int | None = None) -> list[ImageResult]:
    """Process files. on_progress(count_done, total, result) is called after each image, one call at a
    time; should_cancel() is checked before each image starts (images already started finish).

    Images that need no AI (their cut-out is cached, or no cut-out is needed) are processed `workers`
    at a time, first; images that need the AI follow one by one, since the model already uses every
    CPU core. workers=1 keeps the original one-by-one order."""
    errors, _ = validate(s)
    if errors:
        raise ValueError(" ".join(errors))
    workers = default_workers() if workers is None else max(1, workers)
    cache_dir, out_dir = Path(cache_dir), Path(out_dir)
    results: list[ImageResult] = []
    lock = threading.Lock()

    def report(r: ImageResult) -> None:
        with lock:
            results.append(r)
            if on_progress:
                on_progress(len(results), len(files), r)

    def cancelled() -> bool:
        return bool(should_cancel and should_cancel())

    if workers == 1:
        for src in files:
            if cancelled():
                break
            report(process_image(src, s, cache_dir, out_dir, force_recut))
        return results

    fast = [f for f in files if not needs_ai(f, s, cache_dir, force_recut)]
    slow = [f for f in files if f not in set(fast)]
    with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="image") as pool:
        pending = set()
        queue = list(fast)
        while queue or pending:
            while queue and len(pending) < workers and not cancelled():
                src = queue.pop(0)
                pending.add(pool.submit(process_image, src, s, cache_dir, out_dir, force_recut))
            if not pending:
                break
            done, pending = wait(pending, return_when=FIRST_COMPLETED)
            for fut in done:
                report(fut.result())
    for src in slow:
        if cancelled():
            break
        report(process_image(src, s, cache_dir, out_dir, force_recut))
    return results
