// Gemeinsame Helfer: Elemente bauen, Server ansprechen, Einstellungen
import { getLang, setLang, t } from './i18n.js';

const DEFAULTS = { lang: 'auto', theme: 'system', accent: '#f28c1e', view: 'kacheln', cardSize: 280, archiveDays: 30 };
export const COLORS = ['#f28c1e', '#f2c200', '#4caf6e', '#1fa3a3', '#3b8eea', '#8b6be8', '#e0567a', '#9aa5b1'];
export const ERRORS = { netz: 'Der Server antwortet nicht.', eingabe: 'Bitte die Eingaben prüfen.', nicht_angemeldet: 'Bitte neu anmelden.', anmeldung_falsch: 'Name oder Passwort stimmt nicht.',
  zu_viele_versuche: 'Zu viele Versuche. Bitte 10 Minuten warten.', name_vergeben: 'Diesen Namen gibt es schon.', schon_eingerichtet: 'Die Einrichtung ist schon erledigt.', passwort_gleich: 'Bitte ein anderes als das Einmal-Passwort wählen.',
  letzter_admin: 'Ein Admin muss übrig bleiben.', kategorie_vergeben: 'Diese Kategorie gibt es schon.', kategorie_fehlt: 'Die Kategorie gibt es nicht mehr.', notiz_fehlt: 'Die Notiz gibt es nicht mehr.', punkt_fehlt: 'Der Punkt wurde inzwischen geändert.',
  im_archiv: 'Die Notiz liegt inzwischen im Archiv.', nicht_im_archiv: 'Die Notiz liegt nicht mehr im Archiv.', veraltet: 'Die Notiz wurde inzwischen auf einem anderen Gerät geändert.', keine_schreibrechte: 'Keine Schreibrechte.', nur_admin: 'Das darf nur ein Admin.', passwort_aendern: 'Bitte zuerst ein neues Passwort vergeben.',
  link_ungueltig: 'Das ist keine gültige Webadresse.', zeit_ungueltig: 'Bitte Datum und Uhrzeit prüfen. Das Ende darf nicht vor dem Beginn liegen.', kalender_fehlt: 'Diesen Kalender gibt es nicht mehr.', letzter_kalender: 'Der letzte bleibt. Lege zuerst einen neuen an.', zu_gross: 'Das ist zu lang.',
  kalender_nur_lesen: 'Dieser Kalender ist hier nur zum Lesen.', google_serie: 'Diese Serie kommt aus einem verbundenen Kalender. Zeiten und Kalender änderst du dort.', google_datei: 'Das ist keine Schlüsseldatei eines Google-Dienstkontos.',
  google_schluessel: 'Google lehnt den Schlüssel ab. Lade die Schlüsseldatei neu hoch.', google_netz: 'Google ist gerade nicht erreichbar.', google_spaeter: 'Google bittet um eine Pause. Es geht von selbst weiter.', google_api_aus: 'In deinem Google-Projekt ist die „Google Calendar API“ noch nicht aktiviert.',
  google_rechte: 'Der Kalender ist für die Adresse des Dienstkontos nicht ausreichend freigegeben.', google_fehlt: 'Google findet diesen Kalender nicht. Prüfe die Kalender-ID und die Freigabe.', google_abgelehnt: 'Google hat einen Termin nicht angenommen.', google_doppelt: 'Dieser Google-Kalender ist schon verbunden.',
  caldav_adresse: 'Unter dieser Adresse wurde kein Kalenderserver gefunden.', caldav_anmeldung: 'Der Kalenderserver lehnt Benutzername oder Passwort ab.', caldav_netz: 'Der Kalenderserver ist gerade nicht erreichbar.', caldav_rechte: 'Der Kalenderserver erlaubt hier keine Änderungen.',
  abo_adresse: 'Das ist kein gültiger Link zu einem Kalender.', abo_netz: 'Der Anbieter des Kalenders ist gerade nicht erreichbar.', abo_ungueltig: 'Unter diesem Link liegt kein lesbarer Kalender.', abo_doppelt: 'Dieser Kalender ist schon verbunden.',
  caldav_fehlt: 'Diesen Kalender gibt es auf dem Server nicht mehr.', caldav_abgelehnt: 'Der Kalenderserver hat einen Termin nicht angenommen.', caldav_doppelt: 'Dieser Kalender ist schon verbunden.', caldav_anders: 'Dort fehlen Kalender, die hier schon verbunden sind. Trenne zuerst den alten Server.',
  sicherung_ungueltig: 'Das ist keine gültige Sicherung von One Copilot. Es wurde nichts verändert.',
  icon_ungueltig: 'Das ist kein passendes Bild. Möglich sind PNG, JPEG, WebP, GIF und ICO bis 1 MB.', icon_netz: 'Die Icon-Sammlung im Netz ist gerade nicht erreichbar.', yaml_ungueltig: 'Die Datei ist kein lesbares YAML. Es wurde nichts verändert.', yaml_leer: 'In der Datei wurden keine Links gefunden.', yaml_ohne_notizen: 'In der Datei wurden keine Notizen gefunden.',
  update_aus: 'Updates sind hier nicht eingerichtet.', update_keins: 'Es gibt keine neuere Version.', update_ungueltig: 'Das Update-Paket ist nicht von uns unterschrieben oder beschädigt. Es wird nicht installiert.', update_nicht_erreichbar: 'Die Update-Quelle ist nicht erreichbar.', update_image: 'Diese Version braucht ein neues Image. Auf dem Server „docker compose up -d --build“ ausführen.' };
