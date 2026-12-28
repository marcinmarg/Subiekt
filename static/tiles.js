// Mój pulpit: własne kafelki. Wspólne pomocnicze funkcje ($, el, fmt, api, tableOf) używa też app.js.
const $ = s => document.querySelector(s);
const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
const WEEK = ['poniedziałek','wtorek','środa','czwartek','piątek','sobota','niedziela'];
const DEFAULT = [
  {title:'Sprzedaż',measure:'netto',dimension:'brak',view:'liczba',w:3,h:2},
  {title:'Zysk',measure:'zysk',dimension:'brak',view:'liczba',w:3,h:2},
  {title:'Marża',measure:'marza',dimension:'brak',view:'liczba',w:3,h:2},
  {title:'Zakupy',measure:'zakupy',dimension:'brak',view:'liczba',w:3,h:2},
  {title:'Sprzedaż dzień po dniu',measure:'netto',dimension:'dzien',view:'slupki',w:8,h:4},
  {title:'Średni koszyk',measure:'srednia',dimension:'brak',view:'liczba',w:4,h:2},
  {title:'W towarze',measure:'zapas',view:'liczba',w:4,h:2},
  {title:'Najlepiej sprzedające się towary',measure:'netto',dimension:'towar',view:'tabela',limit:20,w:6,h:6},
  {title:'Grupy, na których zarabiamy',measure:'zysk',dimension:'grupa',view:'tabela',w:6,h:6},
  {title:'Sprzedane poniżej kosztu',measure:'zysk',dimension:'towar',view:'tabela',below_cost:true,ascending:true,limit:50,w:12,h:5},
  {title:'Co zamówić',measure:'zamowienia',view:'tabela',days:90,cover:30,limit:200,w:12,h:6},
];
let tiles = [];
// zdanie pod liczbą: co ona znaczy (szczegóły liczenia są w dymku)
const HINTS = {
  naleznosci: 'Nieopłacone faktury sprzedaży', przeterminowane: 'Termin płatności już minął', zobowiazania: 'Nieopłacone faktury zakupu',
  zapas: 'Wartość towaru na stanie, wg cen zakupu', zalegajace: 'Ten towar się nie sprzedaje', zamowienia: 'Koszt uzupełnienia braków',
  zakupy: 'Tyle kupiliśmy od dostawców, bez VAT', netto: 'Sprzedaż bez VAT', zysk: 'Sprzedaż minus koszt zakupu',
  marza: 'Tyle zysku z każdych 100 zł sprzedaży', srednia: 'Przeciętna wartość transakcji',
};
// każdy kafelek mówi, z jakiego czasu są liczby
const day = iso => iso.split('-').reverse().join('.');
const whenOf = spec => META.measures[spec.measure].report ? 'Stan na dziś' : `${day($('#from').value).slice(0, 5)} – ${day($('#to').value)}`;
function bigNumber(t, value, unit, fallback, detail) {
  const hint = el('div', 'muted', HINTS[t.spec.measure] ?? fallback);
  hint.title = detail ?? '';
  t.body.append(el('div', 'big', fmt(value, unit)), hint);
}

function fmt(v, unit) {
  const digits = unit === 'zł' ? 2 : unit === '%' ? 1 : 0;
  const n = Number(v).toLocaleString('pl-PL', {useGrouping: 'always', minimumFractionDigits: digits, maximumFractionDigits: unit === 'szt.' ? 2 : digits});
  return unit ? n + ' ' + unit : n;
}
const titleOf = t => t.title || META.measures[t.measure].label + (META.measures[t.measure].report || t.dimension === 'brak' ? '' : ' · ' + META.dimensions[t.dimension].label.toLowerCase());
const nameOf = (t, v) => t.dimension === 'dzien_tyg' ? WEEK[v] : String(v ?? '—');

async function api(url, options) {
  const r = await fetch(url, options);
  if (r.status === 401) location.href = '/login';
  const data = await r.json().catch(() => null);
  if (!r.ok) throw new Error(data?.error || 'Błąd ' + r.status);
  return data;
}
const send = (url, method, body) => api(url, {method, headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)});
const save = () => send('/api/layout', 'PUT', tiles.map(t => t.spec)).catch(e => alert('Nie zapisano pulpitu: ' + e.message));

