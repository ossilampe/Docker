import { CardStage, Viewer, clearCards, loadGeometry, webglOk } from './stage.js';
import { LANGS, errText, getLang, helpTexts, setDesktop, setLang, slicerHelp, t } from './i18n.js';

const DONATE = 'https://www.paypal.com/qrcodes/p2pqrc/UPCRG7TTXPNKC';
const MAIL = 'ossilampe.copilot@gmail.com', MAIL_SUBJECT = 'email von STL-Lotse', MAILTO = `mailto:${MAIL}?subject=${encodeURIComponent(MAIL_SUBJECT)}`;
const GITHUB = 'https://github.com/ossilampe', PROJECT = 'https://github.com/ossilampe/Docker/tree/main/STL-Copilot', PROJECT_WINDOWS = 'https://github.com/ossilampe/Windows/tree/main/STL-Copilot';
const DEFAULTS = { theme: 'system', accent: '#f28c1e', modelColor: '#f28c1e', lang: 'auto', view: 'kacheln', cardSize: 250, previews: '3d', spin: 'zeigen', perPage: 48, slicer: 'bambu', slicers: ['bambu', 'orca'], openLocal: false, sort: 'name' };
const SLICERS = { bambu: 'Bambu Studio', orca: 'OrcaSlicer', anycubic: 'Anycubic Slicer Next', creality: 'Creality Print' };
// Diese laden jede Datei unverändert, die anderen nur 3MF
const DIRECT = ['orca', 'creality'];
// Das Setup des Anycubic Slicer Next meldet bei Windows nur acnext:// an; dieser Befehl übernimmt den Eintrag für unseren Link
const ANYCUBIC_LINK = 'reg copy HKCR\\acnext HKCU\\Software\\Classes\\anycubicslicer /s /f';
const app = document.getElementById('app');
let me = null, prefs = { ...DEFAULTS }, version = '', desktop = false, dirtyEditor = false;

// ------------------------------------------------------------ Helfer
function h(tag, props, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (v == null || v === false) continue;
    if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
    else if (k === 'class') el.className = v;
    else if (k === 'style' && typeof v === 'object') for (const [a, b] of Object.entries(v)) el.style.setProperty(a, b);
    else if (k === 'selected') el.selected = el.defaultSelected = v; // gilt auch nach dem Zurücksetzen des Formulars
    else if (k in el && typeof v !== 'string') el[k] = v;
    else el.setAttribute(k, v === true ? '' : v);
  }
  el.append(...kids.flat(3).filter(x => x != null && x !== false));
  return el;
}
const ICONS = { mail: 'M3.5 6h17v12h-17zM3.5 7l8.5 6.5L20.5 7', check: 'M4.5 13.2l4.2 4.3L19.5 6.8',
  folder: 'M5 4.8h4.2l2.3 2.7H19A1.5 1.5 0 0 1 20.5 9v9a1.5 1.5 0 0 1-1.5 1.5H5A1.5 1.5 0 0 1 3.5 18V6.3A1.5 1.5 0 0 1 5 4.8zM3.5 11h17',
  mesh: 'M3.8 8.8h11.4v11.4H3.8zM3.8 8.8l5-5h11.4l-5 5M20.2 3.8v11.4l-5 5', gcode: 'M5 19h14M7 16h10M7 13h10M9 10h6M12 3v4M10.5 7h3',
  image: 'M5.5 5.5h13a1.5 1.5 0 0 1 1.5 1.5v10a1.5 1.5 0 0 1-1.5 1.5h-13A1.5 1.5 0 0 1 4 17V7a1.5 1.5 0 0 1 1.5-1.5zM4.5 17.5L10 11l3.5 4 2.5-2.5 3.7 4M15.2 8.8h.01', pdf: 'M7.2 3.5h6.3l5 5v9.8a2.2 2.2 0 0 1-2.2 2.2H7.7a2.2 2.2 0 0 1-2.2-2.2V5.2a1.7 1.7 0 0 1 1.7-1.7zM13.5 3.5v5h5M9 13h6M9 16.5h6', text: 'M7.2 3.5h6.3l5 5v9.8a2.2 2.2 0 0 1-2.2 2.2H7.7a2.2 2.2 0 0 1-2.2-2.2V5.2a1.7 1.7 0 0 1 1.7-1.7zM13.5 3.5v5h5M9 12h6M9 14.7h6M9 17.4h3',
  markdown: 'M3 6h18v12H3zM6.5 15V9l2.5 3 2.5-3v6M16 9v6M14 13l2 2 2-2', video: 'M4 5h16v14H4zM10 9l5 3-5 3z', audio: 'M9 18V6l10-2v12M9 18a2.5 2.5 0 1 1-5 0 2.5 2.5 0 0 1 5 0zM19 16a2.5 2.5 0 1 1-5 0 2.5 2.5 0 0 1 5 0z',
  archive: 'M4 4h16v5H4zM5.5 9v11h13V9M10 13h4', cad: 'M4 20L15 9M12 6l6 6M14 4l6 6M4 20h6', other: 'M7.2 3.5h6.3l5 5v9.8a2.2 2.2 0 0 1-2.2 2.2H7.7a2.2 2.2 0 0 1-2.2-2.2V5.2a1.7 1.7 0 0 1 1.7-1.7zM13.5 3.5v5h5',
  clock: 'M12 4a8 8 0 1 0 0 16 8 8 0 0 0 0-16zM12 8v4.500l3 1.800',
  tag: 'M4 4h8l8.5 8.5-8 8L4 12zM8 8h.01', copy: 'M9 8.5h11v12H9zM15 8.5v-5H4v12h5',
  star: 'M12.0 3.7L14.4 9.4L20.6 9.9L15.9 14.0L17.3 20.0L12.0 16.8L6.7 20.0L8.1 14.0L3.4 9.9L9.6 9.4z', search: 'M17 11a6 6 0 1 1-12 0 6 6 0 0 1 12 0zM15.3 15.3l4.7 4.7',
  download: 'M12 4v11M7.500 10.500L12 15l4.500-4.500M5 19.500h14', close: 'M6.8 6.8l10.4 10.4M17.2 6.8L6.8 17.2', left: 'M14.500 5.500L8 12l6.500 6.500', right: 'M9.500 5.500L16 12l-6.500 6.500', down: 'M6 9.500l6 6 6-6',
  menu: 'M5 6.5h14M5 12h9M5 17.5h14', tree: 'M5 5h6M5 5v13h6M5 11.500h6M14 5h5M14 11.500h5M14 18h5', edit: 'M4 20l1-4.500L16 4.500l3.500 3.500L8.500 19z', refresh: 'M19 12a7 7 0 1 1-2-5l2 2M19 4v5h-5', heart: 'M12 20S4 15 4 9.300A4.300 4.300 0 0 1 12 7a4.300 4.300 0 0 1 8 2.300C20 15 12 20 12 20z',
  kacheln: 'M4 4h7v9H4zM14 4h6v5h-6zM14 12h6v8h-6zM4 16h7v4H4z', liste: 'M4 6h16M4 10h16M4 14h16M4 18h16', details: 'M4 5h5v5H4zM4 14h5v5H4zM12 6h8M12 9h5M12 15h8M12 18h5',
  print: 'M4 8l8-4 8 4-8 4zM4 12l8 4 8-4M4 16l8 4 8-4', home: 'M4 11l8-7 8 7v9h-5v-6H9v6H4z',
};
function icon(name) {
  const s = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  s.setAttribute('viewBox', '0 0 24 24'); s.setAttribute('aria-hidden', 'true'); s.classList.add('icon');
  const p = document.createElementNS(s.namespaceURI, 'path'); p.setAttribute('d', ICONS[name] || ICONS.other); s.append(p); return s;
}
// Eigene Symbole für CAD-Programme: Farbe und Kürzel, bewusst keine Originallogos
const PROGRAMS = [['Fusion', 'F', '#e8690b', 'f3d f3z'], ['SolidCraft', 'SC', '#2563c9', 'sc scprt scasm scdwg scdwgt solidcraft'], ['FreeCAD', 'FC', '#b3262b', 'fcstd'], ['Blender', 'B', '#23527c', 'blend'],
  ['SketchUp', 'SU', '#0b7d78', 'skp'], ['SolidWorks', 'SW', '#8f1d3f', 'sldprt sldasm slddrw'], ['Inventor', 'I', '#8a6100', 'ipt iam'], ['Shapr3D', 'S3', '#5b46c9', 'shapr'], ['Rhino', 'Rh', '#4b5563', '3dm'],
  ['OpenSCAD', 'OS', '#6b6a12', 'scad'], ['AutoCAD', 'A', '#a3231f', 'dwg'], ['DXF', 'DX', '#3f6212', 'dxf'], ['IGES', 'IG', '#475569', 'iges igs']];
const programOf = e => e.is_dir ? null : PROGRAMS.find(p => p[3].split(' ').includes((e.ext || '').slice(1)));
function fileIcon(e) {
  const p = programOf(e); if (!p) return icon(e.is_dir ? 'folder' : e.kind);
  const el = (tag, at, text) => { const x = document.createElementNS('http://www.w3.org/2000/svg', tag); for (const [k, v] of Object.entries(at)) x.setAttribute(k, v); if (text) x.textContent = text; return x; };
  const s = el('svg', { viewBox: '0 0 24 24', class: 'icon program', role: 'img', 'aria-label': p[0] });
  s.append(el('title', {}, p[0]), el('path', { d: 'M5 1h10l7 7v11a4 4 0 0 1-4 4H5a4 4 0 0 1-4-4V5a4 4 0 0 1 4-4z', fill: p[2] }), el('path', { d: 'M15 1l7 7h-5a2 2 0 0 1-2-2z', fill: '#fff', 'fill-opacity': '.38' }),
    el('text', { x: '11.500', y: '19', 'text-anchor': 'middle', 'font-size': p[1].length > 1 ? '11.500' : '14' }, p[1])); return s;
}
const iconBtn = (name, label, onclick, cls = '') => h('button', { type: 'button', class: 'icon-btn ' + cls, title: label, 'aria-label': label, onclick }, icon(name));

async function api(path, { method = 'GET', body } = {}) {
  let r;
  try {
    r = await fetch('/api/v1' + path, { method, headers: { 'x-stl-copilot': '1', ...(body !== undefined && { 'content-type': 'application/json' }) }, body: body === undefined ? undefined : JSON.stringify(body) });
  } catch { throw new Error(errText('netz')); }
  const data = await r.json().catch(() => ({}));
  if (r.status === 401 && me) { me = null; start(); }
  if (!r.ok) { const code = typeof data.detail === 'string' ? data.detail : r.status === 422 ? 'eingabe' : 'netz'; throw Object.assign(new Error(errText(code)), { code }); }
  return data;
}
function toast(text, { error = false, action } = {}) {
  const el = h('div', { class: 'toast' + (error ? ' error' : '') }, h('span', null, text), action);
  document.getElementById('toasts').append(el); setTimeout(() => el.remove(), error || action ? 8000 : 3000);
}
const guard = fn => async (...a) => { try { return await fn(...a); } catch (e) { toast(e.message, { error: true }); } };
const nf = (n, d = 0) => n.toLocaleString(getLang(), { maximumFractionDigits: d });
function bytes(n) { const u = ['B', 'KB', 'MB', 'GB', 'TB']; let i = 0; while (n >= 1000 && i < 4) { n /= 1024; i++; } return `${nf(n, n < 10 && i ? 1 : 0)} ${u[i]}`; }
const date = s => s ? new Date(s * 1000).toLocaleDateString(getLang(), { day: '2-digit', month: '2-digit', year: 'numeric' }) : '';
const dateTime = s => s ? new Date(s * 1000).toLocaleString(getLang(), { dateStyle: 'short', timeStyle: 'short' }) : '';
const typeName = e => e.is_dir ? t('folder') : (e.ext.slice(1) || '?').toUpperCase();
const go = hash => { location.hash = hash; };

function applyPrefs() {
  const root = document.documentElement, dark = isDark();
  root.dataset.theme = dark ? 'dark' : 'light';
  root.style.setProperty('--accent', prefs.accent);
  const [r, g, b] = [1, 3, 5].map(i => parseInt(prefs.accent.slice(i, i + 2), 16) / 255).map(c => c <= 0.04 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4);
  root.style.setProperty('--on-accent', 0.2126 * r + 0.7152 * g + 0.0722 * b > 0.2 ? '#14181d' : '#ffffff');
  root.style.setProperty('--card', prefs.cardSize + 'px');
}
const isDark = () => prefs.theme === 'dark' || (prefs.theme === 'system' && matchMedia('(prefers-color-scheme: dark)').matches);
matchMedia('(prefers-color-scheme: dark)').addEventListener('change', applyPrefs);
let prefTimer, pending = {};
function setPref(key, value) {
  prefs[key] = value; pending[key] = value; applyPrefs(); clearTimeout(prefTimer);
  prefTimer = setTimeout(guard(async () => { const p = pending; pending = {}; await api('/me/prefs', { method: 'PATCH', body: p }); }), 300);
}

// ------------------------------------------------------------ Start und Anmeldung
async function start() {
  clearCards(); closeViewer(true);
  let st;
  try { st = await api('/status'); } catch (e) { app.replaceChildren(h('main', { class: 'gate' }, h('p', null, e.message))); return; }
  version = st.version; desktop = !!st.desktop; setDesktop(desktop);
  if (!st.setup) { try { me = await api('/me'); } catch { me = null; } }
  prefs = { ...DEFAULTS, ...(me?.prefs || {}) }; applyPrefs(); await setLang(prefs.lang);
  if (!me) return desktop ? app.replaceChildren(h('main', { class: 'gate' }, h('div', { class: 'gate-box' }, h('img', { src: 'logo.svg', alt: '', width: 56, height: 56 }), h('h1', null, 'STL-Lotse'), h('p', null, t('open_again'))))) : gate(st.setup);
  if (me.must_change) return newPassword();
  shell(); route();
  const hello = () => { if (me?.role === 'admin' && !prefs.welcomeOff) welcome(); };
  if (me.renamed && !prefs.renameSeen) renamed(hello); else hello();
  if (me.role === 'admin') api('/update').then(markUpdate).catch(() => {});
}
// Beispiele: ein typischer Druckordner für die Compose-Datei
const NAS = [['UGREEN', '/volume1/Name/3D'], ['Synology', '/volume1/3D-Druck'], ['QNAP', '/share/CACHEDEV1_DATA/3D-Druck'],
  ['Unraid', '/mnt/user/3D-Druck'], ['TrueNAS', '/mnt/POOL/3D-Druck'], ['Linux', '/srv/3D-Druck']];
