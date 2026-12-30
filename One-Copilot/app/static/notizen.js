// Notizen: Ein- und Auslesen als .yaml
import { t } from './i18n.js';
import { api, btn, h, icon, openDialog, toast } from './basis.js';
import { loadNav, route } from './app.js';

const EXAMPLE = `- Haushalt:
  - title: Müllabfuhr
    text: |-
      Papier jeden zweiten Mittwoch.
      Biotonne **freitags** rausstellen.
    pinned: true
    created: 2027-01-31T18:30:00Z
- title: Notiz ohne Kategorie
  text: Nur title oder text ist nötig.`;

export const notesYaml = () => [h('h3', null, t('Import und Export als .yaml')), h('p', { class: 'muted' }, t('Der Export enthält alle Notizen ohne das Archiv und lässt sich hier wieder einlesen.')),
  h('div', { class: 'head-tools' }, btn(t('Aus .yaml einlesen'), importNotes), h('a', { class: 'btn', href: '/api/v1/notes/yaml', download: '' }, icon('down'), t('Als .yaml speichern'))),
  h('details', { class: 'example' }, h('summary', null, t('So ist die Datei aufgebaut')), h('pre', null, EXAMPLE))];

export function importNotes() {
  let texts = [];
  const err = h('p', { class: 'form-error', role: 'alert' }), found = h('p', { role: 'status' });
  const safe = fn => async (...a) => { err.textContent = ''; try { await fn(...a); } catch (e) { err.textContent = e.message; } };
  const file = h('input', { type: 'file', accept: '.yaml,.yml', multiple: true, hidden: true, onchange: safe(async () => {
    const list = await Promise.all([...file.files].map(f => f.text())); file.value = ''; if (!list.length) return;
    go.disabled = true; found.textContent = '';
    const r = await api('/notes/yaml/check', { method: 'POST', body: { texts: list } }); texts = list; go.disabled = false;
    found.replaceChildren(h('strong', null, t('{0} Notizen in {1} Kategorien gefunden.', r.notes, r.groups)), r.bad ? ' ' + t('Nicht lesbar und ausgelassen: {0}.', r.bad) : '');
  }) });
  const go = h('button', { class: 'btn primary', disabled: true }, t('Einlesen'));
  const d = h('dialog', { class: 'ask form-dialog' }, h('form', { onsubmit: safe(async e => {
    e.preventDefault(); go.disabled = true;
    try {
      const r = await api('/notes/yaml', { method: 'POST', body: { texts } });
      d.close(); toast(t('{0} Notizen neu, {1} waren schon da.', r.added, r.skipped));
      if (location.hash === '#/notizen') route(); else { await loadNav(); location.hash = '#/notizen'; }
    } catch (x) { go.disabled = false; throw x; }
  }) }, h('h2', null, t('Notizen aus .yaml einlesen')), h('p', { class: 'muted' }, t('Fehlende Kategorien werden angelegt. Vorhandene Notizen bleiben unverändert und werden nicht doppelt eingelesen.')),
  btn(t('.yaml-Dateien auswählen'), () => file.click()), file, found, err, h('div', { class: 'ask-foot' }, btn(t('Abbrechen'), () => d.close()), go)));
  openDialog(d);
}
