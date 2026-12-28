// Wykresy i porównania: serwer daje sumy dzienne z kilku lat, a okres, krok i porównanie liczą się tutaj, od razu po kliknięciu.
const TREND_VALUES = {  // sumy: [netto, zysk, transakcje]
  netto: ['Sprzedaż netto', 'zł', s => s[0]],
  zysk: ['Zysk', 'zł', s => s[1]],
  marza: ['Marża', '%', s => s[0] ? s[1] * 100 / s[0] : null],
  dokumenty: ['Liczba transakcji', '', s => s[2]],
  srednia: ['Średni koszyk', 'zł', s => s[2] ? s[0] / s[2] : null],
};
const TREND_STEPS = {dzien: 'Dniowo', tydzien: 'Tygodniowo', miesiac: 'Miesięcznie'};
const trendState = {view: 'rok', step: 'miesiac', compare: 'rok', measure: 'netto', running: false};
const trendIso = (y, m, d) => `${y}-${String(m + 1).padStart(2, '0')}-${String(d).padStart(2, '0')}`;
const trendMonth = (m, form = 'long') => new Date(2024, m, 1).toLocaleDateString('pl-PL', {month: form});
// numer dnia liczony jak w roku przestępnym, żeby 1 marca zawsze trafiał na 1 marca
const trendDay = (m, d) => Math.round((Date.UTC(2024, m, d) - Date.UTC(2024, 0, 1)) / 864e5);
const trendSlot = (view, step, m, d) => view === 'miesiac' ? d - 1 : step === 'miesiac' ? m : Math.floor(trendDay(m, d) / (step === 'tydzien' ? 7 : 1));

// jedna linia: sumy w kolejnych słupkach; null = takiego dnia nie ma albo jeszcze nie było
function trendLine(days, today, {view, step, running}, year, month, cut = 999) {
  const sums = Array(view === 'miesiac' ? 31 : step === 'miesiac' ? 12 : step === 'tydzien' ? 53 : 366).fill(null), total = [0, 0, 0];
  for (let m = view === 'miesiac' ? month : 0; m <= (view === 'miesiac' ? month : 11); m++) {
    for (let d = 1; d <= new Date(year, m + 1, 0).getDate(); d++) {
      const iso = trendIso(year, m, d);
      if (iso > today || trendSlot(view, 'dzien', m, d) > cut) continue;
      const at = trendSlot(view, step, m, d), day = days.get(iso) ?? [0, 0, 0];
      sums[at] ??= running ? [...total] : [0, 0, 0];
      day.forEach((v, i) => { sums[at][i] += v; total[i] += v; });
    }
  }
  return {sums, total};
}

function trendLabels({view, step}) {
  const date = i => new Date(Date.UTC(2024, 0, 1 + i)).toLocaleDateString('pl-PL', {day: '2-digit', month: '2-digit', timeZone: 'UTC'});
  if (view === 'miesiac') return Array.from({length: 31}, (_, i) => String(i + 1));
  if (step === 'miesiac') return Array.from({length: 12}, (_, i) => trendMonth(i, 'short'));
  if (step === 'tydzien') return Array.from({length: 53}, (_, i) => `${date(i * 7)}–${date(Math.min(i * 7 + 6, 365))}`);
  return Array.from({length: 366}, (_, i) => date(i));
}

// okresy do porównania, najbliższy pierwszy: [[rok, miesiąc], ...]
function trendOthers({view, compare}, year, month, first) {
  if (!compare) return [];
  if (view === 'miesiac' && compare === 'poprzedni') return month ? [[year, month - 1]] : year > first ? [[year - 1, 11]] : [];
  return Array.from({length: compare === 'lata' ? year - first : Math.min(1, year - first)}, (_, i) => [year - 1 - i, month]);
}