function nasExamples() {
  const out = h('div', { 'aria-live': 'polite' });
  const show = ([, folder], btn) => {
    row.querySelectorAll('button').forEach(b => b.setAttribute('aria-pressed', String(b === btn)));
    out.replaceChildren(h('pre', { class: 'compose' }, h('code', null, `volumes:\n  - ${folder}:/bibliotheken/3D-Druck`)), h('p', { class: 'muted small' }, t('nas_example')));
  };
  const row = h('div', { class: 'segment', role: 'group', 'aria-label': t('nas_type') }, NAS.map(n => h('button', { type: 'button', onclick: e => show(n, e.currentTarget) }, n[0])));
  show(NAS[0], row.firstChild);
  return h('div', { class: 'nas' }, row, out, h('p', { class: 'muted small' }, t('nas_note')));
}
// Einmal für alle, die STL-Lotse noch als STL-Copilot kennen
function renamed(next) {
  const dlg = h('dialog', { class: 'welcome', 'aria-labelledby': 'rename-h', onclose: () => { dlg.remove(); setPref('renameSeen', true); next(); } },
    h('img', { src: 'logo.svg', alt: '', width: 56, height: 56 }), h('h2', { id: 'rename-h' }, t('rename_h')), t('rename_text').map(x => h('p', null, x)), h('p', null, 'ossilampe'),
    h('div', { class: 'welcome-foot' },
      h('div', { class: 'dialog-links' }, h('a', { class: 'btn', href: GITHUB + '/Docker/issues', target: '_blank', rel: 'noopener noreferrer' }, t('rename_idea')), h('a', { class: 'btn', href: MAILTO }, icon('mail'), t('write_mail'))),
      h('button', { type: 'button', class: 'btn primary', autofocus: true, onclick: () => dlg.close() }, t('close'))));
  document.body.append(dlg); dlg.showModal();
}
function welcome() {
  const off = h('input', { type: 'checkbox', onchange: e => setPref('welcomeOff', e.target.checked) });
  const dlg = h('dialog', { class: 'welcome', 'aria-labelledby': 'welcome-h', onclose: () => dlg.remove() },
    h('h2', { id: 'welcome-h' }, t('welcome')), h('p', null, t('welcome_text')),
    h('a', { class: 'btn primary', href: '#/einstellungen/bibliotheken', onclick: () => dlg.close() }, icon('folder'), t('to_libs')),
    !desktop && [h('h3', null, t('nas_h')), h('p', null, t('nas_text')), nasExamples()],
    h('div', { class: 'welcome-foot' }, h('label', null, off, t('welcome_off')), h('button', { type: 'button', class: 'btn', onclick: () => dlg.close() }, t('close'))));
  document.body.append(dlg); dlg.showModal();
}
function gate(setup) {
  const err = h('p', { class: 'form-error', role: 'alert' });
  const name = h('input', { name: 'username', autocomplete: 'username', required: true, maxLength: 60 });
  const pw = h('input', { name: 'password', type: 'password', autocomplete: setup ? 'new-password' : 'current-password', required: true, minLength: setup ? 8 : 1 });
  app.replaceChildren(h('main', { class: 'gate' }, h('form', { class: 'gate-box', onsubmit: async e => {
    e.preventDefault(); err.textContent = '';
    try { await api(setup ? '/setup' : '/login', { method: 'POST', body: { name: name.value.trim(), password: pw.value } }); start(); } catch (x) { err.textContent = x.message; }
  } }, h('img', { src: 'logo.svg', alt: '', width: 56, height: 56 }), h('h1', null, setup ? t('setup_title') : 'STL-Lotse'), setup && h('p', { class: 'muted' }, t('setup_text')),
    field(t('user'), name), field(t('password'), pw, setup && t('pw_rule')), err, h('button', { class: 'btn primary' }, setup ? t('setup_go') : t('login')), !setup && h('details', { class: 'forgot' }, h('summary', null, t('forgot')), h('p', { class: 'muted small' }, t('forgot_text')), h('code', { class: 'token' }, 'docker exec -it stl-copilot verwaltung passwort NAME')))));
  name.focus();
}
function newPassword() {
  const err = h('p', { class: 'form-error', role: 'alert' });
  const pw = h('input', { type: 'password', autocomplete: 'new-password', required: true, minLength: 8 }), again = h('input', { type: 'password', autocomplete: 'new-password', required: true, minLength: 8 });
  app.replaceChildren(h('main', { class: 'gate' }, h('form', { class: 'gate-box', onsubmit: async e => {
    e.preventDefault(); err.textContent = '';
    if (pw.value !== again.value) { err.textContent = t('pw_differ'); return; }
    try { await api('/me/password', { method: 'POST', body: { new: pw.value } }); start(); } catch (x) { err.textContent = x.message; }
  } }, h('img', { src: 'logo.svg', alt: '', width: 56, height: 56 }), h('h1', null, t('new_pw_title')), h('p', { class: 'muted' }, t('new_pw_text', me.name)),
    field(t('new_pw'), pw, t('pw_rule')), field(t('pw_again'), again), err, h('button', { class: 'btn primary' }, t('save')))));
  pw.focus();
}
function field(label, input, hint) { return h('label', { class: 'field' }, h('span', null, label), input, hint && h('small', { class: 'muted' }, hint)); }

