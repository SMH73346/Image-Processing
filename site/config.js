// Links used by the landing page. Change them here; nothing else needs editing.

// The hosted online demo. PLACEHOLDER: replace with the real address once the demo is live.
const DEMO_URL = "https://example.com/plinth-demo";

// Always the newest release on GitHub (the zip is attached by .github/workflows/release.yml).
const DOWNLOAD_URL = "https://github.com/SMH73346/Image-Processing/releases/latest";
const SOURCE_URL = "https://github.com/SMH73346/Image-Processing";

document.querySelectorAll("[data-link]").forEach((a) => {
  a.href = { demo: DEMO_URL, download: DOWNLOAD_URL, source: SOURCE_URL }[a.dataset.link];
});
