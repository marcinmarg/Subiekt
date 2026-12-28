// Menu, okres i gotowe raporty. Pomocnicze funkcje ($, el, fmt, api, send, tableOf) są w tiles.js.
const ICONS = {
  home: 'M3 11l9-7 9 7M5 10v10h14V10M10 20v-6h4v6', grid: 'M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z',
  trend: 'M3 17l6-6 4 4 8-8M15 7h6v6', percent: 'M19 5L5 19M7 9a2 2 0 100-4 2 2 0 000 4zM17 19a2 2 0 100-4 2 2 0 000 4z',
  layers: 'M12 3l9 5-9 5-9-5zM3 13l9 5 9-5', user: 'M12 12a4 4 0 100-8 4 4 0 000 8zM4 21c0-4 4-6 8-6s8 2 8 6',
  users: 'M9 11a4 4 0 100-8 4 4 0 000 8zM2 21c0-4 3-6 7-6s7 2 7 6M16 4a4 4 0 010 7M18 15c2 .7 4 2.5 4 6',
  calendar: 'M4 6h16v14H4zM4 10h16M8 3v4M16 3v4', basket: 'M3 9h18l-2 11H5zM8 9l4-6 4 6',
  truck: 'M2 6h12v11H2zM14 10h4l4 4v3h-8M7 20a2 2 0 100-4 2 2 0 000 4zM17 20a2 2 0 100-4 2 2 0 000 4z',
  snow: 'M12 2v20M4 7l16 10M20 7L4 17', star: 'M12 3l2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1-4.4-4.3 6.1-.9z',
  cycle: 'M20 11a8 8 0 00-14-4L3 10M3 4v6h6M4 13a8 8 0 0014 4l3-3M21 20v-6h-6',
  tag: 'M3 12V3h9l9 9-9 9zM8 8h.01', alert: 'M12 3l10 18H2zM12 10v5M12 18h.01', pie: 'M12 3a9 9 0 109 9h-9zM15 3.5A9 9 0 0120.500 9H15z',
  in: 'M12 3v12M7 10l5 5 5-5M4 21h16', out: 'M12 15V3M7 8l5-5 5 5M4 21h16', wallet: 'M3 7h16v12H3zM3 7l12-4v4M15 13h.01',
  gear: 'M12 15a3 3 0 100-6 3 3 0 000 6zM19 12l2-1-2-4-2 1-2-1-.5-3h-5L9 7 7 8 5 7l-2 4 2 1-2 1 2 4 2-1 2 1 .5 3h5l.5-3 2-1 2 1 2-4z',
  exit: 'M10 4H4v16h6M15 8l4 4-4 4M19 12H9', menu: 'M4 6h16M4 12h16M4 18h16', idea: 'M9 18h6M10 21h4M12 3a6 6 0 00-4 10.500c1 1 1 1.500 1 2.500h6c0-1 0-1.500 1-2.500A6 6 0 0012 3z',
};
function icon(name) {
  const ns = 'http://www.w3.org/2000/svg', svg = document.createElementNS(ns, 'svg'), path = document.createElementNS(ns, 'path');
  svg.setAttribute('viewBox', '0 0 24 24'); svg.setAttribute('aria-hidden', 'true');
  path.setAttribute('d', ICONS[name]); svg.append(path);
  return svg;
}
document.querySelectorAll('[data-icon]').forEach(e => e.prepend(icon(e.dataset.icon)));

const PAGES = {
  start: {section: 'Start', name: 'Przegląd', question: 'Jak idzie w tym miesiącu i co zrobić dzisiaj?', icon: 'home'},
  ...CATALOG,
  builder: {section: 'Moje raporty', name: 'Kreator raportów', question: 'Złóż własny raport: bez SQL, z klikania.', icon: 'grid', period: true},
  pulpit: {section: 'Start', name: 'Mój pulpit', question: 'Twoje własne kafelki. Przeciągaj i zmieniaj rozmiar.', icon: 'grid', period: true},
};

