# Changelog

Each release is a tag `vX.Y.Z` on GitHub, and its section below is the release notes.
Versions follow `MAJOR.MINOR.PATCH`: fixes raise PATCH, new features raise MINOR, and changes that break existing projects or presets raise MAJOR.

## [Unreleased]

## [2.1.0] - 2026-12-03
Version 2.1 tells you the next step on every screen, adds many more backgrounds and marketplace presets, and is the first version you can download from GitHub's Releases page. It also brings project housekeeping, colour match, fine edges, a light theme and graphics-card support. Existing projects, cut-outs and presets keep working.

### Always a clear next step
- **Next-step bar** under the header: the four stages (✓ when done) and the one thing to do next, with a button that opens the right screen: *Choose the look*, *Process images*, *Review results*, *Fix them*, *Download images*. On the screen where that step happens, it tells you how instead, for example the A / F keys on Review.
- **Empty screens explain themselves:** Review, Touch-up and Deliver say why they're empty and link to the step that fills them.

### More backgrounds and presets
- **Your own background picture:** upload any image (a texture, a scene, a brand backdrop). It fills the frame, and it's kept in the project folder.
- **Gradient:** two colours, vertical, horizontal or radial.
- **New studio scenes:** warm beige, three pastels, dark studio, marble, linen, and a colour sweep in your own colour.
- **Shadow styles:** soft (as before), *floating* (a drop shadow under a hovering product) or *reflection* (a glossy floor).
- **Marketplace presets:** Etsy listing, eBay, Instagram 4:5, Pinterest 2:3, Google Shopping and WooCommerce. Also a 4:3 shape and a JPG 1080 px extra copy for social posts.
- **Simpler Settings:** backgrounds are picture tiles, and the less-used controls are under *Advanced*.
- Command line: `--bg-image`, `--gradient`, `--gradient-dir` and `--shadow-style`.

### Ready for an online demo (not running yet)
- **Hosted mode** (`PLINTH_HOSTED=1`, set by the new `Dockerfile`): Plinth as a public website. Each visitor has a private workspace (projects, presets and runs) that survives reloads and restarts, uploads photos instead of choosing a folder, and downloads the results as a ZIP. Workspaces are deleted 6 hours after the last visit. Runs from all visitors share the server through a queue. Folder buttons, the watch folder and server paths are hidden. Limits and set-up: `docs/DEPLOY.md`.
- The desktop app works exactly as before.

### Download and install
- **Release workflow:** pushing a tag `vX.Y.Z` builds the portable package on GitHub and attaches `Plinth-portable.zip` to the release. `build_portable.py` no longer depends on one PC.
- **Landing page** in `site/`, published to GitHub Pages, and an install guide for non-technical users in `docs/INSTALL.md`.

### Fixes
- Deliver said "-317% smaller" when the results were larger than the originals. It now says how much larger they are.

### Looking after projects
- **Manage this project** (Setup → Project): see how much space each part takes; clear thumbnails, previews and old ZIPs; rename (the folder and saved paths move along), duplicate (same photos and settings, sharing the cut-outs: no AI work repeated), archive (hidden from the list until *Show archived projects*), or delete (type the name to confirm; original photos are never touched, and cut-outs another project shares are kept).
- **Run history:** every run saves its full log in the project's `runs/` folder, and 2 · Process lists the recent runs.

### Better images
- **Colour match:** pick a reference photo, and every photo's white balance and brightness are adjusted so its backdrop matches the reference's. Shots from different sessions or light then look like one set. A strength slider sets how much.
- **Fine edges:** the cut-out's edge follows hair, fur, fringes and soft edges more closely (a guided filter; under a second per image, and it works on existing cut-outs). rembg's own alpha matting was tried first but needed about 2 GB of memory for one 1200 × 900 photo.

### Light theme
- ☀ in the header switches between the dark and a new light theme; the browser remembers the choice.

### Graphics card
- The AI uses the graphics card through DirectML when the `onnxruntime-directml` build is installed (see README), and the ⚙ App screen says what it runs on. If the card runs out of memory, that image is redone on the CPU and the CPU is used from then on.
- Measured on the development PC (Intel UHD integrated graphics, 1 GB): DirectML loaded but ran out of memory on every image, so the CPU stays the default. One 1200 × 900 photo on the CPU: *Faster* model 19 s, *Best quality* 41–58 s.

## [2.0.0] - 2026-12-02
Product Image Studio is now **Plinth**. Version 2 makes the app safe with real-world folders, rebuilds the look and layout, and adds the tools a catalogue team needs to check and deliver images. Existing projects, cut-outs and presets keep working, and images already done stay done.

### Faster, and fit for big catalogues
- **Choice of AI model:** *Best quality* (BiRefNet, as before) or *Faster* (BiRefNet lite). The faster one downloads once, the first time it's used.
- **Several images at once:** images that don't need the AI are processed in parallel (8 images: 15 s → 5 s on the test PC). The AI ones still run one by one, since the model already uses every core.
- **Review stays quick with thousands of images:** the gallery shows 120 at a time (Previous / Next 120), and each click does far less disk work (2,000 images: 1.65 s → 0.45 s per click).

