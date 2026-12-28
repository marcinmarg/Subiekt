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
  sun: 'M12 17a5 5 0 100-10 5 5 0 000 10zM12 1v3M12 20v3M1 12h3M20 12h3M4 4l2 2M18 18l2 2M20 4l-2 2M6 18l-2 2', ban: 'M12 21a9 9 0 100-18 9 9 0 000 18zM6 6l12 12',
  clock: 'M12 21a9 9 0 100-18 9 9 0 000 18zM12 7v5l3 2', arrow: 'M9 6l6 6-6 6', save: 'M12 4v11M7 11l5 5 5-5M5 20h14',
  edit: 'M4 20l1-4L16 5l3 3L8 19zM14 7l3 3', close: 'M6 6l12 12M18 6L6 18', info: 'M12 21a9 9 0 100-18 9 9 0 000 18zM12 11v5M12 8h.01',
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
  gotowe: {section: 'Moje raporty', name: 'Gotowe zestawienia', question: 'Kliknij i zobacz. Każde można potem zmienić.', icon: 'layers'},
  wykluczone: {section: 'Start', name: 'Wykluczone firmy', question: 'Których firm nie liczyć w raportach?', icon: 'ban'},
  wykresy: {section: 'Sprzedaż', name: 'Wykresy i porównania', question: 'Dni, tygodnie, miesiące i lata obok siebie.', icon: 'trend'},
  builder: {section: 'Moje raporty', name: 'Kreator raportów', question: 'Złóż własny raport: bez SQL, z klikania.', icon: 'grid', period: true},
  pulpit: {section: 'Start', name: 'Mój pulpit', question: 'Twoje własne kafelki. Przeciągaj i zmieniaj rozmiar.', icon: 'grid', period: true},
};

// menu: sekcje zwijane, otwarta jest ta z bieżącym raportem
const sections = {};
for (const [key, p] of [['start', PAGES.start], ['pulpit', PAGES.pulpit], ['wykluczone', PAGES.wykluczone],
  ['gotowe', PAGES.gotowe], ['builder', PAGES.builder], ['wykresy', PAGES.wykresy], ...Object.entries(CATALOG)]) {
  if (!sections[p.section]) {
    const box = el('section'), links = el('div', 'links');
    if (p.section !== 'Start') {
      const toggle = el('button');
      toggle.append(el('span', '', p.section), icon('arrow'));
      toggle.setAttribute('aria-expanded', 'false');
      toggle.onclick = () => toggle.setAttribute('aria-expanded', toggle.getAttribute('aria-expanded') === 'false');
      box.append(toggle);
    }
    box.append(links); $('#nav').append(box);
    sections[p.section] = links;
  }
  const a = el('a', '', p.name);
  a.href = '#' + key; a.dataset.section = p.section; a.dataset.page = key; a.dataset.find = `${p.name} ${p.question} ${p.section}`.toLowerCase();
  if (key === 'gotowe') a.dataset.find += PRESETS.map(x => ` ${x.name} ${x.help}`).join('').toLowerCase();
  a.prepend(icon(p.icon));
  sections[p.section].append(a);
  if (key === 'builder') { const mine = el('div'); mine.id = 'mine'; sections[p.section].append(mine); }
}
$('#find').oninput = () => {
  const q = $('#find').value.trim().toLowerCase();
  $('#nav').classList.toggle('searching', !!q);
  document.querySelectorAll('#nav a').forEach(a => a.hidden = !!q && !(a.dataset.find ?? a.textContent.toLowerCase()).includes(q));
  Object.values(sections).forEach(links => links.parentElement.hidden = !links.querySelector('a:not([hidden])'));
};
$('#find').onkeydown = e => {
  if (e.key === 'Enter') $('#nav a:not([hidden])')?.click();
  if (e.key === 'Escape') { $('#find').value = ''; $('#find').oninput(); }
};
addEventListener('keydown', e => {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); document.body.classList.add('open'); $('#find').select(); }
});