let section = '';
for (const [key, p] of [['start', PAGES.start], ['pulpit', PAGES.pulpit], ['builder', PAGES.builder], ...Object.entries(CATALOG)]) {
  if (p.section !== section) { section = p.section; if (section !== 'Start') $('#nav').append(el('h2', '', section)); }
  const a = el('a', '', p.name);
  a.href = '#' + key; a.dataset.section = p.section; a.dataset.page = key;
  a.prepend(icon(p.icon));
  $('#nav').append(a);
  if (key === 'builder') { const mine = el('div'); mine.id = 'mine'; $('#nav').append(mine); }
}

function setPeriod() {
  const p = $('#preset').value, now = new Date();
  if (p === 'custom') return;
  let a = new Date(now.getFullYear(), now.getMonth(), 1), b = now;
  if (p === 'prev') { a = new Date(now.getFullYear(), now.getMonth() - 1, 1); b = new Date(now.getFullYear(), now.getMonth(), 0); }
  if (p === 'd30') a = new Date(now.getFullYear(), now.getMonth(), now.getDate() - 29);
  if (p === 'year') a = new Date(now.getFullYear(), 0, 1);
  if (p === 'y1') a = new Date(now.getFullYear() - 1, now.getMonth(), now.getDate() + 1);
  const iso = d => d.toLocaleDateString('sv-SE');
  $('#from').value = iso(a); $('#to').value = iso(b);
}

const COLORS = ['#2563eb', '#c7cfe0', '#f59e0b', '#8b5cf6', '#10b981'];
let charts = [];

function drawChart(box, c, tone) {
  const canvas = el('canvas');
  canvas.setAttribute('role', 'img');
  canvas.setAttribute('aria-label', c.series.map(s => s.label).join(', ') + '. Te same liczby są w tabeli niżej.');
  box.append(canvas);
  const round = c.kind === 'doughnut', flat = c.kind === 'hbar';
  const value = {beginAtZero: true, grid: {color: '#e8ebf3'}, ticks: {callback: v => Number(v).toLocaleString('pl-PL')}};
  charts.push(new Chart(canvas, {
    type: flat ? 'bar' : c.kind,
    data: {labels: c.labels, datasets: c.series.map((s, i) => ({label: s.label, data: s.values, borderRadius: round ? 0 : 5,
      borderWidth: round ? 2 : 0, borderColor: '#fff',
      backgroundColor: round ? [tone, '#f59e0b', '#94a3b8', '#8b5cf6', '#10b981'] : i ? COLORS[c.series[i].label === 'Wydatki' ? 2 : 1] : tone}))},
    options: {maintainAspectRatio: false, animation: false, indexAxis: flat ? 'y' : 'x',
      interaction: {mode: round ? 'nearest' : 'index', intersect: round, axis: flat ? 'y' : 'x'},
      plugins: {legend: {display: round || c.series.length > 1, position: round ? 'right' : 'top'},
        tooltip: {callbacks: {label: x => `${round ? x.label : x.dataset.label}: ${fmt(x.raw, c.unit)}`}}},
      scales: round ? {} : flat ? {x: value, y: {grid: {display: false}}} : {y: value, x: {grid: {display: false}}}},
  }));
}

