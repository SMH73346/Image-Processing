# Plinth

**Plinth** turns product photos into consistent, store-ready images: it cuts the product out, puts it on a studio background, frames it and exports it, a whole folder at a time. It runs fully offline. The originals are never modified.

(Plinth was called *Product Image Studio* up to v1.0.)

## The app (recommended)
Double-click **`Start.bat`**. The app opens in your browser. Keep the black window open while you use it, and close that window to stop the app.

The app follows the four stages of the work, left to right. The bar under the header always shows where you are and the next thing to do, with a button that takes you there.

| Stage | What you do there |
|---|---|
| **1 · Setup** → *Project* | Open a project, or create one: give it a name, pick the photo folder (Browse…) and optionally an output folder. You'll see how many images were found, how many are already cut out and how many are done. Photos that can't be read, or that share a name, are pointed out. **Manage this project** shows how much space each part takes, clears thumbnails, previews and old ZIPs, and lets you rename, duplicate (same photos and settings, sharing the cut-outs, for example an Amazon variant), archive or delete the project. Deleting never touches your original photos. |
| **1 · Setup** → *Settings & preview* | Pick a preset or tick the steps. Then set the background (picture tiles: studio greys, warm beige, pastels, dark studio, marble, linen, a colour sweep, a flat colour, a two-colour **gradient**, **your own picture**, or transparent), the shadow style (soft, floating or reflection), size and framing, and format. Less-used controls are under **Advanced**. A live before/after preview updates as you change things; drag the handle to compare. Changes are saved to the project automatically. "Save as preset" stores your own combination. Under the steps you choose the **AI model**: *Best quality* or *Faster* (about 2–3× quicker, slightly rougher edges; it downloads once when first used). Under Format, **Also save** adds extra copies of every image (for example JPG 1000 px for a marketplace) in their own sub-folders, and **Check results against** checks every result against Amazon's or Shopify's main-image rules. **Colour match** adjusts every photo's white balance and brightness to a reference photo you pick, so shots from different sessions look like one set. **Fine edges** makes the cut-out follow hair, fur and soft edges more closely. |
| **2 · Process** | Process all images, only those not done yet with the current settings, or a selection. It shows a progress bar, the time left (based on how fast this PC really is), the last finished image and a log, and Cancel stops after the current image. The run carries on if you close or reload the page; open this stage again to see it. Images that don't need the AI are processed several at a time. Tick **Watch the photo folder** to process new or changed photos automatically while the app is open (photos already there are left for you to start). **Recent runs** lists the last runs; each run's full log is saved in the project's `runs/` folder. |
| **3 · Check** → *Review* | Go through the results. You can filter by Not reviewed, Needs fix, Approved or Failed, and search by name. Click an image for a large before/after view and its details. Then **Approve** (A), **Needs fix** (F) with a note, or **Redo** it with the current settings (R), optionally redoing the AI cut-out as well. **← →** move between images, and approving or flagging moves on automatically. "Approve all shown" approves the whole current view. Re-processing an image resets its review. Above the image, choose **Slider**, **Side by side** or **Full resolution**. If a marketplace check is set, each image shows whether it passes and why not. Large projects show 120 images at a time, with Previous / Next 120 under the gallery. |
| **3 · Check** → *Touch-up* | Fix cut-outs by hand. Paint **red** over what should go, such as a reflection, and **green** over parts of the product the AI missed (what you restore is kept, even by the Clean up step). Then click **Apply**: the cut-out is updated and the final image is re-made in about 2 s. **Undo** and **Redo** step back and forward through the last 10 applies, and **Reset to AI cut-out** goes back to the original AI result. **Approve & next** approves the image and moves to the next flagged one. You can show the cut-out on the project background or on a checkerboard, and the mouse wheel zooms in for small details. From Review, press **T** to open the current image here. |
| **4 · Deliver** | Shows the total size saved. **Download as ZIP** packs all finished images (or only the approved ones) into one file to download, which works from any browser. You can also open the output folder, create before/after contact sheets, or export a CSV report. |
| **⚙ App** | The app version, AI model status and location, and "Load AI model now". |

The ☀ button at the top right switches between the dark and a light theme (your browser remembers it). The layout works from a large monitor down to a 768 px wide window: below about 1024 px the side panels stack above the images.