function place(t) {
  t.node.style.gridColumn = 'span ' + t.spec.w;
  t.node.style.gridRow = 'span ' + t.spec.h;
}

function makeTile(spec) {
  const t = {spec: {w: 4, h: 4, limit: 20, dimension: 'brak', ...spec}};
  t.node = el('section', 'tile');
  const head = el('div', 'head');
  t.title = el('b');
  head.append(t.title);
  for (const [label, hint, fn] of [['save', 'Pobierz do Excela (CSV)', () => csv(t)], ['edit', 'Edytuj', () => edit(t)], ['close', 'Usuń', () => remove(t)]]) {
    const b = el('button');
    b.append(icon(label));
    b.title = hint; b.setAttribute('aria-label', hint); b.onclick = fn;
    head.append(b);
  }
  t.body = el('div', 'body');
  t.when = el('div', 'when');
  const grip = el('div', 'grip');
  t.node.append(head, t.when, t.body, grip);
  head.addEventListener('pointerdown', e => { if (!e.target.closest('button')) move(t, e); });
  grip.addEventListener('pointerdown', e => resize(t, e));
  place(t);
  return t;
}

function track(e, onMove, onEnd) {
  e.preventDefault();
  const up = () => { removeEventListener('pointermove', onMove); removeEventListener('pointerup', up); removeEventListener('pointercancel', up); onEnd(); };
  addEventListener('pointermove', onMove); addEventListener('pointerup', up); addEventListener('pointercancel', up);
}

function move(t, e) {
  t.node.classList.add('drag');
  let last = null;
  track(e, ev => {
    const over = document.elementFromPoint(ev.clientX, ev.clientY)?.closest('.tile');
    if (!over || over === t.node) { last = null; return; }
    if (over === last) return;  // bez migotania: jedna zamiana na wejście w kafelek
    last = over;
    const before = t.node.compareDocumentPosition(over) & Node.DOCUMENT_POSITION_PRECEDING;
    over[before ? 'before' : 'after'](t.node);
  }, () => {
    t.node.classList.remove('drag');
    const order = [...$('#grid').children];
    tiles.sort((a, b) => order.indexOf(a.node) - order.indexOf(b.node));
    save();
  });
}

function resize(t, e) {
  const grid = $('#grid'), gap = 12;
  const col = (grid.clientWidth - 64 - 11 * gap) / 12 + gap, row = 70 + gap;
  const box = t.node.getBoundingClientRect();
  track(e, ev => {
    t.spec.w = Math.max(2, Math.min(12, Math.round((ev.clientX - box.left) / col)));
    t.spec.h = Math.max(2, Math.min(12, Math.round((ev.clientY - box.top) / row)));
    place(t);
  }, save);
}

async function load(t) {
  const {spec} = t, seq = t.seq = (t.seq || 0) + 1;
  t.title.textContent = t.title.title = titleOf(spec);
  t.when.textContent = whenOf(spec);
  t.node.dataset.kind = spec.measure;
  t.node.classList.toggle('number', spec.view === 'liczba' || (spec.dimension === 'brak' && !META.measures[spec.measure].report));
  t.body.replaceChildren(el('span', 'muted', 'Liczę…'));
  try {
    const data = await send('/api/tile', 'POST', {...spec, from: $('#from').value, to: $('#to').value});
    if (seq !== t.seq) return;  // w międzyczasie zmieniono okres
    t.data = data;
    t.rows = data.rows;
    draw(t);
  } catch (e) {
    if (seq !== t.seq) return;
    t.rows = null;
    t.body.replaceChildren(el('span', 'error', e.message));
  }
}

// słowa-oceny w tabelach dostają kolor
const BADGES = {
  good: ['Inwestuj', 'Dobra cena, dobry ruch', 'Przyjął się', 'Wystarczy', 'Pewne', 'Stali', 'Aktywni'],
  info: ['Ma potencjał', 'Trzymaj', 'Prawdopodobne', 'Warto pokazać', 'Za wcześnie', 'Jednorazowi'],
  warn: ['Spada', 'Za tania', 'Idzie powoli', 'Niepewne', 'Stygnący'],
  bad: ['Wycofaj', 'Słaby towar', 'Stoi', 'Poniżej minimum', 'Utraceni'],
};
const badgeOf = Object.fromEntries(Object.entries(BADGES).flatMap(([k, list]) => list.map(v => [v, k])));

