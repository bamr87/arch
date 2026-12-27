// Search, the theme, drawings that zoom, tables that filter, and Mermaid. The pages read without any of it.
(function () {
  'use strict';
  const root = document.body.dataset.root;
  const make = (tag, props, ...children) => {
    const el = Object.assign(document.createElement(tag), props);
    el.append(...children);
    return el;
  };

  // ---- theme
  const themes = ['auto', 'light', 'dark'];
  const theme = document.querySelector('[data-theme-switch]');
  const name = () => {
    const now = document.documentElement.dataset.theme;
    theme.textContent = { auto: 'Theme: auto', light: 'Theme: light', dark: 'Theme: dark' }[now];
  };
  theme.hidden = false;
  name();
  theme.addEventListener('click', () => {
    const next = themes[(themes.indexOf(document.documentElement.dataset.theme) + 1) % themes.length];
    document.documentElement.dataset.theme = next;
    try {
      localStorage.setItem('arch-theme', next);
    } catch (e) {
      console.warn('The theme is not kept:', e.message);
    }
    name();
    document.dispatchEvent(new Event('arch-theme'));
  });

  // The page you are on stays in sight when the row of pages is longer than the screen.
  const row = document.querySelector('.top nav');
  const here = row.querySelector('[aria-current]');
  if (here) row.scrollLeft = here.offsetLeft - row.offsetLeft - (row.clientWidth - here.offsetWidth) / 2;

  // ---- search
  const open = document.querySelector('[data-search]');
  const input = make('input', { type: 'search', placeholder: 'Search this site', autocomplete: 'off' });
  input.setAttribute('aria-label', 'Search this site');
  const list = make('ul', {});
  const none = make('p', { textContent: 'Type a word, or part of one.' });
  none.setAttribute('role', 'status');
  const dialog = make('dialog', { className: 'search' }, input, list, none);
  dialog.setAttribute('aria-label', 'Search');
  document.body.append(dialog);

  const load = () =>
    new Promise((done, fail) => {
      if (window.archSearch) return done(window.archSearch);
      const script = make('script', { src: `${root}assets/search.js` });
      script.onload = () => done(window.archSearch);
      script.onerror = () => fail(new Error('The index did not load'));
      document.head.append(script);
    });
  const find = (rows, query) => {
    const words = query.toLowerCase().split(/\s+/).filter(Boolean);
    return rows
      .map((row) => {
        const title = row[0].toLowerCase();
        const rest = `${row[1]} ${row[2]} ${row[3]}`.toLowerCase();
        let score = 0;
        for (const w of words) {
          if (title.includes(w)) score += title.startsWith(w) ? 8 : 5;
          else if (rest.includes(w)) score += 1;
          else return [0, row];
        }
        return [score, row];
      })
      .filter(([score]) => score)
      .sort((a, b) => b[0] - a[0])
      .slice(0, 30);
  };
  const show = async () => {
    dialog.showModal();
    input.select();
    try {
      await load();
      answer();
    } catch (e) {
      none.textContent = e.message;
    }
  };
  open.hidden = false;
  open.addEventListener('click', show);
  document.addEventListener('keydown', (e) => {
    const typing = /^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement?.tagName ?? '');
    if ((e.key === '/' && !typing) || (e.key === 'k' && (e.metaKey || e.ctrlKey))) {
      e.preventDefault();
      if (!dialog.open) show();
    }
  });
  dialog.addEventListener('click', (e) => e.target === dialog && dialog.close());
  const answer = () => {
    const query = input.value.trim();
    const hits = query && window.archSearch ? find(window.archSearch, query) : [];
    list.replaceChildren(
      ...hits.map(([, [title, section, path, summary]]) =>
        make(
          'li',
          {},
          make(
            'a',
            { href: root + path },
            make('b', { textContent: title }),
            make('small', { textContent: section }),
            make('span', { textContent: summary }),
          ),
        ),
      ),
    );
    none.hidden = hits.length > 0;
    if (!query) none.textContent = 'Type a word, or part of one.';
    else none.textContent = window.archSearch ? `Nothing here has "${query}" in it.` : 'Searching…';
  };
  input.addEventListener('input', answer);
  dialog.addEventListener('keydown', (e) => {
    if (e.key !== 'ArrowDown' && e.key !== 'ArrowUp') return;
    const stops = [input, ...list.querySelectorAll('a')];
    const next = stops[stops.indexOf(document.activeElement) + (e.key === 'ArrowDown' ? 1 : -1)];
    if (next) {
      e.preventDefault();
      next.focus();
    }
  });
  input.addEventListener('keydown', async (e) => {
    if (e.key !== 'Enter') return;
    await load(); // somebody who types fast can be ahead of the index
    answer();
    list.querySelector('a')?.click();
  });

  // ---- drawings
  for (const sheet of document.querySelectorAll('.drawing .sheet')) {
    const svg = sheet.querySelector('svg');
    const box = svg.viewBox.baseVal;
    let [scale, x, y] = [1, 0, 0];
    const natural = () => sheet.clientWidth / box.width;
    // A small drawing is not blown up, and a tall one starts at a size that can be read.
    const height = Math.min(box.height * Math.min(1, natural()) + 2, window.innerHeight * 0.76);
    sheet.style.height = `${Math.max(180, height)}px`;
    sheet.classList.add('live');
    let least = 1;
    const put = () => {
      svg.style.transform = `translate(${x}px, ${y}px) scale(${scale})`;
      // A finger scrolls the page past a drawing that is whole, and moves one that is not.
      sheet.style.touchAction = scale > least * 1.05 ? 'none' : 'pan-y';
    };
    const fit = () => {
      const size = natural();
      least = scale = Math.min(1, 1 / size, sheet.clientHeight / (box.height * size));
      x = (sheet.clientWidth - box.width * size * scale) / 2;
      y = (sheet.clientHeight - box.height * size * scale) / 2;
      put();
    };
    const zoom = (by, cx = sheet.clientWidth / 2, cy = sheet.clientHeight / 2) => {
      const next = Math.min(12, Math.max(0.1, scale * by));
      x = cx - ((cx - x) * next) / scale;
      y = cy - ((cy - y) * next) / scale;
      scale = next;
      put();
    };
    const button = (text, label, act) => {
      const b = make('button', { type: 'button', textContent: text, onclick: act });
      b.setAttribute('aria-label', label);
      return b;
    };
    const under = sheet.parentElement.querySelector('figcaption') ?? sheet.parentElement.appendChild(make('figcaption', {}));
    under.append(
      make(
        'div',
        { className: 'zoom' },
        button('−', 'Zoom out', () => zoom(1 / 1.3)),
        button('Fit', 'Fit the drawing', fit),
        button('+', 'Zoom in', () => zoom(1.3)),
      ),
    );
    sheet.addEventListener(
      'wheel',
      (e) => {
        if (!e.ctrlKey && !e.metaKey) return; // a plain wheel scrolls the page
        e.preventDefault();
        const at = sheet.getBoundingClientRect();
        zoom(Math.exp(-e.deltaY / 300), e.clientX - at.left, e.clientY - at.top);
      },
      { passive: false },
    );
    sheet.addEventListener('keydown', (e) => {
      if (e.target !== sheet) return;
      const move = { ArrowLeft: [60, 0], ArrowRight: [-60, 0], ArrowUp: [0, 60], ArrowDown: [0, -60] }[e.key];
      if (move) {
        x += move[0];
        y += move[1];
        put();
      } else if (e.key === '+' || e.key === '=') zoom(1.3);
      else if (e.key === '-') zoom(1 / 1.3);
      else if (e.key === '0') fit();
      else return;
      e.preventDefault();
    });
    let from = null;
    let moved = false;
    sheet.addEventListener('pointerdown', (e) => {
      if (e.button === 0 && (e.pointerType !== 'touch' || scale > least * 1.05)) from = [e.clientX - x, e.clientY - y, e.clientX, e.clientY];
      moved = false;
    });
    window.addEventListener('pointermove', (e) => {
      if (!from) return;
      if (Math.hypot(e.clientX - from[2], e.clientY - from[3]) > 4) moved = true;
      if (!moved) return;
      x = e.clientX - from[0];
      y = e.clientY - from[1];
      put();
    });
    window.addEventListener('pointerup', () => (from = null));
    sheet.addEventListener('dragstart', (e) => e.preventDefault());
    sheet.addEventListener('click', (e) => moved && e.preventDefault(), true); // a drag that ends on a box
    window.addEventListener('resize', fit);
    fit();
  }

  // ---- tables that filter
  for (const field of document.querySelectorAll('[data-filter]')) {
    field.closest('.filter').hidden = false;
    field.addEventListener('input', () => {
      const words = field.value.toLowerCase().split(/\s+/).filter(Boolean);
      for (const row of document.querySelectorAll(field.dataset.filter)) {
        const text = row.textContent.toLowerCase();
        row.hidden = !words.every((w) => text.includes(w));
      }
      for (const part of document.querySelectorAll('main section')) {
        if (part.querySelector('[data-row]')) part.hidden = !part.querySelector('[data-row]:not([hidden])');
      }
    });
  }

  // ---- Mermaid, when the site brought it along
  const blocks = [...document.querySelectorAll('pre > code.language-mermaid')];
  if (blocks.length && window.mermaid) {
    const texts = blocks.map((b) => b.textContent);
    const places = blocks.map((b) => b.parentElement);
    const draw = async () => {
      const wanted = document.documentElement.dataset.theme;
      const dark = wanted === 'dark' || (wanted === 'auto' && matchMedia('(prefers-color-scheme: dark)').matches);
      window.mermaid.initialize({
        startOnLoad: false,
        securityLevel: 'strict',
        theme: dark ? 'dark' : 'neutral',
        fontFamily: getComputedStyle(document.body).fontFamily,
      });
      for (const [i, text] of texts.entries()) {
        try {
          const { svg } = await window.mermaid.render(`mermaid-${i}`, text);
          const figure = make('figure', { className: 'mermaid', innerHTML: svg });
          places[i].replaceWith(figure);
          places[i] = figure;
        } catch (e) {
          console.warn('A diagram stays as text:', e.message);
        }
      }
    };
    draw();
    document.addEventListener('arch-theme', draw);
  }
})();