export const PW_RULE = 'Mindestens 8 Zeichen';
export const app = document.getElementById('app'), toasts = document.getElementById('toasts');
export let me = null, prefs = { ...DEFAULTS }, cats = [], cals = [];
export const setMe = x => { me = x; prefs = { ...DEFAULTS, ...(x?.prefs || {}) }; applyPrefs(); };
export const setGroups = o => { cats = o.categories; cals = o.calendars; };
export const catsOf = id => cats.filter(c => c.tool === id);

// Die Tools in der Reihenfolge der Übersicht. views: mögliche Ansichten, die erste gilt am Anfang
export const CARDS = [['kacheln', 'Kacheln'], ['zeilen', 'Liste']];
export const TOOLS = {
  links: { name: 'Links', about: 'Webadressen als kleine Datenbank', kind: 'link', icon: 'link', color: '#3b8eea', add: 'Neuer Link', sort: 'eigene', views: [['icons', 'Kacheln'], ['zeilen', 'Liste'], ['karten', 'Details']], empty: 'Hier sammelst du Webadressen, sortiert nach Kategorie.' },
  listen: { name: 'Listen', about: 'Einkauf, Packliste und alles zum Abhaken', kind: 'liste', icon: 'liste', color: '#1fa3a3', add: 'Neue Liste', views: CARDS, empty: 'Für Einkauf, Packliste und alles zum Abhaken.' },
  todo: { name: 'ToDo', about: 'Aufgaben mit Fälligkeit', kind: 'todo', icon: 'todo', color: '#4caf6e', add: 'Neue ToDo-Liste', views: [['faellig', 'Nach Fälligkeit'], ...CARDS], empty: 'Keine offenen Aufgaben.' },
  termine: { name: 'Termine', about: 'Mehrere Terminlisten nach Themen', icon: 'uhr', color: '#e0567a', add: 'Neuer Termin', views: [['agenda', 'Nach Datum'], ['spalten', 'Nach Terminliste']], empty: 'Keine kommenden Termine.' },
  notizen: { name: 'Notizen', about: 'Freie Texte', kind: 'notiz', icon: 'notiz', color: '#f2c200', add: 'Neue Notiz', views: CARDS, empty: 'Für Gedanken, Maße und freie Texte.' },
  kalender: { name: 'Kalender', about: 'Mehrere Kalender mit Monat und Woche', icon: 'due', color: '#8b6be8', add: 'Neuer Termin', views: [['monat', 'Monat'], ['woche', 'Woche'], ['agenda', 'Liste']], empty: 'Keine kommenden Termine.' },
};
// Ausgeschaltete Module stehen in prefs.off, ihre Daten bleiben unberührt
export const isOn = id => !(prefs.off || []).includes(id);
// Eigene Reihenfolge der Module in prefs.order; was dort fehlt (neue Module), steht am Ende
export const ordered = () => [...new Set([...(prefs.order || []).filter(id => TOOLS[id]), ...Object.keys(TOOLS)])];
export const active = () => ordered().filter(isOn);
export const tool = id => {
  const x = TOOLS[id], set = { color: x.color, sort: x.sort || 'geaendert', hidden: [], closed: [], lists: true, ...prefs.tools?.[id] };
  return { ...set, view: x.views.some(([v]) => v === set.view) ? set.view : x.views[0][0] };
};
export const setTool = (id, key, value) => setPref('tools', { ...prefs.tools, [id]: { ...prefs.tools?.[id], [key]: value } });
export const toolOf = n => n.kind === 'termin' ? cals.find(c => c.id === n.calendar)?.tool || 'kalender' : Object.keys(TOOLS).find(k => TOOLS[k].kind === n.kind);