function tableOf(labels, rows, formats, numeric) {
  const table = el('table'), head = table.createTHead().insertRow(), tbody = table.createTBody();
  const fill = list => tbody.replaceChildren(...list.map(row => {
    const tr = el('tr'); tr.append(...row.map((v, i) => {
      const td = el('td', numeric[i] ? 'num' : ''), kind = badgeOf[v];
      td.append(kind ? el('span', 'badge ' + kind, v) : formats[i](v)); return td;
    })); return tr;
  }));
  let col = -1, dir = 1;
  labels.forEach((text, i) => {
    const th = el('th', numeric[i] ? 'num' : ''), box = el('div', 'th', text);  // div daje zmianę szerokości kolumny
    th.append(box);
    th.tabIndex = 0;
    th.onkeydown = e => { if (e.key === 'Enter') th.onclick(e); };
    th.onclick = e => {
      if (e.clientX > box.getBoundingClientRect().right - 16) return;  // uchwyt szerokości, nie sortuj
      dir = col === i ? -dir : numeric[i] ? -1 : 1; col = i;
      head.querySelectorAll('th').forEach(x => x.removeAttribute('aria-sort'));
      th.setAttribute('aria-sort', dir > 0 ? 'ascending' : 'descending');
      fill([...rows].sort((a, b) => dir * (numeric[i] ? (a[i] ?? 0) - (b[i] ?? 0) : String(a[i] ?? '').localeCompare(String(b[i] ?? ''), 'pl'))));
    };
    head.append(th);
  });
  fill(rows);
  return table;
}

function drawReport(t) {
  const {spec, data} = t, {unit} = META.measures[spec.measure];
  if (spec.view === 'liczba')
    return bigNumber(t, data.total, unit, '', `${data.note} · pozycji: ${data.count}`);
  if (!data.rows.length) return t.body.append(el('span', 'muted', 'Nic do pokazania.'));
  t.body.append(el('div', 'muted', `Pokazano ${data.rows.length} z ${data.count} · razem ${fmt(data.total, unit)} · ${data.note}`),
    tableOf(data.columns.map(c => c.label), data.rows,
      data.columns.map(c => v => v == null ? '—' : c.unit == null ? String(v) : fmt(v, c.unit)),
      data.columns.map(c => c.unit != null)));
}

function draw(t) {
  const {spec, rows} = t, {label, unit} = META.measures[spec.measure];
  t.chart?.destroy(); t.chart = null;
  t.body.replaceChildren();
  if (META.measures[spec.measure].report) return drawReport(t);
  if (!rows.length) return t.body.append(el('span', 'muted', 'Brak danych w tym okresie.'));
  if (spec.dimension === 'brak') return bigNumber(t, rows[0][1], unit, label);
  if (spec.view === 'liczba') return t.body.append(el('div', 'big', fmt(rows[0][1] ?? 0, unit)), el('div', 'muted', nameOf(spec, rows[0][0])));
  if (spec.view === 'tabela') return t.body.append(tableOf(
    [META.dimensions[spec.dimension].label, label], rows,
    [n => nameOf(spec, n), v => v == null ? '—' : fmt(v, unit)], [false, true]));
  const canvas = el('canvas');
  canvas.setAttribute('role', 'img'); canvas.setAttribute('aria-label', titleOf(spec));
  t.body.append(canvas);
  t.chart = new Chart(canvas, {
    type: spec.view === 'linia' ? 'line' : 'bar',
    data: {labels: rows.map(r => nameOf(spec, r[0])), datasets: [{label, data: rows.map(r => r[1]),
      backgroundColor: css('--c1'), borderColor: css('--c1'), borderWidth: spec.view === 'linia' ? 3 : 0, borderRadius: 7, maxBarThickness: 40, tension: .35, pointRadius: 0, pointHoverRadius: 6}]},
    options: {maintainAspectRatio: false, animation: false, interaction: {mode: 'index', intersect: false},
      plugins: {legend: {display: false}, tooltip: {callbacks: {label: c => fmt(c.parsed.y, unit)}}},
      scales: {x: {border: {display: false}, grid: {display: false}, ticks: {callback(v) { const s = this.getLabelForValue(v); if (/^\d{4}-\d\d-\d\d$/.test(s)) return day(s).slice(0, 5); return s.length > 18 ? s.slice(0, 17) + '…' : s; }}},
               y: {beginAtZero: true, border: {display: false}, grid: {color: css('--grid')}}}},
  });
}

