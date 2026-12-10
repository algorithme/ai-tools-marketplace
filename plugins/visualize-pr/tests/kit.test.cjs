'use strict';
// Layout invariants of the drawing kit, measured with a fixed width per character.
const { test } = require('node:test');
const assert = require('node:assert/strict');
const path = require('node:path');
const kit = require(path.join(__dirname, '..', 'skills', 'visualize-pr', 'assets', 'kit.js'));

const measure = (t, font) => String(t).length * Number(/(\d+)px/.exec(font)[1]) * 0.6;
const graph = (nodes, edges = [], zones) => kit.layoutGraph({ kind: 'graph', nodes, edges, zones }, measure);
const box = (id, r, c, extra = {}) => ({ id, at: [r, c], shape: 'box', label: id, ...extra });
const edge = (g, from, to) => g.edges.find(e => e.from === from && e.to === to);
const node = (g, id) => g.nodes.find(n => n.id === id);

// [left, top, right, bottom] of a drawn item; paths are covered by node boxes and edge points.
function extent({ tag, a }) {
  if (tag === 'rect') return [a.x, a.y, a.x + a.width, a.y + a.height];
  if (tag === 'circle') return [a.cx - a.r, a.cy - a.r, a.cx + a.r, a.cy + a.r];
  if (tag === 'ellipse') return [a.cx - a.rx, a.cy - a.ry, a.cx + a.rx, a.cy + a.ry];
  if (tag === 'text') return [a.x, a.y, a.x, a.y];
  return null;
}

// The detector finds nothing, and everything drawn lies on the canvas.
function assertClean(g) {
  assert.deepEqual(kit.findOverlaps(g), []);
  const items = g.nodes.flatMap(n => n.items).concat(g.zones.flatMap(z => z.items), g.edges.flatMap(e => e.labelItems));
  for (const item of items) {
    const box = extent(item);
    if (box) assert.ok(box[0] >= 0 && box[1] >= 0 && box[2] <= g.width && box[3] <= g.height, `${item.tag} off the canvas`);
  }
  for (const e of g.edges) for (const [x, y] of e.points) assert.ok(x >= 0 && y >= 0 && x <= g.width && y <= g.height);
}

const OVERVIEW = {
  zones: [{ id: 'agent', label: 'Agent', from: [1, 1], to: [2, 1] }, { id: 'client', label: 'LLM client', from: [1, 2], to: [2, 3] }],
  nodes: [
    { id: 'caps', at: [0, 2], shape: 'doc', label: 'capabilities.json', sub: 'model allowlist', change: 'new' },
    { id: 'caller', at: [1, 0], shape: 'actor', label: 'Caller', sub: 'basic_agent' },
    box('loop', 1, 1, { label: 'Agent loop', sub: ['rejects empty input', 'pushes the turn'] }),
    { id: 'gate', at: [1, 2], shape: 'decision', label: 'Capability\ngate', change: 'new' },
    box('encode', 1, 3, { label: 'Encode parts', change: 'changed' }),
    { id: 'api', at: [1, 4], shape: 'store', label: 'Provider API' },
    { id: 'history', at: [2, 1], shape: 'store', label: 'ConversationHistory' },
    box('rejected', 2, 2, { label: 'Rejected', sub: '0 HTTP requests', change: 'new' }),
  ],
  edges: [
    { from: 'caller', to: 'loop', label: 'UserContent', style: 'call' },
    { from: 'loop', to: 'gate', label: 'LLMRequest', style: 'call' },
    { from: 'gate', to: 'encode', label: 'ok', style: 'call', change: 'new' },
    { from: 'encode', to: 'api', label: 'POST', style: 'call' },
    { from: 'caps', to: 'gate', label: 'checked on every request', style: 'reads', change: 'new' },
    { from: 'loop', to: 'history', label: 'push', style: 'call' },
    { from: 'gate', to: 'rejected', style: 'error', change: 'new' },
    { from: 'rejected', to: 'history', label: 'pop()', style: 'error', change: 'new' },
  ],
};