### Check and deliver
- **Compare modes in Check:** Slider, Side by side, or the Full-resolution result.
- **Marketplace checks:** check every result against Amazon's main-image rules (pure white background, product fills at least 85%, at least 1000 px, accepted formats) or Shopify's (square, size and file limits). Each image shows whether it passes and why not, and Deliver and the CSV report count them. The *White marketplace* preset now passes the Amazon check by itself (product fill 87%, centred so the shadow stays off the edge).
- **Extra copies per run:** for example a JPG 1000 px for a marketplace beside the main WebP, each in its own sub-folder (`jpg-1000/`) and included in the ZIP.
- **Watch folder:** tick it in 2 · Process and new or changed photos are processed automatically while the app is open.
- **Command line:** `--extra`, `--check`, `--model` and `--workers`.


### More you can do
- **Download as ZIP** in 4 · Deliver: all finished images, or only the approved ones, in one file. It works from any browser, not just through Explorer on this PC.
- **Undo and Redo several steps** in Touch-up: the last 10 applies, per image. Older single-step histories keep working.
- **More photo formats:** TIFF, BMP and HEIC (iPhone) photos are read like the others. With Convert off, TIFF and BMP are saved as PNG and HEIC as JPG.
- **Aspect ratios:** besides Square and Original shape, the frame can be 4:5, 3:4, 2:3 or 16:9 (social posts, marketplace portrait images, banners).
- **Delete a saved preset**, and a preset can no longer be overwritten by one whose name differs only in capitals or punctuation (`My Test` vs `my-test`).

### Faster
- Transparent WebP output is about 10× faster (method 5 instead of 6, about 1 KB larger at 2048 px).
- Backgrounds use half the memory, and Clean up no longer decodes the full photo a second time.
- Review's counts and filters use one rule, so an image whose result file was deleted counts as failed in both.

### The app is now Plinth
- **New name and look:** Plinth, with its own logo and browser-tab icon, a warm amber accent on the dark studio background, and a slightly larger 14 px text size. Warnings are orange, so they don't look like the accent.
- **Four stages instead of seven tabs:** 1 · Setup (Project, and Settings & preview), 2 · Process, 3 · Check (Review, and Touch-up), 4 · Deliver. ⚙ App sits apart on the right.
- **Works in smaller windows:** down to 768 px wide the panels stack, the header folds, and long folder paths are shortened from the start (hover shows the full path).
- **Every slow action says what it's doing:** Refresh preview, Redo and Load AI model show a working message with the expected time.
- **Honest time estimates:** the app times each AI cut-out and model load on this PC and uses that, instead of assuming 30 s.
- All colours, sizes and the name live in `ui/tokens.json`. The portable package is now `Plinth-portable.zip`.

### Improvements
- **Colours stay true.** Photos with a colour profile (Adobe RGB, Display P3, CMYK) are converted to sRGB instead of losing the profile, and every output is tagged sRGB. Cut-outs made earlier are converted when they are used, so no AI re-run is needed.
- **16-bit photos work.** They used to come out white; they are now scaled to 8 bits.
- **What you restore in Touch-up stays.** Green brush strokes are remembered, and the Clean up step no longer removes a restored part that isn't attached to the product. Painting red over it, Undo and Reset all update this too.
- **Every setting is checked** before a run (size, quality, product size, colours and the rest), with a message saying what is allowed. Typing text into Output size no longer causes an error in the background.
- **A run's progress shows again after a page reload.** Open the Run tab and it picks up the run that's going, or shows how the last one ended.
- Gradio's temporary copies of images are cleared after a day.

### Fixes
- **A photo that can't be read no longer blocks the project.** It shows a "Can't read this image" tile and fails on its own in a run; before, the project wouldn't open and every panel showed "Error".
- **Review's before/after shows the original again** when the photo and its result have the same file name (for example `item.jpg` → `item.jpg`). Before, both sides showed the result.
- **Photos that share a name** (`dup.jpg` and `dup.png`) are skipped with a message, and the Project page lists them, instead of overwriting each other's cut-out, result and status.
- **The file name pattern is checked** before a run: it must contain `{name}`, can use no other field, and can't contain folders, `..` or characters Windows doesn't allow. Before, `product` saved every image to one file and `../` saved outside the output folder.
- **Project, status and preset files are saved crash-safely** (a temporary file swapped in, with a `.bak` of the last good version). A damaged file is restored from its backup and kept as `*.corrupt-<time>`; a broken preset file is skipped instead of stopping the app.
- **A run keeps saving its results if the page is closed or reloaded**, and a second run can't start next to it. Cancel stays clickable, so a run that's still going can be stopped after a reload.
- Status updates from a run and from Review no longer overwrite each other.
- Saving several images at once could, very occasionally, report "would be saved outside the output folder" for a new output folder; the check no longer depends on whether the folder exists yet.
- The portable build now includes every AI model on the PC and finds them where the app does (REMBG_HOME).

### Development
- `app.py` is split into one module per tab in `screens/`, and the batch run moved to `services/jobs.py`. The portable build includes both folders.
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
