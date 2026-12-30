// Terminlisten und Kalender
import { getLang, t } from './i18n.js';
import { api, btn, cals, field, guard, h, icon, iconBtn, isOn, select, setTool, tint, toast, tool, TOOLS } from './basis.js';
import { calColor, create, formDialog, openEditor, route, titleOf, toolHead, viewSwitch } from './app.js';

// ------------------------------------------------------------ Datum und Uhrzeit, immer Ortszeit
const two = n => String(n).padStart(2, '0');
const iso = d => `${d.getFullYear()}-${two(d.getMonth() + 1)}-${two(d.getDate())}`;
const clock = d => `${two(d.getHours())}:${two(d.getMinutes())}`;
const parse = s => new Date(s.length === 10 ? s + 'T00:00' : s);
const shift = (day, n) => { const d = parse(day); d.setDate(d.getDate() + n); return iso(d); };
const monday = day => shift(day, -((parse(day).getDay() + 6) % 7));
const fmt = (day, opts) => parse(day).toLocaleDateString(getLang(), opts);
export const today = () => iso(new Date());
export const nowText = () => `${today()}T${clock(new Date())}`;
const timeOf = s => parse(s).toLocaleTimeString(getLang(), { hour: '2-digit', minute: '2-digit' });
// Letzter Tag eines Termins; endet er um Mitternacht, zählt der Tag davor
const lastDay = e => e.till > e.at && e.till.endsWith('T00:00') ? shift(e.till.slice(0, 10), -1) : e.till.slice(0, 10);
function dayName(day) {
  const now = today();
  return day === now ? t('Heute') : day === shift(now, 1) ? t('Morgen') : fmt(day, { weekday: 'short', day: '2-digit', month: '2-digit', ...(day.slice(0, 4) !== now.slice(0, 4) && { year: 'numeric' }) });
}
const span = e => e.all_day ? t('Ganztägig') : e.at === e.till ? timeOf(e.at) : `${timeOf(e.at)} – ${timeOf(e.till)}`;
export function whenText(e) {
  const a = e.at.slice(0, 10), b = lastDay(e);
  if (a !== b) return `${dayName(a)}${e.all_day ? '' : ' ' + timeOf(e.at)} – ${dayName(b)}${e.all_day ? '' : ' ' + timeOf(e.till)}`;
  return e.all_day ? dayName(a) : `${dayName(a)} ${span(e)}`;
}
// Kalenderwoche nach ISO: die Woche gehört zu dem Jahr, in dem ihr Donnerstag liegt
function week(day) { const d = parse(shift(monday(day), 3)), first = parse(shift(monday(d.getFullYear() + '-01-04'), 3)); return 1 + Math.round((d - first) / 6048e5); }
const FREQ = { tag: ['Jeden Tag', 'Alle {0} Tage'], woche: ['Jede Woche', 'Alle {0} Wochen'], monat: ['Jeden Monat', 'Alle {0} Monate'], jahr: ['Jedes Jahr', 'Alle {0} Jahre'] };
const repeatText = e => e.freq && (e.every > 1 ? t(FREQ[e.freq][1], e.every) : t(FREQ[e.freq][0]));

// ------------------------------------------------------------ Bausteine
const open = e => guard(async () => openEditor(await api('/notes/' + e.id)))();
function row(e) {
  return h('li', { class: 'event', style: { '--c': calColor(e) } }, h('span', { class: 'time' }, e.at.slice(0, 10) === lastDay(e) ? span(e) : whenText(e)), h('button', { type: 'button', class: 'row-open', onclick: () => open(e) }, titleOf(e)),
    (e.freq || e.series) && h('span', { class: 'muted small', title: repeatText(e) || t('Serie im verbundenen Kalender') }, icon('immer')), h('small', null, [e.place, cals.find(c => c.id === e.calendar)?.name].filter(Boolean).join(' · ')));
}
function agenda(events, from) {
  const days = new Map();
  for (const e of events) { const d = e.at.slice(0, 10) < from ? from : e.at.slice(0, 10); days.set(d, [...(days.get(d) || []), e]); }
  return [...days].sort(([a], [b]) => a.localeCompare(b)).map(([d, l]) => [h('h2', { class: 'section' }, dayName(d)), h('ul', { class: 'lines' }, l.map(row))]);
}
// Schalter, um einzelne Kalender auszublenden
function filters(id, shown) {
  const hidden = tool(id).hidden;
  return shown.length > 1 && h('div', { class: 'chips' }, shown.map(c => h('button', { type: 'button', class: 'chip', style: { '--c': c.color }, 'aria-pressed': String(!hidden.includes(c.id)), onclick: () => { setTool(id, 'hidden', hidden.includes(c.id) ? hidden.filter(x => x !== c.id) : [...hidden, c.id]); route(); } }, h('span', { class: 'dot' }), c.name)));
}
const empty = id => h('div', { class: 'empty' }, h('p', null, t(TOOLS[id].empty)));