const CLASSES = {
  nodes: [
    { id: 'request', at: [0, 0], shape: 'class', label: 'LLMRequest', stereotype: 'struct', file: 'conversation.rs', fields: ['messages: &[LLMMessage]'] },
    { id: 'message', at: [0, 1], shape: 'class', label: 'LLMMessage', stereotype: 'enum', change: 'changed',
      fields: ['User(UserContent) «changed»', 'Assistant(AssistantReplay)'] },
    { id: 'content', at: [0, 2], shape: 'class', label: 'UserContent', stereotype: 'struct', file: 'content.rs', change: 'new',
      fields: ['parts: Vec<ContentPart>'], methods: ['is_empty() -> bool', 'images() -> Iterator'] },
    { id: 'part', at: [0, 3], shape: 'class', label: 'ContentPart', stereotype: 'enum', change: 'new', fields: ['Text(String)', 'Image(ImageInput)'] },
    { id: 'error', at: [1, 0], shape: 'class', label: 'LLMError', stereotype: 'enum', change: 'changed',
      fields: ['UnsupportedImageInput «new»', 'InvalidPrompt'] },
    { id: 'history', at: [1, 1], shape: 'class', label: 'ConversationHistory', stereotype: 'type alias', fields: ['= Vec<LLMMessage>'] },
    { id: 'image', at: [1, 2], shape: 'class', label: 'ImageInput', stereotype: 'struct', file: 'image.rs', change: 'new',
      fields: ['data: Arc<[u8]>'], methods: ['from_bytes(Vec<u8>) -> Result'],
      lives: { disk: '', memory: 'conversation lifetime', wire: 'base64, every turn', logs: 'metadata only' } },
  ],
  edges: [
    { from: 'request', to: 'message', style: 'reads', ends: ['', '0..*'] },
    { from: 'history', to: 'message', style: 'owns', ends: ['', '0..*'] },
    { from: 'message', to: 'content', style: 'owns', ends: ['', '1'] },
    { from: 'content', to: 'part', style: 'owns', label: '{ordered}', ends: ['', '0..*'] },
    { from: 'part', to: 'image', style: 'owns', ends: ['', '1'] },
    { from: 'image', to: 'error', style: 'reads', label: 'from_bytes Err', via: [2, 1] },
  ],
};

const TABLES = {
  nodes: [
    { id: 'images', at: [0, 0], shape: 'table', label: 'images', fields: ['id uuid PK', 'status text «changed»'] },
    { id: 'ocr', at: [0, 1], shape: 'table', label: 'ocr_results', change: 'new', fields: ['image_id uuid PK, FK', 'text text'] },
    { id: 'users', at: [1, 0], shape: 'table', label: 'users', fields: ['id uuid PK'] },
  ],
  edges: [
    { from: 'images', to: 'ocr', style: 'owns', label: 'image_id', ends: ['1', '0..1'], change: 'new' },
    { from: 'users', to: 'images', style: 'owns', label: 'owner_id', ends: ['1', '0..*'] },
  ],
};

const STATES = {
  nodes: [
    { id: 'start', at: [0, 0], shape: 'start', label: '' },
    { id: 'pending', at: [0, 1], shape: 'state', label: 'pending' },
    { id: 'ready', at: [0, 2], shape: 'state', label: 'ready', change: 'new' },
    { id: 'failed', at: [1, 1], shape: 'state', label: 'failed' },
    { id: 'end', at: [1, 2], shape: 'end', label: '' },
    { id: 'user', at: [2, 0], shape: 'actor', label: 'Reviewer' },
    { id: 'retry', at: [2, 1], shape: 'usecase', label: 'Retry OCR', change: 'new' },
  ],
  edges: [
    { from: 'start', to: 'pending', style: 'call' },
    { from: 'pending', to: 'ready', label: 'OCR stored', style: 'call', change: 'new' },
    { from: 'pending', to: 'failed', label: 'error', style: 'error' },
    { from: 'failed', to: 'failed', label: 'retry', style: 'call' },
    { from: 'ready', to: 'end', style: 'call' },
    { from: 'user', to: 'retry', style: 'call' },
  ],
};

