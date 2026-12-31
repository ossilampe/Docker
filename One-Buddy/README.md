<p align="right"><b>Deutsch</b> · <a href="README.en.md">English</a></p>

<p align="center"><img src="app/static/logo.svg" width="96" alt="Logo von One-Buddy"></p>

# One-Buddy

**Links, Listen, Aufgaben, Termine, Notizen und Kalender auf einer Seite, auf deinem eigenen Server.** One-Buddy läuft als kleiner Docker-Container auf dem NAS oder Heimserver. Deine Daten bleiben bei dir.

Version 1.14.0 · Entwickelt von [ossilampe](https://github.com/ossilampe) · Freie Software unter der [AGPL-3.0](#lizenz) · Dazu gibt es eine **[Android-App](https://github.com/ossilampe/Apps/tree/main/Android/One-Buddy)**

![Übersicht mit allen sechs Modulen](bilder/uebersicht-dunkel.png)

*Alle Bilder zeigen erfundene Beispieldaten.*

## Inhalt

- [Was es kann](#was-es-kann)
- [Rundgang mit Bildern](#rundgang-mit-bildern)
- [Installation](#installation)
- [Android-App verbinden](#android-app-verbinden)
- [Kalender verbinden](#kalender-verbinden)
- [Links und Notizen einlesen](#links-und-notizen-einlesen)
- [Benutzer und Passwort](#benutzer-und-passwort)
- [Aktualisieren und sichern](#aktualisieren-und-sichern)
- [Sicherheit](#sicherheit)
- [Einstellungen im Container](#einstellungen-im-container)
- [Hilfe bei Problemen](#hilfe-bei-problemen)
- [Für Entwickler](#für-entwickler)
- [Lizenz](#lizenz)
- [Änderungen](CHANGELOG.md)

## Was es kann

| Modul | Wofür |
|---|---|
| **Links** | Startseite für deine Dienste und Webseiten, als Kacheln mit Icon, als Liste oder mit Details |
| **Listen** | Einkaufslisten als Kacheln mit Menge und Abteilung, dazu normale Listen zum Abhaken |
| **ToDo** | Aufgaben mit Fälligkeit und Stern, sortiert nach überfällig, heute und später |
| **Termine** | Terminlisten nach Themen, zum Beispiel Arzt oder Müllabfuhr, täglich, wöchentlich oder alle |
| **Notizen** | Freie Texte mit Formatierung (Markdown), nach Kategorien sortiert |
| **Kalender** | Mehrere Kalender in Monat, Woche oder Liste, auf Wunsch abgeglichen mit Google oder dem eigenen Kalenderserver |

Außerdem:

- Jedes Modul lässt sich ausschalten und verschieben, jede Farbe ändern
- Eine Suche über alles
- Gelöschtes kommt zuerst ins Archiv und lässt sich zurückholen
- Speichert beim Schreiben von selbst und warnt, wenn ein anderes Gerät denselben Eintrag geändert hat
- Mehrere Benutzer, jeder sieht nur seine eigenen Einträge
- Sicherung als Datei herunterladen und wieder einspielen
- Hell, dunkel oder wie das Gerät, am Computer und am Handy
- Sechs Sprachen: Deutsch, Englisch, Französisch, Italienisch, Niederländisch, Schwedisch

## Rundgang mit Bildern

### Links

Ein Klick öffnet die Seite. Links lassen sich mit der Maus verschieben, auch in eine andere Kategorie. Beim Anlegen schlägt One-Buddy passende Icons vor, eigene Bilder gehen auch.

![Links als Kacheln](bilder/links.png)

### Einkaufslisten

![Übersicht der Einkaufslisten](bilder/listen.png)

1. Oben hineinschreiben, auch mehreres auf einmal: `2 l Milch, 6 Brötchen, Käse`. Die Menge wird erkannt, die Abteilung schlägt One-Buddy vor und merkt sich deine Änderungen.
2. Kachel antippen: Der Artikel liegt im Wagen und rutscht nach unten.
3. Falsch getippt? Noch einmal antippen holt ihn zurück.

![Geöffnete Einkaufsliste](bilder/einkaufsliste.png)

Über **Listen** oben auf der Seite kommst du zu normalen Listen, zum Beispiel einer Packliste.

### ToDo

Überfälliges steht rot ganz oben. Eine neue Aufgabe schreibst du direkt in die Zeile und wählst Tag und Liste.

![Aufgaben nach Fälligkeit](bilder/todo.png)

### Termine

![Termine](bilder/termine.png)

### Notizen

| Übersicht | Notiz lesen |
|:---:|:---:|
| ![Notizen nach Kategorien](bilder/notizen.png) | ![Geöffnete Notiz](bilder/notiz-lesen.png) |

Eine Notiz öffnet sich zum Lesen. Der Stift unten rechts schaltet auf Bearbeiten um.

### Kalender

![Kalender in der Monatsansicht](bilder/kalender.png)

Termine können sich täglich, wöchentlich, monatlich oder jährlich wiederholen.

### Suche und Archiv

| Suche | Archiv |
|:---:|:---:|
| ![Suche](bilder/suche.png) | ![Archiv](bilder/archiv.png) |

Im Archiv bleibt Gelöschtes 30 Tage. Einstellbar sind auch 7, 90 oder 365 Tage und „Nie“.

### Einstellungen

| Darstellung | Module |
|:---:|:---:|
| ![Darstellung](bilder/einstellungen.png) | ![Module](bilder/einstellungen-module.png) |

![Helles Design](bilder/uebersicht-hell.png)

### Am Handy im Browser

| Übersicht | Einkaufsliste | Kalender |
|:---:|:---:|:---:|
| ![Übersicht am Handy](bilder/handy-uebersicht.png) | ![Einkaufsliste am Handy](bilder/handy-einkauf.png) | ![Kalender am Handy](bilder/handy-kalender.png) |

Bequemer und auch ohne Verbindung lesbar ist die [Android-App](https://github.com/ossilampe/Apps/tree/main/Android/One-Buddy).

## Installation

### Das brauchst du

- ein NAS oder einen Server mit **Docker** und **Docker Compose**
- einen freien Port, vorgesehen ist `8098`

Das Image gibt es für Intel/AMD (x86-64) und ARM (arm64). Getestet ist One-Buddy auf einem UGREEN-NAS mit x86-64.

### 1. docker-compose.yml anlegen

Mehr als diese eine Datei brauchst du nicht:

```yaml
services:
  one-buddy:
    image: ghcr.io/ossilampe/one-buddy:latest
    container_name: one-buddy
    restart: unless-stopped
    user: "1000:1000"
    ports:
      - "8098:8080"                # links der Port, unter dem du die Seite öffnest
    environment:
      TZ: Europe/Berlin
    read_only: true                # schreiben darf der Container nur in /data
    tmpfs:
      - /tmp:mode=1777,size=128m,noexec,nosuid,nodev
    pids_limit: 200
    cap_drop:
      - ALL                        # der Container braucht keine Sonderrechte
    security_opt:
      - no-new-privileges:true
    volumes:
      - daten:/data                # Datenbank mit allen Einträgen

volumes:
  daten:
    name: one-copilot-daten        # früherer Name der App, bleibt so
```

Möchtest du die Daten lieber in einem eigenen Ordner haben, schreibe statt `daten:/data` zum Beispiel `/volume1/docker/one-buddy/data:/data`. Der Ordner muss dem Benutzer gehören, der unter `user` steht. Die Nummern zeigt der Befehl `id` auf dem Server.

### 2. Starten

```bash
docker compose up -d
```

Auf einem NAS kannst du den Text auch in der Docker-Oberfläche als neues Projekt einfügen.

### 3. Ersten Zugang anlegen

Öffne `http://<adresse-des-servers>:8098` und lege deinen Zugang an.

> [!IMPORTANT]
> Mach das direkt nach dem Start: Wer die Seite zuerst öffnet, wird Admin.

### 4. Einrichten

Unter **Menü → Einstellungen** wählst du Sprache, Farben und die Module, die du brauchst. Ausgeschaltete Module verlieren ihre Daten nicht.

### Zugriff von außen

One-Buddy ist für das Heimnetz gedacht. Von unterwegs nimmst du am besten ein VPN. Hinter einem Reverse-Proxy mit https trägst du dessen Adresse als `TRUSTED_PROXY` ein.

## Android-App verbinden

Die App **[One-Buddy für Android](https://github.com/ossilampe/Apps/tree/main/Android/One-Buddy)** zeigt alles auch ohne Verbindung und hakt Einkäufe im Laden offline ab.

1. APK von der [App-Seite](https://github.com/ossilampe/Apps/tree/main/Android/One-Buddy) laden und installieren.
2. Als Serveradresse dieselbe Adresse wie im Browser eintragen, zum Beispiel `192.168.1.10:8098`.
3. Mit demselben Benutzernamen und Passwort anmelden.

Unter **Einstellungen → API-Zugang** siehst du danach den Zugang der App und kannst ihn sperren.

## Kalender verbinden

Alles liegt unter **Einstellungen → Kalender** oder **Einstellungen → Termine**.

![Einstellungen für Kalender](bilder/einstellungen-kalender.png)

| Weg | Richtung | Gut für |
|---|---|---|
| [Link abonnieren](#per-link-abonnieren) | nur lesen | Abfallkalender, Feiertage, Spielpläne |
| [Google Kalender](#google-kalender) | beide Richtungen | den Kalender auf dem Handy |
| [Eigener Server (CalDAV)](#eigener-kalenderserver-caldav) | beide Richtungen oder nur lesen | Baikal, Nextcloud, Radicale |

### Per Link abonnieren

Link einfügen, fertig. Meist endet er auf `.ics`; auch `webcal://` und Links zum Hinzufügen bei Google gehen.

- Die Termine werden alle drei Stunden aktualisiert. Was der Anbieter entfernt, verschwindet auch hier.
- „Immer ganztägig zeigen“ lässt die Uhrzeiten weg, praktisch bei der Müllabfuhr.

### Google Kalender

Der Zugang läuft über ein Google-Dienstkonto, weil Google die übliche Anmeldung nicht an eine private Adresse im Heimnetz zurückleitet. Die ausführliche Anleitung zum Aufklappen steht direkt in der App, hier die Kurzfassung:

1. In der [Google Cloud Console](https://console.cloud.google.com/apis/library/calendar-json.googleapis.com) ein Projekt anlegen und die „Google Calendar API“ aktivieren.
2. Ein Dienstkonto ohne Rolle erstellen und dafür einen JSON-Schlüssel erzeugen.
3. Die Datei in One-Buddy auswählen und danach aus den Downloads löschen. Sie ist wie ein Passwort.
4. In Google Kalender den Kalender für die angezeigte Adresse freigeben, mit dem Recht, Termine zu ändern.
5. Die Kalender-ID in One-Buddy eintragen.

- Eigene Änderungen gehen nach etwa zehn Sekunden hinaus, fremde kommen alle fünf Minuten herein.
- Jeder verbundene Kalender wird neu angelegt. Kalender, die du hier schon hast, gehen nie zu Google.
- Archivieren löscht den Termin auch bei Google, Wiederherstellen legt ihn wieder an. Google trennen ändert dort nichts.
- Bei Regeln wie „jeden ersten Montag“ änderst du die Zeiten nur bei Google, Titel, Ort und Text auch hier.

### Eigener Kalenderserver (CalDAV)

Adresse, Benutzername und Passwort eintragen, dann die Kalender auswählen. Geprüft mit Baikal 0.10.1, dort lautet die Adresse zum Beispiel `http://SERVER:PORT/dav.php`. Der Server muss die Anmeldung „Basic“ anbieten.

- Als „nur lesen“ eingebunden, ändert One-Buddy dort nie etwas.
- Teilnehmer und Erinnerungen, die One-Buddy nicht kennt, bleiben beim Ändern erhalten.

## Links und Notizen einlesen

**Links aus Homepage:** **Einstellungen → Links → Aus .yaml einlesen** liest `bookmarks.yaml` und `services.yaml` von [Homepage](https://gethomepage.dev). Übernommen werden Gruppe, Name, Adresse, Beschreibung und Icon. Vorhandenes wird nicht doppelt angelegt.

Icons kommen aus den mitgewählten Dateien, bei den Copilot-Apps aus dem Programm selbst, sonst aus der freien Sammlung [Dashboard Icons](https://dashboardicons.com). Dafür lädt der Server nur von `cdn.jsdelivr.net`. Deine Webadressen und Suchwörter verlassen den Server dabei nicht, nur die Namen der angezeigten Icons.

**Notizen:** **Einstellungen → Notizen → Aus .yaml einlesen.** Nötig ist nur `title` oder `text`:

```yaml
- Haushalt:
  - title: Müllabfuhr
    text: |-
      Papier jeden zweiten Mittwoch.
    pinned: true
- title: Notiz ohne Kategorie
```

Links und Notizen lassen sich an derselben Stelle auch als .yaml speichern.

## Benutzer und Passwort

Ein Admin legt unter **Einstellungen → Benutzer verwalten** weitere Zugänge an. Jeder sieht nur seine eigenen Einträge, auch der Admin.

**Kein Admin kommt mehr hinein?** Dann hilft die Konsole auf dem Server:

| Befehl | Was er macht |
|---|---|
| `docker exec -it one-buddy verwaltung benutzer` | zeigt alle Benutzer |
| `docker exec -it one-buddy verwaltung passwort NAME` | löscht Passwort und API-Zugänge und gibt ein Einmal-Passwort aus |
| `docker exec -it one-buddy verwaltung admin NAME` | macht einen Benutzer zum Admin |

## Aktualisieren und sichern

**Aktualisieren:** Auf dem Server im Ordner der Compose-Datei ausführen. Alle Einträge bleiben erhalten.

```bash
docker compose pull
docker compose up -d
```

**Früher One Copilot:** Bis Version 1.13.1 hieß die App „One Copilot“. Deine alte Compose-Datei funktioniert weiter. Willst du auch Container und Image umbenennen, nimm die neue Datei und starte einmal mit `docker compose up -d --remove-orphans`. Der Name des Volumes `one-copilot-daten` muss bleiben, sonst startet die App leer. Hast du einen eigenen Ordner für die Daten, trage ihn wieder ein.

Möchtest du bei einer festen Version bleiben, schreibe statt `latest` zum Beispiel `1.14.0`.

> [!NOTE]
> Unter **Menü → Update** steht „Updates sind hier nicht eingerichtet“. Das ist richtig so: Der Knopf ist für unterschriebene Update-Pakete gedacht, die es hier nicht zum Herunterladen gibt.

**Eigene Einträge sichern:** **Einstellungen → Sicherung → Alles herunterladen.** Einspielen ergänzt nur, was fehlt, und ändert nichts Vorhandenes. Passwörter und Zugänge zu anderen Kalendern sind nicht in der Datei.

![Sicherung](bilder/einstellungen-sicherung.png)

**Alles sichern, mit allen Benutzern:** Container stoppen, Daten in eine Datei packen, wieder starten.

```bash
docker compose stop
docker run --rm -v one-copilot-daten:/data:ro -v "$PWD":/ziel alpine tar czf /ziel/one-copilot-daten.tar.gz -C /data .
docker compose start
```

## Sicherheit

- Der Container läuft als normaler Benutzer, schreibgeschützt und ohne Sonderrechte. Er hat keinen Zugriff auf Docker.
- Passwörter und API-Zugänge sind nur als Prüfwert gespeichert, nicht lesbar.
- Es gibt keine Werbung und keine Auswertung. Ins Internet geht One-Buddy nur für Icons und für Kalender, die du selbst verbindest.
- Der Google-Schlüssel, das CalDAV-Passwort und die Links abonnierter Kalender liegen unverschlüsselt in der Datenbank. Schütze deshalb den Datenordner und Kopien davon.

## Einstellungen im Container

| Variable | Bedeutung |
|---|---|
| `TZ` | Zeitzone, zum Beispiel `Europe/Berlin` |
| `TRUSTED_PROXY` | Adresse deines Reverse-Proxys, nur bei https davor |
| `ADMIN_USER`, `ADMIN_PASSWORD` | legt beim allerersten Start den Admin an, statt im Browser |
| `UPDATE_SOURCE` | Quelle für unterschriebene Update-Pakete, siehe [Für Entwickler](#für-entwickler) |

## Hilfe bei Problemen

| Problem | Lösung |
|---|---|
| Die Seite öffnet sich nicht | `docker ps` zeigt, ob der Container läuft, `docker logs one-buddy` zeigt die Meldungen |
| Der Port ist belegt | in der Compose-Datei die linke Zahl ändern, zum Beispiel `"8099:8080"` |
| „unable to open database file“ | der eigene Datenordner gehört nicht dem Benutzer unter `user` |
| „could not find an available … address pool“ | Docker hat keine freien Netze mehr, unter `one-buddy` die Zeile `network_mode: bridge` ergänzen |
| Google findet den Kalender nicht | prüfen, ob er für die ganze angezeigte Adresse freigegeben ist, und ein paar Minuten warten |
| Die Android-App meldet sich nicht an | Handy ins Heimnetz oder VPN, Adresse mit Port eintragen |

Fehler gefunden oder eine Idee? Schreib ein [Issue](https://github.com/ossilampe/Docker/issues).

## Für Entwickler

Python mit FastAPI und SQLite, die Oberfläche ist reines JavaScript ohne Build-Schritt. Die Schnittstelle ist unter `/api/openapi.json` beschrieben, Zugänge dafür gibt es unter **Einstellungen → API-Zugang**.

```bash
pip install -r requirements.txt pytest httpx tzdata
python -m pytest tests
python tests/demo.py demo-daten
```

Der letzte Befehl startet eine Vorschau mit Beispieldaten auf `http://localhost:8098`, Anmeldung `Demo` / `demo-demo`.

Image selbst bauen: `docker build -t one-buddy .`

**Eigene Update-Pakete:** Statt eines neuen Images kannst du ein mit Ed25519 unterschriebenes Paket verteilen. `werkzeuge/schluessel.py` erzeugt dein Schlüsselpaar, `werkzeuge/paket.py` das Paket. Der öffentliche Schlüssel gehört vor dem Bauen des Images in `update_schluessel.txt`. Geprüft wird die Unterschrift vor dem Installieren und bei jedem Start. Den geheimen Schlüssel gibst du nie weiter.

Bis Version 1.6.4 hieß das Programm „Notiz-Copilot“, deshalb kommt der Name an einigen Stellen im Code noch vor.

## Lizenz

Copyright © 2026 ossilampe

One-Buddy steht unter der **[GNU Affero General Public License 3.0](LICENSE)** (AGPL-3.0). Sie gilt für diesen Ordner. In einfachen Worten:

| Du darfst | Du musst |
|---|---|
| es kostenlos nutzen, auch beruflich | Lizenz und Urheberhinweis erhalten |
| den Code ansehen und ändern | deine Änderungen kenntlich machen |
| es an dich anpassen | beim Weitergeben deinen Quellcode unter derselben Lizenz offenlegen |
| es weitergeben | das auch tun, wenn andere deine geänderte Fassung nur über das Netz benutzen |

Wer es nur für sich selbst ändert, muss nichts veröffentlichen. Es gibt keine Garantie. Verbindlich ist der Text in [LICENSE](LICENSE).
