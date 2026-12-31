import { getLang, t } from './i18n.js';
import { active, api, app, applyPrefs, ask, badge, btn, cals, cats, catsOf, COLORS, date, dateTime, dot, dueText, entries, ERRORS, field, guard, h, icon, iconBtn, isOn, me, openDialog, ordered, prefs, PW_RULE, select, setGroups, setMe, setPref, setTool, tint, toast, tool, toolOf, TOOLS } from './basis.js';
import { importDialog, linkDialog, linkMark, linkTiles, yamlSettings } from './links.js';
import { chooseList, newShop, shopDialog } from './einkauf.js';
import { importNotes, notesYaml } from './notizen.js';
import { calendarPage, eventDialog, listsPage, nowText, today, whenText } from './termine.js';
let version = '';
addEventListener('abgemeldet', () => { setMe(null); start(); });

// ------------------------------------------------------------ Start und Anmeldung
async function start() {
  let st;
  try { st = await api('/status'); } catch (e) { app.replaceChildren(h('main', { class: 'gate' }, h('div', { class: 'gate-box' }, h('p', null, e.message), btn(t('Erneut versuchen'), start)))); return; }
  version = st.version; let who = null;
  if (!st.setup) { try { who = await api('/me'); } catch (e) { if (e.code === 'netz') toast(e.message, { error: true }); } }
  setMe(who);
  if (!me) return gate(st.setup);
  if (me.must_change) return newPassword();
  shell(); route();
  if (me.role === 'admin') api('/update').then(markUpdate).catch(() => {});
}
function gateBox(title, text, fields, label, submit, extra) {
  const err = h('p', { class: 'form-error', role: 'alert' });
  app.replaceChildren(h('main', { class: 'gate' }, h('form', { class: 'gate-box', onsubmit: async e => { e.preventDefault(); err.textContent = ''; try { await submit(); start(); } catch (x) { err.textContent = x.message; } } },
    h('img', { src: 'logo.svg', alt: '', width: 56, height: 56 }), h('h1', null, title), text && h('p', { class: 'muted' }, text), fields, err, h('button', { class: 'btn primary' }, label), extra)));
  app.querySelector('input').focus();
}
function gate(setup) {
  const name = h('input', { name: 'username', autocomplete: 'username', required: true, maxLength: 60 });
  const pw = h('input', { name: 'password', type: 'password', autocomplete: setup ? 'new-password' : 'current-password', required: true, minLength: setup ? 8 : 1 });
  gateBox(setup ? t('Willkommen') : 'One Copilot', setup && t('Lege den ersten Zugang an. Er ist zugleich der Admin und kann weitere Benutzer anlegen.'), [field(t('Benutzername'), name), field(t('Passwort'), pw, setup && t(PW_RULE))], setup ? t('Zugang anlegen') : t('Anmelden'),
    () => api(setup ? '/setup' : '/login', { method: 'POST', body: { name: name.value.trim(), password: pw.value } }),
    !setup && h('details', { class: 'forgot' }, h('summary', null, t('Passwort vergessen?')), h('p', { class: 'muted small' }, t('Der Admin kann ein neues setzen. Geht das nicht, hilft dieser Befehl auf dem Server:')), h('code', { class: 'token' }, 'docker exec -it one-copilot verwaltung passwort NAME')));
}
function newPassword() {
  const a = h('input', { type: 'password', autocomplete: 'new-password', required: true, minLength: 8 }), b = h('input', { type: 'password', autocomplete: 'new-password', required: true, minLength: 8 });
  gateBox(t('Neues Passwort'), t('Hallo {0}, bitte vergib jetzt dein eigenes Passwort.', me.name), [field(t('Neues Passwort'), a, t(PW_RULE)), field(t('Wiederholen'), b)], t('Speichern'), async () => { if (a.value !== b.value) throw new Error(t('Die Passwörter sind verschieden.')); await api('/me/password', { method: 'POST', body: { new: a.value } }); });
}

// ------------------------------------------------------------ Rahmen
let main, navBox, search;
function shell() {
  search = h('input', { type: 'search', placeholder: t('Alles durchsuchen'), 'aria-label': t('Suchen') });
  let timer; search.addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(() => { const v = search.value.trim(); if (v) location.hash = '#/suche/' + encodeURIComponent(v); else if (location.hash.startsWith('#/suche')) location.hash = '#/'; }, 250); });
  const pop = h('div', { class: 'popover', hidden: true }, h('div', { class: 'who' }, h('strong', null, me.name), h('span', { class: 'muted' }, me.role === 'admin' ? t('Admin') : t('Benutzer'))),
    h('a', { href: '#/einstellungen' }, t('Einstellungen')),
    h('div', { class: 'pop-tools' }, active().map(id => h('a', { href: '#/einstellungen/' + id }, icon(TOOLS[id].icon), t(TOOLS[id].name)))),
    h('div', { class: 'pop-theme', onclick: e => e.stopPropagation() }, h('span', { class: 'muted small' }, t('Design')), choice(prefs.theme, THEMES(), v => { setPref('theme', v); if (main.querySelector('.settings')) route(); })),
    me.role === 'admin' && h('a', { href: '#/update', class: 'm-update' }, t('Update')), h('a', { href: '#/hilfe' }, t('Hilfe')), h('a', { href: '#/unterstuetzen', class: 'pop-heart' }, icon('herz'), t('Entwickler unterstützen')),
    h('button', { type: 'button', onclick: guard(async () => { await api('/logout', { method: 'POST' }); setMe(null); location.hash = ''; start(); }) }, t('Abmelden')));
  const menuBtn = h('button', { type: 'button', class: 'btn', 'aria-haspopup': 'true', 'aria-label': t('Menü'), onclick: e => { e.stopPropagation(); pop.hidden = !pop.hidden; } }, icon('menu'), h('span', { class: 'wide' }, t('Menü')));
  document.onclick = () => { pop.hidden = true; };
  navBox = h('nav', { 'aria-label': t('Bereiche') }); main = h('main', { tabIndex: -1 });
  const closeSide = () => document.body.classList.remove('side-open');
  app.replaceChildren(h('header', { class: 'bar' }, iconBtn('side', t('Bereiche'), () => document.body.classList.toggle('side-open'), 'only-narrow'),
    h('a', { class: 'brand', href: '#/', 'aria-label': t('One Copilot, Übersicht') }, h('img', { src: 'logo.svg', alt: '', width: 32, height: 32 }), h('span', { class: 'wide' }, 'One Copilot')),
    h('div', { class: 'search' }, icon('search'), search), h('div', { class: 'menu' }, menuBtn, pop)),
  h('div', { class: 'body' }, h('aside', { class: 'side', onclick: e => { if (e.target.closest('a')) closeSide(); } }, navBox), h('div', { class: 'shade', onclick: closeSide }), h('div', { class: 'content' }, main)));
}
export async function loadNav() {
  const o = await api('/overview?now=' + nowText()); setGroups(o);
  const link = (href, mark, text, count, late) => h('a', { class: 'side-link', href }, mark, h('span', null, text), count > 0 && h('small', { class: late ? 'late' : '', title: late ? t('{0} überfällig', late) : null }, count));
  // Nur unter dem geöffneten Tool stehen seine Kategorien; auf Mobilgeräten blendet style.css sie aus
  const open = location.hash.split('/')[1], below = id => id === open && TOOLS[id].kind ? [h('div', { class: 'side-sub' }, catsOf(id).map(c => link(`#/${id}/${c.id}`, dot(c), c.name, c.count)), h('button', { type: 'button', class: 'side-link', onclick: () => categoryDialog(x => x && route(), id) }, icon('plus'), h('span', null, t('Neue Kategorie'))))] : [];
  navBox.replaceChildren(link('#/', icon('start'), t('Übersicht')), ...active().flatMap(id => [link('#/' + id, h('span', { class: 'side-icon', style: { '--c': tool(id).color } }, icon(TOOLS[id].icon)), t(TOOLS[id].name), o.tools[id].count, o.tools[id].late), ...below(id)]),
    h('h2', null, t('Gelöscht')), link('#/archiv', icon('archive'), t('Archiv'), o.totals.archiv));
  const cur = '#/' + (location.hash.split('/')[1] || ''), full = location.hash || '#/', links = [...navBox.querySelectorAll('a')], exact = links.some(a => a.getAttribute('href') === full);
  links.forEach(a => { const href = a.getAttribute('href'), on = href === full || (!exact && href === cur && cur !== '#/'); a.classList.toggle('on', on); if (on) a.setAttribute('aria-current', 'page'); });
  return o;
}

// ------------------------------------------------------------ Seiten
let turn = 0;
export const route = guard(async () => {
  if (!me || me.must_change) return;
  const mine = ++turn, [, place = '', arg = ''] = location.hash.split('/');
  const o = await loadNav(); if (mine !== turn) return;
  let page;
  if (!place) page = startPage(o.tools);
  else if (place === 'einstellungen') page = await settingsPage(arg);
  else if (place === 'hilfe') page = helpPage();
  else if (place === 'unterstuetzen') page = donatePage();
  else if (place === 'update' && me.role === 'admin') page = await updatePage();
  else if (place === 'archiv') page = await archivePage();
  else if (place === 'suche') page = await searchPage(decodeURIComponent(arg));
  else if (TOOLS[place] && !isOn(place)) page = nothing(t('Das Modul „{0}“ ist ausgeschaltet.', t(TOOLS[place].name)), h('a', { class: 'btn', href: '#/einstellungen/module' }, t('Module')));
  else if (place === 'kalender') page = await calendarPage(arg);
  else if (place === 'termine') page = await listsPage(arg);
  else if (TOOLS[place]) page = await toolPage(place, +arg);
  else page = noPage();
  if (mine !== turn) return;
  if (place !== 'suche') search.value = ''; else if (document.activeElement !== search) search.value = decodeURIComponent(arg);
  const y = scrollY; main.replaceChildren(page); scrollTo(0, y);
  // Am Handy ist die Leiste der Einstellungen waagrecht: den offenen Punkt sichtbar halten
  const tabs = main.querySelector('.tabs'), on = tabs?.querySelector('.on'); if (on) tabs.scrollLeft = on.offsetLeft - tabs.offsetLeft - 40;
});
window.addEventListener('hashchange', () => { route(); scrollTo(0, 0); });
// Zurück am Gerät: Änderungen von woanders holen
document.addEventListener('visibilitychange', () => { if (!document.hidden && me && !document.querySelector('dialog[open]') && !location.hash.startsWith('#/einstellungen') && !main?.contains(document.activeElement)) route(); });