const lane = (id, name, sub) => ({ id, name, sub });
const SEQUENCE = {
  kind: 'sequence',
  lanes: [lane('caller', 'Caller', 'basic_agent --image'), lane('agent', 'ConfigurableAgent', 'invoke()'),
    lane('loop', 'AgentLoop', 'run()'), lane('history', 'ConversationHistory', 'Vec<LLMMessage>'),
    lane('client', 'LLM client', 'OpenAI · Anthropic'), lane('gate', 'Capability gate', 'require_model_support'),
    lane('api', 'Provider API', 'HTTPS')],
  steps: [
    { type: 'call', from: 'caller', to: 'agent', label: 'invoke(UserContent)' },
    { type: 'call', from: 'agent', to: 'loop', label: 'run(ctx, input.into())' },
    { type: 'self', from: 'loop', label: 'reject if empty' },
    { type: 'call', from: 'loop', to: 'history', label: 'push(User(content))', change: 'changed' },
    { type: 'call', from: 'loop', to: 'client', label: 'complete(LLMRequest)' },
    { type: 'call', from: 'client', to: 'gate', label: 'require_model_support', change: 'new' },
    { type: 'alt', label: 'gate rejects the history' },
    { type: 'return', from: 'gate', to: 'client', label: 'Err(…)', error: true },
    { type: 'return', from: 'client', to: 'loop', label: 'Err, 0 HTTP requests', error: true },
    { type: 'opt', label: 'image error on turn 1' },
    { type: 'call', from: 'loop', to: 'history', label: 'pop()', change: 'new' },
    { type: 'end' },
    { type: 'return', from: 'loop', to: 'caller', label: 'Err(AgentError::Provider)', error: true },
    { type: 'else', label: 'the model takes every modality in the history' },
    { type: 'self', from: 'client', label: 'user_content(parts)', change: 'new' },
    { type: 'note', from: 'client', to: 'gate', label: 'Anthropic only:\nImageTooLarge if base64 > 10 MB' },
    { type: 'call', from: 'client', to: 'api', label: 'POST, images as base64' },
    { type: 'return', from: 'api', to: 'client', label: 'response' },
    { type: 'return', from: 'client', to: 'loop', label: 'LLMResponse' },
    { type: 'end' },
    { type: 'return', from: 'loop', to: 'caller', label: 'AgentOutcome' },
  ],
};

test('fixture graphs have no overlaps and stay on the canvas', () => {
  for (const [name, spec] of Object.entries({ OVERVIEW, CLASSES, TABLES, STATES })) {
    const g = kit.layoutGraph({ kind: 'graph', ...spec }, measure);
    assert.ok(g.width > 0 && g.height > 0, name);
    assertClean(g);
  }
});

test('boxes in one row or column get a straight edge, diagonal boxes one bend', () => {
  const g = graph([box('a', 0, 1), box('b', 0, 2), box('c', 1, 0), box('d', 1, 1)],
    [{ from: 'a', to: 'b', style: 'call' }, { from: 'a', to: 'c', style: 'call' }, { from: 'a', to: 'd', style: 'call' }]);
  const ab = edge(g, 'a', 'b').points, ad = edge(g, 'a', 'd').points, ac = edge(g, 'a', 'c').points;
  assert.equal(ab.length, 2);
  assert.equal(ab[0][1], ab[1][1]);
  assert.equal(ad.length, 2);
  assert.equal(ad[0][0], ad[1][0]);
  assert.equal(ac.length, 3, 'one bend');
  assertClean(g);
});

test('a bend turns where no box is in the way', () => {
  // Turning at (0, 1) would cross b, so the edge leaves a downwards and turns at (1, 0).
  const g = graph([box('a', 0, 0), box('b', 0, 1), box('c', 1, 1)], [{ from: 'a', to: 'c', style: 'call' }]);
  const [first, corner] = edge(g, 'a', 'c').points, a = node(g, 'a').box;
  assert.deepEqual(first, [a.x + a.w / 2, a.y + a.h]);
  assert.equal(corner[0], first[0]);
  assertClean(g);
});