Each project lives in `projects/<name>/`. It holds the project settings, `status.json` (what's done and with which settings), thumbnails, previews, `review/` sheets and `report.csv`. Cut-outs and output go inside the project folder unless you choose other folders. The "Product Catalogue" project uses the existing `cutouts/` and `output/` folders.

Automatic previews never start the slow AI cut-out. For an image that hasn't been cut out yet, click **Refresh preview**.

Photos can be JPG, PNG, WebP, AVIF, TIFF, BMP or HEIC (iPhone). Colour profiles are converted to sRGB, and 16-bit images are handled.

## The five steps
Run all five steps, or any combination of them.

| # | Step | What it does | Speed |
|---|---|---|---|
| 1 | **Remove background** (`remove_bg`) | Cuts out the product with an AI model (BiRefNet). The results are cached in `cutouts/`. | about 30 s per image (AI) |
| 2 | **Clean up** (`cleanup`) | Removes detached reflection pieces, and the dark fringes left by dark backdrops | fast |
| 3 | **New background** (`background`) | Background: `grey` (Studio grey), `band` and `band_light` (Studio band 1 and 2), `light`, `floor` (Dark floor), `floor_deep` (Deep floor), `solid_grey`, `white`, `beige`, `pastel_pink`, `pastel_blue`, `pastel_mint`, `dark`, `marble`, `linen`, `colour_sweep`, `custom` colour, `gradient` (two colours, vertical, horizontal or radial), `image` (your own picture, filling the frame) or `transparent`. Optional shadow: `soft`, `floating` or `reflection` | fast |
| 4 | **Resize / frame** (`framing`) | A `square`, `4:5`, `3:4`, `2:3` or `16:9` canvas, or each photo's `original` shape, plus output size and product size. Cables cut off in the photo stay at the frame edge. | fast |
| 5 | **Convert / compress** (`export`) | Output format `webp`, `avif`, `jpg` or `png`, and quality | fast |

How the steps depend on each other:
- Steps 2 and 3 need a cut-out. If step 1 is off, saved cut-outs are used, and images without one are skipped.
- Without step 3 the result is transparent.
- JPG can't be transparent.
- With step 5 off, each image is saved in its original format.

## Presets
| Preset | Steps | Result |
|---|---|---|
| Shopify product (default) | all | Grey studio background, 2048 px square WebP |
| Light studio | all | Light-grey background, 2048 px square WebP |
| White marketplace | all | White background with a light shadow, JPG (Amazon or Google Shopping style) |
| Transparent PNG | 1, 2, 4, 5 | Cut-out on transparency, 2048 px square PNG |
| Re-background | 2, 3, 4, 5 | New background from saved cut-outs, with no AI and fast |
| Just compress | 4, 5 | Resize (never enlarge) and convert, with no cut-out |
| Etsy listing | all | Warm beige, 3000 px 4:3 JPG |
| eBay | all | White with a light shadow, 1600 px square JPG |
| Instagram 4:5 | all | Pastel pink with a floating shadow, 1080 × 1350 JPG |
| Pinterest 2:3 | all | Marble, 1000 × 1500 JPG |
| Google Shopping | all | White with a light shadow, 1500 px square JPG, product 85% of the frame |
| WooCommerce | all | Light grey, 1200 px square WebP |

Platforms change their recommendations, so check the platform's own help pages before relying on the marketplace sizes.

You can save your own presets with `core.save_preset(...)`; the GUI will have a "Save as preset" button. They're stored in `presets/`.

## Command line
Run these from this folder in PowerShell.

```powershell
.\.venv\Scripts\python.exe process.py                                   # Shopify product, all images
.\.venv\Scripts\python.exe process.py --list-presets
.\.venv\Scripts\python.exe process.py --preset "Transparent PNG" --out transparent
.\.venv\Scripts\python.exe process.py --preset "Just compress" --src "C:\photos" --out "C:\photos\web"
.\.venv\Scripts\python.exe process.py --bg white --format jpg            # override preset options
.\.venv\Scripts\python.exe process.py --bg custom --color "#1e2a3a" --no-shadow
.\.venv\Scripts\python.exe process.py --steps framing export --shape original --size 1600
.\.venv\Scripts\python.exe process.py --only transparent-usb-cable       # selected images (base names)
.\.venv\Scripts\python.exe process.py --recut --only <name>              # redo the AI cut-out
.\.venv\Scripts\python.exe compare.py output review                      # before/after contact sheets
.\.venv\Scripts\python.exe process.py --extra jpg:1000 webp:1024 --check amazon   # extra copies + check
.\.venv\Scripts\python.exe process.py --model birefnet-general-lite --workers 2   # faster AI, 2 at once
.\.venv\Scripts\python.exe process.py --bg image --bg-image "C:\photos\kitchen.jpg"     # your own background picture
.\.venv\Scripts\python.exe process.py --bg gradient --gradient "#fde2e4" "#cddafd" --gradient-dir radial
.\.venv\Scripts\python.exe process.py --bg marble --shadow-style reflection
```

Default folders:
- Source: `../Original Images`
- Cut-out cache: `cutouts/` (change it with `--cache`)
- Output: `output/` (change it with `--out`)

A cut-out is redone automatically when its source photo is newer than the cached version.

Quality defaults per format: WebP 85, AVIF 60, JPG 90. AVIF 60 looks about the same as WebP 85 and is about 25% smaller.

## Folders
- `app.py` puts the app together and starts it. It holds no screen logic itself.
- `screens/` has one module per screen (`project`, `settings`, `run`, `review`, `touchup`, `export`, `about`), plus `common.py` for what they share. Each module has its handlers, a `layout()` and a `wire()`.
- `services/jobs.py` runs a batch in the background and records every result. A run belongs to the app, not to a browser tab: reload the page or open 2 · Process again and you see its progress. `services/speed.py` keeps how long the AI really takes on this PC, for the time estimates.
- `core/` is the processing library, used by `process.py` and the app:
  - `settings.py`: all options, and the checks on each one (`Settings.field_errors`)
  - `presets.py`
  - `pipeline.py`: step order and checks
  - `cutout.py`, `cleanup.py`, `background.py`, `framing.py` and `export.py`: one file per step
  - `color.py`: every photo is converted to 8-bit sRGB (colour profiles and 16-bit images handled), and every output is tagged sRGB
  - `storage.py`: crash-safe JSON files (projects, status, presets)
  - `touchup.py`, `sheets.py`: hand edits to cut-outs, thumbnails and contact sheets
- `ui/` is the app's look, shared by every screen (design reference: `Design/`):
  - `tokens.json`: the brand name, colours, type sizes, spacing and radii, in one place
  - `theme.py`: the Gradio theme built from the tokens
  - `brand/favicon.svg`: the Plinth logo as the browser-tab icon
  - `html.py`: reusable panels (cards, notes, badges, path rows, progress, log …)
  - `layout.py`: reusable layout pieces (side panel, buttons with icons and key caps, button rows, image panels)
  - `icons.py`, `studio.css`, `studio.js`, and `fonts/` (IBM Plex, bundled so the app stays offline)
- `cutouts/`: cached AI cut-outs as transparent PNGs. Edit these to touch up an image (see below).
- `output/`: finished images.
- `review/`: before/after sheets.

## Manual touch-ups
The easiest way is the app's **Touch-up** screen (3 · Check). Its edits change the cut-out PNG in the cache. The untouched AI result is kept in `<cache>/_history/<name>/ai.png`, which is what "Reset" uses. Running the AI cut-out again (Redo with "Also redo the AI cut-out") replaces any manual edits.

You can also edit `cutouts/<name>.png` in Photopea or GIMP, then run `process.py --only <name>`.

## Online demo (hosted mode)
Plinth can also run as a public website: set `PLINTH_HOSTED=1`, or build the included `Dockerfile`. Each visitor gets a private workspace and uploads photos instead of choosing a folder. Workspaces are deleted a few hours after the last visit. See [docs/DEPLOY.md](docs/DEPLOY.md) for the limits, settings, and how to put it on Hugging Face Spaces or a small server.

## Portable package (recommended for another PC)
`..\_portable\Plinth-portable.zip` (about 1.2 GB) contains everything: Python, the libraries, the AI model, the Visual C++ runtime and the app. The other PC needs nothing installed and no internet.

1. Unzip it to a short path, for example `C:\Plinth`.
2. Double-click `Start.bat`. `README-FIRST.txt` inside the package explains the rest.

Each release on GitHub has this zip attached: pushing a tag `vX.Y.Z` builds it with `.github/workflows/release.yml`. [docs/INSTALL.md](docs/INSTALL.md) is a step-by-step guide for people who aren't technical. The landing page in `site/` is published to GitHub Pages by `.github/workflows/pages.yml`.

To rebuild the package after changing the app, run:

```powershell
.\.venv\Scripts\python.exe build_portable.py              # folder + zip in ..\_portable
.\.venv\Scripts\python.exe build_portable.py --no-zip     # folder only
```

The build includes any presets saved in `presets/`, but not your projects.

## Setting up on another PC (with an internet connection)
1. Install Python 3.12, for example with `winget install Python.Python.3.12`.
2. Copy this folder without `.venv`, `cutouts` and `output`. Keep the folder path short: Windows has trouble with paths over 260 characters.
3. Double-click `Setup.bat`. It creates `.venv`, installs the libraries in `requirements.txt` and downloads the AI model. This takes about 1 GB, one time only, and stores the model in `%USERPROFILE%\.rembg`.
4. After that, it works offline.

## Using a graphics card
The AI runs on the CPU. On a PC whose graphics card supports DirectML (most Windows 10/11 PCs), it can run there instead: replace ONNX Runtime with its DirectML build.

```powershell
.\.venv\Scripts\python.exe -m pip uninstall -y onnxruntime
.\.venv\Scripts\python.exe -m pip install onnxruntime-directml
```

⚙ App shows what the AI runs on. Set the environment variable `PLINTH_CPU_ONLY=1` to keep it on the CPU. Note that the DirectML build is usually a version or two behind the CPU one; see the measurements in CHANGELOG.md before switching.

## Tests
The tests need no AI model and no photos (they make small images in code), and never touch your `projects/` or `presets/` folders.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt     # once
.\.venv\Scripts\python.exe -m pytest
```

`tests/golden/` holds reference outputs. If you change how images look on purpose, refresh them with `pytest tests/test_pipeline.py --update-golden` and check the new images before committing.

## How it was made
I built this with AI assistance (Claude Code). I decided the design and the approach: what the
tool does, the six-tab workflow, the processing steps and how they fit together. The AI helped
write the code.

Built for a real product catalogue; the client's name, photos and folders are not in this repo.
