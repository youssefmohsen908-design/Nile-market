'use strict';

function message(feed, text, outbound, language) {
  const line = document.createElement('p');
  line.className = `bubble${outbound ? ' bubble-out' : ''}`;
  line.dir = 'auto';
  if (language === 'ar' || language === 'en') line.lang = language;
  line.textContent = text;
  feed.append(line);
  while (feed.children.length > 18) feed.firstElementChild.remove();
  feed.scrollTop = feed.scrollHeight;
}

const assistant = document.querySelector('#assistant');
if (assistant) {
  const toggle = document.querySelector('[data-assistant-toggle]');
  const close = assistant.querySelector('[data-assistant-close]');
  const form = assistant.querySelector('[data-assistant]');
  const feed = assistant.querySelector('#assistant-feed');
  const input = assistant.querySelector('#assistant-input');
  function display(open, focus) {
    assistant.dataset.open = String(open);
    toggle.setAttribute('aria-expanded', String(open));
    if (focus && open) input.focus();
    if (focus && !open) toggle.focus();
  }
  let preferred = null;
  try { preferred = sessionStorage.getItem('nileAssistant'); } catch { /* storage is optional */ }
  display(preferred ? preferred === 'open' : assistant.classList.contains('assistant-home') && matchMedia('(min-width: 1260px)').matches, false);
  toggle.addEventListener('click', () => {
    const open = assistant.dataset.open !== 'true';
    display(open, true);
    try { sessionStorage.setItem('nileAssistant', open ? 'open' : 'closed'); } catch { /* optional */ }
  });
  close.addEventListener('click', () => {
    display(false, true);
    try { sessionStorage.setItem('nileAssistant', 'closed'); } catch { /* optional */ }
  });
  assistant.addEventListener('keydown', (event) => { if (event.key === 'Escape') display(false, true); });
  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    const text = input.value.trim();
    if (!text) return;
    const button = form.querySelector('button');
    const csrf = form.elements.csrfmiddlewaretoken.value;
    button.disabled = true;
    input.value = '';
    message(feed, text, true);
    try {
      const response = await fetch(form.action, {
        method: 'POST', headers: {'Content-Type': 'application/json', 'X-CSRFToken': csrf},
        body: JSON.stringify({message: text, language: document.documentElement.lang}), mode: 'same-origin', credentials: 'same-origin',
        signal: AbortSignal.timeout(9000),
      });
      if (!response.ok) throw new Error('Assistant unavailable');
      const data = await response.json();
      message(feed, data.reply, false, data.language);
      const links = document.createElement('nav');
      for (const link of data.links) {
        const url = new URL(link.url, location.origin);
        if (url.origin !== location.origin) continue;
        const anchor = document.createElement('a');
        anchor.href = url.pathname + url.search;
        anchor.textContent = link.title;
        anchor.dir = 'auto';
        links.append(anchor);
      }
      if (links.children.length) feed.append(links);
      feed.scrollTop = feed.scrollHeight;
    } catch {
      message(feed, form.dataset.error, false);
    } finally {
      button.disabled = false;
    }
  });
}

const search = document.querySelector('[data-suggestions]');
if (search) {
  let timer;
  let controller;
  search.addEventListener('input', () => {
    clearTimeout(timer);
    if (controller) controller.abort();
    const value = search.value.trim();
    search.list.replaceChildren();
    if (value.length < 2) return;
    timer = setTimeout(async () => {
      controller = new AbortController();
      try {
        const url = new URL(search.dataset.suggestions, location.origin);
        url.searchParams.set('q', value);
        url.searchParams.set('language', document.documentElement.lang);
        const response = await fetch(url, {signal: controller.signal, mode: 'same-origin'});
        if (!response.ok || search.value.trim() !== value) return;
        const data = await response.json();
        for (const product of data.results.slice(0, 6)) {
          const option = document.createElement('option');
          option.value = product.name;
          search.list.append(option);
        }
      } catch { /* search remains available without suggestions */ }
    }, 260);
  });
}
for (const control of document.querySelectorAll('[data-submit-on-change]')) {
  control.addEventListener('change', () => control.form.requestSubmit());
}
const gallery = document.querySelector('[data-gallery-main]');
if (gallery) {
  for (const thumb of document.querySelectorAll('[data-gallery-thumb]')) {
    thumb.addEventListener('click', (event) => {
      event.preventDefault();
      gallery.src = thumb.href;
      gallery.parentElement.href = thumb.href;
    });
  }
}
for (const field of document.querySelectorAll('[data-otp]')) {
  const screen = field.querySelector('input');
  const slots = [...field.querySelectorAll('.otp-slots span')];
  field.dataset.enhanced = 'true';
  const digits = '٠١٢٣٤٥٦٧٨٩';
  function drawCode() {
    screen.value = [...screen.value].map((char) => digits.includes(char) ? String(digits.indexOf(char)) : char)
      .join('').replace(/[^0-9]/g, '').slice(0, 6);
    slots.forEach((slot, index) => {
      slot.textContent = screen.value[index] || '';
      slot.dataset.active = String(index === Math.min(screen.selectionStart ?? screen.value.length, 5));
    });
  }
  screen.addEventListener('input', drawCode);
  screen.addEventListener('focus', drawCode);
  drawCode();
}

for (const button of document.querySelectorAll('[data-filter-toggle]')) {
  const panel = button.closest('.filters');
  panel.classList.add('is-enhanced');
  const active = Boolean(panel.querySelector('input[type="checkbox"]:checked,input[type="number"][value]:not([value=""])'));
  function setFilters(collapsed) {
    panel.dataset.collapsed = String(collapsed);
    button.setAttribute('aria-expanded', String(!collapsed));
  }
  setFilters(!active);
  button.addEventListener('click', () => setFilters(panel.dataset.collapsed === 'false'));
}
const preview = document.querySelector('#quick-view');
if (preview?.showModal) {
  for (const button of document.querySelectorAll('[data-quick-view]')) {
    button.dataset.ready = 'true';
    button.addEventListener('click', () => {
      preview.querySelector('img').src = button.dataset.image;
      preview.querySelector('h2').textContent = button.dataset.name;
      preview.querySelector('p').textContent = button.dataset.price;
      preview.querySelector('a').href = button.dataset.url;
      preview.showModal();
    });
  }
}

const checkout = document.querySelector('#checkout-details');
const languageForm = document.querySelector('.language-form[data-checkout-stage]');
if (checkout && languageForm) {
  languageForm.addEventListener('submit', (event) => {
    const target = new URL(languageForm.elements.next.value, location.origin);
    if (target.origin !== location.origin) return;
    event.preventDefault();
    // Send untouched details to the translated checkout; never click its confirmation button.
    const draft = document.createElement('form');
    draft.method = 'post';
    draft.action = target.href;
    draft.hidden = true;
    const values = new FormData(checkout);
    values.set('stage', languageForm.dataset.checkoutStage);
    for (const [name, value] of values) {
      const field = document.createElement('input');
      field.type = 'hidden';
      field.name = name;
      field.value = value;
      draft.append(field);
    }
    document.body.append(draft);
    draft.submit();
  });
}
