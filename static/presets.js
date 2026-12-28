// Gotowe zestawienia: zwykłe definicje kreatora, więc każde można otworzyć i zmienić po swojemu.
// period: okres, z którym zestawienie ma sens (bez niego zostaje ten wybrany u góry).
const PRESETS = [
  ['Sprzedaż', 'Sprzedaż według towarów', 'Ilość, wartość, zysk i marża', {rows: ['towar'], measures: ['netto', 'ilosc', 'zysk', 'marza'], chart: 'hbar'}],
  ['Sprzedaż', 'Sprzedaż według klientów', 'Kto ile kupił', {rows: ['klient'], measures: ['netto', 'dokumenty', 'zysk', 'marza'], chart: 'hbar'}],
  ['Sprzedaż', 'Sprzedaż według grup', 'Które działy robią obrót', {rows: ['grupa'], measures: ['netto', 'ilosc', 'zysk', 'marza'], chart: 'doughnut'}],
  ['Sprzedaż', 'Sprzedaż dzień po dniu', 'Obrót, dokumenty i średni koszyk', {rows: ['dzien'], measures: ['netto', 'brutto', 'dokumenty', 'srednia', 'zysk'], chart: 'bar'}],
  ['Sprzedaż', 'Sprzedaż miesiąc po miesiącu', 'Ostatnie 12 miesięcy', {rows: ['miesiac'], measures: ['netto', 'brutto', 'dokumenty', 'zysk', 'marza'], chart: 'bar'}, 'y1'],
  ['Sprzedaż', 'Rejestr dokumentów sprzedaży', 'Każdy paragon, faktura i WZ', {rows: ['dzien', 'dokument', 'klient'], measures: ['netto', 'brutto', 'zysk'], limit: 5000}],
  ['Sprzedaż', 'Paragony, faktury, WZ', 'Sprzedaż według rodzaju dokumentu', {rows: ['typ'], measures: ['netto', 'brutto', 'dokumenty', 'srednia'], chart: 'doughnut'}],
  ['Sprzedaż', 'Sprzedawcy miesiąc po miesiącu', 'Ostatnie 12 miesięcy', {rows: ['sprzedawca'], measures: ['netto'], across: 'miesiac'}, 'y1'],
  ['Sprzedaż', 'Grupy rok do roku', 'Co urosło, a co spadło wobec poprzedniego roku', {rows: ['grupa'], measures: ['netto'], compare: 'year', chart: 'hbar'}],
  ['Zysk', 'Zysk na towarach', 'Na czym zostaje najwięcej', {rows: ['towar'], measures: ['zysk', 'marza', 'netto', 'koszt'], chart: 'hbar'}],
  ['Zysk', 'Zysk na dokumentach', 'Najlepsze i najsłabsze transakcje', {rows: ['dokument', 'dzien', 'klient'], measures: ['zysk', 'marza', 'netto']}],
  ['Zysk', 'Zysk na klientach', 'Kto naprawdę się opłaca', {rows: ['klient'], measures: ['zysk', 'marza', 'netto'], chart: 'hbar'}],
  ['Zysk', 'Sprzedane poniżej kosztu', 'Towar i dokument, na którym straciliśmy', {rows: ['towar', 'dokument', 'dzien'], measures: ['zysk', 'netto', 'koszt'], below_cost: true, ascending: true}],
  ['Zysk', 'Udzielone rabaty', 'Na jakich towarach i ile', {rows: ['towar'], measures: ['rabat', 'netto', 'marza'], minimum: '0.01', chart: 'hbar'}],
  ['Zakupy', 'Zakupy według towarów', 'Co i za ile kupiliśmy', {source: 'zakupy', rows: ['towar'], measures: ['netto', 'ilosc', 'dokumenty'], chart: 'hbar'}],
  ['Zakupy', 'Zakupy według dostawców', 'U kogo zostawiamy pieniądze', {source: 'zakupy', rows: ['klient'], measures: ['netto', 'brutto', 'dokumenty'], chart: 'hbar'}],
  ['Zakupy', 'Rejestr dokumentów zakupu', 'Faktury zakupu i przyjęcia PZ', {source: 'zakupy', rows: ['dzien', 'dokument', 'klient'], measures: ['netto', 'brutto'], limit: 5000}],
  ['Zakupy', 'Dostawcy miesiąc po miesiącu', 'Ostatnie 12 miesięcy', {source: 'zakupy', rows: ['klient'], measures: ['netto'], across: 'miesiac'}, 'y1'],
  ['Zakupy', 'Co kupujemy u dostawcy', 'Dostawca i jego towary', {source: 'zakupy', rows: ['klient', 'towar'], measures: ['netto', 'ilosc'], limit: 5000}],
  ['Klienci', 'Co kupuje klient', 'Klient i jego towary', {rows: ['klient', 'towar'], measures: ['netto', 'ilosc', 'zysk'], limit: 5000}],
  ['Klienci', 'Klienci miesiąc po miesiącu', 'Ostatnie 12 miesięcy', {rows: ['klient'], measures: ['netto'], across: 'miesiac'}, 'y1'],
  ['Klienci', 'Klienci rok do roku', 'Kto kupuje więcej, a kto mniej', {rows: ['klient'], measures: ['netto'], compare: 'year', chart: 'hbar'}, 'y1'],
].map(([kind, name, help, spec, period]) => ({kind, name, help, period, spec: {source: 'sprzedaz', limit: 500, ...spec, name}}));
const KIND_LOOK = {Sprzedaż: ['Sprzedaż', 'trend'], Zysk: ['Finanse', 'percent'], Zakupy: ['Towary', 'truck'], Klienci: ['Klienci', 'users']};

function openPresets() {
  const view = $('#view');
  view.replaceChildren();
  for (const [kind, [section, symbol]] of Object.entries(KIND_LOOK)) {
    const list = el('div', 'todos');
    PRESETS.forEach((p, i) => {
      if (p.kind !== kind) return;
      const a = el('a', 'todo'), who = el('span', 'who', p.name);
      a.href = '#gotowe-' + i; a.dataset.section = section;
      who.prepend(icon(symbol));
      a.append(who, el('span', '', p.help));
      list.append(a);
    });
    view.append(el('h2', '', kind), list);
  }
}

async function openPreset(index) {
  const bar = el('div', 'tools'), back = el('a', 'button', 'Wszystkie zestawienia'), edit = el('button', '', 'Dostosuj i zapisz jako swój'), result = el('div');
  back.href = '#gotowe';
  edit.onclick = () => { draft = structuredClone(PRESETS[index].spec); location.hash = 'builder'; };
  bar.append(back, edit);
  $('#view').replaceChildren(bar, result);
  await fillReport(result, PRESETS[index].spec);
}
