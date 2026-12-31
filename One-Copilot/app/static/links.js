// Links: Kacheln mit Icons, Formular mit Icon-Auswahl, Ein- und Auslesen als .yaml
import { t } from './i18n.js';
import { api, btn, catsOf, field, guard, h, icon, iconBtn, openDialog, select, setGroups, toast } from './basis.js';
import { categoryDialog, formDialog, host, loadNav, noteCard, openEditor, route, sections, titleOf } from './app.js';

const letter = n => h('span', { class: 'link-mark', 'aria-hidden': 'true' }, titleOf(n).trim()[0].toUpperCase());
export const linkMark = n => n.icon ? h('img', { class: 'link-icon', src: '/api/v1/icons/' + n.icon, alt: '', loading: 'lazy', draggable: 'false', onload: e => contrast(e.target) }) : letter(n);
// Fast nur schwarze oder weiße Icons bekommen im gleich hellen Design eine Fläche dahinter, sonst sähe man sie nicht
function contrast(img) {
  const c = h('canvas', { width: 24, height: 24 }), x = c.getContext('2d'); x.drawImage(img, 0, 0, 24, 24);
  const p = x.getImageData(0, 0, 24, 24).data; let seen = 0, dark = 0, light = 0;
  for (let i = 0; i < p.length; i += 4) if (p[i + 3] > 128) { const l = 0.3 * p[i] + 0.59 * p[i + 1] + 0.11 * p[i + 2]; seen++; dark += l < 70; light += l > 215; }
  if (seen < 500) { img.classList.toggle('ink-dark', dark > seen * 0.75); img.classList.toggle('ink-light', light > seen * 0.75); }
}

// ------------------------------------------------------------ Seite
export function linkTiles(notes, set, only) {
  const tiles = set.view !== 'karten', move = tiles && set.sort === 'eigene';
  let drag = null;
  const drop = guard(async (cat, list, before) => {
    const id = drag; drag = null; if (!id || before === id) return;
    const ids = list.map(n => n.id).filter(x => x !== id); ids.splice(before ? ids.indexOf(before) : ids.length, 0, id);
    await api('/links/order', { method: 'PUT', body: { category: cat?.id ?? null, ids } }); route();
  });
  const target = (el, cat, list, before) => {
    if (!move) return el;
    el.addEventListener('dragover', e => { if (drag) { e.preventDefault(); e.stopPropagation(); el.classList.add('drop'); } });
    el.addEventListener('dragleave', () => el.classList.remove('drop'));
    el.addEventListener('drop', e => { e.preventDefault(); e.stopPropagation(); el.classList.remove('drop'); drop(cat, list, before); });
    return el;
  };
  const tile = (n, cat, list) => target(h('article', { class: 'app-tile', draggable: move, ondragstart: e => { drag = n.id; e.dataTransfer.effectAllowed = 'move'; e.dataTransfer.setData('text/plain', n.url); }, ondragend: () => { drag = null; } },
    h('a', { href: n.url, target: '_blank', rel: 'noopener noreferrer', draggable: 'false', title: [host(n.url), n.body.trim()].filter(Boolean).join('\n') }, linkMark(n), h('span', null, titleOf(n))),
    n.pinned && icon('pin', 'pin'), iconBtn('stift', t('{0} bearbeiten', titleOf(n)), guard(async () => openEditor(await api('/notes/' + n.id))))), cat, list, n.id);
  return sections('links', notes, only, (list, c) => tiles ? target(h('div', { class: set.view === 'zeilen' ? 'apps as-list' : 'apps' }, list.map(n => tile(n, c, list))), c, list)
    : h('div', { class: 'grid' }, list.map(n => noteCard(n, set.view))), target);
}

