'use strict';
const year = document.getElementById('annee');
if (year) year.textContent = String(new Date().getFullYear());
const menu = document.querySelector('.menu');
if (menu) {
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && menu.open) {
      menu.open = false;
      menu.querySelector('summary').focus({ preventScroll: true });
    }
  });
  document.addEventListener('click', event => {
    if (!menu.contains(event.target)) menu.open = false;
  });
  menu.querySelectorAll('nav a').forEach(link => {
    link.addEventListener('click', () => { menu.open = false; });
  });
}

// Le menu reste utilisable sans JavaScript grâce à <details>.
const siteHeader = document.querySelector('.site-header');
if (siteHeader) {
  const root = document.documentElement;
  const shortScreen = window.matchMedia('(max-height: 420px)');
  const mobile = window.matchMedia('(max-width: 580px)');

  siteHeader.querySelectorAll('.languages a[lang]').forEach(link => {
    const label = link.textContent.trim();
    const full = document.createElement('span');
    const short = document.createElement('span');
    full.className = 'lang-full';
    full.textContent = label;
    short.className = 'lang-short';
    short.textContent = link.lang.slice(0, 2).toUpperCase();
    link.setAttribute('aria-label', label);
    link.replaceChildren(full, short);
  });

  // Deux seuils évitent le va-et-vient lors d'un léger défilement inverse.
  function updateHeader() {
    const compact = root.classList.contains('is-scrolled');
    const threshold = compact ? 12 : (mobile.matches ? 100 : 64);
    root.classList.toggle('is-scrolled', shortScreen.matches || window.scrollY > threshold);
  }

  root.classList.add('has-sticky-header');
  updateHeader();
  window.addEventListener('scroll', updateHeader, { passive: true });
  window.addEventListener('resize', updateHeader);
  window.addEventListener('pageshow', updateHeader);

  if (menu) {
    document.addEventListener('focusin', event => {
      if (menu.open && !menu.contains(event.target)) menu.open = false;
    });
  }
}

