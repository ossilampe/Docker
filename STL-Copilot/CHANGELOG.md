# Änderungen

Alle Versionen von STL-Lotse (bis 1.11.0: STL-Copilot), die neueste zuerst. So aktualisierst du: **Menü → Update** oder [Anleitung](README.md#aktualisieren-und-sichern).

## 1.12.1 · 31.12.2026

- Neu: Wer STL-Lotse noch als STL-Copilot kennt, bekommt nach dem Update einmal einen Hinweis zum neuen Namen

## 1.12.0 · 31.12.2026

- **Neuer Name: Aus STL-Copilot wird STL-Lotse.** Funktionen, Einstellungen und Daten bleiben gleich
- Docker: Du aktualisierst wie bisher, an der Compose-Datei ändert sich nichts. Image und Container heißen weiter `stl-copilot`
- Windows: Das Setup ersetzt die alten Verknüpfungen. Datenordner und Setup-Datei behalten den bisherigen Namen, damit Einstellungen und Updates erhalten bleiben
- Windows: Kopien für den Slicer und für „Öffnen mit“ liegen jetzt unter `Downloads\STL-Lotse`. Der alte Ordner `Downloads\STL-Copilot` bleibt unverändert

## 1.11.0 · 31.12.2026

- Neu: STL-Copilot spricht jetzt auch **Spanisch, Französisch, Italienisch, Niederländisch, Schwedisch und Türkisch**. Umstellen unter **Einstellungen → Darstellung → Sprache**, sonst gilt die Sprache des Browsers
- Die spanische Übersetzung kommt von [Juan-Krlos](https://github.com/Juan-Krlos), vielen Dank dafür ([Meldung 16](https://github.com/ossilampe/Docker/issues/16))
- Die anderen neuen Übersetzungen hat noch kein Muttersprachler geprüft. Klingt etwas falsch, freuen wir uns über eine Meldung. Jede Sprache steht in einer eigenen Datei unter `app/static/lang`

## 1.10.1 · 30.12.2026

- Neu: Der **Filter nach Material und Druckzeit** steht jetzt auch in jedem Ordner. Er zeigt die passenden Dateien aus dem Ordner und seinen Unterordnern
- Verbessert: Große **3MF-Dateien** brauchen beim Einlesen viel weniger Arbeitsspeicher, im Test 0,6 statt 2,9 GB. Modelle, für die der Speicher bisher nicht reichte, werden nach dem Update neu versucht. Danke an [lycson](https://github.com/lycson) für den Patch

## 1.10.0 · 30.12.2026

- Neu: **Filter nach Material und Druckzeit** in den Listen, zum Beispiel PETG bis 2 Stunden. Die Druckzeit steht nur in geslicten Dateien
- Behoben: Eine Datei, die nicht antwortet, konnte das ganze Einlesen aufhalten, zum Beispiel wenn sie nur in der Cloud liegt. Sie wird jetzt nach einer Wartezeit übersprungen
- Neu: Übersprungene Dateien und Ordner erscheinen als Hinweis, die Liste steht unter **Einstellungen → System**
- Behoben: Nach einem Lesefehler galt eine Datei dauerhaft als beschädigt und bekam keine Vorschau mehr. Betroffene Dateien werden nach dem Update einmal neu versucht
- STL-Copilot steht jetzt unter der Lizenz [AGPL-3.0](LICENSE)

## 1.9.1 · 28.12.2026

- Neu: **Rechtsklick auf das große Modell** zeigt ein Menü mit den angehakten Slicern und dem Download. Rechts ziehen verschiebt das Modell wie bisher
- Neu im Windows-Programm: **Öffnen mit …** fragt, mit welchem Programm die Datei geöffnet wird, zum Beispiel FreeCAD. Das Programm bekommt eine Kopie
- Neu für Docker: **Lokal öffnen** ruft den neutralen Link `stlcopilot://open?path=…` auf. Welches Programm er startet, richtest du [auf deinem PC selbst ein](README.md#mit-anderen-programmen-öffnen) ([Meldung 6](https://github.com/ossilampe/Docker/issues/6))
- Beides ist voreingestellt aus. Einschalten unter **Einstellungen → Slicer → Andere Programme**

## 1.9.0 · 28.12.2026

Vier Wünsche aus den Meldungen, vielen Dank für die Ideen!

- Neu: **Als gedruckt markieren**, mit Datum und Notiz. Die Projektliste lässt sich danach filtern, und **Noch nicht gedruckt** steht in der Seitenleiste ([Meldung 8](https://github.com/ossilampe/Docker/issues/8))
- Neu: **Schlagwörter** für Dateien und Ordner, mit Filter und Suche ([Meldung 8](https://github.com/ossilampe/Docker/issues/8))
- Neu: Mit **Auswählen** lassen sich Schlagwörter und Druckmarkierung für viele Dateien auf einmal setzen
- Neu: **Doppelte Dateien** zeigt Dateien mit gleichem Inhalt, auch wenn sie anders heißen. Gelöscht wird nichts ([Meldung 8](https://github.com/ossilampe/Docker/issues/8))
- Neu: **Von MakerWorld holen** legt die Beschreibung eines heruntergeladenen Modells in den Ordner. Das Modell wird an den Dateien erkannt, sonst reicht der Link. Ein Konto ist nicht nötig ([Meldung 5](https://github.com/ossilampe/Docker/issues/5))
- Schlagwörter und Markierungen stehen nur in STL-Copilot, deine Druckdateien bleiben unverändert

## 1.8.1 · 28.12.2026

- Neu: Dateien direkt in **Creality Print** öffnen. Einschalten unter **Einstellungen → Slicer**. Im Windows-Programm startet Creality Print direkt mit einer Kopie der Datei
- Der Weg ist nach dem öffentlichen Quelltext von Creality Print gebaut, aber noch nicht mit dem echten Programm getestet. Rückmeldungen sind willkommen

## 1.8.0 · 28.12.2026

Diese Version behebt Fehler und Schwachstellen, die ein Nutzer bei einer Prüfung gefunden hat. Vielen Dank dafür!

**Bitte einmal selbst erledigen:** Ein Update ändert deine Compose-Datei nicht. Wer bisher das ganze Laufwerk freigibt, sollte das eingrenzen: [Ältere Installation absichern](https://github.com/ossilampe/Docker/tree/main/STL-Copilot#ältere-installation-absichern)

- Sicherheit: Die Vorlage gibt nur noch den Druckordner frei statt des ganzen Laufwerks und nimmt dem Container alle Sonderrechte
- Sicherheit: Der Update-Helfer ist nicht mehr voreingestellt, weil er Docker steuern darf
- Sicherheit: Neue API-Tokens gelten 90 Tage, wenn nichts anderes gewählt ist. Ein neues Passwort sperrt alle Tokens des Benutzers
- Behoben: Nach einer Änderung konnte der Slicer noch die alte Fassung eines Modells bekommen
- Behoben: Favoriten gingen verloren, wenn die Verbindung zum Laufwerk beim Einlesen abbrach
- Behoben: Mehrere Sicherungen einer Beschreibung in derselben Sekunde überschrieben sich
- Vorschauen haben eine Speichergrenze, damit eine riesige Datei nicht den Server ausbremst (`PREVIEW_MEMORY_MB`)
- Neu gezeichnete Symbole, weil einige mit denen von [Kramuri](https://github.com/nyrosmith/kramuri) übereinstimmten

## 1.7.5 · 28.12.2026

- Behoben: „In Bambu Studio öffnen“ funktioniert jetzt auch auf dem Mac. Ursache und Lösung kamen aus [Meldung 2](https://github.com/ossilampe/Docker/issues/2), vielen Dank

## 1.7.4 · 28.12.2026

- Behoben: Der Anycubic Slicer Next meldete beim Öffnen „Der Import in Orca Slicer ist fehlgeschlagen“. Er versteht die Adresse der Datei nur unverschlüsselt und bekommt sie jetzt so. Ursache und Lösung kamen aus [Meldung 4](https://github.com/ossilampe/Docker/issues/4), vielen Dank

## 1.7.3 · 27.12.2026

- Anycubic Slicer Next: Umlaute und Sonderzeichen im Dateinamen werden für den Link umgeschrieben. Sie konnten die Meldung „Der Import in Orca Slicer ist fehlgeschlagen“ auslösen
- Der Link für die Slicer benutzt jetzt genau die Adresse aus dem Browser, auch hinter einem Proxy mit https
- Hilfe zu dieser Meldung unter **Einstellungen → Slicer**

## 1.7.2 · 27.12.2026

- Neu: Modelle im Anycubic Slicer Next öffnen
- Unter **Einstellungen → Slicer** hakst du an, welche Slicer angezeigt werden. Der Anycubic Slicer Next ist anfangs aus
- Docker-Version: Der Anycubic Slicer Next braucht einmal je Windows-PC einen kurzen Befehl, er steht in den Einstellungen

## 1.7.1 · 26.12.2026

- Die Windows-Version hat jetzt einen eigenen Platz auf GitHub: [Windows](https://github.com/ossilampe/Windows/tree/main/STL-Copilot). Die Suche nach Updates schaut dort nach. Wer Version 1.7.0 unter Windows installiert hat, lädt das neue Setup bitte einmal von Hand.

## 1.7.0 · 26.12.2026

- Neu: STL-Copilot als normales Windows-Programm mit Setup, ohne Docker und ohne Anmeldung
- Windows: Ordner von Laufwerken, USB-Platten und aus dem Netzwerk auswählen
- Windows: Unter **Menü → Update** steht, wenn es ein neues Setup gibt

## 1.6.2 · 26.12.2026

- Unter **Menü → Entwickler** gibt es einen Knopf, um eine E-Mail zu schreiben

## 1.6.1 · 26.12.2026

- Während des ersten Abgleichs mit MakerWorld zeigt jedes Projekt den Fortschritt statt „nicht gefunden“
- Das Bambu-Konto lässt sich auch über den Profilnamen eintragen, wenn es in den eigenen Projektdateien steht

## 1.6.0 · 26.12.2026

- Neu: Abgleich mit dem eigenen MakerWorld-Profil, ohne Passwort
- Neu: Schild „Auf MakerWorld“ und Filter „Veröffentlicht“ und „Nicht veröffentlicht“
- Neu: Beschreibung von MakerWorld als md-Datei in den Projektordner legen, per Knopf oder automatisch
- Listen merken sich beim Zurückgehen die Stelle
- Die Seite „Unterstützen“ zeigt am PC einen QR-Code

## 1.5.9 · 26.12.2026

- Urheber, Lizenz und Quelle lassen sich für Ordner und einzelne Dateien eintragen, die Druckdateien bleiben unverändert

## 1.5.8 · 26.12.2026

- Urheber, Lizenz und Quelle stehen in der Detailansicht, soweit sie in den Dateien angegeben sind

## 1.5.7 · 26.12.2026

- Kacheln zeigen das echte Bauteil aus Fusion-, SolidCraft- und FreeCAD-Dateien, wenn darin ein Vorschaubild steckt
- Deutliche Meldung bei der Suche nach Updates

## 1.5.6 · 26.12.2026

- Eigene farbige Symbole für Dateien aus CAD-Programmen

## 1.5.5 · 26.12.2026

- Klarerer Hinweis zum Aktualisieren von Hand

## 1.5.4 · 26.12.2026

- Neu: Menüpunkt „Update“ mit Installation per Knopfdruck

## 1.5.3 · 26.12.2026

- Der Ordner mit den Druckdateien wird beim ersten Start im Browser ausgewählt
- Willkommensfenster für den Einstieg

## 1.5.2 · 26.12.2026

- Druckzeit, Gewicht und Filament aus 3MF- und G-Code-Dateien
- Fertiges Image auf GitHub, zur Installation reicht die Compose-Datei

## 1.5.1 · 25.12.2026

- Erste veröffentlichte Version