// ------------------------------------------------------------ Formular
export function linkDialog(n, describe) {
  let pic = { icon: n.icon || '', icon_name: n.icon_name || '' }, typed = false, timer, asked = 0, busy = null;
  const wait = p => { busy = p.catch(() => {}); return p; }; // Speichern wartet, bis ein gewähltes Icon da ist
  const url = h('input', { required: true, maxLength: 2000, inputMode: 'url', autocomplete: 'off', placeholder: 'https://', value: n.url || '' }), title = h('input', { maxLength: 300, value: n.title, autocomplete: 'off' });
  const text = h('textarea', { rows: 3, placeholder: t('Was ist das für ein Link, wohin führt er, wofür ist er gut?') }), catBox = h('span', { class: 'contents' }); text.value = n.body;
  let cat = n.category ?? null;
  const drawCat = () => catBox.replaceChildren(select([['', t('Ohne Kategorie')], ...catsOf('links').map(c => [c.id, c.name]), ['neu', t('+ Neue Kategorie …')]], cat ?? '', v => {
    if (v !== 'neu') { cat = v ? +v : null; return; }
    categoryDialog(async id => { if (id) { setGroups(await api('/overview')); cat = id; } drawCat(); }, 'links');
  }, t('Kategorie')));
  // Ohne Vorsatz: im Heimnetz (IP, .local, Name ohne Punkt) http, sonst https
  const full = () => { const v = url.value.trim(); return /^[a-z][a-z0-9+.-]*:(?!\d)/i.test(v) ? v : (/^(\d+(\.\d+){3}|[^./:]+|[^/:]+\.(local|lan|home|box))(:\d+)?(\/|$)/i.test(v) ? 'http://' : 'https://') + v; };
  const name = () => title.value.trim() || host(full());
  // Zeigt der Link auf diese Seite selbst, ist das Icon klar, egal wie er heißt
  const self = () => { try { return new URL(full()).origin === location.origin; } catch { return false; } };

  const now = h('div', { class: 'icon-now' }), hits = h('div', { class: 'icon-hits' }), info = h('p', { class: 'muted small', role: 'status' });
  const q = h('input', { type: 'search', maxLength: 100, placeholder: t('Icon suchen'), 'aria-label': t('Icon suchen'), onkeydown: e => { if (e.key === 'Enter') e.preventDefault(); }, oninput: () => { typed = !!q.value.trim(); later(); } });
  const own = h('input', { type: 'file', accept: 'image/png,image/jpeg,image/webp,image/gif,image/x-icon,.ico', hidden: true, onchange: guard(async () => { const f = own.files[0]; if (!f) return; own.value = ''; pic = { ...await wait(api('/icons', { method: 'POST', raw: f })), icon_name: f.name.slice(-100) }; draw(); }) });
  const draw = () => {
    now.replaceChildren(linkMark({ ...n, ...pic, title: name() || '?' }), h('span', { class: 'muted small' }, pic.icon ? pic.icon_name : t('Noch kein Icon')), btn(t('Eigenes Bild'), () => own.click(), 'small'), pic.icon ? btn(t('Entfernen'), () => { pic = { icon: '', icon_name: '' }; draw(); later(); }, 'small ghost') : '');
    hits.querySelectorAll('button').forEach(b => b.setAttribute('aria-pressed', String(!!pic.icon && b.dataset.name + '.png' === pic.icon_name)));
  };
  const look = async () => {
    const word = typed ? q.value.trim() : self() ? 'One Copilot' : title.value.trim(), mine = ++asked;
    if (word.length < 2) { hits.replaceChildren(); info.textContent = ''; return; }
    try {
      const found = await api('/icons/search?q=' + encodeURIComponent(word)); if (mine !== asked) return;
      info.textContent = found.length ? t('Vorschläge für „{0}“, zum Übernehmen anklicken', word) : t('Kein Icon für „{0}“ gefunden. Versuche ein anderes Wort.', word);
      hits.replaceChildren(...found.map(x => h('button', { type: 'button', title: x, 'aria-label': x, 'data-name': x, onclick: guard(async e => { const b = e.currentTarget; b.disabled = true; try { pic = await wait(api('/icons/net/' + x, { method: 'POST' })); draw(); } finally { b.disabled = false; } }) }, h('img', { src: '/api/v1/icons/net/' + x, alt: '', loading: 'lazy', onerror: e => { e.target.replaceWith(x.slice(0, 12)); } }))));
      draw();
    } catch (e) { if (mine === asked) { hits.replaceChildren(); info.textContent = e.message; } }
  };
  const later = () => { clearTimeout(timer); timer = setTimeout(look, 350); };
  title.addEventListener('input', () => { if (!pic.icon) draw(); if (!typed && !pic.icon) later(); });
  url.addEventListener('input', () => { if (!pic.icon) draw(); if (!typed && !pic.icon) later(); });
  drawCat(); draw();
  const d = formDialog(n, n.id ? t('Link') : t('Neuer Link'), [field(t('Webadresse'), url), field(t('Titel'), title), field(t('Beschreibung'), text), h('div', { class: 'field' }, h('span', null, t('Icon')), now, q, hits, info, own), field(t('Kategorie'), catBox)],
    async () => { await busy; return { url: full(), title: title.value, body: text.value, category: cat, ...pic }; });
  if (!pic.icon && (title.value || self()) && !n.archived) look();
  if (describe) text.focus();
  return d;
}