// ------------------------------------------------------------ Terminlisten
export async function listsPage(arg) {
  const id = 'termine', set = tool(id), now = today(), daily = set.span === 'tag', weekly = set.span === 'woche', part = daily || weekly, day = /^\d{4}-\d\d-\d\d$/.test(arg) && !isNaN(parse(arg)) ? arg : now, past = !part && arg === 'vergangen';
  const from = weekly ? monday(day) : day, to = shift(from, weekly ? 7 : 1); // gezeigter Zeitraum bei „Täglich“ und „Wöchentlich“
  const load = (from, to) => api(`/events?tool=termine&start=${from}&end=${to}`), shown = l => l.filter(e => !set.hidden.includes(e.calendar)), go = d => { location.hash = '#/termine' + (d === now ? '' : '/' + d); };
  const all = await (part ? load(from, to) : past ? load(shift(now, -365), now) : load(now, shift(now, 366))), mine = cals.filter(c => c.tool === id || set.hidden.includes(c.id) || all.some(e => e.calendar === c.id));
  let events = shown(all);
  if (past) events = events.filter(e => lastDay(e) < now).reverse();
  else if (!part) { const seen = new Set(); events = events.filter(e => !((e.freq || e.series) && seen.has(e.id)) && seen.add(e.id)); } // von Wiederholungen nur die nächste
  const nothing = daily ? t('An diesem Tag steht nichts an.') : weekly ? t('In dieser Woche steht nichts an.') : past ? t('Keine vergangenen Termine.') : t('Keine kommenden Termine.');
  const step = weekly ? 7 : 1, fresh = weekly && now >= from && now < to ? now : weekly ? from : day; // Vorschlag für neue Termine
  const heading = weekly ? `${fmt(from, { day: 'numeric', month: 'short' })} – ${fmt(shift(to, -1), { day: 'numeric', month: 'short', year: 'numeric' })} · ${t('KW {0}', week(from))}` : fmt(day, { weekday: 'long', day: 'numeric', month: 'long', ...(day.slice(0, 4) !== now.slice(0, 4) && { year: 'numeric' }) });
  const switcher = part
    ? h('div', { class: 'cal-nav' }, iconBtn('links', t('Zurück'), () => go(shift(day, -step))), iconBtn('rechts', t('Weiter'), () => go(shift(day, step))), btn(t('Heute'), () => go(now), 'small'), h('h2', null, heading))
    : h('div', { class: 'segment' }, [['#/termine', t('Kommende'), !past], ['#/termine/vergangen', t('Vergangene'), past]].map(([href, l, on]) => h('button', { type: 'button', 'aria-pressed': String(on), onclick: () => { location.hash = href; } }, l)));
  // Beim Wechsel des Zeitraums geht es immer bei heute los
  const spans = h('div', { class: 'segment' }, [['tag', t('Täglich')], ['woche', t('Wöchentlich')], ['alle', t('Alle Termine')]].map(([v, l]) => h('button', { type: 'button', 'aria-pressed': String(v === (part ? set.span : 'alle')), onclick: () => { setTool(id, 'span', v); if (arg) go(now); else route(); } }, l)));
  const columns = () => h('div', { class: 'columns' }, mine.filter(c => !set.hidden.includes(c.id)).map(c => { const l = events.filter(e => e.calendar === c.id); return h('section', { class: 'tile' }, h('header', null, h('h2', null, h('span', { class: 'dot', style: { '--c': c.color } }), c.name), c.tool === id && !c.readonly && iconBtn('plus', t('Neuer Termin'), () => create(id, { calendar: c.id, ...(part && { day: fresh }) }))), l.length ? h('ul', { class: 'lines' }, l.map(e => h('li', { class: 'event', style: { '--c': c.color } }, h('button', { type: 'button', class: 'row-open', onclick: () => open(e) }, titleOf(e)), (e.freq || e.series) && h('span', { class: 'muted', title: repeatText(e) || t('Serie im verbundenen Kalender') }, icon('immer')), h('small', null, daily && lastDay(e) === e.at.slice(0, 10) ? span(e) : whenText(e))))) : h('p', { class: 'muted' }, nothing)); }));
  const byDay = () => daily ? h('ul', { class: 'lines' }, events.map(row)) : past ? h('ul', { class: 'lines' }, events.map(e => h('li', { class: 'event', style: { '--c': calColor(e) } }, h('span', { class: 'time' }, whenText(e)), h('button', { type: 'button', class: 'row-open', onclick: () => open(e) }, titleOf(e)), h('small', null, cals.find(c => c.id === e.calendar)?.name)))) : agenda(events, weekly ? from : now);
  // Ist der Zeitraum leer, führt ein Knopf zum nächsten Termin
  const next = part && !events.length && shown(await load(to, shift(to, 366))).find(e => e.at.slice(0, 10) >= to), nextDay = next && next.at.slice(0, 10);
  const jump = next && h('div', { class: 'next-day' }, btn(t('Nächster Termin: {0}', `${dayName(nextDay)} · ${titleOf(next)}`), () => go(nextDay), '', 'rechts'));
  const head = toolHead(id); if (part) head.querySelector('.create').replaceChildren(btn(t('Neuer Termin'), () => create(id, { day: fresh }), 'primary', 'plus'));
  return h('div', { style: tint(set.color) }, head, h('div', { class: 'info-line' }, switcher, h('div', { class: 'switches' }, spans, viewSwitch(set.view, TOOLS[id].views, v => setTool(id, 'view', v)))), filters(id, mine),
    set.view === 'spalten' ? columns() : events.length ? byDay() : h('div', { class: 'empty' }, h('p', null, nothing)), jump);
}