test('exit, enter and via are respected', () => {
  const nodes = [box('a', 0, 0), box('x', 0, 1), box('b', 0, 2)];
  const blocked = graph(nodes, [{ from: 'a', to: 'b', style: 'call' }]);
  assert.ok(kit.findOverlaps(blocked).includes('edge a→b crosses x'));
  // a wrong hint that sends the route back through its own boxes is reported too
  const backwards = graph([box('b', 0, 0), box('a', 0, 1)], [{ from: 'a', to: 'b', style: 'call', exit: 'right', enter: 'left' }]);
  assert.deepEqual(kit.findOverlaps(backwards).filter(p => p.includes('crosses')).sort(), ['edge a→b crosses a', 'edge a→b crosses b']);

  const around = graph(nodes, [{ from: 'a', to: 'b', style: 'call', exit: 'bottom', enter: 'bottom' }]);
  const pts = edge(around, 'a', 'b').points, a = node(around, 'a').box, b = node(around, 'b').box;
  assert.deepEqual(pts[0], [a.x + a.w / 2, a.y + a.h]);
  assert.deepEqual(pts[pts.length - 1], [b.x + b.w / 2, b.y + b.h]);
  assertClean(around);

  const via = graph(nodes, [{ from: 'a', to: 'b', style: 'call', via: [1, 1] }]);
  // The route runs under x, through the centre of the empty cell (1, 1).
  const x = node(via, 'x').box, cx = x.x + x.w / 2, viaPts = edge(via, 'a', 'b').points;
  assert.ok(viaPts.slice(1).some(([px, py], i) => {
    const [qx, qy] = viaPts[i];
    return py === qy && py > x.y + x.h && Math.min(px, qx) < cx && cx < Math.max(px, qx);
  }), 'passes through the via cell');
  assertClean(via);
});

test('parallel edges are offset', () => {
  const g = graph([box('a', 0, 0), box('b', 0, 1)],
    [{ from: 'a', to: 'b', style: 'call', label: 'ask' }, { from: 'b', to: 'a', style: 'reads', label: 'answer' }]);
  const there = edge(g, 'a', 'b').points, back = edge(g, 'b', 'a').points;
  assert.equal(there.length, 2);
  assert.equal(back.length, 2);
  assert.notEqual(there[0][1], back[0][1]);
  assertClean(g);
});

test('the detector reports crossings, stacked edges, stacked labels and drawing off the canvas', () => {
  const lbl = (text, x, y) => ({ text, x, y, w: 40, h: 16 });
  const found = kit.findOverlaps({
    width: 300, height: 200,
    nodes: [{ id: 'n', box: { x: 100, y: 50, w: 60, h: 40 } }],
    zones: [],
    edges: [
      { from: 'a', to: 'b', points: [[10, 70], [290, 70]], labels: [lbl('one', 20, 150), lbl('two', 30, 155)] },
      { from: 'c', to: 'd', points: [[10, 120], [200, 120]], labels: [lbl('far', 280, 10)] },
      { from: 'e', to: 'f', points: [[150, 120], [250, 120]], labels: [] },
    ],
  });
  assert.deepEqual(found.sort(), [
    'edge a→b crosses n',
    'edges c→d and e→f lie on each other',
    'label "far" is outside the drawing',
    'labels "one" and "two" overlap',
  ]);
});

test('a sequence spaces its lanes for every label and stays clean', () => {
  const g = kit.layoutSequence(SEQUENCE, measure);
  assertClean(g);
  const heads = SEQUENCE.lanes.map(l => node(g, l.id).box);
  for (let i = 1; i < heads.length; i++) assert.ok(heads[i].x >= heads[i - 1].x + heads[i - 1].w, 'lane heads do not touch');
  const err = g.edges.find(e => e.spec.label === 'Err(…)');
  assert.match(err.items[0].a.class, /k-edge-err/);
  assert.match(err.items[0].a.class, /k-dash/);
  const plain = g.edges.find(e => e.spec.label === 'complete(LLMRequest)');
  assert.match(plain.items[0].a.class, /k-edge-ink/);
  assert.match(g.edges.find(e => e.spec.label === 'pop()').items[0].a.class, /k-edge-new/);
});