function csv(t) {
  if (!t.rows) return;
  // apostrof blokuje formuły w Excelu, gdy nazwa towaru zaczyna się od = + - @
  const cell = v => { let s = typeof v === 'number' ? String(v).replace('.', ',') : String(v ?? '').replace(/^([=+\-@\t\r])/, "'$1"); return '"' + s.replace(/"/g, '""') + '"'; };
  const report = META.measures[t.spec.measure].report;
  const head = report ? t.data.columns.map(c => c.label) : [META.dimensions[t.spec.dimension].label, META.measures[t.spec.measure].label];
  const lines = [head, ...(report ? t.rows : t.rows.map(([n, v]) => [nameOf(t.spec, n), v]))].map(r => r.map(cell).join(';'));
  const a = el('a');
  a.href = URL.createObjectURL(new Blob(['\ufeff' + lines.join('\r\n')], {type: 'text/csv'}));
  a.download = titleOf(t.spec).replace(/[^\p{L}\p{N} _-]+/gu, '') + '.csv';
  a.click();
  URL.revokeObjectURL(a.href);
}

function remove(t) {
  if (!confirm('Usunąć kafelek „' + titleOf(t.spec) + '”?')) return;
  t.chart?.destroy(); t.node.remove();
  tiles.splice(tiles.indexOf(t), 1);
  save();
}

function edit(t) {
  const form = $('#form'), spec = t?.spec ?? {measure: 'netto', dimension: 'towar', view: 'tabela', limit: 20};
  form.reset();
  for (const f of form.elements) if (f.name) f.type === 'checkbox' ? f.checked = !!spec[f.name] : f.value = spec[f.name] ?? f.defaultValue ?? f.value;
  syncForm();
  $('#dlg').returnValue = '';
  $('#dlg').onclose = () => {
    if ($('#dlg').returnValue !== 'ok') return;
    const next = Object.fromEntries(new FormData(form));
    for (const k of ['limit', 'days', 'cover']) next[k] = Number(next[k]) || {limit: 20, days: 90, cover: 30}[k];
    next.below_cost = 'below_cost' in next; next.ascending = 'ascending' in next;
    if (META.measures[next.measure].report) { next.dimension = 'brak'; if (next.view !== 'liczba') next.view = 'tabela'; }
    else if (next.dimension === 'brak') next.view = 'liczba';
    if (t) t.spec = {...t.spec, ...next};
    else { t = makeTile(next); tiles.push(t); $('#grid').append(t.node); }
    save(); load(t);
  };
  $('#dlg').showModal();
}

for (const [k, v] of Object.entries(META.measures)) {
  const select = $('[name=measure]');
  let group = [...select.children].find(g => g.label === v.group);
  if (!group) { group = el('optgroup'); group.label = v.group; select.append(group); }
  group.append(new Option(v.label, k));
}
for (const [name, map] of [['dimension', META.dimensions], ['view', META.views]])
  for (const [k, v] of Object.entries(map)) $(`[name=${name}]`).add(new Option(v.label ?? v, k));

function syncForm() {
  const report = META.measures[$('[name=measure]').value].report;
  document.querySelectorAll('#form .std').forEach(e => e.hidden = !!report);
  document.querySelectorAll('#form .rep').forEach(e => e.hidden = report !== 'magazyn');
  $('#textLabel').textContent = report === 'rozrachunki' ? 'Tylko kontrahent zawierający w nazwie' : 'Tylko towary zawierające (nazwa lub symbol)';
}
$('[name=measure]').onchange = syncForm;

$('#add').onclick = () => edit(null);

let boot;
function showTiles() {
  if (boot) return tiles.forEach(load);
  boot = api('/api/layout').catch(e => { alert('Nie wczytano pulpitu: ' + e.message); return null; }).then(layout => {
    tiles = (layout ?? DEFAULT).map(makeTile);
    $('#grid').append(...tiles.map(t => t.node));
    tiles.forEach(load);
  });
}
