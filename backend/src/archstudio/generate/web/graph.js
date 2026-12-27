// The knowledge graph: drawn on a canvas, laid out here from positions that are the same on every visit.
(function () {
  'use strict';
  const holder = document.querySelector('[data-graph]');
  const data = JSON.parse(document.getElementById('graph-data').textContent);
  const canvas = holder.querySelector('canvas');
  const card = holder.querySelector('.card');
  const pen = canvas.getContext('2d');
  holder.hidden = false;

  const nodes = data.nodes.map(([title, kind, href, summary], i) => ({ i, title, kind, href, summary, near: [], shown: true }));
  const links = data.links.map(([a, b, says]) => ({ a: nodes[a], b: nodes[b], says }));
  for (const l of links) {
    l.a.near.push([l, l.b, true]);
    l.b.near.push([l, l.a, false]);
  }
  for (const n of nodes) n.r = 3.5 + Math.min(11, Math.sqrt(n.near.length) * 1.5);

  // ---- where things go: each kind starts on its own arc, then what is linked pulls together
  const kinds = [...new Set(nodes.map((n) => n.kind))];
  const spread = Math.sqrt(nodes.length) * 30;
  for (const [k, kind] of kinds.entries()) {
    const angle = (k / kinds.length) * 2 * Math.PI;
    nodes
      .filter((n) => n.kind === kind)
      .forEach((n, i) => {
        const turn = i * 2.39996; // the golden angle, so nobody starts on top of another
        const out = Math.sqrt(i + 1) * 16;
        n.x = Math.cos(angle) * spread * 0.7 + Math.cos(turn) * out;
        n.y = Math.sin(angle) * spread * 0.7 + Math.sin(turn) * out;
      });
  }
  const REACH = 130;
  for (let step = 0, rounds = nodes.length > 1200 ? 140 : 320; step < rounds; step++) {
    const heat = 1 - step / rounds;
    const cells = new Map();
    for (const n of nodes) {
      n.dx = -n.x * 0.012;
      n.dy = -n.y * 0.012;
      const key = `${Math.floor(n.x / REACH)}:${Math.floor(n.y / REACH)}`;
      if (!cells.has(key)) cells.set(key, []);
      cells.get(key).push(n);
    }
    for (const n of nodes) {
      const cx = Math.floor(n.x / REACH);
      const cy = Math.floor(n.y / REACH);
      for (let ix = cx - 1; ix <= cx + 1; ix++)
        for (let iy = cy - 1; iy <= cy + 1; iy++)
          for (const m of cells.get(`${ix}:${iy}`) ?? []) {
            if (m === n) continue;
            const x = n.x - m.x || (n.i - m.i) * 0.01;
            const y = n.y - m.y || 0.01;
            const d = Math.max(6, Math.hypot(x, y));
            if (d > REACH) continue;
            const push = (190 * (1 - d / REACH)) / d;
            n.dx += (x / d) * push;
            n.dy += (y / d) * push;
          }
    }
    for (const { a, b } of links) {
      const x = b.x - a.x;
      const y = b.y - a.y;
      const d = Math.max(1, Math.hypot(x, y));
      const pull = ((d - 60) * 0.09) / Math.sqrt(Math.min(a.near.length, b.near.length));
      a.dx += (x / d) * pull;
      a.dy += (y / d) * pull;
      b.dx -= (x / d) * pull;
      b.dy -= (y / d) * pull;
    }
    for (const n of nodes) {
      const d = Math.hypot(n.dx, n.dy);
      const most = 24 * heat + 0.5;
      const cut = d > most ? most / d : 1;
      n.x += n.dx * cut;
      n.y += n.dy * cut;
    }
  }

  // ---- drawing
  let [scale, ox, oy, over, picked, found] = [1, 0, 0, null, null, null];
  const colour = {};
  let ink, dim, back, line;
  const paint = () => {
    const style = getComputedStyle(document.documentElement);
    const get = (n) => style.getPropertyValue(n).trim();
    [ink, dim, back, line] = ['--fleet-color-ink', '--fleet-color-ink-muted', '--fleet-color-bg-elevated', '--fleet-color-border'].map(get);
    const tones = { part: 'compute', data: 'store', flow: 'message', decision: 'edge', feature: '5', doc: 'people', topic: '6' };
    for (const [kind, tone] of Object.entries(tones)) colour[kind] = get(`--arch-tone-${tone}`);
    draw();
  };
  const draw = () => {
    const ratio = window.devicePixelRatio || 1;
    const [w, h] = [canvas.clientWidth, canvas.clientHeight];
    if (canvas.width !== Math.round(w * ratio) || canvas.height !== Math.round(h * ratio)) {
      canvas.width = Math.round(w * ratio);
      canvas.height = Math.round(h * ratio);
    }
    pen.setTransform(ratio, 0, 0, ratio, 0, 0);
    pen.clearRect(0, 0, w, h);
    pen.translate(ox, oy);
    pen.scale(scale, scale);
    const centre = over ?? picked;
    const lit = centre ? new Set([centre, ...centre.near.map((x) => x[1])]) : found;
    for (const l of links) {
      if (!l.a.shown || !l.b.shown) continue;
      const on = centre ? l.a === centre || l.b === centre : false;
      pen.strokeStyle = on ? colour[centre.kind] : line;
      pen.globalAlpha = on ? 1 : lit ? 0.35 : 0.9;
      pen.lineWidth = (on ? 1.8 : 1) / scale;
      pen.beginPath();
      pen.moveTo(l.a.x, l.a.y);
      pen.lineTo(l.b.x, l.b.y);
      pen.stroke();
    }
    for (const n of nodes) {
      if (!n.shown) continue;
      pen.globalAlpha = !lit || lit.has(n) ? 1 : 0.2;
      pen.fillStyle = colour[n.kind];
      pen.beginPath();
      pen.arc(n.x, n.y, n.r, 0, 7);
      pen.fill();
      if (n === picked) {
        pen.strokeStyle = ink;
        pen.lineWidth = 2 / scale;
        pen.stroke();
      }
    }
    // Names, the most connected first, and none on top of another.
    const taken = [];
    const size = 12 / scale;
    pen.font = `500 ${size}px ${getComputedStyle(document.body).fontFamily}`;
    pen.textAlign = 'center';
    pen.lineJoin = 'round';
    const order = nodes.filter((n) => n.shown && (!lit || lit.has(n)));
    order.sort((a, b) => (b === centre) - (a === centre) || b.near.length - a.near.length);
    for (const n of order.slice(0, 400)) {
      const text = n.title.length > 34 ? `${n.title.slice(0, 33)}…` : n.title;
      const half = pen.measureText(text).width / 2 + 3 / scale;
      const y = n.y + n.r + size * 1.1;
      const box = [n.x - half, y - size, n.x + half, y + size * 0.3];
      if (taken.some((t) => box[0] < t[2] && box[2] > t[0] && box[1] < t[3] && box[3] > t[1])) continue;
      taken.push(box);
      pen.globalAlpha = 1;
      pen.strokeStyle = back;
      pen.lineWidth = 4 / scale;
      pen.strokeText(text, n.x, y);
      pen.fillStyle = n === centre ? ink : dim;
      pen.fillText(text, n.x, y);
    }
    pen.globalAlpha = 1;
  };
  const fit = (some = nodes.filter((n) => n.shown)) => {
    if (!some.length) return draw();
    const xs = some.map((n) => n.x);
    const ys = some.map((n) => n.y);
    const [l, r, t, b] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
    const [w, h] = [canvas.clientWidth, canvas.clientHeight];
    scale = Math.min(2, (w - 90) / Math.max(80, r - l), (h - 80) / Math.max(80, b - t));
    ox = w / 2 - ((l + r) / 2) * scale;
    oy = h / 2 - ((t + b) / 2) * scale;
    draw();
  };
  const zoom = (by, x = canvas.clientWidth / 2, y = canvas.clientHeight / 2) => {
    const next = Math.min(8, Math.max(0.05, scale * by));
    ox = x - ((x - ox) * next) / scale;
    oy = y - ((y - oy) * next) / scale;
    scale = next;
    draw();
  };

  // ---- the card of a node
  const make = (tag, props, ...children) => {
    const el = Object.assign(document.createElement(tag), props);
    el.append(...children);
    return el;
  };
  const pick = (n) => {
    picked = n;
    card.hidden = !n;
    if (n) {
      const groups = new Map();
      for (const [l, other, out] of n.near) {
        const title = data.says[l.says][out ? 0 : 1];
        if (!groups.has(title)) groups.set(title, []);
        groups.get(title).push(other);
      }
      card.className = `card k-${n.kind}`;
      card.replaceChildren(
        n.href ? make('a', { href: n.href, textContent: n.title }) : make('b', { textContent: n.title }),
        make('p', { textContent: n.summary }),
        ...[...groups].map(([title, others]) => {
          const names = others.slice(0, 12).flatMap((o, i) => {
            const b = make('a', { href: o.href || '#', textContent: o.title });
            return i ? [', ', b] : [b];
          });
          return make('p', {}, make('b', { textContent: `${title}: ` }), ...names, others.length > 12 ? ` and ${others.length - 12} more` : '');
        }),
      );
    }
    draw();
  };

  // ---- hands
  const at = (e) => {
    const box = canvas.getBoundingClientRect();
    return [e.clientX - box.left, e.clientY - box.top];
  };
  const under = (e) => {
    const [px, py] = at(e);
    const [x, y] = [(px - ox) / scale, (py - oy) / scale];
    let best = null;
    let least = 10 / scale;
    for (const n of nodes) {
      const d = Math.hypot(n.x - x, n.y - y) - n.r;
      if (n.shown && d < least) [best, least] = [n, d];
    }
    return best;
  };
  const down = new Map();
  let moved = false;
  canvas.addEventListener('pointerdown', (e) => {
    canvas.setPointerCapture(e.pointerId);
    down.set(e.pointerId, at(e));
    moved = false;
  });
  canvas.addEventListener('pointermove', (e) => {
    const [x, y] = at(e);
    const last = down.get(e.pointerId);
    if (!last) {
      const n = under(e);
      if (n !== over) {
        over = n;
        canvas.style.cursor = n ? 'pointer' : 'grab';
        draw();
      }
      return;
    }
    if (down.size === 2) {
      const other = [...down].find(([id]) => id !== e.pointerId)[1];
      const before = Math.hypot(last[0] - other[0], last[1] - other[1]);
      zoom(Math.hypot(x - other[0], y - other[1]) / Math.max(1, before), (x + other[0]) / 2, (y + other[1]) / 2);
      moved = true;
    } else if (moved || Math.hypot(x - last[0], y - last[1]) > 3) {
      moved = true;
      ox += x - last[0];
      oy += y - last[1];
      draw();
    } else return;
    down.set(e.pointerId, [x, y]);
  });
  const up = (e) => {
    down.delete(e.pointerId);
    if (!moved && e.type === 'pointerup') pick(under(e));
  };
  canvas.addEventListener('pointerup', up);
  canvas.addEventListener('pointercancel', up);
  canvas.addEventListener('pointerleave', () => {
    if (over) {
      over = null;
      draw();
    }
  });
  canvas.addEventListener('dblclick', (e) => {
    const n = under(e);
    if (n?.href) location.href = n.href;
  });
  canvas.addEventListener(
    'wheel',
    (e) => {
      e.preventDefault();
      zoom(Math.exp(-e.deltaY / 400), ...at(e));
    },
    { passive: false },
  );
  for (const b of holder.querySelectorAll('[data-zoom]'))
    b.addEventListener('click', () => (b.dataset.zoom === 'fit' ? fit() : zoom(b.dataset.zoom === 'in' ? 1.4 : 1 / 1.4)));
  for (const box of holder.querySelectorAll('[data-kind]'))
    box.addEventListener('change', () => {
      for (const n of nodes) if (n.kind === box.dataset.kind) n.shown = box.checked;
      if (picked && !picked.shown) pick(null);
      draw();
    });
  const field = holder.querySelector('[data-find]');
  field.addEventListener('input', () => {
    const q = field.value.trim().toLowerCase();
    const hits = q ? nodes.filter((n) => n.shown && n.title.toLowerCase().includes(q)) : [];
    found = q ? new Set(hits) : null;
    if (hits.length === 1) pick(hits[0]);
    else if (picked) pick(null);
    if (hits.length) fit(hits);
    else draw();
  });
  document.addEventListener('keydown', (e) => e.key === 'Escape' && picked && pick(null));
  document.addEventListener('arch-theme', paint);
  matchMedia('(prefers-color-scheme: dark)').addEventListener('change', paint);
  new ResizeObserver(() => draw()).observe(canvas);
  paint();
  fit();
  const wanted = nodes.find((n) => n.i === Number(new URLSearchParams(location.search).get('node') ?? NaN));
  if (wanted) pick(wanted);
})();
