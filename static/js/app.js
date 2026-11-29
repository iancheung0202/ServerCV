(() => {
  // A dead Discord image is removed so the letter tile underneath shows.
  const drop = (img) => img.remove();
  document.querySelectorAll('.av img, .ico img').forEach((img) => {
    if (img.complete && img.naturalWidth === 0 && img.src) drop(img);
    else img.addEventListener('error', () => drop(img), { once: true });
  });

  // Timestamps in the visitor's own time zone.
  const fmt = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' });
  document.querySelectorAll('time[data-ts]').forEach((el) => {
    const ts = parseFloat(el.dataset.ts);
    if (ts) {
      el.dateTime = new Date(ts * 1000).toISOString();
      el.textContent = fmt.format(ts * 1000);
    }
  });

  document.querySelectorAll('[data-copy]').forEach((btn) => {
    const label = btn.textContent;
    btn.addEventListener('click', async () => {
      try {
        await navigator.clipboard.writeText(btn.dataset.copy);
        btn.textContent = 'Copied';
      } catch {
        btn.textContent = btn.dataset.copy;
      }
      setTimeout(() => { btn.textContent = label; }, 1500);
    });
  });

  document.addEventListener('keydown', (e) => {
    const close = document.querySelector('a.rt');
    if (e.key === 'Escape' && close) close.click();
  });
})();
