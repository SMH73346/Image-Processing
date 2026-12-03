# Putting the Plinth demo online

Plinth has two modes:

- **Desktop** (the default): one person, on their own PC, working on folders on that PC. Start it with `Start.bat`.
- **Hosted demo** (`PLINTH_HOSTED=1`): a public website. Each visitor gets a private workspace and uploads photos instead of choosing a folder. Workspaces are deleted a few hours after the visitor's last visit. The folder buttons, the watch folder and all server paths are hidden.

The `Dockerfile` builds the hosted demo with both AI models included.

## What a visitor gets

- Their own projects and presets. Nobody else can see them. The browser keeps a random workspace id, so a reload or a visit later the same day opens the same work.
- Up to `PLINTH_MAX_PROJECTS` projects of up to `PLINTH_MAX_PHOTOS` photos, each photo up to `PLINTH_MAX_FILE_MB` MB.
- Runs from all visitors share the server. At most `PLINTH_PARALLEL_RUNS` run at once; the rest wait, and their page shows how many runs are ahead.
- Results come out as a ZIP from **4 · Deliver**.

## Settings (environment variables)

| Variable | Default | What it does |
|---|---|---|
| `PLINTH_HOSTED` | unset | `1` switches the hosted demo on (the Dockerfile sets it) |
| `PLINTH_DATA` | `./workspaces` (`/data/workspaces` in Docker) | Where visitors' workspaces are kept |
| `PLINTH_KEEP_HOURS` | `6` | A workspace is deleted this long after its last visit |
| `PLINTH_MAX_PROJECTS` | `3` | Projects per visitor |
| `PLINTH_MAX_PHOTOS` | `25` | Photos per project |
| `PLINTH_MAX_FILE_MB` | `20` | Largest photo accepted |
| `PLINTH_PARALLEL_RUNS` | `1` | Runs working at the same time (raise it on a server with more CPU cores or a GPU) |
| `PLINTH_MODEL` | `birefnet-general-lite` | AI model for new projects. The full model is about 3× slower |
| `PORT` | `7860` | Port the app listens on |
| `PLINTH_SECRET` | made once, kept next to `PLINTH_DATA` (`/data` in Docker) | Key the browser's workspace id is encrypted with. Set it when the data folder isn't kept between restarts |

## Try it on your own PC

```powershell
docker build -t plinth .
docker run -p 7860:7860 -v plinth-data:/data plinth
```

Then open http://localhost:7860. To try hosted mode without Docker:

```powershell
$env:PLINTH_HOSTED = "1"; .\.venv\Scripts\python.exe app.py --port 7862
```

## Option 1: Hugging Face Spaces (free, easiest)

1. Create a new Space at huggingface.co → **New Space**. Choose the **Docker** SDK, the **Blank** template and the free **CPU basic** hardware.
2. In the Space's `README.md`, keep the header Hugging Face made and make sure it has `app_port: 7860`.
3. Push this repository to the Space's git remote (or connect the GitHub repo). The Space builds the Dockerfile. The first build takes about 10 minutes, mostly for downloading the models.
4. Optional: under **Settings → Persistent storage**, add storage mounted at `/data`, so workspaces survive a restart.

The free CPU takes about 15–25 s per photo with the default fast model. Upgrading the Space to a GPU makes it much faster. Then also raise `PLINTH_PARALLEL_RUNS`.

## Option 2: a small VPS (Hetzner, DigitalOcean, …)

On a 4-core, 8 GB server with Docker installed:

```bash
docker build -t plinth .
docker run -d --restart unless-stopped -p 127.0.0.1:7860:7860 -v plinth-data:/data \
  -e PLINTH_PARALLEL_RUNS=2 --name plinth plinth
```

Put a reverse proxy with HTTPS in front of it. For example, a Caddy `Caddyfile` with these lines:

```
demo.example.com {
    reverse_proxy 127.0.0.1:7860
}
```

## Before you share the link

- Watch the disk: each workspace is at most a few hundred MB, and the clean-up runs every 15 minutes.
- Anyone can use a public demo. If the server gets busy, lower `PLINTH_MAX_PHOTOS`, or put it behind Hugging Face's private Space setting or your proxy's basic auth while you test.
- Put the demo link in the landing page (`site/`) once it's live.
