"""Built-in and user-saved presets (a named Settings)."""
import re
from pathlib import Path

from .settings import Settings
from .storage import read_json, write_json

PRESET_DIR = Path(__file__).resolve().parent.parent / "presets"

ALL = ["remove_bg", "cleanup", "background", "framing", "export"]

_BUILTIN = {
    "Shopify product": dict(steps=ALL, background="grey", size=2048, shape="square",
                            format="webp", quality=85),
    "Light studio": dict(steps=ALL, background="light", size=2048, shape="square",
                         format="webp", quality=85),
    # Amazon: the product fills at least 85% of the frame (0.87), centred (0.5) so the soft shadow
    # stays clear of the bottom edge, which must stay pure white
    "White marketplace": dict(steps=ALL, background="white", shadow=True, shadow_strength=0.6,
                              size=2048, shape="square", format="jpg", quality=90, fill=0.87,
                              center_y=0.5, check="amazon"),
    "Transparent PNG": dict(steps=["remove_bg", "cleanup", "framing", "export"], background="transparent",
                            shadow=False, size=2048, shape="square", format="png"),
    "Re-background": dict(steps=["cleanup", "background", "framing", "export"], background="grey",
                          size=2048, shape="square", format="webp", quality=85),
    "Just compress": dict(steps=["framing", "export"], size=2048, shape="original",
                          format="webp", quality=85),
    # marketplaces and social (v2.1). Sizes follow each platform's published recommendation; check
    # its help pages before relying on them, since platforms change them.
    # Etsy: 4:3 landscape listing photos, at least 2000 px wide (3000 x 2250 shown sharp on zoom)
    "Etsy listing": dict(steps=ALL, background="beige", size=3000, shape="4:3", fill=0.8,
                         format="jpg", quality=90),
    # eBay: 1600 px on the long side recommended (500 px minimum), white or plain backdrop
    "eBay": dict(steps=ALL, background="white", shadow=True, shadow_strength=0.6, size=1600,
                 shape="square", fill=0.85, center_y=0.5, format="jpg", quality=90),
    # Instagram feed portrait: 1080 x 1350 (4:5)
    "Instagram 4:5": dict(steps=ALL, background="pastel_pink", shadow_style="floating", size=1350,
                          shape="4:5", fill=0.72, center_y=0.48, format="jpg", quality=90),
    # Pinterest standard pin: 1000 x 1500 (2:3)
    "Pinterest 2:3": dict(steps=ALL, background="marble", size=1500, shape="2:3", fill=0.7,
                          format="jpg", quality=90),
    # Google Shopping (Merchant Center): plain white background, product 75-90% of the image,
    # 800 px or more recommended; no watermarks or borders
    "Google Shopping": dict(steps=ALL, background="white", shadow=True, shadow_strength=0.5, size=1500,
                            shape="square", fill=0.85, center_y=0.5, format="jpg", quality=90),
    # WooCommerce: square catalogue images; WordPress serves WebP, 1200 px covers zoom on most themes
    "WooCommerce": dict(steps=ALL, background="light", size=1200, shape="square",
                        format="webp", quality=85),
}


def _dir(preset_dir: Path | None) -> Path:
    # looked up at call time (not as a default argument), so PRESET_DIR can be redirected
    if preset_dir is not None:
        return Path(preset_dir)
    from . import projects
    if projects.workspace_resolver is not None:       # hosted demo: each visitor saves their own presets
        return projects.projects_dir().parent / "presets"
    return PRESET_DIR


def builtin_presets() -> dict[str, Settings]:
    return {name: Settings.from_dict(d) for name, d in _BUILTIN.items()}


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "preset"


def _read(path: Path) -> dict | None:
    """A saved preset file, or None if it can't be used (a broken file never stops the app)."""
    try:
        data = read_json(path)
        if isinstance(data, dict) and isinstance(data.get("settings"), dict):
            return data
    except Exception:
        pass
    print(f"Warning: skipped a preset file that can't be read: {path}")
    return None


def list_presets(preset_dir: Path | None = None) -> list[str]:
    preset_dir = _dir(preset_dir)
    names = list(_BUILTIN)
    if preset_dir.exists():
        for p in sorted(preset_dir.glob("*.json")):
            data = _read(p)
            if data is None:
                continue
            name = data.get("name", p.stem)
            if name not in names:
                names.append(name)
    return names


def load_preset(name: str, preset_dir: Path | None = None) -> Settings:
    if name in _BUILTIN:
        return Settings.from_dict(_BUILTIN[name])
    path = _dir(preset_dir) / f"{_slug(name)}.json"
    data = _read(path) if path.exists() else None
    if data is None:
        raise KeyError(f"preset not found: {name}")
    return Settings.from_dict(data["settings"])


def save_preset(name: str, settings: Settings, preset_dir: Path | None = None) -> Path:
    """Save (or update) a preset. Names that differ only in capitals or punctuation share a file
    name, so saving 'my-test' would silently replace 'My Test': that is refused instead."""
    name = name.strip()
    if any(_slug(name) == _slug(b) for b in _BUILTIN):
        raise ValueError(f"'{name}' is too close to a built-in preset's name; choose another name")
    path = _dir(preset_dir) / f"{_slug(name)}.json"
    existing = _read(path) if path.exists() else None
    if existing and existing.get("name", name) != name:
        raise ValueError(f"A preset called '{existing['name']}' already exists with a name that close; "
                         "choose another name, or select that preset to update it")
    data = settings.to_dict()
    data.pop("match_reference", None)   # a reference photo belongs to one project, not to a preset
    data.pop("bg_image", None)          # ... and so does an uploaded background picture
    write_json(path, {"name": name, "settings": data})
    return path


def delete_preset(name: str, preset_dir: Path | None = None) -> None:
    """Delete a saved preset (built-in ones can't be deleted)."""
    if name in _BUILTIN:
        raise ValueError(f"'{name}' is built in and can't be deleted")
    path = _dir(preset_dir) / f"{_slug(name)}.json"
    data = _read(path) if path.exists() else None
    if data is None or data.get("name", name) != name:
        raise KeyError(f"preset not found: {name}")
    path.unlink()
    from .storage import backup_path
    backup_path(path).unlink(missing_ok=True)
