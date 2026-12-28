// Wykresy i porównania: serwer daje sumy dzienne z kilku lat, a okres, krok i porównanie liczą się tutaj, od razu po kliknięciu.
const TREND_VALUES = {  // sumy: [netto, zysk, transakcje]
  netto: ['Sprzedaż netto', 'zł', s => s[0]],
  zysk: ['Zysk', 'zł', s => s[1]],
  marza: ['Marża', '%', s => s[0] ? s[1] * 100 / s[0] : null],
  dokumenty: ['Liczba transakcji', '', s => s[2]],
  srednia: ['Średni koszyk', 'zł', s => s[2] ? s[0] / s[2] : null],
};
const TREND_STEPS = {dzien: 'Dniowo', tydzien: 'Tygodniowo', miesiac: 'Miesięcznie'};
// second: drugie zestawienie na tym samym wykresie; period 'same' idzie za okresem pierwszego
const trendState = {view: 'rok', step: 'miesiac', compare: 'rok', measure: 'netto', group: '', running: false, overlay: '',  // overlay: ile lat wstecz nałożyć na oba zestawienia
  second: {measure: 'zysk', group: '', period: 'same'}};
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

// oba zestawienia przesunięte o tyle samo lat; bez okresów sprzed danych i bez powtórzenia linii, która już jest
function trendOverlay(sets, back, first) {
  const key = x => [x.measure, x.group, x.year, x.month].join();
  return !back ? [] : sets.map((x, i) => ({...x, year: x.year - back, slot: i + 2, of: i}))
    .filter(x => x.year >= first && !sets.some(y => key(x) === key(y)));
}

// zmiana ma sens dla tej samej liczby i grupy, udział dla różnych w tej samej jednostce
function trendRelation(a, b) {
  if (a.measure === b.measure && a.group === b.group) return a.measure === 'marza' ? 'points' : 'change';
  const unit = TREND_VALUES[a.measure][1];
  return unit === TREND_VALUES[b.measure][1] && unit !== '%' && 'srednia' !== a.measure && 'srednia' !== b.measure ? 'share' : '';
}
const trendRelate = (kind, a, b) => a == null || b == null ? null : kind === 'points' ? a - b
  : kind === 'share' ? (a ? b * 100 / a : null) : kind === 'change' && b ? (a - b) * 100 / Math.abs(b) : null;

