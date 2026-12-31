<p align="right"><b>Deutsch</b> · <a href="README.en.md">English</a></p>

<p align="center"><img src="app/static/logo.svg" width="96" alt="Logo von STL-Lotse"></p>

# STL-Lotse

**Deine 3D-Druck-Sammlung im Browser.** STL-Lotse zeigt die Ordner auf deinem NAS, Server oder Windows-PC als Projekte: mit drehbaren 3D-Vorschauen, Beschreibungen, Suche, Download und direktem Öffnen im Slicer.

Version 1.12.0 · Entwickelt von [ossilampe](https://github.com/ossilampe) · Für NAS und Server (Docker) oder als [Windows-Programm](https://github.com/ossilampe/Windows/tree/main/STL-Copilot)

> **Neuer Name:** STL-Lotse hieß bis Version 1.11.0 STL-Copilot. Deine Daten bleiben, und du aktualisierst wie bisher. Image, Container und Adressen heißen im Hintergrund weiter `stl-copilot`, damit bestehende Installationen Updates bekommen.

![Projekte mit 3D-Vorschau](bilder/projekte-dunkel.png)

Alle Modelle in der Übersicht drehen sich, wenn du mit der Maus darüberfährst oder daran ziehst:

![Drehende 3D-Vorschauen](bilder/drehen.gif)

*Die Bilder zeigen Beispieldaten.*

## Inhalt

- [Was es kann](#was-es-kann)
- [Rundgang mit Bildern](#rundgang-mit-bildern)
- [Installation mit Docker](#installation-mit-docker)
- [Installation unter Windows](#installation-unter-windows)
- [Passwort vergessen](#passwort-vergessen)
- [Abgleich mit MakerWorld](#abgleich-mit-makerworld)
- [Aktualisieren und sichern](#aktualisieren-und-sichern)
- [Einstellungen im Container](#einstellungen-im-container)
- [Android-App und API](#android-app-und-api)
- [Hilfe bei Problemen](#hilfe-bei-problemen)
- [Für Entwickler](#für-entwickler)
- [Lizenz](#lizenz)
- [Änderungen](CHANGELOG.md)

## Was es kann

**Sammlung und Ordner**

- Deine Ordnerstruktur ist die Projektstruktur, nichts wird importiert, verschoben oder umbenannt
- Beliebig viele Bibliotheken, auf Wunsch schreibgeschützt
- Ansicht als Kacheln, Liste mit Details oder einfache Liste
- Suche in Namen und Beschreibungen, Sortierung und Favoriten
- [Schlagwörter und „Gedruckt“](#schlagwörter-gedruckt-und-doppelte-dateien) mit Filter, auch für viele Dateien auf einmal
- Doppelte Dateien finden, auch wenn sie anders heißen
- [Filter nach Material und Druckzeit](#druckzeit-gewicht-und-filament)
- Listen merken sich beim Zurückgehen die Stelle

**Vorschau und Druckangaben**

- Drehbare 3D-Modelle für STL, 3MF, OBJ, STEP und GLB
- G-Code als Druckbahnen, Schicht für Schicht
- Druckzeit, Gewicht, Filamente mit Farbe und Einstellungen aus 3MF und G-Code
- Maße und Volumen des Modells
- Bauteilbilder aus Fusion-, SolidCraft- und FreeCAD-Dateien, eigene Symbole für weitere CAD-Programme

**Beschreibung und Herkunft**

- md-Dateien im Ordner anzeigen und direkt im Browser bearbeiten
- Urheber, Lizenz und Quelle anzeigen und selbst eintragen
- [Abgleich mit MakerWorld](#abgleich-mit-makerworld): sehen, welche Projekte schon veröffentlicht sind, und die Beschreibung übernehmen, auch bei heruntergeladenen Modellen

**Drucken und Herunterladen**

- Am PC mit einem Klick in Bambu Studio, OrcaSlicer, Anycubic Slicer Next oder Creality Print öffnen, die Auswahl triffst du in den Einstellungen
- Auf Wunsch [jedes andere Programm](#mit-anderen-programmen-öffnen), zum Beispiel FreeCAD
- Einzelne Dateien oder ganze Ordner als ZIP laden

**Benutzer und Betrieb**

- Leser, Bearbeiter und Verwalter mit eigenen Rechten
- API-Tokens für Apps und Skripte, mit QR-Code, einzeln sperrbar
- Einrichtung im Browser, auf Wunsch Updates per Knopfdruck
- Hell oder dunkel, eigene Farben, 8 Sprachen (Deutsch, Englisch, Spanisch, Französisch, Italienisch, Niederländisch, Schwedisch, Türkisch), auch am Handy

Was in welcher Version dazugekommen ist, steht in der [Änderungsliste](CHANGELOG.md) und unter [Releases](https://github.com/ossilampe/Docker/releases).

### Welche Dateien eine Vorschau haben

| Art | Formate |
|---|---|
| 3D-Modelle | STL, 3MF, OBJ, STEP/STP, GLB |
| Druckbahnen | G-Code, `.gcode.3mf` |
| Bilder | JPG, PNG, WebP, GIF, SVG, BMP, AVIF |
| Dokumente und Text | PDF, MD, TXT, CSV, JSON, YAML, XML, SCAD, Quelltext |
| Video und Ton | MP4, WebM, MP3, OGG, WAV |
| Archive | ZIP (Inhaltsliste) |

CAD-Dateien aus Fusion, SolidCraft, FreeCAD, Blender, SketchUp, SolidWorks, Inventor und weiteren Programmen bekommen ein eigenes farbiges Symbol und lassen sich herunterladen. Bei Fusion, SolidCraft und FreeCAD zeigt die Kachel das Bauteil, wenn in der Datei ein Vorschaubild steckt. In der Detailansicht jeder Datei stehen Urheber, Lizenz und Quelle, soweit sie in der Datei oder in einer `LICENSE.txt` daneben angegeben sind, zum Beispiel bei Modellen von MakerWorld und Thingiverse. Fehlen sie, lassen sie sich für einen ganzen Ordner oder eine einzelne Datei eintragen. Die Druckdateien bleiben dabei unverändert. Die Symbole sind selbst gezeichnet, alle Programmnamen gehören ihren jeweiligen Inhabern.

![CAD-Dateien mit Bauteilbild und Symbol](bilder/cad-vorschau.png)

## Rundgang mit Bildern

### Projektordner

Ein Klick auf ein Projekt öffnet den Ordner mit Beschreibung und allen Dateien. Unterordner wie „STL“ oder „Bilder“ zählen zum Projekt.

![Geöffneter Projektordner](bilder/ordner.png)

### Beschreibung bearbeiten

Links schreibst du, rechts siehst du das Ergebnis. Bilder aus dem Ordner fügst du über eine Auswahl ein. Vor jedem Speichern wird die alte Fassung gesichert.

![Beschreibung bearbeiten](bilder/beschreibung-bearbeiten.png)

Gesucht wird nach `Beschreibung.md`, `README.md`, `description.md` und `index.md`, danach nach der ersten anderen md-Datei.

### Modell ansehen und im Slicer öffnen

In der großen Ansicht siehst du Maße, Volumen und Bauplatte. Mit den Pfeiltasten blätterst du weiter.

![3D-Ansicht eines STL-Modells](bilder/viewer-stl.png)

| 3MF | G-Code Schicht für Schicht |
|:---:|:---:|
| ![3MF-Datei](bilder/viewer-3mf.png) | ![G-Code mit Schichtregler](bilder/viewer-gcode.png) |

> [!NOTE]
> Die Slicer-Knöpfe gibt es nur am PC, denn die Slicer laufen nicht auf dem Handy. Welche erscheinen, hakst du unter **Einstellungen → Slicer** an. Bei OrcaSlicer muss in dessen Einstellungen die Verknüpfung für `orcaslicer://`-Links eingeschaltet sein.

**Anycubic Slicer Next** (ab Version 2) meldet seinen Link bei Windows nicht selbst an. Deshalb öffnest du auf jedem Windows-PC einmal die Eingabeaufforderung und führst diesen Befehl aus:

```bat
reg copy HKCR\acnext HKCU\Software\Classes\anycubicslicer /s /f
```

Er kopiert nur den vorhandenen Eintrag des Slicers für dein Windows-Konto. Im [Windows-Programm](https://github.com/ossilampe/Windows/tree/main/STL-Copilot) ist das nicht nötig, auf Mac und Linux lädst du die Datei herunter und öffnest sie im Slicer.

**Creality Print** hakst du ebenfalls unter **Einstellungen → Slicer** an. Öffne STL-Lotse dafür am besten über die http-Adresse mit der IP des Servers, denn mit https-Adressen kann der Import in Creality Print scheitern.

### Mit anderen Programmen öffnen

Ein Rechtsklick auf das große Modell zeigt alle Wege, die Datei zu öffnen. Rechts ziehen verschiebt das Modell wie bisher. Für Programme außer den Slicern setzt du unter **Einstellungen → Slicer → Andere Programme** ein Häkchen, voreingestellt ist es aus.

- **Windows-Programm: „Öffnen mit …“.** Windows fragt nach dem Programm. Es bekommt eine Kopie aus dem Ordner `Downloads\STL-Lotse`, deine Datei in der Sammlung bleibt unverändert. Bei Baugruppen fehlen in der Kopie die verknüpften Einzelteile.
- **Docker im Browser: „Lokal öffnen“.** Eine Webseite darf das Windows-Menü nicht aufrufen. STL-Lotse ruft deshalb nur einen neutralen Link auf, und was er startet, richtest du auf deinem PC selbst ein:

```
stlcopilot://open?path=/Bibliothek/Ordner/Datei.FCStd
```

Der Link enthält den Namen der Bibliothek und den Pfad der Datei darin, Sonderzeichen sind verschlüsselt (`%20` für ein Leerzeichen). Den Ort des Ordners auf deinem PC ergänzt dein Skript.

> Auch fremde Webseiten können so einen Link aufrufen. Dein Skript darf deshalb nur Dateien aus deinem Druckordner öffnen und muss Pfade mit `..` ablehnen. Für die Einrichtung auf deinem PC gibt es hier keine Unterstützung.

### Druckzeit, Gewicht und Filament

STL-Lotse liest die Druckangaben aus 3MF- und G-Code-Dateien. Das Wichtigste steht schon auf der Kachel:

![Kacheln mit Druckzeit, Gewicht und Filamentfarben](bilder/druck-kacheln.png)

Beim Anklicken kommen alle Einzelheiten dazu: Menge je Filament, Platten mit Bild und Teilen, Schichthöhe, Füllung, Wände, Düse und Drucker.

| Geslicte Datei | Projektdatei |
|:---:|:---:|
| ![Druckangaben einer geslicten Datei](bilder/druck-geslict.png) | ![Druckangaben einer Projektdatei](bilder/druck-projekt.png) |

| Datei | Filament, Farben, Einstellungen | Druckzeit und Mengen |
|---|:---:|:---:|
| Geslicte Datei `.gcode.3mf` | ja | ja |
| G-Code aus Bambu Studio, OrcaSlicer, PrusaSlicer | ja | ja |
| G-Code aus Cura | teilweise | Zeit und Länge |
| Projektdatei `.3mf` aus Bambu Studio oder OrcaSlicer | ja | nein |

In den Listen und in jedem Ordner filterst du nach **Material** und **Druckzeit**, zum Beispiel PETG bis 2 Stunden. Im Ordner zählen auch die Dateien aus seinen Unterordnern. Bei den Projekten reicht es, wenn eine Datei darin passt. Die Auswahl erscheint, sobald Druckangaben eingelesen sind.

> [!NOTE]
> Projektdateien enthalten keine Druckzeit und keine Gramm, weil diese erst beim Slicen entstehen. Exportiere die Platte in Bambu Studio als geslicte Datei, wenn du sie sehen möchtest.

### Drei Ansichten

| Kacheln | Liste mit Details | Liste |
|:---:|:---:|:---:|
| ![Kacheln](bilder/ansicht-kacheln.png) | ![Liste mit Details](bilder/ansicht-details.png) | ![Liste](bilder/ansicht-liste.png) |

### Schlagwörter, Gedruckt und doppelte Dateien

In jedem Ordner und in der großen Ansicht vergibst du Schlagwörter und markierst Drucke mit Datum und Notiz. Mit **Auswählen** geht das für viele auf einmal. Danach filterst du die Projekte nach **Gedruckt** oder **Noch nicht gedruckt** oder klickst links auf ein Schlagwort.

![Projekte mit Schlagwörtern und Druckmarkierung](bilder/schlagwoerter.png)

**Doppelte Dateien** vergleicht den Inhalt der Druck- und CAD-Dateien und Archive, nicht den Namen. STL-Lotse zeigt die Kopien nur an, gelöscht wird nichts.

![Doppelte Dateien](bilder/doppelte-dateien.png)

Schlagwörter und Markierungen stehen nur in der Datenbank von STL-Lotse. Sie gehören zum Pfad der Datei: Wenn du sie umbenennst oder verschiebst, gehen sie verloren.

### Hell oder dunkel, wie du magst

![Helles Design](bilder/projekte-hell.png)

![Einstellungen für die Darstellung](bilder/einstellungen-darstellung.png)

### Am Handy

| Projekte | Ordner | Modell |
|:---:|:---:|:---:|
| ![Projekte am Handy](bilder/handy-projekte.png) | ![Ordner am Handy](bilder/handy-ordner.png) | ![Modell am Handy](bilder/handy-viewer.png) |

### Benutzer verwalten

| Rolle | Ansehen und laden | Beschreibungen bearbeiten | Benutzer und Bibliotheken verwalten |
|---|:---:|:---:|:---:|
| Leser | ja | nein | nein |
| Bearbeiter | ja | ja | nein |
| Verwalter | ja | ja | ja |

![Benutzerverwaltung](bilder/einstellungen-benutzer.png)

### Bibliotheken und System

| Bibliotheken | System |
|:---:|:---:|
| ![Bibliotheken](bilder/einstellungen-bibliotheken.png) | ![Systemeinstellungen](bilder/einstellungen-system.png) |

## Installation mit Docker

### Das brauchst du

- einen Server oder ein NAS mit **Docker** und **Docker Compose**
- den Ordner, in dem deine Druckdateien liegen, zum Beispiel `/volume1/Name/3D`

Getestet ist STL-Lotse auf einem UGREEN-NAS mit Intel-/AMD-Prozessor (x86-64).

### 1. Benutzernummer herausfinden

Der Container soll mit dem Benutzer laufen, dem deine Dateien gehören:

```bash
id
```

Die Ausgabe enthält zum Beispiel `uid=1000` und `gid=10`. Daraus wird im nächsten Schritt `user: "1000:10"`.

### 2. docker-compose.yml anlegen

Mehr als diese eine Datei brauchst du nicht. Passe `user` und den Druckordner vor `:/bibliotheken/3D-Druck` an:

```yaml
services:
  stl-copilot:
    image: ghcr.io/ossilampe/stl-copilot:latest
    container_name: stl-copilot
    restart: unless-stopped
    user: "1000:1000"              # Benutzer- und Gruppennummer aus Schritt 1
    ports:
      - "8095:8080"                # links der Port, unter dem du die Seite öffnest
    environment:
      TZ: Europe/Berlin
    cap_drop:
      - ALL                        # der Container braucht keine Sonderrechte
    security_opt:
      - no-new-privileges:true
    volumes:
      - daten:/data                # Datenbank und Vorschauen
      - /volume1/Name/3D:/bibliotheken/3D-Druck   # links dein Druckordner

volumes:
  daten:
    name: stl-copilot-daten
```

So kann die Zeile je nach Gerät aussehen (Nummer oder Name können bei dir anders sein):

| Gerät | Zeile unter `volumes` |
|---|---|
| UGREEN | `- /volume1/Name/3D:/bibliotheken/3D-Druck` |
| Synology | `- /volume1/3D-Druck:/bibliotheken/3D-Druck` |
| QNAP | `- /share/CACHEDEV1_DATA/3D-Druck:/bibliotheken/3D-Druck` |
| Unraid | `- /mnt/user/3D-Druck:/bibliotheken/3D-Druck` |
| TrueNAS | `- /mnt/POOL/3D-Druck:/bibliotheken/3D-Druck` |
| Linux-Server | `- /srv/3D-Druck:/bibliotheken/3D-Druck` |

Für jeden weiteren Ordner ergänzt du eine Zeile mit einem eigenen Namen, zum Beispiel `- /volume1/Name/CAD:/bibliotheken/CAD`.

> [!IMPORTANT]
> Gib nur deine Druckordner frei, nicht das ganze Laufwerk. Dann kommt STL-Lotse an deine übrigen Daten nicht heran, auch nicht bei einer Sicherheitslücke.

### 3. Starten

```bash
docker compose up -d
```

Docker lädt das fertige Image der neuesten Version selbst herunter. Auf einem NAS kannst du den Text auch in der Docker-Oberfläche als neues Projekt einfügen.

### 4. Ersten Zugang anlegen

Öffne `http://<adresse-des-servers>:8095` und lege deinen Zugang an.

> [!IMPORTANT]
> Mach das direkt nach dem Start: Wer die Seite zuerst öffnet, wird Verwalter.

### 5. Druckordner prüfen

Die Ordner aus Schritt 2 liest STL-Lotse beim ersten Start von selbst ein. Du findest sie unter **Einstellungen → Bibliotheken**. Gibst du später einen weiteren Ordner frei, klickst du ihn dort an und wählst **Diesen Ordner nehmen**.

![Willkommensfenster mit Beispielen für verschiedene NAS](bilder/willkommen.png)

Das Fenster erscheint bei jedem Neuladen, bis du **Nicht mehr anzeigen** ankreuzt.

### Was mit deinen Dateien passiert

STL-Lotse verschiebt, löscht und benennt nichts um. Geschrieben wird nur eine einzige Sache: die Beschreibung (md-Datei), wenn du sie im Browser speicherst oder von MakerWorld übernimmst. Mit `:ro` hinter dem Ordner ist auch das ausgeschlossen.

### Zugriff von außen

STL-Lotse ist für das Heimnetz gedacht. Von unterwegs nimmst du am besten ein VPN. Hinter einem Reverse-Proxy mit https trägst du dessen Adresse als `TRUSTED_PROXY` ein.

## Installation unter Windows

Es gibt STL-Lotse auch als normales Windows-Programm mit Setup, ohne Docker und ohne Anmeldung. Download und Anleitung: **[STL-Lotse für Windows](https://github.com/ossilampe/Windows/tree/main/STL-Copilot)**

## Passwort vergessen

![Anmeldung mit Hilfe bei vergessenem Passwort](bilder/anmeldung.png)

**Ein Benutzer hat sein Passwort vergessen:** Ein Verwalter setzt unter **Einstellungen → Benutzer** ein neues. Bei der nächsten Anmeldung muss der Benutzer ein eigenes vergeben.

**Kein Verwalter kommt mehr hinein:** Dann hilft die Konsole auf dem Server.

```bash
docker exec -it stl-copilot verwaltung passwort NAME
```

Der Befehl löscht das alte Passwort und die API-Tokens, meldet alle Browser dieses Benutzers ab und zeigt ein Einmal-Passwort an:

```text
Das Passwort von „Anna“ ist gelöscht, alle Browser und Apps sind abgemeldet.

    Einmal-Passwort: xxxx-xxxx-xxxx

Beim nächsten Anmelden muss ein neues Passwort vergeben werden.
```

| Befehl | Was er macht |
|---|---|
| `verwaltung benutzer` | zeigt alle Benutzer mit Rolle |
| `verwaltung passwort NAME` | löscht Passwort und API-Tokens und gibt ein Einmal-Passwort aus |
| `verwaltung verwalter NAME` | gibt einen Benutzer frei und macht ihn zum Verwalter |

Vor jeden Befehl gehört `docker exec -it stl-copilot`. Namen mit Leerzeichen setzt du in Anführungszeichen.

## Abgleich mit MakerWorld

Unter **Einstellungen → MakerWorld** lässt sich das eigene Bambu-Konto eintragen, als Profilname, Kontonummer oder Link zu einem eigenen Modell. Ein Passwort ist nicht nötig, gelesen werden nur öffentliche Angaben. STL-Lotse zeigt dann bei jedem Projekt, ob es schon veröffentlicht ist, und filtert die Projekte danach. Zugeordnet wird über Dateinamen und genaue Dateigrößen, auf Wunsch auch von Hand.

Fehlt einem Projekt die Beschreibung, kann STL-Lotse die von MakerWorld als md-Datei in den Ordner legen, per Knopf oder automatisch. Vorhandene Beschreibungen werden nie überschrieben. Der Abgleich läuft einmal am Tag und nur, solange ein Konto eingetragen ist.

**Heruntergeladene Modelle:** Hat ein Ordner noch keine Beschreibung, holt der Knopf **Von MakerWorld holen** den Text des Modells samt Urheber, Lizenz und Link. Dafür brauchst du kein Konto. Welches Modell es ist, liest STL-Lotse aus den Dateien. Steht es dort nicht, fügst du den Link ein.

![Projekt mit Schild „Auf MakerWorld“ und übernommener Beschreibung](bilder/makerworld-projekt.png)

| Konto eintragen | Urheber und Lizenz |
|:---:|:---:|
| ![Einstellungen für MakerWorld](bilder/einstellungen-makerworld.png) | ![Urheber und Lizenz in der Detailansicht](bilder/urheber.png) |

## Aktualisieren und sichern

**Aktualisieren von Hand:** Auf dem Server im Ordner der Compose-Datei ausführen, nicht in der Konsole des Containers. Einstellungen und Benutzer bleiben erhalten.

```bash
docker compose pull
docker compose up -d
```

Unter **Menü → Update** siehst du als Verwalter, ob es eine neuere Version gibt. Dafür fragt STL-Lotse einmal am Tag bei GitHub nach. Mit `UPDATE_CHECK: "0"` unter `environment` schaltest du das ab. Möchtest du bei einer festen Version bleiben, schreibe statt `latest` zum Beispiel `1.8.0`.

**Aktualisieren per Knopfdruck (freiwillig):** Ein Container kann sich nicht selbst austauschen, dafür braucht es einen Helfer aus demselben Image. Ergänze ihn in der Compose-Datei unter `services`:

```yaml
  update:
    image: ghcr.io/ossilampe/stl-copilot:latest
    container_name: stl-copilot-update
    restart: unless-stopped
    command: python -m app.update
    user: "0:0"
    network_mode: none
    security_opt:
      - no-new-privileges:true
    volumes:
      - daten:/data                # dieselbe Zeile wie bei stl-copilot
      - /var/run/docker.sock:/var/run/docker.sock
```

![Update-Seite](bilder/update.png)

> [!WARNING]
> Der Helfer läuft als root und darf Docker steuern. Das entspricht vollem Zugriff auf den Server. Er hat deshalb keinen Netzwerkzugang und kennt nur die Befehle „Status“ und „Update starten“. Den Austausch übernimmt [Watchtower](https://github.com/nicholas-fedor/watchtower), das nur dafür kurz gestartet wird und nur die Container von STL-Lotse anfasst. Ist dir das zu viel, lass den Helfer weg und aktualisiere von Hand.

### Ältere Installation absichern

Bis Version 1.7.5 gab die Vorlage das ganze Laufwerk frei und enthielt den Update-Helfer. Bestehende Compose-Dateien ändert ein Update nicht, das machst du einmal selbst:

1. Sieh unter **Einstellungen → Bibliotheken** nach, welchen Pfad deine Bibliothek hat, zum Beispiel `/nas/Name/3D`.
2. Ersetze in der Compose-Datei `- /volume1:/nas` durch genau diesen Ordner: `- /volume1/Name/3D:/nas/Name/3D`. Rechts muss derselbe Pfad stehen wie in Schritt 1, dann bleiben Vorschauen und Favoriten erhalten. Beginnt der Pfad mit `/bibliotheken/`, ist der Ordner schon einzeln freigegeben und du löschst die Zeile mit `:/nas` einfach.
3. Brauchst du den Update-Knopf nicht, entferne den Block `update`.
4. Führe `docker compose up -d --remove-orphans` aus.
5. Lösche unter **Einstellungen → Apps & API** alte Tokens mit der Angabe „Unbegrenzt“, die du nicht mehr brauchst.

**Sichern:** Container stoppen, die Daten in eine Datei packen, wieder starten.

```bash
docker compose stop
docker run --rm -v stl-copilot-daten:/data:ro -v "$PWD":/ziel alpine tar czf /ziel/stl-copilot-daten.tar.gz -C /data .
docker compose start
```

In den Daten liegen Datenbank, Vorschauen und die alten Fassungen deiner Beschreibungen.

## Einstellungen im Container

Diese Angaben sind freiwillig und kommen in der `docker-compose.yml` unter `environment`:

| Name | Bedeutung |
|---|---|
| `TZ` | Zeitzone, zum Beispiel `Europe/Berlin` |
| `ADMIN_USER`, `ADMIN_PASSWORD` | legt den ersten Verwalter beim Start an statt über die Webseite |
| `TRUSTED_PROXY` | Adresse des Reverse-Proxys |
| `PREVIEW_JOBS` | gleichzeitige Umwandlungen, Standard 2. Auf schwachen Geräten hilft `1` |
| `PREVIEW_MEMORY_MB` | Arbeitsspeicher je Umwandlung. Standard ist die Hälfte des Speichers, mindestens 1024 und höchstens 4096 |
| `UPDATE_CHECK` | `0` schaltet die tägliche Abfrage nach neuen Versionen ab |

## Android-App und API

Eine eigene Android-App ist geplant: **[STL-Lotse App](https://github.com/ossilampe/Apps/tree/main/Android/STL-Copilot-App)**

Den Zugang dafür erstellst du unter **Einstellungen → Apps & API**. Nimm für jedes Gerät einen eigenen Token, dann kannst du ihn einzeln sperren. Ein Token gilt 90 Tage, wenn du nichts anderes wählst. Ein neues Passwort sperrt alle Tokens des Benutzers.

![API-Token mit QR-Code](bilder/einstellungen-api.png)

Für eigene Skripte: Alle Aufrufe beginnen mit `/api/v1`, die vollständige Beschreibung liegt auf deinem Server unter `/api/openapi.json`.

```bash
curl -H "Authorization: Bearer sc_DEIN_TOKEN" "http://<adresse-des-servers>:8095/api/v1/entries?q=vase"
```

| Aufruf | Zweck |
|---|---|
| `POST /app-login` | Name und Passwort gegen einen Token tauschen, gültig 90 Tage |
| `GET /folders`, `GET /folders/{id}` | Bibliotheken, Ordnerinhalt mit Beschreibung |
| `GET /entries?q=…&ext=.stl&projects=true` | Suche und Filter, seitenweise |
| `GET /entries?material=PETG&max_time=7200` | Filter nach Material und Druckzeit in Sekunden, auch `min_time` |
| `GET /materials` | vorhandene Materialien mit Anzahl, mit `under` nur in einem Ordner |
| `GET /files/{id}/thumb`, `/geometry`, `/raw`, `/download` | Vorschaubild, 3D-Daten, Datei |
| `GET /files/{id}/print`, `/plates/{n}` | Druckangaben, Bild einer Druckplatte |
| `PUT /folders/{id}/description` | Beschreibung speichern (Token mit Schreibrecht) |
| `PUT` und `DELETE /favorites/{id}` | Favoriten |
| `GET` und `PUT /tags`, `PUT /printed` | Schlagwörter und Druckmarkierung, bis zu 500 Einträge auf einmal (Ändern mit Schreibrecht) |
| `GET /duplicates` | Dateien mit gleichem Inhalt |

Benutzer, Bibliotheken und Tokens lassen sich nur im Browser verwalten, nicht mit einem Token.

## Hilfe bei Problemen

| Problem | Lösung |
|---|---|
| Container startet nicht, „unable to open database file“ | Die Daten gehören einem anderen Benutzer, zum Beispiel weil `user` später geändert wurde. Trage die ursprüngliche Nummer wieder ein. |
| Mein Ordner fehlt in der Auswahl | Er ist nicht freigegeben, siehe Schritt 2. Danach `docker compose up -d` ausführen. Sonst fehlt dem Benutzer aus `user` das Leserecht. |
| Beschreibung lässt sich nicht speichern | Der Benutzer aus `user` darf in den Ordner nicht schreiben, oder er ist mit `:ro` eingebunden. |
| Neue Dateien fehlen | Oben auf das Pfeil-Symbol klicken, dann wird neu eingelesen. |
| „… nicht lesbar und wurden übersprungen“ | Unter **Einstellungen → System** stehen die betroffenen Dateien. Oft liegen sie nur in der Cloud (OneDrive, iCloud): Stelle dort ein, dass sie immer auf dem Gerät bleiben. |
| Vorschau lädt lange | Beim ersten Mal werden die 3D-Daten vorbereitet, danach geht es schnell. |
| „Der Import in Orca Slicer ist fehlgeschlagen“ im Anycubic Slicer Next | Der Slicer konnte die Datei nicht laden. Auf Version 1.7.4 oder neuer aktualisieren und STL-Lotse über die IP-Adresse des Servers öffnen. Unter **Einstellungen → System** darf keine veraltete Adresse für Slicer eingetragen sein. |
| Import in Creality Print fehlgeschlagen | STL-Lotse über `http://` und die IP-Adresse des Servers öffnen. Sonst die Datei herunterladen und in Creality Print öffnen. |
| Slicer öffnet sich nicht | Der Slicer muss auf diesem PC installiert sein. Bei OrcaSlicer die Link-Verknüpfung einschalten, beim Anycubic Slicer Next einmal den [Befehl](#modell-ansehen-und-im-slicer-öffnen) ausführen. |
| Slicer öffnet sich, lädt aber nichts | Der PC erreicht den Server nicht unter dieser Adresse. Unter **Einstellungen → System** die richtige eintragen. |
| „could not find an available … address pool“ beim Start | Docker hat keine freien Netze mehr. In der `docker-compose.yml` die Zeile `network_mode: bridge` ergänzen. |

Meldungen des Containers zeigt `docker logs stl-copilot`.

## Für Entwickler

Python mit FastAPI und SQLite, die Oberfläche ist reines JavaScript mit three.js und braucht keinen Build-Schritt.

Image selbst bauen: `docker build -t stl-copilot .`

Die Teile für das Windows-Programm liegen unter [Windows](https://github.com/ossilampe/Windows/tree/main/STL-Copilot).

```bash
pip install -r requirements.txt pytest httpx
python -m pytest tests
DATA_DIR=./daten LIBRARY_ROOT=/pfad uvicorn app.main:app --port 8095
```

## Lizenz

STL-Lotse steht unter der [GNU AGPL-3.0](LICENSE). Du darfst den Code nutzen, anpassen und weitergeben. Wenn du eine geänderte Version weitergibst oder anderen über das Netz anbietest, muss ihr Quellcode ebenfalls unter der AGPL-3.0 offen sein.

three.js liegt unter der MIT-Lizenz bei, siehe `app/static/vendor`.
