// Links used by the landing page. Change them here; nothing else needs editing.

// Always the newest release on GitHub (the zip is attached by .github/workflows/release.yml).
const DOWNLOAD_URL = "https://github.com/SMH73346/Image-Processing/releases/latest";
const SOURCE_URL = "https://github.com/SMH73346/Image-Processing";

// (An online demo can get a button again later: see docs/DEPLOY.md, then add a link here.)
document.querySelectorAll("[data-link]").forEach((a) => {
  a.href = { download: DOWNLOAD_URL, source: SOURCE_URL }[a.dataset.link];
});