// ------------------------------------------------------------ Helfer
export function h(tag, props, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (v == null || v === false) continue;
    if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
    else if (k === 'class') el.className = v;
    else if (k === 'style') for (const [a, b] of Object.entries(v)) el.style.setProperty(a, b);
    else if (k === 'selected') el.selected = el.defaultSelected = v;
    else if (k in el && typeof v !== 'string') el[k] = v;
    else el.setAttribute(k, v === true ? '' : v);
  }
  el.append(...kids.flat(3).filter(x => x != null && x !== false));
  return el;
}
export const ICONS = { herz: 'M12 20S4 15 4 9.300A4.300 4.300 0 0 1 12 7a4.300 4.300 0 0 1 8 2.300C20 15 12 20 12 20z', menu: 'M5 6.5h14M5 12h9M5 17.5h14', side: 'M3.500 6h17v12.400h-17zM8.800 6v12.400M5.600 9h1.200M5.600 11.800h1.200', search: 'M17 11a6 6 0 1 1-12 0 6 6 0 0 1 12 0zM15.3 15.3l4.7 4.7', plus: 'M12 5.400v13.200M5.400 12h13.200', close: 'M6.8 6.8l10.4 10.4M17.2 6.8L6.8 17.2',
  all: 'M5.500 9h13v10.500h-13zM7.300 6.300h9.400M9.300 3.800h5.400', notiz: 'M5 4h14v10l-5 6H5zM19 14h-5v6M8.500 8.500h7M8.500 12h4', liste: 'M4 6.500l1.500 1.500L8.500 5M4 15.500L5.500 17l3-3M12 7h8M12 16h8',
  due: 'M4.500 6h15v13.500h-15zM4.500 10.500h15M8.500 3.500V7M15.500 3.500V7', archive: 'M4 5h16v4.500H4zM5.500 9.500V19h13V9.500M10 13h4', pin: 'M9 4h6l-.8 6 3.300 3.500h-11L9.800 10zM12 13.500V20', trash: 'M5 7h14M9.500 7V4.500h5V7M7 7l1 12.500h8L17 7',
  restore: 'M8.500 5L4.500 9l4 4M4.500 9H14a5 5 0 0 1 0 10H9', eye: 'M3 12c5-7.500 13-7.500 18 0-5 7.500-13 7.500-18 0zM12 9.500a2.500 2.500 0 1 0 0 5 2.500 2.500 0 0 0 0-5', swap: 'M5 9h13l-3.500-3.500M19 15H6l3.500 3.500', up: 'M6 14.500l6-6 6 6', down: 'M6 9.500l6 6 6-6',
  link: 'M10.500 7.500l2-2a4.200 4.200 0 0 1 6 6l-2 2M13.500 16.500l-2 2a4.200 4.200 0 0 1-6-6l2-2M9.300 14.700l5.400-5.400', todo: 'M4.500 4.500h15v15h-15zM8 12.200l2.800 2.800L16 9.300', uhr: 'M20 12a8 8 0 1 1-16 0 8 8 0 0 1 16 0zM12 7.200V12l3.200 2.200', stern: 'M12 4l2.400 5.300 5.600.6-4.200 3.900 1.200 5.700-5-2.900-5 2.900 1.200-5.700L4 9.900l5.600-.6z',
  stift: 'M5 19l1-4L15.500 5.500l3 3L9 18zM13.300 7.700l3 3', start: 'M4 11.500L12 4.800l8 6.700M6.300 9.800v9.400h11.400V9.800', regler: 'M4 7.500h8M16.500 7.500H20M4 16.500h3.500M12 16.500h8M12 5.300h4.500v4.400H12zM7.500 14.300H12v4.400H7.500z', links: 'M14.500 6l-6 6 6 6', rechts: 'M9.500 6l6 6-6 6', immer: 'M5 11V8.500h12.500L15 6M19 13v2.500H6.500L9 18',
  korb: 'M3.500 10h17l-2 9h-13zM8 10l3-5.500M16 10l-3-5.500M9.500 13v3M14.500 13v3',
  kacheln: 'M4 4h7v9H4zM14 4h6v5h-6zM14 11.700h6V20h-6zM4 16h7v4H4z', zeilen: 'M4 5h16v5.500H4zM4 13.500h16V19H4z' };
