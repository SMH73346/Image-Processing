# Plinth: test checklist

Each line says what to do, and after the → what you should see. Tick each box as you go. To keep the real **Product Catalogue** project untouched, most tests use a small **Test** project; section 0 sets it up.

If anything doesn't match the expected result, note the step number and what you saw.

---

## 0. Setup
- [ ] **1.** In File Explorer, make a folder `C:\Users\Muhammad\Catalogue-Project\Test Photos`. Copy in 5 photos from `Original Images`: two cables, one boxed product (e.g. `boxed-product`), one close-up (e.g. `speaker-cable-closeup`) and one small accessory.
- [ ] **2.** Double-click `Image Processing\Start.bat` → a black window opens and your browser shows **Plinth** in the dark theme, with the amber Plinth icon on the browser tab.
- [ ] **3.** Look at the header → "Offline" and "AI model on disk" badges, and **Product Catalogue** is open.

## 1 · Setup → Project
- [ ] **4.** The summary for Product Catalogue → "172 images found · 172 already cut out · 172 done with the current settings", and a thumbnail gallery.
- [ ] **5.** Open **New project**. Enter the name `Test`, click **Browse…** next to Source folder and pick `Test Photos`, leave Output empty, then click **Create project**.
  - The Browse dialog may open *behind* the browser; check the taskbar.
  - → You see a "Project 'Test' created" message, "5 images found · 0 already cut out", and a note that about 2:30 of AI work is needed.
- [ ] **6.** Click **Open source folder** → File Explorer opens `Test Photos`.
- [ ] **7.** Try **Create project** again with the same name → error: "A project called 'Test' already exists".

## 1 · Setup → Settings & preview
- [ ] **8.** The preview shows "This image hasn't been cut out yet. Click Refresh preview…" → this is correct; the AI never starts by itself.
- [ ] **9.** Click **Refresh preview** → after about 40 s the first time (loading the model plus the cut-out), a before/after slider appears. Drag the handle.
- [ ] **10.** Click each background style: **Studio grey, Studio band, Studio band 2, Light grey, Dark floor, Deep floor, Solid grey, White, Transparent, Custom colour**. Pick a colour for Custom → the preview updates within a few seconds each time.
- [ ] **11.** Untick **Soft shadow**, then move **Shadow strength** → the shadow disappears, then gets stronger or weaker.
- [ ] **12.** Switch **Shape** to Original shape, set **Output size** to 1024, and move **Product size** → the preview's shape and size change.
- [ ] **13.** Choose **Transparent**, then format **JPG** → a red error saying "JPG can't be transparent", and the preview stops.
- [ ] **14.** Click each format: **WebP / AVIF / JPG / PNG** → Quality jumps to 85, 60, 90 or 100.
- [ ] **15.** Type `My test` in "New preset name" and click **Save as preset** → it appears in the Preset dropdown.
- [ ] **16.** Choose **Shopify product** and click **Apply preset** → all the settings go back to the defaults.

## 2 · Process
- [ ] **17.** Choose "All images" → the summary says 5 images, 4 or 5 need the AI, and gives an estimated time.
- [ ] **18.** Click **Start** → the progress bar moves, the time left counts down, the last finished image shows and the log fills. Start is greyed out and Cancel is active.
- [ ] **19.** Click **Start** again (All images), then **Cancel** after 1–2 images → "Cancelled after N image(s)", and the buttons reset.
- [ ] **20.** Choose "Only images not done yet" and click **Start** → only the unfinished ones run.
- [ ] **21.** Choose "Selected images", pick 1 image, tick **Redo AI cut-outs**, and click Start → that image takes about 30 s and the log says ", AI".
- [ ] **22.** Click **Open output folder** → the folder `projects\test\output` holds 5 `.webp` files.

## 3 · Check → Review
- [ ] **23.** Open **3 · Check** → counts read "5 not reviewed", and the first image opens in a large before/after view with its details.
- [ ] **24.** Click somewhere outside the text boxes, then press **A** → it's approved and the next image opens, and the counts update.
- [ ] **25.** Type a note, click outside the box, then press **F** → it's flagged "needs fix" and moves on.
- [ ] **26.** Press **←** and **→** → you move between images.
- [ ] **27.** Filter by **Needs fix** → only the flagged image shows, with your note.
- [ ] **28.** Press **R** → a "Redone" message, the image stays visible and is reset to "Not reviewed".
- [ ] **29.** Type part of a name in the search box and press Enter → the gallery filters.
- [ ] **30.** Click **Approve all shown** → all shown images are approved.
- [ ] **31.** Go to **Setup → Settings & preview** and press **A** there → nothing happens, because the shortcuts only work on Review.

