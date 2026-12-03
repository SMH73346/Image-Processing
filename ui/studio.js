() => {
  document.body.classList.add('dark');  // Gradio's own dark variants; Plinth's light theme overrides on top

  // Light / dark: the header's sun-moon button switches; the choice is remembered in this browser.
  const lightCss = __LIGHT_CSS__;
  const setTheme = (light) => {
    let tag = document.getElementById('plinth-light-css');
    if (light && !tag) {
      tag = document.createElement('style');
      tag.id = 'plinth-light-css';
      tag.textContent = lightCss;
      document.head.appendChild(tag);
    }
    document.body.classList.toggle('plinth-light', light);
    try { localStorage.setItem('plinth-theme', light ? 'light' : 'dark'); } catch (e) {}
  };
  let saved = null;
  try { saved = localStorage.getItem('plinth-theme'); } catch (e) {}
  setTheme(saved === 'light');
  document.addEventListener('click', (e) => {
    if (e.target.closest('[data-plinth-theme]')) setTheme(!document.body.classList.contains('plinth-light'));
  });

  // Tabs: draw the "1 ·" prefix of each tab label in small mono (Gradio tab labels are plain text).
  const numberTabs = () => {
    document.querySelectorAll('.tab-wrapper button').forEach((b) => {
      if (b.querySelector('.n')) return;
      const m = b.textContent.match(/^\s*(\d+ ·|⚙)\s*(.*)$/);
      if (!m) return;
      b.textContent = '';
      const n = document.createElement('span');
      n.className = 'n';
      n.textContent = m[1];
      b.append(n, document.createTextNode(m[2]));
    });
  };
  new MutationObserver(numberTabs).observe(document.body, { childList: true, subtree: true });
  numberTabs();

  // Next-step bar: its button opens a stage (and the screen inside it) by clicking the tab itself, so
  // the page refreshes exactly as when the user clicks the tab.
  const tabNamed = (name) => [...document.querySelectorAll('button[role=tab]')]
    .find((b) => b.textContent.replace(/^\s*(\d+ ·|⚙)\s*/, '').trim() === name);
  document.addEventListener('click', (e) => {
    const go = e.target.closest('[data-go-stage]');
    if (!go) return;
    const stage = tabNamed(go.dataset.goStage);
    if (stage && !stage.classList.contains('selected')) stage.click();
    const sub = go.dataset.goSub;
    if (sub) setTimeout(() => { const t = tabNamed(sub); if (t && !t.classList.contains('selected')) t.click(); }, 80);
    window.scrollTo({ top: 0, behavior: 'smooth' });
  });

  // Review shortcuts: only while the Review tab is visible and you're not typing in a field.
  const keys = { a: 'rv-approve', f: 'rv-fix', r: 'rv-redo', t: 'rv-touch', ArrowRight: 'rv-next', ArrowLeft: 'rv-prev' };
  document.addEventListener('keydown', (e) => {
    if (e.ctrlKey || e.altKey || e.metaKey) return;
    if (e.target.closest('input, textarea, select, [contenteditable="true"]')) return;
    const id = keys[e.key.length === 1 ? e.key.toLowerCase() : e.key];
    const panel = document.getElementById('review-panel');
    if (!id || !panel || panel.offsetParent === null) return;
    const btn = document.getElementById(id);
    if (btn && !btn.disabled) { e.preventDefault(); btn.click(); }
  });
}
