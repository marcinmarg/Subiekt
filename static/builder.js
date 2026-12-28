// Kreator raportów i "Moje raporty". Korzysta z funkcji z tiles.js i app.js.
let saved = [];
let draft = {source: 'sprzedaz', rows: ['towar'], measures: ['netto', 'zysk', 'marza'], chart: 'hbar', limit: 500};
let options = null;

const EXAMPLES = {
  'Najlepsze towary z marżą': {rows: ['towar'], measures: ['netto', 'zysk', 'marza', 'ilosc'], chart: 'hbar'},
  'Grupy miesiąc po miesiącu': {rows: ['grupa'], measures: ['netto'], across: 'miesiac'},
  'Sprzedawcy: teraz i wcześniej': {rows: ['sprzedawca'], measures: ['netto', 'zysk', 'dokumenty', 'srednia'], compare: 'prev', chart: 'bar'},
  'Co i kiedy kupują klienci': {rows: ['klient', 'towar'], measures: ['netto', 'ilosc']},
  'Rejestr dokumentów': {rows: ['dzien', 'dokument', 'klient'], measures: ['netto', 'brutto', 'zysk']},
  'Zakupy u dostawców po miesiącach': {source: 'zakupy', rows: ['klient'], measures: ['netto'], across: 'miesiac'},
  'Towary, które spadają rok do roku': {rows: ['towar'], measures: ['netto'], compare: 'year', minimum: '0'},
};

function select(label, value, entries, onchange) {
  const box = el('label', 'field'), input = el('select');
  for (const [v, text] of entries) { const o = el('option', '', text); o.value = v; input.append(o); }
  input.value = value ?? '';
  input.onchange = () => onchange(input.value);
  box.append(el('span', '', label), input);
  return box;
}
function text(label, value, onchange, placeholder) {
  const box = el('label', 'field'), input = el('input');
  input.value = value ?? ''; input.maxLength = 80; input.placeholder = placeholder ?? '';
  input.onchange = () => onchange(input.value);
  box.append(el('span', '', label), input);
  return box;
}

function fieldset(title, ...children) {
  const f = el('fieldset');
  f.append(el('legend', '', title), ...children);
  return f;
}

function builderForm(result) {
  const o = options, form = el('div', 'builder panel'), set = (k, v) => { draft[k] = v; };
  const dims = [['', '— brak —'], ...Object.entries(o.dimensions)];
  const rowSelect = (i, label) => select(label, draft.rows[i], dims, v => { draft.rows[i] = v; });

  const examples = el('div', 'tools');
  examples.append(el('span', 'muted', 'Gotowe przykłady:'));
  for (const [name, spec] of Object.entries(EXAMPLES)) {
    const b = el('button', 'chip', name);
    b.onclick = () => { draft = {source: 'sprzedaz', limit: 500, ...structuredClone(spec), name}; openBuilder(); };
    examples.append(b);
  }

  const checks = el('div', 'checks');
  for (const [key, m] of Object.entries(o.measures)) {
    if (draft.source === 'zakupy' && !m.buying) continue;
    const label = el('label'), box = el('input');
    box.type = 'checkbox'; box.checked = draft.measures.includes(key);
    box.onchange = () => { draft.measures = box.checked ? [...draft.measures, key] : draft.measures.filter(x => x !== key); };
    label.append(box, ' ' + m.label);
    checks.append(label);
  }

  const below = el('label'), belowBox = el('input');
  belowBox.type = 'checkbox'; belowBox.checked = !!draft.below_cost; belowBox.onchange = () => set('below_cost', belowBox.checked);
  below.append(belowBox, ' Tylko sprzedaż poniżej kosztu');

  form.append(examples,
    fieldset('1. Z czego', select('Dane', draft.source, [['sprzedaz', 'Sprzedaż'], ['zakupy', 'Zakupy']], v => { set('source', v); openBuilder(); })),
    fieldset('2. Co w wierszach', rowSelect(0, 'Najpierw'), rowSelect(1, 'Potem'), rowSelect(2, 'I jeszcze')),
    fieldset('3. Jakie liczby', checks),
    fieldset('4. Filtry',
      text('Towar zawiera', draft.product, v => set('product', v), 'np. kawa'),
      select('Grupa', draft.group, [['', 'wszystkie'], ...o.groups], v => set('group', v)),
      text(draft.source === 'zakupy' ? 'Dostawca zawiera' : 'Klient zawiera', draft.client, v => set('client', v)),
      select('Sprzedawca', draft.seller, [['', 'wszyscy'], ...o.sellers.map(s => [s, s])], v => set('seller', v)),
      select('Dzień tygodnia', draft.weekday, [['', 'każdy'], ...WEEK.map((d, i) => [i, d])], v => set('weekday', v)),
      text('Pierwsza liczba co najmniej', draft.minimum, v => set('minimum', v)),
      below),
    fieldset('5. Wygląd',
      select('Rozłóż obok siebie', draft.across, [['', 'nie rozkładaj'], ...o.across.map(k => [k, o.dimensions[k]])], v => set('across', v)),
      select('Porównaj z', draft.compare, [['', 'niczym'], ['prev', 'poprzednim okresem'], ['year', 'rokiem wcześniej']], v => set('compare', v)),
      select('Wykres', draft.chart, [['', 'bez wykresu'], ['hbar', 'paski'], ['bar', 'słupki'], ['line', 'linia'], ['doughnut', 'koło (5 pierwszych)']], v => set('chart', v)),
      select('Kolejność', draft.ascending ? '1' : '', [['', 'od największych'], ['1', 'od najmniejszych']], v => set('ascending', !!v)),
      select('Ile wierszy', draft.limit, [[20, '20'], [100, '100'], [500, '500'], [5000, '5000']], v => set('limit', +v))));

  const actions = el('div', 'tools'), run = el('button', 'main', 'Pokaż raport'), name = el('input'), keep = el('button', '', 'Zapisz w menu');
  name.value = draft.name ?? ''; name.placeholder = 'Nazwa raportu'; name.maxLength = 80; name.setAttribute('aria-label', 'Nazwa raportu');
  name.onchange = () => set('name', name.value);
  run.onclick = () => runBuilder(result);
  keep.onclick = async () => {
    if (!name.value.trim()) { name.focus(); return alert('Wpisz nazwę raportu.'); }
    const spec = {...draft, name: name.value.trim()};
    const next = [...saved.filter(s => s.name !== spec.name), spec];
    try { await send('/api/saved', 'PUT', next); await loadSaved(); location.hash = 'my-' + saved.findIndex(s => s.name === spec.name); }
    catch (e) { alert('Nie zapisano: ' + e.message); }
  };
  actions.append(run, name, keep);
  form.append(actions);
  return form;
}