test('alt, else and end frames nest and enclose their steps', () => {
  const g = kit.layoutSequence(SEQUENCE, measure);
  const alt = g.zones.find(z => z.id.startsWith('alt')).rect, opt = g.zones.find(z => z.id.startsWith('opt')).rect;
  const inside = (inner, outer) => inner.x > outer.x && inner.y > outer.y &&
    inner.x + inner.w < outer.x + outer.w && inner.y + inner.h < outer.y + outer.h;
  assert.ok(inside(opt, alt), 'opt sits inside alt');
  const at = text => g.edges.find(e => e.spec.label === text).points;
  const encloses = (rect, pts) => pts.every(([x, y]) => x > rect.x && x < rect.x + rect.w && y > rect.y && y < rect.y + rect.h);
  for (const t of ['Err(…)', 'Err(AgentError::Provider)', 'user_content(parts)', 'LLMResponse']) assert.ok(encloses(alt, at(t)), t);
  assert.ok(encloses(opt, at('pop()')));
  assert.ok(!encloses(opt, at('Err(AgentError::Provider)')));
  assert.ok(at('AgentOutcome')[0][1] > alt.y + alt.h, 'steps after end fall below the frame');
  assert.throws(() => kit.layoutSequence({ ...SEQUENCE, steps: SEQUENCE.steps.slice(0, -2) }, measure), /no `end`/);
});

test('edges into one side of a small shape spread along its outline', () => {
  const end = { id: 'end', at: [1, 1], shape: 'end' };
  assertClean(graph([box('a', 0, 0), box('b', 0, 2), end], [{ from: 'a', to: 'end', style: 'call' }, { from: 'b', to: 'end', style: 'call' }]));
  assertClean(graph([box('a', 0, 0), { id: 'd', at: [0, 1], shape: 'decision', label: 'ok?' }],
    [{ from: 'a', to: 'd', style: 'call', label: 'ask' }, { from: 'd', to: 'a', style: 'reads', label: 'answer' }]));
  const usecase = (id, r) => ({ id, at: [r, 1], shape: 'usecase', label: id });
  assertClean(graph([{ id: 'who', at: [1, 0], shape: 'actor', label: 'Reviewer' }, usecase('approve', 2), usecase('comment', 3)],
    [{ from: 'who', to: 'approve', style: 'call' }, { from: 'who', to: 'comment', style: 'call' }]));
});

test('a straight edge into a busy side stays straight, unless that would start it off a small shape', () => {
  const big = { id: 'c', at: [1, 1], shape: 'class', label: 'Big', fields: ['a', 'b', 'c', 'd', 'e', 'f'] };
  const busy = from => graph([from, box('x', 0, 0), box('y', 0, 2), big],
    [{ from: 's', to: 'c', style: 'call' }, { from: 'x', to: 'c', style: 'call', enter: 'left' },
      { from: 'y', to: 'c', style: 'call', enter: 'left' }]);
  assert.equal(edge(busy(box('s', 1, 0)), 's', 'c').points.length, 2, 'a box lines up with its offset port');
  const g = busy({ id: 's', at: [1, 0], shape: 'start' });
  const { x, y, w, h } = node(g, 's').box, [px, py] = edge(g, 's', 'c').points[0];
  assert.ok(Math.hypot(px - (x + w / 2), py - (y + h / 2)) <= 10 + 1e-9, `starts at ${px},${py}, off the dot`);
});

test('a loop and its label get room beside the box, on either side', () => {
  const state = (id, c) => ({ id, at: [0, c], shape: 'state', label: id });
  for (const exit of ['right', 'left']) {
    assertClean(graph([state('queued', 0), state('pending', 1), state('failed', 2)],
      [{ from: 'pending', to: 'pending', style: 'call', label: 'retry', exit }]));
  }
});

