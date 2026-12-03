# Plinth online demo (hosted mode). Builds a CPU image with the AI models inside, so visitors never
# wait for a download. Works on Hugging Face Spaces (Docker), Render, Fly.io, Railway or any VPS.
#   docker build -t plinth .
#   docker run -p 7860:7860 -v plinth-data:/data plinth
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    GRADIO_ANALYTICS_ENABLED=False \
    PLINTH_HOSTED=1 \
    PLINTH_DATA=/data/workspaces \
    REMBG_HOME=/opt/plinth-models \
    PORT=7860

RUN apt-get update && apt-get install -y --no-install-recommends libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app.py process.py compare.py ./
COPY core ./core
COPY screens ./screens
COPY services ./services
COPY ui ./ui

# download both AI models at build time (about 1.2 GB), so the first visitor doesn't wait
RUN python -c "from core import cutout; [cutout.load_model(m) for m in cutout.MODELS]"

# run as an ordinary user (uid 1000, as Hugging Face Spaces expects) with a writable data folder
RUN useradd -m -u 1000 plinth && mkdir -p /data/workspaces && chown -R plinth /data /app
USER plinth

EXPOSE 7860
HEALTHCHECK --interval=60s --timeout=5s CMD python -c "import urllib.request,os; urllib.request.urlopen(f'http://127.0.0.1:{os.environ[\"PORT\"]}/', timeout=4)"
CMD ["python", "app.py", "--no-browser"]
