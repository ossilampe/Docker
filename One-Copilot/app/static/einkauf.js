// Einkaufsliste: offene Artikel als Kacheln in der Reihenfolge der Abteilungen, Angetipptes liegt darunter „Im Wagen“
import { t } from './i18n.js';
import { api, ask, btn, cats, catsOf, field, guard, h, icon, iconBtn, openDialog, select, setGroups, setTool, tint, toast, tool } from './basis.js';
import { archive, categoryDialog, openEditor, route } from './app.js';

const AREAS = () => [['obst', t('Obst und Gemüse')], ['brot', t('Brot und Backwaren')], ['kuehl', t('Milch, Eier und Kühlregal')], ['fleisch', t('Fleisch, Wurst und Fisch')],
  ['tk', t('Tiefkühl')], ['vorrat', t('Vorrat und Gewürze')], ['suess', t('Süßes und Knabbern')], ['getraenke', t('Getränke')],
  ['drogerie', t('Drogerie')], ['haushalt', t('Haushalt und Putzen')], ['tier', t('Für Tiere')], ['sonst', t('Sonstiges')]];

// Beim Anlegen entscheiden: normale Liste oder Einkaufsliste
export function chooseList(extra) {
  const pick = (ic, name, about, fn) => h('button', { type: 'button', class: 'kind-pick', onclick: guard(async () => { d.close(); await fn(); }) }, icon(ic), h('span', null, h('strong', null, name), h('small', null, about)));
  const d = h('dialog', { class: 'ask', style: tint(tool('listen').color) }, h('h2', null, t('Welche Liste möchtest du anlegen?')), h('div', { class: 'kind-picks' },
    pick('liste', t('Normale Liste'), t('Punkte zum Abhaken, zum Beispiel für eine Packliste.'), () => openEditor({ kind: 'liste', shop: false, title: '', body: '', items: [], category: null, due: null, pinned: false, ...extra })),
    pick('korb', t('Einkaufsliste'), t('Artikel mit Menge, von selbst nach Abteilungen sortiert.'), () => newShop(extra))), h('div', { class: 'ask-foot' }, btn(t('Abbrechen'), () => d.close())));
  openDialog(d);
}
export async function newShop(extra) {
  shopDialog(await api('/notes', { method: 'POST', body: { title: t('Einkaufsliste'), category: null, ...extra, kind: 'liste', shop: true } }));
}