export function create(id, extra) {
  if (id === 'termine' || id === 'kalender') return eventDialog({ kind: 'termin', tool: id, ...extra });
  if (id === 'listen' && extra?.shop === undefined) return chooseList(extra);
  if (extra?.shop) return guard(newShop)(extra);
  openEditor({ kind: TOOLS[id].kind, title: '', body: '', items: [], category: null, due: null, pinned: false, url: '', ...extra });
}
export const pageHead = (title, ...tools) => h('div', { class: 'head' }, h('h1', { class: 'title' }, title), tools);
export function toolHead(id, cat) {
  return pageHead([badge(id), t(TOOLS[id].name), cat && [h('span', { class: 'muted' }, '›'), cat.name]], h('div', { class: 'head-tools' }, h('a', { class: 'icon-btn', href: '#/einstellungen/' + id, title: t('Einstellungen für {0}', t(TOOLS[id].name)), 'aria-label': t('Einstellungen für {0}', t(TOOLS[id].name)) }, icon('regler')),
    h('div', { class: 'create' }, btn(t(TOOLS[id].add), () => create(id, cat && { category: cat.id }), 'primary', 'plus'))));
}
export const viewSwitch = (value, views, set) => h('div', { class: 'segment' }, views.map(([v, l]) => h('button', { type: 'button', 'aria-pressed': String(value === v), title: t(l), 'aria-label': t(l), onclick: () => { set(v); route(); } }, t(l))));
const SORTS = id => [...(id === 'links' ? [['eigene', t('Eigene Reihenfolge')]] : []), ['geaendert', t('Zuletzt geändert')], ['erstellt', t('Neueste zuerst')], ['titel', t('Titel A–Z')]];
const grid = (notes, view) => h('div', { class: 'grid' + (view === 'zeilen' ? ' rows' : '') }, notes.map(n => noteCard(n, view)));
// Notizen als Kacheln: nur der Name, der Text erscheint nach dem Öffnen
const nameTiles = notes => h('div', { class: 'names' }, notes.map(n => h('button', { type: 'button', class: 'name-tile', onclick: guard(async () => openEditor(await api('/notes/' + n.id))) }, n.pinned && icon('pin', 'pin'), h('span', null, titleOf(n)))));
const section = (mark, href, title, count) => h('h2', { class: 'section' }, mark, h('a', { href }, title), h('small', null, count));
// Einklappbare Gruppen je Kategorie. body(Liste, Kategorie) zeichnet den Inhalt, target macht Kopf und Inhalt zum Ziel beim Verschieben
export function sections(id, notes, only, body, target = el => el, extra = {}, hide = []) {
  const set = tool(id);
  return (only ? [only] : [...catsOf(id).filter(c => !hide.includes(c.id)), null]).map(c => {
    const list = notes.filter(n => n.category === (c ? c.id : null)), key = c ? c.id : 0, closed = !only && set.closed.includes(key);
    if (!c && !list.length) return null;
    const name = c ? c.name : t('Ohne Kategorie');
    const head = h('div', { class: 'section link-head' }, h('button', { type: 'button', 'aria-expanded': String(!closed), onclick: () => { setTool(id, 'closed', closed ? set.closed.filter(x => x !== key) : [...set.closed, key]); route(); } }, icon(closed ? 'rechts' : 'down'), dot(c), h('h2', null, name), h('small', null, list.length)),
      iconBtn('plus', t('{0} in {1}', t(TOOLS[id].add), name), () => create(id, { category: c ? c.id : null, ...extra })));
    return h('section', null, target(head, c, list), !closed && body(list, c));
  });
}
const byTool = notes => ordered().map(id => [id, notes.filter(n => toolOf(n) === id)]).filter(([, l]) => l.length)
  .map(([id, l]) => [section(badge(id), '#/' + id, t(TOOLS[id].name), l.length), grid(l)]);
const nothing = (text, ...more) => h('div', { class: 'empty' }, h('p', null, text), more);
const noPage = () => nothing(t('Diese Seite gibt es nicht.'), h('a', { class: 'btn', href: '#/' }, t('Zur Übersicht')));