async function fillReport(box, spec) {
  box.replaceChildren(el('p', 'muted', 'Liczę…'));
  try {
    const data = await send('/api/custom', 'POST', {spec, from: $('#from').value, to: $('#to').value});
    box.replaceChildren();
    renderInto(box, spec.name || 'Raport', data, '#be185d');
  } catch (e) { box.replaceChildren(el('p', 'error', e.message)); }
}
function runBuilder(box) {
  charts.forEach(c => c.destroy()); charts = [];
  return fillReport(box, draft);
}

async function openBuilder() {
  const view = $('#view');
  try {
    if (!options) options = await api('/api/builder/options');
  } catch (e) { return view.replaceChildren(el('p', 'error', e.message)); }
  if (location.hash !== '#builder') return;
  charts.forEach(c => c.destroy()); charts = [];
  const result = el('div');
  view.replaceChildren(builderForm(result), result);
  await fillReport(result, draft);
}

async function openSaved(index) {
  const spec = saved[index], view = $('#view');
  if (!spec) return view.replaceChildren(el('p', 'muted', 'Nie ma już takiego raportu.'));
  const bar = el('div', 'tools'), edit = el('button', '', 'Zmień ustawienia'), remove = el('button', '', 'Usuń raport'), result = el('div');
  edit.onclick = () => { draft = structuredClone(spec); location.hash = 'builder'; };
  remove.onclick = async () => {
    if (!confirm(`Usunąć raport „${spec.name}”?`)) return;
    try { await send('/api/saved', 'PUT', saved.filter(s => s !== spec)); await loadSaved(); location.hash = 'builder'; }
    catch (e) { alert('Nie usunięto: ' + e.message); }
  };
  bar.append(edit, remove);
  view.replaceChildren(bar, result);
  await fillReport(result, spec);
}

async function loadSaved() {
  saved = await api('/api/saved').catch(() => []);
  const list = $('#mine');
  list.replaceChildren(...saved.map((s, i) => {
    const a = el('a', '', s.name);
    a.href = '#my-' + i; a.dataset.section = 'Moje raporty'; a.dataset.page = 'my-' + i;
    a.prepend(icon('star'));
    return a;
  }));
  list.querySelectorAll('a').forEach(a => a.dataset.page === location.hash.slice(1) && a.setAttribute('aria-current', 'page'));
}
