"""Plinth core: the processing steps, shared by the command line and the GUI."""
__version__ = "2.0.0"   # also the release tag (vX.Y.Z) and the CHANGELOG.md heading

from .settings import STEPS, Settings
from .presets import builtin_presets, delete_preset, list_presets, load_preset, save_preset
from .pipeline import ImageResult, find_images, process_image, run_batch, validate

__all__ = [
    "__version__", "STEPS", "Settings", "builtin_presets", "delete_preset", "list_presets", "load_preset", "save_preset",
    "ImageResult", "find_images", "process_image", "run_batch", "validate",
]