// przyciski okresu sterują listą #preset (na wąskim ekranie widać samą listę)
for (const o of $('#preset').options) {
  if (o.value === 'custom') continue;
  const b = el('button', '', {prev: 'Poprzedni', d30: '30 dni', y1: '12 miesięcy'}[o.value] ?? o.text);
  b.dataset.value = o.value; b.title = o.text;
  b.onclick = () => { $('#preset').value = o.value; $('#preset').onchange(); };
  $('.segments').append(b);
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

Chart.defaults.font.family = getComputedStyle(document.body).fontFamily;
Chart.defaults.font.size = 13;
let ROUND, BEFORE, SPENT;
const css = name => getComputedStyle(document.body).getPropertyValue(name).trim();
function paintCharts() {  // kolory wykresów idą z app.css, razem z wyglądem
  Chart.defaults.color = css('--muted');
  ROUND = ['--c2', '--c3', '--c4', '--c5'].map(css); BEFORE = css('--before'); SPENT = css('--c2');
}
paintCharts();
const calm = matchMedia('(prefers-reduced-motion: reduce)').matches;
let charts = [];

function drawChart(box, c, tone, hero) {
  const canvas = el('canvas');
  canvas.setAttribute('role', 'img');
  canvas.setAttribute('aria-label', c.series.map(s => s.label).join(', ') + (hero ? '' : '. Te same liczby są w tabeli niżej.'));
  box.append(canvas);
  const round = c.kind === 'doughnut', flat = c.kind === 'hbar', line = c.kind === 'line';
  const slot = i => c.series[i].slot ?? i;  // w parze: 0 i 1 to zestawienia, 2 i 3 te same z innego roku
  const color = i => c.pair ? ['#fff', '#ffcf70', 'rgba(255,255,255,.6)', 'rgba(255,207,112,.6)'][slot(i)] : hero ? ['#fff', '#9fb0ff', '#ffcf70', '#6fe8bd', '#ff9dbd', '#ff7a45'][i % 6] : i === 0 ? tone : c.series[i].label.startsWith('Wy') ? SPENT : BEFORE;
  const fade = ({chart}) => {  // miękkie wypełnienie pod linią
    if (!chart.chartArea) return 'transparent';
    const g = chart.ctx.createLinearGradient(0, chart.chartArea.top, 0, chart.chartArea.bottom);
    g.addColorStop(0, hero ? 'rgba(255,255,255,.3)' : tone + '40'); g.addColorStop(1, hero ? 'rgba(255,255,255,0)' : tone + '00');
    return g;
  };
  const ink = hero ? '#dbe1ff' : css('--muted'), grid = hero ? 'rgba(255,255,255,.14)' : css('--grid');
  const compact = v => Number(v).toLocaleString('pl-PL', {notation: Math.abs(v) >= 10000 ? 'compact' : 'standard'});
  const value = {beginAtZero: true, border: {display: false}, grid: {color: grid}, ticks: {color: ink, maxTicksLimit: 6, callback: compact}};
  const names = {border: {display: false}, grid: {display: false}, ticks: {color: ink, maxRotation: 0, autoSkip: !flat, autoSkipPadding: 14}};
  if (c.pick) canvas.style.cursor = 'pointer';
  charts.push(new Chart(canvas, {
    type: flat ? 'bar' : c.kind,
    data: {labels: c.labels, datasets: c.series.map((s, i) => ({label: s.label, data: s.values, ...(c.right && slot(i) % 2 ? {yAxisID: 'y1'} : {}),
      ...(c.pair ? {order: [0, 2, 1, 3][slot(i)], borderDash: slot(i) > 1 ? [7, 5] : []} : {}),
      ...(line ? {borderColor: color(i), borderWidth: i && !c.pair ? 2 : 3, cubicInterpolationMode: 'monotone', spanGaps: true, pointRadius: 0, pointHoverRadius: 6, pointBackgroundColor: color(i), fill: !i, backgroundColor: fade}
        : round ? {backgroundColor: [tone, ...ROUND], borderWidth: 3, borderColor: css('--tile'), borderRadius: 6}
        : {backgroundColor: color(i), borderRadius: 7, maxBarThickness: flat ? 24 : 44, categoryPercentage: .72, barPercentage: .92})}))},
    options: {maintainAspectRatio: false, onClick: (e, items) => { if (c.pick && items.length) c.pick(items[0].index); }, animation: calm ? false : {duration: 500}, indexAxis: flat ? 'y' : 'x', cutout: '68%',
      interaction: {mode: round ? 'nearest' : 'index', intersect: round, axis: flat ? 'y' : 'x'},
      plugins: {legend: {display: round || c.series.length > 1, position: round ? 'right' : hero ? 'bottom' : 'top', align: hero ? 'start' : round ? 'center' : 'end',
          labels: {usePointStyle: true, pointStyle: 'circle', boxHeight: 7, color: ink, padding: 16,
            ...(round ? {} : {generateLabels: ch => ch.data.datasets.map((d, i) => ({text: d.label, fillStyle: color(i), strokeStyle: color(i), fontColor: ink, pointStyle: 'circle', datasetIndex: i, hidden: !ch.isDatasetVisible(i)}))})}},
        tooltip: {backgroundColor: '#05070d', padding: 12, cornerRadius: 12, boxPadding: 6, usePointStyle: true,
          callbacks: {label: x => x.raw == null ? null : `${round ? x.label : x.dataset.label}: ${fmt(x.raw, c.series[x.datasetIndex]?.unit ?? c.unit)}`}}},
      scales: round ? {} : flat ? {x: value, y: names} : {y: value, x: names, ...(c.right ? {y1: {...value, position: 'right', grid: {display: false}, ticks: {...value.ticks, color: '#ffcf70'}}} : {})}},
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

function groupLink(name) {
  const a = el('a', 'drill', name);
  a.href = `${location.hash.split('/')[0]}/${encodeURIComponent(name)}`;
  a.title = 'Pokaż towary z tej grupy';
  return a;
}
function tablePanel(name, data) {
  const panel = el('section', 'panel table'), tools = el('div', 'tools'), search = el('input'), save = el('button', '', 'Pobierz do Excela');
  search.type = 'search'; search.placeholder = 'Szukaj na liście'; search.setAttribute('aria-label', 'Szukaj na liście');
  tools.append(el('h2', '', `Lista (${data.rows.length})`), search, save);
  const holder = el('div', 'scroll'), more = el('button', 'more', 'Pokaż więcej');
  let limit = 50, rows = data.rows;
  const show = () => {
    const q = search.value.trim().toLowerCase();
    rows = q ? data.rows.filter(r => r.join(' ').toLowerCase().includes(q)) : data.rows;
    holder.replaceChildren(rows.length ? tableOf(data.columns.map(c => c.label), rows.slice(0, limit),
      data.columns.map((c, i) => v => data.drill && !i ? groupLink(v) : v == null ? '—' : c.unit == null ? String(v) : fmt(v, c.unit)),
      data.columns.map(c => c.unit != null)) : el('p', 'muted', 'Nic nie pasuje.'));
    more.hidden = rows.length <= limit;
  };
  search.oninput = show;
  more.onclick = () => { limit += 200; show(); };
  save.onclick = () => download(name, [data.columns.map(c => c.label), ...rows]);  // to, co widać po wyszukaniu
  panel.append(tools, holder, more);
  show();
  return panel;
}

function deltaOf(k) {
  if (k.delta == null) return '';
  const up = k.delta > 0, ok = Math.abs(k.delta) < 1 || up === (k.good === 'up');
  return el('em', 'delta ' + (ok ? 'good' : 'bad'), `${up ? '▲' : '▼'} ${fmt(Math.abs(k.delta), '%')} ${up ? 'więcej' : 'mniej'}`);
}
function kpiCard(k) {
  const card = el('div', 'kpi');
  card.dataset.n = kpiCard.n = (kpiCard.n || 0) % 5 + 1;
  // grosze przy dużych kwotach tylko przeszkadzają, dokładna kwota jest w dymku
  const value = el('b', '', k.unit === 'zł' && Math.abs(k.value) >= 1000 ? fmt(Math.round(k.value)) + ' zł' : fmt(k.value, k.unit));
  value.title = fmt(k.value, k.unit);
  card.append(el('span', '', k.label), value, deltaOf(k), el('small', '', k.help));
  return card;
}
function heroCard(k, c) {
  const card = el('div', 'hero'), box = el('div', 'chart');
  const more = el('a', '', 'Cały rok, tygodnie i porównania');
  more.href = '#wykresy';
  card.append(el('span', '', k.label), el('b', '', fmt(Math.round(k.value)) + ' zł'), deltaOf(k), box, el('small', '', 'Suma sprzedaży netto, dzień po dniu'), more);
  return [card, box];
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

function waiting() {
  const box = el('div', 'wait');
  box.setAttribute('role', 'status'); box.setAttribute('aria-label', 'Liczę…');
  box.append(...Array.from({length: 6}, () => el('i')));
  return box;
}

function render(name, data, tone) {
  $('#view').replaceChildren();
  $('#view').classList.remove('enter'); void $('#view').offsetWidth; $('#view').classList.add('enter');
  renderInto($('#view'), name, data, tone);
}

function renderInto(view, name, data, tone) {
  kpiCard.n = 0;
  if (inside) {
    const back = el('a', 'button back', 'Wróć do wszystkich grup');
    back.href = location.hash.split('/')[0];
    view.append(back);
  }
  const lead = el('div', 'lead');
  lead.append(el('p', '', data.lead));
  if (data.period) lead.append(el('small', '', data.period));
  view.append(lead);
  if (data.note) view.append(el('div', 'note', data.note));
  if (data.hero) {
    const bento = el('div', 'bento'), [first, ...rest] = data.kpis, [card, box] = heroCard(first, data.hero);
    bento.append(card, ...rest.map(kpiCard)); view.append(bento);
    drawChart(box, data.hero, tone, true);
  } else if (data.kpis.length) { const k = el('div', 'kpis'); k.append(...data.kpis.map(kpiCard)); view.append(k); }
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
  if (data.history) {
    const pair = el('div', 'pair');
    view.append(el('h2', '', 'Poprzednie lata'), el('p', '', data.history.lead), pair);
    const boxes = data.history.charts.map(c => {
      const panel = el('section', 'panel'), box = el('div', 'chart');
      panel.append(el('h2', '', c.title), box); pair.append(panel);
      return box;
    });
    boxes.forEach((box, i) => drawChart(box, data.history.charts[i], tone));  // dopiero gdy oba mają docelową szerokość
    const panel = el('section', 'panel'), scroll = el('div', 'scroll');
    scroll.append(tableOf(data.history.columns.map(c => c.label), data.history.rows,
      data.history.columns.map(c => v => c.unit == null ? String(v) : fmt(v, c.unit)),
      data.history.columns.map(c => c.unit != null)));
    panel.append(scroll, el('small', 'muted', data.history.note));
    view.append(panel);
  }
  if (data.chart && data.chart.labels.length) {
    const panel = el('section', 'panel'), box = el('div', 'chart');
    panel.append(box); view.append(panel); drawChart(box, data.chart, tone);
  }
  const advice = el('div', 'advice');
  for (const [cls, symbol, title, words] of [['action', 'idea', 'Co z tym zrobić', data.todo], ['how', 'info', 'Skąd ta liczba', data.how]]) {
    if (!words) continue;
    const box = el('div', cls), inner = el('div');
    inner.append(el('b', '', title), words); box.append(icon(symbol), inner); advice.append(box);
  }
  if (advice.childElementCount) view.append(advice);
  if (name === CATALOG.by_group.name) view.append(groupEditor());
  if (data.columns.length) view.append(data.rows.length ? tablePanel(name, data) : el('p', 'muted', 'Lista jest pusta.'));
}

// zestawienie "miesiąc po miesiącu" pożycza sobie 12 miesięcy, a po wyjściu wraca okres użytkownika
let borrowed = null;
function borrowPeriod(want) {
  if (borrowed && borrowed.hash !== location.hash) { [$('#preset').value, $('#from').value, $('#to').value] = borrowed.period; borrowed = null; }
  if (!want || borrowed) return;
  borrowed = {hash: location.hash, period: [$('#preset').value, $('#from').value, $('#to').value]};
  $('#preset').value = want; setPeriod();
}

let seq = 0;
let inside = '';
async function show() {
  const [hash, group = ''] = location.hash.slice(1).split('/');
  inside = decodeURIComponent(group);  // grupa towarów, do której wszedł użytkownik
  const own = /^my-(\d+)$/.exec(hash), preset = PRESETS[/^gotowe-(\d+)$/.exec(hash)?.[1]];
  const key = own || preset || PAGES[hash] ? hash : 'start', mine = ++seq;
  borrowPeriod(preset?.period);
  const p = own ? {section: 'Moje raporty', name: saved[own[1]]?.name ?? 'Mój raport', question: 'Twój zapisany raport.', period: true} : preset ? {section: 'Moje raporty', name: preset.name, question: preset.help, period: true} : PAGES[key];
  const title = inside ? `${p.name}: ${inside}` : p.name;
  document.body.classList.remove('open');
  document.body.dataset.section = p.section;
  $('#title').textContent = title;
  $('#question').textContent = inside ? 'Towary z tej grupy.' : p.question;
  document.title = `Kafelki – ${title}`;
  document.querySelectorAll('#nav a').forEach(a => a.dataset.page === (preset ? 'gotowe' : key) ? a.setAttribute('aria-current', 'page') : a.removeAttribute('aria-current'));
  for (const [name, links] of Object.entries(sections)) links.previousElementSibling?.setAttribute('aria-expanded', String(name === p.section));
  $('#nav a[aria-current=page]')?.scrollIntoView({block: 'nearest'});
  document.querySelectorAll('.segments button').forEach(b => b.setAttribute('aria-pressed', b.dataset.value === $('#preset').value));
  $('#period').hidden = !p.period;
  $('#compare').hidden = !['sales_time', 'sellers'].includes(key);
  $('#cover').hidden = key !== 'order_plan';
  $('#add').hidden = key !== 'pulpit';
  $('#grid').hidden = key !== 'pulpit';
  $('#view').hidden = key === 'pulpit';
  charts.forEach(c => c.destroy()); charts = [];
  if (key === 'pulpit') return showTiles();
  if (key === 'builder') return openBuilder();
  if (own) return openSaved(+own[1]);
  if (preset) return openPreset(PRESETS.indexOf(preset));
  if (key === 'gotowe') return openPresets();
  if (key === 'wykluczone') return openExcluded();
  if (key === 'wykresy') return openTrends(mine);
  $('#view').replaceChildren(waiting());
  try {
    const data = key === 'start' ? await send('/api/overview', 'POST', {})
      : await send('/api/report', 'POST', {key, from: $('#from').value, to: $('#to').value, compare: $('#compare').value, cover: $('#cover').value, group: inside});
    if (mine !== seq) return;  // w międzyczasie wybrano coś innego
    render(title, data, getComputedStyle(document.body).getPropertyValue('--tone').trim() || '#6f86ff');
  } catch (e) {
    if (mine === seq) $('#view').replaceChildren(el('p', 'error', e.message));
  }
}

const changed = () => { if (borrowed) borrowed.period = [$('#preset').value, $('#from').value, $('#to').value]; localStorage.setItem('okres', JSON.stringify([$('#preset').value, $('#from').value, $('#to').value])); show(); };
$('#preset').onchange = () => { setPeriod(); changed(); };
$('#from').onchange = $('#to').onchange = () => { $('#preset').value = 'custom'; changed(); };
$('#compare').onchange = show;
$('#cover').value = localStorage.getItem('zamowienie') || '7';
$('#cover').onchange = () => { localStorage.setItem('zamowienie', $('#cover').value); show(); };

const light = () => document.documentElement.classList.contains('light');
function nameTheme() { $('#theme').lastChild.textContent = light() ? 'Ciemny' : 'Jasny'; }
$('#theme').onclick = () => {
  document.documentElement.classList.toggle('light');
  localStorage.setItem('wyglad', light() ? 'jasny' : 'ciemny');
  nameTheme(); paintCharts(); show();
};
nameTheme();
$('#menu').onclick = () => document.body.classList.toggle('open');
$('#content').addEventListener('click', e => { if (!e.target.closest('#menu')) document.body.classList.remove('open'); });
$('#logout').onclick = () => send('/logout', 'POST', {}).then(() => location.href = '/login');
addEventListener('hashchange', () => { show(); scrollTo(0, 0); });

const period = JSON.parse(localStorage.getItem('okres') || 'null');
if (period) [$('#preset').value, $('#from').value, $('#to').value] = period;
setPeriod();
Promise.all([loadSaved(), loadExcluded()]).then(show);
