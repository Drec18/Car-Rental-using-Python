const menu = document.querySelector('#menu');
const links = document.querySelector('#links');
menu.addEventListener('click', () => { const open = links.classList.toggle('open'); menu.setAttribute('aria-expanded', String(open)); });
links.querySelectorAll('a').forEach(link => link.addEventListener('click', () => { links.classList.remove('open'); menu.setAttribute('aria-expanded','false'); }));
document.querySelector('#year').textContent = new Date().getFullYear();

// Keep shared links clean without removing functional query parameters.
(() => {
  const url = new URL(window.location.href);
  let changed = false;
  for (const key of [...url.searchParams.keys()]) {
    if (key.startsWith('utm_')) {
      url.searchParams.delete(key);
      changed = true;
    }
  }
  if (changed) history.replaceState(history.state, '', url.toString());
})();

// Accessible capstone screenshot viewer; direct image links remain a fallback.
(() => {
  const dialog = document.querySelector('#gallery-dialog');
  const pictures = [...document.querySelectorAll('[data-gallery]')];
  if (!dialog || typeof dialog.showModal !== 'function' || !pictures.length) return;
  let current = 0;
  const show = (index) => {
    current = (index + pictures.length) % pictures.length;
    const link = pictures[current];
    const full = document.querySelector('#gallery-full');
    full.src = link.href;
    full.alt = link.querySelector('img').alt;
    document.querySelector('#gallery-caption').textContent = full.alt;
    document.querySelector('#gallery-count').textContent = `${current + 1} / ${pictures.length}`;
  };
  pictures.forEach((link, i) => link.addEventListener('click', (event) => {
    if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    event.preventDefault(); show(i); dialog.showModal();
  }));
  document.querySelector('#gallery-close').addEventListener('click', () => dialog.close());
  document.querySelector('#gallery-prev').addEventListener('click', () => show(current - 1));
  document.querySelector('#gallery-next').addEventListener('click', () => show(current + 1));
  dialog.addEventListener('keydown', (event) => {
    if (event.key === 'ArrowLeft') { event.preventDefault(); show(current - 1); }
    if (event.key === 'ArrowRight') { event.preventDefault(); show(current + 1); }
  });
})();
