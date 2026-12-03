# Installing Plinth on Windows

Plinth is a free app that turns product photos into clean, store-ready images. It runs on your own PC, fully offline: your photos never leave your computer.

There is **no installer**. You download one zip file, unzip it, and double-click a file to start. Everything Plinth needs (Python, its libraries and the AI model) is inside that folder, so nothing else gets installed on your PC.

## What you need

- Windows 10 or 11, 64-bit
- 8 GB of memory (16 GB is better for very large photos)
- About 3 GB of free disk space, plus room for your photos and results
- A web browser (Edge, Chrome or Firefox). Plinth opens in it, but it doesn't use the internet.

## 1. Download

1. Go to the **[latest release](https://github.com/SMH73346/Image-Processing/releases/latest)**.
2. Under **Assets**, click **`Plinth-portable.zip`**. It is about 1 GB, so the download can take a few minutes.

## 2. Unzip

1. Open your **Downloads** folder, right-click **`Plinth-portable.zip`** and choose **Extract All…**
2. As the destination, type a **short path**, for example `C:\` (you'll get `C:\Plinth`). Windows has trouble with very long folder paths, so avoid deep folders such as `Desktop\New folder\Downloads\…`.
3. Click **Extract** and wait until it finishes. Unzipping takes a minute or two.

> Don't start Plinth from inside the zip (by double-clicking into it without extracting). It won't work there.

## 3. Start Plinth

1. Open the `Plinth` folder and double-click **`Start.bat`**.
2. **If a blue "Windows protected your PC" box appears** (Microsoft Defender SmartScreen): this happens because Plinth is a new app that isn't signed by a big publisher, not because something is wrong. Click **More info**, then **Run anyway**. Windows remembers this, so you only do it once.
3. A black window opens, and a moment later Plinth opens in your browser.
   - **Keep the black window open** while you work. It is the app itself.
   - To **stop** Plinth, close the black window.

**The first start downloads nothing.** The AI model is already in the folder. The first photo that needs the AI takes about 10 seconds longer while the model loads; after that, AI cut-outs take about 30 seconds per photo on a typical laptop, and everything else about 2 seconds.

If Windows Firewall asks whether Plinth may use the network, you can choose **Cancel**: the app only talks to your own browser on this PC.

## 4. Your first project

1. In **1 · Setup → Project**, click **New project**, give it a name, click **Browse…** and choose the folder with your photos. Click **Create project**.
2. In **Settings & preview**, pick a preset or choose the background, size and format. The preview shows the result.
3. **2 · Process** → process all images.
4. **3 · Check** → approve the results, or touch them up.
5. **4 · Deliver** → open the output folder or download everything as a ZIP.

Plinth never changes your original photos. Results go into a separate folder.

## Where your work is saved

Everything is saved inside the Plinth folder:

| What | Where |
|---|---|
| Projects (settings, review status, AI cut-outs, results) | `Plinth\app\projects\<project name>\` |
| Your own presets | `Plinth\app\presets\` |

Unless you choose a different output folder when you create a project, the finished images are in `Plinth\app\projects\<project name>\output\`. The **4 · Deliver** stage has a button that opens the output folder for you.

To **back up** or **move** your work to another PC, copy the whole `Plinth` folder.

## Updating to a new version

1. Download the new `Plinth-portable.zip` from the **[latest release](https://github.com/SMH73346/Image-Processing/releases/latest)**.
2. Close Plinth (close the black window).
3. Rename your old folder, for example `C:\Plinth` → `C:\Plinth-old`.
4. Unzip the new version to `C:\` as before, so you have a fresh `C:\Plinth`.
5. Copy your work from the old folder into the new one:
   - the contents of `Plinth-old\app\projects\` → `Plinth\app\projects\`
   - the contents of `Plinth-old\app\presets\` → `Plinth\app\presets\` (if you saved your own presets)
6. Start the new version with `Start.bat`. When your projects all show up, you can delete `Plinth-old`.

## Uninstalling

Delete the `Plinth` folder. Nothing else was installed, and nothing was written to the rest of your PC. (Copy out any results you want to keep first.)

## Problems?

| What you see | What to do |
|---|---|
| "Windows protected your PC" | Click **More info → Run anyway** (see step 3). |
| The black window closes straight away, or shows an error about a path | Make sure you extracted the zip (step 2) to a short path such as `C:\Plinth`, then try again. |
| The browser doesn't open | Leave the black window open and look for an address like `http://127.0.0.1:7860` in it (the number can differ). Copy that into your browser. |
| Antivirus quarantines a file | Restore it and allow the `Plinth` folder. Plinth is open source and runs only on your PC. |
| It's very slow | AI cut-outs take about 30 s each on a laptop; that's normal. Steps that don't need the AI (new background, resize, convert) take about 2 s. Close other heavy programs if your PC has 8 GB of memory or less. |

The full manual is in `Plinth\app\README.md`.