export function icon(name, cls = '') {
  const ns = 'http://www.w3.org/2000/svg', s = document.createElementNS(ns, 'svg'), p = document.createElementNS(ns, 'path');
  s.setAttribute('viewBox', '0 0 24 24'); s.setAttribute('aria-hidden', 'true'); s.setAttribute('class', 'icon ' + cls); p.setAttribute('d', ICONS[name]); s.append(p); return s;
}
export const iconBtn = (name, label, onclick, cls = '') => h('button', { type: 'button', class: 'icon-btn ' + cls, title: label, 'aria-label': label, onclick }, icon(name));
export const btn = (label, onclick, cls = '', ic) => h('button', { type: 'button', class: 'btn ' + cls, onclick }, ic && icon(ic), label);
export const dot = c => h('span', c ? { class: 'dot', style: { '--c': c.color } } : { class: 'dot none' });

// raw: Datei, die unverändert gesendet wird
export async function api(path, { method = 'GET', body, raw } = {}) {
  let r;
  try {
    r = await fetch('/api/v1' + path, { method, headers: { 'x-notiz-copilot': '1', ...(body !== undefined && { 'content-type': 'application/json' }) }, body: raw || (body === undefined ? undefined : JSON.stringify(body)) });
  } catch { throw Object.assign(new Error(t(ERRORS.netz)), { code: 'netz' }); }
  const data = await r.json().catch(() => ({}));
  if (!r.ok) {
    const code = typeof data.detail === 'string' ? data.detail : r.status === 422 ? 'eingabe' : 'netz';
    // Ein offener Editor bleibt stehen, damit kein Text verloren geht
    if (r.status === 401 && me && !document.querySelector('.editor')) dispatchEvent(new Event('abgemeldet'));
    throw Object.assign(new Error(t(ERRORS[code] || ERRORS.netz)), { code });
  }
  return data;
}
export function toast(text, { error = false, action } = {}) {
  const el = h('div', { class: 'toast' + (error ? ' error' : '') }, h('span', null, text), action);
  ([...document.querySelectorAll('dialog[open]')].pop() || document.body).append(toasts);
  toasts.append(el); setTimeout(() => el.remove(), error || action ? 8000 : 3000);
}
export const guard = fn => async (...a) => { try { return await fn(...a); } catch (e) { toast(e.message, { error: true }); } };
export const entries = n => n === 1 ? t('{0} Eintrag', n) : t('{0} Einträge', n);
export const date = s => new Date(s * 1000).toLocaleDateString(getLang(), { day: '2-digit', month: '2-digit', year: 'numeric' });
export const dateTime = s => new Date(s * 1000).toLocaleString(getLang(), { dateStyle: 'short', timeStyle: 'short' });
export const dayNumber = iso => { const [y, m, d] = iso.split('-').map(Number); return Date.UTC(y, m - 1, d) / 864e5; };
export function dueText(iso) {
  const n = new Date(), diff = dayNumber(iso) - Date.UTC(n.getFullYear(), n.getMonth(), n.getDate()) / 864e5;
  const day = new Date(dayNumber(iso) * 864e5).toLocaleDateString(getLang(), { day: '2-digit', month: '2-digit', year: 'numeric', timeZone: 'UTC' });
  return { late: diff < 0, day, text: diff === 0 ? t('Heute') : diff === 1 ? t('Morgen') : diff === -1 ? t('Gestern fällig') : diff < 0 ? t('Fällig seit {0}', day) : day };
}
export function field(label, input, hint) { return h('label', { class: 'field' }, h('span', null, label), input, hint && h('small', { class: 'muted' }, hint)); }
export function select(opts, value, onchange, label) { return h('select', { 'aria-label': label, onchange: e => onchange(e.target.value) }, opts.map(([v, l]) => h('option', { value: String(v), selected: String(v) === String(value) }, l))); }
export function openDialog(d) {
  document.body.append(d); document.body.classList.add('locked'); d.showModal();
  d.addEventListener('close', () => { document.body.append(toasts); d.remove(); document.body.classList.toggle('locked', !!document.querySelector('dialog[open]')); });
}
export function ask(title, text, yes, { danger = true, no = t('Abbrechen') } = {}) {
  return new Promise(done => {
    const d = h('dialog', { class: 'ask' }, h('form', { method: 'dialog' }, h('h2', null, title), text && h('p', { class: 'muted' }, text),
      h('div', { class: 'ask-foot' }, h('button', { class: 'btn', value: '' }, no), h('button', { class: 'btn ' + (danger ? 'danger' : 'primary'), value: 'ja' }, yes))));
    d.addEventListener('close', () => done(d.returnValue === 'ja')); openDialog(d);
  });
}