test('content pushed past the margin moves inside, and the canvas grows to fit', () => {
  // The U round the left of column 0 and its label push everything right; the loop on the last
  // column must still fit the canvas once shifted.
  const g = graph([box('a', 0, 0), box('b', 1, 0), box('c', 0, 1)],
    [{ from: 'a', to: 'b', style: 'call', label: 'hand over', exit: 'left', enter: 'left' }, { from: 'c', to: 'c', style: 'call' }]);
  assert.ok(node(g, 'a').box.x > 60, 'shifted');
  assertClean(g);
});

// A minimal DOM, enough for draw() and the pop-over: it records what they set.
class El {
  constructor(doc, tag) {
    Object.assign(this, { ownerDocument: doc, tagName: tag, attrs: {}, children: [], parent: null, style: {},
      hidden: false, textContent: '', className: '', offsetWidth: 200, offsetHeight: 100 });
  }
  setAttribute(k, v) { this.attrs[k] = String(v); }
  getAttribute(k) { return k in this.attrs ? this.attrs[k] : null; }
  removeAttribute(k) { delete this.attrs[k]; }
  get dataset() {
    return Object.fromEntries(Object.entries(this.attrs).filter(([k]) => k.startsWith('data-'))
      .map(([k, v]) => [k.slice(5).replace(/-(\w)/g, (_, c) => c.toUpperCase()), v]));
  }
  append(...children) { for (const c of children) { c.parent = this; this.children.push(c); } }
  replaceChildren(...children) { this.children = []; this.append(...children); }
  closest(selector) {
    const attr = selector.slice(1, -1);
    for (let n = this; n; n = n.parent) if (attr in n.attrs) return n;
    return null;
  }
  contains(other) { for (let n = other; n; n = n.parent) if (n === this) return true; return false; }
  getBoundingClientRect() { return { left: 10, top: 10, right: 110, bottom: 60 }; }
}
function fakeDocument() {
  const handlers = {}, timers = [];
  const doc = {
    timers, activeElement: null,
    createElementNS: (ns, tag) => new El(doc, tag),
    createElement: tag => new El(doc, tag),
    addEventListener: (type, fn) => (handlers[type] = handlers[type] || []).push(fn),
    defaultView: { innerWidth: 1280, innerHeight: 800, scrollX: 0, scrollY: 0, setTimeout: fn => timers.push(fn), clearTimeout() {} },
    fire: (type, event) => (handlers[type] || []).forEach(fn => fn({ preventDefault() {}, ...event })),
  };
  doc.pop = new El(doc, 'div');
  doc.getElementById = id => (id === 'kit-pop' ? doc.pop : null);
  return doc;
}
const walk = el => [el, ...el.children.flatMap(walk)];
const ATTACK = '<img src=x onerror="alert(1)">';
const LIVES = { id: 'order', at: [0, 0], shape: 'class', label: 'Order', fields: ['id «new»'], lives: { disk: 'orders table' } };

test('draw builds the SVG from text, and makes data boxes keyboard buttons', () => {
  const doc = fakeDocument(), svg = doc.createElementNS('', 'svg');
  kit.draw(svg, graph([{ ...LIVES, label: ATTACK }, box('y', 0, 1)], [{ from: 'order', to: 'y', style: 'call', label: ATTACK }]), 'k0', 'Types');
  const all = walk(svg);
  const shapes = new Set(['svg', 'defs', 'marker', 'path', 'rect', 'circle', 'ellipse', 'text', 'g']);
  assert.ok(all.every(el => shapes.has(el.tagName)), 'no element but SVG shapes and text');
  assert.equal(all.filter(el => el.tagName === 'text' && el.textContent === ATTACK).length, 2, 'markup stays text');
  assert.deepEqual([svg.attrs.role, svg.attrs['aria-label']], ['group', 'Types']);
  const b = all.find(el => 'data-lives' in el.attrs);
  assert.deepEqual([b.attrs.tabindex, b.attrs.role, b.attrs['aria-expanded'], b.attrs['aria-controls']], ['0', 'button', 'false', 'kit-pop']);
  assert.deepEqual(JSON.parse(b.attrs['data-lives']), { name: ATTACK, disk: 'orders table' });
  const plain = doc.createElementNS('', 'svg');
  kit.draw(plain, graph([box('a', 0, 0)]), 'k1', 'Plain');
  assert.equal(plain.attrs.role, 'img');
});