// ------------------------------------------------------------ Kalender
export async function calendarPage(arg) {
  const id = 'kalender', set = tool(id), day = /^\d{4}-\d\d-\d\d$/.test(arg) && !isNaN(parse(arg)) ? arg : today(), first = day.slice(0, 8) + '01';
  const month = n => { const d = parse(first); d.setMonth(d.getMonth() + n); return iso(d); };
  const [from, to] = set.view === 'monat' ? [monday(first), shift(monday(shift(month(1), -1)), 7)] : set.view === 'woche' ? [monday(day), shift(monday(day), 7)] : [day, shift(day, 60)];
  const mine = cals.filter(c => c.tool === id || (set.lists && isOn('termine'))), events = (await api(`/events?start=${from}&end=${to}`)).filter(e => mine.some(c => c.id === e.calendar) && !set.hidden.includes(e.calendar));
  const step = n => set.view === 'monat' ? month(n) : shift(day, n * (set.view === 'woche' ? 7 : 60)), go = d => { location.hash = '#/kalender/' + d; };
  const title = set.view === 'monat' ? fmt(first, { month: 'long', year: 'numeric' }) : set.view === 'woche' ? `${fmt(from, { day: 'numeric', month: 'short' })} – ${fmt(shift(to, -1), { day: 'numeric', month: 'short', year: 'numeric' })} · ${t('KW {0}', week(day))}` : t('Ab {0}', fmt(day, { day: 'numeric', month: 'long', year: 'numeric' }));
  const nav = h('div', { class: 'cal-nav' }, iconBtn('links', t('Zurück'), () => go(step(-1))), iconBtn('rechts', t('Weiter'), () => go(step(1))), btn(t('Heute'), () => go(today()), 'small'), h('h2', null, title));
  const on = d => events.filter(e => e.at.slice(0, 10) <= d && lastDay(e) >= d);
  const body = set.view === 'monat' ? monthView(from, to, first, day, on, go) : set.view === 'woche' ? weekView(from, on, go) : events.length ? agenda(events, from) : empty(id);
  const head = toolHead(id); head.querySelector('.create').replaceChildren(btn(t('Neuer Termin'), () => create(id, { day }), 'primary', 'plus'));
  return h('div', { style: tint(set.color) }, head, h('div', { class: 'info-line' }, nav, viewSwitch(set.view, TOOLS[id].views, v => setTool(id, 'view', v))), filters(id, mine), body);
}
const chip = (e, d) => h('button', { type: 'button', class: 'ev' + (e.all_day || e.at.slice(0, 10) !== lastDay(e) ? ' full' : ''), style: { ...tint(calColor(e)), '--c': calColor(e) }, title: `${titleOf(e)} · ${whenText(e)}`, onclick: x => { x.stopPropagation(); open(e); } }, !e.all_day && e.at.slice(0, 10) === d && h('time', null, timeOf(e.at)), ' ', titleOf(e));
const range = (from, n) => Array.from({ length: n }, (_, i) => shift(from, i));
function monthView(from, to, first, day, on, go) {
  const days = range(from, Math.round((parse(to) - parse(from)) / 864e5)), now = today(), list = on(day);
  return [h('div', { class: 'month' }, days.slice(0, 7).map(d => h('div', { class: 'wd' }, fmt(d, { weekday: 'short' }))), days.map(d => {
    const l = on(d), more = l.length - 3;
    return h('div', { class: 'day' + (d.slice(0, 7) !== first.slice(0, 7) ? ' other' : '') + (d === now ? ' now' : '') + (d === day ? ' sel' : ''), onclick: () => go(d), ondblclick: () => create('kalender', { day: d }) },
      h('button', { type: 'button', class: 'num', 'aria-label': fmt(d, { day: 'numeric', month: 'long' }) + (l.length ? ', ' + l.length : ''), 'aria-current': d === now ? 'date' : null }, +d.slice(8)), l.slice(0, more === 1 ? 4 : 3).map(e => chip(e, d)), more > 1 && h('span', { class: 'more' }, t('+{0} weitere', more)),
      h('span', { class: 'dots' }, l.slice(0, 4).map(e => h('i', { style: { '--c': calColor(e) } }))));
  })), h('div', { class: 'section-row' }, h('h2', { class: 'section' }, fmt(day, { weekday: 'long', day: 'numeric', month: 'long' })), btn(t('Neuer Termin'), () => create('kalender', { day }), 'ghost small', 'plus')),
  list.length ? h('ul', { class: 'lines' }, list.map(row)) : h('p', { class: 'muted' }, t('An diesem Tag steht nichts an.'))];
}
function weekView(from, on, go) {
  const now = today();
  return h('div', { class: 'week' }, range(from, 7).map(d => h('section', { class: d === now ? 'now' : '' }, h('header', null, h('h3', null, fmt(d, { weekday: 'short', day: '2-digit', month: '2-digit' })), iconBtn('plus', t('Neuer Termin'), () => create('kalender', { day: d }))), on(d).map(e => chip(e, d)))));
}

