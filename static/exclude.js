// Wykluczone firmy: lista, której dokumentów nie liczy żaden raport.
let excluded = [];

function showExcludedPill() {
  const n = excluded.filter(x => x.active).length, pill = $('#skipped');
  pill.hidden = !n;
  pill.textContent = n === 1 ? 'Bez 1 firmy' : `Bez ${n} firm`;
  pill.title = 'Nie liczymy: ' + excluded.filter(x => x.active).map(x => x.name).join(', ');
}
async function loadExcluded() {
  excluded = await api('/api/excluded').catch(() => []);
  showExcludedPill();
}
async function saveExcluded(next) {
  try { excluded = await send('/api/excluded', 'PUT', next.map(({id, active}) => ({id, active}))); }
  catch (e) { alert('Nie zapisano listy: ' + e.message); }
  showExcludedPill();
}

const placeOf = x => [x.nip && 'NIP ' + x.nip, x.city].filter(Boolean).join(', ');

function openExcluded() {
  const view = $('#view'), list = el('section', 'panel'), add = el('section', 'panel'), found = el('div', 'firms');
  const search = el('input');
  search.type = 'search'; search.placeholder = 'Nazwa, NIP albo miejscowość'; search.setAttribute('aria-label', 'Szukaj firmy do wykluczenia');

  const drawList = () => {
    const rows = excluded.map(x => {
      const row = el('div', 'firm'), label = el('label'), box = el('input'), text = el('span'), remove = el('button', '', 'Usuń z listy');
      box.type = 'checkbox'; box.checked = x.active;
      box.onchange = () => saveExcluded(excluded.map(y => y.id === x.id ? {...y, active: box.checked} : y)).then(drawList);
      text.append(el('b', '', x.name || '(bez nazwy)'), el('small', 'muted', placeOf(x)));
      label.append(box, text);
      remove.onclick = () => saveExcluded(excluded.filter(y => y.id !== x.id)).then(() => { drawList(); drawFound(); });
      row.append(label, remove);
      return row;
    });
    list.replaceChildren(el('h2', '', 'Nie liczymy w raportach'),
      ...(rows.length ? rows : [el('p', 'muted', 'Lista jest pusta. Raporty liczą wszystkie firmy.')]));
  };
  let results = [], seq = 0, timer;
  const drawFound = () => {
    const have = new Set(excluded.map(x => x.id));
    found.replaceChildren(...results.map(x => {
      const row = el('div', 'firm'), text = el('span'), button = el('button', '', have.has(x.id) ? 'Już na liście' : 'Wyklucz');
      text.append(el('b', '', x.name || '(bez nazwy)'), el('small', 'muted', placeOf(x)));
      button.disabled = have.has(x.id);
      button.onclick = () => saveExcluded([...excluded, {id: x.id, active: true}]).then(() => { drawList(); drawFound(); });
      row.append(text, button);
      return row;
    }));
    if (!results.length && search.value.trim().length > 1) found.append(el('p', 'muted', 'Nie ma takiej firmy.'));
  };
  search.oninput = () => {
    clearTimeout(timer);
    timer = setTimeout(async () => {
      const mine = ++seq;
      try { const r = await send('/api/contractors', 'POST', {text: search.value}); if (mine === seq) { results = r; drawFound(); } }
      catch (e) { if (mine === seq) found.replaceChildren(el('p', 'error', e.message)); }
    }, 250);
  };
  add.append(el('h2', '', 'Dodaj firmę'), search, found);
  const lead = el('div', 'lead');
  lead.append(el('p', '', 'Dokumentów firm z tej listy nie liczy żaden raport ani kafelek.'));
  const how = el('div', 'how'), words = el('div');
  words.append(el('b', '', 'Jak to działa'), 'Znika ich sprzedaż, zakupy, należności i zobowiązania. Odznacz firmę, żeby na chwilę ją wliczyć. '
    + 'Stany magazynowe i ostatnie ceny zakupu zostają bez zmian. W Subiekcie nic się nie zmienia.');
  how.append(icon('info'), words);
  view.replaceChildren(lead, list, add, how);
  drawList();
}