## 3 · Check → Touch-up
- [ ] **32.** In Review, select `boxed-product` and press **T** → the Touch-up screen opens with that image loaded.
- [ ] **33.** Pick the **red** brush (the colour dot in the editor toolbar) and paint over the reflection under the box. Click **Apply** → after about 2–5 s the "Final image" on the right shows the reflection gone, and the editor reloads with the edited cut-out.
- [ ] **34.** Click **Undo** → the reflection is back. Click **Redo** → it's gone again; Undo once more to continue.
- [ ] **35.** Paint again, Apply, then click **Reset to AI cut-out** → back to the original AI result, and the info no longer says "touched up".
- [ ] **36.** Pick the **green** brush and paint over an empty area next to the product, then Apply → part of the old background reappears. Undo it.
- [ ] **37.** Switch "Show the cut-out" to **On a checkerboard** → the transparent areas show as a checkerboard.
- [ ] **38.** Click **Apply** without painting anything → error: "Nothing painted yet".
- [ ] **39.** Flag 2 images in Review, tick **Only images marked 'Needs fix'**, then click **✓ Approve & next** → the image is approved and the next flagged one loads.

## 4 · Deliver
- [ ] **40.** Open **4 · Deliver** → "5 finished image(s) · total … (originals …, …% smaller)".
- [ ] **41.** Click **Create before/after sheets** → after a few seconds a sheet appears. **Open sheets folder** shows `review-01.jpg`.
- [ ] **42.** Click **Export CSV report** → `report.csv` appears to download. Opened in Excel, it has columns for name, sizes, status, review and message.

## ⚙ App
- [ ] **43.** The page shows the version (e.g. `1.0.0`), the model file (about 931 MB on disk), whether it's loaded, and the projects folder.

## General checks
- [ ] **44.** Close the browser tab and open `http://127.0.0.1:7860` again → everything is still there: settings, reviews and notes.
- [ ] **45.** Close the black window, then run `Start.bat` again → the app reopens the project you used last.
- [ ] **46.** With your internet disconnected, run steps 9 and 18 → everything still works.
- [ ] **47.** Open **Product Catalogue** again → it still shows 172 done and 12 "Needs fix" in Review. The test project didn't change it.

- [ ] **48.** Start a run of a few images, reload the page while it runs, then open **2 · Process** → the progress picks up where it is, and Start stays greyed out until it ends.
- [ ] **49.** Make the browser window narrow (about 800 px) → the side panels move above the images, the header's status pills shrink to dots (hover shows the text), and nothing runs off the right edge.
- [ ] **50.** In **4 · Deliver**, click **Download as ZIP** → a ZIP appears under Download with all finished images. Tick *ZIP only the approved images* and click again → only the approved ones.
- [ ] **51.** In **Setup → Settings & preview**, choose Shape **4:5** → the preview becomes portrait. Try **16:9** → landscape.
- [ ] **52.** Copy a TIFF and (if you have one) an iPhone HEIC photo into the test folder, then reopen the project → both are counted and process like the others.
- [ ] **53.** Save a preset called `Test A`, then try saving `test-a` → an error says a preset with a name that close exists. Select `Test A` and click **Delete** → after confirming, it's gone from the list.
- [ ] **54.** In **Settings & preview**, set *Check results against* to **Amazon main image**, run, then open **3 · Check** → each image says whether it passes (and why not); **4 · Deliver** shows how many pass.
- [ ] **55.** Tick *Also save* **JPG 1000 px**, run → the output folder has a `jpg-1000` folder with 1000 px copies, and **Download as ZIP** includes them.
- [ ] **56.** In **3 · Check**, switch **Slider / Side by side / Full resolution** → the view changes for the current image.
- [ ] **57.** In **2 · Process**, tick **Watch the photo folder**, then copy a new photo into the photo folder → within about 10 s it's processed and appears in the log.
- [ ] **58.** Choose AI model **Faster (BiRefNet lite)** and click **Refresh preview** on an image without a cut-out → the first time it downloads the model (internet needed), then cuts out noticeably faster than Best quality.
- [ ] **59.** **Setup → Project → Manage this project** shows sizes. Click **Clear thumbnails, previews and ZIPs** → a message says how much was freed; the gallery still shows (thumbnails are re-made).
- [ ] **60.** Type `Test copy`, click **Duplicate** → a new project opens with the same photos and settings and nothing done yet; Process says 0 need the AI (the cut-outs are shared).
- [ ] **61.** In `Test copy`, click **Archive project** → it disappears from the list; tick **Show archived projects** to see it. Then type `Test copy` in the delete box and click **Delete project** → it's gone; `Test` and its photos are untouched.
- [ ] **62.** In **Settings & preview → Colour match**, pick a photo whose colours look right → the preview of a differently lit photo moves towards it; Strength 0 % turns it off.
- [ ] **63.** Tick **Fine edges** with a fluffy or hairy product as the preview → its edge follows the strands more closely.
- [ ] **64.** Click ☀ in the header → the light theme; reload the page → it stays light. Click again → dark.
- [ ] **65.** After a run, **2 · Process → Recent runs** lists it; the log file it names is in the project's `runs` folder.

## Clean up afterwards
- [ ] Delete `Image Processing\projects\test` and the `Test Photos` folder.
- [ ] Optional: delete `Image Processing\presets\my-test.json`.

---

### Notes / issues found
| Step | What happened | Expected |
|---|---|---|
|  |  |  |
