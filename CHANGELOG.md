# Changelog

Each release is a tag `vX.Y.Z` on GitHub, and its section below is the release notes.
Versions follow `MAJOR.MINOR.PATCH`: fixes raise PATCH, new features raise MINOR, and changes that break existing projects or presets raise MAJOR.

## [Unreleased]

### Fixes
- **A photo that can't be read no longer blocks the project.** It shows a "Can't read this image" tile and fails on its own in a run; before, the project wouldn't open and every panel showed "Error".
- **Review's before/after shows the original again** when the photo and its result have the same file name (for example `item.jpg` → `item.jpg`). Before, both sides showed the result.
- **Photos that share a name** (`dup.jpg` and `dup.png`) are skipped with a message, and the Project page lists them, instead of overwriting each other's cut-out, result and status.
- **The file name pattern is checked** before a run: it must contain `{name}`, can use no other field, and can't contain folders, `..` or characters Windows doesn't allow. Before, `product` saved every image to one file and `../` saved outside the output folder.
- **Project, status and preset files are saved crash-safely** (a temporary file swapped in, with a `.bak` of the last good version). A damaged file is restored from its backup and kept as `*.corrupt-<time>`; a broken preset file is skipped instead of stopping the app.
- **A run keeps saving its results if the page is closed or reloaded**, and a second run can't start next to it. Cancel stays clickable, so a run that's still going can be stopped after a reload.
- Status updates from a run and from Review no longer overwrite each other.

### Development
- A pytest suite (`tests/`, no AI model needed) with golden images that pin the look of the output, and a GitHub Actions workflow that runs it on Windows. Install with `requirements-dev.txt`.

## [1.0.0] - 2026-11-30
First release.

### Features
- **Batch processing in five steps:** AI background removal (BiRefNet, runs offline on the CPU), clean-up of reflections and dark fringes, a new background with a soft shadow, framing (square or original shape), and export to WebP, AVIF, JPG or PNG.
- **Backgrounds:** Studio grey, Studio band 1 and 2, Light grey, Dark floor, Deep floor, Solid grey, White, Transparent and a custom colour.
- **Projects:** each one has its own photo folder, output folder, settings and status, so only images that aren't done yet need to run again.
- **Presets:** six built-in presets, and you can save your own.
- **Live before/after preview** while you change settings.
- **Review:** filter and search, before/after view, keyboard shortcuts (A, F, R, T, ← →), and notes on images that need a fix.
- **Touch-up:** paint red to remove and green to restore, with Undo and Reset to the AI cut-out.
- **Export:** before/after contact sheets and a CSV report.
- **The ⚙ App tab** shows the version and the AI model status.
- **Command line** (`process.py`) and a **portable package** for another Windows PC.