async function openTrends(mine) {
  const view = $('#view');
  view.replaceChildren(waiting());
  let got;
  try { got = await api('/api/days'); } catch (e) { if (mine === seq) view.replaceChildren(el('p', 'error', e.message)); return; }
  if (mine !== seq) return;
  if (!got.days.length) return view.replaceChildren(el('p', 'muted', 'Nie ma jeszcze sprzedaży do pokazania.'));
  Object.assign(trendState, JSON.parse(localStorage.getItem('wykres') || '{}'));
  const days = new Map(got.days.map(([iso, ...v]) => [iso, v])), today = got.today, firstDay = got.days[0][0];
  const first = +firstDay.slice(0, 4), nowYear = +today.slice(0, 4), nowMonth = +today.slice(5, 7) - 1;
  let year = nowYear, month = nowMonth;
  const bar = el('div', 'tools trend-bar'), body = el('div');
  view.replaceChildren(bar, body);

  const segments = (label, options, key) => {
    const box = el('div', 'segments');
    box.setAttribute('role', 'group'); box.setAttribute('aria-label', label);
    for (const [value, text] of Object.entries(options)) {
      const b = el('button', '', text);
      b.setAttribute('aria-pressed', trendState[key] === value);
      b.onclick = () => { trendState[key] = value; draw(); };
      box.append(b);
    }
    return box;
  };
  const choice = (label, options, key) => {
    const s = el('select');
    s.setAttribute('aria-label', label);
    s.append(...Object.entries(options).map(([value, text]) => { const o = el('option', '', text); o.value = value; return o; }));
    s.value = trendState[key]; s.onchange = () => { trendState[key] = s.value; draw(); };
    return s;
  };
  const move = by => {
    if (trendState.view === 'rok') year += by;
    else [year, month] = [year + Math.floor((month + by) / 12), (month + by + 12) % 12];
    draw();
  };

  function draw() {
    const s = trendState, monthly = s.view === 'miesiac';
    if (!monthly && s.compare === 'poprzedni') s.compare = 'rok';
    localStorage.setItem('wykres', JSON.stringify(s));
    const focus = [...bar.querySelectorAll('button, select, input')].indexOf(document.activeElement);
    const name = (y, m) => (monthly ? `${trendMonth(m)} ${y}` : String(y)) + (trendIso(y, monthly ? m : 0, 8) <= firstDay ? ` (od ${firstDay.slice(8)}.${firstDay.slice(5, 7)})` : '');
    const back = el('button', '', '‹'), next = el('button', '', '›'), period = el('b', 'trend-period', monthly ? `${trendMonth(month)} ${year}` : String(year));
    back.setAttribute('aria-label', monthly ? 'Poprzedni miesiąc' : 'Poprzedni rok'); next.setAttribute('aria-label', monthly ? 'Następny miesiąc' : 'Następny rok');
    back.disabled = trendIso(year, monthly ? month : 0, 1) <= firstDay; next.disabled = year === nowYear && (!monthly || month === nowMonth);
    back.onclick = () => move(-1); next.onclick = () => move(1);
    const run = el('label', 'trend-run'), box = el('input');
    box.type = 'checkbox'; box.checked = s.running; box.onchange = () => { s.running = box.checked; draw(); };
    run.append(box, 'Narastająco');
    bar.replaceChildren(segments('Zakres', {miesiac: 'Miesiąc', rok: 'Rok'}, 'view'), back, period, next,
      ...(monthly ? [] : [segments('Krok', TREND_STEPS, 'step')]),
      choice('Co pokazać', Object.fromEntries(Object.entries(TREND_VALUES).map(([k, v]) => [k, v[0]])), 'measure'),
      choice('Porównaj z', {...(monthly ? {poprzedni: 'wobec poprzedniego miesiąca'} : {}), rok: monthly ? 'wobec tego miesiąca rok temu' : 'wobec poprzedniego roku', lata: 'wobec wszystkich lat', '': 'bez porównania'}, 'compare'), run);
    if (focus >= 0) bar.querySelectorAll('button, select, input')[focus]?.focus();

    const [title, unit, value] = TREND_VALUES[s.measure], pick = x => x && value(x);
    // trwający okres porównujemy z tymi samymi dniami wcześniej
    const open = year === nowYear && (!monthly || month === nowMonth), cut = open ? trendSlot(s.view, 'dzien', nowMonth, +today.slice(8)) : 999;
    const others = trendOthers(s, year, month, first), all = [[year, month], ...others];
    const lines = all.map(([y, m]) => trendLine(days, today, s, y, m)), labels = trendLabels(s);
    const until = open && cut > 0 ? `1${monthly ? '' : ' stycznia'}–${+today.slice(8)}${monthly ? '' : ' ' + new Date(2024, nowMonth, 1).toLocaleDateString('pl-PL', {day: 'numeric', month: 'long'}).split(' ')[1]}` : '';
    const now = value(lines[0].total) ?? 0, before = others.length ? value(trendLine(days, today, s, ...others[0], cut).total) : null;
    const rounded = v => unit === 'zł' && Math.abs(v) >= 1000 ? fmt(Math.round(v)) + ' zł' : fmt(v, unit);

    const values = lines.map(l => l.sums.map(x => { const v = pick(x); return v == null ? null : Math.round(v * 100) / 100; }));
    const length = values.reduce((n, v) => Math.max(n, v.findLastIndex(x => x != null) + 1), 0);
    const card = el('div', 'hero trend'), chartBox = el('div', 'chart');
    card.append(el('span', '', `${title}, ${name(year, month)}${until ? ` (${until})` : ''}`), el('b', '', rounded(now)));
    const points = unit === '%';  // marżę porównujemy w punktach, nie w procentach z procentów
    if (before && !points) card.append(deltaOf({delta: (now - before) * 100 / Math.abs(before), good: 'up'}));
    if (before != null) card.append(el('small', '', `${name(...others[0])}${open ? ', te same dni' : ''}: ${rounded(before)}`));
    card.append(chartBox);
    if (!monthly) card.append(el('small', '', 'Kliknij wykres, żeby zobaczyć dni wybranego miesiąca.'));
    charts.forEach(c => c.destroy()); charts = [];
    const running = open && s.step !== 'dzien' && !monthly ? trendSlot(s.view, s.step, nowMonth, +today.slice(8)) : -1;
    const data = {
      columns: [{label: monthly ? 'Dzień' : {dzien: 'Dzień', tydzien: 'Tydzień', miesiac: 'Miesiąc'}[s.step], unit: null},
        ...all.map(o => ({label: name(...o), unit})), ...(others.length ? [{label: `${points ? 'Różnica w punktach' : 'Zmiana'} wobec: ${name(...others[0])}`, unit: '%'}] : [])],
      rows: labels.slice(0, length).map((label, i) => {
        const [a, b] = values.map(v => v[i]);
        return [i === running ? `${label} (trwa)` : label, ...values.map(v => v[i]),
          ...(others.length ? [a == null || !b || i === running ? null : Math.round(points ? (a - b) * 10 : (a - b) * 1000 / Math.abs(b)) / 10] : [])];
      }),
    };
    body.replaceChildren(card, tablePanel(`${title} ${name(year, month)}`, data));
    drawChart(chartBox, {kind: s.running || monthly || s.step !== 'miesiac' ? 'line' : 'bar', unit, labels: labels.slice(0, length),
      series: all.map((o, i) => ({label: name(...o), values: values[i].slice(0, length)})),
      pick: monthly ? null : i => {
        const m = s.step === 'miesiac' ? i : new Date(Date.UTC(2024, 0, 1 + i * (s.step === 'tydzien' ? 7 : 1))).getUTCMonth();
        if (trendIso(year, m, 1) > today) return;
        month = m; s.view = 'miesiac'; draw();
      }}, '#6f86ff', true);
  }
  draw();
}