function download(name, rows) {
  // apostrof blokuje formuły w Excelu, gdy nazwa zaczyna się od = + - @
  const cell = v => { const s = typeof v === 'number' ? String(v).replace('.', ',') : String(v ?? '').replace(/^([=+\-@\t\r])/, "'$1"); return '"' + s.replace(/"/g, '""') + '"'; };
  const a = el('a');
  a.href = URL.createObjectURL(new Blob(['\ufeff' + rows.map(r => r.map(cell).join(';')).join('\r\n')], {type: 'text/csv'}));
  a.download = name + '.csv';
  a.click();
  URL.revokeObjectURL(a.href);
}

function tablePanel(name, data) {
  const panel = el('section', 'panel'), tools = el('div', 'tools'), search = el('input'), save = el('button', '', 'Pobierz do Excela');
  search.type = 'search'; search.placeholder = 'Szukaj na liście'; search.setAttribute('aria-label', 'Szukaj na liście');
  tools.append(el('h2', '', `Lista (${data.rows.length})`), search, save);
  const holder = el('div', 'scroll'), more = el('button', 'more', 'Pokaż więcej');
  let limit = 50;
  const show = () => {
    const q = search.value.trim().toLowerCase();
    const rows = q ? data.rows.filter(r => r.join(' ').toLowerCase().includes(q)) : data.rows;
    holder.replaceChildren(rows.length ? tableOf(data.columns.map(c => c.label), rows.slice(0, limit),
      data.columns.map(c => v => v == null ? '—' : c.unit == null ? String(v) : fmt(v, c.unit)),
      data.columns.map(c => c.unit != null)) : el('p', 'muted', 'Nic nie pasuje.'));
    more.hidden = rows.length <= limit;
  };
  search.oninput = show;
  more.onclick = () => { limit += 200; show(); };
  save.onclick = () => download(name, [data.columns.map(c => c.label), ...data.rows]);
  panel.append(tools, holder, more);
  show();
  return panel;
}

function kpiCard(k) {
  const card = el('div', 'kpi');
  card.dataset.n = kpiCard.n = (kpiCard.n || 0) % 5 + 1;
  card.append(el('span', '', k.label), el('b', '', fmt(k.value, k.unit === 'dni' ? 'dni' : k.unit)));
  if (k.delta != null) {
    const up = k.delta > 0, ok = Math.abs(k.delta) < 1 || up === (k.good === 'up');
    card.append(el('em', 'delta ' + (ok ? 'good' : 'bad'), `${up ? '▲' : '▼'} ${fmt(Math.abs(k.delta), '%')} ${up ? 'więcej' : 'mniej'}`));
  }
  card.append(el('small', '', k.help));
  return card;
}

function groupEditor() {
  const box = el('details', 'panel'), body = el('div');
  box.append(el('summary', '', 'Nazwij grupy po swojemu'), body);
  box.ontoggle = async () => {
    if (!box.open || body.childElementCount) return;
    try {
      const inputs = new Map();
      body.append(el('p', 'muted', 'Obok są towary z grupy. Puste pole zostawia sam numer.'));
      for (const g of await api('/api/groups')) {
        const row = el('label', 'group-row'), input = el('input');
        input.value = g.name; input.maxLength = 60; inputs.set(g.group, input);
        row.append(el('b', '', g.group), input, el('small', 'muted', g.examples));
        body.append(row);
      }
      const save = el('button', 'main', 'Zapisz nazwy');
      save.onclick = () => send('/api/groups', 'PUT', Object.fromEntries([...inputs].map(([k, i]) => [k, i.value])))
        .then(show).catch(e => alert('Nie zapisano nazw: ' + e.message));
      body.append(save);
    } catch (e) { body.append(el('p', 'error', e.message)); }
  };
  return box;
}

function render(name, data, tone) {
  $('#view').replaceChildren();
  renderInto($('#view'), name, data, tone);
}

function renderInto(view, name, data, tone) {
  kpiCard.n = 0;
  const lead = el('div', 'lead');
  lead.append(el('p', '', data.lead));
  if (data.period) lead.append(el('small', '', data.period));
  view.append(lead);
  if (data.note) view.append(el('div', 'note', data.note));
  if (data.kpis.length) { const k = el('div', 'kpis'); k.append(...data.kpis.map(kpiCard)); view.append(k); }
  if (data.history) {
    const pair = el('div', 'pair');
    view.append(el('h2', '', 'Poprzednie lata'), el('p', '', data.history.lead), pair);
    for (const c of data.history.charts) {
      const panel = el('section', 'panel'), box = el('div', 'chart');
      panel.append(el('h2', '', c.title), box); pair.append(panel);
      drawChart(box, c, tone);
    }
    const panel = el('section', 'panel'), scroll = el('div', 'scroll');
    scroll.append(tableOf(data.history.columns.map(c => c.label), data.history.rows,
      data.history.columns.map(c => v => c.unit == null ? String(v) : fmt(v, c.unit)),
      data.history.columns.map(c => c.unit != null)));
    panel.append(scroll, el('small', 'muted', data.history.note));
    view.append(panel);
  }
  if (data.todos) {
    view.append(el('h2', '', 'Do zrobienia'));
    const list = el('div', 'todos');
    for (const t of data.todos) {
      const a = el('a', 'todo');
      a.href = '#' + t.report; a.dataset.section = t.section;
      const who = el('span', 'who', t.title); who.prepend(icon(t.icon));
      a.append(who, el('b', '', t.value), el('span', '', t.text), el('small', 'muted', t.how), el('span', 'open', 'Zobacz listę'));
      list.append(a);
    }
    view.append(list);
  }
  if (data.how) { const how = el('div', 'how'); how.append(el('b', '', 'Skąd ta liczba: '), data.how); view.append(how); }
  if (data.chart && data.chart.labels.length) {
    const panel = el('section', 'panel'), box = el('div', 'chart');
    panel.append(box); view.append(panel); drawChart(box, data.chart, tone);
  }
  if (data.todo) {
    const action = el('div', 'action'), text = el('div');
    text.append(el('b', '', 'Co z tym zrobić'), document.createTextNode(data.todo));
    action.append(icon('idea'), text); view.append(action);
  }
  if (name === CATALOG.by_group.name) view.append(groupEditor());
  if (data.columns.length) view.append(data.rows.length ? tablePanel(name, data) : el('p', 'muted', 'Lista jest pusta.'));
}

let seq = 0;
async function show() {
  const hash = location.hash.slice(1), own = /^my-(\d+)$/.exec(hash);
  const key = own || PAGES[hash] ? hash : 'start', mine = ++seq;
  const p = own ? {section: 'Moje raporty', name: saved[own[1]]?.name ?? 'Mój raport', question: 'Twój zapisany raport.', period: true} : PAGES[key];
  document.body.classList.remove('open');
  document.body.dataset.section = p.section;
  $('#title').textContent = p.name;
  $('#question').textContent = p.question;
  document.title = `Kafelki – ${p.name}`;
  document.querySelectorAll('#nav a').forEach(a => a.dataset.page === key ? a.setAttribute('aria-current', 'page') : a.removeAttribute('aria-current'));
  $('#period').hidden = !p.period;
  $('#compare').hidden = !['sales_time', 'sellers'].includes(key);
  $('#add').hidden = key !== 'pulpit';
  $('#grid').hidden = key !== 'pulpit';
  $('#view').hidden = key === 'pulpit';
  charts.forEach(c => c.destroy()); charts = [];
  if (key === 'pulpit') return showTiles();
  if (key === 'builder') return openBuilder();
  if (own) return openSaved(+own[1]);
  $('#view').replaceChildren(el('p', 'muted', 'Liczę…'));
  try {
    const data = key === 'start' ? await send('/api/overview', 'POST', {})
      : await send('/api/report', 'POST', {key, from: $('#from').value, to: $('#to').value, compare: $('#compare').value});
    if (mine !== seq) return;  // w międzyczasie wybrano coś innego
    render(p.name, data, getComputedStyle(document.body).getPropertyValue('--tone').trim() || '#2563eb');
  } catch (e) {
    if (mine === seq) $('#view').replaceChildren(el('p', 'error', e.message));
  }
}

const changed = () => { localStorage.setItem('okres', JSON.stringify([$('#preset').value, $('#from').value, $('#to').value])); show(); };
$('#preset').onchange = () => { setPeriod(); changed(); };
$('#from').onchange = $('#to').onchange = () => { $('#preset').value = 'custom'; changed(); };
$('#compare').onchange = show;
$('#menu').onclick = () => document.body.classList.toggle('open');
$('#content').addEventListener('click', e => { if (!e.target.closest('#menu')) document.body.classList.remove('open'); });
$('#logout').onclick = () => send('/logout', 'POST', {}).then(() => location.href = '/login');
addEventListener('hashchange', () => { show(); scrollTo(0, 0); });

const period = JSON.parse(localStorage.getItem('okres') || 'null');
if (period) [$('#preset').value, $('#from').value, $('#to').value] = period;
setPeriod();
loadSaved().then(show);