async function openTrends(mine) {
  const view = $('#view'), loaded = new Map();
  const load = async group => {
    const got = await api('/api/days' + (group ? '?group=' + encodeURIComponent(group) : ''));
    loaded.set(group, new Map(got.days.map(([iso, ...v]) => [iso, v])));
    return got;
  };
  view.replaceChildren(waiting());
  let got;
  try { got = await load(''); } catch (e) { if (mine === seq) view.replaceChildren(el('p', 'error', e.message)); return; }
  if (mine !== seq) return;
  if (!got.days.length) return view.replaceChildren(el('p', 'muted', 'Nie ma jeszcze sprzedaży do pokazania.'));
  Object.assign(trendState, JSON.parse(localStorage.getItem('wykres') || '{}'));
  const s = trendState, today = got.today, firstDay = got.days[0][0];
  for (const x of [s, s.second]) if (!got.groups.includes(x.group)) x.group = '';  // grupa mogła zmienić nazwę
  const first = +firstDay.slice(0, 4), nowYear = +today.slice(0, 4), nowMonth = +today.slice(5, 7) - 1;
  let year = nowYear, month = nowMonth, turn = 0;
  const bar = el('div', 'tools trend-bar'), body = el('div');
  view.replaceChildren(bar, body);

  const segments = (label, options, key) => {
    const box = el('div', 'segments');
    box.setAttribute('role', 'group'); box.setAttribute('aria-label', label);
    for (const [value, text] of Object.entries(options)) {
      const b = el('button', '', text);
      b.setAttribute('aria-pressed', s[key] === value);
      b.onclick = () => { s[key] = value; draw(); };
      box.append(b);
    }
    return box;
  };
  const choice = (label, options, target, key) => {
    const box = el('select');
    box.setAttribute('aria-label', label);
    box.append(...options.map(([value, text]) => { const o = el('option', '', text); o.value = value; return o; }));
    box.value = target[key]; box.onchange = () => { target[key] = box.value; draw(); };
    return box;
  };
  const measures = Object.entries(TREND_VALUES).map(([k, v]) => [k, v[0]]), groups = [['', 'Cały sklep'], ...got.groups.map(g => [g, g])];
  const move = by => {
    if (s.view === 'rok') year += by;
    else [year, month] = [year + Math.floor((month + by) / 12), (month + by + 12) % 12];
    draw();
  };

  async function draw() {
    const monthly = s.view === 'miesiac', now = ++turn;
    if (!monthly && s.compare === 'poprzedni') s.compare = 'rok';
    const pair = s.compare === 'drugie';
    const when = (y, m) => (monthly ? `${trendMonth(m)} ${y}` : String(y)) + (trendIso(y, monthly ? m : 0, 8) <= firstDay ? ` (od ${firstDay.slice(8)}.${firstDay.slice(5, 7)})` : '');
    const periods = [['same', 'ten sam okres']];
    for (let y = nowYear; y >= first; y--) {
      if (!monthly) periods.push([String(y), String(y)]);
      else for (let m = y === nowYear ? nowMonth : 11; m >= 0; m--) if (trendIso(y, m, 31) >= firstDay) periods.push([trendIso(y, m, 1).slice(0, 7), when(y, m)]);
    }
    if (!periods.some(([k]) => k === s.second.period)) s.second.period = 'same';
    const years = [['', 'bez innego roku']];
    for (let back = 1; year - back >= first; back++) years.push([String(back), when(year - back, month)]);
    if (!years.some(([k]) => k === s.overlay)) s.overlay = '';
    localStorage.setItem('wykres', JSON.stringify(s));

    const focus = [...bar.querySelectorAll('button, select, input')].indexOf(document.activeElement);
    const back = el('button', '', '‹'), next = el('button', '', '›'), period = el('b', 'trend-period', monthly ? `${trendMonth(month)} ${year}` : String(year));
    back.setAttribute('aria-label', monthly ? 'Poprzedni miesiąc' : 'Poprzedni rok'); next.setAttribute('aria-label', monthly ? 'Następny miesiąc' : 'Następny rok');
    back.disabled = trendIso(year, monthly ? month : 0, 1) <= firstDay; next.disabled = year === nowYear && (!monthly || month === nowMonth);
    back.onclick = () => move(-1); next.onclick = () => move(1);
    const run = el('label', 'trend-run'), box = el('input'), add = el('button', pair ? '' : 'main', pair ? 'Usuń drugie' : 'Dodaj drugie zestawienie');
    box.type = 'checkbox'; box.checked = s.running; box.onchange = () => { s.running = box.checked; draw(); };
    run.append(box, 'Narastająco');
    add.onclick = () => { s.compare = pair ? 'rok' : 'drugie'; draw(); };
    bar.replaceChildren(segments('Zakres', {miesiac: 'Miesiąc', rok: 'Rok'}, 'view'), back, period, next,
      ...(monthly ? [] : [segments('Krok', TREND_STEPS, 'step')]), run, el('i', 'break'),
      ...(pair ? [el('span', 'trend-dot one', 'Pierwsze')] : []), choice('Co pokazać', measures, s, 'measure'), choice('Grupa towarów', groups, s, 'group'),
      ...(pair ? [el('i', 'break'), el('span', 'trend-dot two', 'Drugie'), choice('Drugie: co pokazać', measures, s.second, 'measure'),
        choice('Drugie: grupa towarów', groups, s.second, 'group'), choice('Drugie: okres', periods, s.second, 'period'), el('i', 'break'), el('span', 'trend-dot old', 'Nałóż'),
        choice('Nałóż inny rok na oba zestawienia', years, s, 'overlay')]
        : [choice('Porównaj z', [...(monthly ? [['poprzedni', 'wobec poprzedniego miesiąca']] : []), ['rok', monthly ? 'wobec tego miesiąca rok temu' : 'wobec poprzedniego roku'],
          ['lata', 'wobec wszystkich lat'], ['', 'bez porównania']], s, 'compare')]), add);
    if (focus >= 0) bar.querySelectorAll('button, select, input')[focus]?.focus();

    const one = {measure: s.measure, group: s.group, year, month};
    const [y2, m2] = s.second.period === 'same' ? [year, month] : [+s.second.period.slice(0, 4), monthly ? s.second.period.slice(5) - 1 : month];
    const two = pair ? [one, {...s.second, year: y2, month: m2}] : [], over = trendOverlay(two, +s.overlay, first);
    const sets = pair ? [...two, ...over] : [one, ...trendOthers(s, year, month, first).map(([y, m]) => ({...one, year: y, month: m}))];
    const missing = [...new Set(sets.map(x => x.group))].filter(g => !loaded.has(g));
    if (missing.length) {
      body.replaceChildren(waiting());
      try { await Promise.all(missing.map(load)); } catch (e) { if (now === turn && mine === seq) body.replaceChildren(el('p', 'error', e.message)); return; }
      if (now !== turn || mine !== seq) return;  // w międzyczasie kliknięto coś innego
    }

    const unitOf = x => TREND_VALUES[x.measure][1], valueOf = (x, sums) => sums && TREND_VALUES[x.measure][2](sums);
    const name = x => pair ? [TREND_VALUES[x.measure][0], ...(x.group ? [x.group] : []), when(x.year, x.month)].join(', ') : when(x.year, x.month);
    // gdy któryś okres jeszcze trwa, sumy u góry liczą wszędzie te same dni
    const open = sets.some(x => x.year === nowYear && (!monthly || x.month === nowMonth)), day = +today.slice(8);
    const cut = open ? trendSlot(s.view, 'dzien', nowMonth, day) : 999;
    const until = open && cut > 0 ? ` (1${monthly ? '' : ' stycznia'}–${monthly ? day : new Date(2024, nowMonth, day).toLocaleDateString('pl-PL', {day: 'numeric', month: 'long'})})` : '';
    const line = (x, limit) => trendLine(loaded.get(x.group), today, s, x.year, x.month, limit);
    const totals = sets.map(x => valueOf(x, line(x, cut).total) ?? 0), [a, b] = totals, relation = sets[1] ? trendRelation(...sets) : '';
    const rounded = (v, unit) => unit === 'zł' && Math.abs(v) >= 1000 ? fmt(Math.round(v)) + ' zł' : fmt(v, unit);
    const values = sets.map(x => line(x).sums.map(z => { const v = valueOf(x, z); return v == null ? null : Math.round(v * 100) / 100; }));
    const length = values.reduce((n, v) => Math.max(n, v.findLastIndex(x => x != null) + 1), 0), labels = trendLabels(s).slice(0, length);

    const card = el('div', 'hero trend'), chartBox = el('div', 'chart');
    card.append(el('span', '', (pair ? name(one) : [TREND_VALUES[s.measure][0], ...(s.group ? [s.group] : []), when(year, month)].join(', ')) + until), el('b', '', rounded(a, unitOf(one))));
    if (relation === 'change' && b) card.append(deltaOf({delta: trendRelate('change', a, b), good: 'up'}));
    if (sets[1]) card.append(el('small', '', `${name(sets[1])}${open ? ', te same dni' : ''}: ${rounded(b, unitOf(sets[1]))}`
      + (relation === 'share' && a ? `. To ${fmt(trendRelate('share', a, b), '%')} pierwszego zestawienia.` : '')));
    over.forEach((x, i) => {
      const now = totals[x.of], old = totals[two.length + i], points = x.measure === 'marza', diff = trendRelate(points ? 'points' : 'change', now, old);
      card.append(el('small', '', `${name(x)}${open ? ', te same dni' : ''}: ${rounded(old, unitOf(x))}`
        + (diff == null ? '' : ` (${monthly ? when(two[x.of].year, two[x.of].month) + ':' : 'w ' + two[x.of].year} o ${points ? Math.abs(diff).toFixed(1).replace('.', ',') + ' pkt proc.' : fmt(Math.abs(diff), '%')} ${diff < 0 ? 'mniej' : 'więcej'})`)));
    });
    card.append(chartBox);
    // inna jednostka albo dużo mniejsze liczby: bez własnej skali druga linia leżałaby na zerze
    const top = v => Math.max(0, ...v.map(x => Math.abs(x ?? 0))), high = pair ? [0, 1].map(n => Math.max(...sets.map((x, i) => (x.of ?? i) === n ? top(values[i]) : 0))) : [1, 1];
    const right = pair && (unitOf(sets[0]) !== unitOf(sets[1]) || Math.max(...high) > 8 * Math.min(...high));
    if (right) card.append(el('small', '', 'Drugie zestawienie ma własną skalę po prawej. Porównuj kształt linii, nie ich wysokość.'));
    if (!monthly) card.append(el('small', '', 'Kliknij wykres, żeby zobaczyć dni wybranego miesiąca.'));
    charts.forEach(c => c.destroy()); charts = [];

    const running = open && s.step !== 'dzien' && !monthly ? trendSlot(s.view, s.step, nowMonth, day) : -1;
    const samePeriod = sets[1] && sets[1].year === year && sets[1].month === month;
    const data = {
      columns: [{label: monthly ? 'Dzień' : {dzien: 'Dzień', tydzien: 'Tydzień', miesiac: 'Miesiąc'}[s.step], unit: null},
        ...sets.map(x => ({label: name(x), unit: unitOf(x)})),
        ...(relation ? [{label: relation === 'share' ? 'Drugie jako % pierwszego' : `${relation === 'points' ? 'Różnica w punktach' : 'Zmiana'} wobec: ${name(sets[1])}`, unit: '%'}] : []),
        ...over.map(x => ({label: `${x.measure === 'marza' ? 'Różnica w punktach' : 'Zmiana'} wobec: ${name(x)}`, unit: '%'}))],
      rows: labels.map((label, i) => {
        // niepełnego miesiąca nie porównujemy z pełnym
        const ratio = i === running && !samePeriod ? null : trendRelate(relation, values[0][i], values[1]?.[i]);
        return [i === running ? `${label} (trwa)` : label, ...values.map(v => v[i]), ...(relation ? [ratio == null ? null : Math.round(ratio * 10) / 10] : []),
          ...over.map((x, n) => {
            const d = i === running ? null : trendRelate(x.measure === 'marza' ? 'points' : 'change', values[x.of][i], values[two.length + n][i]);
            return d == null ? null : Math.round(d * 10) / 10;
          })];
      }),
    };
    body.replaceChildren(card, tablePanel(sets.slice(0, pair ? 2 : 1).map(x => pair ? name(x) : `${TREND_VALUES[x.measure][0]} ${x.group} ${name(x)}`).join(' i '), data));
    drawChart(chartBox, {kind: right || s.running || monthly || s.step !== 'miesiac' ? 'line' : 'bar', labels, right, pair,
      series: sets.map((x, i) => ({label: name(x), unit: unitOf(x), slot: x.slot ?? i, values: values[i].slice(0, length)})),
      pick: monthly ? null : i => {
        const m = s.step === 'miesiac' ? i : new Date(Date.UTC(2024, 0, 1 + i * (s.step === 'tydzien' ? 7 : 1))).getUTCMonth();
        if (trendIso(year, m, 1) > today) return;
        // drugie zestawienie z innego roku przechodzi na ten sam miesiąc tamtego roku
        if (s.second.period !== 'same') s.second.period = trendIso(+s.second.period.slice(0, 4), m, 1).slice(0, 7);
        month = m; s.view = 'miesiac'; draw();
      }}, '#6f86ff', true);
  }
  draw();
}