// ------------------------------------------------------------ Übersicht
function startPage(data) {
  const now = new Date().toLocaleDateString(getLang(), { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' });
  return h('div', null, pageHead(t('Übersicht'), h('span', { class: 'muted' }, now)), !active().length && nothing(t('Alle Module sind ausgeschaltet.'), h('a', { class: 'btn', href: '#/einstellungen/module' }, t('Module'))), h('div', { class: 'tiles' }, active().map(id => {
    const x = TOOLS[id], d = data[id];
    return h('section', { class: 'tile', style: tint(tool(id).color) }, h('header', null, h('h2', null, h('a', { href: '#/' + id }, badge(id), h('span', null, t(x.name)), d.count > 0 && h('small', null, d.count))),
      d.late > 0 && h('span', { class: 'late-tag' }, t('{0} überfällig', d.late)), iconBtn('plus', t(x.add), () => create(id))),
    d.items.length ? h('ul', null, d.items.map(n => h('li', null, startRow(id, n)))) : h('p', { class: 'muted' }, t(x.empty)));
  })));
}
const opener = (id, text) => h('button', { type: 'button', class: 'row-open', onclick: guard(async () => openEditor(await api('/notes/' + id))) }, text);
function startRow(id, n) {
  if (id === 'links') return [linkMark(n), h('a', { class: 'row-open', href: n.url, target: '_blank', rel: 'noopener noreferrer' }, titleOf(n)), h('small', null, host(n.url))];
  if (id === 'todo') return [tick(n.note, n.id, false, route), opener(n.note, n.text), n.star && icon('stern', 'star'), dueTag(n.due, true)];
  if (n.kind === 'termin') return [h('span', { class: 'dot', style: { '--c': calColor(n) } }), h('button', { type: 'button', class: 'row-open', onclick: guard(async () => openEditor(await api('/notes/' + n.id))) }, titleOf(n)), h('small', null, whenText(n))];
  return [opener(n.id, titleOf(n)), h('small', null, n.kind === 'liste' ? `${n.items.filter(i => i.done).length}/${n.items.length}` : date(n.updated))];
}

// ------------------------------------------------------------ Links, Listen, ToDo und Notizen
async function toolPage(id, only) {
  const cat = only ? catsOf(id).find(c => c.id === only) : null; if (only && !cat) return noPage();
  const x = TOOLS[id], set = tool(id), all = await api(`/notes?kind=${x.kind}&sort=${set.sort}` + (cat ? '&category=' + cat.id : '')), due = set.view === 'faellig';
  // Listen: vorne die Einkaufslisten, immer als Kacheln, daneben die normalen Listen
  const split = id === 'listen', shop = split && set.part !== 'normal', notes = split ? all.filter(n => n.shop === shop) : all, view = shop ? 'kacheln' : set.view, count = s => h('small', null, all.filter(n => n.shop === s).length);
  const parts = split && h('div', { class: 'segment parts' }, [['einkauf', 'korb', t('Einkaufslisten'), true], ['normal', 'liste', t('Listen'), false]].map(([v, ic, l, s]) => h('button', { type: 'button', 'aria-pressed': String(shop === s), onclick: () => { setTool(id, 'part', v); route(); } }, icon(ic), l, count(s))));
  // Kategorien, in denen nur Listen der anderen Art liegen, stören hier
  const hide = split ? catsOf(id).filter(c => all.some(n => n.category === c.id) && !notes.some(n => n.category === c.id)).map(c => c.id) : [];
  const head = toolHead(id, cat); if (split) head.querySelector('.create').replaceChildren(btn(shop ? t('Neue Einkaufsliste') : t('Neue Liste'), () => create(id, { shop, ...(cat && { category: cat.id }) }), 'primary', 'plus'));
  const tools = h('div', { class: 'head-tools' }, !due && select(SORTS(id), set.sort, v => { setTool(id, 'sort', v); route(); }, t('Sortieren')), !shop && viewSwitch(set.view, x.views, v => setTool(id, 'view', v)));
  return h('div', { style: tint(set.color) }, head, parts, id === 'todo' && quickAdd(notes, cat), (notes.length > 0 || due) && h('div', { class: 'info-line' }, h('span', null, notes.length > 0 && !due && entries(notes.length)), tools),
    due ? tasksByDay(notes) : !notes.length && (split || !catsOf(id).length) ? nothing(shop ? t('Noch keine Einkaufsliste.') : t(x.empty), (id === 'links' || id === 'notizen') && btn(t('Aus .yaml einlesen'), id === 'links' ? importDialog : importNotes))
      : id === 'links' ? linkTiles(notes, set, cat) : sections(id, notes, cat, list => id === 'notizen' && set.view === 'kacheln' ? nameTiles(list) : grid(list, view), undefined, split ? { shop } : {}, hide));
}
function quickAdd(lists, cat) {
  const text = h('input', { placeholder: t('Neue Aufgabe'), 'aria-label': t('Neue Aufgabe'), maxLength: 2000, required: true }), due = h('input', { type: 'date', 'aria-label': t('Fällig am'), title: t('Fällig am') });
  const last = tool('todo').list, into = lists.length > 1 && select(lists.map(l => [l.id, titleOf(l)]), lists.some(l => l.id === last) ? last : lists[0].id, v => setTool('todo', 'list', +v), t('ToDo-Liste'));
  return h('form', { class: 'quick', onsubmit: guard(async e => {
    e.preventDefault();
    const item = { text: text.value.trim(), due: due.value || null }, id = into ? into.value : lists[0]?.id; if (!item.text) return;
    if (id) { const n = await api('/notes/' + id); await api('/notes/' + id, { method: 'PUT', body: { ...n, items: [...n.items, item] } }); }
    else await api('/notes', { method: 'POST', body: { kind: 'todo', title: t('Aufgaben'), items: [item], category: cat ? cat.id : null } });
    await route(); document.querySelector('.quick input')?.focus();
  }) }, text, due, into, h('button', { class: 'btn' }, icon('plus'), t('Hinzufügen')));
}
function tasksByDay(lists) {
  const now = today(), plus = n => { const d = new Date(now + 'T12:00'); d.setDate(d.getDate() + n); return d.toISOString().slice(0, 10); }, soon = plus(7);
  const tasks = lists.flatMap(l => l.items.filter(i => !i.done).map(i => ({ ...i, list: l, day: i.due || l.due }))).sort((a, b) => (a.day || '9').localeCompare(b.day || '9') || !!b.star - !!a.star);
  const groups = [[t('Überfällig'), d => d && d < now, 'bad'], [t('Heute'), d => d === now], [t('Morgen'), d => d === plus(1)], [t('In den nächsten 7 Tagen'), d => d > plus(1) && d <= soon], [t('Später'), d => d > soon], [t('Ohne Termin'), d => !d]];
  const out = groups.map(([name, fits, cls]) => [name, tasks.filter(x => fits(x.day)), cls]).filter(([, l]) => l.length);
  return out.length ? out.map(([name, l, cls]) => [h('h2', { class: 'section ' + (cls || '') }, name, h('small', null, l.length)), h('ul', { class: 'lines tasks' }, l.map(x => h('li', null, tick(x.list.id, x.id, false, route), opener(x.list.id, x.text), x.star && icon('stern', 'star'), h('small', null, titleOf(x.list)), dueTag(x.day, true))))])
    : nothing(t('Keine offenen Aufgaben.'));
}
async function searchPage(q) {
  const [notes, old] = await Promise.all([api('/notes?q=' + encodeURIComponent(q)), api('/notes?archive=true&q=' + encodeURIComponent(q))]);
  return h('div', null, pageHead(t('Suche nach „{0}“', q)), notes.length ? byTool(notes) : h('p', { class: 'muted' }, t('Kein Treffer.')),
    old.length > 0 && [h('h2', { class: 'section' }, icon('archive'), t('Im Archiv'), h('small', null, old.length)), grid(old)]);
}
async function archivePage() {
  const notes = await api('/notes?archive=true'), days = prefs.archiveDays;
  return h('div', null, pageHead(t('Archiv'), notes.length > 0 && btn(t('Archiv leeren'), guard(async () => {
    if (await ask(t('Archiv leeren?'), t(notes.length === 1 ? '{0} Eintrag wird endgültig gelöscht. Das lässt sich nicht rückgängig machen.' : '{0} Einträge werden endgültig gelöscht. Das lässt sich nicht rückgängig machen.', notes.length), t('Endgültig löschen'))) { await api('/archive', { method: 'DELETE' }); route(); }
  }), 'danger', 'trash')), h('div', { class: 'info-line' }, h('p', null, days ? t('Gelöschtes bleibt {0} Tage hier und wird dann endgültig entfernt.', days) : t('Gelöschtes bleibt hier, bis du es selbst entfernst.'), ' ', h('a', { href: '#/einstellungen/archiv' }, t('Frist ändern')))),
  notes.length ? grid(notes) : nothing(t('Das Archiv ist leer.')));
}

export const archive = guard(async n => {
  await api('/notes/' + n.id, { method: 'DELETE' }); await route();
  const undo = h('button', { type: 'button', class: 'link', onclick: guard(async () => { undo.closest('.toast').remove(); await api(`/archive/${n.id}/restore`, { method: 'POST' }); route(); }) }, t('Rückgängig'));
  toast(t('Ins Archiv verschoben'), { action: undo });
});
export const restore = guard(async n => { await api(`/archive/${n.id}/restore`, { method: 'POST' }); toast(t('Wiederhergestellt')); route(); });
export const destroy = guard(async n => { if (await ask(t('Endgültig löschen?'), t('„{0}“ lässt sich danach nicht wiederherstellen.', titleOf(n)), t('Endgültig löschen'))) { await api('/archive/' + n.id, { method: 'DELETE' }); route(); return true; } });
export const host = url => { try { return new URL(url).host.replace(/^www\./, ''); } catch { return url; } };
export const titleOf = n => n.title || (n.kind === 'link' ? host(n.url) : n.kind === 'notiz' ? n.body.trim().split('\n')[0] : n.items.find(i => i.text.trim())?.text)?.slice(0, 80) || t('Ohne Titel');
export const calColor = n => cals.find(c => c.id === n.calendar)?.color || '#9aa5b1';
const plain = s => s.replace(/^#+\s+/gm, '').replace(/\*\*|__|`/g, '').replace(/!?\[([^\]]*)\]\([^)]*\)/g, '$1');
const dueTag = (iso, short) => { const d = iso && dueText(iso); return d && h('span', { class: 'due' + (d.late ? ' late' : ''), title: short && d.late ? d.text : null }, icon('due'), short && d.late ? d.day : d.text); };
// Haken an einem Punkt; done(neuer Eintrag) nach dem Speichern
const tick = (nid, iid, on, done, locked) => h('input', { type: 'checkbox', checked: on, disabled: locked, 'aria-label': t('Erledigt'), onchange: async e => {
  try { done(await api(`/notes/${nid}/items/${iid}`, { method: 'PATCH', body: { done: e.target.checked } })); } catch (x) { toast(x.message, { error: true }); route(); }
} });

export function noteCard(n, view = 'kacheln') {
  const cat = cats.find(c => c.id === n.category), old = !!n.archived, rows = view === 'zeilen', list = n.kind === 'liste' || n.kind === 'todo';
  const done = n.items.filter(i => i.done).length, max = rows ? 0 : 7, shown = [...n.items].sort((a, b) => a.done - b.done).slice(0, max);
  const due = !old && dueTag(n.due), edit = guard(async () => openEditor(await api('/notes/' + n.id))), id = toolOf(n);
  const teaser = n.kind === 'notiz' ? (n.title ? n.body : n.body.trim().split('\n').slice(1).join('\n')) : n.kind === 'link' || n.kind === 'termin' ? n.body : '';
  const title = n.kind === 'link' && !old ? h('a', { class: 'open', href: n.url, target: '_blank', rel: 'noopener noreferrer' }, titleOf(n)) : h('button', { type: 'button', class: 'open', onclick: edit }, titleOf(n));
  const el = h('article', { class: 'note', style: tint(tool(id).color) },
    h('h3', null, n.kind === 'link' ? linkMark(n) : icon(n.shop ? 'korb' : TOOLS[id].icon), title, n.pinned && icon('pin', 'pin')),
    n.kind === 'link' && h('p', { class: 'host' }, host(n.url)), n.kind === 'termin' && h('p', { class: 'host' }, h('span', { class: 'dot', style: { '--c': calColor(n) } }), ' ', whenText({ ...n, at: n.starts, till: n.ends }), n.place && ' · ' + n.place),
    teaser.trim() && h('p', { class: 'teaser' }, plain(teaser).trim().replace(/\n\s*\n/g, rows ? '\n' : '\n\n')),
    n.kind === 'link' && !old && !teaser.trim() && h('button', { type: 'button', class: 'describe', onclick: guard(async () => linkDialog(await api('/notes/' + n.id), true)) }, icon('plus'), t('Beschreibung hinzufügen')),
    n.shop && n.items.length > 0 && h('div', { class: 'mini-tiles' }, [...n.items].sort((a, b) => a.done - b.done).slice(0, 12).map(i => h('button', { type: 'button', disabled: old, 'aria-pressed': String(i.done), onclick: guard(async () => el.replaceWith(noteCard(await api(`/notes/${n.id}/items/${i.id}`, { method: 'PATCH', body: { done: !i.done } }), view))) }, i.text, i.qty && h('small', null, i.qty)))),
    list && !n.shop && shown.length > 0 && h('ul', { class: 'todo' }, shown.map(i => h('li', { class: i.done ? 'done' : '' }, h('label', null, tick(n.id, i.id, i.done, x => el.replaceWith(noteCard(x, view)), old), h('span', null, i.text), i.star && icon('stern', 'star'))))),
    list && max > 0 && n.items.length > (n.shop ? 12 : max) && h('p', { class: 'muted small' }, t('und {0} weitere', n.items.length - (n.shop ? 12 : max))),
    h('footer', null, due, list && n.items.length > 0 && h('span', { class: 'progress' }, n.shop ? t('{0} von {1} im Wagen', done, n.items.length) : t('{0} von {1} erledigt', done, n.items.length)),
      old ? [cat && h('span', { class: 'due' }, dot(cat), cat.name), h('span', null, n.delete_at ? t('wird am {0} gelöscht', date(n.delete_at)) : t('gelöscht am {0}', date(n.archived)))] : !due && n.kind !== 'termin' && h('span', null, date(n.updated)),
      h('span', { class: 'tools' }, old ? [iconBtn('restore', t('Wiederherstellen'), () => restore(n)), iconBtn('trash', t('Endgültig löschen'), () => destroy(n), 'danger')]
        : [n.kind === 'link' && iconBtn('stift', t('Bearbeiten'), edit), n.kind !== 'termin' && iconBtn('pin', n.pinned ? t('Nicht mehr anheften') : t('Anheften'), guard(async () => { await api(`/notes/${n.id}/pin`, { method: 'PATCH', body: { pinned: !n.pinned } }); route(); })), iconBtn('archive', t('Ins Archiv'), () => archive(n))])));
  return el;
}

// ------------------------------------------------------------ Editor
export function openEditor(note) {
  if (note.kind === 'link') return linkDialog(note);
  if (note.kind === 'termin') return eventDialog(note);
  if (note.shop && !note.archived) return shopDialog(note);
  const old = !!note.archived;
  let n = structuredClone(note), dirty = false, timer, chain = Promise.resolve(), closed = false, preview = false, failed = null;
  let reading = !old && !!n.id && n.kind === 'notiz'; // Vorhandene Notizen öffnen schreibgeschützt
  const state = h('span', { class: 'state', role: 'status' }), clash = h('div', { class: 'conflict', hidden: true }), area = h('div', { class: 'ed-main' });
  const show = (text, bad) => { state.textContent = text; state.classList.toggle('bad', !!bad); };
  const change = () => { dirty = true; failed = null; show('…'); clearTimeout(timer); timer = setTimeout(save, 700); };
  const empty = () => !n.title.trim() && !n.body.trim() && !n.items.some(i => i.text.trim());

  async function write() {
    if (!dirty || (!n.id && empty())) return;
    dirty = false;
    const body = { kind: n.kind, title: n.title, body: n.body, items: n.items.filter(i => i.text.trim()), category: n.category, due: n.kind === 'todo' ? n.due || null : null, pinned: n.pinned, shop: !!n.shop, ...(n.id && { rev: n.rev }) };
    try {
      const r = await api(n.id ? '/notes/' + n.id : '/notes', { method: n.id ? 'PUT' : 'POST', body });
      n.id = r.id; n.rev = r.rev; if (!dirty) show(t('Gespeichert'));
    } catch (e) { dirty = true; failed = e; show(t('Nicht gespeichert: {0}', e.message), true); if (e.code === 'veraltet') conflict(); }
  }
  const save = () => { clearTimeout(timer); chain = chain.then(write); return chain; };
  function conflict() {
    clash.hidden = false;
    clash.replaceChildren(h('p', null, t('Diese Notiz wurde inzwischen auf einem anderen Gerät geändert.')),
      btn(t('Meine Fassung behalten'), guard(async () => { n.rev = (await api('/notes/' + n.id)).rev; clash.hidden = true; dirty = true; save(); }), 'small'),
      btn(t('Andere Fassung laden'), guard(async () => { n = await api('/notes/' + n.id); dirty = false; failed = null; clash.hidden = true; show(''); draw(); }), 'small'));
  }
  async function close() {
    if (closed) return;
    if (!old) await save();
    if (dirty && !empty() && !await ask(t('Trotzdem schließen?'), t('Die letzten Änderungen sind nicht gespeichert.') + ' ' + (failed ? failed.message : ''), t('Verwerfen'), { no: t('Weiter bearbeiten') })) return;
    closed = true; dirty = false; removeEventListener('beforeunload', leave); d.close(); route();
  }
  const leave = e => { if (dirty && !empty()) { save(); e.preventDefault(); } };

  function draw(focus) {
    if (reading) { area.replaceChildren(h('h2', { class: 'ed-read' }, titleOf(n)), text()); drawTop(); return; }
    const title = h('input', { class: 'ed-title', placeholder: t('Titel'), 'aria-label': t('Titel'), maxLength: 300, value: n.title, readOnly: old, oninput: e => { n.title = e.target.value; change(); }, onkeydown: e => { if (e.key === 'Enter') { e.preventDefault(); area.querySelector('textarea')?.focus(); } } });
    area.replaceChildren(title, n.kind === 'notiz' ? text() : list());
    if (focus) title.focus();
    drawTop();
  }
  function text() {
    if (preview || old || reading) { const box = h('div', { class: 'md' }); guard(async () => { box.innerHTML = (await api('/render', { method: 'POST', body: { text: n.body } })).html; })(); return box; }
    const x = h('textarea', { class: 'ed-body', placeholder: t('Text … Markdown wie **fett** oder - Aufzählung ist möglich'), 'aria-label': t('Text'), oninput: e => { n.body = e.target.value; change(); } }); x.value = n.body; return x;
  }
  function list() {
    const box = h('div', { class: 'item-list' });
    const add = (at, text = '') => { n.items.splice(at, 0, { id: 'n' + Math.random().toString(36).slice(2, 12), text, done: false }); };
    const paint = (focus, end) => {
      box.replaceChildren(...n.items.map((it, i) => {
        const x = h('textarea', { rows: 1, readOnly: old, 'aria-label': t('Punkt {0}', i + 1), placeholder: n.kind === 'todo' ? t('Was ist zu tun?') : t('Neuer Punkt'), maxLength: 2000 }); x.value = old && it.qty ? it.qty + ' ' + it.text : it.text;
        x.addEventListener('input', () => {
          if (x.value.includes('\n')) { // mehrere eingefügte Zeilen werden mehrere Punkte
            const lines = x.value.split('\n').map(s => s.trim()).filter(Boolean); it.text = lines[0] || ''; lines.slice(1).forEach((l, k) => add(i + 1 + k, l)); change(); paint(i + Math.max(lines.length - 1, 0), true); return;
          }
          it.text = x.value; change();
        });
        x.addEventListener('keydown', e => {
          if (e.key === 'Enter' && !e.isComposing) { e.preventDefault(); if (it.text.trim()) { add(i + 1); paint(i + 1); } }
          else if (e.key === 'Backspace' && !x.value && n.items.length > 1) { e.preventDefault(); n.items.splice(i, 1); change(); paint(Math.max(i - 1, 0), true); }
          else if (e.altKey && (e.key === 'ArrowUp' || e.key === 'ArrowDown')) { e.preventDefault(); move(i, e.key === 'ArrowUp' ? -1 : 1); }
        });
        const row = h('div', { class: 'item-row' + (it.done ? ' done' : '') }, h('input', { type: 'checkbox', checked: it.done, disabled: old, 'aria-label': t('Erledigt'), onchange: e => { it.done = e.target.checked; row.classList.toggle('done', it.done); change(); } }), x,
          n.kind === 'todo' && [duePick(it), iconBtn('stern', t('Wichtig'), e => { it.star = !it.star; e.currentTarget.setAttribute('aria-pressed', String(it.star)); change(); })],
          !old && [i > 0 && iconBtn('up', t('Nach oben'), () => move(i, -1)), iconBtn('close', t('Punkt entfernen'), () => { n.items.splice(i, 1); change(); paint(); })]);
        if (it.star) row.querySelector('[title="' + t('Wichtig') + '"]')?.setAttribute('aria-pressed', 'true');
        return row;
      }));
      if (focus != null) { const x = box.querySelectorAll('textarea')[focus]; x?.focus(); if (end) x?.setSelectionRange(x.value.length, x.value.length); }
    };
    const duePick = it => {
      const label = h('span', null), x = h('input', { type: 'date', tabIndex: -1, 'aria-hidden': 'true', value: it.due || '', onchange: () => { it.due = x.value || null; mark(); change(); } });
      const b = h('button', { type: 'button', class: 'due-pick', title: t('Fällig am'), 'aria-label': t('Fällig am'), disabled: old, onclick: () => x.showPicker?.() }, icon('due'), label);
      const mark = () => { const d = it.due && dueText(it.due); label.textContent = d ? d.text : ''; b.classList.toggle('late', !!d?.late && !it.done); };
      mark(); return h('span', { class: 'pick' }, x, b);
    };
    const move = (i, by) => { const j = i + by; if (j < 0 || j >= n.items.length) return; [n.items[i], n.items[j]] = [n.items[j], n.items[i]]; change(); paint(j, true); };
    if (!old && !n.items.length) add(0);
    paint();
    return h('div', null, box, !old && h('div', { class: 'head-tools' }, btn(t('Punkt hinzufügen'), () => { add(n.items.length); paint(n.items.length - 1); }, 'ghost', 'plus'), n.kind === 'liste' && btn(t('Alle Haken entfernen'), () => { n.items.forEach(i => { i.done = false; }); change(); paint(); }, 'ghost')));
  }
  async function convert(kind) {
    const shop = kind === 'einkauf'; if (shop) kind = 'liste';
    if (n.kind === 'notiz') { n.items = n.body.split('\n').map(l => l.trim()).filter(Boolean).map(l => { const m = l.match(/^(?:[-*]\s+)?(?:\[([ xX])\]\s*)?(.*)$/); return { id: 'n' + Math.random().toString(36).slice(2, 12), text: m[2], done: /x/i.test(m[1] || '') }; }); n.body = ''; }
    else if (kind === 'notiz') { n.body = n.items.filter(i => i.text.trim()).map(i => `- ${i.done ? '[x] ' : ''}${i.text}`).join('\n'); n.items = []; }
    // Die Kategorie wandert mit, wenn das andere Tool eine gleichnamige hat
    const name = cats.find(c => c.id === n.category)?.name.toLowerCase();
    n.kind = kind; n.shop = shop; if (kind === 'liste') setTool('listen', 'part', shop ? 'einkauf' : 'normal'); n.category = catsOf(toolOf(n)).find(c => c.name.toLowerCase() === name)?.id ?? null; preview = false; change();
    if (shop && empty()) { clearTimeout(timer); const { title, category } = n; n.items = []; dirty = false; await close(); return newShop({ category, ...(title.trim() && { title }) }); }
    if (shop) { await save(); if (!dirty) { await close(); return openEditor(await api('/notes/' + n.id)); } n.shop = false; }
    draw(); drawFoot();
  }
  const top = h('div', { class: 'ed-top' }), foot = h('div', { class: 'ed-foot' });
  function drawTop() {
    top.replaceChildren(state, ...(old ? [btn(t('Wiederherstellen'), async () => { await restore(n); close(); }, 'small', 'restore'), iconBtn('trash', t('Endgültig löschen'), async () => { if (await destroy(n)) close(); }, 'danger')] : [
      n.kind === 'notiz' && !reading && toggle('eye', t('Vorschau'), preview, () => { preview = !preview; draw(); }),
      toggle('pin', t('Anheften'), n.pinned, () => { n.pinned = !n.pinned; change(); drawTop(); }),
      iconBtn('archive', t('Ins Archiv'), async () => { await save(); if (dirty && !empty()) return; const id = n.id; await close(); if (id) archive({ id }); })].filter(Boolean)), iconBtn('close', t('Schließen'), close));
  }
  const toggle = (ic, label, on, fn) => { const b = iconBtn(ic, label, fn); b.setAttribute('aria-pressed', String(on)); return b; };
  function drawFoot() {
    if (reading) {
      const cat = cats.find(c => c.id === n.category);
      foot.replaceChildren(h('span', { class: 'due' }, dot(cat || null), cat ? cat.name : t('Ohne Kategorie')), h('button', { type: 'button', class: 'btn primary edit', title: t('Bearbeiten'), 'aria-label': t('Bearbeiten'), onclick: () => { reading = false; draw(); drawFoot(); area.querySelector('textarea')?.focus({ preventScroll: true }); } }, icon('stift')));
      return;
    }
    const opts = [['', t('Ohne Kategorie')], ...catsOf(toolOf(n)).map(c => [c.id, c.name]), ['neu', t('+ Neue Kategorie …')]];
    foot.replaceChildren(h('label', null, t('Art'), select([['notiz', t('Notiz')], ['liste', t('Liste')], ['einkauf', t('Einkaufsliste')], ['todo', t('ToDo-Liste')]].filter(([k]) => k === n.kind || active().some(id => TOOLS[id].kind === (k === 'einkauf' ? 'liste' : k))), n.kind, guard(convert), t('Art'))), h('label', null, t('Kategorie'), select(opts, n.category ?? '', async v => {
      if (v === 'neu') { categoryDialog(async id => { if (id) { setGroups(await api('/overview')); n.category = id; change(); } drawFoot(); }, toolOf(n)); return; }
      n.category = v ? +v : null; change();
    }, t('Kategorie'))), n.kind === 'todo' && h('label', null, t('Fällig am'), h('input', { type: 'date', value: n.due || '', onchange: e => { n.due = e.target.value || null; change(); } })) || '', btn(t('Fertig'), close, 'primary'));
  }
  const d = h('dialog', { class: 'editor', style: tint(tool(toolOf(n)).color), 'aria-label': t(TOOLS[toolOf(n)].name), oncancel: e => { if (e.target === d) { e.preventDefault(); close(); } } }, top, clash, area, !old && foot);
  if (!old) drawFoot();
  if (n.id) show(old ? t('Im Archiv seit {0}', date(n.archived)) : t('Geändert {0}', dateTime(n.updated)));
  openDialog(d); draw(!n.id); addEventListener('beforeunload', leave);
}

// Fenster mit Formular für Links und Termine. n.id: vorhandener Eintrag, body(): Angaben für den Server
export function formDialog(n, heading, fields, body, locked, extra) {
  const old = !!n.archived || locked, err = h('p', { class: 'form-error', role: 'alert' });
  const d = h('dialog', { class: 'ask form-dialog', style: tint(tool(toolOf(n)).color) }, h('form', { onsubmit: async e => {
    e.preventDefault(); err.textContent = '';
    try { await api(n.id ? '/notes/' + n.id : '/notes', { method: n.id ? 'PUT' : 'POST', body: { ...await body(), kind: n.kind, pinned: !!n.pinned, ...(n.id && { rev: n.rev }) } }); d.close(); toast(t('Gespeichert')); route(); } catch (x) { err.textContent = x.message; }
  } }, h('h2', null, heading), h('fieldset', { disabled: old }, fields), extra, err,
  h('div', { class: 'ask-foot' }, n.id && !old && btn(t('Ins Archiv'), () => { d.close(); archive(n); }, 'ghost danger', 'archive'), !!n.archived && btn(t('Wiederherstellen'), () => { d.close(); restore(n); }, '', 'restore'),
    btn(old ? t('Schließen') : t('Abbrechen'), () => d.close()), !old && h('button', { class: 'btn primary' }, t('Speichern')))));
  openDialog(d); if (!old && !n.id) d.querySelector('input')?.focus();
  return d;
}
// Neue Kategorie; done(id) nach dem Anlegen, done() beim Abbrechen
export function categoryDialog(done, tool) {
  const name = h('input', { required: true, maxLength: 60 }), err = h('p', { class: 'form-error', role: 'alert' });
  let color = COLORS.find(c => !catsOf(tool).some(k => k.color === c)) || COLORS[0], made;
  const d = h('dialog', { class: 'ask' }, h('form', { onsubmit: async e => { e.preventDefault(); err.textContent = ''; try { made = (await api('/categories', { method: 'POST', body: { name: name.value.trim(), color, tool } })).id; d.close(); } catch (x) { err.textContent = x.message; } } },
    h('h2', null, t('Neue Kategorie')), field(t('Name'), name), swatches(color, c => { color = c; }), err, h('div', { class: 'ask-foot' }, btn(t('Abbrechen'), () => d.close()), h('button', { class: 'btn primary' }, t('Anlegen')))));
  d.addEventListener('close', () => done(made)); openDialog(d); name.focus();
}

// ------------------------------------------------------------ Einstellungen
function swatches(value, set) {
  const custom = h('input', { type: 'color', value, 'aria-label': t('Eigene Farbe'), oninput: e => pick(e.target.value) });
  const box = h('div', { class: 'swatches' }, COLORS.map(c => h('button', { type: 'button', style: { '--c': c }, 'data-c': c, 'aria-label': t('Farbe {0}', c), onclick: () => pick(c) })), custom);
  const mark = c => box.querySelectorAll('button').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.c === c)));
  const pick = c => { custom.value = c; mark(c); set(c); }; mark(value); return box;
}
const THEMES = () => [['system', t('Wie das Gerät')], ['light', t('Hell')], ['dark', t('Dunkel')]];
function choice(value, opts, set) { return h('div', { class: 'segment', role: 'radiogroup' }, opts.map(([v, l]) => h('button', { type: 'button', role: 'radio', 'aria-checked': String(value === v), onclick: e => { set(v); e.currentTarget.parentNode.querySelectorAll('button').forEach(b => b.setAttribute('aria-checked', String(b === e.currentTarget))); } }, l))); }
const radios = (key, opts) => choice(prefs[key], opts, v => setPref(key, v));
const opt = (label, control, hint) => h('div', { class: 'opt' }, h('div', null, h('span', null, label), hint && h('small', { class: 'muted' }, hint)), control);
function form(fields, label, submit) { return h('form', { class: 'form', onsubmit: e => { e.preventDefault(); guard(submit)(e.target); } }, fields, h('div', null, h('button', { class: 'btn primary' }, label))); }
const LANGS = [['de', 'Deutsch'], ['en', 'English'], ['fr', 'Français'], ['it', 'Italiano'], ['nl', 'Nederlands'], ['sv', 'Svenska']];
// Der zuletzt offene Punkt bleibt gemerkt. Wechsel zwischen den Punkten ersetzen den Schritt im Verlauf, „Zurück“ verlässt so die Einstellungen
let lastTab = '';
async function settingsPage(tab) {
  const tabs = [['darstellung', t('Darstellung'), designTab], ['module', t('Module'), modulesTab], ...active().map(id => [id, t(TOOLS[id].name), () => toolTab(id)]), ['archiv', t('Archiv'), archiveTab], ['sicherung', t('Sicherung'), backupTab], ['konto', t('Konto'), accountTab], ['api', t('API-Zugang'), apiTab], ...(me.role === 'admin' ? [['benutzer', t('Benutzer verwalten'), usersTab]] : [])];
  const cur = tabs.find(x => x[0] === (tab || lastTab)) || tabs[0]; lastTab = cur[0];
  return h('div', { class: 'settings' }, h('nav', { class: 'tabs', 'aria-label': t('Einstellungen') }, h('h1', null, t('Einstellungen')), tabs.map(([id, l]) => h('a', { href: '#/einstellungen/' + id, class: id === cur[0] ? 'on' : '', 'aria-current': id === cur[0] ? 'page' : null, onclick: e => { if (!e.ctrlKey && !e.metaKey && !e.shiftKey) { e.preventDefault(); location.replace('#/einstellungen/' + id); } } }, TOOLS[id] && icon(TOOLS[id].icon), l))), h('section', { class: 'panel' }, h('h2', null, cur[1]), await cur[2]()));
}
function designTab() {
  const lang = select([['auto', t('Wie das Gerät')], ...LANGS], prefs.lang, v => { setPref('lang', v); shell(); route(); }, t('Sprache'));
  return h('div', null, opt(t('Design'), choice(prefs.theme, THEMES(), v => { setPref('theme', v); shell(); route(); })), opt(t('Sprache'), lang), opt(t('Akzentfarbe'), swatches(prefs.accent, c => setPref('accent', c))),
    opt(t('Kachelgröße'), h('input', { type: 'range', min: '200', max: '480', step: '20', value: String(prefs.cardSize), 'aria-label': t('Kachelgröße'), oninput: e => setPref('cardSize', +e.target.value) })));
}
function modulesTab() {
  const ids = ordered();
  // Menü und Seitenleiste neu aufbauen und den Fokus auf demselben Knopf lassen
  const apply = async (key, value, id, cls) => { setPref(key, value); shell(); await route(); const row = main.querySelector(`[data-module="${id}"]`); (row?.querySelector('.' + cls + ':not(.gap)') || row?.querySelector('button'))?.focus(); };
  const move = (i, by) => { const l = [...ids]; [l[i], l[i + by]] = [l[i + by], l[i]]; return apply('order', l, ids[i], by < 0 ? 'go-up' : 'go-down'); };
  const arrow = (i, by) => { if (!ids[i + by]) return gap(); const b = iconBtn(by < 0 ? 'up' : 'down', by < 0 ? t('Nach oben') : t('Nach unten'), () => move(i, by)); b.classList.add(by < 0 ? 'go-up' : 'go-down'); return b; };
  return h('div', null, h('p', { class: 'muted' }, t('Ausgeschaltete Module verschwinden aus Übersicht, Menü und Seitenleiste. Ihre Daten bleiben erhalten, die Suche zeigt sie weiterhin.')), h('p', { class: 'muted' }, t('Mit den Pfeilen änderst du die Reihenfolge. Sie gilt für Übersicht, Menü und Seitenleiste.')),
    ids.map((id, i) => h('div', { class: 'module-row', 'data-module': id }, h('label', { class: 'module' }, badge(id), h('span', null, h('strong', null, t(TOOLS[id].name)), h('small', { class: 'muted' }, t(TOOLS[id].about))),
      h('input', { type: 'checkbox', role: 'switch', class: 'switch', checked: isOn(id), onchange: e => apply('off', ids.filter(k => k === id ? !e.target.checked : !isOn(k)), id, 'switch') })), arrow(i, -1), arrow(i, 1))));
}
const saveLink = id => h('a', { class: 'btn', href: '/api/v1/backup' + (id ? '?tool=' + id : ''), download: '' }, icon('down'), id ? t('{0} herunterladen', t(TOOLS[id].name)) : t('Alles herunterladen'));
function backupTab() {
  const file = h('input', { type: 'file', accept: '.json,application/json', hidden: true, onchange: guard(async () => {
    const f = file.files[0]; if (!f) return; file.value = '';
    pick.disabled = true; result.textContent = t('Wird eingespielt …');
    try { const r = await api('/backup', { method: 'POST', raw: f }); result.textContent = t('{0} neu eingespielt, {1} waren schon da.', r.added, r.skipped); loadNav(); } catch (e) { result.textContent = ''; throw e; } finally { pick.disabled = false; }
  }) }), result = h('p', { role: 'status' }), pick = btn(t('Datei auswählen'), () => file.click());
  return h('div', null, h('p', { class: 'muted' }, t('Die Datei enthält alle deine Einträge mit Archiv, Kategorien und Kalendern. Passwörter und Zugänge zu anderen Kalendern sind nicht dabei.')), h('div', { class: 'head-tools' }, saveLink()),
    h('h3', null, t('Sicherung einspielen')), h('p', { class: 'muted' }, t('Ergänzt nur, was fehlt. Vorhandene Einträge werden weder geändert noch gelöscht.')), file, pick, result);
}
// Aus einem Google-Link (…?src=… oder …/ical/…/…) die Kalender-ID holen, alles andere bleibt, wie es ist
const calendarId = x => { const m = x.match(/[?&]src=([^&]+)/) || x.match(/\/ical\/([^/]+)\//); return m ? decodeURIComponent(m[1]) : x; };
const syncBtn = path => btn(t('Jetzt abgleichen'), guard(async e => { const b = e.currentTarget; b.disabled = true; try { const bad = (await api(path, { method: 'POST' })).find(c => c.sync_error && source(c) === path.split('/')[1]); if (bad) throw new Error(bad.name + ': ' + t(ERRORS[bad.sync_error])); toast(t('Abgeglichen')); } finally { route(); } }));
// Womit ein verbundener Kalender abgeglichen wird: google, caldav (eigener Server) oder abos (per Link)
const source = c => c.google_id?.startsWith('dav:') ? 'caldav' : c.google_id?.startsWith('abo:') ? 'abos' : 'google', freeColor = () => COLORS.find(x => !cals.some(k => k.color === x)) || COLORS[4];
// Ausführliche Anleitung für Google; ist die Schlüsseldatei schon da, bleibt nur der Teil mit der Freigabe
function googleGuide(connected) {
  const out = href => h('a', { href, target: '_blank', rel: 'noopener noreferrer' }, t('Öffnen'));
  const parts = [...(connected ? [] : [
    [t('Kalender-Schnittstelle einschalten'), [t('Öffne die Google Cloud Console und melde dich mit deinem Google-Konto an.'), ' ', out('https://console.cloud.google.com/apis/library/calendar-json.googleapis.com')], t('Lege ein Projekt an oder nimm ein vorhandenes. Dort ändert sich dadurch nichts.'), t('Klicke bei der „Google Calendar API“ auf „Aktivieren“. Steht dort „API aktiviert“, ist dieser Teil erledigt.')],
    [t('Dienstkonto anlegen'), [t('Öffne die Seite „Dienstkonten“ und klicke oben auf „Dienstkonto erstellen“.'), ' ', out('https://console.cloud.google.com/iam-admin/serviceaccounts')], t('Gib als Namen zum Beispiel one-copilot ein und klicke auf „Erstellen und fortfahren“.'), t('Die Rolle lässt du leer. Klicke auf „Weiter“ und dann auf „Fertig“.')],
    [t('Schlüsseldatei holen und hier einlesen'), t('Klicke in der Liste auf das neue Dienstkonto und öffne oben „Schlüssel“.'), t('Klicke auf „Schlüssel hinzufügen“ → „Neuen Schlüssel erstellen“ → JSON → „Erstellen“. Die Datei wird heruntergeladen.'), t('Wähle die Datei hier über „Schlüsseldatei auswählen“ aus und lösche sie danach aus deinen Downloads. Sie ist wie ein Passwort.'), t('Danach steht hier eine lange Adresse, die auf gserviceaccount.com endet. Kopiere sie.')]]),
    [t('Kalender freigeben'), [t('Öffne Google Kalender am Computer. Fahre links mit der Maus über deinen Kalender und klicke auf ⋮ → „Einstellungen und Freigabe“.'), ' ', out('https://calendar.google.com')], t('Klicke bei „Für bestimmte Personen freigeben“ auf „Personen und Gruppen hinzufügen“ und füge die kopierte Adresse ein.'), t('Wähle als Recht „Änderungen an Terminen vornehmen“. Das Recht, die Freigabe zu verwalten, ist nicht nötig.'), t('Trage die Kalender-ID hier ein. Beim Hauptkalender ist es deine Google-Mailadresse. Bei anderen steht sie unter „Kalender integrieren“ und endet meist auf @group.calendar.google.com.')],
    [t('Wenn etwas nicht klappt'), t('Findet Google den Kalender nicht, prüfe, ob dort die ganze Adresse eingetragen ist, auch der Teil vor dem @. Warte ein paar Minuten und versuche es noch einmal.'), t('Die Privatadresse des Kalenders brauchst du nicht. Gib sie niemandem, denn damit kann man deine Termine lesen.'), t('Bei Google können einzelne Knöpfe etwas anders heißen.')]];
  return h('details', { class: 'guide' }, h('summary', null, connected ? t('So gibst du einen Kalender frei') : t('So richtest du es einmalig ein')), parts.map(([title, ...steps], i) => [h('h4', null, i < parts.length - 1 && !connected ? `${i + 1}. ${title}` : title), h(i < parts.length - 1 ? 'ol' : 'ul', null, steps.map(x => h('li', null, x)))]));
}
async function googleSettings(id) {
  const box = h('div', { class: 'google' });
  const load = guard(async () => {
    const { email } = await api('/google');
    if (!email) {
      const file = h('input', { type: 'file', accept: '.json,application/json', hidden: true, onchange: guard(async () => { const f = file.files[0]; if (!f) return; file.value = ''; if (f.size > 20000) throw new Error(t(ERRORS.google_datei)); await api('/google', { method: 'PUT', body: { key: await f.text() } }); toast(t('Mit Google verbunden')); load(); }) });
      box.replaceChildren(h('p', { class: 'muted' }, t('One Copilot nutzt ein eigenes Google-Dienstkonto. Es sieht nur die Kalender, die du ihm freigibst, und kennt dein Google-Passwort nicht.')),
        googleGuide(),
        file, btn(t('Schlüsseldatei auswählen'), () => file.click(), 'primary'));
      return;
    }
    const gid = h('input', { required: true, maxLength: 600, placeholder: 'name@gmail.com', autocomplete: 'off' });
    box.replaceChildren(h('p', null, t('Gib einen Kalender in den Google-Einstellungen für diese Adresse frei, mit dem Recht „Termine ändern“:')),
      h('div', { class: 'copy' }, h('code', { class: 'token' }, email), navigator.clipboard && btn(t('Kopieren'), guard(async () => { await navigator.clipboard.writeText(email); toast(t('Kopiert')); }), 'small')), googleGuide(true),
      form([field(t('Kalender-ID'), gid, t('Steht bei Google in den Einstellungen des Kalenders unter „Kalender integrieren“. Beim Hauptkalender ist es deine Gmail-Adresse.'))], id === 'termine' ? t('Als Terminliste hinzufügen') : t('Als Kalender hinzufügen'), async () => {
        const c = await api('/google/calendars', { method: 'POST', body: { google_id: calendarId(gid.value.trim()), tool: id, color: freeColor() } });
        if (c.sync_error) toast(t(ERRORS[c.sync_error]), { error: true }); else toast(t('{0} verbunden', c.name)); route();
      }), h('div', { class: 'head-tools' }, syncBtn('/google/sync'),
        btn(t('Google trennen'), guard(async () => { if (await ask(t('Google trennen?'), t('Der Abgleich endet und der Schlüssel wird hier gelöscht. Deine Termine bleiben hier und bei Google erhalten.'), t('Trennen'))) { await api('/google', { method: 'DELETE' }); route(); } }), 'danger')));
  });
  await load();
  return [h('h3', null, 'Google Kalender'), box];
}
// Kalender per Link: nur zum Lesen, der Server holt die Datei regelmäßig
function aboSettings(id) {
  const url = h('input', { required: true, maxLength: 4000, placeholder: 'https://…/kalender.ics', autocomplete: 'off', autocapitalize: 'none', spellcheck: false });
  return [h('h3', null, t('Kalender per Link abonnieren')), h('div', { class: 'google' }, h('p', { class: 'muted' }, t('Zum Beispiel Abfallkalender, Feiertage oder Spielpläne. Die Termine sind nur zum Lesen und aktualisieren sich von selbst.')),
    form([field(t('Link zum Kalender'), url, t('Meist endet er auf .ics oder beginnt mit webcal. Auch Links zum Hinzufügen bei Google gehen.'))], id === 'termine' ? t('Als Terminliste hinzufügen') : t('Als Kalender hinzufügen'), async () => {
      const c = await api('/abos', { method: 'POST', body: { url: url.value.trim(), tool: id, color: freeColor(), tz: Intl.DateTimeFormat().resolvedOptions().timeZone } }); toast(t('{0} verbunden', c.name)); route();
    }), cals.some(c => c.google_id?.startsWith('abo:')) && h('div', { class: 'head-tools' }, syncBtn('/abos/sync')))];
}
// Eigener Kalenderserver (CalDAV): Zugang eintragen, dann die Kalender des Benutzers auswählen
async function davSettings(id) {
  const box = h('div', { class: 'google' }), stop = btn(t('Server trennen'), guard(async () => { if (await ask(t('Server trennen?'), t('Der Abgleich endet und der Zugang wird hier gelöscht. Deine Termine bleiben hier und auf dem Server erhalten.'), t('Trennen'))) { await api('/caldav', { method: 'DELETE' }); route(); } }), 'danger');
  const login = (acc, problem) => {
    const url = h('input', { required: true, maxLength: 500, placeholder: 'http://192.168.1.10:6769/dav.php', autocomplete: 'off', autocapitalize: 'none', spellcheck: false, value: acc.url || '' }), name = h('input', { required: true, maxLength: 200, autocomplete: 'off', autocapitalize: 'none', spellcheck: false, value: acc.username || '' }), pw = h('input', { type: 'password', required: true, maxLength: 500, autocomplete: 'new-password' });
    box.replaceChildren(problem ? h('p', { class: 'form-error', role: 'alert' }, problem) : h('p', { class: 'muted' }, t('Verbindet Kalender von Baikal, Nextcloud, Radicale und anderen Servern mit CalDAV, auch im eigenen Heimnetz.')),
      form([field(t('Adresse des Servers'), url, t('Von unterwegs erreichbare Server nur mit https eintragen.')), field(t('Benutzername'), name), field(t('Passwort'), pw, t('Es wird auf deinem Server gespeichert, nie wieder angezeigt und steht nicht in der Sicherung.'))], t('Verbinden'), async () => { await api('/caldav', { method: 'PUT', body: { url: url.value.trim(), username: name.value.trim(), password: pw.value } }); toast(t('Mit dem Server verbunden')); await load(); }), ...(acc.url ? [h('div', { class: 'head-tools' }, stop)] : []));
  };
  const load = async () => {
    const acc = await api('/caldav');
    if (!acc.url) return login(acc);
    let list; try { list = await api('/caldav/calendars'); } catch (e) { return login(acc, e.message); }
    box.replaceChildren(h('p', null, t('Verbunden mit {0} als {1}. Wähle die Kalender, die du hier haben möchtest:', acc.url, acc.username)),
      h('div', { class: 'items dav-list' }, list.map(c => {
        const mode = select([['', t('lesen und schreiben')], ['1', t('nur lesen')]], '', () => {}, t('Rechte für {0}', c.name));
        return h('div', { class: 'item' }, h('strong', null, c.name), c.linked ? h('span', { class: 'muted small' }, t('verbunden')) : h('div', { class: 'item-tools' }, c.writable ? mode : h('span', { class: 'muted small' }, t('nur lesen')), btn(t('Hinzufügen'), guard(async e => {
          e.currentTarget.disabled = true;
          try { const n = await api('/caldav/calendars', { method: 'POST', body: { id: c.id, tool: id, color: freeColor(), readonly: !!mode.value, tz: Intl.DateTimeFormat().resolvedOptions().timeZone } }); if (n.sync_error) toast(t(ERRORS[n.sync_error]), { error: true }); else toast(t('{0} verbunden', n.name)); } finally { route(); }
        }), 'small')));
      }), !list.length && h('p', { class: 'muted' }, t('Auf dem Server gibt es noch keinen Kalender.'))), h('div', { class: 'head-tools' }, syncBtn('/caldav/sync'), stop));
  };
  await load();
  return [h('h3', null, t('Eigener Server (CalDAV)')), box];
}
// Stand des Abgleichs unter dem Namen eines verbundenen Kalenders
const googleState = c => c.google_id && h('p', { class: 'small g-state ' + (c.sync_error ? 'bad' : 'muted') }, icon('immer'), { caldav: t('Eigener Server'), abos: t('Abo von {0}', c.host || '–'), google: 'Google' }[source(c)], c.readonly ? ' · ' + t('nur lesen') : '', ' · ', c.sync_error ? t(ERRORS[c.sync_error]) : c.synced ? t('abgeglichen {0}', dateTime(c.synced)) : '…');
async function toolTab(id) {
  const x = TOOLS[id], set = tool(id), dates = !x.kind;
  const color = c => { setTool(id, 'color', c); navBox.querySelector(`a[href="#/${id}"] .side-icon`)?.style.setProperty('--c', c); };
  const lists = id === 'kalender' && isOn('termine') && h('input', { type: 'checkbox', checked: set.lists, 'aria-label': t('Terminlisten im Kalender zeigen'), onchange: e => setTool(id, 'lists', e.target.checked) });
  return h('div', null, opt(t('Farbe'), swatches(set.color, color)), opt(t('Ansicht'), choice(set.view, x.views.map(([v, l]) => [v, t(l)]), v => setTool(id, 'view', v))),
    !dates && opt(t('Sortieren'), select(SORTS(id), set.sort, v => setTool(id, 'sort', v), t('Sortieren'))), lists && opt(t('Terminlisten im Kalender zeigen'), lists),
    dates && calendarSettings(id), dates && aboSettings(id), !dates && [h('h3', null, t('Kategorien')), h('p', { class: 'muted' }, t('Sie gelten nur für dieses Tool und erscheinen in dieser Reihenfolge.')), categoryRows(id)], id === 'links' && yamlSettings(), id === 'notizen' && notesYaml(),
    dates && await googleSettings(id), dates && await davSettings(id), h('h3', null, t('Sicherung')), h('div', { class: 'head-tools' }, saveLink(id)), h('p', { class: 'muted small' }, t('Einspielen kannst du sie unter'), ' ', h('a', { href: '#/einstellungen/sicherung' }, t('Einstellungen'), ' → ', t('Sicherung')), '.'));
}
const gap = () => h('span', { class: 'icon-btn gap' }); // hält den Platz eines fehlenden Knopfs frei
function calendarSettings(id) {
  const box = h('div', { class: 'items' }), one = id === 'termine';
  const load = guard(async () => {
    await loadNav(); const mine = cals.filter(c => c.tool === id);
    box.replaceChildren(...mine.map((c, i) => {
      const name = h('input', { value: c.name, maxLength: 60, 'aria-label': t('Name') }), color = h('input', { type: 'color', value: c.color, 'aria-label': t('Farbe von {0}', c.name) });
      name.onchange = color.onchange = guard(async () => { try { await api('/calendars/' + c.id, { method: 'PUT', body: { name: name.value.trim(), color: color.value } }); toast(t('Gespeichert')); } finally { load(); } });
      const flag = (key, label) => h('label', { class: 'check' }, h('input', { type: 'checkbox', checked: !!c[key], onchange: guard(async e => { const on = e.target.checked; e.target.disabled = true; try { await api('/calendars/' + c.id, { method: 'PUT', body: { name: c.name, color: c.color, [key]: on } }); toast(t('Gespeichert')); } finally { load(); } }) }), label);
      return h('div', { class: 'item cat-row' }, color, h('div', { class: 'cal-name' }, name, googleState(c), !one && isOn('termine') && flag('listed', t('Immer auch unter Termine zeigen')), source(c) === 'abos' && flag('all_day', t('Immer ganztägig zeigen, ohne Uhrzeit'))), h('small', { class: 'muted count' }, c.count),
        i > 0 ? iconBtn('up', t('Nach oben'), guard(async () => { const ids = mine.map(x => x.id); [ids[i - 1], ids[i]] = [ids[i], ids[i - 1]]; await api('/calendars/order', { method: 'PUT', body: { ids } }); load(); })) : gap(),
        (c.google_id || mine.some(x => x !== c && !x.readonly)) ? iconBtn('trash', t('{0} löschen', c.name), guard(async () => { if (await ask(t('„{0}“ löschen?', c.name), source(c) === 'abos' ? t('Das Abo endet und seine Termine verschwinden hier.') : source(c) === 'caldav' ? t('Er verschwindet nur hier. Auf dem Server bleibt alles erhalten.') : c.google_id ? t('Er verschwindet nur hier. Bei Google bleibt alles erhalten.') : t('Die Termine darin kommen ins Archiv.'), t('Löschen'))) { await api('/calendars/' + c.id, { method: 'DELETE' }); load(); } }), 'danger') : gap());
    }));
  });
  const add = () => {
    const name = h('input', { required: true, maxLength: 60, placeholder: one ? t('zum Beispiel Arzt') : t('zum Beispiel Familie') }), err = h('p', { class: 'form-error', role: 'alert' }); let color = COLORS.find(c => !cals.some(k => k.color === c)) || COLORS[0];
    const d = h('dialog', { class: 'ask' }, h('form', { onsubmit: async e => { e.preventDefault(); try { await api('/calendars', { method: 'POST', body: { name: name.value.trim(), color, tool: id } }); d.close(); load(); } catch (x) { err.textContent = x.message; } } },
      h('h2', null, one ? t('Neue Terminliste') : t('Neuer Kalender')), field(t('Name'), name), swatches(color, c => { color = c; }), err, h('div', { class: 'ask-foot' }, btn(t('Abbrechen'), () => d.close()), h('button', { class: 'btn primary' }, t('Anlegen')))));
    openDialog(d); name.focus();
  };
  load();
  return [h('h3', null, one ? t('Terminlisten') : t('Meine Kalender')), box, btn(one ? t('Neue Terminliste') : t('Neuer Kalender'), add, 'primary', 'plus')];
}

function categoryRows(tool) {
  const box = h('div', { class: 'items' });
  const load = guard(async () => {
    await loadNav(); const rows = catsOf(tool);
    box.replaceChildren(...rows.map((c, i) => {
      const name = h('input', { value: c.name, maxLength: 60, 'aria-label': t('Name') }), color = h('input', { type: 'color', value: c.color, 'aria-label': t('Farbe von {0}', c.name) });
      const store = guard(async () => { try { await api('/categories/' + c.id, { method: 'PUT', body: { name: name.value.trim(), color: color.value } }); toast(t('Gespeichert')); } finally { load(); } });
      name.onchange = color.onchange = store;
      return h('div', { class: 'item cat-row' }, color, name, i > 0 ? iconBtn('up', t('Nach oben'), guard(async () => { const ids = rows.map(x => x.id); [ids[i - 1], ids[i]] = [ids[i], ids[i - 1]]; await api('/categories/order', { method: 'PUT', body: { ids } }); load(); })) : gap(),
        iconBtn('trash', t('{0} löschen', c.name), guard(async () => { if (await ask(t('Kategorie „{0}“ löschen?', c.name), t('Die Einträge bleiben erhalten und stehen danach unter „Ohne Kategorie“.'), t('Löschen'))) { await api('/categories/' + c.id, { method: 'DELETE' }); load(); } }), 'danger'));
    }));
  });
  load();
  return [box, btn(t('Neue Kategorie'), () => categoryDialog(id => id && load(), tool), 'primary', 'plus')];
}
function archiveTab() {
  const names = { 7: t('{0} Tage', 7), 30: t('{0} Tage', 30), 90: t('{0} Tage', 90), 365: t('1 Jahr'), 0: t('Nie') };
  const box = select([7, 30, 90, 365, 0].map(d => [d, names[d]]), prefs.archiveDays, async v => {
    const days = +v, n = (await api('/overview')).totals.archiv, before = prefs.archiveDays || Infinity;
    if (days && days < before && n && !await ask(t('Frist auf {0} verkürzen?', names[days]), t('Was länger als {0} im Archiv liegt, wird innerhalb einer Stunde endgültig gelöscht.', names[days]), t('Verkürzen'))) { box.value = String(prefs.archiveDays); return; }
    setPref('archiveDays', days); toast(t('Gespeichert'));
  }, t('Endgültig löschen nach'));
  return h('div', null, opt(t('Endgültig löschen nach'), box, t('Gelöschte Einträge kommen immer zuerst ins Archiv. „Nie“ heißt: nur du selbst löschst sie dort.')));
}
function accountTab() {
  const a = h('input', { type: 'password', autocomplete: 'current-password', required: true }), b = h('input', { type: 'password', autocomplete: 'new-password', required: true, minLength: 8 });
  return form([h('p', null, t('Angemeldet als {0}', me.name)), field(t('Bisheriges Passwort'), a), field(t('Neues Passwort'), b, t(PW_RULE)), h('p', { class: 'muted small' }, t('Andere Browser und Apps müssen sich danach neu anmelden.'))], t('Passwort ändern'), async f => { await api('/me/password', { method: 'POST', body: { old: a.value, new: b.value } }); f.reset(); toast(t('Gespeichert')); });
}
async function apiTab() {
  const box = h('div', null), fresh = h('div', null), name = h('input', { required: true, maxLength: 60, placeholder: t('zum Beispiel Handy') }), scope = select([['schreiben', t('Lesen und schreiben')], ['lesen', t('Nur lesen')]], 'schreiben', () => {}, t('Rechte')), days = select([[30, t('{0} Tage', 30)], [90, t('{0} Tage', 90)], [365, t('1 Jahr')], ['', t('Unbegrenzt')]], 90, () => {}, t('Gültigkeit'));
  const load = async () => {
    const rows = await api('/tokens');
    box.replaceChildren(h('div', { class: 'items' }, rows.map(r => h('div', { class: 'item' }, h('div', null, h('strong', null, r.name), h('p', { class: 'muted' }, [r.hint, r.scope === 'lesen' ? t('Nur lesen') : t('Lesen und schreiben'), r.expires ? t('bis {0}', date(r.expires)) : t('Unbegrenzt'), r.last_used ? t('zuletzt benutzt {0}', dateTime(r.last_used)) : t('noch nie benutzt')].join(' · '))),
      btn(t('Sperren'), guard(async () => { if (await ask(t('„{0}“ sperren?', r.name), t('Das Gerät hat danach keinen Zugriff mehr.'), t('Sperren'))) { await api('/tokens/' + r.id, { method: 'DELETE' }); load(); } }), 'small danger')))));
  };
  await load();
  return h('div', null, h('p', { class: 'muted' }, t('Damit greifen Apps auf deine Daten zu, ohne dein Passwort zu speichern.')), form([field(t('Name'), name), field(t('Rechte'), scope), field(t('Gültigkeit'), days)], t('Zugang erstellen'), async f => {
    const r = await api('/tokens', { method: 'POST', body: { name: name.value.trim(), scope: scope.value, days: days.value ? +days.value : null } });
    fresh.replaceChildren(h('div', { class: 'fresh' }, h('img', { class: 'qr', alt: t('QR-Code mit Adresse und Token'), src: 'data:image/svg+xml,' + encodeURIComponent(r.qr) }), h('div', null, h('p', null, t('Dieser Token wird nur jetzt angezeigt.')), h('code', { class: 'token' }, r.token)))); f.reset(); load();
  }), fresh, box, h('p', null, h('a', { href: '/api/openapi.json', target: '_blank' }, t('Beschreibung der Schnittstelle'))));
}
async function usersTab() {
  const box = h('div', null), roles = [['benutzer', t('Benutzer')], ['admin', t('Admin')]];
  const load = async () => {
    const rows = await api('/users'), patch = guard(async (r, body) => { try { await api('/users/' + r.id, { method: 'PATCH', body }); toast(t('Gespeichert')); } finally { load(); } });
    box.replaceChildren(h('div', { class: 'items' }, rows.map(r => h('div', { class: 'item' }, h('div', null, h('strong', null, r.name), !r.active && h('span', { class: 'bad' }, ' ' + t('gesperrt'))), h('div', { class: 'item-tools' }, select(roles, r.role, v => patch(r, { role: v }), t('Rolle')),
      r.id !== me.id && [btn(r.active ? t('Sperren') : t('Freigeben'), () => patch(r, { active: !r.active }), 'small'), btn(t('Löschen'), guard(async () => { if (await ask(t('Benutzer „{0}“ löschen?', r.name), t('Alle Daten dieses Benutzers werden endgültig gelöscht.'), t('Endgültig löschen'))) { await api('/users/' + r.id, { method: 'DELETE' }); load(); } }), 'small danger')])))));
  };
  await load(); const n = h('input', { required: true, maxLength: 60, autocomplete: 'off' }), p = h('input', { type: 'password', required: true, minLength: 8, autocomplete: 'new-password' }), ro = select(roles, 'benutzer', () => {}, t('Rolle'));
  return h('div', null, h('p', { class: 'muted' }, t('Jeder Benutzer sieht nur seine eigenen Daten.')), box, h('h3', null, t('Benutzer anlegen')), form([field(t('Benutzername'), n), field(t('Passwort'), p, t(PW_RULE)), field(t('Rolle'), ro)], t('Anlegen'), async f => { await api('/users', { method: 'POST', body: { name: n.value.trim(), password: p.value, role: ro.value } }); f.reset(); load(); }));
}
// ------------------------------------------------------------ Update
function markUpdate(u) {
  document.querySelector('.menu > .btn')?.classList.toggle('news', u.newer);
  document.querySelector('.m-update')?.replaceChildren(t('Update'), u.newer ? h('span', { class: 'badge' }, u.latest) : '');
}
async function updatePage(force) {
  const u = await api('/update' + (force ? '?force=true' : '')); markUpdate(u);
  const status = h('p', { role: 'status' }), failed = u.last?.state === 'fehler' && u.last.version === u.latest;
  const text = !u.source || !u.ready ? t(ERRORS.update_aus) : u.error ? t(ERRORS['update_' + u.error]) : u.newer ? t('Version {0} ist da.', u.latest) : t('Du hast die neueste Version.');
  const start = btn(t('Auf {0} aktualisieren', u.latest), guard(async () => {
    start.disabled = true; status.textContent = t('Deine Notizen werden gesichert, dann startet die App neu …');
    try { await api('/update', { method: 'POST' }); } catch (e) { start.disabled = false; status.textContent = ''; throw e; }
    await waitFor(u, status); start.disabled = false;
  }), 'primary');
  const page = h('div', { class: 'prose' }, h('h1', null, t('Update')),
    h('dl', { class: 'versions' }, [[t('Installiert'), u.version], [t('Verfügbar'), u.latest || '–']].map(([a, b]) => h('div', null, h('dt', null, a), h('dd', null, b)))),
    h('p', { class: 'notice' + (u.error ? ' warn' : u.newer ? ' new' : '') }, h('strong', null, text), u.checked > 0 && h('span', { class: 'muted small' }, ' ' + t('Zuletzt geprüft {0}', dateTime(u.checked)))),
    failed && h('p', { class: 'bad' }, t('Version {0} ließ sich nicht starten. Die bisherige Version läuft weiter, deine Notizen sind unverändert.', u.latest)),
    u.newer && !u.fits && h('p', null, t(ERRORS.update_image)),
    u.source && u.ready && h('div', { class: 'head-tools' }, u.newer && u.fits && start, btn(t('Nach Updates suchen'), guard(async () => page.replaceWith(await updatePage(true))))), status,
    h('h2', null, t('So bleibt es sicher')), h('ul', null, ['Installiert wird nur, was mit unserem Schlüssel unterschrieben ist. Geprüft wird vor dem Installieren und bei jedem Start.', 'Die App hat keinen Zugriff auf Docker und keine root-Rechte. Ein Update ersetzt nur die App selbst.', 'Vor jedem Update wird die Datenbank gesichert. Startet die neue Version nicht, läuft die alte weiter.'].map(x => h('li', null, t(x)))));
  return page;
}
// Die App ist beim Neustart kurz weg; danach meldet sie die neue Version oder der Starter den Fehlschlag
async function waitFor(u, status) {
  for (const end = Date.now() + 90000; Date.now() < end;) {
    await new Promise(r => setTimeout(r, 1500));
    try {
      if ((await api('/status')).version !== u.version) { status.textContent = t('Version {0} läuft.', u.latest); setTimeout(() => location.reload(), 1200); return; }
      const last = (await api('/update')).last;
      if (last?.state === 'fehler' && last.time !== u.last?.time) { route(); return; }
    } catch { /* startet gerade neu */ }
  }
  status.textContent = t('Der Server ist noch nicht wieder erreichbar. Bitte lade die Seite in einer Minute neu.');
}

// Der PayPal-Link ist ein QR-Code-Link: am Handy öffnet er die App, am Computer hilft nur der Code zum Scannen
const DONATE = 'https://www.paypal.com/qrcodes/p2pqrc/UPCRG7TTXPNKC';
function donatePage() {
  const phone = /Android|iPhone|iPad|iPod/i.test(navigator.userAgent) || (/Mac/.test(navigator.platform) && navigator.maxTouchPoints > 1);
  return h('div', { class: 'prose' }, h('h1', null, t('One Copilot unterstützen')), h('p', null, t('One Copilot ist kostenlos und ohne Werbung. Wenn es dir hilft, freue ich mich über einen Kaffee. Alle Funktionen bleiben auch ohne Spende frei.')),
    phone ? [h('p', null, h('a', { class: 'btn primary', href: DONATE, target: '_blank', rel: 'noopener noreferrer' }, icon('herz'), t('Mit PayPal unterstützen'))), h('p', { class: 'muted' }, t('Öffnet PayPal in einem neuen Fenster.'))]
      : [h('h2', null, t('Mit PayPal unterstützen')), h('img', { class: 'qr', src: 'paypal-qr.svg', alt: t('Scanne den Code mit der PayPal-App oder der Kamera deines Handys.'), width: 220, height: 220 }), h('p', null, t('Scanne den Code mit der PayPal-App oder der Kamera deines Handys.'))]);
}

function helpPage() {
  const part = (title, ...lines) => [h('h2', null, title), lines.map(x => h('p', null, x))];
  return h('div', { class: 'prose' }, h('h1', null, t('Hilfe')),
    part(t('Schreiben'), t('Notizen und Listen werden beim Schreiben von selbst gespeichert. Unten im Editor machst du aus einer Notiz eine Liste oder ToDo-Liste und umgekehrt.'), t('In Listen legt Enter einen neuen Punkt an. Mehrere eingefügte Zeilen werden zu mehreren Punkten. Alt + Pfeiltaste verschiebt einen Punkt.')),
    part(t('Kategorien'), t('Links, Listen, ToDo und Notizen haben jeweils eigene Kategorien. Am Computer stehen sie in der Seitenleiste unter dem geöffneten Tool, sortieren und umbenennen kannst du sie in seinen Einstellungen. Notizen lassen sich dort auch als .yaml ein- und auslesen.')),
    part(t('Links'), t('In der Kachelansicht verschiebst du Links mit der Maus, auch in eine andere Kategorie. Import und Export als .yaml findest du in den Einstellungen des Tools.')),
    part(t('Termine und Kalender'), t('Terminlisten sammeln Termine zu einem Thema, zum Beispiel Arzt oder Müllabfuhr. Auf Wunsch erscheinen sie auch im Kalender. Weitere Terminlisten und Kalender legst du in den Einstellungen des Tools an.')),
    part(t('Module'), t('Unter Einstellungen → Module schaltest du Tools ein und aus. Beim Ausschalten bleiben alle Daten erhalten.')),
    part(t('Suche'), t('Gesucht wird in Titeln, Texten, Webadressen, Orten, Listenpunkten und Kategorienamen. Mehrere Wörter müssen alle vorkommen. Treffer im Archiv stehen darunter.')),
    part(t('Archiv'), t('Gelöschtes kommt zuerst ins Archiv und lässt sich dort wiederherstellen. Endgültig gelöscht wird es nach der eingestellten Frist oder von Hand.')), h('p', { class: 'muted small' }, 'One Copilot ' + version));
}
start();
