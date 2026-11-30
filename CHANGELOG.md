# Changelog

Each release is a tag `vX.Y.Z` on GitHub, and its section below is the release notes.
Versions follow `MAJOR.MINOR.PATCH`: fixes raise PATCH, new features raise MINOR, and changes that break existing projects or presets raise MAJOR.

## [Unreleased]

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
