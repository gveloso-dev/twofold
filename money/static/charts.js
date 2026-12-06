'use strict';
/* Charts: plain SVG. 2px lines with round caps, no grid but a faint baseline, small gray labels, tap or hover for values. */
const cw = (inCard) => Math.min(innerWidth, 560) - 40 - (inCard ? 40 : 0);
const VAR = (n) => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
function chartBox(svg, label, onmove, rows) {
  const tip = el('div', { class: 'tip', hidden: true, role: 'status' });
  const box = el('div', { class: 'chart', role: 'img', 'aria-label': label }, svg, tip);
  const show = (e) => { const r = svg.getBoundingClientRect(), x = (e.touches ? e.touches[0].clientX : e.clientX) - r.left, out = onmove(x, r.width);
    if (!out) return (tip.hidden = true); tip.replaceChildren(...out.lines.map((l, i) => el('div', { class: i ? 'tip-r' : 'tip-t' }, l))); tip.hidden = false;
    tip.style.left = Math.max(0, Math.min(r.width - tip.offsetWidth, out.x - tip.offsetWidth / 2)) + 'px'; };
  if (onmove) { svg.addEventListener('pointermove', show); svg.addEventListener('pointerdown', show); svg.addEventListener('pointerleave', () => { tip.hidden = true; if (svg._hair) svg._hair.setAttribute('opacity', 0); if (svg._dot) svg._dot.setAttribute('opacity', 0); svg.classList.remove('hov'); }); }
  if (rows) box.append(tableView(rows));
  return box;
}
// Every value a chart shows is also readable as a table
function tableView(rows) {
  return el('details', { class: 'tview' }, el('summary', {}, 'Show as table'), el('table', {}, el('tbody', {}, ...rows.map((r, i) => el('tr', {}, ...r.map((c) => el(i ? 'td' : 'th', { text: c })))))));
}
// A soft vertical wash under a line: the series color fading to nothing (unique id per chart)
let GID = 0;
function washDef(svg, color, top) {
  const id = 'wash' + (++GID), g = svgEl('linearGradient', { id, x1: 0, y1: 0, x2: 0, y2: 1 }), d = svgEl('defs');
  g.append(svgEl('stop', { offset: 0, 'stop-color': color, 'stop-opacity': top }), svgEl('stop', { offset: 1, 'stop-color': color, 'stop-opacity': 0 }));
  d.append(g); svg.append(d); return `url(#${id})`;
}
function paceChart(D) {
  const P = D.pace, n = P.expected.length, W = cw(1), H = 72, max = Math.max(...P.expected, ...P.spent, 1) * 1.04;
  const x = (i) => 6 + (n > 1 ? i / (n - 1) : 0) * (W - 12), y = (v) => H - 4 - (v / max) * (H - 12);
  const pts = (a) => a.map((v, i) => `${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(' ');
  const svg = svgEl('svg', { viewBox: `0 0 ${W} ${H}`, width: W, height: H, class: 'pace' }), last = P.spent.length - 1;
  const fill = washDef(svg, '#FFFFFF', 0.22);
  svg.append(...[svgEl('line', { x1: 0, x2: W, y1: H - 4, y2: H - 4, class: 'base' }),
    svgEl('polyline', { points: pts(P.expected), class: 'expected' }),
    last > 0 ? svgEl('polygon', { points: `${x(0)},${H - 4} ${pts(P.spent)} ${x(last)},${H - 4}`, fill, class: 'wash' }) : null,
    svgEl('polyline', { points: pts(P.spent), class: 'spent draw', pathLength: 1 })].filter(Boolean));
  const hair = svgEl('line', { y1: 0, y2: H, class: 'hair', opacity: 0 }), cx = x(last), cy = y(P.spent[last] || 0);
  svg.append(hair, svgEl('circle', { cx, cy, r: 9, class: 'pulse' }), svgEl('circle', { cx, cy, r: 5, class: 'today' })); svg._hair = hair;
  const m = D.m;
  return chartBox(svg, `Spent ${fmt(P.spent[last] || 0)} so far; pace says ${fmt(P.expected[last] || 0)} by today.`, (px, w) => {
    const i = Math.max(0, Math.min(n - 1, Math.round(((px / w) * W - 6) / (W - 12) * (n - 1)))), d = m + '-' + String(i + 1).padStart(2, '0');
    hair.setAttribute('x1', x(i)); hair.setAttribute('x2', x(i)); hair.setAttribute('opacity', 1);
    return { x: (x(i) / W) * w, lines: [short(d), ...(i < P.spent.length ? [`Spent ${fmt(P.spent[i])}`] : []), `Pace ${fmt(P.expected[i])}`] };
  });
}
// Range chips above a chart: 3M · 6M · 1Y · All (months back from today; All = everything we have)
const RANGES = [['3M', 3], ['6M', 6], ['1Y', 12], ['All', 0]];
const rangeMonths = (k) => (RANGES.find((r) => r[0] === k) || [0, 12])[1];
const rangeChips = (cur, set) => el('div', { class: 'range', role: 'group', 'aria-label': 'Range' }, ...RANGES.map(([k]) => el('button', { type: 'button', 'aria-pressed': String(cur === k), onclick: () => set(k) }, k)));
const TONE_HEX = { need: '#0A84FF', want: '#FF9F0A', save: '#30D158' };
// One area chart: 2px line, a wash fading down from it, the end dot ringed, crosshair + tooltip. o: { tone, zero, peak, xl, tipT, label, rows }
function areaChart(points, o) {
  const W = cw(0), H = 168, B = H - 20, T = 22, n = points.length, vs = points.map((p) => p.v);
  let lo = o.zero ? 0 : Math.min(...vs), hi = Math.max(...vs, o.zero ? 1 : -Infinity); const pad = o.zero ? hi * 0.06 : (hi - lo) * 0.12 || 1; if (!o.zero) lo -= pad; hi += pad;
  const x = (i) => 6 + (n > 1 ? i / (n - 1) : 0.5) * (W - 12), y = (v) => B - ((v - lo) / (hi - lo || 1)) * (B - T);
  const pts = points.map((p, i) => `${x(i).toFixed(1)},${y(p.v).toFixed(1)}`).join(' ');
  const svg = svgEl('svg', { viewBox: `0 0 ${W} ${H}`, width: W, height: H, class: 'area-c t-' + o.tone, 'data-n': n }), fill = washDef(svg, TONE_HEX[o.tone], 0.26);
  const lab = (t, xx, yy, anchor, cls = 'axis') => { const e = svgEl('text', { x: xx, y: yy, 'text-anchor': anchor, class: cls }); e.textContent = t; return e; };
  svg.append(svgEl('line', { x1: 0, x2: W, y1: B, y2: B, class: 'base' }), svgEl('polygon', { points: `${x(0)},${B} ${pts} ${x(n - 1)},${B}`, fill, class: 'wash' }),
    svgEl('polyline', { points: pts, class: 'ln draw', pathLength: 1 }), svgEl('circle', { cx: x(n - 1), cy: y(vs[n - 1]), r: 4, class: 'end' }),
    lab(o.xl(points[0]), 0, H - 4, 'start'), lab(o.xl(points[n - 1]), W, H - 4, 'end'));
  if (o.peak) {  // label the end and the peak, never every point
    const pk = vs.indexOf(Math.max(...vs));
    svg.append(lab(fmtk(vs[n - 1]), W, y(vs[n - 1]) - 10, 'end', 'axis strong'));
    if (x(n - 1) - x(pk) > 64 && vs[pk] > 0 && Math.round(vs[pk]) !== Math.round(vs[n - 1])) svg.append(lab(fmtk(vs[pk]), Math.max(18, x(pk)), y(vs[pk]) - 10, 'middle', 'axis strong'));
  }
  const hair = svgEl('line', { y1: T - 8, y2: B, class: 'hair', opacity: 0 }), dot = svgEl('circle', { r: 4, class: 'end', opacity: 0 });
  svg.append(hair, dot); svg._hair = hair; svg._dot = dot;
  return chartBox(svg, o.label, (px, w) => {
    const i = Math.max(0, Math.min(n - 1, Math.round(((px / w) * W - 6) / (W - 12) * (n - 1))));
    hair.setAttribute('x1', x(i)); hair.setAttribute('x2', x(i)); hair.setAttribute('opacity', 1); dot.setAttribute('cx', x(i)); dot.setAttribute('cy', y(vs[i])); dot.setAttribute('opacity', 1);
    return { x: (x(i) / W) * w, lines: [o.tipT(points[i]), fmt(vs[i])] };
  }, o.rows);
}
function nwChart(line) {
  const k = UI.nwr || '1Y', mo = rangeMonths(k), t = day(S.today); t.setMonth(t.getMonth() - mo);
  const pts = line.filter((p) => !mo || p.date >= iso(t)).map((p) => ({ x: p.date, v: p.net }));
  return el('div', { class: 'chart-w' }, rangeChips(k, (v) => { UI.nwr = v; drawSheet(); }),
    pts.length > 1 ? areaChart(pts, { tone: 'need', xl: (p) => monthYear(p.x.slice(0, 7)), tipT: (p) => short(p.x), label: `Net worth from ${fmt(pts[0].v)} to ${fmt(pts[pts.length - 1].v)}.`,
      rows: [['Date', 'Net worth'], ...pts.filter((p, i) => i % Math.ceil(pts.length / 12) === 0 || i === pts.length - 1).map((p) => [short(p.x), fmt(p.v)])] }) : el('p', { class: 'muted', text: 'Not enough days in this range yet.' }));
}
function cashFlowChart(all) {
  const k = UI.cfr || '1Y', mo = rangeMonths(k), flow = mo ? all.slice(-mo) : all;
  const W = cw(1), PW = W - 34, slot = PW / flow.length, roomy = slot >= 34, H = 220, top = 10, base = H - (roomy ? 36 : 22), every = slot < 18 ? 3 : 1;
  const peak = Math.max(1, ...flow.map((f) => Math.max(f.income, f.spent))), step = niceStep(peak / 3), max = Math.ceil(peak / step) * step, bw = Math.max(3, Math.min(22, (slot - 8) / 2));
  const svg = svgEl('svg', { viewBox: `0 0 ${W} ${H}`, width: W, height: H, class: 'cf', 'data-n': flow.length });
  const h = (v) => (Math.max(0, v) / max) * (base - top);
  const col = (cx, v, cls) => { const hh = h(v), r = Math.min(4, hh, bw / 2); return svgEl('path', { class: cls, d: hh <= 0 ? '' : `M${cx},${base}v${-(hh - r)}a${r},${r} 0 0 1 ${r},${-r}h${bw - 2 * r}a${r},${r} 0 0 1 ${r},${r}v${hh - r}z` }); };
  const txt = (t, xx, yy, cls) => { const e = svgEl('text', { x: xx, y: yy, 'text-anchor': 'middle', class: 'axis ' + cls }); e.textContent = t; return e; };
  for (let v = 0; v <= max + 0.5; v += step) { const yy = base - h(v), t = svgEl('text', { x: W, y: yy + 4, 'text-anchor': 'end', class: 'axis' }); t.textContent = kNum(v); svg.append(svgEl('line', { x1: 0, x2: PW + 4, y1: yy, y2: yy, class: 'grid' }), t); }
  svg.append(svgEl('line', { x1: 0, x2: PW + 4, y1: base, y2: base, class: 'base' }));
  const gs = flow.map((f, i) => {
    const cx = i * slot + slot / 2, g = svgEl('g', { class: 'm' });
    g.append(svgEl('rect', { x: i * slot + 2, y: 0, width: slot - 4, height: base + 2, rx: 8, class: 'cf-hl' }), col(cx - bw - 1, f.income, 'b-in'), col(cx + 1, f.spent, 'b-out'));
    if ((flow.length - 1 - i) % every === 0) g.append(txt(monthShort(f.m).slice(0, slot < 30 ? 1 : 3), cx, base + 14, ''));
    if (roomy) g.append(txt((f.saved < 0 ? '−' : '') + kNum(Math.abs(f.saved)), cx, base + 29, f.saved >= 0 ? 'pos' : 'neg'));
    svg.append(g); return g;
  });
  return el('div', { class: 'chart-w' }, rangeChips(k, (v) => { UI.cfr = v; render(); }),
    el('p', { class: 'muted small cf-sub', text: roomy ? 'Under each month: what was left.' : 'Tap a month to see what was left.' }),
    el('div', { class: 'legend' }, el('span', {}, el('i', { class: 'sw b-in' }), 'Money in'), el('span', {}, el('i', { class: 'sw b-out' }), 'Spent')),
    chartBox(svg, 'Cash flow by month', (px, w) => { const i = Math.max(0, Math.min(flow.length - 1, Math.floor(((px / w) * W) / slot))), f = flow[i];
      svg.classList.add('hov'); gs.forEach((g, j) => g.classList.toggle('on', j === i));
      return { x: (((i + 0.5) * slot) / W) * w, lines: [monthYear(f.m), `In ${fmt(f.income)}`, `Spent ${fmt(f.spent)}`, `Left ${fmt(f.saved)}`] }; },
    [['Month', 'In', 'Spent', 'Left'], ...flow.map((f) => [monthYear(f.m), fmt(f.income), fmt(f.spent), fmt(f.saved)])]));
}
const niceStep = (v) => { const p = Math.pow(10, Math.floor(Math.log10(Math.max(1, v)))), f = v / p; return (f <= 1 ? 1 : f <= 2 ? 2 : f <= 2.5 ? 2.5 : f <= 5 ? 5 : 10) * p; };
const kNum = (v) => (v >= 1000 ? (v / 1000).toFixed(v >= 10000 ? 0 : 1).replace('.0', '') + 'k' : String(Math.round(v)));
function byLineChart(all, m) {
  const rows = all.filter((r) => r.spent > 0.5), none = all.length - rows.length;
  if (!rows.length) return el('p', { class: 'muted', text: 'No spending this month yet.' });
  const max = Math.max(...rows.map((r) => Math.max(r.spent, r.avg)), 1);
  return el('div', { class: 'hbars' }, ...rows.map((r) => el('button', { type: 'button', class: 'hb', onclick: () => lineYearSheet(r, m), 'aria-label': `${r.name}: ${fmt(r.spent)}, usual ${fmt(r.avg)}` },
    el('span', { class: 'hb-t' }, el('span', { class: 'name', text: r.name }), el('span', { class: 'money', text: fmt(r.spent) })),
    el('span', { class: 'hb-bar' }, el('i', { class: GROUPS[r.grp][1], style: { width: (r.spent / max) * 100 + '%' } }), r.avg ? el('b', { title: 'Usual ' + fmt(r.avg), style: { left: (r.avg / max) * 100 + '%' } }) : null))),
  none ? el('p', { class: 'muted small', text: `+${none} ${none === 1 ? 'line' : 'lines'} with no spending yet` }) : null,
  tableView([['Line', monthWord(m), 'Usual'], ...all.map((r) => [r.name, fmt(r.spent), fmt(r.avg)])]));
}
// Where it went: income -> Needs / Wants / Saved -> lines, as bands
function sankeyChart(data) {
  const groups = data.groups.concat(data.left > 0.5 ? [{ g: 'left', total: data.left, lines: [] }] : []);
  if (!groups.length) return el('p', { class: 'muted', text: 'Nothing spent yet this month.' });
  const W = cw(1), lines = groups.flatMap((g) => g.lines.map((l) => ({ ...l, g: g.g }))), total = Math.max(data.income, sum(groups, (g) => g.total), 1);
  const H = Math.max(240, lines.length * 30 + 20), gap = 6, k = (H - gap * (groups.length - 1)) / total;
  const x1 = Math.round(W * 0.28), x2 = Math.round(W * 0.56), nw = 8;
  const T = 34, root = svgEl('svg', { viewBox: `0 0 ${W} ${H + T}`, width: W, height: H + T, class: 'sankey' }), svg = svgEl('g', { transform: `translate(0,${T})` });
  root.append(svg);
  const tone = (g) => (g === 'left' ? 'gray' : GROUPS[g][1]);
  const band = (xa, ya, ha, xb, yb, hb, cls) => { const mx = (xa + xb) / 2;
    svg.append(svgEl('path', { class: 'link ' + cls, d: `M${xa},${ya}C${mx},${ya} ${mx},${yb} ${xb},${yb}L${xb},${yb + hb}C${mx},${yb + hb} ${mx},${ya + ha} ${xa},${ya + ha}Z` })); };
  const text = (t, xx, yy, cls = '', anchor = 'start') => { const e = svgEl('text', { x: xx, y: yy, class: 'slab ' + cls, 'text-anchor': anchor }); e.textContent = t; svg.append(e); };
  const inH = sum(groups, (g) => g.total) * k + gap * (groups.length - 1);
  svg.append(svgEl('rect', { x: 0, y: 0, width: nw, height: inH, rx: 2, class: 'node ink' }));
  let y = 0, yi = 0, gprev = -99; const labels = [];
  const lgap = lines.length ? Math.max(0, (H - sum(lines, (l) => l.v) * k) / Math.max(1, lines.length + groups.length)) : 0;
  let yl = 0;
  for (const g of groups) {
    const gh = g.total * k;
    band(nw, yi, gh, x1, y, gh, tone(g.g));
    svg.append(svgEl('rect', { x: x1, y, width: nw, height: Math.max(1, gh), rx: 2, class: 'node ' + tone(g.g) }));
    let yo = y;
    for (const l of g.lines) {
      const lh = l.v * k;
      band(x1 + nw, yo, lh, x2, yl, lh, tone(g.g));
      svg.append(svgEl('rect', { x: x2, y: yl, width: nw, height: Math.max(1, lh), rx: 2, class: 'node ' + tone(g.g) }));
      labels.push({ y: yl + lh / 2, t: l.name, v: l.v });
      yo += lh; yl += lh + lgap;
    }
    if (!g.lines.length) yl += lgap;
    const gy = Math.min(H - 18, Math.max(y + Math.min(gh / 2, 14) + 4, gprev + 30)); gprev = gy;
    text(g.g === 'left' ? 'Not spent' : GROUPS[g.g][0], x1 - 4, gy, 'strong halo', 'end');
    text(fmt(g.total), x1 - 4, gy + 13, 'halo', 'end');
    y += gh + gap; yi += gh + gap;
  }
  let prev = -99;
  labels.forEach((l) => { const yy = Math.min(H - 16, Math.max(l.y - 2, prev + 28)); prev = yy; text(l.t.length > 20 ? l.t.slice(0, 19) + '…' : l.t, x2 + nw + 6, yy); text(fmt(l.v), x2 + nw + 6, yy + 13, 'strong'); });
  const it = svgEl('text', { x: 0, y: 13, class: 'slab strong' }); it.textContent = 'Income ' + fmt(data.income); root.append(it);
  return el('div', {}, el('div', { class: 'legend' }, ...data.groups.map((g) => el('span', {}, el('i', { class: 'sw ' + tone(g.g) }), GROUPS[g.g][0]))),
    chartBox(root, `Income ${fmt(data.income)} went to ` + groups.map((g) => `${g.g === 'left' ? 'not spent' : GROUPS[g.g][0]} ${fmt(g.total)}`).join(', '), null,
      [['Where', 'Amount'], ['Income', fmt(data.income)], ...groups.flatMap((g) => [[g.g === 'left' ? 'Not spent' : GROUPS[g.g][0], fmt(g.total)], ...g.lines.map((l) => ['  ' + l.name, fmt(l.v)])])]));
}