export function shopDialog(note) {
  let n = note, chain = Promise.resolve();
  const state = h('span', { class: 'state', role: 'status' }), pinBox = h('span'), body = h('div', { class: 'shop' }), known = h('datalist', { id: 'bekannt' }), foot = h('div', { class: 'ed-foot' });
  const title = h('input', { class: 'ed-title', 'aria-label': t('Titel'), placeholder: t('Titel'), maxLength: 300, value: n.title, onchange: () => save({ title: title.value }), onkeydown: e => { if (e.key === 'Enter') { e.preventDefault(); text.focus(); } } });
  const text = h('input', { list: 'bekannt', placeholder: t('Zum Beispiel: 2 l Milch, Brot'), 'aria-label': t('Artikel hinzufügen'), maxLength: 2000, required: true, enterKeyHint: 'done', autocomplete: 'off' });
  // Änderungen laufen nacheinander, damit schnelles Tippen und Abhaken nichts durcheinanderbringt
  const send = (path, method, data) => (chain = chain.then(async () => {
    try { n = await api('/notes/' + n.id + path, { method, body: data }); return true; } catch (e) { toast(e.message, { error: true }); n = await api('/notes/' + n.id).catch(() => n); return false; } finally { paint(); }
  }));
  // Titel, Kategorie und Anheften gehen über den ganzen Eintrag, darum vorher den neuesten Stand holen
  const save = values => (chain = chain.then(async () => { try { n = await api('/notes/' + n.id); n = await api('/notes/' + n.id, { method: 'PUT', body: { ...n, ...values } }); return true; } catch (e) { toast(e.message, { error: true }); return false; } finally { paint(); } }));
  const refresh = () => { if (!document.hidden) chain = chain.then(async () => { try { n = await api('/notes/' + n.id); paint(); } catch { /* beim nächsten Mal */ } }); };
  // Getipptes gilt auf dem Bildschirm sofort, auch wenn der Server noch antwortet
  const wish = new Map(), isDone = i => wish.has(i.id) ? wish.get(i.id) : i.done;
  const toggle = async i => { const done = !isDone(i); wish.set(i.id, done); paint(); await send('/items/' + i.id, 'PATCH', { done }); if (wish.get(i.id) === done) { wish.delete(i.id); paint(); } };
  const tile = (i, areas) => h('div', { class: 'shop-tile' + (isDone(i) ? ' bought' : '') }, h('button', { type: 'button', class: 'shop-hit', 'data-item': i.id, 'aria-pressed': String(isDone(i)), title: isDone(i) ? t('Wieder auf die Liste') : t('In den Wagen'), onclick: () => toggle(i) },
    h('strong', null, i.text), i.qty && h('span', null, i.qty), h('small', null, areas.find(([k]) => k === i.area)?.[1])), iconBtn('stift', t('„{0}“ bearbeiten', i.text), () => editItem(i)));
  function paint() {
    const focus = document.activeElement?.dataset?.item, areas = AREAS(), place = i => (areas.findIndex(([k]) => k === i.area) + 1) || 99, open = n.items.filter(i => !isDone(i)).sort((a, b) => place(a) - place(b)), cart = n.items.filter(isDone);
    state.textContent = n.items.length ? t('{0} von {1} im Wagen', cart.length, n.items.length) : '';
    pinBox.replaceChildren(iconBtn('pin', t('Anheften'), () => save({ pinned: !n.pinned }))); pinBox.firstChild.setAttribute('aria-pressed', String(n.pinned));
    const tiles = l => h('div', { class: 'shop-tiles' }, l.map(i => tile(i, areas)));
    body.replaceChildren(...(open.length ? [tiles(open)] : [h('p', { class: n.items.length ? 'all-done' : 'muted' }, n.items.length ? t('Alles im Wagen.') : t('Noch nichts auf der Liste.'))]),
      ...(cart.length ? [h('section', { class: 'cart' }, h('h3', null, icon('korb'), t('Im Wagen')), h('p', { class: 'muted small' }, t('Falsch getippt? Noch einmal antippen, dann steht der Artikel wieder oben.')), tiles(cart), btn(t('Einkauf abschließen'), finish, 'primary'))] : []));
    if (focus) body.querySelector(`[data-item="${CSS.escape(focus)}"]`)?.focus({ preventScroll: true });
  }
  const finish = async () => { if (await ask(t('Einkauf abschließen?'), t('Alles im Wagen verschwindet von der Liste. Offene Artikel bleiben stehen.'), t('Abschließen'), { danger: false })) send('/bought', 'POST'); };
  function editItem(i) {
    const name = h('input', { value: i.text, required: true, maxLength: 2000 }), qty = h('input', { value: i.qty || '', maxLength: 40, placeholder: '500 g' }); let area = i.area;
    const e = h('dialog', { class: 'ask form-dialog', style: tint(tool('listen').color) }, h('form', { onsubmit: async x => { x.preventDefault(); if (await send('/items/' + i.id, 'PUT', { text: name.value, qty: qty.value, area })) e.close(); } },
      h('h2', null, t('Artikel bearbeiten')), h('fieldset', null, field(t('Name'), name), field(t('Menge'), qty), field(t('Abteilung'), select(AREAS(), area, v => { area = v; }, t('Abteilung')), t('Beim nächsten Mal steht der Artikel gleich dort.'))),
      h('div', { class: 'ask-foot' }, btn(t('Entfernen'), async () => { if (await send('/items/' + i.id, 'DELETE')) e.close(); }, 'ghost danger', 'trash'), btn(t('Abbrechen'), () => e.close()), h('button', { class: 'btn primary' }, t('Speichern')))));
    openDialog(e);
  }
  function drawFoot() {
    foot.replaceChildren(h('label', null, t('Art'), select([['einkauf', t('Einkaufsliste')], ['liste', t('Normale Liste')]], 'einkauf', async () => { if (await save({ shop: false })) { setTool('listen', 'part', 'normal'); d.close(); openEditor(n); } else drawFoot(); }, t('Art'))),
      h('label', null, t('Kategorie'), select([['', t('Ohne Kategorie')], ...catsOf('listen').map(c => [c.id, c.name]), ['neu', t('+ Neue Kategorie …')]], cats.some(c => c.id === n.category) ? n.category : '', v => {
        if (v === 'neu') return categoryDialog(async id => { if (id) { setGroups(await api('/overview')); await save({ category: id }); } drawFoot(); }, 'listen');
        save({ category: v ? +v : null });
      }, t('Kategorie'))), btn(t('Fertig'), () => d.close(), 'primary'));
  }
  const form = h('form', { class: 'shop-add', onsubmit: async e => { e.preventDefault(); const v = text.value.trim(); if (!v) return; text.value = ''; text.focus(); if (!await send('/items', 'POST', { text: v }) && !text.value) text.value = v; } }, text, h('button', { class: 'btn primary', 'aria-label': t('Hinzufügen'), title: t('Hinzufügen') }, icon('plus')));
  const d = h('dialog', { class: 'editor', style: tint(tool('listen').color), 'aria-label': t('Einkaufsliste') }, h('div', { class: 'ed-top' }, state, pinBox, iconBtn('archive', t('Ins Archiv'), async () => { await chain; d.close(); archive(n); }), iconBtn('close', t('Schließen'), () => d.close())),
    h('div', { class: 'ed-main' }, title, form, known, body), foot);
  document.addEventListener('visibilitychange', refresh);
  d.addEventListener('close', e => { if (e.target === d) { document.removeEventListener('visibilitychange', refresh); chain.then(route); } });
  openDialog(d); drawFoot(); paint(); text.focus();
  api('/shopping/known').then(l => known.replaceChildren(...l.map(value => h('option', { value })))).catch(() => {});
}
