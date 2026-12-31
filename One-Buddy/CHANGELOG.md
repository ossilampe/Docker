# Änderungen

## 1.14.0 · 31.12.2026

- Die App heißt jetzt „One-Buddy“. Einträge, Einstellungen und Zugänge bleiben, wie sie sind
- Der Docker-Container heißt in Anleitung und Befehlen jetzt `one-buddy`
- Links: Das eigene Icon wird unter „One-Buddy“ und weiter unter „One Copilot“ gefunden

## 1.13.1 · 31.12.2026

- Links: Icons für One Copilot, STL-Copilot und die Copilot-Apps sind fest dabei und werden auch ohne Internet gefunden
- Links: Zeigt ein Link auf One Copilot selbst, wird das passende Icon gleich vorgeschlagen
- Links: Ein gerade angeklicktes Icon geht nicht mehr verloren, wenn man sofort speichert

## 1.13.0 · 30.12.2026

- Einkaufslisten immer als Kacheln: oben, was fehlt, darunter, was schon im Wagen liegt; Antippen wechselt hin und zurück
- Listen: oben wählbar zwischen „Einkaufslisten“ und „Listen“

## 1.12.0 · 30.12.2026

- Reihenfolge der Module unter Einstellungen → Module änderbar
- Listen: beim Anlegen wählbar zwischen normaler Liste und Einkaufsliste mit Mengen, Abteilungen und „Im Wagen“
- Links: Beschreibung steht im Fenster gleich unter dem Titel und ist unter „Details“ besser zu sehen

## 1.11.0 · 30.12.2026

- Termine: zusätzlich „Wöchentlich“ mit Blättern und Kalenderwoche

## 1.10.0 · 30.12.2026

- Termine: umschaltbar zwischen „Täglich“ (ein Tag zum Blättern) und „Alle Termine“

## 1.9.0 · 30.12.2026

- Je Kalender einstellbar: alle Einträge immer auch unter Termine zeigen, mit Vermerk beim Anlegen
- Abonnierte Kalender lassen sich immer ganztägig zeigen

## 1.8.1 · 30.12.2026

- Der Docker-Container heißt jetzt `one-copilot`

## 1.8.0 · 30.12.2026

- Kalender per Link abonnieren, zum Beispiel Abfallkalender oder Feiertage

## 1.7.1 · 30.12.2026

- Einträge aus Kalendern lassen sich mit einem Häkchen zusätzlich unter Termine zeigen, auch bei Kalendern nur zum Lesen
- Ausführliche Anleitung zum Aufklappen für den Google Kalender
- Neue Seite „Entwickler unterstützen“ im Menü

## 1.7.0 · 30.12.2026

- Kalender von eigenen Servern (CalDAV), zum Beispiel Baikal oder Nextcloud, in beide Richtungen oder nur zum Lesen
- Die App heißt jetzt „One Copilot“

## 1.6.4 · 30.12.2026

- Einstellungen: Namensfelder von Kalendern und Kategorien sind gleich breit, Anzahl und Papierkorb stehen untereinander
- Der letzte eigene Kalender lässt sich löschen, wenn ein Google Kalender da ist, in den man schreiben darf
- Als Kalender-ID wird auch der Link aus den Google-Einstellungen angenommen

## 1.6.3 · 30.12.2026

- Seitenleiste: Kategorien öffnen sich erst beim Anklicken eines Tools, auf Mobilgeräten bleiben sie weg

## 1.6.2 · 30.12.2026

- Hell, Dunkel oder wie das Gerät lässt sich direkt im Menü umschalten
- „Verwalter“ heißt jetzt „Admin“
- Die Seitenleiste zeigt am Computer immer die Kategorien aller Tools, auf Mobilgeräten nur die Tools

## 1.6.1 · 29.12.2026

- Notizen: Kacheln zeigen nur den Namen, drei nebeneinander. Die Liste zeigt drei Zeilen Vorschau
- Notizen öffnen schreibgeschützt, der Stift unten schaltet auf Bearbeiten um

## 1.6.0 · 29.12.2026

- Links, Listen, ToDo und Notizen haben jeweils eigene Kategorien. Die bisherigen gemeinsamen gehen an jedes Tool, das sie benutzt
- Kategorien stehen in der Seitenleiste unter dem geöffneten Tool und lassen sich überall einklappen
- Notizen als .yaml einlesen und speichern
- Einstellungen merken sich den zuletzt offenen Punkt, „Zurück“ verlässt sie sofort

## 1.5.1 · 29.12.2026

- Links: Die Ansicht „Liste“ zeigt nur noch Icon und Name, nach Kategorie sortiert
- Links: Reihenfolge der Ansichten ist jetzt Kacheln, Liste, Details

## 1.5.0 · 29.12.2026

Die Versionszählung geht ab hier mit 1.5.0 weiter.

- Links als Kacheln mit Icon und Name, verschiebbar mit der Maus, Kategorien einklappbar
- Eigene Kategorien nur für Links, bisherige werden übernommen
- Links aus Homepage (`bookmarks.yaml`, `services.yaml`) einlesen und als .yaml speichern
- Beim Anlegen eines Links werden passende Icons aus dem Netz vorgeschlagen, eigene Bilder sind möglich
- Icons sind in der Sicherung enthalten
- Neue Bibliothek PyYAML, deshalb braucht diese Version ein neues Image

## 0.4.0 · 29.12.2026

- Abgleich mit Google Kalender in beide Richtungen, beliebig viele Kalender und Terminlisten, auch nur lesbare
- Sicherung zum Herunterladen, für alles oder je Tool, und Einspielen ohne Überschreiben

## 0.3.0 · 29.12.2026

- Neue Übersicht mit einer Kachel je Tool: Links, Listen, ToDo, Termine, Notizen, Kalender
- Tools sind Module und lassen sich unter Einstellungen → Module ein- und ausschalten, ohne dass Daten verloren gehen
- Je Tool eigene Einstellungen für Farbe, Ansicht und Sortierung, erreichbar über das Menü
- Links als kleine Datenbank mit Adresse, Beschreibung und Kategorie
- ToDo mit Fälligkeit und Wichtig-Stern je Aufgabe, sortiert nach Tagen
- Beliebig viele Terminlisten und Kalender, Wiederholungen, Ansichten für Monat, Woche und Liste
- Sprachen: Deutsch, Englisch, Französisch, Italienisch, Niederländisch, Schwedisch
- Bisherige Listen stehen jetzt unter ToDo

## 0.2.0 · 29.12.2026

- Oberfläche auf Deutsch und Englisch, einstellbar unter Einstellungen → Darstellung
- Update über Menü → Update: signierte Pakete, ohne root und ohne Zugriff auf Docker, mit Sicherung der Datenbank und Rückfall auf die vorherige Version
- Container ist schreibgeschützt und in der Zahl der Prozesse begrenzt
- Eigene Symbole für „Alle“ und die Seitenleiste neu gezeichnet

## 0.1.0 · 29.12.2026

- Erster Entwurf: Notizen, ToDo-Listen, Kategorien, Suche, Archiv, Benutzer, API-Tokens