// ------------------------------------------------------------ Termin bearbeiten
export function eventDialog(n) {
  const soon = new Date(); soon.setHours(soon.getHours() + 1, 0, 0, 0); if (n.day) { const d = parse(n.day); soon.setFullYear(d.getFullYear(), d.getMonth(), d.getDate()); }
  if (!n.id) n = { title: '', body: '', place: '', all_day: false, freq: '', every: 1, until: null, starts: `${iso(soon)}T${clock(soon)}`, ends: null, calendar: null, ...n };
  const kind = n.id ? cals.find(c => c.id === n.calendar)?.tool || 'kalender' : n.tool, locked = !!cals.find(c => c.id === n.calendar)?.readonly, choose = cals.filter(c => c.tool === kind && (!c.readonly || c.id === n.calendar)); n.calendar ??= choose[0].id;
  if (!n.ends) { const d = parse(n.starts); if (!n.all_day) d.setHours(d.getHours() + 1); n.ends = n.all_day ? iso(d) : `${iso(d)}T${clock(d)}`; }
  const title = h('input', { required: true, maxLength: 300, value: n.title }), cal = select(choose.map(c => [c.id, c.name]), n.calendar, () => draw(), kind === 'termine' ? t('Terminliste') : t('Kalender'));
  const all = h('input', { type: 'checkbox', checked: n.all_day, onchange: () => draw() });
  const input = (type, value, label) => h('input', { type, required: true, value, 'aria-label': label });
  const d1 = input('date', n.starts.slice(0, 10), t('Beginn')), t1 = input('time', n.starts.slice(11) || '09:00', t('Uhrzeit')), d2 = input('date', n.ends.slice(0, 10), t('Ende')), t2 = input('time', n.ends.slice(11) || '10:00', t('Uhrzeit'));
  // Verschiebt sich der Beginn, wandert das Ende mit
  let before = parse(`${d1.value}T${t1.value}`);
  d1.onchange = t1.onchange = () => { const a = parse(`${d1.value}T${t1.value}`), b = parse(`${d2.value}T${t2.value}`); if (isNaN(a) || isNaN(b)) return; b.setTime(b.getTime() + (a - before)); d2.value = iso(b); t2.value = clock(b); before = a; };
  const freq = select([['', t('Nie')], ['tag', t('Tage')], ['woche', t('Wochen')], ['monat', t('Monate')], ['jahr', t('Jahre')]].map(([v, l]) => [v, v ? t(FREQ[v][0]) : t('Einmalig')]), n.freq, () => draw(), t('Wiederholung'));
  const every = h('input', { type: 'number', min: 1, max: 99, required: true, value: String(n.every) }), until = h('input', { type: 'date', value: n.until || '' }), place = h('input', { maxLength: 300, value: n.place }), text = h('textarea', { rows: 3 }); text.value = n.body;
  const units = { tag: t('Tage'), woche: t('Wochen'), monat: t('Monate'), jahr: t('Jahre') }, unit = h('span', null), more = h('div', { class: 'pair' }, h('label', { class: 'field' }, h('span', null, t('Alle')), h('span', { class: 'with-unit' }, every, unit)), field(t('Endet am (freiwillig)'), until));
  const note = h('p', { class: 'muted small' }, t('Änderungen gelten für alle Wiederholungen.'));
  const google = h('p', { class: 'muted small' }, locked ? t('Dieser Kalender ist hier nur zum Lesen.') : n.series ? t('Diese Serie kommt aus einem verbundenen Kalender. Zeiten und Kalender änderst du dort.') : t('Dieser Termin gehört zu einer Serie aus einem verbundenen Kalender.'));
  function draw() { hint(); t1.hidden = t2.hidden = all.checked; t1.disabled = t2.disabled = all.checked; more.hidden = !freq.value; every.disabled = until.disabled = !freq.value; unit.textContent = units[freq.value] || ''; note.hidden = !(n.id && freq.value); google.hidden = !n.series && !n.single && !locked; if (n.series) [all, d1, t1, d2, t2].forEach(x => { x.disabled = true; }); if (n.series || n.single) cal.disabled = freq.disabled = true; }
  // Das Häkchen wirkt sofort und ohne Speichern: Der Eintrag selbst und ein verbundener Kalender bleiben unverändert
  const mark = n.id && h('label', { class: 'check' }, h('input', { type: 'checkbox', checked: n.listed, onchange: guard(async e => { const on = e.target.checked; try { await api(`/notes/${n.id}/listed`, { method: 'PATCH', body: { listed: on } }); toast(t(on ? 'Steht jetzt auch unter Termine' : 'Steht nicht mehr unter Termine')); route(); } catch (x) { e.target.checked = !on; throw x; } }) }), t('Auch unter Termine zeigen')), always = h('p', { class: 'muted small' }, t('Alles aus diesem Kalender steht immer auch unter Termine.'));
  const also = !n.archived && isOn('termine') && (kind === 'kalender' ? h('div', { class: 'also' }, mark, always) : !!n.id && h('p', { class: 'also muted small' }, t('Gehört zu einer Terminliste und steht deshalb schon unter Termine.')));
  function hint() { const all = !!cals.find(c => c.id === +cal.value)?.listed; always.hidden = !all; if (mark) mark.hidden = all; if (also && kind === 'kalender') also.hidden = !all && !mark; }
  draw();
  formDialog(n, n.id ? t('Termin') : t('Neuer Termin'), [field(t('Titel'), title), field(kind === 'termine' ? t('Terminliste') : t('Kalender'), cal), h('label', { class: 'check' }, all, t('Ganztägig')),
    h('div', { class: 'pair' }, h('div', { class: 'field' }, h('span', null, t('Beginn')), h('span', { class: 'when' }, d1, t1)), h('div', { class: 'field' }, h('span', null, t('Ende')), h('span', { class: 'when' }, d2, t2))),
    !n.series && !n.single && field(t('Wiederholung'), freq), more, note, google, field(t('Ort'), place), field(t('Beschreibung'), text)],
  () => { const at = (d, c) => all.checked ? d.value : `${d.value}T${c.value}`; return { title: title.value, body: text.value, place: place.value, calendar: +cal.value, all_day: all.checked, starts: at(d1, t1), ends: at(d2, t2), freq: freq.value, every: +every.value || 1, until: freq.value && until.value || null }; }, locked, also);
}
