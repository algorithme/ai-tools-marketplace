/* visualize-pr drawing kit: lays out and draws the page's diagrams as SVG.
 *
 * The page inlines this file and calls VisualKit.mount(document); Node tests require() it.
 * render.py validates every spec first, so the kit trusts its input. The spec format is in
 * references/diagrams.md; adr/0008 says why the page draws its own diagrams.
 *
 * layoutGraph / layoutSequence and findOverlaps are pure: they take a spec and a
 * measure(text, font) function and return plain geometry. Only draw and mount touch the DOM.
 */
'use strict';
const VisualKit = (() => {
  // Text is measured with exactly these font strings and drawn with them.
  const FONTS = {
    name: '700 15px Manrope, system-ui, sans-serif',
    text: '400 13px Manrope, system-ui, sans-serif',
    label: '600 13px Manrope, system-ui, sans-serif',
    mono: '400 13px "JetBrains Mono", ui-monospace, monospace',
  };
  const LINE = {name: 20, text: 18, label: 18, mono: 20};
  const SIZE = {name: 15, text: 13, label: 13, mono: 13};
  const NS = 'http://www.w3.org/2000/svg';
  const PAD = 14, MARGIN = 16, GAP_X = 64, GAP_Y = 56, ZONE_PAD = 14, ZONE_HEAD = 24;
  const PORT_GAP = 14, STUB = 20, LABEL_H = 16, MEMBER = 20, GUTTER = 22;
  const MARK = /\s*«(new|changed|removed)»\s*$/;
  const GLYPH = {new: '+', changed: '~', removed: '−'};
  const OPP = {left: 'right', right: 'left', top: 'bottom', bottom: 'top'};
  const DIR = {top: [0, -1], bottom: [0, 1], left: [-1, 0], right: [1, 0]};
  const horizontal = side => side === 'left' || side === 'right';

  // ── text ──────────────────────────────────────────────────────────────────
  const baseline = (top, font) => top + (LINE[font] + SIZE[font] * 0.7) / 2;
  const text = (t, x, y, font, cls, anchor = 'middle') =>
    ({tag: 'text', a: {x, y, class: cls, 'text-anchor': anchor}, text: t, font: FONTS[font]});
  const label = (t, x, y, w, cls = 'k-lbl') => ({text: t, x, y, w, h: LABEL_H, cls});
  const labelItem = l => text(l.text, l.x, l.y + 12, 'label', l.cls, 'start');

  function lines(n) {
    const out = String(n.label || '').split('\n').filter(Boolean).map(t => ({t, font: 'name'}));
    for (const t of [].concat(n.sub || [])) out.push({t: String(t), font: 'text'});
    return out;
  }
  const blockW = (ls, measure) => Math.max(0, ...ls.map(l => measure(l.t, FONTS[l.font])));
  const blockH = ls => ls.reduce((sum, l) => sum + LINE[l.font], 0);
  function stack(ls, cx, top) {
    return ls.map(l => {
      const item = text(l.t, cx, baseline(top, l.font), l.font, l.font === 'name' ? 'k-t' : 'k-s');
      top += LINE[l.font];
      return item;
    });
  }

  // ── nodes ─────────────────────────────────────────────────────────────────
  function measureNode(n, measure) {
    if (n.shape === 'class' || n.shape === 'table') return measureClass(n, measure);
    const ls = lines(n), tw = blockW(ls, measure), th = blockH(ls);
    switch (n.shape) {
      case 'start': return {w: 20, h: 20, ls: []};
      case 'end': return {w: 24, h: 24, ls: []};
      case 'decision': return {w: Math.max(120, 2 * (tw + 12)), h: Math.max(64, 2 * (th + 10)), ls};
      case 'usecase': return {w: Math.max(120, tw * 1.42 + 24), h: Math.max(48, th * 1.42 + 16), ls};
      case 'actor': return {w: Math.max(40, tw + 8), h: 48 + th, ls};
      case 'store': return {w: Math.max(120, tw + 2 * PAD), h: Math.max(48, th + 20) + 16, ls};
      case 'doc': return {w: Math.max(120, tw + 2 * PAD + 12), h: Math.max(48, th + 20), ls};
      default: return {w: Math.max(120, tw + 2 * PAD), h: Math.max(48, th + 20), ls};
    }
  }

  function measureClass(n, measure) {
    const stereo = n.stereotype || (n.shape === 'table' ? 'table' : '');
    const st = [stereo && `«${stereo}»`, n.file].filter(Boolean).join(' ');
    const rows = list => (list || []).map(s => {
      const m = MARK.exec(s);
      return {t: m ? s.slice(0, m.index) : s, mark: m ? m[1] : null};
    });
    const fields = rows(n.fields), methods = rows(n.methods), tag = n.change || '';
    const head = st ? 50 : 32;
    const memberW = Math.max(0, ...fields.concat(methods).map(r => measure(r.t, FONTS.mono)));
    const tagW = tag ? measure(tag, FONTS.label) + 16 : 0;  // the tag shares the top row: with st, or else the name
    const w = Math.max(160, measure(n.label, FONTS.name) + (st ? 0 : tagW) + 2 * PAD,
      memberW + GUTTER + PAD + (n.lives ? 14 : 0), measure(st, FONTS.text) + tagW + 2 * PAD);
    const comp = list => list.length ? 12 + MEMBER * list.length : 0;
    return {w, h: head + comp(fields) + comp(methods), head, st, fields, methods, tag};
  }

  function classItems(n, m, x, y) {
    const {w, h, head, st, fields, methods, tag} = m;
    const out = [
      {tag: 'rect', a: {x, y, width: w, height: h, rx: 6, class: 'k-frame'}},
      {tag: 'path', a: {class: 'k-head',
        d: `M${x},${y + head} V${y + 6} Q${x},${y} ${x + 6},${y} H${x + w - 6} Q${x + w},${y} ${x + w},${y + 6} V${y + head} Z`}},
    ];
    if (st) out.push(text(st, x + PAD, y + 19, 'text', 'k-st', 'start'));
    if (tag) out.push(text(tag, x + w - 12, y + 19, 'label', 'k-tag', 'end'));
    out.push(text(n.label, x + PAD, y + (st ? 40 : 21), 'name', 'k-t', 'start'));
    let top = y + head;
    for (const list of [fields, methods]) {
      if (!list.length) continue;
      out.push({tag: 'path', a: {d: `M${x},${top} H${x + w}`, class: 'k-div'}});
      list.forEach((r, i) => {
        const ry = top + 6 + i * MEMBER;
        if (r.mark) {
          out.push({tag: 'rect', a: {x: x + 1.5, y: ry, width: w - 3, height: MEMBER, class: `k-row k-row-${r.mark}`}});
          out.push(text(GLYPH[r.mark], x + 11, ry + 14.5, 'mono', `k-glyph k-glyph-${r.mark}`));
        }
        out.push(text(r.t, x + GUTTER, ry + 14.5, 'mono', r.mark === 'removed' ? 'k-m k-m-removed' : 'k-m', 'start'));
      });
      top += 12 + MEMBER * list.length;
    }
    return out;
  }

  function nodeItems(n, m, x, y) {
    if (n.shape === 'class' || n.shape === 'table') return classItems(n, m, x, y).concat(livesBadge(n, m, x, y));
    const {w, h, ls} = m, cx = x + w / 2, cy = y + h / 2, th = blockH(ls), out = [];
    const path = (d, cls = 'k-shape') => out.push({tag: 'path', a: {d, class: cls}});
    let textTop = cy - th / 2;
    switch (n.shape) {
      case 'start': return [{tag: 'circle', a: {cx, cy, r: 10, class: 'k-dot'}}];
      case 'end': return [{tag: 'circle', a: {cx, cy, r: 12, class: 'k-shape'}}, {tag: 'circle', a: {cx, cy, r: 7, class: 'k-dot'}}];
      case 'decision': path(`M${cx},${y} L${x + w},${cy} L${cx},${y + h} L${x},${cy} Z`); break;
      case 'usecase': out.push({tag: 'ellipse', a: {cx, cy, rx: w / 2, ry: h / 2, class: 'k-shape'}}); break;
      case 'actor':
        out.push({tag: 'circle', a: {cx, cy: y + 9, r: 8, class: 'k-shape'}});
        path(`M${cx},${y + 17} V${y + 32} M${cx - 12},${y + 23} H${cx + 12} M${cx - 10},${y + 44} L${cx},${y + 32} L${cx + 10},${y + 44}`, 'k-stick');
        textTop = y + 48;
        break;
      case 'store': {
        const c = 8;
        path(`M${x},${y + c} V${y + h - c} A${w / 2},${c} 0 0 0 ${x + w},${y + h - c} V${y + c} A${w / 2},${c} 0 0 0 ${x},${y + c} Z`);
        path(`M${x},${y + c} A${w / 2},${c} 0 0 0 ${x + w},${y + c}`, 'k-rim');
        textTop = cy + c / 2 - th / 2;
        break;
      }
      case 'doc':
        path(`M${x},${y} H${x + w - 14} L${x + w},${y + 14} V${y + h} H${x} Z`);
        path(`M${x + w - 14},${y} V${y + 14} H${x + w}`, 'k-rim');
        break;
      case 'state': out.push({tag: 'rect', a: {x, y, width: w, height: h, rx: Math.min(18, h / 2), class: 'k-shape'}}); break;
      default: out.push({tag: 'rect', a: {x, y, width: w, height: h, rx: 8, class: 'k-shape'}});
    }
    return out.concat(stack(ls, cx, textTop), livesBadge(n, m, x, y));
  }

  // Four small squares: this box opens a "where its data lives" pop-over.
  function livesBadge(n, m, x, y) {
    if (!n.lives) return [];
    const bx = x + m.w - 19, by = y + m.h - 19;
    return [[0, 0], [6, 0], [0, 6], [6, 6]].map(([dx, dy]) =>
      ({tag: 'rect', a: {x: bx + dx, y: by + dy, width: 5, height: 5, class: 'k-lives'}}));
  }

  // ── graph layout ──────────────────────────────────────────────────────────
  const between = (a, b) => {  // integers strictly between a and b
    const out = [], s = Math.sign(b - a);
    for (let i = a + s; s && i !== b; i += s) out.push(i);
    return out;
  };

  // Default [exit side, enter side] for a route from cell p to cell q: straight when in line,
  // otherwise one bend, turning where no box sits in the way.
  function defaultSides(p, q, free) {
    const dr = q[0] - p[0], dc = q[1] - p[1];
    const hs = dc > 0 ? 'right' : 'left', vs = dr > 0 ? 'bottom' : 'top';
    if (dr === 0) return [hs, OPP[hs]];
    if (dc === 0) return [vs, OPP[vs]];
    const clear = cells => cells.every(([r, c]) => free(r, c));
    const hCells = [...between(p[1], q[1]), q[1]].map(c => [p[0], c]).concat(between(p[0], q[0]).map(r => [r, q[1]]));
    const vCells = [...between(p[0], q[0]), q[0]].map(r => [r, p[1]]).concat(between(p[1], q[1]).map(c => [q[0], c]));
    return clear(hCells) || !clear(vCells) ? [hs, OPP[vs]] : [vs, OPP[hs]];
  }

  // The far end's side when only one end's side is given; (dr, dc) points from that end to the other.
  function complete(side, dr, dc) {
    const along = horizontal(side) ? dc : dr, across = horizontal(side) ? dr : dc;
    const forward = side === 'right' || side === 'bottom' ? along > 0 : along < 0;
    if (across === 0) return forward ? OPP[side] : side;
    if (along === 0) return side;
    return horizontal(side) ? (dr > 0 ? 'top' : 'bottom') : (dc > 0 ? 'left' : 'right');
  }

  function sides(e, free) {
    const a = [e.a.r, e.a.c], b = [e.b.r, e.b.c], s = e.spec;
    if (e.a === e.b) return {exit: s.exit || 'right', enter: s.enter || s.exit || 'right'};
    if (s.via) return {exit: s.exit || defaultSides(a, s.via, free)[0], enter: s.enter || defaultSides(s.via, b, free)[1]};
    if (s.exit && !s.enter) return {exit: s.exit, enter: complete(s.exit, b[0] - a[0], b[1] - a[1])};
    if (s.enter && !s.exit) return {exit: complete(s.enter, a[0] - b[0], a[1] - b[1]), enter: s.enter};
    const [exit, enter] = defaultSides(a, b, free);
    return {exit: s.exit || exit, enter: s.enter || enter};
  }

  const progress = (p, q, d) => (q[0] - p[0]) * d[0] + (q[1] - p[1]) * d[1];

  // Orthogonal path leaving p in direction d and arriving at q travelling in direction e.
  function connect(p, d, q, e) {
    const [px, py] = p, [qx, qy] = q;
    if (d[0] === e[0] && d[1] === e[1]) {
      if (progress(p, q, d) > 0) {
        if (d[0] ? py === qy : px === qx) return [p, q];
        const m = d[0] ? (px + qx) / 2 : (py + qy) / 2;
        return d[0] ? [p, [m, py], [m, qy], q] : [p, [px, m], [qx, m], q];
      }
    } else if (d[0] === -e[0] && d[1] === -e[1]) {
      const ext = d[0] ? (d[0] > 0 ? Math.max(px, qx) : Math.min(px, qx)) + d[0] * STUB
        : (d[1] > 0 ? Math.max(py, qy) : Math.min(py, qy)) + d[1] * STUB;
      return d[0] ? [p, [ext, py], [ext, qy], q] : [p, [px, ext], [qx, ext], q];
    } else {
      const c = d[0] ? [qx, py] : [px, qy];
      if (progress(p, c, d) > 0 && progress(c, q, e) > 0) return [p, c, q];
    }
    const p2 = [px + d[0] * STUB, py + d[1] * STUB], q2 = [qx - e[0] * STUB, qy - e[1] * STUB];
    return [p, p2, d[0] ? [p2[0], q2[1]] : [q2[0], p2[1]], q2, q];
  }

  // Path leaving p in direction d to the point v, arriving from any direction.
  function toPoint(p, d, v) {
    const ahead = progress(p, v, d);
    if (ahead > 0 && (d[0] ? p[1] === v[1] : p[0] === v[0])) return [p, v];
    if (ahead > 0) return [p, d[0] ? [v[0], p[1]] : [p[0], v[1]], v];
    const p2 = [p[0] + d[0] * STUB, p[1] + d[1] * STUB];
    return [p, p2, d[0] ? [p2[0], v[1]] : [v[0], p2[1]], v];
  }

  function simplify(points) {
    const out = [];
    for (const p of points) {
      const last = out[out.length - 1];
      if (last && last[0] === p[0] && last[1] === p[1]) continue;
      const prev = out[out.length - 2];
      if (prev && ((prev[0] === last[0] && last[0] === p[0]) || (prev[1] === last[1] && last[1] === p[1]))) out.pop();
      out.push(p);
    }
    return out;
  }

  // Where an edge meets a node: the middle of a side, slid by `offset` along it and kept on the
  // outline of a diamond, ellipse or circle.
  function port(n, side, offset) {
    const {x, y, w, h} = n.box, along = horizontal(side) ? h / 2 : w / 2, across = horizontal(side) ? w / 2 : h / 2;
    const t = Math.min(1, Math.abs(offset) / along), shape = n.spec.shape;
    const inset = shape === 'decision' ? across * t
      : ['usecase', 'start', 'end'].includes(shape) ? across * (1 - Math.sqrt(1 - t * t)) : 0;
    return {top: [x + w / 2 + offset, y + inset], bottom: [x + w / 2 + offset, y + h - inset],
      left: [x + inset, y + h / 2 + offset], right: [x + w - inset, y + h / 2 + offset]}[side];
  }

  // Spread the ports of edges that share one side of a node, ordered by where the other end lies.
  function portOffsets(edges) {
    const groups = new Map();
    for (const e of edges) {
      for (const end of ['from', 'to']) {
        const n = end === 'from' ? e.a : e.b, side = end === 'from' ? e.exit : e.enter;
        const far = e.spec.via || (end === 'from' ? [e.b.r, e.b.c] : [e.a.r, e.a.c]);
        const key = horizontal(side) ? [far[0], far[1]] : [far[1], far[0]];
        const k = n.id + '|' + side;
        if (!groups.has(k)) groups.set(k, {n, side, list: []});
        groups.get(k).list.push({e, end, key});
      }
    }
    for (const {n, side, list} of groups.values()) {
      list.sort((p, q) => p.key[0] - q.key[0] || p.key[1] - q.key[1] || p.e.i - q.e.i || (p.end === 'from' ? -1 : 1));
      const gap = Math.min(PORT_GAP, (horizontal(side) ? n.m.h : n.m.w) / (list.length + 1));
      list.forEach((entry, i) => {
        entry.e[entry.end + 'Offset'] = (i - (list.length - 1) / 2) * gap;
        entry.e[entry.end + 'Count'] = list.length;
      });
    }
    // A lone end lines up with its busy end when the offset fits on its side; otherwise the edge bends.
    const fits = (n, side, offset) => Math.abs(offset) < (horizontal(side) ? n.m.h : n.m.w) / 2;
    for (const e of edges) {
      if (!e.straight) continue;
      if (e.fromCount === 1 && e.toCount > 1 && fits(e.a, e.exit, e.toOffset)) e.fromOffset = e.toOffset;
      if (e.toCount === 1 && e.fromCount > 1 && fits(e.b, e.enter, e.fromOffset)) e.toOffset = e.fromOffset;
    }
  }

  const MULT = new Set(['1', '0..1', '1..*', '0..*']);
  const crowW = v => (MULT.has(v) ? 24 : 0);

  function layoutGraph(spec, measure) {
    const nodes = spec.nodes.map(n => ({spec: n, id: n.id, r: n.at[0], c: n.at[1], m: measureNode(n, measure)}));
    const byId = new Map(nodes.map(n => [n.id, n]));
    const taken = new Set(nodes.map(n => n.r + ',' + n.c));
    const free = (r, c) => !taken.has(r + ',' + c);
    const zones = spec.zones || [];
    const edges = (spec.edges || []).map((s, i) => ({spec: s, i, a: byId.get(s.from), b: byId.get(s.to)}));
    const tables = e => e.a.spec.shape === 'table' && e.b.spec.shape === 'table';
    for (const e of edges) {
      Object.assign(e, sides(e, free));
      e.straight = !e.spec.via && e.a !== e.b && e.enter === OPP[e.exit] &&
        (horizontal(e.exit) ? e.a.r === e.b.r && (e.exit === 'right') === (e.b.c > e.a.c)
          : e.a.c === e.b.c && (e.exit === 'bottom') === (e.b.r > e.a.r));
    }
    portOffsets(edges);

    // grid: each column as wide as its widest box, each gap wide enough for its labels and zones
    const cells = nodes.map(n => [n.r, n.c]).concat(edges.filter(e => e.spec.via).map(e => e.spec.via), zones.map(z => z.to));
    const R = 1 + Math.max(0, ...cells.map(p => p[0])), C = 1 + Math.max(0, ...cells.map(p => p[1]));
    const colW = Array(C).fill(40), rowH = Array(R).fill(30);
    for (const n of nodes) {
      colW[n.c] = Math.max(colW[n.c], n.m.w);
      rowH[n.r] = Math.max(rowH[n.r], n.m.h);
    }
    const endW = (e, k) => {
      const v = (e.spec.ends || [])[k];
      return v ? (tables(e) ? crowW(v) : measure(v, FONTS.label) + 8) : 0;
    };
    const gapX = Array(C).fill(GAP_X), gapY = Array(R).fill(GAP_Y);
    for (const e of edges) {
      const lw = e.spec.label ? measure(e.spec.label, FONTS.label) : 0;
      if (e.a === e.b && horizontal(e.exit)) {  // a loop and its label sit in the gap beside the box
        const g = e.exit === 'right' ? e.a.c : e.a.c - 1;
        if (g >= 0) gapX[g] = Math.max(gapX[g], STUB + lw + 28);
      }
      if (!e.straight || !horizontal(e.exit) || Math.abs(e.a.c - e.b.c) !== 1) continue;
      const g = Math.min(e.a.c, e.b.c);
      gapX[g] = Math.max(gapX[g], Math.max(lw, endW(e, 0) + endW(e, 1)) + 40);
    }
    const starts = (k, i) => zones.some(z => z.from[k] === i), ends = (k, i) => zones.some(z => z.to[k] === i);
    const colX = [], rowY = [];
    let x = MARGIN + (starts(1, 0) ? ZONE_PAD : 0);
    for (let c = 0; c < C; c++) {
      colX.push(x);
      x += colW[c] + gapX[c] + (ends(1, c) ? ZONE_PAD : 0) + (starts(1, c + 1) ? ZONE_PAD : 0);
    }
    let y = MARGIN + (starts(0, 0) ? ZONE_PAD + ZONE_HEAD : 0);
    for (let r = 0; r < R; r++) {
      rowY.push(y);
      y += rowH[r] + gapY[r] + (ends(0, r) ? ZONE_PAD : 0) + (starts(0, r + 1) ? ZONE_PAD + ZONE_HEAD : 0);
    }
    for (const n of nodes) n.box = {x: colX[n.c] + (colW[n.c] - n.m.w) / 2, y: rowY[n.r] + (rowH[n.r] - n.m.h) / 2, w: n.m.w, h: n.m.h};
    const center = ([r, c]) => [colX[c] + colW[c] / 2, rowY[r] + rowH[r] / 2];

    const g = {kind: 'graph', nodes: [], edges: [], zones: [], markers: new Set()};
    for (const z of zones) {
      const rect = {x: colX[z.from[1]] - ZONE_PAD, y: rowY[z.from[0]] - ZONE_PAD - ZONE_HEAD};
      rect.w = colX[z.to[1]] + colW[z.to[1]] + ZONE_PAD - rect.x;
      rect.h = rowY[z.to[0]] + rowH[z.to[0]] + ZONE_PAD - rect.y;
      g.zones.push({id: z.id, rect, labels: [label(z.label, rect.x + 12, rect.y + 6, measure(z.label, FONTS.label), 'k-zl')]});
    }
    for (const n of nodes) g.nodes.push({id: n.id, spec: n.spec, m: n.m, box: n.box});
    for (const e of edges) {
      const p0 = port(e.a, e.exit, e.fromOffset), p1 = port(e.b, e.enter, e.toOffset);
      const d1 = DIR[e.enter].map(v => -v);
      const points = e.spec.via
        ? toPoint(p0, DIR[e.exit], center(e.spec.via)).concat(toPoint(p1, DIR[e.enter], center(e.spec.via)).reverse().slice(1))
        : connect(p0, DIR[e.exit], p1, d1);
      g.edges.push({from: e.a.id, to: e.b.id, spec: e.spec, table: tables(e), points: simplify(points),
        offsets: [e.fromOffset, e.toOffset], exit: e.exit, enter: e.enter});
    }
    for (const e of g.edges) e.labels = edgeLabels(e, measure);
    finish(g);
    for (const z of g.zones) {
      const {x: zx, y: zy, w, h} = z.rect;
      z.items = [{tag: 'rect', a: {x: zx, y: zy, width: w, height: h, rx: 14, class: 'k-zone'}}].concat(z.labels.map(labelItem));
    }
    for (const n of g.nodes) n.items = nodeItems(n.spec, n.m, n.box.x, n.box.y);
    for (const e of g.edges) edgeItems(e, g.markers);
    return g;
  }

  // The main label sits on the longest segment, on the outer side of a bundle of parallel edges
  // (above or right by default); multiplicities sit beside each end, on the other side.
  function edgeLabels(e, measure) {
    const out = [], pts = e.points, last = pts.length - 2;
    let best = Math.floor(last / 2), bestLen = -1;  // a loop on one box: its outer segment
    for (let i = 0; e.from !== e.to && i <= last; i++) {
      const len = Math.abs(pts[i + 1][0] - pts[i][0]) + Math.abs(pts[i + 1][1] - pts[i][1]);
      if (len > bestLen) { best = i; bestLen = len; }
    }
    const offset = best === 0 ? e.offsets[0] : best === last ? e.offsets[1] : 0;
    const flip = e.exit === e.enter ? e.exit === 'left' || e.exit === 'bottom'  // a loop or U: label outside
      : offset !== 0 && (pts[best][1] === pts[best + 1][1] ? offset > 0 : offset < 0);
    if (e.spec.label) {
      const [a, b] = [pts[best], pts[best + 1]], w = measure(e.spec.label, FONTS.label);
      const mx = (a[0] + b[0]) / 2, my = (a[1] + b[1]) / 2;
      const cls = `k-lbl${changeClass(e.spec)}${e.spec.style === 'error' ? ' k-err' : ''}`;
      out.push(a[1] === b[1]
        ? label(e.spec.label, mx - w / 2, flip ? my + 3 : my - LABEL_H - 3, w, cls)
        : label(e.spec.label, flip ? mx - 7 - w : mx + 7, my - LABEL_H / 2, w, cls));
    }
    if (!e.table) {
      (e.spec.ends || []).forEach((v, k) => {
        if (!v) return;
        const [p, q] = k === 0 ? [pts[0], pts[1]] : [pts[pts.length - 1], pts[pts.length - 2]];
        const w = measure(v, FONTS.label), dx = Math.sign(q[0] - p[0]), dy = Math.sign(q[1] - p[1]);
        const x = dy === 0 ? (dx > 0 ? p[0] + 6 : p[0] - 6 - w) : (flip ? p[0] + 6 : p[0] - 6 - w);
        const y = dy === 0 ? (flip ? p[1] - 4 - LABEL_H : p[1] + 4) : (dy > 0 ? p[1] + 4 : p[1] - 4 - LABEL_H);
        out.push(label(v, x, y, w, 'k-end'));
      });
    }
    return out;
  }

  const changeClass = s => (s.change ? ` k-${s.change}` : '');
  function edgeColor(s) {
    if (s.style === 'error' || s.change === 'removed') return 'err';
    return s.change === 'new' || s.change === 'changed' ? 'new' : 'ink';
  }

  function edgeItems(e, markers) {
    const s = e.spec, color = edgeColor(s);
    const d = 'M' + e.points.map(p => p.join(',')).join(' L');
    const dashed = s.style === 'reads' || s.change === 'removed';
    const item = {tag: 'path', a: {d, class: `k-edge k-edge-${color}${dashed ? ' k-dash' : ''}`}};
    const use = kind => { markers.add(kind + '-' + color); return kind + '-' + color; };
    if (!e.table) {
      item.end = use({call: 'arrow', error: 'arrow', reads: 'open', owns: 'open', inherits: 'tri'}[s.style] || 'arrow');
      if (s.style === 'owns') item.start = use('diamond');
    }
    e.items = [item];
    if (e.table) (s.ends || []).forEach((v, k) => {
      const pts = e.points, [p, q] = k === 0 ? [pts[0], pts[1]] : [pts[pts.length - 1], pts[pts.length - 2]];
      if (MULT.has(v)) e.items.push({tag: 'path', a: {d: crowsFoot(v, p, q), class: `k-crow k-edge-${color}`}});
    });
    e.labelItems = e.labels.map(labelItem);
  }

  // Crow's-foot notation at the end p of a segment that runs towards q.
  function crowsFoot(v, p, q) {
    const u = [Math.sign(q[0] - p[0]), Math.sign(q[1] - p[1])], n = [-u[1], u[0]];
    const at = t => [p[0] + u[0] * t, p[1] + u[1] * t];
    const bar = t => { const c = at(t); return `M${c[0] + n[0] * 7},${c[1] + n[1] * 7} L${c[0] - n[0] * 7},${c[1] - n[1] * 7}`; };
    const ring = t => { const c = at(t); return `M${c[0] + 4},${c[1]} A4,4 0 1 0 ${c[0] - 4},${c[1]} A4,4 0 1 0 ${c[0] + 4},${c[1]}`; };
    const foot = () => { const c = at(12); return `M${p[0] + n[0] * 7},${p[1] + n[1] * 7} L${c[0]},${c[1]} L${p[0] - n[0] * 7},${p[1] - n[1] * 7}`; };
    return {'1': bar(6) + bar(12), '0..1': bar(6) + ring(17), '1..*': foot() + bar(17), '0..*': foot() + ring(19)}[v];
  }

  // Move everything inside a margin and size the canvas to fit it.
  function finish(g, extra = []) {
    const boxes = [...g.nodes.map(n => n.box), ...g.zones.map(z => z.rect), ...extra,
      ...g.zones.flatMap(z => z.labels), ...g.edges.flatMap(e => e.labels),
      ...g.edges.flatMap(e => e.points.map(([x, y]) => ({x, y, w: 0, h: 0})))];
    // measure everything before moving it: the shift moves the far edges by (dx, dy) too
    const minX = Math.min(...boxes.map(b => b.x)), minY = Math.min(...boxes.map(b => b.y));
    const maxX = Math.max(...boxes.map(b => b.x + b.w)), maxY = Math.max(...boxes.map(b => b.y + b.h));
    const dx = Math.max(0, MARGIN - minX), dy = Math.max(0, MARGIN - minY);
    const move = b => { b.x += dx; b.y += dy; };
    if (dx || dy) {
      g.nodes.forEach(n => move(n.box));
      g.zones.forEach(z => { move(z.rect); z.labels.forEach(move); });
      extra.forEach(move);
      g.edges.forEach(e => { e.labels.forEach(move); e.points = e.points.map(([x, y]) => [x + dx, y + dy]); });
    }
    g.width = Math.ceil(maxX + dx + MARGIN);
    g.height = Math.ceil(maxY + dy + MARGIN);
  }

  // ── overlap detector ──────────────────────────────────────────────────────
  // Plain-language problems a reader would see: an edge through a box it does not connect,
  // edges drawn on top of each other, labels on labels or boxes, anything off the canvas.
  function findOverlaps(g) {
    const out = new Set();
    const hit = (p, q) => p.x < q.x + q.w && q.x < p.x + p.w && p.y < q.y + q.h && q.y < p.y + p.h;
    const name = e => `${e.from}→${e.to}`;
    const segs = g.edges.flatMap(e => e.points.slice(1).map((b, i) => ({e, a: e.points[i], b, i})));
    const span = s => ({x: Math.min(s.a[0], s.b[0]), y: Math.min(s.a[1], s.b[1]),
      w: Math.abs(s.b[0] - s.a[0]), h: Math.abs(s.b[1] - s.a[1])});
    for (const s of segs) {
      for (const n of g.nodes) {
        // a port on a diamond, ellipse or circle sits inside its bounds: an edge's first and last
        // segments may start there, as long as they run away from the box
        const leaves = s.e.exit && s.i === 0 && n.id === s.e.from && progress(s.a, s.b, DIR[s.e.exit]) > 0;
        const arrives = s.e.enter && s.i === s.e.points.length - 2 && n.id === s.e.to && progress(s.b, s.a, DIR[s.e.enter]) > 0;
        if (leaves || arrives) continue;
        const b = n.box, inner = {x: b.x + 2, y: b.y + 2, w: b.w - 4, h: b.h - 4}, r = span(s);
        if (hit({x: r.x - 0.01, y: r.y - 0.01, w: r.w + 0.02, h: r.h + 0.02}, inner)) out.add(`edge ${name(s.e)} crosses ${n.id}`);
      }
    }
    for (let i = 0; i < segs.length; i++) {
      for (let j = i + 1; j < segs.length; j++) {
        const s = segs[i], t = segs[j];
        if (s.e === t.e) continue;
        const flatS = s.a[1] === s.b[1], flatT = t.a[1] === t.b[1];
        if (flatS !== flatT) continue;
        const k = flatS ? 1 : 0, o = 1 - k;
        if (Math.abs(s.a[k] - t.a[k]) >= 3) continue;
        const lo = Math.max(Math.min(s.a[o], s.b[o]), Math.min(t.a[o], t.b[o]));
        const hi = Math.min(Math.max(s.a[o], s.b[o]), Math.max(t.a[o], t.b[o]));
        if (hi - lo > 3) out.add(`edges ${name(s.e)} and ${name(t.e)} lie on each other`);
      }
    }
    const labels = g.zones.flatMap(z => z.labels).concat(g.edges.flatMap(e => e.labels));
    for (let i = 0; i < labels.length; i++) {
      for (let j = i + 1; j < labels.length; j++) {
        if (hit(labels[i], labels[j])) out.add(`labels "${labels[i].text}" and "${labels[j].text}" overlap`);
      }
      for (const n of g.nodes) if (hit(labels[i], n.box)) out.add(`label "${labels[i].text}" covers ${n.id}`);
    }
    const inside = b => b.x >= 0 && b.y >= 0 && b.x + b.w <= g.width && b.y + b.h <= g.height;
    for (const n of g.nodes) if (!inside(n.box)) out.add(`${n.id} is outside the drawing`);
    for (const l of labels) if (!inside(l)) out.add(`label "${l.text}" is outside the drawing`);
    for (const s of segs) if (!inside(span(s))) out.add(`edge ${name(s.e)} leaves the drawing`);
    return [...out];
  }

  // ── drawing ───────────────────────────────────────────────────────────────
  const MARKERS = {
    arrow: {d: 'M0,0 L10,5 L0,10 Z', w: 10, h: 10, ref: 10, cls: ''},
    open: {d: 'M0,0 L10,5 L0,10', w: 10, h: 10, ref: 10, cls: ' k-mk-open'},
    tri: {d: 'M1,1 L13,7 L1,13 Z', w: 14, h: 14, ref: 13, cls: ' k-mk-hollow'},
    diamond: {d: 'M0,5 L8,1 L16,5 L8,9 Z', w: 16, h: 10, ref: 0, cls: ''},
  };

  // Build the SVG with createElementNS and textContent only: labels are never parsed as markup.
  function draw(svg, g, prefix, name) {
    const doc = svg.ownerDocument;
    const make = item => {
      const el = doc.createElementNS(NS, item.tag);
      for (const [k, v] of Object.entries(item.a || {})) if (v !== undefined && v !== null) el.setAttribute(k, String(v));
      if (item.start) el.setAttribute('marker-start', `url(#${prefix}-${item.start})`);
      if (item.end) el.setAttribute('marker-end', `url(#${prefix}-${item.end})`);
      if (item.text !== undefined) el.textContent = item.text;
      if (item.font) el.style.font = item.font;
      return el;
    };
    svg.replaceChildren();
    svg.setAttribute('viewBox', `0 0 ${g.width} ${g.height}`);
    svg.setAttribute('width', String(g.width));
    svg.setAttribute('height', String(g.height));
    const pops = g.nodes.some(n => n.spec.lives);
    svg.setAttribute('role', pops ? 'group' : 'img');
    svg.setAttribute('aria-label', name);
    const defs = doc.createElementNS(NS, 'defs');
    for (const kind of g.markers) {
      const [shape, color] = kind.split('-'), m = MARKERS[shape];
      const marker = make({tag: 'marker', a: {id: `${prefix}-${kind}`, viewBox: `0 0 ${m.w} ${m.h}`, refX: m.ref, refY: m.h / 2,
        markerWidth: m.w, markerHeight: m.h, orient: 'auto', markerUnits: 'userSpaceOnUse'}});
      marker.append(make({tag: 'path', a: {d: m.d, class: `k-mk k-mk-${color}${m.cls}`}}));
      defs.append(marker);
    }
    svg.append(defs);
    for (const item of (g.under || []).concat(g.zones.flatMap(z => z.items), g.edges.flatMap(e => e.items))) svg.append(make(item));
    for (const n of g.nodes) {
      const s = n.spec, grp = make({tag: 'g', a: {class: `k-node k-${s.shape} k-${s.change || 'ctx'}`}});
      n.items.forEach(item => grp.append(make(item)));
      if (s.lives) {
        grp.setAttribute('tabindex', '0');
        grp.setAttribute('role', 'button');
        grp.setAttribute('aria-expanded', 'false');
        grp.setAttribute('aria-controls', 'kit-pop');
        grp.setAttribute('aria-label', `${String(s.label).replace(/\n/g, ' ')}: where its data lives`);
        grp.setAttribute('data-lives', JSON.stringify({name: s.label, ...s.lives}));
      }
      svg.append(grp);
    }
    for (const item of g.edges.flatMap(e => e.labelItems)) svg.append(make(item));
  }

  // ── page ──────────────────────────────────────────────────────────────────
  // Scale a figure to its column; below 60% it keeps 60% and scrolls sideways instead.
  function fit(fig) {
    const canvas = fig.querySelector('.kit-canvas'), svg = canvas && canvas.querySelector('svg');
    if (!svg || !canvas.clientWidth) return;
    const natural = Number(svg.getAttribute('width')), scale = Math.min(1, canvas.clientWidth / natural);
    svg.style.minWidth = scale < 0.6 ? Math.round(natural * 0.6) + 'px' : '';
    canvas.classList.toggle('wide', scale < 0.6);
    fig.dataset.fit = scale.toFixed(2);
    fig.dataset.h = String(Math.round(svg.getBoundingClientRect().height));
  }

  // Draw every <figure data-kit> once the fonts are in, then report for check_render.py.
  async function mount(doc) {
    const root = doc.documentElement;
    if (doc.fonts) {
      const fonts = Promise.all(Object.values(FONTS).map(f => doc.fonts.load(f))).catch(() => null);
      await Promise.race([fonts, new Promise(resolve => setTimeout(resolve, 3000))]);
      // a web font still loading would change text widths after they were measured; one that
      // failed leaves the fallback in place for good, which is what was measured
      const unusable = Object.values(FONTS).some(f => !doc.fonts.check(f));
      if (unusable && [...doc.fonts].some(face => face.status === 'loading')) root.dataset.fonts = 'late';
    }
    const ctx = doc.createElement('canvas').getContext('2d');
    const measure = (t, font) => { ctx.font = font; return ctx.measureText(t).width; };
    let failed = 0;
    const figures = [...doc.querySelectorAll('figure[data-kit]')];
    figures.forEach((fig, i) => {
      const canvas = fig.querySelector('.kit-canvas');
      try {
        const spec = JSON.parse(fig.querySelector('script.kit-spec').textContent);
        const g = spec.kind === 'sequence' ? layoutSequence(spec, measure) : layoutGraph(spec, measure);
        const overlaps = findOverlaps(g);
        if (overlaps.length) fig.dataset.overlaps = overlaps.join(' | ');
        const svg = doc.createElementNS(NS, 'svg');
        draw(svg, g, `k${i}`, fig.dataset.label || '');
        canvas.replaceChildren(svg);
      } catch (err) {
        failed++;
        fig.dataset.renderError = String((err && err.message) || err);
        const p = doc.createElement('p');
        p.className = 'kit-error';
        p.textContent = `This figure could not be drawn: ${fig.dataset.renderError}`;
        canvas.replaceChildren(p);
      }
    });
    figures.forEach(fit);
    if (typeof ResizeObserver === 'function') {
      const watch = new ResizeObserver(() => figures.forEach(fit));
      figures.forEach(fig => watch.observe(fig.querySelector('.kit-canvas')));
    }
    popover(doc);
    root.dataset.rendered = failed ? `errors:${failed}` : 'ok';
    root.dataset.height = String(root.scrollHeight);
  }

  // ── sequence layout ───────────────────────────────────────────────────────
  const SELF = 28, HEAD_H = 54, FPAD = 22, NEST = 10, ROW = 40;
  const FRAMES = new Set(['alt', 'opt', 'loop']);

  function layoutSequence(spec, measure) {
    const lanes = spec.lanes, idx = new Map(lanes.map((l, i) => [l.id, i]));
    const lw = t => measure(t, FONTS.label);
    const headW = lanes.map(l => Math.max(120, measure(l.name, FONTS.name) + 2 * PAD, l.sub ? measure(l.sub, FONTS.mono) + 2 * PAD : 0));
    const noteLines = s => String(s.label).split('\n');
    const noteW = s => Math.max(...noteLines(s).map(t => measure(t, FONTS.text))) + 24;
    const selfW = s => SELF + 10 + lw(s.label);
    const ends = s => [idx.get(s.from), idx.get(s.to === undefined ? s.from : s.to)];

    // frames: the lanes each one spans, and how many frames nest inside it
    const frames = [], open = [];
    for (const s of spec.steps) {
      if (FRAMES.has(s.type)) {
        const f = {s, lanes: new Set(), steps: [], elses: [], seps: [], parent: open[open.length - 1], inner: 0};
        frames.push(f);
        open.push(f);
      } else if (s.type === 'end') {
        const f = open.pop();
        if (!f) throw new Error('`end` closes no frame');
        if (f.parent) f.parent.inner = Math.max(f.parent.inner, f.inner + 1);
      } else if (s.type === 'else') {
        if (!open.length) throw new Error('`else` outside a frame');
        open[open.length - 1].elses.push(s);
      } else {
        for (const f of open) { f.steps.push(s); ends(s).forEach(i => f.lanes.add(i)); }
      }
    }
    if (open.length) throw new Error(`the \`${open[0].s.type}\` frame has no \`end\``);

    // lane spacing: wide enough for the heads and for every label between two lanes
    const gaps = lanes.slice(1).map((l, i) => (headW[i] + headW[i + 1]) / 2 + 24), needs = [];
    const need = (a, b, w) => { if (a !== b) needs.push([Math.min(a, b), Math.max(a, b), w]); };
    for (const s of spec.steps) {
      const [a, b] = ends(s);
      if (s.type === 'call' || s.type === 'return') need(a, b, lw(s.label) + 40);
      else if (s.type === 'self' && a < lanes.length - 1) need(a, a + 1, selfW(s) + 24);
      else if (s.type === 'note') need(a, b, noteW(s) - 40);
    }
    for (const f of frames) {
      const ls = [...f.lanes];
      f.lo = ls.length ? Math.min(...ls) : 0;
      f.hi = ls.length ? Math.max(...ls) : 0;
      f.pad = FPAD + NEST * f.inner;
      f.tabW = lw(f.s.type) + 22;
      f.headW = Math.max(f.tabW + (f.s.label ? 10 + lw(`[${f.s.label}]`) : 0), ...f.elses.map(s => 10 + lw(`[${s.label}]`))) + 12;
      need(f.lo, f.hi, f.headW - 2 * f.pad);
    }
    needs.sort((p, q) => (p[1] - p[0]) - (q[1] - q[0]));
    for (const [lo, hi, w] of needs) {
      let have = 0;
      for (let i = lo; i < hi; i++) have += gaps[i];
      if (w > have) for (let i = lo; i < hi; i++) gaps[i] += (w - have) / (hi - lo);
    }
    const X = [MARGIN + headW[0] / 2];
    gaps.forEach((gap, i) => X.push(X[i] + gap));

    // rows, top to bottom
    const g = {kind: 'sequence', nodes: [], edges: [], zones: [], markers: new Set(), under: []};
    lanes.forEach((l, i) => g.nodes.push({id: l.id, spec: {shape: 'lane', label: l.name}, lane: l,
      box: {x: X[i] - headW[i] / 2, y: MARGIN, w: headW[i], h: HEAD_H}}));
    const byStep = new Map(frames.map(f => [f.s, f])), noteBox = new Map(), stack = [];
    let y = MARGIN + HEAD_H + 40;
    for (const s of spec.steps) {
      const [a, b] = ends(s);
      if (s.type === 'call' || s.type === 'return') {
        const w = lw(s.label);
        g.edges.push(message(s, [[X[a], y], [X[b], y]], label(s.label, (X[a] + X[b]) / 2 - w / 2, y - LABEL_H - 3, w)));
        y += ROW;
      } else if (s.type === 'self') {
        const x = X[a];
        g.edges.push(message(s, [[x, y - 8], [x + SELF, y - 8], [x + SELF, y + 8], [x, y + 8]],
          label(s.label, x + SELF + 10, y - LABEL_H / 2, lw(s.label))));
        y += ROW + 4;
      } else if (s.type === 'note') {
        const w = noteW(s), h = noteLines(s).length * LINE.text + 12, top = y - 18;
        const x1 = a === b ? X[a] - w / 2 : Math.min(X[a], X[b]) - 20, x2 = a === b ? X[a] + w / 2 : Math.max(X[a], X[b]) + 20;
        const n = {id: `note ${g.nodes.length - lanes.length + 1}`, spec: {shape: 'note'}, lines: noteLines(s), box: {x: x1, y: top, w: x2 - x1, h}};
        g.nodes.push(n);
        noteBox.set(s, n.box);
        y = top + h + 30;
      } else if (FRAMES.has(s.type)) {
        const f = byStep.get(s);
        f.top = y - 22;
        stack.push(f);
        y += 32;
      } else if (s.type === 'else') {
        stack[stack.length - 1].seps.push({y: y - 22, label: s.label});
        y += 32;
      } else if (s.type === 'end') {
        stack.pop().bottom = y - 24;
        y += 6;
      }
    }
    // frame widths, innermost first: each frame encloses its lanes, loops, notes and inner frames
    for (const f of [...frames].reverse()) {
      f.x1 = X[f.lo] - f.pad;
      f.x2 = X[f.hi] + f.pad;
      for (const s of f.steps) {
        if (s.type === 'self') f.x2 = Math.max(f.x2, X[idx.get(s.from)] + selfW(s) + 8);
        const nb = noteBox.get(s);
        if (nb) { f.x1 = Math.min(f.x1, nb.x - 8); f.x2 = Math.max(f.x2, nb.x + nb.w + 8); }
      }
      for (const c of frames) if (c.parent === f) { f.x1 = Math.min(f.x1, c.x1 - NEST); f.x2 = Math.max(f.x2, c.x2 + NEST); }
      f.x2 = Math.max(f.x2, f.x1 + f.headW);
      const head = label(f.s.label ? `[${f.s.label}]` : '', f.x1 + f.tabW + 10, f.top + 3, f.headW - f.tabW - 22, 'k-guard');
      g.zones.push({id: `${f.s.type} ${f.s.label || ''}`.trim(), frame: f, rect: {x: f.x1, y: f.top, w: f.x2 - f.x1, h: f.bottom - f.top},
        labels: [{...head, x: f.x1, w: f.headW - 12}].concat(f.seps.map(sep => label(`[${sep.label}]`, f.x1 + 10, sep.y + 3, lw(`[${sep.label}]`), 'k-guard')))});
    }
    const bottom = {x: X[0], y: y - 20, w: 0, h: 0};
    finish(g, [bottom]);
    const lifeEnd = g.height - MARGIN;
    for (const n of g.nodes) {
      const {x, y: top, w, h} = n.box;
      if (n.lane) {
        g.under.push({tag: 'path', a: {d: `M${x + w / 2},${top + h} V${lifeEnd}`, class: 'k-life'}});
        n.items = [{tag: 'rect', a: {x, y: top, width: w, height: h, rx: 8, class: 'k-shape'}},
          text(n.lane.name, x + w / 2, top + 23, 'name', 'k-t')];
        if (n.lane.sub) n.items.push(text(n.lane.sub, x + w / 2, top + 42, 'mono', 'k-s'));
      } else {
        n.items = [{tag: 'path', a: {d: `M${x},${top} H${x + w - 10} L${x + w},${top + 10} V${top + h} H${x} Z`, class: 'k-note'}}]
          .concat(n.lines.map((t, i) => text(t, x + 12, top + 6 + baseline(i * LINE.text, 'text'), 'text', 'k-s', 'start')));
      }
    }
    for (const z of g.zones) {
      const f = z.frame, {x, y: top, w, h} = z.rect;
      z.items = [{tag: 'rect', a: {x, y: top, width: w, height: h, class: 'k-fr'}},
        {tag: 'path', a: {d: `M${x},${top} H${x + f.tabW} V${top + 14} L${x + f.tabW - 8},${top + 22} H${x} Z`, class: 'k-tab'}},
        text(f.s.type, x + 9, top + 15, 'label', 'k-tabt', 'start')];
      if (f.s.label) z.items.push(text(`[${f.s.label}]`, x + f.tabW + 10, top + 15, 'label', 'k-guard', 'start'));
      for (const [i, sep] of f.seps.entries()) {
        const l = z.labels[i + 1];
        z.items.push({tag: 'path', a: {d: `M${x},${sep.y + (top - f.top)} H${x + w}`, class: 'k-fr k-dash'}}, labelItem(l));
      }
    }
    for (const e of g.edges) seqItems(e, g.markers);
    return g;
  }

  function message(s, points, lbl) {
    lbl.cls = `k-lbl${changeClass(s)}${s.error ? ' k-err' : ''}`;
    return {from: s.from, to: s.to === undefined ? s.from : s.to, spec: s, points, labels: [lbl], offsets: [0, 0]};
  }

  function seqItems(e, markers) {
    const s = e.spec, color = edgeColor({style: s.error ? 'error' : s.type, change: s.change});
    const kind = (s.type === 'return' ? 'open' : 'arrow') + '-' + color;
    markers.add(kind);
    const dashed = s.type === 'return' || s.change === 'removed';
    e.items = [{tag: 'path', a: {d: 'M' + e.points.map(p => p.join(',')).join(' L'),
      class: `k-edge k-edge-${color}${dashed ? ' k-dash' : ''}`}, end: kind}];
    e.labelItems = e.labels.map(labelItem);
  }

  // ── "where data lives" pop-over ───────────────────────────────────────────
  // Opens on mouse hover, keyboard focus or tap. It stays open while the pointer is on the box or
  // on the pop-over, or while the box has focus; Esc, blur or a tap elsewhere closes it (WCAG 1.4.13).
  const WHERE = [['disk', 'On disk'], ['memory', 'In memory'], ['wire', 'On the wire'], ['logs', 'In logs']];

  function popover(doc) {
    const pop = doc.getElementById('kit-pop'), win = doc.defaultView;
    if (!pop) return;
    pop.setAttribute('data-ready', 'true');  // check_render.py: boxes with data can open it
    // dismissed: the box under the pointer when Esc closed it; hovering it does not reopen it
    // until the pointer has left. hovered: the box under the mouse, if any.
    let current = null, timer = 0, pressed = null, pointer = 'mouse', inPop = false, dismissed = null, hovered = null;
    const boxOf = t => (t && t.closest ? t.closest('[data-lives]') : null);
    function show(box) {
      win.clearTimeout(timer);
      if (current === box) return;
      hide();
      const data = JSON.parse(box.dataset.lives), title = doc.createElement('p'), list = doc.createElement('dl');
      title.className = 'kit-pop-title';
      title.textContent = String(data.name).replace(/\n/g, ' ');
      for (const [key, name] of WHERE) {
        const dt = doc.createElement('dt'), dd = doc.createElement('dd'), value = String(data[key] || '').trim();
        dt.textContent = name;
        dd.textContent = value || 'not stored';
        if (!value) dd.className = 'none';
        list.append(dt, dd);
      }
      pop.replaceChildren(title, list);
      pop.hidden = false;
      const r = box.getBoundingClientRect(), pw = pop.offsetWidth, ph = pop.offsetHeight;
      const below = r.bottom + 8 + ph <= win.innerHeight || r.top - 8 - ph < 0;
      pop.style.left = `${Math.max(8, Math.min(r.left, win.innerWidth - pw - 8)) + win.scrollX}px`;
      pop.style.top = `${(below ? r.bottom + 8 : r.top - 8 - ph) + win.scrollY}px`;
      box.setAttribute('aria-expanded', 'true');
      box.setAttribute('aria-describedby', 'kit-pop');
      current = box;
    }
    function hide() {
      win.clearTimeout(timer);
      if (!current) return;
      current.setAttribute('aria-expanded', 'false');
      current.removeAttribute('aria-describedby');
      pop.hidden = true;
      current = null;
    }
    const hideSoon = () => {
      win.clearTimeout(timer);
      timer = win.setTimeout(() => { if (current && doc.activeElement !== current) hide(); }, 300);
    };
    const onCurrent = t => !!t && (boxOf(t) === current || pop.contains(t));
    doc.addEventListener('pointerover', e => {
      if (e.pointerType !== 'mouse') return;
      const box = hovered = boxOf(e.target);
      if (box && box !== dismissed) show(box);
      else if (pop.contains(e.target)) win.clearTimeout(timer);
    });
    doc.addEventListener('pointerout', e => {
      if (e.pointerType !== 'mouse') return;
      if (boxOf(e.relatedTarget) !== boxOf(e.target)) {
        if (boxOf(e.target) === dismissed) dismissed = null;
        hovered = boxOf(e.relatedTarget);
      }
      if (current && onCurrent(e.target) && !onCurrent(e.relatedTarget)) hideSoon();
    });
    doc.addEventListener('pointerdown', e => {
      pointer = e.pointerType;
      pressed = boxOf(e.target);
      inPop = pop.contains(e.target);
      if (!pressed && !inPop) hide();
    });
    doc.addEventListener('pointercancel', () => { pressed = null; inPop = false; });
    doc.addEventListener('click', e => {
      const box = boxOf(e.target);
      if (box && pointer !== 'mouse' && current === box) hide();
      else if (box) { dismissed = null; show(box); }
      pressed = null;
      inPop = false;
    });
    doc.addEventListener('focusin', e => {
      const box = boxOf(e.target);
      if (box && box !== pressed) show(box);
    });
    doc.addEventListener('focusout', e => {
      const keep = inPop;  // a press inside the pop-over blurs its box but keeps it open
      inPop = false;
      if (current && !keep && boxOf(e.target) === current) hide();
    });
    doc.addEventListener('keydown', e => {
      if (e.key === 'Escape' && current) {
        dismissed = hovered === current ? current : null;
        return hide();
      }
      const box = boxOf(e.target);
      if (box && (e.key === 'Enter' || e.key === ' ')) {
        e.preventDefault();
        if (current === box) hide(); else { dismissed = null; show(box); }
      }
    });
  }

  return {FONTS, layoutGraph, layoutSequence, findOverlaps, draw, mount, popover};
})();
if (typeof module === 'object' && module.exports) module.exports = VisualKit;