test('the pop-over opens on focus, hover and tap, and closes on Esc, blur, leaving and a tap elsewhere', () => {
  const doc = fakeDocument(), svg = doc.createElementNS('', 'svg');
  kit.draw(svg, graph([LIVES]), 'k0', 'Types');
  kit.popover(doc);
  const b = walk(svg).find(el => 'data-lives' in el.attrs), [part, part2] = b.children, pop = doc.pop;
  const open = () => b.attrs['aria-expanded'] === 'true' && !pop.hidden;
  const mouse = (type, target, relatedTarget = null) => doc.fire(type, { pointerType: 'mouse', target, relatedTarget });
  const tap = target => { doc.fire('pointerdown', { pointerType: 'touch', target }); doc.fire('click', { target }); };

  doc.fire('focusin', { target: b });
  assert.ok(open());
  assert.deepEqual(walk(pop).filter(el => el.tagName === 'dd').map(el => el.textContent),
    ['orders table', 'not stored', 'not stored', 'not stored']);
  doc.fire('keydown', { key: 'Escape', target: b });
  assert.ok(!open());
  doc.fire('focusin', { target: b });
  doc.fire('focusout', { target: b });
  assert.ok(!open(), 'blur closes it');

  mouse('pointerover', part);
  assert.ok(open(), 'hover opens it');
  mouse('pointerout', part, pop);
  mouse('pointerover', pop);
  mouse('pointerout', pop, part);
  mouse('pointerover', part);
  assert.ok(open(), 'the pointer may move onto the pop-over and back');
  doc.fire('keydown', { key: 'Escape', target: svg });
  mouse('pointerout', part, part2);
  mouse('pointerover', part2);
  assert.ok(!open(), 'after Esc, moving within the box keeps it closed');
  mouse('pointerout', part2);
  mouse('pointerover', part);
  assert.ok(open(), 'it opens again once the pointer has left');
  mouse('pointerout', part);
  doc.timers[doc.timers.length - 1]();
  assert.ok(!open(), 'leaving box and pop-over closes it');

  tap(part);
  assert.ok(open(), 'a tap opens it');
  tap(part);
  assert.ok(!open(), 'a second tap closes it');
  tap(part);
  doc.fire('pointerdown', { pointerType: 'touch', target: svg });
  assert.ok(!open(), 'a tap elsewhere closes it');
});

test('only a changed member row is tinted, and the mark is not printed', () => {
  const g = graph([{ id: 'c', at: [0, 0], shape: 'class', label: 'Image', change: 'changed',
    fields: ['id: Uuid', 'status: Status «new»', 'name: String'] }]);
  const items = node(g, 'c').items;
  const rows = items.filter(i => /\bk-row\b/.test(i.a.class || ''));
  assert.equal(rows.length, 1);
  assert.match(rows[0].a.class, /k-row-new/);
  const texts = items.filter(i => i.tag === 'text').map(i => i.text);
  assert.ok(texts.includes('status: Status'));
  assert.ok(!texts.some(t => t.includes('«')));
  const memberY = t => items.find(i => i.text === t).a.y;
  assert.ok(rows[0].a.y < memberY('status: Status') && memberY('status: Status') < rows[0].a.y + rows[0].a.height);
});

test('a long class name and its change tag share the header without touching', () => {
  const g = graph([{ id: 'c', at: [0, 0], shape: 'class', label: 'ConversationHistory', change: 'changed', fields: ['id: Uuid'] }]);
  const items = node(g, 'c').items, at = t => items.find(i => i.tag === 'text' && i.text === t);
  const name = at('ConversationHistory'), tag = at('changed');
  assert.ok(name.a.x + measure(name.text, name.font) + 8 <= tag.a.x - measure(tag.text, tag.font));
});