// ------------------------------------------------------------ Rahmen
let main, treeBox, tagBox, kpis, scanLine;
function shell() {
  const q = h('input', { type: 'search', placeholder: t('search'), 'aria-label': t('search') });
  let timer; q.addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(() => { const v = q.value.trim(); if (v) go('#/liste?q=' + encodeURIComponent(v)); else if (location.hash.includes('q=')) go('#/'); }, 300); });
  const items = [['settings', '#/einstellungen/darstellung'], ...(me.role === 'admin' ? [['update', '#/update']] : []), ['help', '#/hilfe'], ['support', '#/spenden'], ['developer', '#/entwickler']];
  const pop = h('div', { class: 'popover', hidden: true }, h('div', { class: 'who' }, desktop ? h('span', { class: 'muted' }, t('this_pc')) : [h('strong', null, me.name), h('span', { class: 'muted' }, t(me.role))]),
    items.map(([k, u]) => h('a', { href: u, class: 'm-' + k }, t(k))), !desktop && h('button', { type: 'button', onclick: guard(async () => { await api('/logout', { method: 'POST' }); me = null; location.hash = ''; start(); }) }, t('logout')));
  const menuBtn = h('button', { type: 'button', class: 'btn', 'aria-haspopup': 'true', onclick: e => { e.stopPropagation(); pop.hidden = !pop.hidden; } }, icon('menu'), h('span', { class: 'wide' }, t('menu')));
  document.addEventListener('click', () => { pop.hidden = true; });
  const side = h('aside', { class: 'side', id: 'side' });
  treeBox = h('div', { class: 'tree' }); tagBox = h('div', { class: 'side-tags' });
  side.append(h('nav', { 'aria-label': t('libraries') }, h('a', { class: 'side-link', href: '#/' }, icon('home'), t('overview')), h('a', { class: 'side-link', href: '#/liste?projects=1' }, icon('mesh'), t('projects')), h('a', { class: 'side-link', href: '#/liste?favorites=1' }, icon('star'), t('favorites')),
    h('a', { class: 'side-link', href: '#/liste?projects=1&printed=false' }, icon('print'), t('not_printed')), h('a', { class: 'side-link', href: '#/doppelt' }, icon('copy'), t('dupes')), h('h2', null, t('libraries')), treeBox, tagBox));
  side.addEventListener('click', e => { if (e.target.closest('a')) document.body.classList.remove('side-open'); });
  main = h('main', { id: 'main', tabIndex: -1 }); kpis = h('div', { class: 'kpis', role: 'group', 'aria-label': t('filter') }); scanLine = h('div', { class: 'scanline', hidden: true });
  app.replaceChildren(h('header', { class: 'bar' }, iconBtn('tree', t('libraries'), () => document.body.classList.toggle('side-open'), 'only-narrow'),
    h('a', { class: 'brand', href: '#/' }, h('img', { src: 'logo-klein.svg', alt: '', width: 32, height: 32 }), h('span', { class: 'wide' }, 'STL-Lotse')),
    h('div', { class: 'search' }, icon('search'), q),
    h('a', { class: 'btn ghost wide', href: '#/spenden' }, icon('heart'), t('support')),
    me.can_write && iconBtn('refresh', t('scan'), guard(async () => { await api('/scan', { method: 'POST' }); setTimeout(() => watchScan(true), 300); })),
    h('div', { class: 'menu' }, menuBtn, pop)),
  h('div', { class: 'body' }, side, h('div', { class: 'shade', onclick: () => document.body.classList.remove('side-open') }), h('div', { class: 'content' }, scanLine, kpis, main)));
  shell.q = q; loadTree(); loadTags(); loadStats(); watchScan();
}
async function loadTags() {
  let all; try { all = await api('/tags'); } catch { return; }
  tagBox.replaceChildren(...(all.length ? [h('h2', null, t('tags')), h('div', null, all.map(x => h('a', { class: 'chip', href: tagUrl(x.tag) }, x.tag, h('small', null, nf(x.n)))))] : []));
}
async function loadTree() {
  const branch = async parent => {
    const rows = await api('/tree' + (parent ? '?parent=' + parent : ''));
    return h('ul', null, rows.map(r => {
      const li = h('li', null);
      const tog = h('button', { type: 'button', class: 'twist', 'aria-expanded': 'false', 'aria-label': r.name, onclick: guard(async () => {
        const old = li.querySelector(':scope > ul'); tog.setAttribute('aria-expanded', String(!old)); if (old) old.remove(); else li.append(await branch(r.id));
      }) }, icon('right'));
      li.append(h('div', { class: 'node' }, r.more ? tog : h('span', { class: 'twist' }), h('a', { href: '#/o/' + r.id, 'data-id': String(r.id) }, h('span', null, r.name), r.models ? h('small', null, nf(r.models)) : '')));
      return li;
    }));
  };
  try { treeBox.replaceChildren(await branch()); markTree(); } catch { /* Meldung kommt schon von der Hauptansicht */ }
}
function markTree() { const id = location.hash.match(/^#\/o\/(\d+)/)?.[1]; treeBox?.querySelectorAll('a').forEach(a => a.classList.toggle('on', a.dataset.id === id)); }
const KPI = [['ext', '.stl', 'STL'], ['ext', '.3mf', '3MF'], ['ext', '.step,.stp', 'STEP'], ['ext', '.obj', 'OBJ'], ['ext', '.glb', 'GLB'], ['kind', 'gcode'], ['kind', 'image'], ['kind', 'pdf'], ['kind', 'markdown'], ['kind', 'text'], ['kind', 'video'], ['kind', 'audio'], ['kind', 'archive'], ['kind', 'cad'], ['kind', 'other']];
async function loadStats() {
  let s; try { s = await api('/stats'); } catch { return; }
  const chip = (href, label, n) => h('a', { class: 'kpi', href }, h('b', null, nf(n)), h('span', null, label));
  kpis.replaceChildren(chip('#/liste?projects=1', t('projects'), s.projects), chip('#/liste?favorites=1', t('favorites'), s.favorites),
    ...KPI.map(([f, v, label]) => { const n = v.split(',').reduce((a, x) => a + (s[f][x] || 0), 0); return n ? chip(`#/liste?${f}=${v}`, label || t(v), n) : ''; }));
  markKpi();
}
function markKpi() { kpis?.querySelectorAll('a').forEach(a => a.classList.toggle('on', a.getAttribute('href') === location.hash)); }
let scanTimer;
async function watchScan(started) {
  clearTimeout(scanTimer); let s; try { s = await api('/scan'); } catch { return; }
  scanLine.hidden = !s.running; scanLine.textContent = s.running ? t('scanning', nf(s.seen)) : '';
  // Nur der Verwalter bekommt die Hinweise; ausgeblendet bleibt es, bis sich daran etwas ändert
  const what = s.skipped && s.warnings ? JSON.stringify([s.skipped, s.warnings]) : '';
  if (!s.running && what && localStorage.getItem('skippedHidden') !== what) {
    scanLine.hidden = false;
    scanLine.replaceChildren(t('skipped', nf(s.skipped)), ' ', h('a', { href: '#/einstellungen/system' }, t('show_details')), ' · ', h('button', { type: 'button', class: 'link', onclick: () => { localStorage.setItem('skippedHidden', what); scanLine.hidden = true; } }, t('hide')));
  }
  if (s.running) scanTimer = setTimeout(() => watchScan(true), 1000);
  else if (started) { loadTree(); loadTags(); loadStats(); const libs = document.querySelector('.libs'); if (libs && !libs.querySelector('details[open]')) libs.reload(); if (/^#\/?($|o\/|liste)/.test(location.hash) && !dirtyEditor && !viewer) route(); }
}

// ------------------------------------------------------------ Vorschau-Flächen
function thumbArea(e, cls = 'stage') {
  const box = h('div', { class: cls }), c = e.cover;
  const blank = why => { const app = programOf(e); box.replaceChildren(app ? h('div', { class: 'program-tile' }, fileIcon(e), h('span', null, app[0])) : fileIcon(e)); box.classList.add('blank'); box.classList.remove('busy'); if (why) box.title = why; };
  if (!c || (c.kind === 'mesh' && prefs.previews === 'aus')) { blank(); return box; }
  if (c.kind === 'mesh' && prefs.previews === '3d' && webglOk()) {
    box.classList.add('busy', 'solid');
    const cv = h('canvas', null); box.append(cv);
    const calm = matchMedia('(prefers-reduced-motion: reduce)').matches;
    new CardStage(cv, `/api/v1/files/${c.id}/geometry?g=2&v=${c.v}`, { color: prefs.modelColor, spin: calm ? 'nie' : prefs.spin, onError: blank,
      onReady: m => { box.classList.remove('busy'); const d = box.closest('.row')?.querySelector('.dims'); if (d && !e.is_dir) d.textContent = m.size.map(v => nf(v, 1)).join(' × ') + ' mm'; } });
  } else {
    box.classList.add(c.kind === 'image' ? 'photo' : 'solid');
    box.append(h('img', { src: c.image, alt: '', loading: 'lazy', draggable: false, onerror: () => blank() }));
    if (programOf(e)) box.append(h('span', { class: 'program-badge' }, fileIcon(e)));
  }
  return box;
}
function starBtn(e) {
  const b = iconBtn('star', e.favorite ? t('unstar') : t('star'), guard(async ev => {
    ev.preventDefault(); ev.stopPropagation();
    e.favorite = (await api('/favorites/' + e.id, { method: e.favorite ? 'DELETE' : 'PUT' })).favorite; paint(); loadStats();
  }), 'star');
  const paint = () => { b.classList.toggle('on', e.favorite); b.title = e.favorite ? t('unstar') : t('star'); b.setAttribute('aria-label', b.title); b.setAttribute('aria-pressed', String(e.favorite)); };
  paint(); return b;
}
// ------------------------------------------------------------ Schlagwörter und „Schon gedruckt“
const tagUrl = tag => '#/liste?tag=' + encodeURIComponent(tag);
const dayText = d => d ? getLang() === 'sv' ? d : d.split('-').reverse().join({ de: '.', tr: '.', nl: '-' }[getLang()] || '/') : '';
const today = () => { const d = new Date(); return [d.getFullYear(), d.getMonth() + 1, d.getDate()].map(x => String(x).padStart(2, '0')).join('-'); };
const ownPrint = e => e.printed_day != null;
const printedTag = e => e.printed && h('span', { class: 'tag printed' + (e.printed_whole ? '' : ' part'), title: e.printed_note || null }, icon('check'), e.printed_whole ? t('printed') : t('printed_part'));
const tagChips = e => e.tags.length > 0 && h('span', { class: 'chips' }, e.tags.slice(0, 3).map(x => h('span', { class: 'chip' }, x)), e.tags.length > 3 && h('span', { class: 'chip' }, '+' + (e.tags.length - 3)));
function dialog(title, onsubmit, ...kids) {
  const dlg = h('dialog', { class: 'welcome', 'aria-label': title, onclose: () => dlg.remove() }, h('form', { class: 'origin-form', onsubmit: guard(async ev => { ev.preventDefault(); await onsubmit(ev); dlg.close(); }) }, h('h2', null, title), ...kids));
  dlg.addEventListener('keydown', ev => ev.stopPropagation());
  document.body.append(dlg); dlg.showModal(); return dlg;
}
const dialogFoot = (go, left) => h('div', { class: 'welcome-foot' }, left || h('span', null), h('div', null, h('button', { type: 'button', class: 'btn', onclick: ev => ev.currentTarget.closest('dialog').close() }, t('cancel')), h('button', { class: 'btn primary' }, go)));
const about = list => h('p', { class: 'muted' }, list.length === 1 ? list[0].name : t('nselected', list.length));
async function sendMarks(path, list, body, done) {
  const rows = await api(path, { method: 'PUT', body: { ids: list.map(e => e.id), ...body } });
  for (const r of rows) { const e = list.find(x => x.id === r.id); if (e) Object.assign(e, { tags: r.tags, printed: r.printed, printed_whole: r.printed_whole, printed_day: r.printed_day, printed_note: r.printed_note }); }
  toast(t('saved')); loadTags(); done();
}
const editTags = guard(async (list, done) => {
  const known = await api('/tags'), change = new Map(), names = [...new Set([...list.flatMap(e => e.tags), ...known.map(x => x.tag)])];
  const input = h('input', { type: 'text', maxLength: 400, placeholder: t('tags_ph'), autocomplete: 'off' });
  const row = h('div', { class: 'chips pickable', role: 'group', 'aria-label': t('tags_known') }, names.map(name => {
    const n = list.filter(e => e.tags.includes(name)).length, state = () => change.has(name) ? change.get(name) : n === list.length ? true : n ? null : false;
    const b = h('button', { type: 'button', class: 'chip', onclick: () => { change.set(name, !state()); paint(); } }, name), paint = () => b.setAttribute('aria-pressed', state() == null ? 'mixed' : String(state()));
    paint(); return b;
  }));
  dialog(t('tags'), () => sendMarks('/tags', list, { add: [...[...change].filter(x => x[1]).map(x => x[0]), ...input.value.split(',').map(x => x.trim()).filter(Boolean)].slice(0, 50), remove: [...change].filter(x => !x[1]).map(x => x[0]).slice(0, 50) }, done),
    about(list), field(t('tags_new'), input, t('tags_hint')), names.length > 0 && h('p', { class: 'muted small' }, t('tags_known')), names.length > 0 && row, h('p', { class: 'muted small' }, t('or_safe')), dialogFoot(t('save')));
  input.focus();
});
function editPrinted(list, done) {
  const one = list.length === 1 && ownPrint(list[0]) ? list[0] : null;
  const day = h('input', { type: 'date', value: one ? one.printed_day : today(), max: today() }), note = h('input', { type: 'text', maxLength: 300, value: one?.printed_note || '', placeholder: t('printed_note_ph') });
  const off = list.some(ownPrint) && h('button', { type: 'button', class: 'btn ghost', onclick: guard(async () => { await sendMarks('/printed', list, { printed: false }, done); dlg.close(); }) }, t('printed_off'));
  const dlg = dialog(t('mark_printed'), () => sendMarks('/printed', list, { printed: true, day: day.value, note: note.value }, done),
    about(list), field(t('printed_day'), day), field(t('printed_note'), note), h('p', { class: 'muted small' }, t('or_safe')), dialogFoot(t('save'), off));
  note.focus();
}
function marksLine(e, changed = () => {}) {
  const box = h('div', { class: 'marks' });
  const leave = tag => ev => { if (!viewer) return; ev.preventDefault(); closeViewer(true); history.replaceState(null, '', tagUrl(tag)); route(); };
  const draw = () => {
    const state = ownPrint(e) ? [t('printed'), dayText(e.printed_day)].filter(Boolean).join(' · ') : e.printed && t(e.printed_whole ? 'printed_folder' : 'printed_part');
    const btn = (name, label, fn) => me.can_write && h('button', { type: 'button', class: 'btn small', onclick: fn }, icon(name), label);
    box.replaceChildren(...[state && h('span', { class: 'printed-state' }, h('span', { class: 'tag printed' + (e.printed_whole ? '' : ' part') }, icon('check'), state), e.printed_note && h('span', null, e.printed_note)),
      e.tags.length > 0 && h('span', { class: 'chips' }, e.tags.map(x => h('a', { class: 'chip', href: tagUrl(x), onclick: leave(x) }, x))),
      btn('check', ownPrint(e) ? t('printed_edit') : t('mark_printed'), () => editPrinted([e], () => { draw(); changed(); })), btn('tag', t('tags'), () => editTags([e], () => { draw(); changed(); }))].filter(Boolean));
  };
  draw(); return box;
}
// Mehrere auf einmal: im Auswahlmodus wählt ein Klick aus, statt zu öffnen
let pick = null, pickBar = null;
function setPick(on) {
  pick = on ? new Map() : null; pickBar?.remove(); pickBar = null; document.body.classList.toggle('picking', on);
  if (on) { pickBar = h('div', { class: 'pick-bar', role: 'region', 'aria-label': t('select') }); document.body.append(pickBar); drawPick(); }
}
function drawPick() {
  const list = [...pick.values()], done = () => { setPick(false); route(); };
  const need = fn => () => { if (pick.size) fn([...pick.values()], done); else toast(t('pick_first')); };
  pickBar.replaceChildren(h('strong', { 'aria-live': 'polite' }, t('nselected', list.length)), h('button', { type: 'button', class: 'btn small ghost', onclick: () => { main.querySelectorAll('.pick-box:not(:checked)').forEach(b => b.click()); } }, t('pick_all')),
    h('button', { type: 'button', class: 'btn small', onclick: need(editTags) }, icon('tag'), t('tags')), h('button', { type: 'button', class: 'btn small', onclick: need(editPrinted) }, icon('check'), t('mark_printed')),
    h('button', { type: 'button', class: 'btn small ghost', onclick: () => { setPick(false); route(); } }, t('cancel')));
}
function pickBox(e) {
  if (!pick) return '';
  return h('input', { type: 'checkbox', class: 'pick-box', 'aria-label': e.name, checked: pick.has(e.id), onclick: ev => ev.stopPropagation(), onchange: ev => {
    if (ev.target.checked && pick.size >= 500) { ev.target.checked = false; return toast(t('pick_max'), { error: true }); }
    if (ev.target.checked) pick.set(e.id, e); else pick.delete(e.id);
    ev.target.closest('.card,.row,tr')?.classList.toggle('picked', ev.target.checked); drawPick();
  } });
}
// Gezeigt wird, was in den Einstellungen angehakt ist; der bevorzugte Slicer steht vorn
// Auf Handy und Tablet gibt es keinen der Slicer, dort bleibt der Download
const onPhone = /Android|iPhone|iPad|iPod/i.test(navigator.userAgent) || (/Mac/.test(navigator.platform) && navigator.maxTouchPoints > 1);
const slicersFor = e => e.is_dir || onPhone ? [] : Object.keys(SLICERS).filter(s => prefs.slicers.includes(s)).filter(s => e.kind === 'mesh' ? e.ext !== '.glb' : e.kind === 'gcode' && (DIRECT.includes(s) || e.ext === '.gcode.3mf')).sort((a, b) => (b === prefs.slicer) - (a === prefs.slicer));
const openSlicer = guard(async (e, which) => {
  if (e.kind === 'mesh' && !DIRECT.includes(which) && e.ext !== '.3mf') toast(t('slicer_prep'));
  const r = await api(`/files/${e.id}/slicer`, { method: 'POST', body: { slicer: which } });
  if (r.open) location.href = r.open;
  toast(t('slicer_sent', SLICERS[which]), { action: h('a', { href: ['anycubic', 'creality'].includes(which) ? '#/einstellungen/slicer' : '#/hilfe', onclick: () => closeViewer() }, t('slicer_help')) });
});
// Jedes andere Programm: Im Windows-Programm fragt Windows mit „Öffnen mit“, sonst geht der neutrale Link stlcopilot:// hinaus
const canOpenLocal = e => !e.is_dir && !onPhone && prefs.openLocal === true;
const localLabel = () => t(desktop ? 'open_with' : 'open_local');
const openLocal = guard(async e => {
  const r = await api(`/files/${e.id}/open`, { method: 'POST' });
  if (r.open) location.href = r.open;
  toast(t(desktop ? 'open_with_sent' : 'open_local_sent'), { action: h('a', { href: '#/einstellungen/slicer', onclick: () => closeViewer() }, t('slicer_help')) });
});
// Menü für den Rechtsklick auf das große Bild. Rechts ziehen verschiebt weiterhin das Modell
function fileMenu(e, pane) {
  let start = null, moved = false, waiting = null;
  const show = (x, y) => {
    const back = document.activeElement, away = ev => { if (!box.contains(ev.target)) close(); };
    const close = focus => { box.remove(); for (const n of ['pointerdown', 'wheel']) removeEventListener(n, away, true); removeEventListener('resize', close); if (focus === true) back?.focus?.({ preventScroll: true }); };
    const item = (sign, label, fn) => h('button', { type: 'button', role: 'menuitem', onclick: () => { close(true); fn(); } }, icon(sign), label);
    pane.parentNode.querySelector('.file-menu')?.remove();
    const box = h('div', { class: 'file-menu', role: 'menu', 'aria-label': e.name, oncontextmenu: ev => ev.preventDefault(), onkeydown: ev => {
      ev.stopPropagation(); const all = [...box.children], i = all.indexOf(document.activeElement);
      if (ev.key === 'Escape' || ev.key === 'Tab') { ev.preventDefault(); close(true); }
      else if (ev.key === 'ArrowDown' || ev.key === 'ArrowUp') { ev.preventDefault(); all.at((i + (ev.key === 'ArrowDown' ? 1 : -1)) % all.length).focus(); }
    } }, slicersFor(e).map(s => item('print', t('open_in', SLICERS[s]), () => openSlicer(e, s))), canOpenLocal(e) && item('cad', localLabel(), () => openLocal(e)),
    item('download', t('download'), () => h('a', { href: downloadUrl(e), download: '' }).click()), item('check', t('pick_programs'), () => { closeViewer(true); history.replaceState(null, '', '#/einstellungen/slicer'); route(); }));
    pane.parentNode.append(box);
    const r = pane.getBoundingClientRect(); // am Rand nach innen rücken
    box.style.left = Math.max(4, Math.min(x - r.left, r.width - box.offsetWidth - 4)) + 'px'; box.style.top = Math.max(4, Math.min(y - r.top, r.height - box.offsetHeight - 4)) + 'px';
    for (const n of ['pointerdown', 'wheel']) addEventListener(n, away, true); addEventListener('resize', close);
    box.firstChild.focus({ preventScroll: true });
  };
  pane.addEventListener('pointerdown', ev => { start = ev.button === 2 ? [ev.clientX, ev.clientY] : null; moved = false; waiting = null; }, true);
  pane.addEventListener('pointermove', ev => { if (start && Math.hypot(ev.clientX - start[0], ev.clientY - start[1]) > 4) moved = true; }, true);
  // Mac und Linux melden den Rechtsklick schon beim Drücken: dann bis zum Loslassen warten
  pane.addEventListener('pointerup', () => { const w = waiting; start = waiting = null; if (w && !moved) show(...w); }, true);
  pane.addEventListener('contextmenu', ev => { ev.preventDefault(); const at = [ev.clientX, ev.clientY]; if (start) waiting = at; else if (!moved) show(...at); moved = moved && !!start; });
}
const downloadUrl = e => `/api/v1/${e.is_dir ? 'folders' : 'files'}/${e.id}/download`;
const downloadLink = (e, small) => h('a', { class: small ? 'icon-btn' : 'btn', href: downloadUrl(e), download: '', title: e.is_dir ? t('download_zip') : t('download'), 'aria-label': e.is_dir ? t('download_zip') : t('download'), onclick: ev => ev.stopPropagation() }, icon('download'), !small && (e.is_dir ? t('download_zip') : t('download')));
const quickSlice = e => { const [s] = slicersFor(e); return s && iconBtn('print', t('open_in', SLICERS[s]), ev => { ev.preventDefault(); ev.stopPropagation(); openSlicer(e, s); }); };

const duration = s => { const m = Math.max(1, Math.round(s / 60)), d = Math.floor(m / 1440), hh = Math.floor(m % 1440 / 60), mm = m % 60; return [d && d + ' ' + t('u_d'), hh && hh + ' h', (mm || !(d || hh)) && !d && mm + ' min'].filter(Boolean).join(' '); };
const grams = g => nf(g, g < 100 ? 1 : 0) + ' g';
const dot = c => h('i', { class: 'dot' + (c ? '' : ' unknown'), style: c ? { '--c': c } : null });
// Kurzfassung der Druckangaben für Kacheln und Listen; fehlt sie noch, wird sie einmal nachgeholt
function printLine(e) {
  const box = h('p', { class: 'print' });
  const fill = p => {
    if (!p) return box.remove();
    const types = [...new Set(p.filaments.map(f => f.type).filter(Boolean))];
    box.replaceChildren(...[p.time && h('span', { class: 'strong' }, icon('clock'), duration(p.time)), p.g && h('span', { class: 'strong' }, grams(p.g)),
      p.filaments.length ? h('span', { class: 'dots' }, p.filaments.slice(0, 8).map(f => dot(f.color)), types.slice(0, 2).join(', ') + (types.length > 2 ? ' …' : '')) : '',
      !p.sliced && p.layer && h('span', null, nf(p.layer, 2) + ' mm'), p.plates > 1 && h('span', null, t('nplates', p.plates))].filter(Boolean));
  };
  if (e.print) fill(e.print);
  else if (e.print_pending) { box.hidden = true; api(`/files/${e.id}/print`).then(r => { e.print = r.short; e.print_pending = false; box.hidden = false; fill(r.short); }).catch(() => box.remove()); }
  else return '';
  return box;
}
const outLink = (text, url) => url ? h('a', { href: url, target: '_blank', rel: 'noopener noreferrer' }, text) : text;
const LICENSES = ['CC0', 'CC BY', 'CC BY-SA', 'CC BY-NC', 'CC BY-NC-SA', 'CC BY-ND', 'CC BY-NC-ND'];
function licenseTerms(code) {
  const parts = (code || '').toLowerCase().split(/[ -]/), known = ['by', 'nc', 'nd', 'sa', 'cc0'].filter(x => parts.includes(x));
  return known.length > 0 && h('ul', { class: 'terms' }, known.map(x => h('li', null, t('cc_' + x))));
}
// Eintragen von Hand: gespeichert wird nur in STL-Lotse, die Druckdateien bleiben unverändert
function editOrigin(e, o, done) {
  const own = o.own || {}, url = `/${e.is_dir ? 'folders' : 'files'}/${e.id}/origin`, hint = k => !own[k] && (k === 'license' ? o.license?.code || o.license?.text : k === 'source' ? o.source_url || o.source : o.author) || '';
  const author = h('input', { type: 'text', maxLength: 200, value: own.author || '', placeholder: hint('author') }), source = h('input', { type: 'text', maxLength: 1000, value: own.source || '', placeholder: hint('source') || 'https://…' });
  const custom = own.license && !LICENSES.includes(own.license), other = h('input', { type: 'text', maxLength: 300, value: custom ? own.license : '', 'aria-label': t('license') }), terms = h('div', null);
  const lic = h('select', { onchange: () => show() }, h('option', { value: '' }, hint('license') ? t('or_as_is', hint('license')) : t('or_no_license')), LICENSES.map(l => h('option', { value: l }, l)), h('option', { value: '*' }, t('or_other')));
  const show = () => { other.hidden = lic.value !== '*'; terms.replaceChildren(licenseTerms(lic.value) || ''); };
  lic.value = custom ? '*' : own.license || ''; show();
  const save = body => guard(async ev => { ev?.preventDefault(); const r = await api(url, { method: 'PUT', body: body || { author: author.value, license: lic.value === '*' ? other.value : lic.value, source: source.value } }); dlg.close(); toast(t('saved')); done(r); });
  const dlg = h('dialog', { class: 'welcome', 'aria-labelledby': 'origin-h', onclose: () => dlg.remove() }, h('form', { class: 'origin-form', onsubmit: save() },
    h('h2', { id: 'origin-h' }, t('origin')), h('p', { class: 'muted' }, t(e.is_dir ? 'or_for_folder' : 'or_for_file', e.name)),
    field(t('or_author'), author), field(t('license'), lic), other, terms, field(t('source'), source, t('or_source_hint')), h('p', { class: 'muted small' }, t('or_safe')),
    h('div', { class: 'welcome-foot' }, o.own ? h('button', { type: 'button', class: 'btn ghost', onclick: save({}) }, t('or_remove')) : h('span', null), h('div', null, h('button', { type: 'button', class: 'btn', onclick: () => dlg.close() }, t('cancel')), h('button', { class: 'btn primary' }, t('save'))))));
  dlg.addEventListener('keydown', ev => ev.stopPropagation());
  document.body.append(dlg); dlg.showModal(); author.focus();
}
// Veröffentlicht auf MakerWorld? Zuordnen, lösen und die Beschreibung übernehmen
function modelLine(f, data) {
  const m = data.makerworld; if (!m || (!f.project && !m.models.length && !m.maybe.length)) return '';
  const put = (model, link) => guard(async () => { data.makerworld = await api(`/folders/${f.id}/makerworld`, { method: 'PUT', body: { model, link } }); route(); });
  const pick = guard(async () => {
    const all = (await api('/makerworld')).models, free = all.filter(x => !x.folders.some(y => y.sure)), used = all.filter(x => x.folders.some(y => y.sure) && !m.models.some(y => y.id === x.id));
    const group = (label, rows) => rows.length > 0 && h('optgroup', { label }, rows.map(x => h('option', { value: x.id }, x.title)));
    const sel = h('select', null, group(t('mw_free'), free), group(t('mw_used'), used));
    const dlg = h('dialog', { class: 'welcome', 'aria-labelledby': 'mw-h', onclose: () => dlg.remove() }, h('form', { class: 'origin-form', onsubmit: ev => { ev.preventDefault(); dlg.close(); if (sel.value) put(+sel.value, true)(); } },
      h('h2', { id: 'mw-h' }, t('mw_assign')), h('p', { class: 'muted' }, t('mw_assign_text', f.name)), field(t('mw_model'), sel), h('div', { class: 'welcome-foot' }, h('span', null), h('div', null, h('button', { type: 'button', class: 'btn', onclick: () => dlg.close() }, t('cancel')), h('button', { class: 'btn primary' }, t('mw_assign'))))));
    document.body.append(dlg); dlg.showModal();
  });
  const btn = (k, onclick, cls = '') => me.can_write && h('button', { type: 'button', class: 'btn small ' + cls, onclick }, t(k));
  const row = (x, sure) => h('div', { class: 'mw-row' }, h('span', { class: 'tag pub' + (sure ? '' : ' maybe') }, sure ? icon('check') : '', t(sure ? 'mw_tag' : 'mw_maybe')), outLink(x.title, x.url),
    sure && h('small', null, [x.created && t('mw_since', date(x.created)), t('mw_downloads', nf(x.downloads))].filter(Boolean).join(' · ')), h('span', { class: 'mw-tools' }, !sure && btn('mw_fits', put(x.id, true)), btn(sure ? 'mw_unlink' : 'mw_not', put(x.id, false), 'ghost')));
  // Während des Abgleichs von selbst nachsehen, bis das Modell gefunden oder alles geprüft ist
  if (m.running && !m.models.length) setTimeout(async () => {
    if (!box.isConnected) return;
    try { data.makerworld = (await api('/folders/' + f.id)).makerworld; } catch { return; }
    if (box.isConnected) box.replaceWith(modelLine(f, data));
  }, 4000);
  const box = h('section', { class: 'mw-line' }, m.models.map(x => row(x, true)), !m.models.length && m.maybe.map(x => row(x, false)),
    !m.models.length && !m.maybe.length && h('div', { class: 'mw-row' }, h('span', { class: 'muted' }, m.running ? t('mw_running', m.done, m.total) : t(m.checked ? 'mw_none' : 'mw_wait')), h('span', { class: 'mw-tools' }, m.checked && !m.running && btn('mw_assign', pick))),
    m.models.length > 0 && !data.description.file && data.description.can_edit && h('div', { class: 'mw-row' }, h('span', { class: 'muted' }, t('mw_md_text')), h('span', { class: 'mw-tools' }, btn('mw_md', guard(async () => { await api(`/folders/${f.id}/makerworld/description`, { method: 'POST' }); toast(t('saved')); route(); })))));
  return box;
}
async function makerworldTab() {
  const box = h('div', null), d = await api('/makerworld');
  const draw = d => {
    const acc = h('input', { type: 'text', maxLength: 300, value: d.uid || '', placeholder: 'https://makerworld.com/de/models/…' }), md = h('input', { type: 'checkbox', checked: d.auto_md }), s = d.state;
    const count = f => d.models.filter(f).length, sure = x => x.folders.some(y => y.sure);
    const line = x => h('li', null, h('div', null, outLink(x.title, x.url), h('small', null, x.folders.map((y, i) => [i ? ', ' : '', y.sure ? '' : t('mw_maybe') + ' ', h('a', { href: '#/o/' + y.id }, y.rel)]))),
      !sure(x) && x.folders[0] && h('button', { type: 'button', class: 'btn small', onclick: guard(async () => { await api(`/folders/${x.folders[0].id}/makerworld`, { method: 'PUT', body: { model: x.id, link: true } }); draw(await api('/makerworld')); }) }, t('mw_fits')));
    const list = (k, rows, open) => rows.length > 0 && h('details', { open }, h('summary', null, t(k), ' (' + rows.length + ')'), h('ul', { class: 'mw-list' }, rows.map(line)));
    box.replaceChildren(...[h('p', null, t('mw_intro')),
      !d.uid && d.guess && h('div', { class: 'notice new' }, h('span', null, t('mw_guess', d.guess)), h('button', { type: 'button', class: 'btn small', onclick: () => { acc.value = d.guess; } }, t('mw_take'))),
      form([field(t('mw_account'), acc, t('mw_account_hint')), h('label', { class: 'check' }, md, h('span', null, t('mw_auto'), h('small', { class: 'muted' }, t('mw_auto_hint'))))], t('save'), async () => { draw(await api('/makerworld', { method: 'PUT', body: { account: acc.value.trim(), auto_md: md.checked } })); toast(t('saved')); }),
      d.uid && h('div', { class: 'notice' + (s.error ? '' : s.running ? ' new' : ' ok'), role: 'status' }, h('strong', null, s.error ? errText(s.error) : s.running ? t('mw_running', s.done, s.total) : t('mw_result', d.models.length, count(sure))), d.name && h('span', { class: 'muted small' }, t('mw_profile'), ' ', outLink(d.name, 'https://makerworld.com/en/u/' + d.uid)), s.written > 0 && h('span', { class: 'muted small' }, t('mw_written', s.written))),
      d.uid && !s.running && h('p', null, h('button', { type: 'button', class: 'btn', onclick: guard(async () => { await api('/makerworld/sync', { method: 'POST' }); draw(await api('/makerworld')); }) }, icon('refresh'), t('mw_again'))),
      !s.running && list('mw_l_maybe', d.models.filter(x => !sure(x) && x.folders.length), true), !s.running && list('mw_l_open', d.models.filter(x => !x.folders.length), false), !s.running && list('mw_l_sure', d.models.filter(sure), false)].filter(Boolean));
    if (s.running) setTimeout(async () => { if (box.isConnected && !box.contains(document.activeElement)) draw(await api('/makerworld').catch(() => d)); else if (box.isConnected) box.addEventListener('focusout', async () => draw(await api('/makerworld')), { once: true }); }, 2500);
  };
  draw(d); return box;
}
const originBtn = (e, o, done) => o.can_edit && h('button', { type: 'button', class: 'btn small', onclick: () => editOrigin(e, o, done) }, icon('edit'), t(o.own ? 'edit' : 'or_add'));
function originLine(e, origin) {
  const box = h('div', { class: 'origin-line' });
  const draw = o => {
    const l = o.license, facts = [[t('or_author'), o.author], [t('license'), l && outLink(l.code || l.text, l.url)], [t('source'), o.source && outLink(o.source, o.source_url)]].filter(x => x[1]);
    box.replaceChildren(...facts.map(([k, v]) => h('span', null, h('small', null, k), ' ', v)), ...[o.folder_id && o.folder_id !== e.id && h('small', null, t('or_folder'), ' ', h('a', { href: '#/o/' + o.folder_id }, o.folder)),
      originBtn(e, o, draw)].filter(Boolean));
  };
  draw(origin); return box;
}
async function originPanel(e, box, alive, o) {
  try { o ||= await api(`/files/${e.id}/origin`); } catch { return; }
  if (!alive()) return;
  const list = h('dl', { class: 'info' }), row = (k, ...v) => v[0] && list.append(h('dt', null, t(k)), h('dd', null, ...v.filter(Boolean)));
  const l = o.license, change = originBtn(e, o, r => originPanel(e, box, alive, r));
  row('or_author', o.author && outLink(o.author, o.author_url));
  row('or_account', o.account && outLink(o.account, o.author_url), h('small', null, t('or_account_hint')));
  row('or_company', o.company); row('or_editor', o.editor !== o.author && o.editor); row('copyright', o.copyright);
  row('license', l && outLink(l.code || l.text, l.url), l && licenseTerms(l.code));
  row('source', o.source && outLink(o.source, o.source_url)); row('profile', o.title); row('made_with', o.app); row('camera', o.camera); row('created', o.created);
  const known = o.author || o.account || o.company || o.copyright || l || o.source;
  // Bei Fotos und Texten ist es normal, dass nichts drinsteht
  if (!known && !['mesh', 'gcode', 'cad'].includes(e.kind)) { box.replaceChildren(change || ''); return; }
  box.replaceChildren(h('h3', null, t('origin')), ...[!known && h('p', { class: 'muted small' }, t('or_none')), list.children.length > 0 && list, o.file && h('p', { class: 'muted small' }, t('or_file', o.file)),
    o.folder_id && h('p', { class: 'muted small' }, t('or_folder'), ' ', o.folder), change].filter(Boolean));
}
async function printPanel(e, box, alive) {
  let p; try { p = (await api(`/files/${e.id}/print`)).print; } catch { return; }
  if (!p || !alive()) return;
  const big = [[p.time && duration(p.time), 'print_time'], [p.g && grams(p.g), 'weight'], [p.m && nf(p.m, p.m < 100 ? 1 : 0) + ' m', 'fil_length'], [p.layers && nf(p.layers), 'layers']].filter(x => x[0]);
  const set = h('dl', { class: 'info two' }), fact = (k, v) => v && set.append(h('div', null, h('dt', null, t(k)), h('dd', null, v)));
  fact('layer_height', p.layer && nf(p.layer, 2) + ' mm'); fact('infill', p.infill && [p.infill.replace(/%?$/, ' %'), p.pattern].filter(Boolean).join(', '));
  fact('walls', p.walls && String(p.walls)); fact('supports', p.support == null ? '' : p.support ? t('yes') : t('no'));
  fact('nozzle', p.nozzle && nf(p.nozzle, 2) + ' mm'); fact('bed', p.bed); fact('printer', p.printer); fact('process', p.process); fact('profile', p.title); if (!e.ext.endsWith('.3mf')) fact('made_with', p.app);
  const fil = f => h('li', null, dot(f.color), h('div', null, h('b', null, f.name || f.type || t('filament') + ' ' + f.n), h('small', null, [f.name && f.type, f.temp && nf(f.temp) + ' °C', t('slot', f.n)].filter(Boolean).join(' · '))),
    (f.g || f.m) && h('div', { class: 'amount' }, f.g && h('b', null, grams(f.g)), f.m && h('small', null, nf(f.m, 1) + ' m')));
  const plate = x => h('li', null, x.image && h('img', { src: `/api/v1/files/${e.id}/plates/${x.n}?v=${e.stamp}`, alt: '', loading: 'lazy' }), h('div', null, h('b', null, x.name || t('plate', x.n)),
    (x.time || x.g) && h('span', null, [x.time && duration(x.time), x.g && grams(x.g), x.layers && t('nlayers', nf(x.layers))].filter(Boolean).join(' · ')),
    x.objects.length > 0 && h('small', null, x.objects.slice(0, 12).map(o => (o.count > 1 ? o.count + ' × ' : '') + o.name).join(', ') + (x.objects.length > 12 ? ' …' : ''))));
  box.replaceChildren(...[h('h3', null, t('print_info')), big.length > 0 && h('div', { class: 'big' }, big.map(([v, k]) => h('div', null, h('b', null, v), h('span', null, t(k))))),
    !p.sliced && h('p', { class: 'hint' }, t('not_sliced')), p.filaments.length > 0 && h('h4', null, t(p.filaments.length > 1 ? 'filaments' : 'filament')), p.filaments.length > 0 && h('ul', { class: 'fils' }, p.filaments.map(fil)),
    p.plates.length > 0 && h('h4', null, t(p.plates.length > 1 ? 'plates' : 'on_plate')), p.plates.length > 0 && h('ul', { class: 'plates' }, p.plates.map(plate)), set.children.length > 0 && h('h4', null, t('print_settings')), set].filter(Boolean));
}

function entryList(rows, showPath) {
  const files = rows.filter(r => !r.is_dir), v = prefs.view;
  const open = e => ev => { if (pick) { ev.preventDefault(); ev.currentTarget.closest('.card,.row,tr').querySelector('.pick-box').click(); return; } if (!e.is_dir) { ev.preventDefault(); openViewer(files, files.indexOf(e)); } };
  const link = (e, cls, ...kids) => h('a', { class: cls, href: e.is_dir ? '#/o/' + e.id : downloadUrl(e), draggable: false, onclick: open(e) }, ...kids);
  const where = e => showPath && e.rel.includes('/') ? e.rel.slice(0, e.rel.lastIndexOf('/')) : '';
  const facts = e => e.is_dir ? (e.models ? t('nmodels', e.models) : t('nfiles', e.files)) : bytes(e.size);
  const on = e => pick?.has(e.id) ? ' picked' : '';
  const pub = e => e.published && h('span', { class: 'tag pub' }, icon('check'), t('mw_tag'));
  if (v === 'kacheln') return h('div', { class: 'grid' }, rows.map(e => h('article', { class: 'card' + (e.is_dir ? ' dir' : '') + on(e) }, pickBox(e),
    link(e, 'card-link', thumbArea(e), h('div', { class: 'card-text' }, h('h3', { title: e.name }, e.name), where(e) && h('p', { class: 'where' }, where(e)), e.is_dir && e.teaser && h('p', { class: 'teaser' }, e.teaser),
      h('p', { class: 'facts' }, h('span', { class: 'tag' }, typeName(e)), e.status === 'fehlt' ? h('span', { class: 'bad' }, t('missing')) : facts(e), pub(e), printedTag(e)), tagChips(e), printLine(e))),
    h('div', { class: 'card-tools' }, starBtn(e), quickSlice(e), downloadLink(e, true)))));
  if (v === 'details') return h('div', { class: 'rows' }, rows.map(e => h('article', { class: 'row' + on(e) }, pickBox(e), link(e, 'row-link', thumbArea(e, 'stage mini'),
    h('div', { class: 'row-text' }, h('h3', null, e.name), where(e) && h('p', { class: 'where' }, where(e)), e.teaser && h('p', { class: 'teaser' }, e.teaser),
      h('p', { class: 'facts' }, h('span', { class: 'tag' }, typeName(e)), e.is_dir ? [h('span', null, t('nmodels', e.models)), h('span', null, t('nfiles', e.files))] : '', h('span', null, bytes(e.size)), h('span', null, date(e.mtime)), pub(e), printedTag(e), h('span', { class: 'dims' })), tagChips(e), printLine(e))),
  h('div', { class: 'row-tools' }, starBtn(e), quickSlice(e), downloadLink(e, true)))));
  return h('div', { class: 'table-wrap' }, h('table', { class: 'list' }, h('thead', null, h('tr', null, h('th', null, t('name')), h('th', null, t('type')), h('th', { class: 'num' }, t('size')), h('th', { class: 'num' }, t('changed')), h('th', null))),
    h('tbody', null, rows.map(e => h('tr', { class: on(e) }, h('td', null, h('div', { class: 'name-cell' }, pickBox(e), link(e, 'name', fileIcon(e), h('span', null, e.name, where(e) && h('small', null, where(e)), tagChips(e), printLine(e))))), h('td', null, typeName(e), pub(e) && [' ', pub(e)], printedTag(e) && [' ', printedTag(e)]), h('td', { class: 'num' }, bytes(e.size)), h('td', { class: 'num' }, date(e.mtime)), h('td', { class: 'tools' }, starBtn(e), quickSlice(e), downloadLink(e, true)))))));
}
function viewBar(redraw, reload, canPick) {
  const views = h('div', { class: 'segment', role: 'group', 'aria-label': t('view') }, ['kacheln', 'details', 'liste'].map(v => h('button', { type: 'button', title: t('v_' + v), 'aria-label': t('v_' + v), 'aria-pressed': String(prefs.view === v), onclick: ev => {
    setPref('view', v); views.querySelectorAll('button').forEach(b => b.setAttribute('aria-pressed', String(b === ev.currentTarget))); redraw();
  } }, icon(v), h('span', { class: 'wide' }, t('v_' + v)))));
  return h('div', { class: 'viewbar' }, select(['name', 'neu', 'groesse', 'typ'].map(s => [s, t('s_' + s)]), prefs.sort, v => { setPref('sort', v); reload(); }, t('sort')), views,
    canPick && me.can_write && h('button', { type: 'button', class: 'btn', onclick: () => { setPick(!pick); redraw(); } }, icon('check'), t('select')));
}
function select(opts, value, onchange, label) { return h('select', { 'aria-label': label, onchange: e => onchange(e.target.value) }, opts.map(([v, l]) => h('option', { value: v, selected: v === value }, l))); }

// ------------------------------------------------------------ Seiten
let run = 0, lastHash = '';
// Listenposition merken: je Schritt im Verlauf und je Seite, damit auch die Wegleiste oben dorthin zurückführt
const places = new Map(); let settled = false, viaTrail = false;
history.scrollRestoration = 'manual';
const keepPlace = () => { if (!settled || viewer || (location.hash || '#/') !== lastHash) return; places.set(lastHash, scrollY); if (history.state?.y !== scrollY) history.replaceState({ ...history.state, y: scrollY }, ''); };
let placeTimer; addEventListener('scroll', () => { clearTimeout(placeTimer); placeTimer = setTimeout(keepPlace, 150); }, { passive: true });
addEventListener('click', e => { clearTimeout(placeTimer); keepPlace(); viaTrail = !!e.target.closest?.('.crumbs a'); }, true);
async function route() {
  if (!me) return;
  const hash = location.hash || '#/';
  if (dirtyEditor && hash !== lastHash && !confirm(t('unsaved'))) { history.replaceState(null, '', lastHash); return; }
  const same = hash === lastHash, y = history.state?.y ?? (viaTrail ? places.get(hash) : 0) ?? 0; dirtyEditor = viaTrail = settled = false; lastHash = hash;
  const id = ++run, [path, query] = hash.slice(1).split('?'), p = path.split('/').filter(Boolean), params = new URLSearchParams(query);
  if (shell.q && document.activeElement !== shell.q) shell.q.value = params.get('q') || '';
  if (!same && pick) setPick(false);
  markTree(); markKpi();
  kpis.hidden = ['einstellungen', 'hilfe', 'spenden', 'entwickler', 'update'].includes(p[0]);
  try {
    let page;
    if (p[0] === 'o') page = await folderPage(+p[1], params);
    else if (p[0] === 'liste') page = await listPage(params);
    else if (p[0] === 'doppelt') page = await dupesPage(+params.get('page') || 1);
    else if (p[0] === 'einstellungen') page = await settingsPage(p[1] || 'darstellung');
    else if (p[0] === 'update') page = await updatePage();
    else if (p[0] === 'hilfe') page = helpPage();
    else if (p[0] === 'spenden') page = donatePage();
    else if (p[0] === 'entwickler') page = devPage();
    else page = await homePage();
    if (id !== run) return clearCards(page);
    clearCards(main); const stay = scrollY; main.replaceChildren(page); scrollTo(0, same ? stay : y); settled = true;
  } catch (e) { if (id === run) { clearCards(main); main.replaceChildren(h('p', { class: 'empty' }, e.message)); } }
}
addEventListener('hashchange', () => { if (viewer) closeViewer(true); route(); });
addEventListener('beforeunload', e => { if (dirtyEditor) e.preventDefault(); });

async function homePage() {
  const rows = await api('/folders');
  if (!rows.length) return h('div', { class: 'empty' }, h('p', null, t('no_libs')), me.role === 'admin' && h('a', { class: 'btn primary', href: '#/einstellungen/bibliotheken' }, t('add_lib')));
  if (rows.length === 1) return folderPage(rows[0].id);
  const box = h('div', null); const draw = () => { clearCards(box); box.replaceChildren(entryList(rows)); }; draw();
  return h('div', null, h('div', { class: 'head' }, h('h1', null, t('libraries')), viewBar(draw, draw)), box);
}
async function folderPage(id, params = new URLSearchParams()) {
  // Mit Material oder Druckzeit zeigt der Ordner die passenden Dateien, auch aus seinen Unterordnern
  const on = ['material', 'min_time', 'max_time'].some(k => params.get(k)), page = +params.get('page') || 1;
  const load = () => Promise.all([api(`/folders/${id}?sort=${prefs.sort}`), on ? api('/entries?' + new URLSearchParams({ ...Object.fromEntries(params), under: id, page, per_page: prefs.perPage, sort: prefs.sort })) : null]);
  let [[data, found], m] = await Promise.all([load(), api('/materials?under=' + id)]);
  const box = h('div', null);
  const draw = () => {
    clearCards(box); if (found) return box.replaceChildren(found.total ? entryList(found.entries, true) : h('p', { class: 'empty' }, t('no_print_hits')));
    const e = data.entries, dirs = e.filter(x => x.is_dir), files = e.filter(x => !x.is_dir);
    if (!e.length) return box.replaceChildren(h('p', { class: 'empty' }, t('empty_folder')));
    const part = (label, rows) => rows.length ? [dirs.length && files.length ? h('h2', { class: 'part' }, label, h('small', null, nf(rows.length))) : '', entryList(rows)] : [];
    box.replaceChildren(...part(t('folders'), dirs), ...part(t('files'), files));
  };
  draw();
  const f = data.folder, trail = data.crumbs.slice(0, -1);
  return h('div', null,
    h('nav', { class: 'crumbs', 'aria-label': t('path') }, h('a', { href: '#/' }, t('overview')), trail.map(c => [h('span', null, '/'), h('a', { href: '#/o/' + c.id }, c.name)])),
    h('div', { class: 'head' }, h('div', { class: 'title' }, h('h1', null, f.name), starBtn(f)), h('div', { class: 'head-tools' }, f.files ? downloadLink(f) : '', viewBar(draw, guard(async () => { [data, found] = await load(); draw(); }), true))),
    printFilter(params, m, '#/o/' + id), found && h('p', { class: 'muted', role: 'status' }, t('nhits', found.total) + ' ' + t('with_sub')),
    found ? [box, pager(params, found.total, '#/o/' + id)] : h('div', { class: 'folder' }, descriptionBox(f, data.description, data.entries, !data.makerworld?.models.length), f.rel && marksLine(f), modelLine(f, data), originLine(f, data.origin), box));
}
function descriptionBox(folder, d, entries, foreign) {
  const box = h('section', { class: 'desc' });
  // Beschreibung eines heruntergeladenen Modells: erst in den Dateien nachsehen, sonst nach dem Link fragen
  const fetchDesc = async (link, btn) => {
    if (btn) { btn.disabled = true; btn.textContent = t('mw_fetching'); }
    try { await api(`/folders/${folder.id}/makerworld/fetch`, { method: 'POST', body: { link } }); toast(t('saved')); route(); }
    finally { if (btn) { btn.disabled = false; btn.textContent = t('mw_fetch'); } }
  };
  const askLink = why => {
    const input = h('input', { type: 'text', maxLength: 500, required: true, placeholder: 'https://makerworld.com/de/models/…' });
    dialog(t('mw_fetch'), () => fetchDesc(input.value), h('p', { class: 'muted' }, why), field(t('mw_link'), input), h('p', { class: 'muted small' }, t('mw_fetch_note')), dialogFoot(t('mw_fetch_go'))); input.focus();
  };
  const fetchBtn = () => h('button', { type: 'button', class: 'btn small', onclick: async ev => { try { await fetchDesc('', ev.currentTarget); } catch (x) { if (['mw_ohne_nummer', 'mw_mehrere', 'mw_unbekannt'].includes(x.code)) askLink(x.message); else toast(x.message, { error: true }); } } }, t('mw_fetch'));
  const show = () => {
    dirtyEditor = false;
    if (!d.file && !d.can_edit) { box.hidden = true; return; }
    const body = h('div', { class: 'md' }); body.innerHTML = d.html; // vom Server erzeugt, ohne fremdes HTML
    box.classList.toggle('none', !d.file);
    box.replaceChildren(h('header', null, h('h2', null, d.file || t('description')), d.can_edit && h('div', { class: 'desc-tools' }, !d.file && foreign && folder.models > 0 && folder.rel && fetchBtn(), h('button', { type: 'button', class: 'btn small', onclick: edit }, icon('edit'), d.file ? t('edit') : t('add_desc')))), d.file ? body : h('p', { class: 'muted' }, t('no_desc')), d.file && d.read_only && me.can_write ? h('p', { class: 'muted small' }, t('desc_ro')) : '');
  };
  const edit = () => {
    const ta = h('textarea', { spellcheck: true, 'aria-label': t('description') }); ta.value = d.text || `# ${folder.name}\n\n`;
    const out = h('div', { class: 'md' }); out.innerHTML = d.html;
    let timer; const render = guard(async () => { out.innerHTML = (await api(`/folders/${folder.id}/render`, { method: 'POST', body: { text: ta.value } })).html; });
    const changed = () => { dirtyEditor = true; clearTimeout(timer); timer = setTimeout(render, 350); };
    ta.addEventListener('input', changed);
    const wrap = (a, b = '', dflt = '') => { ta.focus(); const s = ta.value.slice(ta.selectionStart, ta.selectionEnd) || dflt; ta.setRangeText(a + s + b, ta.selectionStart, ta.selectionEnd, 'end'); changed(); };
    const pics = entries.filter(e => e.kind === 'image');
    const save = guard(async () => { d = await api(`/folders/${folder.id}/description`, { method: 'PUT', body: { text: ta.value, version: d.version } }); toast(t('saved')); show(); });
    ta.addEventListener('keydown', e => { if ((e.ctrlKey || e.metaKey) && e.key === 's') { e.preventDefault(); save(); } });
    box.classList.remove('none');
    box.replaceChildren(h('header', null, h('h2', null, d.file || t('description')), h('div', { class: 'edit-tools' },
      h('button', { type: 'button', class: 'btn small', onclick: () => wrap('## ') }, t('heading')), h('button', { type: 'button', class: 'btn small', onclick: () => wrap('**', '**', t('bold')) }, t('bold')), h('button', { type: 'button', class: 'btn small', onclick: () => wrap('- ') }, t('list')), h('button', { type: 'button', class: 'btn small', onclick: () => wrap('[', '](https://)', 'Text') }, t('link')),
      pics.length ? select([['', t('picture')], ...pics.map(p => [p.name, p.name])], '', v => v && wrap(`![${v}](<${v}>)\n`), t('picture')) : '')),
    h('div', { class: 'editor' }, ta, out), h('footer', null, h('button', { type: 'button', class: 'btn primary', onclick: save }, t('save')), h('button', { type: 'button', class: 'btn', onclick: () => { if (!dirtyEditor || confirm(t('unsaved'))) show(); } }, t('cancel'))));
    ta.focus(); if (!d.file) render();
  };
  show(); return box;
}
// Auswahl nach Material und Druckzeit; ohne solche Angaben in der Sammlung bleibt sie weg
const TIMES = [['', 1800], ['', 3600], ['', 7200], ['', 14400], ['', 28800], [28800, '']];
function printFilter(params, m, base = '#/liste') {
  const mat = params.get('material') || '', time = [params.get('min_time') || '', params.get('max_time') || ''].join('-');
  const go = set => { const q = new URLSearchParams(params); q.delete('page'); for (const [k, v] of Object.entries(set)) if (v) q.set(k, v); else q.delete(k); location.hash = base + (q.size ? '?' + q : ''); };
  const mats = m.materials.map(x => [x.name, `${x.name} (${nf(x.n)})`]); if (mat && !m.materials.some(x => x.name === mat)) mats.push([mat, mat]);
  const times = TIMES.map(([a, b]) => [a + '-' + b, b ? t('time_to', duration(b)) : t('time_from', duration(a))]); if (time !== '-' && !times.some(x => x[0] === time)) times.push([time, t('print_time')]);
  if (!mats.length && !m.timed && time === '-') return null;
  return h('div', { class: 'print-filter' }, mats.length > 0 && select([['', t('any_material')], ...mats], mat, v => go({ material: v }), t('material')),
    (m.timed > 0 || time !== '-') && select([['-', t('any_time')], ...times], time, v => { const [a, b] = v.split('-'); go({ min_time: a, max_time: b }); }, t('print_time')), time !== '-' && h('small', { class: 'muted' }, t('time_note')));
}
function pager(params, total, base = '#/liste') {
  const page = +params.get('page') || 1, pages = Math.ceil(total / prefs.perPage), to = n => { const q = new URLSearchParams(params); q.set('page', n); return base + '?' + q; };
  return pages > 1 && h('nav', { class: 'pager' }, page > 1 && h('a', { class: 'btn', href: to(page - 1), 'aria-label': String(page - 1) }, icon('left')), h('span', null, `${page} / ${pages}`), page < pages && h('a', { class: 'btn', href: to(page + 1), 'aria-label': String(page + 1) }, icon('right')));
}
async function listPage(params) {
  const page = +params.get('page') || 1;
  const load = () => { const q = new URLSearchParams(params); q.set('page', page); q.set('per_page', prefs.perPage); q.set('sort', prefs.sort); return api('/entries?' + q); };
  const printable = params.get('projects') || !params.get('kind') || ['mesh', 'gcode'].includes(params.get('kind'));
  let [d, m] = await Promise.all([load(), printable ? api('/materials') : null]); const box = h('div', null);
  const title = params.get('q') ? `„${params.get('q')}“` : params.get('projects') ? t('projects') : params.get('favorites') ? t('favorites') : params.get('tag') ? params.get('tag') : (KPI.find(k => params.get(k[0]) === k[1])?.[2] || t(params.get('kind') || 'all'));
  const draw = () => { clearCards(box); box.replaceChildren(d.total ? entryList(d.entries, true) : h('p', { class: 'empty' }, params.get('favorites') ? t('no_favs') : t('no_hits'))); }; draw();
  return h('div', null, h('div', { class: 'head' }, h('div', { class: 'title' }, h('h1', null, title), h('span', { class: 'muted' }, t('nhits', d.total))), viewBar(draw, guard(async () => { d = await load(); draw(); }), true)),
    d.makerworld && params.get('projects') && h('nav', { class: 'segment pub-filter', 'aria-label': t('mw_tag') }, [['', 'mw_all'], ['true', 'mw_yes'], ['false', 'mw_no']].map(([v, k]) => { const q = new URLSearchParams(params); q.delete('page'); if (v) q.set('published', v); else q.delete('published'); return h('a', { href: '#/liste?' + q, 'aria-current': (params.get('published') || '') === v ? 'page' : null }, t(k)); })), (!params.get('kind') || ['mesh', 'gcode'].includes(params.get('kind'))) && h('nav', { class: 'segment pub-filter', 'aria-label': t('printed') }, [['', 'mw_all'], ['true', 'printed'], ['false', 'not_printed']].map(([v, k]) => { const q = new URLSearchParams(params); q.delete('page'); if (v) q.set('printed', v); else q.delete('printed'); return h('a', { href: '#/liste?' + q, 'aria-current': (params.get('printed') || '') === v ? 'page' : null }, t(k)); })), m && printFilter(params, m), box,
    pager(params, d.total));
}

// Dateien mit gleichem Inhalt: nur ansehen, gelöscht wird hier nichts
async function dupesPage(page) {
  const d = await api('/duplicates?page=' + page), pages = Math.ceil(d.groups / d.per_page), s = d.state;
  const group = g => h('section', { class: 'dupe' }, thumbArea(g.entries[0], 'stage mini'), h('div', null, h('p', { class: 'facts' }, h('span', { class: 'tag' }, typeName(g.entries[0])), h('span', null, t('ncopies', g.count)), h('span', null, bytes(g.size))),
    h('ul', null, g.entries.map((e, i) => h('li', null, h('a', { href: downloadUrl(e), onclick: ev => { ev.preventDefault(); openViewer(g.entries, i); } }, e.name), h('a', { class: 'muted small', href: '#/o/' + e.parent }, icon('folder'), e.rel.includes('/') ? e.rel.slice(0, e.rel.lastIndexOf('/')) : t('main_folder')), h('small', { class: 'muted' }, date(e.mtime)))))));
  const box = h('div', { class: 'dupes' }, h('div', { class: 'head' }, h('div', { class: 'title' }, h('h1', null, t('dupes')), h('span', { class: 'muted' }, d.groups > 0 && t('dupes_sum', nf(d.files), bytes(d.bytes))))), h('p', { class: 'muted' }, t('dupes_text')),
    s.running && h('p', { class: 'scanline', role: 'status' }, t('dupes_run', nf(s.done), nf(s.total))), !d.groups && !s.running && h('p', { class: 'empty' }, t('dupes_none')), d.items.map(group),
    pages > 1 && h('nav', { class: 'pager' }, page > 1 && h('a', { class: 'btn', href: '#/doppelt?page=' + (page - 1), 'aria-label': t('prev') }, icon('left')), h('span', null, `${page} / ${pages}`), page < pages && h('a', { class: 'btn', href: '#/doppelt?page=' + (page + 1), 'aria-label': t('next') }, icon('right'))));
  // Solange noch verglichen wird, nur nachladen, wenn sich etwas geändert hat
  const poll = async () => {
    if (!box.isConnected) return; let n; try { n = await api('/duplicates?page=' + page); } catch { return; }
    if (!box.isConnected) return; if (viewer) return setTimeout(poll, 4000);
    if (n.files !== d.files || !n.state.running) route(); else { const line = box.querySelector('.scanline'); if (line) line.textContent = t('dupes_run', nf(n.state.done), nf(n.state.total)); setTimeout(poll, 4000); }
  };
  if (s.running) setTimeout(poll, 4000);
  return box;
}

// ------------------------------------------------------------ Große Ansicht
let viewer = null;
function openViewer(files, index) {
  const last = document.activeElement;
  const dlg = h('div', { class: 'viewer', role: 'dialog', 'aria-modal': 'true', tabIndex: -1 });
  document.body.append(dlg); document.body.classList.add('locked'); clearTimeout(scanTimer);
  viewer = { dlg, files, index, last }; history.pushState({ viewer: true }, ''); showFile(); dlg.focus();
}
function closeViewer(fromHistory) {
  if (!viewer) return; const v = viewer; viewer = null; v.stage?.dispose(); v.dlg.remove(); document.body.classList.remove('locked'); v.last?.focus?.({ preventScroll: true });
  if (!fromHistory && history.state?.viewer) history.back();
  if (v.changed) setTimeout(() => { if (!viewer && (location.hash || '#/') === lastHash) route(); }, 100); // Marken auch in der Liste zeigen
}
addEventListener('popstate', () => { if (viewer) closeViewer(true); });
addEventListener('keydown', e => {
  if (!viewer || /^(INPUT|SELECT|TEXTAREA)$/.test(e.target.tagName)) return;
  if (e.key === 'Escape') closeViewer(); else if (e.key === 'ArrowLeft') step(-1); else if (e.key === 'ArrowRight') step(1);
  else if (e.key === 'Tab') { const f = [...viewer.dlg.querySelectorAll('button,a[href],select,input')].filter(x => x.offsetParent); const a = f[0], b = f.at(-1); if (e.shiftKey && (document.activeElement === a || document.activeElement === viewer.dlg)) { e.preventDefault(); b.focus(); } else if (!e.shiftKey && document.activeElement === b) { e.preventDefault(); a.focus(); } }
});
function step(d) { const n = viewer.index + d; if (n >= 0 && n < viewer.files.length) { viewer.index = n; showFile(); } }
function showFile() {
  const v = viewer, e = v.files[v.index]; v.stage?.dispose(); v.stage = null;
  const pane = h('div', { class: 'pane' }), tools = h('div', { class: 'pane-tools' }), info = h('dl', { class: 'info' }), print = h('section', { class: 'print-info' }), origin = h('section', { class: 'origin' }), same = h('section', { class: 'origin' });
  const fact = (k, val) => info.append(h('dt', null, t(k)), h('dd', null, val));
  fact('type', typeName(e)); fact('size', bytes(e.size)); fact('changed', dateTime(e.mtime)); if (e.rel.includes('/')) fact('path', e.rel.slice(0, e.rel.lastIndexOf('/')));
  v.dlg.setAttribute('aria-label', e.name);
  v.dlg.replaceChildren(h('div', { class: 'pane-wrap' }, pane, tools, v.index > 0 && iconBtn('left', t('prev'), () => step(-1), 'nav-prev'), v.index < v.files.length - 1 && iconBtn('right', t('next'), () => step(1), 'nav-next')),
    h('aside', { class: 'about' }, h('div', { class: 'about-top' }, starBtn(e), iconBtn('close', t('close'), () => closeViewer())), h('h2', null, e.name),
      h('div', { class: 'actions' }, slicersFor(e).map((s, i) => h('button', { type: 'button', class: 'btn' + (i ? '' : ' primary'), onclick: () => openSlicer(e, s) }, !i && icon('print'), t('open_in', SLICERS[s]))), canOpenLocal(e) && h('button', { type: 'button', class: 'btn', onclick: () => openLocal(e) }, icon('cad'), localLabel()), downloadLink(e), onPhone && (e.kind === 'mesh' || e.kind === 'gcode') && h('p', { class: 'muted small' }, t('phone_hint')), h('a', { class: 'btn ghost', href: '#/o/' + e.parent, onclick: ev => { ev.preventDefault(); const to = '#/o/' + e.parent; closeViewer(true); history.replaceState(null, '', to); route(); } }, icon('folder'), t('open_folder'))), marksLine(e, () => { v.changed = true; }), print, info, same, origin));
  const alive = () => viewer === v && v.files[v.index] === e;
  if (/\.(3mf|gcode|gco|g)$/.test(e.ext)) printPanel(e, print, alive);
  originPanel(e, origin, alive);
  if (['mesh', 'gcode', 'cad', 'archive'].includes(e.kind)) api(`/files/${e.id}/duplicates`).then(rows => { if (alive() && rows.length) same.replaceChildren(h('h3', null, t('same_file')), h('ul', { class: 'same' }, rows.map(r => h('li', null, h('a', { href: '#/o/' + r.parent, onclick: ev => { ev.preventDefault(); closeViewer(true); history.replaceState(null, '', '#/o/' + r.parent); route(); } }, r.rel))))); }).catch(() => {});
  const none = msg => { if (alive()) pane.replaceChildren(h('div', { class: 'none' }, fileIcon(e), programOf(e) && h('p', null, h('strong', null, programOf(e)[0])), h('p', null, msg || t('no_preview')))); };
  const raw = `/api/v1/files/${e.id}/raw`;
  // Bilder, PDF, Videos und Texte behalten das Menü des Browsers
  if (!onPhone && ['mesh', 'gcode', 'cad', 'archive', 'other'].includes(e.kind)) fileMenu(e, pane);
  if (e.kind === 'mesh' || (e.kind === 'gcode' && e.ext !== '.bgcode')) showModel(e, pane, tools, fact, alive, none);
  else if (e.kind === 'image') pane.append(h('img', { class: 'full', src: raw + '?v=' + e.stamp, alt: e.name, onerror: () => none() }));
  else if (e.kind === 'pdf') pane.append(h('iframe', { src: raw, title: e.name }));
  else if (e.kind === 'video') pane.append(h('video', { src: raw, controls: true, onerror: () => none() }));
  else if (e.kind === 'audio') pane.append(h('audio', { src: raw, controls: true }));
  else if (e.kind === 'text' || e.kind === 'markdown') api(`/files/${e.id}/text`).then(d => {
    if (!alive()) return; const doc = h(d.html != null ? 'div' : 'pre', { class: d.html != null ? 'paper md' : 'paper' }); if (d.html != null) doc.innerHTML = d.html; else doc.textContent = d.text;
    pane.replaceChildren(h('div', { class: 'scroll' }, d.cut && h('p', { class: 'muted' }, t('cut')), doc));
  }).catch(x => none(x.message));
  else if (e.kind === 'archive') api(`/files/${e.id}/archive`).then(d => { if (alive()) pane.replaceChildren(h('div', { class: 'scroll' }, h('div', { class: 'paper' }, h('p', null, t('nfiles', d.total)), h('ul', { class: 'zip' }, d.items.map(i => h('li', null, h('span', null, i.name), h('small', null, bytes(i.size))))), d.total > d.items.length && h('p', null, t('more_files', d.total - d.items.length))))); }).catch(x => none(x.message));
  else if (e.kind === 'cad' && e.cover) pane.append(h('div', { class: 'cad-view' }, h('img', { src: e.cover.image, alt: e.name, onerror: () => none() }), h('p', { class: 'muted' }, fileIcon(e), t('cad_image', programOf(e)?.[0] || 'CAD'))));
  else none();
}
async function showModel(e, pane, tools, fact, alive, none) {
  const busy = h('div', { class: 'spinner', role: 'status', 'aria-label': t('loading') }); pane.append(busy);
  const url = `/api/v1/files/${e.id}/geometry?g=2&v=${e.stamp}`;
  try {
    if (!webglOk()) throw new Error(t('no_preview'));
    const data = await loadGeometry(url); if (!alive()) return data.geo.dispose();
    const s = viewer.stage = new Viewer(pane, { color: prefs.modelColor, dark: isDark() }); s.show(data); busy.remove();
    const m = data.meta; fact(e.kind === 'gcode' ? 'area' : 'dims', m.size.map(x => nf(x, 1)).join(' × ') + ' mm');
    const toggle = (label, on, fn) => { const b = h('button', { type: 'button', class: 'btn small', 'aria-pressed': String(on), onclick: () => { on = !on; b.setAttribute('aria-pressed', String(on)); fn(on); } }, label); return b; };
    tools.append(h('button', { type: 'button', class: 'btn small', onclick: () => s.reset() }, t('reset')), h('button', { type: 'button', class: 'btn small', onclick: () => s.reset(0, 1.5) }, t('top')), toggle(t('grid'), true, x => s.setGrid(x)));
    if (e.kind === 'gcode') {
      const ls = s.layers(), out = h('output', null); fact('layers', nf(ls.length));
      const set = i => { s.setEnd(ls[i].end); out.textContent = `${t('layer')} ${i + 1} / ${ls.length} · ${nf(ls[i].z, 2)} mm`; };
      tools.append(h('label', { class: 'layers' }, out, h('input', { type: 'range', min: '0', max: String(ls.length - 1), value: String(ls.length - 1), 'aria-label': t('layer'), oninput: ev => set(+ev.target.value) }))); set(ls.length - 1); return;
    }
    fact('volume', nf(m.vol / 1000, 1) + ' cm³'); fact('triangles', nf(m.tri));
    tools.append(toggle(t('wire'), false, x => s.setWire(x)));
    if (m.n < m.tri) {
      const full = async () => { btn.disabled = true; btn.textContent = t('loading'); try { const f = await loadGeometry(url + '&full=true'); if (alive()) s.show(f, true); else f.geo.dispose(); btn.remove(); } catch (x) { btn.textContent = x.message; } };
      const btn = h('button', { type: 'button', class: 'btn small', onclick: full }, t('full_res')); tools.append(btn); if (m.tri <= 1_000_000) full();
    }
  } catch (x) { none(x.message); }
}

// ------------------------------------------------------------ Einstellungen
async function settingsPage(tab) {
  const tabs = [['darstellung', 'design', designTab], ['slicer', 'slicer', slicerTab], ...(desktop ? [] : [['konto', 'account', accountTab]]), ['api', 'api', apiTab], ...(me.role === 'admin' ? [['bibliotheken', 'libraries', libsTab], ['makerworld', 'mw', makerworldTab], ...(desktop ? [] : [['benutzer', 'users', usersTab]]), ['system', 'sys', systemTab]] : [])];
  const cur = tabs.find(x => x[0] === tab) || tabs[0];
  return h('div', { class: 'settings' }, h('nav', { class: 'tabs', 'aria-label': t('settings') }, h('h1', null, t('settings')), tabs.map(([id, k]) => h('a', { href: '#/einstellungen/' + id, class: id === cur[0] ? 'on' : '', 'aria-current': id === cur[0] ? 'page' : null }, t(k)))), h('section', { class: 'panel' }, h('h2', null, t(cur[1])), await cur[2]()));
}
function radios(key, opts) {
  return h('div', { class: 'segment', role: 'radiogroup' }, opts.map(([v, l]) => h('button', { type: 'button', role: 'radio', 'aria-checked': String(prefs[key] === v), onclick: ev => { setPref(key, v); ev.currentTarget.parentNode.querySelectorAll('button').forEach(b => b.setAttribute('aria-checked', String(b === ev.currentTarget))); } }, l)));
}
const opt = (label, control, hint) => h('div', { class: 'opt' }, h('div', null, h('span', null, label), hint && h('small', { class: 'muted' }, hint)), control);
function colors(key) {
  const list = ['#f28c1e', '#f2c200', '#4caf6e', '#1fa3a3', '#3b8eea', '#8b6be8', '#e0567a', '#9aa5b1'];
  const custom = h('input', { type: 'color', value: prefs[key], 'aria-label': t(key === 'accent' ? 'accent' : 'model_color'), oninput: e => { setPref(key, e.target.value); mark(); } });
  const box = h('div', { class: 'swatches' }, list.map(c => h('button', { type: 'button', style: { '--c': c }, 'data-c': c, 'aria-label': c, onclick: () => { setPref(key, c); custom.value = c; mark(); } })), custom);
  const mark = () => box.querySelectorAll('button').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.c === prefs[key]))); mark(); return box;
}
function designTab() {
  const size = h('input', { type: 'range', min: '160', max: '420', step: '10', value: String(prefs.cardSize), 'aria-label': t('card_size'), oninput: e => setPref('cardSize', +e.target.value) });
  return h('div', null, opt(t('theme'), radios('theme', [['system', t('system')], ['light', t('light')], ['dark', t('dark')]])), opt(t('accent'), colors('accent')), opt(t('language'), select([['auto', t('system')], ...LANGS], prefs.lang, guard(async v => { setPref('lang', v); await setLang(v); shell(); route(); }), t('language'))),
    opt(t('view'), radios('view', ['kacheln', 'details', 'liste'].map(v => [v, t('v_' + v)]))), opt(t('card_size'), size), opt(t('per_page'), select(['24', '48', '96', '192'].map(n => [n, n]), String(prefs.perPage), v => setPref('perPage', +v), t('per_page'))),
    opt(t('previews'), radios('previews', [['3d', t('p_3d')], ['bild', t('p_bild')], ['aus', t('p_aus')]]), t('previews_hint')), opt(t('spin'), radios('spin', ['zeigen', 'immer', 'nie'].map(v => [v, t('sp_' + v)]))), opt(t('model_color'), colors('modelColor')));
}
function slicerTab() {
  const list = Object.entries(SLICERS), best = h('div', null), extra = h('div', null);
  const paint = () => {
    const on = list.filter(([k]) => prefs.slicers.includes(k));
    best.replaceChildren(...(on.length > 1 ? [opt(t('slicer_pref'), radios('slicer', on), t('slicer_pref_hint'))] : []));
    const creality = prefs.slicers.includes('creality') && !onPhone ? [h('h3', null, SLICERS.creality), h('div', { class: 'prose' }, (desktop ? [t('direct_desktop', SLICERS.creality)] : t('creality_help')).map(x => h('p', null, x)))] : [];
    extra.replaceChildren(...creality, ...(prefs.slicers.includes('anycubic') && !onPhone ? [h('h3', null, SLICERS.anycubic), h('div', { class: 'prose' }, desktop ? h('p', null, t('direct_desktop', SLICERS.anycubic)) : [h('p', null, t('any_once')), h('ol', null, t('any_steps').map(x => h('li', null, x)))]), !desktop && h('pre', { class: 'compose' }, h('code', null, ANYCUBIC_LINK)), !desktop && h('button', { type: 'button', class: 'btn', onclick: () => copy(ANYCUBIC_LINK) }, t('copy')), !desktop && h('p', { class: 'muted small' }, t('any_note')), !desktop && h('p', { class: 'muted small' }, t('any_fail'))].filter(Boolean) : []));
  };
  const boxes = h('div', { class: 'checks', role: 'group', 'aria-label': t('slicer_show') }, list.map(([k, name]) => h('label', null, h('input', { type: 'checkbox', checked: prefs.slicers.includes(k), onchange: e => {
    const now = list.map(([x]) => x).filter(x => x === k ? e.target.checked : prefs.slicers.includes(x));
    setPref('slicers', now);
    if (now.length && !now.includes(prefs.slicer)) setPref('slicer', now[0]);
    paint();
  } }), name)));
  const text = h('div', { class: 'prose', hidden: !prefs.openLocal }, t(desktop ? 'open_with_help' : 'open_local_help').map(x => h('p', null, x)), !desktop && h('pre', { class: 'compose' }, h('code', null, t('open_local_link'))));
  const other = h('div', { class: 'checks' }, h('label', null, h('input', { type: 'checkbox', checked: prefs.openLocal === true, onchange: e => { setPref('openLocal', e.target.checked); text.hidden = !e.target.checked; } }), localLabel()));
  paint();
  return h('div', null, onPhone && h('p', null, t('phone_hint')), opt(t('slicer_show'), boxes, t('slicer_show_hint')), !onPhone && opt(t('other_programs'), other, t(desktop ? 'open_with_hint' : 'open_local_hint')), !onPhone && text, best, extra, h('h3', null, t('slicer_help')), h('div', { class: 'prose' }, slicerHelp().map(x => h('p', null, x))));
}
function form(fields, label, submit) { return h('form', { class: 'form', onsubmit: e => { e.preventDefault(); guard(submit)(e.target); } }, fields, h('div', null, h('button', { class: 'btn primary' }, label))); }
function accountTab() {
  const a = h('input', { type: 'password', autocomplete: 'current-password', required: true }), b = h('input', { type: 'password', autocomplete: 'new-password', required: true, minLength: 8 });
  return form([h('p', null, h('strong', null, me.name), ' · ', t(me.role)), field(t('old_pw'), a), field(t('new_pw'), b, t('pw_rule')), h('p', { class: 'muted small' }, t('pw_tokens'))], t('change_pw'), async f => { await api('/me/password', { method: 'POST', body: { old: a.value, new: b.value } }); f.reset(); toast(t('saved')); });
}
async function copy(text) { try { await navigator.clipboard.writeText(text); } catch { const x = h('textarea', null); x.value = text; document.body.append(x); x.select(); document.execCommand('copy'); x.remove(); } toast(t('copied')); }
async function apiTab() {
  const box = h('div', null), fresh = h('div', null), name = h('input', { required: true, maxLength: 60, placeholder: t('token_name') });
  const scope = select([['lesen', t('lesen')], ...(me.role === 'leser' ? [] : [['schreiben', t('schreiben')]])], 'lesen', () => {}, t('scope')), days = select([...['30', '90', '365'].map(n => [n, t('days', n)]), ['', t('forever')]], '90', () => {}, t('expires'));
  const load = async () => {
    const rows = await api('/tokens');
    box.replaceChildren(rows.length ? h('div', { class: 'items' }, rows.map(r => h('div', { class: 'item' }, h('div', null, h('strong', null, r.name), h('p', { class: 'muted' }, h('code', null, r.hint), ` · ${t(r.scope)} · ${r.expires ? t('until', date(r.expires)) : t('forever')} · ${t('last_used')}: ${r.last_used ? dateTime(r.last_used) : t('never')}`)), h('button', { type: 'button', class: 'btn small danger', onclick: guard(async () => { if (confirm(t('revoke_q', r.name))) { await api('/tokens/' + r.id, { method: 'DELETE' }); load(); } }) }, t('revoke'))))) : h('p', { class: 'muted' }, t('no_tokens')));
  };
  await load();
  return h('div', null, h('p', { class: 'muted' }, t('api_text')), form([field(t('name'), name), field(t('scope'), scope), field(t('expires'), days)], t('create_token'), async f => {
    const r = await api('/tokens', { method: 'POST', body: { name: name.value.trim(), scope: scope.value, days: days.value ? +days.value : null } });
    fresh.replaceChildren(h('div', { class: 'fresh' }, !desktop && h('img', { class: 'qr', alt: 'QR', src: 'data:image/svg+xml,' + encodeURIComponent(r.qr) }), h('div', null, h('p', null, t('token_once')), h('code', { class: 'token' }, r.token), h('button', { type: 'button', class: 'btn', onclick: () => copy(r.token) }, t('copy'))))); f.reset(); load();
  }), fresh, box, h('p', null, h('a', { href: '/api/openapi.json', target: '_blank' }, t('api_doc'))));
}
async function libsTab() {
  const box = h('div', { class: 'libs' });
  const load = async () => {
    const rows = await api('/libraries');
    box.replaceChildren(h('div', { class: 'items' }, rows.map(r => {
      const nm = h('input', { value: r.name, required: true, maxLength: 80 }), ex = h('textarea', { rows: 3 }); ex.value = r.excludes;
      return h('details', { class: 'item lib' }, h('summary', null, h('strong', null, r.name), h('p', { class: 'muted' }, h('code', null, r.path), ` · ${r.status === 'fehlt' ? t('missing') : `${t('nfiles', r.files || 0)}, ${bytes(r.size || 0)}`} · ${r.writable ? t('writable') : t('readonly')} · ${r.scanned ? t('scanned', dateTime(r.scanned)) : t('not_scanned')}`)),
        form([field(t('lib_name'), nm), field(t('excludes'), ex)], t('save'), async () => { await api('/libraries/' + r.id, { method: 'PATCH', body: { name: nm.value.trim(), excludes: ex.value } }); toast(t('saved')); after(); }),
        h('button', { type: 'button', class: 'btn small danger', onclick: guard(async () => { if (confirm(t('del_lib_q', r.name))) { await api('/libraries/' + r.id, { method: 'DELETE' }); after(); } }) }, t('remove')));
    })));
  };
  const after = () => { load(); setTimeout(() => watchScan(true), 400); };
  box.reload = guard(load); await load();
  const PLACES = ['downloads', 'documents', 'desktop'];
  const netPath = () => { const i = h('input', { required: true, maxLength: 1000, spellcheck: 'false' }); return form([field(t('net_path'), i, t('net_hint'))], t('net_go'), () => browse(i.value)); };
  const picker = h('div', { class: 'picker', hidden: true }), nm = h('input', { required: true, maxLength: 80 });
  const browse = guard(async p => {
    const d = await api('/fs?path=' + encodeURIComponent(p || '')); picker.hidden = false; nm.value = d.parent != null && d.path ? d.path.split(/[\\/]/).filter(Boolean).pop() : '';
    if (!desktop && !d.path && !d.dirs.length) { picker.replaceChildren(h('p', null, t('nothing_mounted')), nasExamples()); return; }
    picker.replaceChildren(h('p', null, d.choose ? h('code', null, d.path) : t('pick_folder')), h('ul', null, d.parent != null && h('li', null, h('button', { type: 'button', onclick: () => browse(d.parent) }, icon('left'), t('up'))), d.dirs.map(x => h('li', null, h('button', { type: 'button', onclick: () => browse(x.path) }, icon('folder'), PLACES.includes(x.place) ? t('place_' + x.place) : x.name)))),
      desktop && !d.path ? netPath() : '',
      d.dirs.length ? '' : h('p', { class: 'muted small' }, t('no_subdirs')), !d.choose ? '' : form([field(t('lib_name'), nm)], t('choose'), async () => { await api('/libraries', { method: 'POST', body: { name: nm.value.trim(), path: d.path } }); picker.hidden = true; after(); }));
  });
  if (!box.querySelector('.lib')) browse('');
  return h('div', null, h('p', { class: 'muted' }, t('lib_text')), box, h('button', { type: 'button', class: 'btn', onclick: () => browse('') }, icon('folder'), t('add_lib')), picker,
    !desktop && h('details', { class: 'missing' }, h('summary', null, t('folder_missing')), h('p', null, t('nas_text')), nasExamples()));
}
async function usersTab() {
  const box = h('div', null), roles = ['leser', 'bearbeiter', 'admin'].map(r => [r, t(r)]);
  const load = async () => {
    const rows = await api('/users'), patch = (r, body) => guard(async () => { try { await api('/users/' + r.id, { method: 'PATCH', body }); toast(t('saved')); } finally { load(); } })();
    box.replaceChildren(h('div', { class: 'items' }, rows.map(r => h('div', { class: 'item' }, h('div', null, h('strong', null, r.name), !r.active && h('span', { class: 'bad' }, ' ' + t('blocked'))), h('div', { class: 'item-tools' }, select(roles, r.role, v => patch(r, { role: v }), t('role')),
      h('button', { type: 'button', class: 'btn small', onclick: () => pwForm(r) }, t('set_pw')),
      r.id !== me.id && [h('button', { type: 'button', class: 'btn small', onclick: () => patch(r, { active: !r.active }) }, r.active ? t('block') : t('unblock')), h('button', { type: 'button', class: 'btn small danger', onclick: guard(async () => { if (confirm(t('del_user_q', r.name))) { await api('/users/' + r.id, { method: 'DELETE' }); load(); } }) }, t('remove'))])))));
    function pwForm(r) { const i = h('input', { type: 'password', required: true, minLength: 8, autocomplete: 'new-password' }); const f = form([field(t('set_pw_q', r.name), i, t('pw_tokens_user'))], t('save'), async () => { await api('/users/' + r.id, { method: 'PATCH', body: { password: i.value } }); toast(t('saved')); load(); }); box.querySelector('.form')?.remove(); box.append(f); i.focus(); }
  };
  await load(); const n = h('input', { required: true, maxLength: 60, autocomplete: 'off' }), p = h('input', { type: 'password', required: true, minLength: 8, autocomplete: 'new-password' }), ro = select(roles, 'leser', () => {}, t('role'));
  return h('div', null, h('p', { class: 'muted' }, t('roles_text')), box, h('h3', null, t('add_user')), form([field(t('user'), n), field(t('password'), p, t('pw_rule')), field(t('role'), ro)], t('add_user'), async f => { await api('/users', { method: 'POST', body: { name: n.value.trim(), password: p.value, role: ro.value } }); f.reset(); load(); }));
}
async function systemTab() {
  const [s, scan] = await Promise.all([api('/settings'), api('/scan')]);
  const num = (k, min, max) => h('input', { type: 'number', min: String(min), max: String(max), value: String(s[k]), required: true, name: k }), txt = k => h('input', { value: s[k], name: k }), ex = h('textarea', { rows: 8 }); ex.value = s.excludes;
  const f = { scan_minutes: num('scan_minutes', 0, 10080), max_model_mb: num('max_model_mb', 1, 4000), public_url: txt('public_url'), desc_name: txt('desc_name') }; f.public_url.placeholder = location.origin;
  return h('div', null, form([field(t('scan_minutes'), f.scan_minutes), field(t('max_model'), f.max_model_mb), field(t('desc_name'), f.desc_name), !desktop && field(t('public_url'), f.public_url, t('public_url_hint')), field(t('excludes'), ex)], t('save'), async () => {
    await api('/settings', { method: 'PUT', body: { scan_minutes: +f.scan_minutes.value, max_model_mb: +f.max_model_mb.value, public_url: f.public_url.value.trim(), desc_name: f.desc_name.value.trim(), excludes: ex.value } }); toast(t('saved'));
  }), scan.warnings?.length ? [h('h3', null, t('warnings')), scan.skipped > scan.warnings.length && h('p', null, t('skipped', nf(scan.skipped))), h('ul', null, scan.warnings.map(w => h('li', null, h('code', null, w.path), ' ', w.stuck ? t('no_answer') : w.why))), h('p', { class: 'muted small' }, t('cloud_hint'))] : '');
}
const HELPER = `  update:
    image: ghcr.io/ossilampe/stl-copilot:latest
    container_name: stl-copilot-update
    restart: unless-stopped
    command: python -m app.update
    user: "0:0"
    network_mode: none
    security_opt:
      - no-new-privileges:true
    volumes:
      - daten:/data
      - /var/run/docker.sock:/var/run/docker.sock`;
function markUpdate(u) {
  document.querySelector('.menu > .btn')?.classList.toggle('news', u.newer); document.querySelector('.m-update .badge')?.remove();
  if (u.newer) document.querySelector('.m-update')?.append(h('span', { class: 'badge' }, u.latest));
}
async function updatePage(force) {
  const u = await api('/update' + (force ? '?force=true' : '')), box = h('div', { class: 'prose page' });
  const again = guard(async e => { const b = e.currentTarget; b.disabled = true; try { box.replaceWith(await updatePage(true)); } finally { b.disabled = false; } });
  const found = !u.check ? t('up_off') : u.error ? t('up_nocheck') : u.newer ? t('up_newer', u.latest) : t('up_current');
  if (force) { toast(found); markUpdate(u); }
  const status = h('p', { class: 'up-state', role: 'status' });
  const go = h('button', { type: 'button', class: 'btn primary', onclick: guard(async () => {
    go.disabled = true; status.textContent = t('up_running');
    try { await api('/update', { method: 'POST' }); } catch (x) { go.disabled = false; status.textContent = ''; throw x; }
    follow(Date.now());
  }) }, icon('download'), t('up_go', u.latest));
  // Während des Updates ist der Server kurz weg, danach meldet er die neue Version
  const follow = async t0 => {
    while (box.isConnected) {
      await new Promise(r => setTimeout(r, 2500));
      let now = null; try { now = await (await fetch('/api/v1/status', { cache: 'no-store' })).json(); } catch { continue; }
      if (now.version && now.version !== u.version) { status.textContent = t('up_done', now.version); setTimeout(() => location.reload(), 1500); return; }
      let s = null; try { s = await api('/update'); } catch { continue; }
      if (s.state === 'fehler' || (s.state !== 'laeuft' && Date.now() - t0 > 20000)) {
        go.disabled = false; status.replaceChildren(t(s.state === 'fehler' ? 'up_failed' : 'up_same')); if (s.text) box.append(h('details', null, h('summary', null, t('up_log')), h('pre', { class: 'compose' }, s.text))); return;
      }
    }
  };
  box.append(h('h1', null, t('update')), h('dl', { class: 'versions' }, h('div', null, h('dt', null, t('up_installed')), h('dd', null, u.version)), h('div', null, h('dt', null, t('up_latest')), h('dd', null, u.latest || '–'))),
    h('div', { class: 'notice' + (!u.check || u.error ? '' : u.newer ? ' new' : ' ok'), role: 'status' }, h('strong', null, found), u.checked ? h('span', { class: 'muted small' }, t('up_checked', dateTime(u.checked))) : ''),
    h('div', { class: 'up-tools' }, u.newer && u.desktop ? h('a', { class: 'btn primary', href: u.setup, target: '_blank', rel: 'noopener noreferrer' }, icon('download'), t('up_go', u.latest)) : u.newer && u.helper ? go : '', u.check ? h('button', { type: 'button', class: 'btn', onclick: again }, icon('refresh'), t('up_again')) : '', h('a', { class: 'btn ghost', href: desktop ? PROJECT_WINDOWS : PROJECT, target: '_blank', rel: 'noopener noreferrer' }, t('up_page'))), status,
    ...(u.helper || u.desktop ? [h('p', { class: 'muted' }, t('up_ready'))] : [h('h2', null, t('up_setup')), h('p', null, t('up_setup_text')), h('pre', { class: 'compose' }, h('code', null, HELPER)), h('p', { class: 'muted small' }, t('up_setup_note')), h('p', null, t('up_manual'))]));
  if (u.state === 'laeuft') { go.disabled = true; status.textContent = t('up_running'); setTimeout(() => follow(Date.now()), 0); }
  return box;
}
const helpPage = () => h('div', { class: 'prose page' }, h('h1', null, t('help')), helpTexts().map(([title, ps]) => [h('h2', null, title), ps.map(p => h('p', null, p))]));
const donatePage = () => h('div', { class: 'prose page' }, h('h1', null, t('thanks_h')), h('p', null, t('thanks')), ...(onPhone ? [h('p', null, h('a', { class: 'btn primary', href: DONATE, target: '_blank', rel: 'noopener noreferrer' }, icon('heart'), t('thanks_go'))), h('p', { class: 'muted' }, t('thanks_note'))]
  // Der PayPal-Link ist ein QR-Code-Link: am PC führt er nur zur Werbeseite für die App
  : [h('h2', null, t('thanks_go')), h('img', { class: 'qr', src: 'paypal-qr.svg', alt: t('thanks_scan'), width: 220, height: 220 }), h('p', null, t('thanks_scan'))]));
const devPage = () => h('div', { class: 'prose page' }, h('h1', null, t('developer')), h('p', null, t('dev_text')), h('p', null, h('a', { href: GITHUB, target: '_blank', rel: 'noopener noreferrer' }, 'github.com/ossilampe')), h('p', null, h('a', { class: 'btn primary', href: MAILTO }, icon('mail'), t('write_mail'))), h('p', { class: 'muted' }, MAIL), h('p', null, `${t('version')} ${version}`), h('p', null, h('a', { href: '/api/openapi.json', target: '_blank' }, t('api_doc'))), h('h2', null, t('licenses')), h('ul', null, ['three.js (MIT)', 'FastAPI, Starlette, Pydantic (MIT/BSD)', 'NumPy, lxml (BSD)', 'Pillow (MIT-CMU)', 'markdown-it-py (MIT)', 'pypdfium2 / PDFium (Apache-2.0/BSD)', 'cascadio / Open CASCADE (LGPL-2.1)', 'fast-simplification (MIT)', 'segno (BSD)'].map(x => h('li', null, x))));

// Als Windows-Programm öffnen sich Links nach außen im normalen Browser statt in diesem Fenster
document.addEventListener('click', e => {
  const a = desktop && e.target.closest?.('a[href]');
  if (!a || !(a.protocol === 'mailto:' || (/^https?:$/.test(a.protocol) && a.origin !== location.origin))) return;
  e.preventDefault(); guard(() => api('/open-link', { method: 'POST', body: { url: a.href } }))();
}, true);

start();
