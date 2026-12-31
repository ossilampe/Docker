<p align="right"><a href="README.md">Deutsch</a> · <b>English</b></p>

<p align="center"><img src="app/static/logo.svg" width="96" alt="One-Buddy logo"></p>

# One-Buddy

**Links, lists, tasks, appointments, notes and calendars on one page, on your own server.** One-Buddy runs as a small Docker container on your NAS or home server. Your data stays with you.

Version 1.14.0 · Developed by [ossilampe](https://github.com/ossilampe) · Free software under the [AGPL-3.0](#license) · There is also an **[Android app](https://github.com/ossilampe/Apps/tree/main/Android/One-Buddy)**

![Overview with all six modules](bilder/uebersicht-dunkel.png)

*All pictures show invented sample data. They show the German interface; the app itself is also available in English, French, Italian, Dutch and Swedish.*

## Contents

- [What it does](#what-it-does)
- [Picture tour](#picture-tour)
- [Installation](#installation)
- [Connect the Android app](#connect-the-android-app)
- [Connect calendars](#connect-calendars)
- [Import links and notes](#import-links-and-notes)
- [Users and passwords](#users-and-passwords)
- [Update and back up](#update-and-back-up)
- [Security](#security)
- [Container settings](#container-settings)
- [Troubleshooting](#troubleshooting)
- [For developers](#for-developers)
- [License](#license)
- [Changes (German)](CHANGELOG.md)

## What it does

| Module | What for |
|---|---|
| **Links** | Start page for your services and websites, as tiles with icons, as a list or with details |
| **Lists** | Shopping lists as tiles with quantity and department, plus normal checklists |
| **ToDo** | Tasks with due date and star, sorted into overdue, today and later |
| **Appointments** | Appointment lists by topic, for example doctor or waste collection, daily, weekly or all |
| **Notes** | Free text with formatting (Markdown), sorted by category |
| **Calendar** | Several calendars as month, week or list, optionally synced with Google or your own calendar server |

Also:

- Every module can be switched off and moved, every colour can be changed
- One search for everything
- Deleted entries go to the archive first and can be restored
- Saves while you type and warns if another device has changed the same entry
- Several users, everyone only sees their own entries
- Download a backup file and restore it
- Light, dark or like the device, on computer and phone
- Six languages: German, English, French, Italian, Dutch, Swedish

## Picture tour

### Links

One click opens the page. Links can be moved with the mouse, also into another category. When you add a link, One-Buddy suggests matching icons; you can also use your own pictures.

![Links as tiles](bilder/links.png)

### Shopping lists

![Overview of the shopping lists](bilder/listen.png)

1. Type at the top, several items at once if you like: `2 l milk, 6 rolls, cheese`. The quantity is recognised, One-Buddy suggests the department and remembers your changes.
2. Tap a tile: the item is in the cart and moves down.
3. Wrong tile? Tap it again to bring it back.

![Open shopping list](bilder/einkaufsliste.png)

The second button at the top of the page leads to normal lists, for example a packing list.

### ToDo

Overdue tasks are at the top in red. Type a new task straight into the line and choose day and list.

![Tasks by due date](bilder/todo.png)

### Appointments

![Appointments](bilder/termine.png)

### Notes

| Overview | Reading a note |
|:---:|:---:|
| ![Notes by category](bilder/notizen.png) | ![Open note](bilder/notiz-lesen.png) |

A note opens for reading. The pencil at the bottom right switches to editing.

### Calendar

![Calendar, month view](bilder/kalender.png)

Events can repeat daily, weekly, monthly or yearly.

### Search and archive

| Search | Archive |
|:---:|:---:|
| ![Search](bilder/suche.png) | ![Archive](bilder/archiv.png) |

Deleted entries stay in the archive for 30 days. You can also choose 7, 90 or 365 days or never.

### Settings

| Appearance | Modules |
|:---:|:---:|
| ![Appearance](bilder/einstellungen.png) | ![Modules](bilder/einstellungen-module.png) |

![Light design](bilder/uebersicht-hell.png)

### In the phone browser

| Overview | Shopping list | Calendar |
|:---:|:---:|:---:|
| ![Overview on the phone](bilder/handy-uebersicht.png) | ![Shopping list on the phone](bilder/handy-einkauf.png) | ![Calendar on the phone](bilder/handy-kalender.png) |

The [Android app](https://github.com/ossilampe/Apps/tree/main/Android/One-Buddy) is more convenient and also works for reading without a connection.

## Installation

### What you need

- a NAS or server with **Docker** and **Docker Compose**
- a free port, `8098` by default

The image is available for Intel/AMD (x86-64) and ARM (arm64). One-Buddy has been tested on a UGREEN NAS with x86-64.

### 1. Create docker-compose.yml

This one file is all you need:

```yaml
services:
  one-buddy:
    image: ghcr.io/ossilampe/one-buddy:latest
    container_name: one-buddy
    restart: unless-stopped
    user: "1000:1000"
    ports:
      - "8098:8080"                # left: the port you open in the browser
    environment:
      TZ: Europe/Berlin
    read_only: true                # the container may only write to /data
    tmpfs:
      - /tmp:mode=1777,size=128m,noexec,nosuid,nodev
    pids_limit: 200
    cap_drop:
      - ALL                        # no special rights needed
    security_opt:
      - no-new-privileges:true
    volumes:
      - daten:/data                # database with all entries

volumes:
  daten:
    name: one-copilot-daten        # former name of the app, stays as it is
```

If you prefer your own folder for the data, write for example `/volume1/docker/one-buddy/data:/data` instead of `daten:/data`. The folder must belong to the user given under `user`. The command `id` on the server shows the numbers.

### 2. Start

```bash
docker compose up -d
```

On a NAS you can also paste the text into the Docker interface as a new project.

### 3. Create the first account

Open `http://<server-address>:8098` and create your account.

> [!IMPORTANT]
> Do this right after the start: whoever opens the page first becomes the admin.

### 4. Set it up

In the menu under settings you choose language, colours and the modules you need. Modules that are switched off keep their data.

### Access from outside

One-Buddy is made for the home network. The best way in from outside is a VPN. Behind a reverse proxy with https, enter its address as `TRUSTED_PROXY`.

## Connect the Android app

The app **[One-Buddy for Android](https://github.com/ossilampe/Apps/tree/main/Android/One-Buddy)** shows everything without a connection too and ticks off your shopping offline in the store.

1. Download the APK from the [app page](https://github.com/ossilampe/Apps/tree/main/Android/One-Buddy) and install it.
2. Enter the same server address as in the browser, for example `192.168.1.10:8098`.
3. Sign in with the same user name and password.

The settings page for API access then lists the app, and you can block it there.

## Connect calendars

Everything is in the settings of the Calendar and Appointments modules.

![Calendar settings](bilder/einstellungen-kalender.png)

| Way | Direction | Good for |
|---|---|---|
| [Subscribe to a link](#subscribe-to-a-link) | read only | waste collection, holidays, match schedules |
| [Google Calendar](#google-calendar) | both ways | the calendar on your phone |
| [Your own server (CalDAV)](#your-own-calendar-server-caldav) | both ways or read only | Baikal, Nextcloud, Radicale |

### Subscribe to a link

Paste the link, done. It usually ends in `.ics`; `webcal://` and "add to Google" links work too.

- Events are refreshed every three hours. What the provider removes also disappears here.
- "Always show as all-day" leaves out the times, handy for waste collection.

### Google Calendar

Access uses a Google service account, because Google does not send its usual sign-in back to a private address in a home network. The detailed guide is built into the app; in short:

1. Create a project in the [Google Cloud Console](https://console.cloud.google.com/apis/library/calendar-json.googleapis.com) and enable the "Google Calendar API".
2. Create a service account without a role and generate a JSON key for it.
3. Select the file in One-Buddy, then delete it from your downloads. It is like a password.
4. In Google Calendar, share the calendar with the address shown, with permission to change events.
5. Enter the calendar ID in One-Buddy.

- Your changes go out after about ten seconds, changes from others arrive every five minutes.
- Each connected calendar is created anew. Calendars you already have here are never sent to Google.
- Archiving also deletes the event at Google, restoring creates it again. Disconnecting Google changes nothing there.
- For rules such as "every first Monday" you change the times only at Google; title, place and text also here.

### Your own calendar server (CalDAV)

Enter address, user name and password, then choose the calendars. Tested with Baikal 0.10.1, where the address looks like `http://SERVER:PORT/dav.php`. The server must offer "Basic" sign-in.

- If connected as read only, One-Buddy never changes anything there.
- Attendees and reminders that One-Buddy does not know are kept when you change an event.

## Import links and notes

**Links from Homepage:** the settings of the Links module read `bookmarks.yaml` and `services.yaml` from [Homepage](https://gethomepage.dev). Group, name, address, description and icon are taken over. Existing links are not added twice.

Icons come from the files you select along with it, for the Copilot apps from the program itself, otherwise from the free collection [Dashboard Icons](https://dashboardicons.com). For this the server only downloads from `cdn.jsdelivr.net`. Your web addresses and search words never leave the server, only the names of the icons shown.

**Notes:** the settings of the Notes module read a .yaml file. Only `title` or `text` is required:

```yaml
- Household:
  - title: Waste collection
    text: |-
      Paper every other Wednesday.
    pinned: true
- title: Note without a category
```

Links and notes can also be saved as .yaml in the same place.

## Users and passwords

An admin creates further accounts in the settings. Everyone only sees their own entries, the admin included.

**No admin can get in any more?** Use the console on the server:

| Command | What it does |
|---|---|
| `docker exec -it one-buddy verwaltung benutzer` | lists all users |
| `docker exec -it one-buddy verwaltung passwort NAME` | deletes password and API access and prints a one-time password |
| `docker exec -it one-buddy verwaltung admin NAME` | makes a user an admin |

## Update and back up

**Update:** run this on the server in the folder of the compose file. All entries are kept.

```bash
docker compose pull
docker compose up -d
```

**Formerly One Copilot:** up to version 1.13.1 the app was called “One Copilot”. Your old compose file keeps working. To rename the container and image too, take the new file and start once with `docker compose up -d --remove-orphans`. The volume name `one-copilot-daten` must stay, otherwise the app starts empty. If you use your own folder for the data, enter it again.

To stay on a fixed version, write for example `1.14.0` instead of `latest`.

> [!NOTE]
> The update page in the menu says that updates are not set up here. That is fine: the button is meant for signed update packages, which are not offered for download here.

**Back up your own entries:** the backup page in the settings downloads everything as one file. Restoring only adds what is missing and changes nothing that exists. Passwords and access to other calendars are not in the file.

![Backup](bilder/einstellungen-sicherung.png)

**Back up everything, with all users:** stop the container, pack the data into a file, start again.

```bash
docker compose stop
docker run --rm -v one-copilot-daten:/data:ro -v "$PWD":/target alpine tar czf /target/one-copilot-daten.tar.gz -C /data .
docker compose start
```

## Security

- The container runs as a normal user, read-only and without special rights. It has no access to Docker.
- Passwords and API tokens are stored only as hashes.
- There is no advertising and no tracking. One-Buddy only goes online for icons and for calendars you connect yourself.
- The Google key, the CalDAV password and the links of subscribed calendars are stored unencrypted in the database. Protect the data folder and copies of it.

## Container settings

| Variable | Meaning |
|---|---|
| `TZ` | time zone, for example `Europe/Berlin` |
| `TRUSTED_PROXY` | address of your reverse proxy, only with https in front |
| `ADMIN_USER`, `ADMIN_PASSWORD` | creates the admin on the very first start instead of in the browser |
| `UPDATE_SOURCE` | source for signed update packages, see [For developers](#for-developers) |

## Troubleshooting

| Problem | Solution |
|---|---|
| The page does not open | `docker ps` shows whether the container is running, `docker logs one-buddy` shows its messages |
| The port is taken | change the left number in the compose file, for example `"8099:8080"` |
| "unable to open database file" | your data folder does not belong to the user given under `user` |
| "could not find an available … address pool" | Docker has no free networks left, add the line `network_mode: bridge` under `one-buddy` |
| Google does not find the calendar | check that it is shared with the whole address shown and wait a few minutes |
| The Android app cannot sign in | connect the phone to the home network or VPN, enter the address with the port |

Found a bug or have an idea? Open an [issue](https://github.com/ossilampe/Docker/issues).

## For developers

Python with FastAPI and SQLite; the interface is plain JavaScript without a build step. The API is described at `/api/openapi.json`, access tokens are created in the settings.

```bash
pip install -r requirements.txt pytest httpx tzdata
python -m pytest tests
python tests/demo.py demo-daten
```

The last command starts a preview with sample data at `http://localhost:8098`, sign in with `Demo` / `demo-demo`.

Build the image yourself: `docker build -t one-buddy .`

**Your own update packages:** instead of a new image you can distribute a package signed with Ed25519. `werkzeuge/schluessel.py` creates your key pair, `werkzeuge/paket.py` the package. Put the public key into `update_schluessel.txt` before building the image. The signature is checked before installing and at every start. Never pass on the secret key.

Up to version 1.6.4 the program was called "Notiz-Copilot", so that name still appears in some places in the code.

## License

Copyright © 2026 ossilampe

One-Buddy is released under the **[GNU Affero General Public License 3.0](LICENSE)** (AGPL-3.0). It applies to this folder. In plain words:

| You may | You must |
|---|---|
| use it free of charge, also at work | keep the license and the copyright notice |
| read and change the code | mark your changes |
| adapt it to your needs | publish your source code under the same license when you pass it on |
| pass it on | do so too if others only use your changed version over a network |

If you change it only for yourself, you do not have to publish anything. There is no warranty. The text in [LICENSE](LICENSE) is what counts.