// ------------------------------------------------------------ .yaml
export const yamlSettings = () => [h('h3', null, t('Import und Export als .yaml')), h('p', { class: 'muted' }, t('Im Aufbau der Lesezeichen von Homepage. Der Import liest bookmarks.yaml und services.yaml.')),
  h('div', { class: 'head-tools' }, btn(t('Aus .yaml einlesen'), importDialog), h('a', { class: 'btn', href: '/api/v1/links/yaml', download: '' }, icon('down'), t('Als .yaml speichern')))];

export function importDialog() {
  let texts = [], need = [], files = [];
  const err = h('p', { class: 'form-error', role: 'alert' }), step = h('div', { class: 'import' }), status = h('p', { role: 'status' }), stem = x => x.toLowerCase().replace(/\.(png|svg|webp|jpe?g|gif|ico)$/, '');
  const safe = fn => async (...a) => { err.textContent = ''; try { await fn(...a); } catch (e) { err.textContent = e.message; } };
  const yaml = h('input', { type: 'file', accept: '.yaml,.yml', multiple: true, hidden: true, onchange: safe(async () => {
    const list = await Promise.all([...yaml.files].map(f => f.text())); yaml.value = ''; if (!list.length) return;
    go.disabled = true; const r = await api('/links/yaml/check', { method: 'POST', body: { texts: list } }); texts = list; need = r.icons; files = []; go.disabled = false;
    step.replaceChildren(h('p', null, h('strong', null, t('{0} Links in {1} Kategorien gefunden.', r.links, r.groups)), r.bad > 0 && ' ' + t('{0} ohne gültige Webadresse werden ausgelassen.', r.bad)),
      ...(need.length ? [h('p', { class: 'muted' }, t('{0} Icons werden genannt. Wähle dazu alle Dateien aus dem Icon-Ordner von Homepage. Was fehlt, sucht der Server in der freien Sammlung Dashboard Icons.', need.length)), btn(t('Icon-Dateien auswählen'), () => pics.click())] : []));
    status.textContent = '';
  }) });
  const pics = h('input', { type: 'file', accept: 'image/*,.ico', multiple: true, hidden: true, onchange: () => { files = [...pics.files].filter(f => need.includes(stem(f.name)) && !/\.svg$/i.test(f.name)); pics.value = ''; status.textContent = t('{0} passende Icon-Dateien ausgewählt.', files.length); } });
  const go = h('button', { class: 'btn primary', disabled: true }, t('Einlesen'));
  const d = h('dialog', { class: 'ask form-dialog' }, h('form', { onsubmit: safe(async e => {
    e.preventDefault(); go.disabled = true; status.textContent = t('Wird eingelesen …');
    try {
      const icons = {}; let lost = 0;
      for (const f of files) { try { icons[f.name] = (await api('/icons', { method: 'POST', raw: f })).icon; } catch (x) { if (x.code !== 'icon_ungueltig') throw x; lost++; } }
      const r = await api('/links/yaml', { method: 'POST', body: { texts, icons } });
      d.close(); toast(t('{0} Links neu, {1} waren schon da, {2} mit Icon.', r.added, r.skipped, r.icons)); if (!r.online) toast(t('Die Icon-Sammlung im Netz ist gerade nicht erreichbar.'), { error: true });
      if (lost) toast(t('{0} Icon-Dateien waren nicht lesbar.', lost), { error: true });
      if (location.hash === '#/links') route(); else { await loadNav(); location.hash = '#/links'; }
    } catch (x) { status.textContent = ''; go.disabled = false; throw x; }
  }) }, h('h2', null, t('Links aus .yaml einlesen')), h('p', { class: 'muted' }, t('Wähle bookmarks.yaml, services.yaml oder beide zusammen. Übernommen werden nur Kategorie, Name, Adresse, Beschreibung und Icon. Zugangsdaten aus services.yaml werden nicht gespeichert.')),
  btn(t('.yaml-Dateien auswählen'), () => yaml.click()), yaml, pics, step, status, err, h('div', { class: 'ask-foot' }, btn(t('Abbrechen'), () => d.close()), go)));
  openDialog(d);
}