// Lesbare Schriftfarbe auf einer Farbfläche
function inkOn(color) {
  const [r, g, b] = [1, 3, 5].map(i => parseInt(color.slice(i, i + 2), 16) / 255).map(c => c <= 0.04 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4);
  return 0.2126 * r + 0.7152 * g + 0.0722 * b > 0.2 ? '#14181d' : '#ffffff';
}
export const tint = color => ({ '--accent': color, '--on-accent': inkOn(color) });
export const badge = id => h('span', { class: 'tool-badge', style: tint(tool(id).color) }, icon(TOOLS[id].icon));
export function applyPrefs() {
  setLang(prefs.lang);
  const root = document.documentElement;
  root.dataset.theme = prefs.theme === 'dark' || (prefs.theme === 'system' && matchMedia('(prefers-color-scheme: dark)').matches) ? 'dark' : 'light';
  root.style.setProperty('--accent', prefs.accent); root.style.setProperty('--card', prefs.cardSize + 'px');
  root.style.setProperty('--on-accent', inkOn(prefs.accent));
}
matchMedia('(prefers-color-scheme: dark)').addEventListener('change', applyPrefs);
let prefTimer, pending = {};
export function setPref(key, value) {
  prefs[key] = value; pending[key] = value; applyPrefs(); clearTimeout(prefTimer);
  prefTimer = setTimeout(guard(async () => { const p = pending; pending = {}; await api('/me/prefs', { method: 'PATCH', body: p }); }), 300);
}
